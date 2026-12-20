// nasdaq_parser_mt.cpp: multithreaded NASDAQ TotalView-ITCH 5.0 (MoldUDP64) pcap parser.
//
// It writes the same two files as the IEX parser (server/parsers/IEX/src/iex_parser_mt.cpp),
// with the same leading columns, so the team's tools that read the IEX CSVs also read these:
//   <prefix>_trd.csv  trades: executions (E, C), hidden-order trades (P), crosses (Q)
//   <prefix>_prl.csv  price levels: one row each time the total displayed size at a price
//                     changes (what IEX DEEP sends directly), rebuilt here from ITCH's
//                     order-by-order messages (A, F, E, C, X, D, U)
//   <prefix>.txt      the two file names
// Column meanings: server/parsers/NASDAQ_ITCH/PARSER.md.
//
// Threading. Unlike IEX and CME, ITCH messages are not independent: an execution, cancel or
// delete names an earlier order only by its reference number, so the parser has to keep
// every live order. That state is split by stock: worker w owns the stocks whose locate code
// satisfies locate % N == w, and keeps their orders and price levels in its own hash tables
// (no sharing, no locks). Every ITCH message carries its stock locate, so each worker can
// tell which messages are its own.
//
//   [reader] --batch--> [indexer x K]          parse the batch once: each message's shard
//            --batch--> worker queue 0..N-1   every worker sees every batch, in order, waits
//                                             for its index, and handles only its own
//                                             stocks' messages
//            last worker to finish a batch --merge_q--> [merger x M]
//            merger: N per-worker outputs -> one, in feed (message) order --done_q--> [writer]
//
// Each output row records the index of the message that produced it, so the merge restores
// the exact feed order and the output is byte-identical whatever the thread count.
//
// Usage: nasdaq_parser_mt <input> <output_prefix> <ALL | symbols.txt> [options]   (--help)

#include <array>
#include <fstream>
#include <iostream>
#include <unordered_set>
#include "../../common/mt_common.h"

using namespace mt;

namespace {

constexpr size_t kMoldHeader = 20;   // session[10], sequence u64, message count u16 (big-endian)
constexpr unsigned kMaxLocate = 65536;

// ---------------------------------------------------------------------------------------
// Open-addressing hash map, uint64 keys, linear probing, backward-shift deletion (no
// tombstones, so heavy add/delete churn never degrades it). One per worker: never shared.
// ---------------------------------------------------------------------------------------
template <class V>
class FlatMap {
public:
    static constexpr uint64_t kEmpty = ~0ull;
    explicit FlatMap(unsigned log2cap = 16) { reset(log2cap); }

    void reset(unsigned log2cap = 16) {
        bits_ = log2cap;
        slots_.assign(size_t(1) << bits_, Slot{kEmpty, V{}});
        mask_ = slots_.size() - 1;
        size_ = 0;
    }
    size_t size() const { return size_; }

    V* find(uint64_t k) {
        for (size_t i = home(k);; i = (i + 1) & mask_) {
            Slot& s = slots_[i];
            if (s.key == k) return &s.val;
            if (s.key == kEmpty) return nullptr;
        }
    }
    // Returns the value for k, inserting V{} if absent (added = true).
    V& get_or_add(uint64_t k, bool& added) {
        if ((size_ + 1) * 2 > slots_.size()) grow();
        for (size_t i = home(k);; i = (i + 1) & mask_) {
            Slot& s = slots_[i];
            if (s.key == k) { added = false; return s.val; }
            if (s.key == kEmpty) { s.key = k; s.val = V{}; ++size_; added = true; return s.val; }
        }
    }
    bool erase(uint64_t k) {
        size_t i = home(k);
        for (;; i = (i + 1) & mask_) {
            if (slots_[i].key == k) break;
            if (slots_[i].key == kEmpty) return false;
        }
        for (size_t j = i;;) {   // shift later entries of the probe run back into the hole
            j = (j + 1) & mask_;
            if (slots_[j].key == kEmpty) break;
            const size_t h = home(slots_[j].key);
            const bool stays = (i <= j) ? (i < h && h <= j) : (i < h || h <= j);
            if (!stays) { slots_[i] = slots_[j]; i = j; }
        }
        slots_[i].key = kEmpty;
        --size_;
        return true;
    }

private:
    struct Slot { uint64_t key; V val; };
    size_t home(uint64_t k) const { return static_cast<size_t>((k * 0x9E3779B97F4A7C15ull) >> (64 - bits_)); }
    void grow() {
        std::vector<Slot> old;
        old.swap(slots_);
        reset(bits_ + 1);
        for (const Slot& s : old) {
            if (s.key == kEmpty) continue;
            for (size_t i = home(s.key);; i = (i + 1) & mask_)
                if (slots_[i].key == kEmpty) { slots_[i] = s; ++size_; break; }
        }
    }
    std::vector<Slot> slots_;
    size_t mask_ = 0, size_ = 0;
    unsigned bits_ = 16;
};

struct Order { uint32_t price = 0, shares = 0; uint16_t locate = 0; uint8_t side = 0; };   // side 1 = sell
struct Level { uint64_t shares = 0; uint32_t orders = 0; };

inline uint64_t level_key(uint16_t locate, uint8_t side, uint32_t price) {
    return (uint64_t(locate) << 33) | (uint64_t(side) << 32) | price;
}

// ---------------------------------------------------------------------------------------
// Book state, split into virtual shards. Stock locate L belongs to virtual shard L % 256;
// each virtual shard holds the orders and price levels of its stocks in its own hash tables.
// At any moment exactly one worker owns a virtual shard and is the only thread touching it.
// Ownership changes only at a rebalance barrier between batches (all workers stopped), so
// moving a shard to another worker is just a pointer handoff: no orders are copied.
//
// Why: trading activity is very uneven (QQQ alone is 3% of messages). With a fixed
// locate % N split, one worker drew 1.8x the average load at N = 8 and set the pace. The
// rebalance moves virtual shards from the busiest worker to the least busy one, using each
// shard's recent message count. The output can't change: rows are merged by message index,
// whoever produced them.
// ---------------------------------------------------------------------------------------
constexpr unsigned kVShards = 256;

struct alignas(64) VShard {
    FlatMap<Order> orders{12};
    FlatMap<Level> levels{10};
    uint64_t load = 0;   // messages handled since the last rebalance (decayed)
    void reset() { orders.reset(12); levels.reset(10); }
};

class Balance {
    const unsigned n_;
public:
    explicit Balance(unsigned n) : n_(n), owner(kVShards) {
        for (unsigned v = 0; v < kVShards; ++v) {
            vs.push_back(std::make_unique<VShard>());
            owner[v] = static_cast<uint16_t>(v % n);
        }
    }
    std::vector<std::unique_ptr<VShard>> vs;
    std::vector<uint16_t> owner;   // read by all workers between barriers, written only at one
    uint64_t rebalances = 0, moves = 0;

    // Every worker calls this before a batch marked for rebalancing. The last one to arrive
    // moves shards; the rest wait. Returns false if the run is failing (barrier broken).
    bool arrive() {
        std::unique_lock<std::mutex> lk(m_);
        if (broken_) return false;
        const uint64_t g = gen_;
        if (++arrived_ == n_) {
            rebalance();
            arrived_ = 0;
            ++gen_;
            cv_.notify_all();
            return true;
        }
        cv_.wait(lk, [&] { return gen_ != g || broken_; });
        return !broken_;
    }
    void break_barrier() {
        { std::lock_guard<std::mutex> lk(m_); broken_ = true; }
        cv_.notify_all();
    }

private:
    // Greedy: repeatedly move, from the busiest worker to the least busy, the shard whose
    // load best halves the gap between them. Few moves per rebalance, so most shards stay
    // where their data is already in cache.
    void rebalance() {
        ++rebalances;
        std::vector<uint64_t> w(n_, 0);
        for (unsigned v = 0; v < kVShards; ++v) w[owner[v]] += vs[v]->load;
        for (unsigned step = 0; step < 2 * n_; ++step) {
            const unsigned a = static_cast<unsigned>(std::max_element(w.begin(), w.end()) - w.begin());
            const unsigned b = static_cast<unsigned>(std::min_element(w.begin(), w.end()) - w.begin());
            const uint64_t gap = w[a] - w[b];
            unsigned best = kVShards;
            uint64_t best_err = UINT64_MAX;
            for (unsigned v = 0; v < kVShards; ++v) {
                const uint64_t l = vs[v]->load;
                if (owner[v] != a || l == 0 || l >= gap) continue;   // moving it must lower the max
                const uint64_t err = l * 2 > gap ? l * 2 - gap : gap - l * 2;
                if (err < best_err) { best_err = err; best = v; }
            }
            if (best == kVShards || gap * 20 < w[a]) break;   // nothing useful, or within 5%
            owner[best] = static_cast<uint16_t>(b);
            w[a] -= vs[best]->load;
            w[b] += vs[best]->load;
            ++moves;
        }
        for (auto& s : vs) s->load /= 2;   // keep some history, favour recent activity
    }

    std::mutex m_;
    std::condition_variable cv_;
    unsigned arrived_ = 0;
    uint64_t gen_ = 0;
    bool broken_ = false;
};

// ---------------------------------------------------------------------------------------
// Batches
// ---------------------------------------------------------------------------------------
// One worker's rows for one batch. key[i] = index (within the batch) of the message that
// produced row i; end[i] = where row i ends in the text. Separate 64-byte-aligned heap
// object per worker, so workers never write to the same cache line.
struct alignas(64) ShardOut {
    std::string trd, prl;
    std::vector<uint32_t> trd_key, trd_end, prl_key, prl_end;
    void clear() {
        trd.clear(); prl.clear();
        trd_key.clear(); trd_end.clear(); prl_key.clear(); prl_end.clear();
    }
};

struct alignas(64) Batch {
    uint64_t seq = 0;
    std::vector<char> raw;                 // the records, when they are copied (see PcapInput)
    const char* data = nullptr;            // the records: into raw, or into memory held by `hold`
    size_t len = 0;
    std::shared_ptr<const void> hold;      // zero-copy input; released by the last worker to finish
    uint64_t n_packets = 0;
    bool nsec = false;
    bool rebalance = false;                       // workers meet at the rebalance barrier first
    std::vector<std::unique_ptr<ShardOut>> out;   // one per worker
    // Message index, built once per batch by an indexer thread (Shard::index_batch) so the
    // workers don't each parse every packet. Used only if ix_ok: one feed address, one
    // session, no malformed blocks or short messages. Otherwise the workers walk the packets.
    struct IxPacket { int64_t cap_ns; uint64_t seq; uint32_t first_idx; };
    std::vector<uint8_t> ix_vs;      // per message: virtual shard (locate % 256)
    std::vector<uint32_t> ix_off;    // per message: offset of its length prefix in data
    std::vector<uint32_t> ix_pkt;    // per message: its packet in ix_pkts
    std::vector<IxPacket> ix_pkts;   // packets carrying messages (not heartbeats)
    std::vector<uint32_t> ix_dir;    // the stock directory (R) messages, by message index
    bool ix_ok = false;
    bool ix_has_seq = false;         // some packet is MoldUDP64 (ix_feed_*, ix_session are set)
    uint32_t ix_feed_ip = 0;
    uint16_t ix_feed_port = 0;
    char ix_session[10] = {};
    int64_t ix_cap_lo = 0, ix_cap_hi = 0;   // capture time range of ix_pkts
    alignas(64) std::atomic<bool> indexed{false};
    alignas(64) std::atomic<unsigned> pending{0};  // workers still to finish this batch
    // Whole-feed figures, written by the indexer, or by worker 0 when the batch isn't indexed:
    alignas(64) uint64_t n_msgs = 0;
    uint64_t non_mold = 0;         // other traffic: not UDP, not MoldUDP64, or another address
    uint64_t bad_blocks = 0;       // packets to the feed address whose message block doesn't add up
    bool has_seq = false;
    char first_session[10] = {}, last_session[10] = {};
    uint64_t first_seq = 0, next_seq = 0;   // MoldUDP64 sequence at the start / after the end
    uint64_t gap_msgs = 0;                  // messages missing inside the batch
    uint64_t session_changes = 0;
    // Written by the merger:
    std::string trd, prl;
    uint64_t trd_rows = 0, prl_rows = 0;
};

struct SharedCtx {
    bool all_symbols = false;
    bool emit_binary = false;                  // --binary: pack fixed POD rows instead of CSV text
    std::unordered_set<std::string> symbols;   // read-only once the workers start
    alignas(64) std::atomic<bool> failed{false};
    std::mutex error_m;
    std::exception_ptr error;
    std::string error_where;
};

// ---------------------------------------------------------------------------------------
// Time: ITCH timestamps are nanoseconds after midnight US Eastern. Send Time is that plus
// the UTC instant of that midnight, worked out from the packet's capture time (US daylight
// saving rules since 2007).
// ---------------------------------------------------------------------------------------
int64_t days_from_civil(int64_t y, unsigned m, unsigned d) {   // H. Hinnant's algorithm
    y -= m <= 2;
    const int64_t era = (y >= 0 ? y : y - 399) / 400;
    const unsigned yoe = static_cast<unsigned>(y - era * 400);
    const unsigned doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
    const unsigned doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return era * 146097 + static_cast<int64_t>(doe) - 719468;
}
int64_t year_of_days(int64_t z) {
    z += 719468;
    const int64_t era = (z >= 0 ? z : z - 146096) / 146097;
    const unsigned doe = static_cast<unsigned>(z - era * 146097);
    const unsigned yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    const unsigned doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    const unsigned mp = (5 * doy + 2) / 153;
    const unsigned m = mp < 10 ? mp + 3 : mp - 9;
    return static_cast<int64_t>(yoe) + era * 400 + (m <= 2);
}
int64_t floor_div(int64_t a, int64_t b) { return a / b - ((a % b != 0) && ((a < 0) != (b < 0))); }

bool us_eastern_dst(int64_t utc_sec) {
    const int64_t y = year_of_days(floor_div(utc_sec, 86400));
    auto first_sunday = [](int64_t day1) { int64_t dow = (day1 + 4) % 7; return day1 + (7 - dow) % 7; };   // 1970-01-01 was a Thursday
    const int64_t start = (first_sunday(days_from_civil(y, 3, 1)) + 7) * 86400 + 7 * 3600;   // 2nd Sun Mar, 02:00 EST
    const int64_t end = first_sunday(days_from_civil(y, 11, 1)) * 86400 + 6 * 3600;          // 1st Sun Nov, 02:00 EDT
    return utc_sec >= start && utc_sec < end;
}

int64_t eastern_midnight_utc_ns(int64_t utc_ns) {
    const int64_t sec = floor_div(utc_ns, 1000000000);
    const int64_t off = us_eastern_dst(sec) ? 4 * 3600 : 5 * 3600;
    const int64_t day = floor_div(sec - off, 86400);
    return (day * 86400 + off) * 1000000000LL;
}

// ---------------------------------------------------------------------------------------
// Per-worker state and decoding
// ---------------------------------------------------------------------------------------
struct alignas(64) WorkerStats {
    uint64_t rows_trd = 0, rows_prl = 0;
    uint64_t unknown_ref = 0;        // E/C/X/D/U naming an order this run never saw added
    uint64_t over_exec = 0;          // executed/cancelled more shares than the order had
    uint64_t dup_ref = 0;            // add with a reference number already live
    uint64_t short_msgs = 0;         // messages shorter than their type's length
    uint64_t broken_trades = 0;      // B messages (not written)
    uint64_t no_directory = 0;       // own-stock messages for a locate with no R message yet
    uint64_t peak_orders = 0, end_orders = 0, end_levels = 0;
};

class Shard {
public:
    Shard(unsigned id, const SharedCtx& ctx, Balance& bal) : id_(id), ctx_(ctx), bal_(bal) {
        sym_len_.assign(kMaxLocate, 0);
        syms_.resize(kMaxLocate);
        wanted_.assign(kMaxLocate, ctx.all_symbols ? 1 : 0);
    }

    WorkerStats st;

    void decode(Batch& b) {
        ShardOut& out = *b.out[id_];
        out.clear();
        if (!b.ix_ok || !decode_indexed(b, out)) decode_packets(b, out);
        st.rows_trd += out.trd_key.size();
        st.rows_prl += out.prl_key.size();
        uint64_t live = 0;
        for (unsigned v = 0; v < kVShards; ++v)
            if (bal_.owner[v] == id_) live += bal_.vs[v]->orders.size();
        st.peak_orders = std::max(st.peak_orders, live);
    }

    // Parses the batch once for all workers: which virtual shard each message belongs to and
    // where it is, plus the whole-feed figures. Needs no worker state, so batches are indexed
    // in parallel. Anything unusual (a second feed address or session, a malformed block, a
    // short message) leaves ix_ok false and the workers walk the packets themselves.
    static void index_batch(Batch& b) {
        b.ix_ok = false;
        b.ix_has_seq = false;
        b.ix_vs.clear(); b.ix_off.clear(); b.ix_pkt.clear(); b.ix_pkts.clear(); b.ix_dir.clear();
        if (b.len > UINT32_MAX) return;
        uint64_t n_msgs = 0, non_mold = 0, gap_msgs = 0, expect = 0;
        bool has_seq = false;
        int64_t lo = INT64_MAX, hi = INT64_MIN;
        const char* const base = b.data;
        const char* p = base;
        const char* const end = p + b.len;
        while (p < end) {
            const uint32_t incl = load_le<uint32_t>(p + 8);
            const int64_t cap_ns = record_time_ns(p, b.nsec);
            const char* frame = p + kPcapRecordHeaderLen;
            p = frame + incl;
            UdpPayload u;
            if (!udp_payload(frame, incl, u) || u.len < kMoldHeader) { ++non_mold; continue; }
            if (!valid_block(u)) return;
            const char* session = u.data;
            const uint64_t seq = load_be64(u.data + 10);
            const uint16_t count = load_be16(u.data + 18);
            if (!has_seq) {
                has_seq = true;
                b.ix_feed_ip = u.dst_ip;
                b.ix_feed_port = u.dst_port;
                std::memcpy(b.ix_session, session, 10);
                b.first_seq = seq;
            } else {
                if (u.dst_ip != b.ix_feed_ip || u.dst_port != b.ix_feed_port || std::memcmp(session, b.ix_session, 10) != 0)
                    return;
                if (seq > expect) gap_msgs += seq - expect;
            }
            if (count == 0 || count == 0xFFFF) {
                if (seq > expect) expect = seq;
                continue;
            }
            lo = std::min(lo, cap_ns);
            hi = std::max(hi, cap_ns);
            const uint32_t pkt = static_cast<uint32_t>(b.ix_pkts.size());
            const uint32_t first = static_cast<uint32_t>(b.ix_vs.size());
            b.ix_pkts.push_back({cap_ns, seq, first});
            size_t off = kMoldHeader;
            for (uint16_t i = 0; i < count; ++i) {
                const size_t mlen = load_be16(u.data + off);
                const char* m = u.data + off + 2;
                if (mlen < 11 || mlen < min_len(m[0])) return;
                if (m[0] == 'R') b.ix_dir.push_back(static_cast<uint32_t>(b.ix_vs.size()));
                b.ix_vs.push_back(static_cast<uint8_t>(load_be16(m + 1) % kVShards));
                b.ix_off.push_back(static_cast<uint32_t>(u.data + off - base));
                b.ix_pkt.push_back(pkt);
                off += 2 + mlen;
            }
            n_msgs += count;
            expect = seq + count;
        }
        b.n_msgs = n_msgs;
        b.non_mold = non_mold;
        b.bad_blocks = 0;
        b.has_seq = has_seq;
        b.ix_has_seq = has_seq;
        if (has_seq) {
            std::memcpy(b.first_session, b.ix_session, 10);
            std::memcpy(b.last_session, b.ix_session, 10);
        }
        b.next_seq = expect;
        b.gap_msgs = gap_msgs;
        b.session_changes = 0;
        b.ix_cap_lo = lo;
        b.ix_cap_hi = hi;
        b.ix_ok = true;
    }

    // Called once at exit, with ownership final: each virtual shard is counted by one worker.
    void finish() {
        for (unsigned v = 0; v < kVShards; ++v)
            if (bal_.owner[v] == id_) { st.end_orders += bal_.vs[v]->orders.size(); st.end_levels += bal_.vs[v]->levels.size(); }
    }

private:
    // An indexed batch: walk the per-message shard bytes and handle only messages of the
    // virtual shards this worker owns and that hold a wanted stock. Same state changes, in
    // the same order, as decode_packets. Returns false, having changed nothing, if the batch
    // is on another feed address than the one this run locked on. Reads only the ix_ fields:
    // when every worker falls back, worker 0 rewrites the whole-feed figures meanwhile.
    bool decode_indexed(Batch& b, ShardOut& out) {
        if (b.ix_has_seq) {
            if (feed_locked_ && (b.ix_feed_ip != feed_ip_ || b.ix_feed_port != feed_port_)) return false;
            if (!feed_locked_) {
                feed_locked_ = true;
                feed_ip_ = b.ix_feed_ip;
                feed_port_ = b.ix_feed_port;
            }
            if (!have_session_ || std::memcmp(b.ix_session, session_, 10) != 0) {
                if (have_session_) reset_books();
                std::memcpy(session_, b.ix_session, 10);
                have_session_ = true;
            }
        }
        const Batch::IxPacket* const pk = b.ix_pkts.data();
        const size_t npk = b.ix_pkts.size();
        constexpr int64_t kDay = 86400000000000LL;
        // day_lo_ moves only when a packet's time leaves the current day window; if no packet
        // in the batch does that, skip the per-packet walk.
        size_t day_at = (npk == 0 || (b.ix_cap_lo >= day_lo_ && b.ix_cap_hi < day_lo_ + kDay)) ? npk : 0;
        auto day_to = [&](size_t upto) {   // packets [day_at, upto) in feed order
            for (; day_at < upto; ++day_at) {
                const int64_t c = pk[day_at].cap_ns;
                if (c < day_lo_ || c >= day_lo_ + kDay) day_lo_ = eastern_midnight_utc_ns(c);
            }
        };
        uint8_t act[kVShards];
        for (unsigned v = 0; v < kVShards; ++v) act[v] = active(v);

        const char* const data = b.data;
        const uint8_t* const vs = b.ix_vs.data();
        const uint32_t n = static_cast<uint32_t>(b.ix_vs.size());
        auto run = [&](uint32_t i) {
            const uint32_t off = b.ix_off[i];
            const uint32_t pi = b.ix_pkt[i];
            day_to(pi + 1);
            handle(out, data + off + 2, load_be16(data + off), i, pk[pi].cap_ns, pk[pi].seq + (i - pk[pi].first_idx));
        };
        auto run_range = [&](uint32_t from, uint32_t to) {
            for (uint32_t i = from; i < to; ++i)
                if (act[vs[i]]) run(i);
        };
        uint32_t i = 0;
        for (const uint32_t d : b.ix_dir) {   // directory messages go to every worker
            run_range(i, d);
            run(d);
            act[vs[d]] = active(vs[d]);
            i = d + 1;
        }
        run_range(i, n);
        day_to(npk);
        return true;
    }

    bool active(unsigned v) const { return bal_.owner[v] == id_ && (ctx_.all_symbols || wanted_in_vs_[v] > 0); }

    // The full walk over the packets, for batches the indexer couldn't index (or when
    // there are no indexer threads).
    void decode_packets(Batch& b, ShardOut& out) {
        const bool stats_owner = id_ == 0;
        uint64_t n_msgs = 0, non_mold = 0, bad_blocks = 0, gap_msgs = 0, session_changes = 0;
        bool has_seq = false;
        uint64_t expect = 0;
        uint32_t idx = 0;   // message index within the batch: the merge key

        const char* p = b.data;
        const char* const end = p + b.len;
        while (p < end) {
            const uint32_t incl = load_le<uint32_t>(p + 8);
            const int64_t cap_ns = record_time_ns(p, b.nsec);
            const char* frame = p + kPcapRecordHeaderLen;
            p = frame + incl;
            UdpPayload u;
            if (!udp_payload(frame, incl, u) || u.len < kMoldHeader) { ++non_mold; continue; }
            if (feed_locked_ && (u.dst_ip != feed_ip_ || u.dst_port != feed_port_)) { ++non_mold; continue; }
            if (!valid_block(u)) {
                if (feed_locked_) ++bad_blocks; else ++non_mold;
                continue;
            }
            if (!feed_locked_) {   // the first valid packet fixes the feed's multicast address
                feed_locked_ = true;
                feed_ip_ = u.dst_ip;
                feed_port_ = u.dst_port;
            }
            const char* session = u.data;
            const uint64_t seq = load_be64(u.data + 10);
            const uint16_t count = load_be16(u.data + 18);

            if (!have_session_ || std::memcmp(session, session_, 10) != 0) {
                if (have_session_) {
                    reset_books();
                    if (has_seq) ++session_changes;   // a change at the batch start is counted by the writer
                }
                std::memcpy(session_, session, 10);
                have_session_ = true;
            }
            if (stats_owner) {
                if (!has_seq) {
                    has_seq = true;
                    std::memcpy(b.first_session, session, 10);
                    b.first_seq = seq;
                } else if (seq > expect) {
                    gap_msgs += seq - expect;
                }
                std::memcpy(b.last_session, session, 10);
            }
            if (count == 0 || count == 0xFFFF) {   // heartbeat / end of session: seq = next expected
                if (seq > expect || !has_seq) expect = seq;
                continue;
            }
            if (cap_ns < day_lo_ || cap_ns >= day_lo_ + 86400000000000LL) day_lo_ = eastern_midnight_utc_ns(cap_ns);

            size_t off = kMoldHeader;   // valid_block() checked every length below
            for (uint16_t i = 0; i < count; ++i) {
                const size_t mlen = load_be16(u.data + off);
                const char* m = u.data + off + 2;
                off += 2 + mlen;
                ++n_msgs;
                handle(out, m, mlen, idx++, cap_ns, seq + i);
            }
            expect = seq + count;
        }
        if (stats_owner) {
            b.n_msgs = n_msgs;
            b.non_mold = non_mold;
            b.bad_blocks = bad_blocks;
            b.has_seq = has_seq;
            b.next_seq = expect;
            b.gap_msgs = gap_msgs;
            b.session_changes = session_changes;
        }
    }

    // The virtual shard holding this stock's book, if this worker owns it right now.
    VShard* own(uint16_t locate) const {
        const unsigned v = locate % kVShards;
        return bal_.owner[v] == id_ ? bal_.vs[v].get() : nullptr;
    }

    // A MoldUDP64 packet: printable session, then either a heartbeat / end-of-session (count
    // 0 or 0xFFFF, nothing after the header) or exactly `count` length-prefixed messages
    // filling the payload.
    static bool valid_block(const UdpPayload& u) {
        for (int i = 0; i < 10; ++i)
            if (u.data[i] < 0x20 || u.data[i] > 0x7e) return false;
        const uint16_t count = load_be16(u.data + 18);
        if (count == 0 || count == 0xFFFF) return u.len == kMoldHeader;
        size_t off = kMoldHeader;
        for (uint16_t i = 0; i < count; ++i) {
            if (off + 2 > u.len) return false;
            off += 2 + load_be16(u.data + off);
            if (off > u.len) return false;
        }
        return off == u.len;
    }

    void reset_books() {   // new session: clear the books this worker owns (the others clear theirs)
        for (unsigned v = 0; v < kVShards; ++v)
            if (bal_.owner[v] == id_) bal_.vs[v]->reset();
        std::fill(sym_len_.begin(), sym_len_.end(), 0);
        std::fill(wanted_.begin(), wanted_.end(), ctx_.all_symbols ? 1 : 0);
        std::fill(wanted_in_vs_.begin(), wanted_in_vs_.end(), 0);
    }

    // Adds (dshares, dorders) to a price level; returns the level's new totals. The level is
    // dropped once it has no orders.
    static Level apply_level(VShard& vs, uint16_t locate, uint8_t side, uint32_t price, int64_t dshares, int32_t dorders) {
        bool added;
        const uint64_t key = level_key(locate, side, price);
        Level& lv = vs.levels.get_or_add(key, added);
        int64_t s = static_cast<int64_t>(lv.shares) + dshares;
        int64_t o = static_cast<int64_t>(lv.orders) + dorders;
        if (s < 0) s = 0;
        if (o < 0) o = 0;
        lv.shares = static_cast<uint64_t>(s);
        lv.orders = static_cast<uint32_t>(o);
        Level now = lv;
        if (now.orders == 0) { now.shares = 0; vs.levels.erase(key); }
        return now;
    }

    static constexpr size_t kMaxRow = 256;   // longest row: 4 x 20-digit numbers, a symbol, short fields

    void put_symbol(RowWriter& w, uint16_t locate, const char* stock_field) {
        if (sym_len_[locate]) w.str(syms_[locate].data(), sym_len_[locate]);
        else if (stock_field) {   // no directory message yet: use the message's own stock field
            size_t n = 8;
            while (n > 0 && stock_field[n - 1] == ' ') --n;
            w.str(stock_field, n);
        }
    }

    // Same symbol resolution as put_symbol, into a fixed 8-byte NUL-padded field (binary rows).
    void put_symbol_bin(char out8[8], uint16_t locate, const char* stock_field) {
        std::memset(out8, 0, 8);
        if (sym_len_[locate]) std::memcpy(out8, syms_[locate].data(), std::min<size_t>(sym_len_[locate], 8));
        else if (stock_field) {
            size_t n = 8;
            while (n > 0 && stock_field[n - 1] == ' ') --n;
            std::memcpy(out8, stock_field, n);
        }
    }

    void row_prefix(RowWriter& w, int64_t cap_ns, uint64_t msg_id, uint64_t ts) {
        w.num(cap_ns); w.ch(',');
        w.num(day_lo_ + static_cast<int64_t>(ts)); w.ch(',');
        w.num(msg_id); w.ch(',');
        w.num(ts); w.ch(',');
    }

    void prl_row(ShardOut& out, uint32_t idx, int64_t cap_ns, uint64_t msg_id, uint64_t ts, char type,
                 uint16_t locate, const char* stock, uint32_t price, uint8_t side, const Level& lv, char flag) {
        if (ctx_.emit_binary) {   // <qqQQQIcccc8s: cap send msg_id raw shares price type rec_type flag ask symbol
            RowWriter w(out.prl, kMaxRow);
            const int64_t  f_send = day_lo_ + static_cast<int64_t>(ts);
            const uint64_t f_shares = lv.shares;
            const char f_rt = lv.shares == 0 ? 'Z' : 'R';
            const char f_ask = side ? '1' : '0';
            char sym[8]; put_symbol_bin(sym, locate, stock);
            w.str(reinterpret_cast<const char*>(&cap_ns), 8);
            w.str(reinterpret_cast<const char*>(&f_send), 8);
            w.str(reinterpret_cast<const char*>(&msg_id), 8);
            w.str(reinterpret_cast<const char*>(&ts), 8);
            w.str(reinterpret_cast<const char*>(&f_shares), 8);
            w.str(reinterpret_cast<const char*>(&price), 4);
            w.ch(type); w.ch(f_rt); w.ch(flag); w.ch(f_ask);
            w.str(sym, 8);
            out.prl_key.push_back(idx);
            out.prl_end.push_back(static_cast<uint32_t>(w.done()));
            return;
        }
        RowWriter w(out.prl, kMaxRow);
        row_prefix(w, cap_ns, msg_id, ts);
        w.ch(type); w.ch(',');
        put_symbol(w, locate, stock); w.ch(',');
        w.fixed(price, 4); w.ch(',');
        w.num(lv.shares); w.ch(',');
        w.ch(lv.shares == 0 ? 'Z' : 'R'); w.ch(',');
        w.ch(flag); w.ch(',');
        w.ch(side ? '1' : '0'); w.ch(',');
        w.num(lv.orders); w.ch('\n');
        out.prl_key.push_back(idx);
        out.prl_end.push_back(static_cast<uint32_t>(w.done()));
    }

    void trd_row(ShardOut& out, uint32_t idx, int64_t cap_ns, uint64_t msg_id, uint64_t ts, char type,
                 uint16_t locate, const char* stock, uint64_t shares, uint32_t price, uint64_t match,
                 const char* cond, char cond2, char side) {
        if (ctx_.emit_binary) {   // <qqQQQQIc8s40s: cap send msg_id raw match shares price type symbol sale_cond
            RowWriter w(out.trd, kMaxRow);
            const int64_t f_send = day_lo_ + static_cast<int64_t>(ts);
            char sym[8]; put_symbol_bin(sym, locate, stock);
            char cbuf[40]; std::memset(cbuf, 0, sizeof(cbuf));
            size_t cn = cond ? std::strlen(cond) : 0;
            if (cn > sizeof(cbuf)) cn = sizeof(cbuf);
            if (cn) std::memcpy(cbuf, cond, cn);
            if (cond2 && cn < sizeof(cbuf)) cbuf[cn] = cond2;
            w.str(reinterpret_cast<const char*>(&cap_ns), 8);
            w.str(reinterpret_cast<const char*>(&f_send), 8);
            w.str(reinterpret_cast<const char*>(&msg_id), 8);
            w.str(reinterpret_cast<const char*>(&ts), 8);
            w.str(reinterpret_cast<const char*>(&match), 8);
            w.str(reinterpret_cast<const char*>(&shares), 8);
            w.str(reinterpret_cast<const char*>(&price), 4);
            w.ch(type);
            w.str(sym, 8);
            w.str(cbuf, sizeof(cbuf));
            out.trd_key.push_back(idx);
            out.trd_end.push_back(static_cast<uint32_t>(w.done()));
            return;
        }
        RowWriter w(out.trd, kMaxRow);
        row_prefix(w, cap_ns, msg_id, ts);
        w.ch(type); w.ch(',');
        put_symbol(w, locate, stock); w.ch(',');
        w.num(shares); w.ch(',');
        w.fixed(price, 4); w.ch(',');
        w.num(match); w.ch(',');
        w.str(cond);
        if (cond2) w.ch(cond2);
        w.ch(',');
        if (side) w.ch(side);
        w.ch('\n');
        out.trd_key.push_back(idx);
        out.trd_end.push_back(static_cast<uint32_t>(w.done()));
    }

    // Removes up to `shares` from an order (execution or cancel) and updates its level.
    // Returns the level's new totals.
    Level reduce(VShard& vs, uint64_t ref, Order& ord, uint32_t shares) {
        if (shares > ord.shares) { ++st.over_exec; shares = ord.shares; }
        ord.shares -= shares;
        const Order o = ord;
        const bool gone = o.shares == 0;
        if (gone) vs.orders.erase(ref);
        return apply_level(vs, o.locate, o.side, o.price, -static_cast<int64_t>(shares), gone ? -1 : 0);
    }

    static size_t min_len(char t) {
        switch (t) {
            case 'S': return 12; case 'R': return 39; case 'H': return 25; case 'Y': return 20;
            case 'L': return 26; case 'V': return 35; case 'W': return 12; case 'K': return 28;
            case 'J': return 35; case 'h': return 21; case 'A': return 36; case 'F': return 40;
            case 'E': return 31; case 'C': return 36; case 'X': return 23; case 'D': return 19;
            case 'U': return 35; case 'P': return 44; case 'Q': return 40; case 'B': return 19;
            case 'I': return 50; case 'N': return 20; case 'O': return 48;
            default: return 11;
        }
    }

    void handle(ShardOut& out, const char* m, size_t mlen, uint32_t idx, int64_t cap_ns, uint64_t msg_id) {
        if (mlen < 11) { if (id_ == 0) ++st.short_msgs; return; }
        const char type = m[0];
        if (mlen < min_len(type)) { if (id_ == 0) ++st.short_msgs; return; }
        const uint16_t locate = load_be16(m + 1);

        if (type == 'R') {   // stock directory: every worker keeps the full locate -> symbol table
            const char* s = m + 11;
            size_t n = 8;
            while (n > 0 && s[n - 1] == ' ') --n;
            std::memcpy(syms_[locate].data(), s, n);
            sym_len_[locate] = static_cast<uint8_t>(n);
            const uint8_t want = ctx_.all_symbols || ctx_.symbols.count(std::string(s, n)) ? 1 : 0;
            if (want != wanted_[locate]) {
                if (want) ++wanted_in_vs_[locate % kVShards]; else --wanted_in_vs_[locate % kVShards];
                wanted_[locate] = want;
            }
            return;
        }
        VShard* vsp = own(locate);
        if (!vsp || !wanted_[locate]) return;
        VShard& vs = *vsp;
        ++vs.load;
        const uint64_t ts = load_be48(m + 5);
        if (!sym_len_[locate] && type && std::strchr("AFECXDUPQ", type)) ++st.no_directory;

        switch (type) {
        case 'A':
        case 'F': {
            const uint64_t ref = load_be64(m + 11);
            const uint8_t side = m[19] == 'S';
            const uint32_t shares = load_be32(m + 20);
            const uint32_t price = load_be32(m + 32);
            bool added;
            Order& o = vs.orders.get_or_add(ref, added);
            if (!added) {   // shouldn't happen: take the old order off its level first
                ++st.dup_ref;
                const Order old = o;
                const Level lv = apply_level(vs, old.locate, old.side, old.price, -int64_t(old.shares), -1);
                prl_row(out, idx, cap_ns, msg_id, ts, type, old.locate, nullptr, old.price, old.side, lv, '0');
            }
            o = Order{price, shares, locate, side};
            const Level lv = apply_level(vs, locate, side, price, shares, 1);
            prl_row(out, idx, cap_ns, msg_id, ts, type, locate, m + 24, price, side, lv, '1');
            break;
        }
        case 'E':
        case 'C': {
            const uint64_t ref = load_be64(m + 11);
            const uint32_t shares = load_be32(m + 19);
            const uint64_t match = load_be64(m + 23);
            Order* o = vs.orders.find(ref);
            if (!o) { ++st.unknown_ref; break; }
            const uint8_t side = o->side;
            const uint32_t book_price = o->price;
            if (type == 'E') {
                trd_row(out, idx, cap_ns, msg_id, ts, 'E', locate, nullptr, shares, book_price, match,
                        "EXECUTED", 0, side ? 'S' : 'B');
            } else {
                const char printable = m[31];
                trd_row(out, idx, cap_ns, msg_id, ts, 'C', locate, nullptr, shares, load_be32(m + 32), match,
                        printable == 'Y' ? "EXECUTED_WITH_PRICE|PRINTABLE" : "EXECUTED_WITH_PRICE|NON_PRINTABLE",
                        0, side ? 'S' : 'B');
            }
            const Level lv = reduce(vs, ref, *o, shares);
            prl_row(out, idx, cap_ns, msg_id, ts, type, locate, nullptr, book_price, side, lv, '1');
            break;
        }
        case 'X': {
            const uint64_t ref = load_be64(m + 11);
            Order* o = vs.orders.find(ref);
            if (!o) { ++st.unknown_ref; break; }
            const uint8_t side = o->side;
            const uint32_t price = o->price;
            const Level lv = reduce(vs, ref, *o, load_be32(m + 19));
            prl_row(out, idx, cap_ns, msg_id, ts, 'X', locate, nullptr, price, side, lv, '1');
            break;
        }
        case 'D': {
            const uint64_t ref = load_be64(m + 11);
            Order* o = vs.orders.find(ref);
            if (!o) { ++st.unknown_ref; break; }
            const Order old = *o;
            vs.orders.erase(ref);
            const Level lv = apply_level(vs, old.locate, old.side, old.price, -int64_t(old.shares), -1);
            prl_row(out, idx, cap_ns, msg_id, ts, 'D', locate, nullptr, old.price, old.side, lv, '1');
            break;
        }
        case 'U': {   // replace = delete the old order + add a new one on the same side
            const uint64_t ref = load_be64(m + 11);
            const uint64_t new_ref = load_be64(m + 19);
            const uint32_t shares = load_be32(m + 27);
            const uint32_t price = load_be32(m + 31);
            Order* o = vs.orders.find(ref);
            if (!o) { ++st.unknown_ref; break; }
            const Order old = *o;
            vs.orders.erase(ref);
            const Level lv1 = apply_level(vs, old.locate, old.side, old.price, -int64_t(old.shares), -1);
            prl_row(out, idx, cap_ns, msg_id, ts, 'U', locate, nullptr, old.price, old.side, lv1, '0');
            bool added;
            Order& n = vs.orders.get_or_add(new_ref, added);
            if (!added) ++st.dup_ref;   // the old entry is simply overwritten (and its level left alone)
            n = Order{price, shares, old.locate, old.side};
            const Level lv2 = apply_level(vs, old.locate, old.side, price, shares, 1);
            prl_row(out, idx, cap_ns, msg_id, ts, 'U', locate, nullptr, price, old.side, lv2, '1');
            break;
        }
        case 'P': {   // trade against a non-displayed order: no book change
            trd_row(out, idx, cap_ns, msg_id, ts, 'P', locate, m + 24, load_be32(m + 20), load_be32(m + 32),
                    load_be64(m + 36), "NON_DISPLAYED", 0, m[19] == 'S' ? 'S' : 'B');
            break;
        }
        case 'Q': {   // cross (opening, closing, IPO/halt): one row for the whole cross
            const char ct = m[39];
            const char* name = ct == 'O' ? "CROSS_OPENING" : ct == 'C' ? "CROSS_CLOSING"
                             : ct == 'H' ? "CROSS_HALT_IPO" : ct == 'I' ? "CROSS_INTRADAY"
                             : ct == 'A' ? "CROSS_EXTENDED_CLOSE" : "CROSS_";
            trd_row(out, idx, cap_ns, msg_id, ts, 'Q', locate, m + 19, load_be64(m + 11), load_be32(m + 27),
                    load_be64(m + 31), name, (name[6] == '\0' ? ct : 0), 0);
            break;
        }
        case 'B':
            ++st.broken_trades;
            break;
        default:
            break;
        }
    }

    const unsigned id_;
    const SharedCtx& ctx_;
    Balance& bal_;
    std::vector<std::array<char, 8>> syms_;
    std::vector<uint8_t> sym_len_;
    std::vector<uint8_t> wanted_;
    std::vector<uint32_t> wanted_in_vs_ = std::vector<uint32_t>(kVShards, 0);   // wanted stocks per virtual shard (symbol-file runs)
    char session_[10] = {};
    bool have_session_ = false;
    bool feed_locked_ = false;
    uint32_t feed_ip_ = 0;
    uint16_t feed_port_ = 0;
    int64_t day_lo_ = INT64_MIN / 2;
};

// Merges the workers' rows of one stream into feed order. Every message belongs to exactly
// one worker, so keys never tie across workers; rows with the same key (a replace's two
// level updates) come from one worker and keep their order.
void merge_stream(std::string& dst, const std::vector<std::unique_ptr<ShardOut>>& outs, bool prl) {
    dst.clear();
    const size_t n = outs.size();
    size_t total = 0;
    for (auto& o : outs) total += prl ? o->prl.size() : o->trd.size();
    dst.reserve(total);
    std::vector<size_t> ri(n, 0);
    for (;;) {
        size_t best = n, second = n;
        uint32_t bk = UINT32_MAX, sk = UINT32_MAX;
        for (size_t w = 0; w < n; ++w) {
            const auto& keys = prl ? outs[w]->prl_key : outs[w]->trd_key;
            if (ri[w] >= keys.size()) continue;
            const uint32_t k = keys[ri[w]];
            if (best == n || k < bk) { second = best; sk = bk; best = w; bk = k; }
            else if (second == n || k < sk) { second = w; sk = k; }
        }
        if (best == n) break;
        const ShardOut& o = *outs[best];
        const auto& keys = prl ? o.prl_key : o.trd_key;
        const auto& ends = prl ? o.prl_end : o.trd_end;
        const std::string& text = prl ? o.prl : o.trd;
        const size_t start = ri[best] == 0 ? 0 : ends[ri[best] - 1];
        size_t r = ri[best];
        while (r < keys.size() && (second == n || keys[r] < sk)) ++r;
        dst.append(text, start, ends[r - 1] - start);
        ri[best] = r;
    }
}

// ---------------------------------------------------------------------------------------
// Options
// ---------------------------------------------------------------------------------------
struct Options {
    std::string input, prefix, symbols_arg;
    size_t zstd_buffer_mb = 24;
    unsigned threads = 0, mergers = 0, zstd_threads = 4;
    int indexers = -1;
    uint64_t rebalance_batches = 16;
    size_t batch_bytes = 4u << 20;
    size_t pool = 0;
    IoMode io = IoMode::Auto;
    std::vector<int> cpus;
    bool binary = false;
};

[[noreturn]] void usage(const char* argv0) {
    std::cerr << "Usage: " << argv0 << " <input> <output_prefix> <ALL | symbols.txt> [options]\n"
                 "  <input>            a .pcap or .pcap.zst file, a directory of them (read in name\n"
                 "                     order), or @list.txt (one path per line). Order books are rebuilt,\n"
                 "                     so start at the file holding the session start (stock directory).\n"
                 "  --threads N        book-building worker threads (default: min(8, hardware threads))\n"
                 "  --mergers M        threads merging the workers' rows into feed order (default 2)\n"
                 "  --indexers K       threads parsing each batch once into a per-message index, so the\n"
                 "                     workers skip other workers' messages (default N/2; 0 = every\n"
                 "                     worker parses every packet)\n"
                 "  --rebalance-batches R  move stocks between workers by recent load every R batches\n"
                 "                     (default 16; 0 = fixed split: locate % 256 % N)\n"
                 "  --zstd-threads K   background decompression threads for .zst input (default 4)\n"
                 "  --zstd-buffer-mb M how far ahead each zstd thread may decompress (default 24)\n"
                 "  --io MODE          auto (default): .zst batches point into the decompressed data,\n"
                 "                     plain pcap is read(). read: copy everything (the old way).\n"
                 "                     mmap: auto, and memory-map plain pcap (faster only when the\n"
                 "                     file is already in the page cache)\n"
                 "  --batch-bytes B    input bytes per batch (default 4194304)\n"
                 "  --pool P           batches in flight (default 2*N+8)\n"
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
        else if (a == "--mergers") o.mergers = static_cast<unsigned>(next_num());
        else if (a == "--indexers") o.indexers = static_cast<int>(std::min<unsigned long long>(next_num(), 4096));
        else if (a == "--rebalance-batches") o.rebalance_batches = next_num();
        else if (a == "--zstd-threads") o.zstd_threads = static_cast<unsigned>(next_num());
        else if (a == "--zstd-buffer-mb") o.zstd_buffer_mb = static_cast<size_t>(next_num());
        else if (a == "--batch-bytes") o.batch_bytes = static_cast<size_t>(next_num());
        else if (a == "--pool") o.pool = static_cast<size_t>(next_num());
        else if (a == "--io" && i + 1 < argc) { if (!parse_io_mode(argv[++i], o.io)) usage(argv[0]); }
        else if (a == "--cpus" && i + 1 < argc) { if (!parse_cpu_list(argv[++i], o.cpus)) usage(argv[0]); }
        else if (a == "--binary") o.binary = true;
        else usage(argv[0]);
    }
    if (o.threads == 0) o.threads = std::max(1u, std::min(8u, std::thread::hardware_concurrency()));
    if (o.threads > 4096) o.threads = 4096;
    if (o.mergers == 0) o.mergers = 2;
    if (o.indexers < 0) o.indexers = static_cast<int>(std::max(1u, o.threads / 2));
    if (o.batch_bytes < 64) o.batch_bytes = 64;
    if (o.pool == 0) o.pool = 2 * static_cast<size_t>(o.threads) + 8;
    o.pool = std::max<size_t>(o.pool, 2);
    return o;
}

}  // namespace

int main(int argc, char* argv[]) {
    const auto t_start = Clock::now();
    Options opt = parse_args(argc, argv);
    SharedCtx ctx;
    ctx.emit_binary = opt.binary;

    std::vector<std::string> files;
    {
        std::string err;
        if (!expand_inputs(opt.input, files, err)) { std::cerr << "Error: " << err << "\n"; return 1; }
    }
    if (opt.symbols_arg == "ALL") {
        ctx.all_symbols = true;
        std::cout << "Parsing all symbols" << std::endl;
    } else {
        std::vector<std::string> syms;
        if (!read_symbol_file(opt.symbols_arg, syms)) {
            std::cerr << "Error opening symbols of interest file " << opt.symbols_arg << "\n";
            return 1;
        }
        ctx.symbols.insert(syms.begin(), syms.end());
        std::cout << "Read " << syms.size() << " symbols from the file." << std::endl;
    }

    const char* ext = opt.binary ? "bin" : "csv";
    {
        std::ofstream idx(opt.prefix + ".txt", std::ios::binary);
        idx << opt.prefix + "_trd." + ext << "\n" << opt.prefix + "_prl." + ext << "\n";
    }
    std::FILE* trd_out = std::fopen((opt.prefix + "_trd." + ext).c_str(), "wb");
    std::FILE* prl_out = std::fopen((opt.prefix + "_prl." + ext).c_str(), "wb");
    if (!trd_out || !prl_out) { std::cerr << "Error: unable to open output files for " << opt.prefix << "\n"; return 1; }
    std::setvbuf(trd_out, nullptr, _IOFBF, 1 << 20);
    std::setvbuf(prl_out, nullptr, _IOFBF, 1 << 20);
    // Binary mode (--binary): headerless stream of fixed little-endian POD rows (see trd_row/prl_row).
    if (!opt.binary) {
        std::fputs("Packet Capture Time,Send Time,Message ID,Raw Timestamp,Tick Type,Symbol,Size,Price,Trade ID,"
                   "Sale Condition,Side\n", trd_out);
        std::fputs("Packet Capture Time,Send Time,Message ID,Raw Timestamp,Tick Type,Symbol,Price,Size,Record Type,"
                   "Flag,ASK,Num Orders\n", prl_out);
    }

    const unsigned N = opt.threads;
    std::cout << "nasdaq_parser_mt: " << files.size() << " input file(s), " << N << " worker threads, "
              << opt.mergers << " mergers, " << opt.indexers << " indexers, batch " << opt.batch_bytes << " bytes, pool " << opt.pool
              << ", --io " << io_mode_name(opt.io) << (opt.cpus.empty() ? "" : ", pinned") << std::endl;

    std::atomic<int> pin_failures{0};
    auto pin = [&](size_t slot) {
        if (opt.cpus.empty()) return;
        if (!plat::pin_this_thread(opt.cpus[slot % opt.cpus.size()])) pin_failures.fetch_add(1);
    };

    std::vector<std::unique_ptr<Batch>> pool;
    auto free_q = std::make_unique<BoundedQueue<Batch*>>(opt.pool);
    auto merge_q = std::make_unique<BoundedQueue<Batch*>>(opt.pool);
    auto index_q = std::make_unique<BoundedQueue<Batch*>>(opt.pool);
    const unsigned K = static_cast<unsigned>(opt.indexers);
    std::mutex ix_m;                // indexer -> workers: "batch b is indexed"
    std::condition_variable ix_cv;
    auto done_q = std::make_unique<BoundedQueue<Batch*>>(opt.pool);
    std::vector<std::unique_ptr<BoundedQueue<Batch*>>> work_qs;
    for (unsigned w = 0; w < N; ++w) work_qs.push_back(std::make_unique<BoundedQueue<Batch*>>(opt.pool));
    for (size_t i = 0; i < opt.pool; ++i) {
        pool.push_back(std::make_unique<Batch>());
        for (unsigned w = 0; w < N; ++w) pool.back()->out.push_back(std::make_unique<ShardOut>());
        free_q->push(pool.back().get());
    }

    // Declared before the threads start and destroyed after they finish: batches may point
    // into memory it lends out (zero-copy input).
    std::unique_ptr<PcapInput> input;

    Balance bal(N);
    auto fail = [&](std::exception_ptr e, const char* where) {
        {
            std::lock_guard<std::mutex> lk(ctx.error_m);
            if (!ctx.error) { ctx.error = e; ctx.error_where = where; }
        }
        ctx.failed.store(true, std::memory_order_relaxed);
        bal.break_barrier();   // no worker may wait at a barrier the others will never reach
        { std::lock_guard<std::mutex> lk(ix_m); }   // nor for an index that won't come
        ix_cv.notify_all();
        index_q->close();
        for (auto& q : work_qs) q->close();
        merge_q->close();
        free_q->close();
    };

    // Slots: 0 reader, 1..N workers, N+1..N+M mergers, N+M+1 writer, then the indexers
    std::vector<ThreadStats> stats(N + opt.mergers + 2 + K);
    std::vector<WorkerStats> wstats(N);

    // ---- Writer ----
    uint64_t total_trd = 0, total_prl = 0, total_msgs = 0, total_non_mold = 0, total_bad = 0, gap_msgs = 0;
    uint64_t session_changes = 0, batches_written = 0;
    std::thread writer([&] {
        pin(1);
        ThreadStats st;
        std::vector<Batch*> slots(opt.pool, nullptr);
        uint64_t next_write = 0;
        bool have_prev = false;
        char prev_session[10] = {};
        uint64_t prev_next = 0;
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
                    total_trd += nb->trd_rows; total_prl += nb->prl_rows;
                    total_msgs += nb->n_msgs; total_non_mold += nb->non_mold; total_bad += nb->bad_blocks;
                    gap_msgs += nb->gap_msgs; session_changes += nb->session_changes;
                    if (nb->has_seq) {   // MoldUDP64 continuity across the batch boundary
                        if (have_prev) {
                            if (std::memcmp(prev_session, nb->first_session, 10) != 0) ++session_changes;
                            else if (nb->first_seq > prev_next) gap_msgs += nb->first_seq - prev_next;
                        }
                        have_prev = true;
                        std::memcpy(prev_session, nb->last_session, 10);
                        prev_next = nb->next_seq;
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
        stats[N + opt.mergers + 1] = st;
    });

    // ---- Mergers ----
    std::vector<std::thread> mergers;
    for (unsigned mi = 0; mi < opt.mergers; ++mi) {
        mergers.emplace_back([&, mi] {
            pin(2 + N + mi);
            ThreadStats st;
            Batch* b = nullptr;
            while (merge_q->pop(b, st.wait_ns)) {
                auto t0 = Clock::now();
                b->trd_rows = b->prl_rows = 0;
                for (auto& o : b->out) { b->trd_rows += o->trd_key.size(); b->prl_rows += o->prl_key.size(); }
                if (N == 1) {   // already in feed order: hand the buffers over without copying
                    b->trd.swap(b->out[0]->trd);
                    b->prl.swap(b->out[0]->prl);
                } else {
                    merge_stream(b->trd, b->out, false);
                    merge_stream(b->prl, b->out, true);
                }
                st.busy_ns += ns_since(t0);
                ++st.batches;
                done_q->push(b, st.wait_ns);
            }
            stats[1 + N + mi] = st;
        });
    }

    // ---- Indexers ----
    std::vector<std::thread> indexers;
    for (unsigned k = 0; k < K; ++k) {
        indexers.emplace_back([&, k] {
            pin(2 + N + opt.mergers + k);
            ThreadStats st;
            Batch* b = nullptr;
            while (index_q->pop(b, st.wait_ns)) {
                auto t0 = Clock::now();
                try {
                    Shard::index_batch(*b);
                } catch (...) {
                    fail(std::current_exception(), "indexer");
                    break;
                }
                st.busy_ns += ns_since(t0);
                ++st.batches;
                { std::lock_guard<std::mutex> lk(ix_m); b->indexed.store(true, std::memory_order_release); }
                ix_cv.notify_all();
            }
            stats[N + opt.mergers + 2 + k] = st;
        });
    }

    // ---- Workers ----
    std::vector<std::thread> workers;
    for (unsigned w = 0; w < N; ++w) {
        workers.emplace_back([&, w] {
            pin(2 + w);
            ThreadStats st;
            Shard shard(w, ctx, bal);
            Batch* b = nullptr;
            while (work_qs[w]->pop(b, st.wait_ns)) {
                if (ctx.failed.load(std::memory_order_relaxed)) break;
                if (K > 0 && !b->indexed.load(std::memory_order_acquire)) {
                    auto t0 = Clock::now();
                    std::unique_lock<std::mutex> lk(ix_m);
                    ix_cv.wait(lk, [&] { return b->indexed.load(std::memory_order_acquire) || ctx.failed.load(); });
                    st.wait_ns += ns_since(t0);
                    if (!b->indexed.load(std::memory_order_acquire)) break;
                }
                if (b->rebalance) {   // every worker has finished the previous batch once all arrive
                    auto t0 = Clock::now();
                    const bool ok = bal.arrive();
                    st.wait_ns += ns_since(t0);
                    if (!ok) break;
                }
                try {
                    auto t0 = Clock::now();
                    shard.decode(*b);
                    st.busy_ns += ns_since(t0);
                    ++st.batches;
                } catch (...) {
                    fail(std::current_exception(), "worker");
                    break;
                }
                // The last worker to finish the batch passes it on. acq_rel: the other
                // workers' writes to their ShardOut happen-before the merge.
                if (b->pending.fetch_sub(1, std::memory_order_acq_rel) == 1) {
                    b->hold.reset();   // every worker has decoded the input: lend its memory back
                    merge_q->push(b, st.wait_ns);
                }
            }
            shard.finish();
            stats[1 + w] = st;
            wstats[w] = shard.st;
        });
    }

    // ---- Reader (this thread) ----
    uint64_t total_packets = 0, input_bytes = 0, truncated_files = 0;
    unsigned zthreads = 0;
    pin(0);
    {
        ThreadStats st;
        try {
            input = std::make_unique<PcapInput>(files, opt.zstd_threads, opt.zstd_buffer_mb << 20, opt.io);
            PcapInput& in = *input;
            zthreads = in.decomp_threads();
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
                    b->pending.store(N, std::memory_order_relaxed);
                    b->rebalance = N > 1 && opt.rebalance_batches > 0 && b->seq > 0 &&
                                   b->seq % opt.rebalance_batches == 0;
                    b->ix_ok = false;
                    b->indexed.store(false, std::memory_order_relaxed);
                    ++st.batches;
                    if (K > 0 && !index_q->push(b, st.wait_ns)) { stop = true; break; }
                    for (auto& q : work_qs)
                        if (!q->push(b, st.wait_ns)) { stop = true; break; }
                    if (stop) break;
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

    index_q->close();
    for (auto& q : work_qs) q->close();
    for (auto& t : workers) t.join();
    for (auto& t : indexers) t.join();
    merge_q->close();
    for (auto& t : mergers) t.join();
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

    WorkerStats sum;
    for (auto& s : wstats) {
        sum.unknown_ref += s.unknown_ref; sum.over_exec += s.over_exec; sum.dup_ref += s.dup_ref;
        sum.short_msgs += s.short_msgs; sum.broken_trades += s.broken_trades; sum.no_directory += s.no_directory;
        sum.peak_orders += s.peak_orders; sum.end_orders += s.end_orders; sum.end_levels += s.end_levels;
    }
    const double wall = ns_since(t_start) / 1e9;
    const double mb = input_bytes / 1e6;
    std::printf("Packets: %llu  ITCH messages: %llu  rows: trd %llu prl %llu  batches: %llu\n",
                (unsigned long long)total_packets, (unsigned long long)total_msgs, (unsigned long long)total_trd,
                (unsigned long long)total_prl, (unsigned long long)batches_written);
    std::printf("MoldUDP64: missing messages %llu  session changes %llu  bad packets on the feed %llu  other frames %llu\n",
                (unsigned long long)gap_msgs, (unsigned long long)session_changes, (unsigned long long)total_bad,
                (unsigned long long)total_non_mold);
    std::printf("Book: orders live at end %llu (sum of per-worker peaks %llu), price levels at end %llu  "
                "rebalances %llu (shards moved %llu)\n",
                (unsigned long long)sum.end_orders, (unsigned long long)sum.peak_orders, (unsigned long long)sum.end_levels,
                (unsigned long long)bal.rebalances, (unsigned long long)bal.moves);
    std::printf("Checks: unknown order refs %llu  over-executions %llu  duplicate refs %llu  short messages %llu  "
                "no-directory messages %llu  broken trades (not written) %llu\n",
                (unsigned long long)sum.unknown_ref, (unsigned long long)sum.over_exec, (unsigned long long)sum.dup_ref,
                (unsigned long long)sum.short_msgs, (unsigned long long)sum.no_directory, (unsigned long long)sum.broken_trades);
    std::printf("Wall: %.3f s  Input: %.1f MB (decompressed)  %.1f MB/s  %.0f msgs/s  zstd threads: %u\n",
                wall, mb, mb / wall, total_msgs / wall, zthreads);
    std::printf("Peak RSS: %.1f MB\n", plat::peak_rss_bytes() / 1e6);
    if (pin_failures.load()) std::printf("Warning: %d thread(s) could not be pinned (--cpus)\n", pin_failures.load());
    std::printf("%-10s %9s %9s %7s %8s\n", "thread", "busy_s", "wait_s", "wait%", "batches");
    auto row = [&](const char* name, const ThreadStats& s) {
        std::printf("%-10s %9.3f %9.3f %6.2f%% %8llu\n", name, s.busy_ns / 1e9, s.wait_ns / 1e9,
                    wall > 0 ? 100.0 * (s.wait_ns / 1e9) / wall : 0.0, (unsigned long long)s.batches);
    };
    row("reader", stats[0]);
    char name[24];
    for (unsigned w = 0; w < N; ++w) { std::snprintf(name, sizeof(name), "worker%u", w); row(name, stats[1 + w]); }
    for (unsigned mi = 0; mi < opt.mergers; ++mi) { std::snprintf(name, sizeof(name), "merger%u", mi); row(name, stats[1 + N + mi]); }
    row("writer", stats[N + opt.mergers + 1]);
    for (unsigned k = 0; k < K; ++k) { std::snprintf(name, sizeof(name), "indexer%u", k); row(name, stats[N + opt.mergers + 2 + k]); }
    return 0;
}
