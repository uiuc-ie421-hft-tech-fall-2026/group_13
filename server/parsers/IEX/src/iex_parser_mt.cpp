// iex_parser_mt.cpp: multithreaded IEX DEEP (IEX-TP v1) pcap parser.
//
// Output is byte-identical to iex_parser.cpp (same columns, same order, same formatting),
// so the two can be compared with a hash. Design: server/parsers/IEX/THREADING_DESIGN.md.
//
//   [reader] --work_q--> [worker x N] --done_q--> [writer] --free_q--> back to the reader
//
// - The reader (main thread) reads big chunks, cuts them at pcap record boundaries into
//   Batches, numbers them (seq) and queues them. It never decodes.
// - Each worker decodes a whole batch into that batch's own trd/prl strings. Workers share
//   nothing mutable: no shared counters, no shared output buffers.
// - The writer writes batches strictly in seq order (reorder buffer), so the output order is
//   exactly the file order, the same as the single-threaded parser.
// - A fixed pool of Batch objects bounds memory. The reader blocks when all of them are in
//   flight. Locks are taken a few times per batch (4 MiB), never per message.
//
// Usage: iex_parser_mt <input.pcap> <output_prefix> <ALL | symbols.txt>
//                      [--threads N] [--batch-bytes B] [--pool P] [--orig-decode]

#include <algorithm>
#include <atomic>
#include <charconv>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <exception>
#include <fstream>
#include <iostream>
#include <memory>
#include <mutex>
#include <stdexcept>
#include <string>
#include <string_view>
#include <thread>
#include <vector>
#include "../../../utils/logger.h"
#include "decode_messages.h"

namespace {

using Clock = std::chrono::steady_clock;

inline uint64_t ns_since(Clock::time_point t0) {
    return static_cast<uint64_t>(
        std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now() - t0).count());
}

constexpr size_t kPcapGlobalHeaderLen = 24;
constexpr size_t kPcapRecordHeaderLen = 16;
constexpr size_t kEthIpUdpLen = 14 + 20 + 8;   // the same fixed 42 bytes the baseline skips
constexpr size_t kIexHeaderLen = 40;

// ---------------------------------------------------------------------------------------
// Bounded MPMC queue: mutex plus two condition variables. Every queue in this program has
// capacity == pool size, so push() never actually blocks. Backpressure comes from free_q
// running empty. close() wakes everyone: push then fails, and pop drains what is left and
// then fails.
// alignas(64): each queue is its own heap object starting on its own cache line, so two
// queues' locks and indexes never share a line (false sharing). Fields used together under
// the lock are deliberately kept together.
// ---------------------------------------------------------------------------------------
template <class T>
class alignas(64) BoundedQueue {
public:
    explicit BoundedQueue(size_t capacity) : ring_(capacity) {}

    bool push(T v, uint64_t& wait_ns) {
        auto t0 = Clock::now();
        std::unique_lock<std::mutex> lk(m_);
        not_full_.wait(lk, [&] { return closed_ || count_ < ring_.size(); });
        if (closed_) { wait_ns += ns_since(t0); return false; }
        ring_[tail_] = v;
        tail_ = (tail_ + 1) % ring_.size();
        ++count_;
        lk.unlock();
        not_empty_.notify_one();
        wait_ns += ns_since(t0);
        return true;
    }

    bool pop(T& out, uint64_t& wait_ns) {
        auto t0 = Clock::now();
        std::unique_lock<std::mutex> lk(m_);
        not_empty_.wait(lk, [&] { return closed_ || count_ > 0; });
        if (count_ == 0) { wait_ns += ns_since(t0); return false; }   // closed and drained
        out = ring_[head_];
        head_ = (head_ + 1) % ring_.size();
        --count_;
        lk.unlock();
        not_full_.notify_one();
        wait_ns += ns_since(t0);
        return true;
    }

    void close() {
        { std::lock_guard<std::mutex> lk(m_); closed_ = true; }
        not_empty_.notify_all();
        not_full_.notify_all();
    }

private:
    alignas(64) std::mutex m_;
    std::condition_variable not_empty_, not_full_;
    std::vector<T> ring_;
    size_t head_ = 0, tail_ = 0, count_ = 0;
    bool closed_ = false;
};

// ---------------------------------------------------------------------------------------
// A batch of whole pcap records plus the output decoded from them. Only one thread owns a
// batch at a time: reader, then one worker, then the writer. The hand-offs go through a
// queue's mutex, which provides the happens-before ordering. Each Batch is a separate,
// 64-byte-aligned heap allocation, so two workers never write to the same cache line.
// ---------------------------------------------------------------------------------------
struct alignas(64) Batch {
    uint64_t seq = 0;
    std::vector<char> raw;      // pcap records (16-byte header + data); capacity is reused
    size_t raw_len = 0;         // valid bytes in raw
    uint64_t n_packets = 0;
    // Written by the worker:
    std::string trd, prl;       // CSV rows, capacity reused across recycles
    uint64_t n_msgs = 0;        // IEX messages decoded
    uint64_t trd_rows = 0, prl_rows = 0;
    // IEX sequence-number continuity, for the ordering and gap checks (output unaffected)
    bool has_seq = false;
    uint64_t first_seq = 0;     // first_msg_seq of the batch's first IEX packet
    uint64_t next_seq = 0;      // expected first_msg_seq of the packet after the batch
    uint64_t seq_gaps = 0;      // discontinuities found inside the batch
};

// Per-thread statistics. Each thread fills in a local copy and stores it into its own slot
// once at exit. alignas(64) keeps the slots on separate cache lines anyway.
struct alignas(64) ThreadStats {
    uint64_t busy_ns = 0;   // useful work (read+cut, decode, or fwrite)
    uint64_t wait_ns = 0;   // time inside queue push/pop (lock + blocking)
    uint64_t batches = 0;
};

// Read-mostly state shared by all threads.
struct SharedCtx {
    std::vector<std::string> symbols;   // read-only after startup
    bool all_symbols = false;           // read-only after startup
    alignas(64) std::atomic<bool> failed{false};   // own cache line; written at most once
    std::mutex error_m;
    std::exception_ptr error;           // the first error wins
    std::string error_where;
};

template <class T>
inline T load_le(const char* p) {   // unaligned little-endian load (x86 and ARM are LE)
    T v;
    std::memcpy(&v, p, sizeof(T));
    return v;
}

// Append an integer exactly as std::to_string would, without a temporary heap string.
template <class Int>
inline void append_int(std::string& out, Int v) {
    char buf[24];
    auto res = std::to_chars(buf, buf + sizeof(buf), v);
    out.append(buf, static_cast<size_t>(res.ptr - buf));
}

inline bool symbol_wanted(const SharedCtx& ctx, std::string_view sym) {
    if (ctx.all_symbols) return true;
    for (const std::string& s : ctx.symbols)
        if (s == sym) return true;
    return false;
}

// ---------------------------------------------------------------------------------------
// Fast formatter: no locks, no heap allocations. It produces the same bytes as
// decode_messages.cpp.
//
// Why it exists: with the original decode functions, adding threads made parsing SLOWER
// (16 threads: 82 s vs 11.5 s for 1 thread on the 1 GB slice), while queue wait stayed
// under 0.1%. On MinGW, std::to_string(double) goes through vsnprintf -> __pformat ->
// __gdtoa, whose big-integer allocator (Balloc) takes a process-wide lock. Each message
// also makes several short-lived heap strings. So every worker serialised on C runtime
// locks. std::to_chars (libstdc++'s Ryu) is lock-free and allocation-free, and it formats
// "%f" output (fixed, precision 6, correctly rounded) identically. The 1 GB-slice hash
// comparison confirms this.
// ---------------------------------------------------------------------------------------

// The baseline does string(raw, 8).substr(0, find(' ')): the first 8 bytes, cut at the
// first space.
inline std::string_view iex_symbol(const char* m) {
    const char* s = m + 10;
    size_t n = 8;
    for (size_t i = 0; i < 8; ++i)
        if (s[i] == ' ') { n = i; break; }
    return std::string_view(s, n);
}

// Append a double the way std::to_string(double) does ("%f").
inline void append_fixed6(std::string& out, double v) {
    char buf[400];   // enough for any double in fixed notation
    auto res = std::to_chars(buf, buf + sizeof(buf), v, std::chars_format::fixed, 6);
    out.append(buf, static_cast<size_t>(res.ptr - buf));
}

// The same strings and order as convert_trade_sale_condition_to_string()
inline void append_sale_conditions(std::string& out, char flags_char) {
    const int f = static_cast<int>(flags_char);
    bool first = true;
    auto add = [&](const char* s) {
        if (!first) out.push_back('|');
        out.append(s);
        first = false;
    };
    if (f & 0x80) add("INTERMARKET_SWEEP");
    if (f & 0x40) add("EXTENDED_HOURS"); else add("REGULAR_HOURS");
    if (f & 0x20) add("ODD_LOT");
    if (f & 0x10) add("TRADE_THROUGH_EXEMPT");
    if (f & 0x08) add("SINGLE_PRICE_CROSS");
}

inline void append_row_prefix(std::string& o, long long cap_ns, long long send_time) {
    append_int(o, cap_ns); o.push_back(',');
    append_int(o, send_time); o.push_back(',');
}

// Trade report 'T'. Mirrors parse_trade_report_message plus the row built in
// iex_parser.cpp. Returns true if a row was written.
inline bool emit_trade(std::string& o, const char* m, const SharedCtx& ctx,
                       long long cap_ns, long long send_time) {
    const std::string_view sym = iex_symbol(m);
    if (!symbol_wanted(ctx, sym)) return false;   // filter BEFORE formatting
    const char flags = m[1];
    const unsigned long long ts_raw = load_le<unsigned long long>(m + 2);
    const unsigned int size = load_le<unsigned int>(m + 18);
    const unsigned long long price_raw = load_le<unsigned long long>(m + 22);
    const unsigned long long trade_id = load_le<unsigned long long>(m + 30);
    const double price = static_cast<double>(price_raw) * 1e-4;

    append_row_prefix(o, cap_ns, send_time);
    append_int(o, ts_raw); o.append(",T,", 3);
    o.append(sym.data(), sym.size()); o.push_back(',');
    append_int(o, size); o.push_back(',');
    append_fixed6(o, price); o.push_back(',');
    append_int(o, trade_id); o.push_back(',');
    append_sale_conditions(o, flags);
    o.push_back('\n');
    return true;
}

// Price level update '8' (buy, side flag 0) or '5' (sell, side flag 1). Mirrors
// parse_price_level_update, including its quirk of reading the price as a 4-byte int32.
inline bool emit_prl(std::string& o, const char* m, size_t mlen, char side, const SharedCtx& ctx,
                     long long cap_ns, long long send_time) {
    const char event_flags = m[1];
    if (event_flags != '\x00' && event_flags != '\x01') {
        // Rare error path: let the original function print and log the error. It returns
        // ("", ""), and the baseline still writes a row with an empty field if "" passes
        // the filter.
        std::pair<std::string, std::string> pm = parse_price_level_update(m, mlen);
        if (!symbol_wanted(ctx, pm.second)) return false;
        append_row_prefix(o, cap_ns, send_time);
        o.append(pm.first); o.push_back(',');
        o.push_back(side); o.push_back('\n');
        return true;
    }
    const std::string_view sym = iex_symbol(m);
    if (!symbol_wanted(ctx, sym)) return false;   // filter BEFORE formatting
    const uint64_t ts_raw = load_le<uint64_t>(m + 2);
    const uint32_t size = load_le<uint32_t>(m + 18);
    const int32_t price_raw = load_le<int32_t>(m + 22);
    const double price = price_raw * 1e-4;

    append_row_prefix(o, cap_ns, send_time);
    append_int(o, ts_raw); o.append(",PRL,", 5);
    o.append(sym.data(), sym.size()); o.push_back(',');
    append_fixed6(o, price); o.push_back(',');
    append_int(o, size); o.push_back(',');
    o.push_back(size == 0 ? 'Z' : 'R'); o.push_back(',');
    o.push_back(event_flags == '\x01' ? '1' : '0'); o.push_back(',');
    o.push_back(side); o.push_back('\n');
    return true;
}

// ---------------------------------------------------------------------------------------
// Decode one batch. This mirrors iex_parser.cpp read_packet / parse_iex_payload /
// parse_iex_message, but walks the batch with pointers instead of copying each packet, IEX
// header, message block and message into its own vector.
// ---------------------------------------------------------------------------------------
void decode_batch(Batch& b, const SharedCtx& ctx, bool orig_decode) {
    b.trd.clear();
    b.prl.clear();
    uint64_t n_msgs = 0, trd_rows = 0, prl_rows = 0, gaps = 0;
    bool has_seq = false;
    uint64_t first_seq = 0, expect_seq = 0;

    const char* p = b.raw.data();
    const char* const end = p + b.raw_len;
    while (p < end) {   // the reader guarantees that only whole records are present
        const uint32_t ts_sec = load_le<uint32_t>(p + 0);
        const uint32_t ts_usec = load_le<uint32_t>(p + 4);
        const uint32_t incl_len = load_le<uint32_t>(p + 8);
        const char* rec = p + kPcapRecordHeaderLen;
        p = rec + incl_len;

        // Same expression and types as the baseline: double arithmetic converted to uint64_t,
        // later printed as a long long. Needed for byte-identical timestamps.
        const uint64_t cap_ns_u = (ts_sec * 1e9) + (ts_usec * 1e3);
        const long long cap_ns = static_cast<long long>(cap_ns_u);

        // The baseline desyncs on a record shorter than the 42-byte Eth/IP/UDP header. Here
        // it is skipped instead. It does not occur in real IEX captures.
        if (incl_len < kEthIpUdpLen) continue;

        const char* payload = rec + kEthIpUdpLen;
        const size_t payload_size = incl_len - kEthIpUdpLen;
        if (payload_size < kIexHeaderLen)
            throw std::runtime_error("Invalid parser state; the length of UDP packet payload should be forty plus the payload_len within IEX header");

        const uint16_t payload_len = load_le<uint16_t>(payload + 12);
        const uint16_t message_count = load_le<uint16_t>(payload + 14);
        const uint64_t first_msg_seq = load_le<uint64_t>(payload + 24);
        const long long send_time = load_le<long long>(payload + 32);

        if (payload_size != static_cast<size_t>(payload_len) + kIexHeaderLen)
            throw std::runtime_error("Invalid parser state; the length of UDP packet payload should be forty plus the payload_len within IEX header");

        // Sequence continuity: each packet's first_msg_seq should equal the previous
        // packet's first_msg_seq + message_count.
        if (!has_seq) { has_seq = true; first_seq = first_msg_seq; }
        else if (first_msg_seq != expect_seq) ++gaps;
        expect_seq = first_msg_seq + message_count;

        const char* msgs = payload + kIexHeaderLen;
        size_t off = 0;
        for (size_t i = 0; i < message_count; ++i) {
            if (off + 2 > payload_len)
                throw std::runtime_error("Invalid parser state; cur_offset after parsing all messages within packet should be equal to IEX header reported payload_len");
            const size_t mlen = load_le<uint16_t>(msgs + off);
            const char* m = msgs + off + 2;
            off += 2 + mlen;
            if (off > payload_len)
                throw std::runtime_error("Invalid parser state; cur_offset after parsing all messages within packet should be equal to IEX header reported payload_len");
            ++n_msgs;
            if (mlen == 0) continue;

            const char type = m[0];
            if (!orig_decode) {
                if (type == 'T') {
                    trd_rows += emit_trade(b.trd, m, ctx, cap_ns, send_time);
                } else if (type == '8' || type == '5') {
                    prl_rows += emit_prl(b.prl, m, mlen, type == '8' ? '0' : '1', ctx, cap_ns, send_time);
                }
                continue;
            }
            // --orig-decode: the original decode_messages.cpp functions, kept for comparison
            if (type == 'T') {
                std::pair<std::string, std::string> pm = parse_trade_report_message(m, mlen);
                if (symbol_wanted(ctx, pm.second)) {
                    std::string& o = b.trd;
                    append_int(o, cap_ns); o.push_back(',');
                    append_int(o, send_time); o.push_back(',');
                    o.append(pm.first); o.push_back('\n');
                    ++trd_rows;
                }
            } else if (type == '8' || type == '5') {   // '8' = buy side (0), '5' = sell side (1)
                std::pair<std::string, std::string> pm = parse_price_level_update(m, mlen);
                if (symbol_wanted(ctx, pm.second)) {
                    std::string& o = b.prl;
                    append_int(o, cap_ns); o.push_back(',');
                    append_int(o, send_time); o.push_back(',');
                    o.append(pm.first); o.push_back(',');
                    o.push_back(type == '8' ? '0' : '1'); o.push_back('\n');
                    ++prl_rows;
                }
            }
        }
        if (off != payload_len)
            throw std::runtime_error("Invalid parser state; cur_offset after parsing all messages within packet should be equal to IEX header reported payload_len");
    }

    b.n_msgs = n_msgs;
    b.trd_rows = trd_rows;
    b.prl_rows = prl_rows;
    b.has_seq = has_seq;
    b.first_seq = first_seq;
    b.next_seq = expect_seq;
    b.seq_gaps = gaps;
}

struct Options {
    std::string input, prefix, symbols_arg;
    unsigned threads = 0;
    size_t batch_bytes = 4u << 20;
    size_t pool = 0;
    uint64_t max_packets = 1000000000ULL;   // the same cap as iex_parser.cpp main()
    bool orig_decode = false;               // use decode_messages.cpp (takes CRT locks; doesn't scale)
};

[[noreturn]] void usage(const char* argv0) {
    std::cerr << "Usage: " << argv0
              << " <input.pcap> <output_prefix> <ALL | symbols.txt>"
                 " [--threads N] [--batch-bytes B] [--pool P] [--orig-decode]\n"
                 "  --threads N      decode worker threads (default: min(8, hardware threads))\n"
                 "  --batch-bytes B  input bytes per batch (default 4194304)\n"
                 "  --pool P         Batch objects in flight (default 2*N+4, minimum N+2)\n"
                 "  --orig-decode    format with the original decode_messages.cpp functions\n"
                 "                   (same output; does not scale; kept for comparison)\n";
    std::exit(2);
}

Options parse_args(int argc, char* argv[]) {
    if (argc < 4) usage(argv[0]);
    Options o;
    o.input = argv[1];
    o.prefix = argv[2];
    o.symbols_arg = argv[3];
    for (int i = 4; i < argc; ++i) {
        std::string a = argv[i];
        auto next = [&]() -> unsigned long long {
            if (i + 1 >= argc) usage(argv[0]);
            try { return std::stoull(argv[++i]); } catch (...) { usage(argv[0]); }
        };
        if (a == "--threads" || a == "-j") o.threads = static_cast<unsigned>(next());
        else if (a == "--batch-bytes") o.batch_bytes = static_cast<size_t>(next());
        else if (a == "--pool") o.pool = static_cast<size_t>(next());
        else if (a == "--orig-decode") o.orig_decode = true;
        else usage(argv[0]);
    }
    // Default 8: on the 1 GB slice, throughput plateaus at 4-8 workers (AC power). Past that,
    // the single reader is the limit (workers wait for batches) and more threads only add memory.
    // See THREADING_DESIGN.md, Results.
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
    Log logger;

    // ---- Symbols: same loading logic as iex_parser.cpp ----
    if (opt.symbols_arg == "ALL") {
        std::cout << "Parsing all symbols" << std::endl;
        ctx.all_symbols = true;
    } else {
        std::fstream symbols_file(opt.symbols_arg, std::ios::in);
        if (!symbols_file.is_open()) {
            std::cerr << "Error opening symbols of interest file " << opt.symbols_arg << "\n";
            return 1;
        }
        std::string line;
        while (std::getline(symbols_file, line)) {
            // Strip a CR from CRLF files. Windows text-mode streams already do this, but on
            // Linux "AAPL\r" would match nothing. git's autocrlf checks sym.txt out with CRLF on
            // Windows, and the Vagrant VM shares that folder. (The original iex_parser.cpp has
            // this bug on Linux.)
            if (!line.empty() && line.back() == '\r') line.pop_back();
            ctx.symbols.push_back(line);
        }
        std::cout << "Read " << ctx.symbols.size() << " symbols from the file.\n";
    }

    // ---- Input: check that it is classic microsecond pcap over Ethernet ----
    std::FILE* in = std::fopen(opt.input.c_str(), "rb");
    if (!in) { std::cerr << "Error: Unable to open file " << opt.input << "\n"; return 1; }
    std::setvbuf(in, nullptr, _IONBF, 0);   // we always read big chunks; skip stdio's copy
    unsigned char gh[kPcapGlobalHeaderLen];
    if (std::fread(gh, 1, sizeof(gh), in) != sizeof(gh)) {
        std::cerr << "Error: " << opt.input << " is too short to be a pcap file\n";
        return 1;
    }
    const uint32_t magic = load_le<uint32_t>(reinterpret_cast<const char*>(gh));
    if (magic != 0xa1b2c3d4u) {
        if (magic == 0x0a0d0d0au)
            std::cerr << "Error: " << opt.input << " is pcapng. Convert it first: editcap -F pcap <in> <out>\n";
        else if (magic == 0xa1b23c4du)
            std::cerr << "Error: " << opt.input << " is nanosecond pcap; the parser expects microsecond pcap (editcap -F pcap)\n";
        else
            std::cerr << "Error: " << opt.input << " is not a little-endian classic pcap file (magic 0x"
                      << std::hex << magic << std::dec << ")\n";
        return 1;
    }
    const uint32_t linktype = load_le<uint32_t>(reinterpret_cast<const char*>(gh) + 20);
    if (linktype != 1) {
        std::cerr << "Error: link type " << linktype << " is not Ethernet (1); the 42-byte header skip would be wrong\n";
        return 1;
    }

    // ---- Outputs: the same files, headers and index file as iex_parser.cpp ----
    {
        std::ofstream idx(opt.prefix + ".txt", std::ios::binary);
        idx << opt.prefix + "_trd.csv" << std::endl;
        idx << opt.prefix + "_prl.csv" << std::endl;
    }
    std::FILE* trd_out = std::fopen((opt.prefix + "_trd.csv").c_str(), "wb");
    std::FILE* prl_out = std::fopen((opt.prefix + "_prl.csv").c_str(), "wb");
    if (!trd_out || !prl_out) { std::cerr << "Error: unable to open output files for " << opt.prefix << "\n"; return 1; }
    std::setvbuf(trd_out, nullptr, _IOFBF, 1 << 20);
    std::setvbuf(prl_out, nullptr, _IOFBF, 1 << 20);
    std::fputs("Packet Capture Time,Send Time,Message ID,Raw Timestamp,Tick Type,Symbol,Size,Price,Trade ID,Sale Condition\n", trd_out);
    std::fputs("Packet Capture Time,Send Time,Message ID,Raw Timestamp,Tick Type,Symbol,Price,Size,Record Type,Flag,ASK\n", prl_out);

    logger.write("Started parsing (multithreaded)");
    std::cout << "iex_parser_mt: " << opt.threads << " worker threads, batch " << opt.batch_bytes
              << " bytes, pool " << opt.pool << " batches"
              << (opt.orig_decode ? ", original decode" : ", fast decode") << std::endl;

    // ---- Pool and queues ----
    std::vector<std::unique_ptr<Batch>> pool;
    pool.reserve(opt.pool);
    auto free_q = std::make_unique<BoundedQueue<Batch*>>(opt.pool);
    auto work_q = std::make_unique<BoundedQueue<Batch*>>(opt.pool);
    auto done_q = std::make_unique<BoundedQueue<Batch*>>(opt.pool);
    {
        uint64_t ignore = 0;
        for (size_t i = 0; i < opt.pool; ++i) {
            pool.push_back(std::make_unique<Batch>());
            free_q->push(pool.back().get(), ignore);
        }
    }

    // Record the first error and shut the pipeline down. The writer recycles nothing after
    // this, so close free_q too, or the reader could block forever waiting for a batch.
    auto fail = [&](std::exception_ptr e, const char* where) {
        {
            std::lock_guard<std::mutex> lk(ctx.error_m);
            if (!ctx.error) { ctx.error = e; ctx.error_where = where; }
        }
        ctx.failed.store(true, std::memory_order_relaxed);
        work_q->close();
        free_q->close();
    };

    // Slot 0 = reader, 1..N = workers, N+1 = writer
    std::vector<ThreadStats> stats(static_cast<size_t>(opt.threads) + 2);

    // ---- Writer ----
    uint64_t total_trd_rows = 0, total_prl_rows = 0, total_msgs = 0, total_seq_gaps = 0;
    uint64_t batches_written = 0;
    std::thread writer([&] {
        ThreadStats st;
        std::vector<Batch*> slots(opt.pool, nullptr);
        uint64_t next_write = 0;
        bool have_prev_seq = false;
        uint64_t prev_next_seq = 0;
        Batch* b = nullptr;
        try {
            while (done_q->pop(b, st.wait_ns)) {
                slots[b->seq % opt.pool] = b;
                // Write every batch that is now next in sequence
                while (Batch* nb = slots[next_write % opt.pool]) {
                    if (nb->seq != next_write) break;   // impossible by the pool bound; defensive
                    slots[next_write % opt.pool] = nullptr;
                    auto t0 = Clock::now();
                    if ((!nb->trd.empty() && std::fwrite(nb->trd.data(), 1, nb->trd.size(), trd_out) != nb->trd.size()) ||
                        (!nb->prl.empty() && std::fwrite(nb->prl.data(), 1, nb->prl.size(), prl_out) != nb->prl.size()))
                        throw std::runtime_error("write to output CSV failed (disk full?)");
                    st.busy_ns += ns_since(t0);
                    total_trd_rows += nb->trd_rows;
                    total_prl_rows += nb->prl_rows;
                    total_msgs += nb->n_msgs;
                    total_seq_gaps += nb->seq_gaps;
                    if (nb->has_seq) {   // continuity across the batch boundary
                        if (have_prev_seq && nb->first_seq != prev_next_seq) ++total_seq_gaps;
                        have_prev_seq = true;
                        prev_next_seq = nb->next_seq;
                    }
                    ++st.batches;
                    ++next_write;
                    free_q->push(nb, st.wait_ns);   // fails harmlessly once closed
                }
            }
        } catch (...) {
            fail(std::current_exception(), "writer");
            while (done_q->pop(b, st.wait_ns)) {}   // keep draining so the shutdown completes
        }
        batches_written = next_write;
        stats[opt.threads + 1] = st;
    });

    // ---- Workers ----
    std::vector<std::thread> workers;
    workers.reserve(opt.threads);
    for (unsigned w = 0; w < opt.threads; ++w) {
        workers.emplace_back([&, w] {
            ThreadStats st;
            Batch* b = nullptr;
            while (work_q->pop(b, st.wait_ns)) {
                if (ctx.failed.load(std::memory_order_relaxed)) break;
                try {
                    auto t0 = Clock::now();
                    decode_batch(*b, ctx, opt.orig_decode);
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
    uint64_t total_packets = 0, input_bytes = kPcapGlobalHeaderLen, dropped_tail_bytes = 0;
    {
        ThreadStats st;
        std::vector<char> carry;   // a partial record left over from the previous chunk
        // The baseline parses max_packets + 1 packets before it stops (it checks after
        // parsing), so do the same.
        const uint64_t packet_limit = opt.max_packets + 1;
        bool eof = false, limit_hit = false;
        uint64_t next_seq = 0;
        try {
            while (!eof && !limit_hit && !ctx.failed.load(std::memory_order_relaxed)) {
                Batch* b = nullptr;
                if (!free_q->pop(b, st.wait_ns)) break;   // closed after a failure
                auto t0 = Clock::now();

                // Fill the batch: the carried-over bytes, then a fresh chunk.
                size_t len = carry.size();
                size_t want = len + opt.batch_bytes;
                if (b->raw.size() < want) b->raw.resize(want);
                if (len) std::memcpy(b->raw.data(), carry.data(), len);
                carry.clear();

                uint64_t packets = 0;
                size_t cut = 0;   // end of the last complete record
                for (;;) {
                    size_t got = std::fread(b->raw.data() + len, 1, b->raw.size() - len, in);
                    input_bytes += got;
                    len += got;
                    if (got == 0) eof = true;
                    // Walk the record headers and advance cut past each complete record.
                    while (cut + kPcapRecordHeaderLen <= len) {
                        uint32_t incl = load_le<uint32_t>(b->raw.data() + cut + 8);
                        size_t rec_end = cut + kPcapRecordHeaderLen + incl;
                        if (rec_end > len) break;
                        cut = rec_end;
                        if (total_packets + ++packets >= packet_limit) { limit_hit = true; break; }
                    }
                    // Done if the batch has at least one record, or the input ended. Otherwise a
                    // single record is bigger than the buffer, so grow it and read more.
                    if (cut > 0 || eof || limit_hit) break;
                    size_t need = kPcapRecordHeaderLen;
                    if (len >= kPcapRecordHeaderLen)
                        need += load_le<uint32_t>(b->raw.data() + 8);
                    b->raw.resize(std::max(need, len + opt.batch_bytes));
                }

                if (!limit_hit && cut < len) carry.assign(b->raw.data() + cut, b->raw.data() + len);
                b->raw_len = cut;
                b->n_packets = packets;
                total_packets += packets;
                st.busy_ns += ns_since(t0);

                if (cut == 0) { free_q->push(b, st.wait_ns); break; }   // nothing complete left
                b->seq = next_seq++;
                ++st.batches;
                if (!work_q->push(b, st.wait_ns)) break;
            }
            if (eof && !carry.empty()) {
                dropped_tail_bytes = carry.size();
                std::cerr << "Warning: input ends in the middle of a pcap record; dropped the last "
                          << dropped_tail_bytes << " bytes (truncated capture?)\n";
            }
        } catch (...) {
            fail(std::current_exception(), "reader");
        }
        stats[0] = st;
    }
    std::fclose(in);

    work_q->close();
    for (auto& t : workers) t.join();
    done_q->close();
    writer.join();

    std::fclose(trd_out);
    std::fclose(prl_out);

    if (ctx.error) {
        try { std::rethrow_exception(ctx.error); }
        catch (const std::exception& e) {
            std::cerr << "Error (" << ctx.error_where << "): " << e.what() << "\n";
            logger.write(std::string("Error: ") + e.what());
        } catch (...) {
            std::cerr << "Error (" << ctx.error_where << "): unknown exception\n";
        }
        return 1;
    }

    // ---- Summary ----
    const double wall = ns_since(t_start) / 1e9;
    const double mb = input_bytes / 1e6;
    std::printf("Packets: %llu  IEX messages: %llu  rows: trd %llu prl %llu  batches: %llu\n",
                (unsigned long long)total_packets, (unsigned long long)total_msgs,
                (unsigned long long)total_trd_rows, (unsigned long long)total_prl_rows,
                (unsigned long long)batches_written);
    std::printf("Wall: %.3f s  Input: %.1f MB  %.1f MB/s  %.0f msgs/s  IEX sequence gaps: %llu\n",
                wall, mb, mb / wall, total_msgs / wall, (unsigned long long)total_seq_gaps);
    std::printf("%-10s %9s %9s %7s %8s\n", "thread", "busy_s", "wait_s", "wait%", "batches");
    auto row = [&](const char* name, const ThreadStats& s) {
        double busy = s.busy_ns / 1e9, wait = s.wait_ns / 1e9;
        std::printf("%-10s %9.3f %9.3f %6.2f%% %8llu\n", name, busy, wait,
                    wall > 0 ? 100.0 * wait / wall : 0.0, (unsigned long long)s.batches);
    };
    row("reader", stats[0]);
    for (unsigned w = 0; w < opt.threads; ++w) {
        char name[24];   // "worker" + up to 10 digits; 16 tripped -Wformat-truncation on gcc 13.5
        std::snprintf(name, sizeof(name), "worker%u", w);
        row(name, stats[1 + w]);
    }
    row("writer", stats[opt.threads + 1]);
    logger.write("Finished parsing (multithreaded)");
    return 0;
}
