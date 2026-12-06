// mt_common.h: shared building blocks for the multithreaded CME and NASDAQ parsers.
//
// The pipeline is the one from server/parsers/IEX/src/iex_parser_mt.cpp (see
// server/parsers/IEX/THREADING_DESIGN.md): a reader cuts the input into batches of whole
// pcap records, worker threads decode batches into their own output buffers, and a writer
// writes them in order. This header holds the parts that don't depend on the exchange:
//   - plat::       thread pinning and peak memory (Linux and Windows)
//   - BoundedQueue the mutex + condvar queue (locks are taken per batch, never per message)
//   - PcapInput    one or more input files, plain pcap or zstd-compressed (.pcap.zst),
//                  microsecond or nanosecond pcap; .zst files are decompressed by
//                  background threads, several files at once, so the reader isn't limited
//                  by one core's decompression speed
//   - udp_payload  Ethernet (+VLAN) / IPv4 / UDP header walk, so the parsers don't assume a
//                  fixed 42-byte header (the NASDAQ capture has a VLAN tag; CME doesn't)
//   - small formatting helpers (std::to_chars: no locks, no heap allocations)
//
// The IEX parser keeps its own copy of these pieces, so its output and timings are unchanged.
#pragma once

#include <algorithm>
#include <atomic>
#include <cerrno>
#include <charconv>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <memory>
#include <mutex>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

#ifndef MT_HAVE_ZSTD
#  if defined(__has_include)
#    if __has_include(<zstd.h>)
#      define MT_HAVE_ZSTD 1
#    endif
#  endif
#endif
#if MT_HAVE_ZSTD
#  include <zstd.h>
#endif

#ifdef _WIN32
#  ifndef NOMINMAX
#    define NOMINMAX
#  endif
#  ifndef WIN32_LEAN_AND_MEAN
#    define WIN32_LEAN_AND_MEAN
#  endif
#  include <windows.h>
#  include <psapi.h>
#else
#  include <dirent.h>
#  include <sched.h>
#  include <sys/resource.h>
#  include <sys/stat.h>
#endif

namespace mt {

using Clock = std::chrono::steady_clock;

inline uint64_t ns_since(Clock::time_point t0) {
    return static_cast<uint64_t>(
        std::chrono::duration_cast<std::chrono::nanoseconds>(Clock::now() - t0).count());
}

// ---------------------------------------------------------------------------------------
// Platform layer
// ---------------------------------------------------------------------------------------
namespace plat {

inline bool pin_this_thread(int cpu) {
#ifdef _WIN32
    if (cpu < 0 || cpu >= 64) return false;   // one processor group only
    return SetThreadAffinityMask(GetCurrentThread(), DWORD_PTR(1) << cpu) != 0;
#else
    cpu_set_t set;
    CPU_ZERO(&set);
    CPU_SET(cpu, &set);
    return sched_setaffinity(0, sizeof(set), &set) == 0;
#endif
}

inline uint64_t peak_rss_bytes() {
#ifdef _WIN32
    PROCESS_MEMORY_COUNTERS pmc;
    if (GetProcessMemoryInfo(GetCurrentProcess(), &pmc, sizeof(pmc))) return pmc.PeakWorkingSetSize;
    return 0;
#else
    struct rusage ru;
    if (getrusage(RUSAGE_SELF, &ru) == 0) return static_cast<uint64_t>(ru.ru_maxrss) * 1024;
    return 0;
#endif
}

inline bool is_directory(const std::string& path) {
#ifdef _WIN32
    DWORD a = GetFileAttributesA(path.c_str());
    return a != INVALID_FILE_ATTRIBUTES && (a & FILE_ATTRIBUTE_DIRECTORY);
#else
    struct stat st;
    return stat(path.c_str(), &st) == 0 && S_ISDIR(st.st_mode);
#endif
}

// File names (not paths) in a directory, unsorted.
inline std::vector<std::string> list_directory(const std::string& dir) {
    std::vector<std::string> names;
#ifdef _WIN32
    WIN32_FIND_DATAA fd;
    HANDLE h = FindFirstFileA((dir + "\\*").c_str(), &fd);
    if (h == INVALID_HANDLE_VALUE) return names;
    do {
        if (!(fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)) names.emplace_back(fd.cFileName);
    } while (FindNextFileA(h, &fd));
    FindClose(h);
#else
    DIR* d = opendir(dir.c_str());
    if (!d) return names;
    while (dirent* e = readdir(d)) {
        std::string n = e->d_name;
        if (n == "." || n == "..") continue;
        if (!is_directory(dir + "/" + n)) names.push_back(n);
    }
    closedir(d);
#endif
    return names;
}

}  // namespace plat

// ---------------------------------------------------------------------------------------
// Bounded MPMC queue (same as iex_parser_mt.cpp). alignas(64) keeps each queue's lock and
// indexes on their own cache lines, away from other queues (false sharing).
// ---------------------------------------------------------------------------------------
template <class T>
class alignas(64) BoundedQueue {
public:
    explicit BoundedQueue(size_t capacity) : ring_(std::max<size_t>(capacity, 1)) {}

    bool push(T v, uint64_t& wait_ns) {
        auto t0 = Clock::now();
        std::unique_lock<std::mutex> lk(m_);
        not_full_.wait(lk, [&] { return closed_ || count_ < ring_.size(); });
        if (closed_) { wait_ns += ns_since(t0); return false; }
        ring_[tail_] = std::move(v);
        tail_ = (tail_ + 1) % ring_.size();
        ++count_;
        lk.unlock();
        not_empty_.notify_one();
        wait_ns += ns_since(t0);
        return true;
    }
    bool push(T v) { uint64_t ignore = 0; return push(std::move(v), ignore); }

    bool pop(T& out, uint64_t& wait_ns) {
        auto t0 = Clock::now();
        std::unique_lock<std::mutex> lk(m_);
        not_empty_.wait(lk, [&] { return closed_ || count_ > 0; });
        if (count_ == 0) { wait_ns += ns_since(t0); return false; }   // closed and drained
        out = std::move(ring_[head_]);
        head_ = (head_ + 1) % ring_.size();
        --count_;
        lk.unlock();
        not_full_.notify_one();
        wait_ns += ns_since(t0);
        return true;
    }
    bool pop(T& out) { uint64_t ignore = 0; return pop(out, ignore); }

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

// Per-thread statistics; each thread stores its copy once at exit.
struct alignas(64) ThreadStats {
    uint64_t busy_ns = 0;
    uint64_t wait_ns = 0;
    uint64_t batches = 0;
};

// ---------------------------------------------------------------------------------------
// Loads and formatting
// ---------------------------------------------------------------------------------------
template <class T>
inline T load_le(const char* p) {
    T v;
    std::memcpy(&v, p, sizeof(T));
    return v;
}
inline uint16_t load_be16(const char* p) {
    const auto* u = reinterpret_cast<const unsigned char*>(p);
    return static_cast<uint16_t>((u[0] << 8) | u[1]);
}
inline uint32_t load_be32(const char* p) {
    const auto* u = reinterpret_cast<const unsigned char*>(p);
    return (uint32_t(u[0]) << 24) | (uint32_t(u[1]) << 16) | (uint32_t(u[2]) << 8) | uint32_t(u[3]);
}
inline uint64_t load_be48(const char* p) {
    return (uint64_t(load_be16(p)) << 32) | load_be32(p + 2);
}
inline uint64_t load_be64(const char* p) {
    return (uint64_t(load_be32(p)) << 32) | load_be32(p + 4);
}

template <class Int>
inline void append_int(std::string& out, Int v) {
    char buf[24];
    auto res = std::to_chars(buf, buf + sizeof(buf), v);
    out.append(buf, static_cast<size_t>(res.ptr - buf));
}

// Fixed-point integer -> exact decimal text with `decimals` digits after the point,
// e.g. (1234500, 4) -> "123.4500".
inline void append_fixed_point(std::string& out, uint64_t v, unsigned decimals) {
    static const uint64_t kPow10[] = {1ull, 10ull, 100ull, 1000ull, 10000ull, 100000ull, 1000000ull,
                                      10000000ull, 100000000ull, 1000000000ull};
    const uint64_t scale = kPow10[decimals];
    append_int(out, v / scale);
    if (decimals == 0) return;
    out.push_back('.');
    char buf[16];
    uint64_t frac = v % scale;
    for (int i = static_cast<int>(decimals) - 1; i >= 0; --i) { buf[i] = char('0' + frac % 10); frac /= 10; }
    out.append(buf, decimals);
}

// Signed fixed-point integer -> exact decimal, trailing zeros removed (and the point too if
// nothing is left after it): (5998250000000, 9) -> "5998.25", (-1500000000, 9) -> "-1.5".
inline void append_decimal_trimmed(std::string& out, int64_t v, unsigned decimals) {
    static const uint64_t kPow10[] = {1ull, 10ull, 100ull, 1000ull, 10000ull, 100000ull, 1000000ull,
                                      10000000ull, 100000000ull, 1000000000ull};
    uint64_t mag = v < 0 ? 0 - static_cast<uint64_t>(v) : static_cast<uint64_t>(v);
    if (v < 0) out.push_back('-');
    const uint64_t scale = kPow10[decimals];
    append_int(out, mag / scale);
    uint64_t frac = mag % scale;
    if (frac == 0) return;
    char buf[16];
    unsigned n = decimals;
    for (int i = static_cast<int>(decimals) - 1; i >= 0; --i) { buf[i] = char('0' + frac % 10); frac /= 10; }
    while (n > 0 && buf[n - 1] == '0') --n;
    out.push_back('.');
    out.append(buf, n);
}

// "2-5,8,10-11" -> {2,3,4,5,8,10,11}
inline bool parse_cpu_list(const std::string& s, std::vector<int>& out) {
    size_t i = 0;
    while (i < s.size()) {
        size_t j = s.find(',', i);
        if (j == std::string::npos) j = s.size();
        std::string part = s.substr(i, j - i);
        size_t dash = part.find('-');
        try {
            if (dash == std::string::npos) {
                out.push_back(std::stoi(part));
            } else {
                int a = std::stoi(part.substr(0, dash)), b = std::stoi(part.substr(dash + 1));
                if (a > b || a < 0) return false;
                for (int c = a; c <= b; ++c) out.push_back(c);
            }
        } catch (...) { return false; }
        i = j + 1;
    }
    return !out.empty();
}

// One symbol per line; CR (CRLF files), surrounding spaces and empty lines are dropped.
inline bool read_symbol_file(const std::string& path, std::vector<std::string>& out) {
    std::FILE* f = std::fopen(path.c_str(), "rb");
    if (!f) return false;
    std::string line;
    int c;
    auto flush = [&] {
        size_t a = line.find_first_not_of(" \t\r");
        size_t b = line.find_last_not_of(" \t\r");
        if (a != std::string::npos) out.push_back(line.substr(a, b - a + 1));
        line.clear();
    };
    while ((c = std::fgetc(f)) != EOF) {
        if (c == '\n') flush(); else line.push_back(static_cast<char>(c));
    }
    flush();
    std::fclose(f);
    return true;
}

// ---------------------------------------------------------------------------------------
// Network headers. Returns the UDP payload of an Ethernet frame (any number of 802.1Q /
// 802.1ad VLAN tags, IPv4, UDP), or false for anything else (ARP, IPv6, TCP, fragments,
// truncated frames). The payload length comes from the UDP header, so Ethernet padding on
// short frames is not mistaken for data.
// ---------------------------------------------------------------------------------------
struct UdpPayload {
    const char* data = nullptr;
    size_t len = 0;
    uint32_t dst_ip = 0;     // host order
    uint16_t dst_port = 0;
};

inline bool udp_payload(const char* frame, size_t caplen, UdpPayload& out) {
    if (caplen < 14) return false;
    size_t off = 12;
    uint16_t et = load_be16(frame + off);
    off += 2;
    while (et == 0x8100 || et == 0x88a8) {
        if (off + 4 > caplen) return false;
        et = load_be16(frame + off + 2);
        off += 4;
    }
    if (et != 0x0800 || off + 20 > caplen) return false;
    const auto* ip = reinterpret_cast<const unsigned char*>(frame + off);
    if ((ip[0] >> 4) != 4) return false;
    const size_t ihl = static_cast<size_t>(ip[0] & 0x0F) * 4;
    if (ihl < 20 || ip[9] != 17) return false;                       // UDP only
    if ((load_be16(frame + off + 6) & 0x3FFF) != 0) return false;   // MF flag or fragment offset
    out.dst_ip = load_be32(frame + off + 16);
    off += ihl;
    if (off + 8 > caplen) return false;
    const size_t udp_len = load_be16(frame + off + 4);
    out.dst_port = load_be16(frame + off + 2);
    if (udp_len < 8 || off + udp_len > caplen) return false;        // truncated capture
    out.data = frame + off + 8;
    out.len = udp_len - 8;
    return true;
}

// ---------------------------------------------------------------------------------------
// Input: a list of pcap files, plain or zstd-compressed, read in order.
// ---------------------------------------------------------------------------------------
constexpr size_t kPcapGlobalHeaderLen = 24;
constexpr size_t kPcapRecordHeaderLen = 16;

inline bool ends_with(const std::string& s, const std::string& suf) {
    return s.size() >= suf.size() && s.compare(s.size() - suf.size(), suf.size(), suf) == 0;
}

// The input argument can be:
//   - a file                       one capture (.pcap or .pcap.zst)
//   - a directory                  every *.pcap / *.pcap.zst in it, sorted by name
//   - @list.txt                    one path per line, read in that order
inline bool expand_inputs(const std::string& arg, std::vector<std::string>& out, std::string& err) {
    if (!arg.empty() && arg[0] == '@') {
        std::vector<std::string> lines;
        if (!read_symbol_file(arg.substr(1), lines)) { err = "cannot open list file " + arg.substr(1); return false; }
        for (auto& l : lines) if (l[0] != '#') out.push_back(l);
    } else if (plat::is_directory(arg)) {
        std::vector<std::string> names = plat::list_directory(arg);
        std::sort(names.begin(), names.end());
        for (auto& n : names)
            if (ends_with(n, ".pcap") || ends_with(n, ".pcap.zst")) out.push_back(arg + "/" + n);
    } else {
        out.push_back(arg);
    }
    if (out.empty()) { err = "no .pcap or .pcap.zst files in " + arg; return false; }
    return true;
}

class PcapInput {
public:
    struct FileInfo {
        std::string path;
        size_t index = 0;
        bool nsec = false;   // timestamps are seconds + nanoseconds (else microseconds)
    };

    // decomp_threads: background zstd threads (0 = decompress in the calling thread).
    // buffer_bytes: how far ahead each of them may decompress (default 24 MiB). A file is one
    // zstd frame, decompressed by one thread; a bigger buffer lets the threads working on the
    // next files run further ahead, so several files decompress at once.
    PcapInput(std::vector<std::string> paths, unsigned decomp_threads, size_t buffer_bytes = 24u << 20)
        : paths_(std::move(paths)), slots_(paths_.size()),
          chunks_per_thread_(std::max<size_t>(2, buffer_bytes / kChunkBytes)) {
        for (size_t i = 0; i < paths_.size(); ++i) {
            slots_[i] = std::make_unique<FileSlot>(chunks_per_thread_ + 1);
            slots_[i]->zst = ends_with(paths_[i], ".zst");
        }
        size_t n_zst = 0;
        for (auto& s : slots_) n_zst += s->zst;
        unsigned k = static_cast<unsigned>(std::min<size_t>(decomp_threads, n_zst));
        for (unsigned t = 0; t < k; ++t) {
            auto d = std::make_unique<Decompressor>(chunks_per_thread_ + 1);
            for (size_t c = 0; c < chunks_per_thread_; ++c) {
                d->chunks.push_back(std::make_unique<Chunk>());
                d->chunks.back()->owner = d.get();
                d->free_q.push(d->chunks.back().get());
            }
            decomps_.push_back(std::move(d));
        }
        for (auto& d : decomps_) {
            Decompressor* dp = d.get();
            dp->thread = std::thread([this, dp] { decompress_loop(*dp); });
        }
    }

    ~PcapInput() { shutdown(); }

    PcapInput(const PcapInput&) = delete;
    PcapInput& operator=(const PcapInput&) = delete;

    // Opens the next file and checks its global header. Returns false after the last file.
    // Throws on an unreadable or non-pcap file.
    bool next_file(FileInfo& info) {
        close_current();
        if (next_index_ >= paths_.size()) return false;
        cur_ = next_index_++;
        FileSlot& s = *slots_[cur_];
        if (s.zst && decomps_.empty()) {
#if MT_HAVE_ZSTD
            inline_z_ = std::make_unique<ZReader>();
            if (!inline_z_->open(paths_[cur_])) throw std::runtime_error("cannot open " + paths_[cur_]);
#else
            throw std::runtime_error(paths_[cur_] + " is zstd-compressed but this build has no zstd support "
                                     "(rebuild with libzstd, or decompress it first: zstd -d)");
#endif
        } else if (!s.zst) {
            plain_ = std::fopen(paths_[cur_].c_str(), "rb");
            if (!plain_) throw std::runtime_error("cannot open " + paths_[cur_]);
            std::setvbuf(plain_, nullptr, _IONBF, 0);   // we always read big chunks
        }
        unsigned char gh[kPcapGlobalHeaderLen];
        if (read_exact(reinterpret_cast<char*>(gh), sizeof(gh)) != sizeof(gh))
            throw std::runtime_error(paths_[cur_] + " is too short to be a pcap file");
        const uint32_t magic = load_le<uint32_t>(reinterpret_cast<const char*>(gh));
        info.path = paths_[cur_];
        info.index = cur_;
        if (magic == 0xa1b2c3d4u) info.nsec = false;
        else if (magic == 0xa1b23c4du) info.nsec = true;
        else if (magic == 0x0a0d0d0au)
            throw std::runtime_error(paths_[cur_] + " is pcapng. Convert it first: editcap -F pcap <in> <out>");
        else
            throw std::runtime_error(paths_[cur_] + " is not a little-endian pcap file");
        const uint32_t linktype = load_le<uint32_t>(reinterpret_cast<const char*>(gh) + 20);
        if (linktype != 1)
            throw std::runtime_error(paths_[cur_] + ": link type " + std::to_string(linktype) + " is not Ethernet (1)");
        bytes_out_ += kPcapGlobalHeaderLen;
        return true;
    }

    // Reads up to n bytes of the current file. Returns 0 at its end.
    size_t read(char* dst, size_t n) {
        size_t got = 0;
        if (plain_) {
            got = std::fread(dst, 1, n, plain_);
            if (got < n && std::ferror(plain_)) throw std::runtime_error("read error on " + paths_[cur_]);
        }
#if MT_HAVE_ZSTD
        else if (inline_z_) {
            got = inline_z_->read(dst, n);
        }
#endif
        else if (cur_ < slots_.size() && slots_[cur_]->zst) {
            got = read_from_chunks(dst, n);
        }
        bytes_out_ += got;
        return got;
    }

    uint64_t bytes_out() const { return bytes_out_; }   // pcap bytes delivered (after decompression)
    size_t file_count() const { return paths_.size(); }
    unsigned decomp_threads() const { return static_cast<unsigned>(decomps_.size()); }

    // Stop the decompressors first (closing their queues wakes them), then release the
    // current file. close_current() must not wait for more chunks once stop_ is set.
    void shutdown() {
        if (shut_) return;
        shut_ = true;
        stop_.store(true);
        for (auto& s : slots_) s->q.close();
        for (auto& d : decomps_) d->free_q.close();
        for (auto& d : decomps_) if (d->thread.joinable()) d->thread.join();
        close_current();
    }

private:
    static constexpr size_t kChunkBytes = 4u << 20;

    struct Decompressor;
    struct Chunk {
        std::vector<char> data;
        size_t len = 0;
        bool eof = false;        // last chunk of its file (may be empty)
        std::string error;       // non-empty: decompression failed
        Decompressor* owner = nullptr;
    };
    struct FileSlot {
        bool zst = false;
        explicit FileSlot(size_t depth) : q(depth) {}
        BoundedQueue<Chunk*> q;
    };
    struct Decompressor {
        std::vector<std::unique_ptr<Chunk>> chunks;
        explicit Decompressor(size_t depth) : free_q(depth) {}
        BoundedQueue<Chunk*> free_q;
        std::thread thread;
    };

#if MT_HAVE_ZSTD
    // Streaming zstd decompression of one file.
    class ZReader {
    public:
        bool open(const std::string& path) {
            f_ = std::fopen(path.c_str(), "rb");
            if (!f_) return false;
            std::setvbuf(f_, nullptr, _IONBF, 0);
            dctx_ = ZSTD_createDCtx();
            in_buf_.resize(1u << 20);
            return dctx_ != nullptr;
        }
        // Fill dst with up to n decompressed bytes; 0 = end of file. Throws on corrupt data.
        size_t read(char* dst, size_t n) {
            ZSTD_outBuffer out{dst, n, 0};
            while (out.pos < out.size) {
                if (in_.pos == in_.size && !in_eof_) {
                    size_t got = std::fread(in_buf_.data(), 1, in_buf_.size(), f_);
                    if (got == 0) in_eof_ = true;
                    else in_ = ZSTD_inBuffer{in_buf_.data(), got, 0};
                }
                const size_t out_before = out.pos, in_before = in_.pos;
                size_t r = ZSTD_decompressStream(dctx_, &out, &in_);
                if (ZSTD_isError(r)) throw std::runtime_error(std::string("zstd: ") + ZSTD_getErrorName(r));
                // r == 0 means a frame just ended. A call that makes no progress returns a size
                // hint for the next frame instead, so only calls that did something count.
                if (out.pos != out_before || in_.pos != in_before) mid_frame_ = r != 0;
                // Input used up and the decoder had nothing left to flush: end of file.
                if (in_eof_ && in_.pos == in_.size && out.pos == out_before) break;
            }
            if (out.pos == 0 && in_eof_ && mid_frame_)
                throw std::runtime_error("zstd: file ends in the middle of a frame (truncated download?)");
            return out.pos;
        }
        ~ZReader() {
            if (dctx_) ZSTD_freeDCtx(dctx_);
            if (f_) std::fclose(f_);
        }
    private:
        std::FILE* f_ = nullptr;
        ZSTD_DCtx* dctx_ = nullptr;
        std::vector<char> in_buf_;
        ZSTD_inBuffer in_{nullptr, 0, 0};
        bool in_eof_ = false;
        bool mid_frame_ = false;
    };
#endif

    // Each decompressor thread takes the next .zst file (in list order) and streams it into
    // that file's queue. A thread only ever uses its own chunks, so a file that is ahead of
    // the reader can never starve the file the reader is waiting on (no deadlock), and the
    // memory is bounded by threads x buffer_bytes.
    void decompress_loop(Decompressor& d) {
        for (;;) {
            size_t idx;
            {
                std::lock_guard<std::mutex> lk(claim_m_);
                while (claim_next_ < slots_.size() && !slots_[claim_next_]->zst) ++claim_next_;
                if (claim_next_ >= slots_.size()) return;
                idx = claim_next_++;
            }
            FileSlot& s = *slots_[idx];
#if MT_HAVE_ZSTD
            ZReader z;
            bool ok = z.open(paths_[idx]);
            for (;;) {
                Chunk* c = nullptr;
                if (!d.free_q.pop(c)) return;   // shutting down
                c->len = 0; c->eof = false; c->error.clear();
                if (c->data.size() < kChunkBytes) c->data.resize(kChunkBytes);
                if (!ok) { c->error = "cannot open " + paths_[idx]; c->eof = true; }
                else {
                    try {
                        c->len = z.read(c->data.data(), kChunkBytes);
                        c->eof = c->len == 0;
                    } catch (const std::exception& e) {
                        c->error = paths_[idx] + ": " + e.what();
                        c->eof = true;
                    }
                }
                const bool last = c->eof;
                if (!s.q.push(c)) return;
                if (last || stop_.load()) break;
            }
#else
            (void)d; (void)s;
            return;
#endif
        }
    }

    size_t read_from_chunks(char* dst, size_t n) {
        size_t got = 0;
        FileSlot& s = *slots_[cur_];
        while (got < n && !cur_eof_) {
            if (!chunk_ || chunk_pos_ == chunk_->len) {
                if (chunk_) { recycle(chunk_); chunk_ = nullptr; }
                Chunk* c = nullptr;
                if (!s.q.pop(c)) throw std::runtime_error("input pipeline closed");
                if (!c->error.empty()) {
                    std::string e = c->error;
                    recycle(c);
                    cur_eof_ = true;   // the decompressor has stopped on this file: nothing to drain
                    throw std::runtime_error(e);
                }
                if (c->eof) { recycle(c); cur_eof_ = true; break; }
                chunk_ = c;
                chunk_pos_ = 0;
            }
            size_t take = std::min(n - got, chunk_->len - chunk_pos_);
            std::memcpy(dst + got, chunk_->data.data() + chunk_pos_, take);
            chunk_pos_ += take;
            got += take;
        }
        return got;
    }

    void recycle(Chunk* c) { c->owner->free_q.push(c); }

    size_t read_exact(char* dst, size_t n) {
        size_t got = 0;
        while (got < n) {
            size_t r = read(dst + got, n - got);
            if (r == 0) break;
            got += r;
        }
        bytes_out_ -= got;   // next_file() adds the global header itself
        return got;
    }

    void close_current() {
        if (plain_) { std::fclose(plain_); plain_ = nullptr; }
#if MT_HAVE_ZSTD
        inline_z_.reset();
#endif
        if (chunk_) { recycle(chunk_); chunk_ = nullptr; }
        // Drain the rest of an abandoned .zst file so its decompressor can move on.
        if (cur_ < slots_.size() && slots_[cur_]->zst && !decomps_.empty() && !cur_eof_ && !stop_.load()) {
            Chunk* c = nullptr;
            while (slots_[cur_]->q.pop(c)) {
                bool last = c->eof;
                recycle(c);
                if (last) break;
            }
        }
        cur_eof_ = false;
        chunk_pos_ = 0;
    }

    std::vector<std::string> paths_;
    std::vector<std::unique_ptr<FileSlot>> slots_;
    std::vector<std::unique_ptr<Decompressor>> decomps_;
    size_t chunks_per_thread_;
    std::mutex claim_m_;
    size_t claim_next_ = 0;
    std::atomic<bool> stop_{false};
    bool shut_ = false;

    size_t next_index_ = 0;
    size_t cur_ = static_cast<size_t>(-1);
    std::FILE* plain_ = nullptr;
#if MT_HAVE_ZSTD
    std::unique_ptr<ZReader> inline_z_;
#endif
    Chunk* chunk_ = nullptr;
    size_t chunk_pos_ = 0;
    bool cur_eof_ = false;
    uint64_t bytes_out_ = 0;
};

// Capture timestamp of a pcap record header in nanoseconds since the epoch.
inline int64_t record_time_ns(const char* rec_hdr, bool nsec) {
    const uint32_t sec = load_le<uint32_t>(rec_hdr);
    const uint32_t frac = load_le<uint32_t>(rec_hdr + 4);
    return static_cast<int64_t>(sec) * 1000000000LL + static_cast<int64_t>(frac) * (nsec ? 1 : 1000);
}

// ---------------------------------------------------------------------------------------
// Batch cutting, shared by both parsers' readers. Fills `buf` (from `carry`, then fresh
// input) and returns the end of the last complete pcap record. Whatever follows goes back
// into `carry`. `packets` counts the records. `eof` is set when the current file has ended.
// ---------------------------------------------------------------------------------------
inline size_t fill_batch(PcapInput& in, std::vector<char>& buf, std::vector<char>& carry,
                         size_t batch_bytes, uint64_t& packets, bool& eof, size_t& len_out) {
    size_t len = carry.size();
    if (buf.size() < len + batch_bytes) buf.resize(len + batch_bytes);
    if (len) std::memcpy(buf.data(), carry.data(), len);
    carry.clear();
    size_t cut = 0;
    packets = 0;
    for (;;) {
        size_t got = 0;
        while (len < buf.size()) {   // fill the buffer (zstd hands out up to 4 MiB at a time)
            size_t r = in.read(buf.data() + len, buf.size() - len);
            if (r == 0) { eof = true; break; }
            len += r;
            got += r;
        }
        while (cut + kPcapRecordHeaderLen <= len) {
            const uint32_t incl = load_le<uint32_t>(buf.data() + cut + 8);
            const size_t rec_end = cut + kPcapRecordHeaderLen + incl;
            if (rec_end > len) break;
            cut = rec_end;
            ++packets;
        }
        if (cut > 0 || eof) break;
        // One record is bigger than the buffer: grow it and read more.
        size_t need = kPcapRecordHeaderLen + (len >= kPcapRecordHeaderLen ? load_le<uint32_t>(buf.data() + 8) : 0);
        buf.resize(std::max(need, len + batch_bytes));
        (void)got;
    }
    if (cut < len) carry.assign(buf.data() + cut, buf.data() + len);
    len_out = cut;
    return cut;
}

}  // namespace mt
