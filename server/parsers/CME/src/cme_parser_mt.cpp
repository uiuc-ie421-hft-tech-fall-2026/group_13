// cme_parser_mt.cpp: multithreaded CME Globex MDP 3.0 pcap parser.
//
// It works like the IEX parser (server/parsers/IEX/src/iex_parser_mt.cpp) and writes the
// same two files with the same leading columns, so the team's tools that read the IEX CSVs
// (Message ID, Packet Capture Time, Send Time, Price, Size, Flag, ASK) also read these:
//   <prefix>_trd.csv  trades       one row per MDIncrementalRefreshTradeSummary48 entry
//   <prefix>_prl.csv  price levels one row per MDIncrementalRefreshBook46 entry (market by
//                                  price: the new total size at a book level)
//   <prefix>.txt      the two file names (as the IEX parser writes)
// Column meanings: server/parsers/CME/PARSER.md.
//
// Every MDP message can be decoded on its own (the book messages carry the level's total
// size), so this uses the IEX pipeline unchanged:
//   [reader] --work_q--> [worker x N] --done_q--> [writer, in file order] --free_q--> reader
// The reader only cuts batches of whole pcap records (zero-copy for .zst input, see
// PcapInput). Message IDs count every message from the start of the input; each worker
// counts its own batch's messages and takes its first ID in batch order (MsgNumbering).
//
// Symbols: MDP messages carry a numeric SecurityID. Names come from instrument definitions
// (templates 54-58, 63): a quick first pass collects any found in the capture, and
// --secdef reads CME's secdef.dat. Unnamed instruments show their SecurityID as the symbol.
//
// Usage: cme_parser_mt <input> <output_prefix> <ALL | symbols.txt> [options]   (--help)

#include <fstream>
#include <iostream>
#include <unordered_map>
#include <unordered_set>
#include "../../common/mt_common.h"

using namespace mt;

namespace {

constexpr uint16_t kMdpSchemaId = 1;    // CME Globex MDP 3.0 (other schemas are counted, not decoded)
constexpr size_t kMdpPacketHeader = 12; // MsgSeqNum u32 + SendingTime u64
constexpr size_t kSbeHeader = 10;       // MsgSize u16 + blockLength, templateId, schemaId, version (u16 each)
constexpr int64_t kNullPrice = INT64_MAX;
constexpr int32_t kNullInt32 = INT32_MAX;

struct ChanSeq {            // per multicast channel (destination IP and port), within one batch
    uint64_t key = 0;       // (IPv4 address << 16) | UDP port
    bool seen = false;
    uint32_t first = 0, last = 0;
    uint64_t missing = 0;   // packets skipped inside the batch
    uint64_t backwards = 0; // duplicates or out-of-order packets inside the batch
};

struct alignas(64) Batch {
    uint64_t seq = 0;
    std::vector<char> raw;                 // the records, when they are copied (see PcapInput)
    const char* data = nullptr;            // the records: into raw, or into memory held by `hold`
    size_t len = 0;
    std::shared_ptr<const void> hold;      // zero-copy input; the worker releases it after decoding
    uint64_t n_packets = 0;
    bool nsec = false;
    // Written by the worker:
    uint64_t first_msg_id = 0, expect_msgs = 0;   // messages before this batch, and in it
    std::string trd, prl;
    uint64_t n_msgs = 0, mdp_msgs = 0, other_schema_msgs = 0;
    uint64_t trd_rows = 0, prl_rows = 0;
    uint64_t non_udp = 0, malformed = 0;
    std::vector<ChanSeq> chans;
};

struct SharedCtx {
    bool all_symbols = false;
    std::unordered_map<int32_t, std::string> sym_by_id;   // read-only once the workers start
    std::unordered_set<int32_t> wanted_ids;               // read-only once the workers start
    alignas(64) std::atomic<bool> failed{false};
    std::mutex error_m;
    std::exception_ptr error;
    std::string error_where;
};

// Walks the SBE messages of one MDP packet. The whole chain is checked first (each MsgSize
// at least 10 and inside the payload, ending exactly at the end of the payload); a packet
// that fails is not MDP (e.g. the DHCP broadcasts in the capture), sets `malformed` and
// yields no messages. Otherwise calls f(msg, size) for each message and returns how many
// there were. Counting (count_messages) and decoding use this same walk, so their message
// counts always agree.
template <class F>
inline uint64_t walk_messages(const UdpPayload& u, bool& malformed, F&& f) {
    malformed = true;
    if (u.len < kMdpPacketHeader + kSbeHeader) return 0;
    size_t off = kMdpPacketHeader;
    while (off + 2 <= u.len) {
        const size_t sz = load_le<uint16_t>(u.data + off);
        if (sz < kSbeHeader || off + sz > u.len) return 0;
        off += sz;
    }
    if (off != u.len) return 0;
    malformed = false;
    uint64_t n = 0;
    for (off = kMdpPacketHeader; off < u.len; ++n) {
        const size_t sz = load_le<uint16_t>(u.data + off);
        f(u.data + off, sz);
        off += sz;
    }
    return n;
}

inline uint64_t record_msg_count(const char* rec, uint32_t incl) {
    UdpPayload u;
    if (!udp_payload(rec + kPcapRecordHeaderLen, incl, u)) return 0;
    bool bad;
    return walk_messages(u, bad, [](const char*, size_t) {});
}

inline bool wanted(const SharedCtx& ctx, int32_t id) {
    return ctx.all_symbols || ctx.wanted_ids.count(id) != 0;
}

inline void append_symbol(std::string& o, const SharedCtx& ctx, int32_t id) {
    auto it = ctx.sym_by_id.find(id);
    if (it != ctx.sym_by_id.end()) o.append(it->second);
    else append_int(o, id);
}

inline void append_price(std::string& o, int64_t px) {   // PRICE9 / PRICENULL9
    if (px != kNullPrice) append_decimal_trimmed(o, px, 9);
}
inline void append_nullable(std::string& o, int32_t v) {  // Int32NULL
    if (v != kNullInt32) append_int(o, v);
}

inline void append_prefix(std::string& o, int64_t cap_ns, uint64_t send_ns, uint64_t msg_id, uint64_t transact) {
    append_int(o, cap_ns); o.push_back(',');
    append_int(o, send_ns); o.push_back(',');
    append_int(o, msg_id); o.push_back(',');
    append_int(o, transact); o.push_back(',');
}

inline char action_char(uint8_t a) {
    static const char k[] = {'N', 'C', 'D', 'T', 'F', 'O'};   // New Change Delete DeleteThru DeleteFrom Overlay
    return a < sizeof(k) ? k[a] : '?';
}

// MDIncrementalRefreshBook46: root block (TransactTime u64, MatchEventIndicator u8, ...),
// then the NoMDEntries group (blockLength u16, numInGroup u8) of market-by-price entries.
// Field offsets are those of schema version 12/13; block lengths are read from the message,
// so later versions that append fields still decode.
void decode_book46(Batch& b, const SharedCtx& ctx, const char* msg, size_t sz, int64_t cap_ns,
                   uint64_t send_ns, uint64_t msg_id) {
    const size_t bl = load_le<uint16_t>(msg + 2);
    const char* body = msg + kSbeHeader;
    const char* end = msg + sz;
    if (bl < 9 || body + bl + 3 > end) { ++b.malformed; return; }
    const uint64_t transact = load_le<uint64_t>(body);
    const uint8_t mei = static_cast<uint8_t>(body[8]);
    const char* g = body + bl;
    const size_t gbl = load_le<uint16_t>(g);
    const size_t num = static_cast<uint8_t>(g[2]);
    const char* e = g + 3;
    if (gbl < 27 || e + gbl * num > end) { ++b.malformed; return; }
    for (size_t i = 0; i < num; ++i, e += gbl) {
        const int32_t id = load_le<int32_t>(e + 12);
        if (!wanted(ctx, id)) continue;
        const int64_t px = load_le<int64_t>(e);
        const int32_t size = load_le<int32_t>(e + 8);
        const uint32_t rpt = load_le<uint32_t>(e + 16);
        const int32_t orders = load_le<int32_t>(e + 20);
        const uint8_t level = static_cast<uint8_t>(e[24]);
        const uint8_t action = static_cast<uint8_t>(e[25]);
        const char type = e[26];
        // EndOfEvent (bit 7) marks the last message of an event; within the message, the
        // last entry is the end. Same meaning as the IEX Flag column (1 = event complete).
        const char flag = (i + 1 == num && (mei & 0x80)) ? '1' : '0';
        std::string& o = b.prl;
        append_prefix(o, cap_ns, send_ns, msg_id, transact);
        if (type == 'J') {   // book reset: clear both sides of the book for this instrument
            o.append("RESET,");
            append_symbol(o, ctx, id);
            o.append(",0,0,J,"); o.push_back(flag); o.append(",0,");
            append_int(o, id); o.append(",0,0,O,");
            append_int(o, rpt); o.push_back('\n');
            ++b.prl_rows;
            continue;
        }
        const bool ask = type == '1' || type == 'F';
        const bool implied = type == 'E' || type == 'F';
        o.append("PRL,");
        append_symbol(o, ctx, id); o.push_back(',');
        append_price(o, px); o.push_back(',');
        append_nullable(o, size); o.push_back(',');
        o.push_back(action_char(action)); o.push_back(',');
        o.push_back(flag); o.push_back(',');
        o.push_back(ask ? '1' : '0'); o.push_back(',');
        append_int(o, id); o.push_back(',');
        append_int(o, level); o.push_back(',');
        append_nullable(o, orders); o.push_back(',');
        o.push_back(implied ? 'I' : 'O'); o.push_back(',');
        append_int(o, rpt); o.push_back('\n');
        ++b.prl_rows;
    }
}

// MDIncrementalRefreshTradeSummary48: one entry per trade (price, size, aggressor side).
void decode_trade48(Batch& b, const SharedCtx& ctx, const char* msg, size_t sz, int64_t cap_ns,
                    uint64_t send_ns, uint64_t msg_id) {
    const size_t bl = load_le<uint16_t>(msg + 2);
    const char* body = msg + kSbeHeader;
    const char* end = msg + sz;
    if (bl < 9 || body + bl + 3 > end) { ++b.malformed; return; }
    const uint64_t transact = load_le<uint64_t>(body);
    const char* g = body + bl;
    const size_t gbl = load_le<uint16_t>(g);
    const size_t num = static_cast<uint8_t>(g[2]);
    const char* e = g + 3;
    if (gbl < 30 || e + gbl * num > end) { ++b.malformed; return; }
    for (size_t i = 0; i < num; ++i, e += gbl) {
        const int32_t id = load_le<int32_t>(e + 12);
        if (!wanted(ctx, id)) continue;
        const int64_t px = load_le<int64_t>(e);
        const int32_t size = load_le<int32_t>(e + 8);
        const uint32_t rpt = load_le<uint32_t>(e + 16);
        const int32_t orders = load_le<int32_t>(e + 20);
        const uint8_t aggressor = static_cast<uint8_t>(e[24]);
        const uint8_t action = static_cast<uint8_t>(e[25]);
        const uint32_t trade_id = load_le<uint32_t>(e + 26);
        std::string& o = b.trd;
        append_prefix(o, cap_ns, send_ns, msg_id, transact);
        o.append("T,");
        append_symbol(o, ctx, id); o.push_back(',');
        append_int(o, size); o.push_back(',');
        append_price(o, px); o.push_back(',');
        append_int(o, trade_id); o.push_back(',');
        if (aggressor == 1) o.append("BUY_AGGRESSOR");
        else if (aggressor == 2) o.append("SELL_AGGRESSOR");
        else if (aggressor == 0) o.append("NO_AGGRESSOR");
        else { o.append("AGGRESSOR_"); append_int(o, aggressor); }
        if (action == 1) o.append("|CHANGE");
        else if (action == 2) o.append("|DELETE");   // trade cancel
        else if (action != 0) { o.append("|ACTION_"); append_int(o, action); }
        o.push_back(',');
        append_int(o, id); o.push_back(',');
        append_nullable(o, orders); o.push_back(',');
        append_int(o, rpt); o.push_back('\n');
        ++b.trd_rows;
    }
}

ChanSeq& chan_of(std::vector<ChanSeq>& v, uint64_t key, size_t& hint) {
    if (hint < v.size() && v[hint].key == key) return v[hint];
    for (size_t i = 0; i < v.size(); ++i)
        if (v[i].key == key) { hint = i; return v[i]; }
    v.emplace_back();
    v.back().key = key;
    hint = v.size() - 1;
    return v.back();
}

void decode_batch(Batch& b, const SharedCtx& ctx) {
    b.trd.clear(); b.prl.clear(); b.chans.clear();
    b.n_msgs = b.mdp_msgs = b.other_schema_msgs = b.trd_rows = b.prl_rows = b.non_udp = b.malformed = 0;
    size_t hint = 0;
    const char* p = b.data;
    const char* const end = p + b.len;
    while (p < end) {
        const uint32_t incl = load_le<uint32_t>(p + 8);
        const int64_t cap_ns = record_time_ns(p, b.nsec);
        const char* frame = p + kPcapRecordHeaderLen;
        p = frame + incl;
        UdpPayload u;
        if (!udp_payload(frame, incl, u)) { ++b.non_udp; continue; }
        bool bad = false;
        const uint32_t pkt_seq = u.len >= 4 ? load_le<uint32_t>(u.data) : 0;          // MsgSeqNum
        const uint64_t send_ns = u.len >= kMdpPacketHeader ? load_le<uint64_t>(u.data + 4) : 0;   // SendingTime
        uint64_t n_before = b.n_msgs;
        b.n_msgs += walk_messages(u, bad, [&](const char* m, size_t sz) {
            const uint64_t msg_id = b.first_msg_id + (++n_before);
            const uint16_t tid = load_le<uint16_t>(m + 4);
            const uint16_t schema = load_le<uint16_t>(m + 6);
            if (schema != kMdpSchemaId) { ++b.other_schema_msgs; return; }
            ++b.mdp_msgs;
            if (tid == 46) decode_book46(b, ctx, m, sz, cap_ns, send_ns, msg_id);
            else if (tid == 48) decode_trade48(b, ctx, m, sz, cap_ns, send_ns, msg_id);
        });
        if (bad) { ++b.malformed; continue; }
        // Per-channel packet sequence (MsgSeqNum), for the gap check
        ChanSeq& c = chan_of(b.chans, (uint64_t(u.dst_ip) << 16) | u.dst_port, hint);
        if (!c.seen) { c.seen = true; c.first = c.last = pkt_seq; continue; }
        if (pkt_seq == c.last + 1) c.last = pkt_seq;
        else if (pkt_seq > c.last) { c.missing += pkt_seq - c.last - 1; c.last = pkt_seq; }
        else ++c.backwards;
    }
    if (b.n_msgs != b.expect_msgs)
        throw std::runtime_error("internal error: batch decoded " + std::to_string(b.n_msgs) +
                                 " messages but counted " + std::to_string(b.expect_msgs));
}

// Messages in a batch, by the same walk decode_batch uses.
uint64_t count_messages(const Batch& b) {
    uint64_t n = 0;
    for (const char* p = b.data, *end = b.data + b.len; p < end;) {
        const uint32_t incl = load_le<uint32_t>(p + 8);
        n += record_msg_count(p, incl);
        p += kPcapRecordHeaderLen + incl;
    }
    return n;
}

// Hands each batch its first Message ID: the number of messages in all the batches before
// it. A worker counts its batch, then waits here until the batch before it has taken its
// IDs, then decodes. The wait is short, because counting is much quicker than decoding.
// This used to be the reader's job, and it made the reader the bottleneck.
// No deadlock: batches leave work_q in order, so the batch before is always with a worker
// that is still counting it or is already here.
class MsgNumbering {
public:
    // Returns false once the run has failed.
    bool take(uint64_t seq, uint64_t count, uint64_t& first, uint64_t& wait_ns) {
        auto t0 = Clock::now();
        std::unique_lock<std::mutex> lk(m_);
        cv_.wait(lk, [&] { return broken_ || next_seq_ == seq; });
        wait_ns += ns_since(t0);
        if (broken_) return false;
        first = total_;
        total_ += count;
        ++next_seq_;
        lk.unlock();
        cv_.notify_all();
        return true;
    }
    void break_chain() {
        { std::lock_guard<std::mutex> lk(m_); broken_ = true; }
        cv_.notify_all();
    }

private:
    std::mutex m_;
    std::condition_variable cv_;
    uint64_t next_seq_ = 0, total_ = 0;
    bool broken_ = false;
};

// ---------------------------------------------------------------------------------------
// Instrument names
// ---------------------------------------------------------------------------------------
std::string trim_fixed(const char* s, size_t n) {
    size_t len = 0;
    while (len < n && s[len] != '\0') ++len;
    while (len > 0 && s[len - 1] == ' ') --len;
    return std::string(s, len);
}

// Instrument definitions found in the capture itself (templates 54 future, 55 option,
// 56 spread, 57 fixed income, 58 repo, 63 FX; Symbol at offset 35, SecurityID at 55).
uint64_t scan_definitions(const std::vector<std::string>& files, unsigned zstd_threads, size_t batch_bytes,
                          IoMode io, unsigned threads, std::unordered_map<int32_t, std::string>& out) {
    // This thread reads batches; `threads` scanners look for definitions in them. Each
    // batch's definitions are kept apart and applied in feed order at the end, so a later
    // definition of an ID still wins, as in a single pass.
    using Defs = std::vector<std::pair<int32_t, std::string>>;
    struct Job { BatchInput bi; std::vector<char> buf; size_t seq = 0; Defs defs; };
    std::unique_ptr<PcapInput> input;   // outlives the scanners and the batches pointing into it
    threads = std::max(1u, threads);
    const size_t depth = 2 * static_cast<size_t>(threads) + 2;
    std::vector<std::unique_ptr<Job>> jobs;
    BoundedQueue<Job*> todo(depth), idle(depth);
    for (size_t i = 0; i < depth; ++i) { jobs.push_back(std::make_unique<Job>()); idle.push(jobs.back().get()); }
    std::mutex done_m;
    std::vector<Defs> done;   // by batch

    std::vector<std::thread> scanners;
    for (unsigned t = 0; t < threads; ++t) {
        scanners.emplace_back([&] {
            Job* j = nullptr;
            while (todo.pop(j)) {
                j->defs.clear();
                const char* p = j->bi.data;
                const char* end = p + j->bi.len;
                while (p < end) {
                    const uint32_t incl = load_le<uint32_t>(p + 8);
                    const char* frame = p + kPcapRecordHeaderLen;
                    p = frame + incl;
                    UdpPayload u;
                    if (!udp_payload(frame, incl, u)) continue;
                    bool bad;
                    walk_messages(u, bad, [&](const char* m, size_t sz) {
                        const uint16_t bl = load_le<uint16_t>(m + 2);
                        const uint16_t tid = load_le<uint16_t>(m + 4);
                        const uint16_t schema = load_le<uint16_t>(m + 6);
                        if (schema != kMdpSchemaId) return;
                        if (tid != 54 && tid != 55 && tid != 56 && tid != 57 && tid != 58 && tid != 63) return;
                        if (bl < 59 || kSbeHeader + 59 > sz) return;
                        const char* body = m + kSbeHeader;
                        std::string sym = trim_fixed(body + 35, 20);
                        if (sym.empty()) return;
                        j->defs.emplace_back(load_le<int32_t>(body + 55), std::move(sym));
                    });
                }
                j->bi.hold.reset();
                {
                    std::lock_guard<std::mutex> lk(done_m);
                    if (done.size() <= j->seq) done.resize(j->seq + 1);
                    done[j->seq].swap(j->defs);
                }
                idle.push(j);
            }
        });
    }
    std::exception_ptr err;
    try {
        input = std::make_unique<PcapInput>(files, zstd_threads, 24u << 20, io);
        PcapInput& in = *input;
        PcapInput::FileInfo fi;
        size_t seq = 0;
        while (in.next_file(fi)) {
            for (;;) {
                Job* j = nullptr;
                idle.pop(j);
                if (!in.next_batch(j->bi, j->buf, batch_bytes)) { idle.push(j); break; }
                j->seq = seq++;
                todo.push(j);
            }
        }
    } catch (...) {
        err = std::current_exception();
    }
    todo.close();
    for (auto& t : scanners) t.join();
    for (auto& j : jobs) j->bi.hold.reset();
    input.reset();
    if (err) std::rethrow_exception(err);
    uint64_t found = 0;
    for (auto& d : done)
        for (auto& e : d) { out[e.first] = std::move(e.second); ++found; }
    return found;
}

// CME's secdef.dat: one FIX message per line, fields separated by SOH (0x01) or '|'.
// Tag 48 = SecurityID, tag 55 = Symbol.
bool load_secdef(const std::string& path, std::unordered_map<int32_t, std::string>& out, uint64_t& n) {
    std::ifstream f(path, std::ios::binary);
    if (!f) return false;
    std::string line;
    while (std::getline(f, line)) {
        std::string id, sym;
        size_t i = 0;
        while (i < line.size()) {
            size_t j = i;
            while (j < line.size() && line[j] != '\x01' && line[j] != '|') ++j;
            const std::string field = line.substr(i, j - i);
            if (field.compare(0, 3, "48=") == 0) id = field.substr(3);
            else if (field.compare(0, 3, "55=") == 0) sym = field.substr(3);
            i = j + 1;
        }
        if (id.empty() || sym.empty()) continue;
        try { out[static_cast<int32_t>(std::stol(id))] = sym; ++n; } catch (...) {}
    }
    return true;
}

bool all_digits(const std::string& s) {
    return !s.empty() && std::all_of(s.begin(), s.end(), [](char c) { return c >= '0' && c <= '9'; });
}

// ---------------------------------------------------------------------------------------
// Options
// ---------------------------------------------------------------------------------------
struct Options {
    std::string input, prefix, symbols_arg, secdef;
    size_t zstd_buffer_mb = 24;
    unsigned threads = 0, zstd_threads = 4;
    size_t batch_bytes = 4u << 20;
    size_t pool = 0;
    bool def_scan = true;
    IoMode io = IoMode::Auto;
    std::vector<int> cpus;
};

[[noreturn]] void usage(const char* argv0) {
    std::cerr << "Usage: " << argv0 << " <input> <output_prefix> <ALL | symbols.txt> [options]\n"
                 "  <input>            a .pcap or .pcap.zst file, a directory of them (read in name\n"
                 "                     order), or @list.txt (one path per line)\n"
                 "  symbols.txt        one instrument per line: a symbol (e.g. ESH5) or a SecurityID\n"
                 "  --threads N        decode worker threads (default: min(8, hardware threads))\n"
                 "  --batch-bytes B    input bytes per batch (default 4194304)\n"
                 "  --pool P           batches in flight (default 2*N+4)\n"
                 "  --zstd-threads K   background decompression threads for .zst input (default 4)\n"
                 "  --zstd-buffer-mb M how far ahead each zstd thread may decompress (default 24)\n"
                 "  --io MODE          auto (default): .zst batches point into the decompressed data,\n"
                 "                     plain pcap is read(). read: copy everything (the old way).\n"
                 "                     mmap: auto, and memory-map plain pcap (faster only when the\n"
                 "                     file is already in the page cache)\n"
                 "  --secdef FILE      CME secdef.dat for SecurityID -> symbol names\n"
                 "  --no-def-scan      skip the first pass that collects instrument definitions\n"
                 "                     from the capture itself\n"
                 "  --cpus LIST        pin threads: reader, writer, then workers (e.g. 2-11)\n";
    std::exit(2);
}

Options parse_args(int argc, char* argv[]) {
    if (argc < 4) usage(argv[0]);
    Options o;
    o.input = argv[1]; o.prefix = argv[2]; o.symbols_arg = argv[3];
    for (int i = 4; i < argc; ++i) {
        std::string a = argv[i];
        auto next_num = [&]() -> unsigned long long {
            if (i + 1 >= argc) usage(argv[0]);
            try { return std::stoull(argv[++i]); } catch (...) { usage(argv[0]); }
        };
        if (a == "--threads" || a == "-j") o.threads = static_cast<unsigned>(next_num());
        else if (a == "--batch-bytes") o.batch_bytes = static_cast<size_t>(next_num());
        else if (a == "--pool") o.pool = static_cast<size_t>(next_num());
        else if (a == "--zstd-threads") o.zstd_threads = static_cast<unsigned>(next_num());
        else if (a == "--zstd-buffer-mb") o.zstd_buffer_mb = static_cast<size_t>(next_num());
        else if (a == "--secdef" && i + 1 < argc) o.secdef = argv[++i];
        else if (a == "--no-def-scan") o.def_scan = false;
        else if (a == "--io" && i + 1 < argc) { if (!parse_io_mode(argv[++i], o.io)) usage(argv[0]); }
        else if (a == "--cpus" && i + 1 < argc) { if (!parse_cpu_list(argv[++i], o.cpus)) usage(argv[0]); }
        else usage(argv[0]);
    }
    if (o.threads == 0) o.threads = std::max(1u, std::min(8u, std::thread::hardware_concurrency()));
    if (o.batch_bytes < 64) o.batch_bytes = 64;
    if (o.pool == 0) o.pool = 2 * static_cast<size_t>(o.threads) + 4;
    o.pool = std::max(o.pool, static_cast<size_t>(o.threads) + 2);
    return o;
}

}  // namespace

int main(int argc, char* argv[]) {
    const auto t_start = Clock::now();
    Options opt = parse_args(argc, argv);
    SharedCtx ctx;

    std::vector<std::string> files;
    {
        std::string err;
        if (!expand_inputs(opt.input, files, err)) { std::cerr << "Error: " << err << "\n"; return 1; }
    }

    // ---- Instrument names ----
    uint64_t secdef_defs = 0, capture_defs = 0;
    double def_scan_s = 0;
    if (!opt.secdef.empty() && !load_secdef(opt.secdef, ctx.sym_by_id, secdef_defs)) {
        std::cerr << "Error: cannot open secdef file " << opt.secdef << "\n";
        return 1;
    }
    if (opt.def_scan) {
        auto t0 = Clock::now();
        try {
            capture_defs = scan_definitions(files, opt.zstd_threads, opt.batch_bytes, opt.io, opt.threads, ctx.sym_by_id);
        } catch (const std::exception& e) {
            std::cerr << "Error: " << e.what() << "\n";
            return 1;
        }
        def_scan_s = ns_since(t0) / 1e9;
    }

    // ---- Symbols of interest ----
    if (opt.symbols_arg == "ALL") {
        ctx.all_symbols = true;
        std::cout << "Parsing all instruments" << std::endl;
    } else {
        std::vector<std::string> syms;
        if (!read_symbol_file(opt.symbols_arg, syms)) {
            std::cerr << "Error opening symbols of interest file " << opt.symbols_arg << "\n";
            return 1;
        }
        std::unordered_map<std::string, std::vector<int32_t>> ids_by_sym;
        for (auto& kv : ctx.sym_by_id) ids_by_sym[kv.second].push_back(kv.first);
        for (auto& s : syms) {
            auto it = ids_by_sym.find(s);
            if (it != ids_by_sym.end()) for (int32_t id : it->second) ctx.wanted_ids.insert(id);
            else if (all_digits(s)) ctx.wanted_ids.insert(static_cast<int32_t>(std::stol(s)));
            else std::cerr << "Warning: no instrument definition names " << s
                           << "; use its SecurityID or pass --secdef\n";
        }
        std::cout << "Read " << syms.size() << " symbols from the file (" << ctx.wanted_ids.size()
                  << " SecurityIDs)." << std::endl;
    }

    // ---- Outputs ----
    {
        std::ofstream idx(opt.prefix + ".txt", std::ios::binary);
        idx << opt.prefix + "_trd.csv" << "\n" << opt.prefix + "_prl.csv" << "\n";
    }
    std::FILE* trd_out = std::fopen((opt.prefix + "_trd.csv").c_str(), "wb");
    std::FILE* prl_out = std::fopen((opt.prefix + "_prl.csv").c_str(), "wb");
    if (!trd_out || !prl_out) { std::cerr << "Error: unable to open output files for " << opt.prefix << "\n"; return 1; }
    std::setvbuf(trd_out, nullptr, _IOFBF, 1 << 20);
    std::setvbuf(prl_out, nullptr, _IOFBF, 1 << 20);
    std::fputs("Packet Capture Time,Send Time,Message ID,Raw Timestamp,Tick Type,Symbol,Size,Price,Trade ID,"
               "Sale Condition,Security ID,Num Orders,Rpt Seq\n", trd_out);
    std::fputs("Packet Capture Time,Send Time,Message ID,Raw Timestamp,Tick Type,Symbol,Price,Size,Record Type,"
               "Flag,ASK,Security ID,Price Level,Num Orders,Book,Rpt Seq\n", prl_out);

    std::cout << "cme_parser_mt: " << files.size() << " input file(s), " << opt.threads << " worker threads, batch "
              << opt.batch_bytes << " bytes, pool " << opt.pool << ", " << ctx.sym_by_id.size()
              << " instrument names, --io " << io_mode_name(opt.io) << (opt.cpus.empty() ? "" : ", pinned")
              << std::endl;

    std::atomic<int> pin_failures{0};
    auto pin = [&](size_t slot) {
        if (opt.cpus.empty()) return;
        if (!plat::pin_this_thread(opt.cpus[slot % opt.cpus.size()])) pin_failures.fetch_add(1);
    };

    std::vector<std::unique_ptr<Batch>> pool;
    auto free_q = std::make_unique<BoundedQueue<Batch*>>(opt.pool);
    auto work_q = std::make_unique<BoundedQueue<Batch*>>(opt.pool);
    auto done_q = std::make_unique<BoundedQueue<Batch*>>(opt.pool);
    for (size_t i = 0; i < opt.pool; ++i) {
        pool.push_back(std::make_unique<Batch>());
        free_q->push(pool.back().get());
    }

    // Declared before the threads start and destroyed after they finish: batches may point
    // into memory it lends out (zero-copy input).
    std::unique_ptr<PcapInput> input;
    MsgNumbering numbering;

    auto fail = [&](std::exception_ptr e, const char* where) {
        {
            std::lock_guard<std::mutex> lk(ctx.error_m);
            if (!ctx.error) { ctx.error = e; ctx.error_where = where; }
        }
        ctx.failed.store(true, std::memory_order_relaxed);
        numbering.break_chain();   // no worker may wait for a batch that will never be numbered
        work_q->close();
        free_q->close();
    };

    std::vector<ThreadStats> stats(static_cast<size_t>(opt.threads) + 2);

    // ---- Writer ----
    uint64_t total_trd = 0, total_prl = 0, total_msgs = 0, total_mdp = 0, total_other = 0;
    uint64_t total_non_udp = 0, total_malformed = 0, gap_packets = 0, backwards = 0, batches_written = 0;
    std::unordered_map<uint64_t, uint32_t> chan_last;   // writer-only state
    std::thread writer([&] {
        pin(1);
        ThreadStats st;
        std::vector<Batch*> slots(opt.pool, nullptr);
        uint64_t next_write = 0;
        Batch* b = nullptr;
        try {
            while (done_q->pop(b, st.wait_ns)) {
                slots[b->seq % opt.pool] = b;
                while (Batch* nb = slots[next_write % opt.pool]) {
                    if (nb->seq != next_write) break;
                    slots[next_write % opt.pool] = nullptr;
                    auto t0 = Clock::now();
                    if ((!nb->trd.empty() && std::fwrite(nb->trd.data(), 1, nb->trd.size(), trd_out) != nb->trd.size()) ||
                        (!nb->prl.empty() && std::fwrite(nb->prl.data(), 1, nb->prl.size(), prl_out) != nb->prl.size()))
                        throw std::runtime_error("write to output CSV failed (disk full?)");
                    st.busy_ns += ns_since(t0);
                    total_trd += nb->trd_rows; total_prl += nb->prl_rows; total_msgs += nb->n_msgs;
                    total_mdp += nb->mdp_msgs; total_other += nb->other_schema_msgs;
                    total_non_udp += nb->non_udp; total_malformed += nb->malformed;
                    for (const ChanSeq& c : nb->chans) {   // stitch channel sequences across batches
                        gap_packets += c.missing;
                        backwards += c.backwards;
                        auto it = chan_last.find(c.key);
                        if (it != chan_last.end()) {
                            if (c.first > it->second + 1) gap_packets += c.first - it->second - 1;
                            else if (c.first <= it->second) ++backwards;
                        }
                        chan_last[c.key] = c.last;
                    }
                    ++st.batches;
                    ++next_write;
                    free_q->push(nb, st.wait_ns);
                }
            }
        } catch (...) {
            fail(std::current_exception(), "writer");
            while (done_q->pop(b, st.wait_ns)) {}
        }
        batches_written = next_write;
        stats[opt.threads + 1] = st;
    });

    // ---- Workers ----
    std::vector<std::thread> workers;
    for (unsigned w = 0; w < opt.threads; ++w) {
        workers.emplace_back([&, w] {
            pin(2 + w);
            ThreadStats st;
            Batch* b = nullptr;
            while (work_q->pop(b, st.wait_ns)) {
                if (ctx.failed.load(std::memory_order_relaxed)) break;
                try {
                    auto t0 = Clock::now();
                    b->expect_msgs = count_messages(*b);
                    st.busy_ns += ns_since(t0);
                    if (!numbering.take(b->seq, b->expect_msgs, b->first_msg_id, st.wait_ns)) break;
                    t0 = Clock::now();
                    decode_batch(*b, ctx);
                    b->hold.reset();   // the input is decoded: lend its memory back
                    st.busy_ns += ns_since(t0);
                    ++st.batches;
                } catch (...) {
                    fail(std::current_exception(), "worker");
                    break;
                }
                done_q->push(b, st.wait_ns);
            }
            stats[1 + w] = st;
        });
    }

    // ---- Reader (this thread) ----
    uint64_t total_packets = 0, input_bytes = 0, truncated_files = 0;
    pin(0);
    {
        ThreadStats st;
        try {
            input = std::make_unique<PcapInput>(files, opt.zstd_threads, opt.zstd_buffer_mb << 20, opt.io);
            PcapInput& in = *input;
            PcapInput::FileInfo fi;
            uint64_t next_seq = 0;
            bool stop = false;
            while (!stop && !ctx.failed.load(std::memory_order_relaxed) && in.next_file(fi)) {
                for (;;) {
                    Batch* b = nullptr;
                    if (!free_q->pop(b, st.wait_ns)) { stop = true; break; }
                    auto t0 = Clock::now();
                    BatchInput bi;
                    const bool got = in.next_batch(bi, b->raw, opt.batch_bytes);
                    st.busy_ns += ns_since(t0);
                    if (!got) { free_q->push(b, st.wait_ns); break; }
                    b->data = bi.data;
                    b->len = bi.len;
                    b->hold = std::move(bi.hold);
                    b->n_packets = bi.packets;
                    b->nsec = fi.nsec;
                    total_packets += bi.packets;
                    b->seq = next_seq++;
                    ++st.batches;
                    if (!work_q->push(b, st.wait_ns)) { stop = true; break; }
                }
                if (!stop && in.truncated_bytes()) {
                    ++truncated_files;
                    std::cerr << "Warning: " << fi.path << " ends in the middle of a pcap record; dropped the last "
                              << in.truncated_bytes() << " bytes (truncated capture?)\n";
                }
            }
            input_bytes = in.bytes_out();
        } catch (...) {
            fail(std::current_exception(), "reader");
        }
        stats[0] = st;
    }

    work_q->close();
    for (auto& t : workers) t.join();
    done_q->close();
    writer.join();
    for (auto& b : pool) b->hold.reset();   // batches left over after a failure
    input.reset();
    std::fclose(trd_out);
    std::fclose(prl_out);

    if (ctx.error) {
        try { std::rethrow_exception(ctx.error); }
        catch (const std::exception& e) { std::cerr << "Error (" << ctx.error_where << "): " << e.what() << "\n"; }
        catch (...) { std::cerr << "Error (" << ctx.error_where << "): unknown exception\n"; }
        return 1;
    }

    const double wall = ns_since(t_start) / 1e9;
    const double mb = input_bytes / 1e6;
    std::printf("Packets: %llu  messages: %llu (MDP3 %llu, other schemas %llu)  rows: trd %llu prl %llu  batches: %llu\n",
                (unsigned long long)total_packets, (unsigned long long)total_msgs, (unsigned long long)total_mdp,
                (unsigned long long)total_other, (unsigned long long)total_trd, (unsigned long long)total_prl,
                (unsigned long long)batches_written);
    std::printf("Channels: %zu  missing packets: %llu  out-of-order/duplicate packets: %llu  non-UDP frames: %llu  non-MDP UDP packets: %llu\n",
                chan_last.size(), (unsigned long long)gap_packets, (unsigned long long)backwards,
                (unsigned long long)total_non_udp, (unsigned long long)total_malformed);
    std::printf("Instrument names: %zu (secdef %llu, capture %llu; scan %.3f s)\n", ctx.sym_by_id.size(),
                (unsigned long long)secdef_defs, (unsigned long long)capture_defs, def_scan_s);
    std::printf("Wall: %.3f s  Input: %.1f MB  %.1f MB/s  %.0f msgs/s\n", wall, mb, mb / wall, total_msgs / wall);
    std::printf("Peak RSS: %.1f MB\n", plat::peak_rss_bytes() / 1e6);
    if (pin_failures.load()) std::printf("Warning: %d thread(s) could not be pinned (--cpus)\n", pin_failures.load());
    std::printf("%-10s %9s %9s %7s %8s\n", "thread", "busy_s", "wait_s", "wait%", "batches");
    auto row = [&](const char* name, const ThreadStats& s) {
        std::printf("%-10s %9.3f %9.3f %6.2f%% %8llu\n", name, s.busy_ns / 1e9, s.wait_ns / 1e9,
                    wall > 0 ? 100.0 * (s.wait_ns / 1e9) / wall : 0.0, (unsigned long long)s.batches);
    };
    row("reader", stats[0]);
    for (unsigned w = 0; w < opt.threads; ++w) {
        char name[24];
        std::snprintf(name, sizeof(name), "worker%u", w);
        row(name, stats[1 + w]);
    }
    row("writer", stats[opt.threads + 1]);
    return 0;
}
