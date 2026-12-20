// mt_common.h: shared building blocks for the multithreaded CME and NASDAQ parsers.
//
// The pipeline is the one from server/parsers/IEX/src/iex_parser_mt.cpp (see
// server/parsers/IEX/THREADING_DESIGN.md): a reader cuts the input into batches of whole
// pcap records, worker threads decode batches into their own output buffers, and a writer
// writes them in order. This header holds the parts that don't depend on the exchange:
//   - plat::       thread pinning and peak memory (Linux and Windows)
//   - BoundedQueue the mutex + condvar queue (locks are taken per batch, never per message)
//   - PcapInput    one or more input files, plain pcap or zstd-compressed (.pcap.zst),
//                  microsecond or nanosecond pcap. Input threads decompress .zst files
//                  (several files at once, or the frames of a seekable file written by
//                  make_seekable.cpp) and read plain pcap in pieces, so the reader isn't
//                  limited by one core. Batches point straight into the chunks they wrote
//                  (zero-copy); --io mmap maps plain pcap
//   - RowWriter    writes one CSV row into a string through a pointer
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
#include <deque>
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
#  include <fcntl.h>
#  include <sched.h>
#  include <sys/mman.h>
#  include <unistd.h>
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
#elif defined(__APPLE__)
    (void)cpu;
    return false;  // macOS has no sched_setaffinity.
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
    if (getrusage(RUSAGE_SELF, &ru) == 0) {
#ifdef __APPLE__
        return static_cast<uint64_t>(ru.ru_maxrss);  // Already in bytes.
#else
        return static_cast<uint64_t>(ru.ru_maxrss) * 1024;
#endif
    }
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

// Size of a regular file; false if it can't be read.
inline bool file_size(const std::string& path, uint64_t& out) {
#ifdef _WIN32
    WIN32_FILE_ATTRIBUTE_DATA a;
    if (!GetFileAttributesExA(path.c_str(), GetFileExInfoStandard, &a)) return false;
    if (a.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) return false;
    out = (uint64_t(a.nFileSizeHigh) << 32) | a.nFileSizeLow;
    return true;
#else
    struct stat st;
    if (stat(path.c_str(), &st) != 0 || !S_ISREG(st.st_mode)) return false;
    out = static_cast<uint64_t>(st.st_size);
    return true;
#endif
}

inline bool seek_to(std::FILE* f, uint64_t off) {
#ifdef _WIN32
    return _fseeki64(f, static_cast<__int64>(off), SEEK_SET) == 0;
#else
    return fseeko(f, static_cast<off_t>(off), SEEK_SET) == 0;
#endif
}

// Read-only mapping of a whole file (ported from iex_parser_mt.cpp). Used by --io mmap: a
// batch is then a range of the mapping, so the reader copies nothing. It is opt-in because
// the IEX measurements showed it only wins when the file is already in the page cache; on a
// cold file the reader takes every page fault itself (Linux, 41 GB: mmap 97.7 s vs read()
// 40.6 s). Held through a shared_ptr, so it stays mapped until the last batch using it is done.
class MappedFile {
public:
    const char* data = nullptr;
    size_t size = 0;

    bool open(const std::string& path, std::string& err) {
#ifdef _WIN32
        file_ = CreateFileA(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING,
                            FILE_ATTRIBUTE_NORMAL | FILE_FLAG_SEQUENTIAL_SCAN, nullptr);
        if (file_ == INVALID_HANDLE_VALUE) { err = "CreateFile failed"; return false; }
        LARGE_INTEGER sz;
        if (!GetFileSizeEx(file_, &sz)) { err = "GetFileSizeEx failed"; return false; }
        if (GetFileType(file_) != FILE_TYPE_DISK) { err = "not a regular file"; return false; }
        size = static_cast<size_t>(sz.QuadPart);
        if (size == 0) { err = "empty file"; return false; }
        mapping_ = CreateFileMappingA(file_, nullptr, PAGE_READONLY, 0, 0, nullptr);
        if (!mapping_) { err = "CreateFileMapping failed"; return false; }
        data = static_cast<const char*>(MapViewOfFile(mapping_, FILE_MAP_READ, 0, 0, 0));
        if (!data) { err = "MapViewOfFile failed"; return false; }
        return true;
#else
        fd_ = ::open(path.c_str(), O_RDONLY);
        if (fd_ < 0) { err = std::string("open: ") + std::strerror(errno); return false; }
        struct stat st;
        if (fstat(fd_, &st) != 0) { err = std::string("fstat: ") + std::strerror(errno); return false; }
        if (!S_ISREG(st.st_mode)) { err = "not a regular file (pipe or device)"; return false; }
        size = static_cast<size_t>(st.st_size);
        if (size == 0) { err = "empty file"; return false; }
        void* p = mmap(nullptr, size, PROT_READ, MAP_PRIVATE, fd_, 0);
        if (p == MAP_FAILED) { err = std::string("mmap: ") + std::strerror(errno); return false; }
        data = static_cast<const char*>(p);
        madvise(p, size, MADV_SEQUENTIAL);   // aggressive readahead; pages behind us can go early
        return true;
#endif
    }

    // Ask the OS to start reading [off, off+len) now. Helps only on a cold file. No-op on Windows.
    void prefetch(size_t off, size_t len) const {
#ifndef _WIN32
        if (off >= size) return;
        static const size_t page = static_cast<size_t>(sysconf(_SC_PAGESIZE));
        const size_t a = off & ~(page - 1);
        const size_t e = std::min(size, off + len);
        madvise(const_cast<char*>(data) + a, e - a, MADV_WILLNEED);
#else
        (void)off; (void)len;
#endif
    }

    MappedFile() = default;
    MappedFile(const MappedFile&) = delete;
    MappedFile& operator=(const MappedFile&) = delete;
    ~MappedFile() {
#ifdef _WIN32
        if (data) UnmapViewOfFile(data);
        if (mapping_) CloseHandle(mapping_);
        if (file_ != INVALID_HANDLE_VALUE) CloseHandle(file_);
#else
        if (data) munmap(const_cast<char*>(data), size);
        if (fd_ >= 0) ::close(fd_);
#endif
    }

private:
#ifdef _WIN32
    HANDLE file_ = INVALID_HANDLE_VALUE;
    HANDLE mapping_ = nullptr;
#else
    int fd_ = -1;
#endif
};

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

// Writes one row of text into a string: makes room for `max_len` bytes once, writes
// through a pointer, and trims the string to what was written in done(). Much cheaper than
// a dozen append()/push_back() calls, each checking capacity.
class RowWriter {
public:
    RowWriter(std::string& s, size_t max_len) : s_(s), start_(s.size()) {
        s.resize(start_ + max_len);
        p_ = &s[start_];
        end_ = p_ + max_len;
    }
    void ch(char c) { *p_++ = c; }
    void str(const char* d, size_t n) { std::memcpy(p_, d, n); p_ += n; }
    void str(const char* d) { str(d, std::strlen(d)); }
    template <class Int>
    void num(Int v) { p_ = std::to_chars(p_, end_, v).ptr; }
    // Same text as append_fixed_point.
    void fixed(uint64_t v, unsigned decimals) {
        static const uint64_t kPow10[] = {1ull, 10ull, 100ull, 1000ull, 10000ull, 100000ull, 1000000ull,
                                          10000000ull, 100000000ull, 1000000000ull};
        const uint64_t scale = kPow10[decimals];
        num(v / scale);
        if (decimals == 0) return;
        *p_++ = '.';
        uint64_t frac = v % scale;
        for (int i = static_cast<int>(decimals) - 1; i >= 0; --i) { p_[i] = char('0' + frac % 10); frac /= 10; }
        p_ += decimals;
    }
    size_t done() {   // returns the string's new size
        const size_t n = start_ + static_cast<size_t>(p_ - &s_[start_]);
        s_.resize(n);
        return n;
    }

private:
    std::string& s_;
    size_t start_;
    char* p_;
    char* end_;
};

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

// How the input reaches the batches (--io):
//   auto  default. .zst input is zero-copy: a batch points straight into the chunk its
//         decompressor thread wrote. Plain pcap is read() into the batch buffers.
//   read  everything is copied into the batch buffers (the original behaviour; for comparison)
//   mmap  as auto, and plain pcap is memory-mapped: a batch is a range of the mapping.
//         Opt-in, because it is only faster when the file is already in the page cache
//         (see plat::MappedFile).
enum class IoMode { Auto, Read, Mmap };

inline bool parse_io_mode(const std::string& s, IoMode& out) {
    if (s == "auto") out = IoMode::Auto;
    else if (s == "read") out = IoMode::Read;
    else if (s == "mmap") out = IoMode::Mmap;
    else return false;
    return true;
}

inline const char* io_mode_name(IoMode m) {
    return m == IoMode::Read ? "read" : m == IoMode::Mmap ? "mmap" : "auto";
}

// One batch's input: whole pcap records. `data` points into the caller's buffer (copied) or
// into memory that PcapInput lends out (zero-copy). `hold` keeps lent memory alive: reset it
// as soon as the records have been decoded, so the memory can be reused. Every hold must be
// released before the PcapInput is destroyed.
struct BatchInput {
    const char* data = nullptr;
    size_t len = 0;
    uint64_t packets = 0;
    std::shared_ptr<const void> hold;
};

class PcapInput {
public:
    struct FileInfo {
        std::string path;
        size_t index = 0;
        bool nsec = false;   // timestamps are seconds + nanoseconds (else microseconds)
    };

    // input_threads: background threads that decompress .zst input and, with --io auto, read
    //   plain pcap in parallel 4 MiB ranges (0 = everything in the calling thread, copied).
    // buffer_bytes: how far ahead each of them may run (default 24 MiB). A bigger buffer lets
    //   the threads working on later pieces of the input run further ahead.
    PcapInput(std::vector<std::string> paths, unsigned input_threads, size_t buffer_bytes = 24u << 20,
              IoMode io = IoMode::Auto)
        : paths_(std::move(paths)), files_(paths_.size()), io_(io),
          chunks_per_thread_(std::max<size_t>(2, buffer_bytes / kChunkBytes)) {
        bool any_background = false;
        for (size_t i = 0; i < paths_.size(); ++i) {
            files_[i].zst = ends_with(paths_[i], ".zst");
            files_[i].background = input_threads > 0 && (files_[i].zst || io_ == IoMode::Auto);
            any_background |= files_[i].background;
        }
        const unsigned k = any_background ? input_threads : 0;
        for (unsigned t = 0; t < k; ++t) {
            auto l = std::make_unique<Loader>(chunks_per_thread_ + 1);
            for (size_t c = 0; c < chunks_per_thread_; ++c) {
                Chunk* ch = new_chunk();
                ch->owner = l.get();
                l->free_q.push(ch);
            }
            loaders_.push_back(std::move(l));
        }
        for (auto& l : loaders_) {
            Loader* lp = l.get();
            lp->thread = std::thread([this, lp] { loader_loop(*lp); });
        }
    }

    ~PcapInput() {
        shutdown();
        // Keep the chunks for the next PcapInput of this process (CME's definition scan is
        // followed by the main pass): their pages are already mapped and touched.
        ChunkPool& pool = chunk_pool();
        std::lock_guard<std::mutex> lk(pool.m);
        for (auto& c : chunk_store_) pool.chunks.push_back(std::move(c));
    }

    PcapInput(const PcapInput&) = delete;
    PcapInput& operator=(const PcapInput&) = delete;

    // Opens the next file and checks its global header. Returns false after the last file.
    // Throws on an unreadable or non-pcap file.
    bool next_file(FileInfo& info) {
        close_current();
        if (next_index_ >= paths_.size()) return false;
        cur_ = next_index_++;
        const FileState& f = files_[cur_];
        unsigned char gh[kPcapGlobalHeaderLen];
        if (!f.zst && io_ == IoMode::Mmap) {
            auto m = std::make_shared<plat::MappedFile>();
            std::string why;
            if (!m->open(paths_[cur_], why)) throw std::runtime_error("cannot memory-map " + paths_[cur_] + ": " + why);
            if (m->size < kPcapGlobalHeaderLen) throw std::runtime_error(paths_[cur_] + " is too short to be a pcap file");
            std::memcpy(gh, m->data, sizeof(gh));
            mapped_ = std::move(m);
            map_off_ = kPcapGlobalHeaderLen;
            mode_ = Mode::Mapped;
        } else {
            if (f.background) {
                mode_ = io_ == IoMode::Read ? Mode::Copied : Mode::Chunks;
            } else if (f.zst) {
#if MT_HAVE_ZSTD
                inline_z_ = std::make_unique<ZReader>();
                if (!inline_z_->open(paths_[cur_])) throw std::runtime_error("cannot open " + paths_[cur_]);
                mode_ = Mode::Copied;
#else
                throw std::runtime_error(paths_[cur_] + " is zstd-compressed but this build has no zstd support "
                                         "(rebuild with libzstd, or decompress it first: zstd -d)");
#endif
            } else {
                plain_ = std::fopen(paths_[cur_].c_str(), "rb");
                if (!plain_) throw std::runtime_error("cannot open " + paths_[cur_]);
                std::setvbuf(plain_, nullptr, _IONBF, 0);   // we always read big chunks
                mode_ = Mode::Copied;
            }
            if (read_exact(reinterpret_cast<char*>(gh), sizeof(gh)) != sizeof(gh))
                throw std::runtime_error(paths_[cur_] + " is too short to be a pcap file");
        }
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

    // The next batch of the current file: whole pcap records, ending at the first record
    // boundary at or past max_bytes (or earlier, at the end of a chunk). It is zero-copy when
    // the current file allows it (see IoMode), else copied into `buf`. Returns false at the
    // end of the file; truncated_bytes() then gives the size of an incomplete last record,
    // which is dropped.
    bool next_batch(BatchInput& out, std::vector<char>& buf, size_t max_bytes) {
        out.hold.reset();
        out.data = nullptr;
        out.len = 0;
        out.packets = 0;
        if (file_done_) return false;
        bool got = false;
        switch (mode_) {
            case Mode::Mapped: got = next_mapped(out, max_bytes); break;
            case Mode::Chunks: got = next_from_chunk(out, buf, max_bytes); break;
            case Mode::Copied: got = next_copied(out, buf, max_bytes); break;
            case Mode::None: break;
        }
        if (!got) file_done_ = true;
        return got;
    }

    // Bytes of an incomplete last record in the current file (valid once next_batch() has
    // returned false).
    uint64_t truncated_bytes() const { return trunc_; }
    // The current file's batches point into lent memory (mmap or background chunks).
    bool zero_copy() const { return mode_ == Mode::Mapped || mode_ == Mode::Chunks; }

    uint64_t bytes_out() const { return bytes_out_; }   // pcap bytes delivered (after decompression)
    size_t file_count() const { return paths_.size(); }
    unsigned input_threads() const { return static_cast<unsigned>(loaders_.size()); }
    unsigned decomp_threads() const { return input_threads(); }
    IoMode io_mode() const { return io_; }

    // Stop the loaders first (closing their queues wakes them), then release the current
    // file. close_current() must not wait for more chunks once stop_ is set.
    void shutdown() {
        if (shut_) return;
        shut_ = true;
        stop_.store(true);
        {
            std::lock_guard<std::mutex> lk(claim_m_);
            for (auto& u : units_) u->q.close();
        }
        unit_cv_.notify_all();
        for (auto& l : loaders_) l->free_q.close();
        for (auto& l : loaders_) if (l->thread.joinable()) l->thread.join();
        close_current();
    }

private:
    static constexpr size_t kChunkBytes = 4u << 20;
    static constexpr size_t kWalkStep = 256u << 10;   // seekable frames: decompress, then walk, this much at a time
    // Free space in front of each chunk's data. Chunks don't end on a record boundary, so
    // the reader moves the start of the record that runs past the end of one chunk into the
    // headroom of the next, where it joins up with the rest of the record. 64 KiB holds any
    // Ethernet frame, jumbo frames included; a longer record makes the reader copy the rest
    // of that file instead (correct, just not zero-copy).
    static constexpr size_t kHeadroom = (64u << 10) + kPcapRecordHeaderLen;

    enum class Mode { None, Copied, Chunks, Mapped };

    struct Loader;
    struct Chunk {
        std::vector<char> data;
        size_t begin = 0, len = 0;   // the file's bytes are data[begin, len); begin <= kHeadroom
        bool eof = false;        // end of its unit (an empty chunk)
        std::string error;       // non-empty: reading or decompression failed
        Loader* owner = nullptr; // nullptr while lent to batches
        // Record boundaries found by the loader (seekable frames only, see RecordWalk), as
        // offsets into data, ascending: where the reader starts in this chunk (it may lie in
        // the headroom, where the reader joins a record from the chunk before), then the end
        // of every whole record after it. Lets the reader cut batches without walking them.
        std::vector<uint32_t> marks;
    };

    // Walks the pcap records of a unit as its loader writes them, while they are in cache,
    // filling each chunk's marks. It starts at a guessed record boundary: the unit's start
    // (frames from make_seekable end on record boundaries), or after the global header. A
    // wrong guess costs nothing but the walk: the reader uses a chunk's marks only from a
    // mark equal to its own position, and from a true boundary the walk is the true one.
    struct RecordWalk {
        static constexpr uint64_t kNone = UINT64_MAX;
        uint64_t next = 0;       // stream offset of the next record
        uint64_t pend = kNone;   // its end, once its header has been read
        uint64_t pos0 = 0;       // stream offset of the current chunk's first byte
        char tail[16] = {};      // the 16 stream bytes before pos0 (for a header split over chunks)

        void start(uint64_t first) { next = first; pend = kNone; pos0 = 0; }
        void begin_chunk(Chunk& c, uint64_t chunk_pos0) {
            pos0 = chunk_pos0;
            c.marks.clear();
            if (next + kHeadroom >= pos0) c.marks.push_back(static_cast<uint32_t>(kHeadroom + next - pos0));
        }
        // The chunk now holds stream bytes [pos0, pos1) from data[kHeadroom].
        void advance(Chunk& c, uint64_t pos1) {
            const char* d = c.data.data() + kHeadroom;
            for (;;) {
                if (pend == kNone) {
                    if (next + kPcapRecordHeaderLen > pos1) return;
                    uint32_t incl;
                    if (next + 8 >= pos0) {
                        incl = load_le<uint32_t>(d + (next + 8 - pos0));
                    } else {   // header split: next > pos0 - 16 (it didn't fit in the chunk before)
                        char h[4];
                        for (int i = 0; i < 4; ++i) {
                            const uint64_t k = next + 8 + i;
                            h[i] = k >= pos0 ? d[k - pos0] : tail[16 - (pos0 - k)];
                        }
                        incl = load_le<uint32_t>(h);
                    }
                    pend = next + kPcapRecordHeaderLen + incl;
                }
                if (pend > pos1) return;
                next = pend;
                pend = kNone;
                c.marks.push_back(static_cast<uint32_t>(kHeadroom + next - pos0));
            }
        }
        void end_chunk(const Chunk& c, uint64_t pos1) {
            const char* d = c.data.data() + kHeadroom;
            const size_t n = static_cast<size_t>(pos1 - pos0);
            if (n >= 16) {
                std::memcpy(tail, d + n - 16, 16);
            } else {
                std::memmove(tail, tail + n, 16 - n);
                std::memcpy(tail + 16 - n, d, n);
            }
        }
    };

    // A unit is a consecutive piece of one file's (decompressed) bytes that one loader thread
    // produces, in chunks, into the unit's queue, ending with an eof chunk:
    //   ZstStream  a whole .zst file, streamed (a single frame can't be split)
    //   ZstFrame   one frame of a seekable .zst file (see read_seek_table)
    //   PlainRange 4 MiB of a plain pcap file (--io auto)
    // Units are claimed in file order and read in the same order, so a loader that runs out
    // of chunks is always waiting for the reader, never the other way round: no deadlock.
    enum class UnitKind { ZstStream, ZstFrame, PlainRange };
    struct Unit {
        explicit Unit(size_t depth) : q(depth) {}
        size_t file = 0;
        UnitKind kind = UnitKind::ZstStream;
        uint64_t off = 0, len = 0;   // compressed frame or plain range
        bool last = true;            // the file's last unit
        BoundedQueue<Chunk*> q;
        // Set by the loader once it no longer touches the unit. Its last push() may still be
        // signalling the queue after the reader has popped the eof chunk, so the reader frees
        // a unit only after this (see finish_unit).
        std::atomic<bool> loader_done{false};
    };
    struct FileState {
        bool zst = false;
        bool background = false;     // read by the loaders (else by the reader itself)
        bool planned = false;
        std::vector<std::pair<uint64_t, uint64_t>> pieces;   // (offset, length) per unit
        size_t next_piece = 0;
        UnitKind kind = UnitKind::ZstStream;
    };
    struct Loader {
        explicit Loader(size_t depth) : free_q(depth) {}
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

    // The zstd seekable format (zstd's contrib/seekable_format): a skippable frame at the end
    // of the file lists each frame's compressed and decompressed size, so the frames can be
    // found without reading the data and decompressed on several threads. `zstd -d` and every
    // other decoder ignore the table. Files without one are decompressed as a single stream.
    static bool read_seek_table(const std::string& path, std::vector<std::pair<uint64_t, uint64_t>>& frames) {
        uint64_t size = 0;
        if (!plat::file_size(path, size) || size < 17) return false;
        std::FILE* f = std::fopen(path.c_str(), "rb");
        if (!f) return false;
        bool ok = false;
        char foot[9];
        if (plat::seek_to(f, size - 9) && std::fread(foot, 1, 9, f) == 9 &&
            load_le<uint32_t>(foot + 5) == 0x8F92EAB1u) {
            const uint32_t n = load_le<uint32_t>(foot);
            const uint8_t desc = static_cast<uint8_t>(foot[4]);
            const uint64_t es = (desc & 0x80) ? 12 : 8;
            const uint64_t table = uint64_t(n) * es + 9;    // skippable frame content
            if ((desc & 0x7C) == 0 && n > 0 && 8 + table <= size) {
                const uint64_t start = size - 8 - table;
                std::vector<char> t(static_cast<size_t>(8 + table));
                if (plat::seek_to(f, start) && std::fread(t.data(), 1, t.size(), f) == t.size() &&
                    load_le<uint32_t>(t.data()) == 0x184D2A5Eu && load_le<uint32_t>(t.data() + 4) == table) {
                    uint64_t off = 0;
                    frames.clear();
                    for (uint32_t i = 0; i < n; ++i) {
                        const uint64_t c = load_le<uint32_t>(t.data() + 8 + i * es);
                        frames.emplace_back(off, c);
                        off += c;
                    }
                    ok = off == start;   // the frames must fill the file up to the table
                }
            }
        }
        std::fclose(f);
        if (!ok) frames.clear();
        return ok;
    }

    // Lists a file's units the first time a loader reaches it (under claim_m_).
    void plan(size_t idx) {
        FileState& f = files_[idx];
        f.planned = true;
        if (f.zst) {
            std::vector<std::pair<uint64_t, uint64_t>> frames;
            if (read_seek_table(paths_[idx], frames) && frames.size() > 1) {
                f.kind = UnitKind::ZstFrame;
                f.pieces = std::move(frames);
            } else {
                f.kind = UnitKind::ZstStream;
                f.pieces.assign(1, {0, 0});
            }
        } else {
            f.kind = UnitKind::PlainRange;
            uint64_t size = 0;
            if (!plat::file_size(paths_[idx], size)) size = 0;   // the loader reports the error
            for (uint64_t off = 0; off < size; off += kChunkBytes)
                f.pieces.emplace_back(off, std::min<uint64_t>(kChunkBytes, size - off));
            if (f.pieces.empty()) f.pieces.assign(1, {0, 0});
        }
    }

    // The next unit to produce, in input order; nullptr when there are none left.
    Unit* claim() {
        std::lock_guard<std::mutex> lk(claim_m_);
        if (stop_.load()) return nullptr;
        while (claim_file_ < files_.size()) {
            FileState& f = files_[claim_file_];
            if (!f.background) { ++claim_file_; continue; }
            if (!f.planned) plan(claim_file_);
            if (f.next_piece >= f.pieces.size()) { ++claim_file_; continue; }
            auto u = std::make_unique<Unit>(chunks_per_thread_ + 1);
            u->file = claim_file_;
            u->kind = f.kind;
            u->off = f.pieces[f.next_piece].first;
            u->len = f.pieces[f.next_piece].second;
            ++f.next_piece;
            u->last = f.next_piece == f.pieces.size();
            Unit* p = u.get();
            units_.push_back(std::move(u));
            unit_cv_.notify_all();
            return p;
        }
        return nullptr;
    }

    // Each loader takes the next unit and produces it into the unit's queue, using only
    // chunks from its own free queue; memory is bounded by threads x buffer_bytes, plus the
    // chunks lent to batches in flight.
    void loader_loop(Loader& l) {
        std::FILE* fh = nullptr;
        size_t fh_file = static_cast<size_t>(-1);
#if MT_HAVE_ZSTD
        ZSTD_DCtx* dctx = ZSTD_createDCtx();
        std::vector<char> cbuf;
        RecordWalk walk;
#endif
        for (;;) {
            Unit* u = claim();
            if (!u) break;
            const std::string& path = paths_[u->file];
            auto take = [&]() -> Chunk* {
                Chunk* c = nullptr;
                if (!l.free_q.pop(c)) return nullptr;   // shutting down
                c->begin = c->len = kHeadroom; c->eof = false; c->error.clear(); c->marks.clear();
                if (c->data.size() < kHeadroom + kChunkBytes) c->data.resize(kHeadroom + kChunkBytes);
                return c;
            };
            bool alive = true;
            Chunk* c = take();
            if (!c) { u->loader_done.store(true, std::memory_order_release); break; }
            try {
                if (u->kind == UnitKind::PlainRange) {
                    if (fh_file != u->file) {
                        if (fh) std::fclose(fh);
                        fh = std::fopen(path.c_str(), "rb");
                        fh_file = u->file;
                        if (fh) std::setvbuf(fh, nullptr, _IONBF, 0);
                    }
                    if (!fh) throw std::runtime_error("cannot open");
                    if (!plat::seek_to(fh, u->off)) throw std::runtime_error("seek failed");
                    const size_t n = std::fread(c->data.data() + kHeadroom, 1, static_cast<size_t>(u->len), fh);
                    if (n != u->len) throw std::runtime_error("read error (file changed while reading?)");
                    c->len = kHeadroom + n;
                    if (n > 0) { alive = u->q.push(c); c = alive ? take() : nullptr; }
                }
#if MT_HAVE_ZSTD
                else if (u->kind == UnitKind::ZstStream) {
                    ZReader z;
                    if (!z.open(path)) throw std::runtime_error("cannot open");
                    for (;;) {
                        const size_t n = z.read(c->data.data() + kHeadroom, kChunkBytes);
                        if (n == 0) break;
                        c->len = kHeadroom + n;
                        alive = u->q.push(c);
                        c = alive && !stop_.load() ? take() : nullptr;
                        if (!c) break;
                    }
                } else {   // ZstFrame
                    if (fh_file != u->file) {
                        if (fh) std::fclose(fh);
                        fh = std::fopen(path.c_str(), "rb");
                        fh_file = u->file;
                        if (fh) std::setvbuf(fh, nullptr, _IONBF, 0);
                    }
                    if (!fh || !dctx) throw std::runtime_error("cannot open");
                    cbuf.resize(static_cast<size_t>(u->len));
                    if (!plat::seek_to(fh, u->off) || std::fread(cbuf.data(), 1, cbuf.size(), fh) != cbuf.size())
                        throw std::runtime_error("read error");
                    ZSTD_DCtx_reset(dctx, ZSTD_reset_session_only);
                    ZSTD_inBuffer in{cbuf.data(), cbuf.size(), 0};
                    walk.start(u->off == 0 ? kPcapGlobalHeaderLen : 0);
                    uint64_t pos0 = 0;
                    size_t r = 1;
                    while (r != 0) {
                        ZSTD_outBuffer out{c->data.data() + kHeadroom, 0, 0};
                        walk.begin_chunk(*c, pos0);
                        while (out.pos < kChunkBytes && r != 0) {
                            // Decompress in steps and walk each step while it is in cache.
                            out.size = std::min(kChunkBytes, out.pos + kWalkStep);
                            const size_t in_before = in.pos, out_before = out.pos;
                            r = ZSTD_decompressStream(dctx, &out, &in);
                            if (ZSTD_isError(r)) throw std::runtime_error(std::string("zstd: ") + ZSTD_getErrorName(r));
                            if (r != 0 && in.pos == in.size && out.pos == out_before && in.pos == in_before)
                                throw std::runtime_error("zstd: frame ends early (corrupt seek table?)");
                            walk.advance(*c, pos0 + out.pos);
                        }
                        if (r == 0 && in.pos != in.size)
                            throw std::runtime_error("zstd: frame shorter than the seek table says");
                        if (out.pos == 0) { c->marks.clear(); break; }
                        walk.end_chunk(*c, pos0 + out.pos);
                        pos0 += out.pos;
                        c->len = kHeadroom + out.pos;
                        alive = u->q.push(c);
                        c = alive && !stop_.load() ? take() : nullptr;
                        if (!c) break;
                    }
                }
#endif
                if (c) { c->len = c->begin; c->eof = true; alive = u->q.push(c); }
            } catch (const std::exception& e) {
                if (c) {   // same messages as the single-threaded reader
                    const std::string m = e.what();
                    c->error = m == "cannot open" ? "cannot open " + path : path + ": " + m;
                    c->eof = true;
                    alive = u->q.push(c);
                }
            }
            u->loader_done.store(true, std::memory_order_release);
            if (!alive || stop_.load()) break;
        }
        if (fh) std::fclose(fh);
#if MT_HAVE_ZSTD
        if (dctx) ZSTD_freeDCtx(dctx);
#endif
    }

    // ---- Chunk memory: every chunk is owned here; queues and batches hold plain pointers ----
    struct ChunkPool {
        std::mutex m;
        std::vector<std::unique_ptr<Chunk>> chunks;
    };
    static ChunkPool& chunk_pool() { static ChunkPool p; return p; }

    Chunk* new_chunk() {
        std::lock_guard<std::mutex> lk(spare_m_);
        if (!spares_.empty()) { Chunk* c = spares_.back(); spares_.pop_back(); return c; }
        std::unique_ptr<Chunk> c;
        {
            ChunkPool& pool = chunk_pool();
            std::lock_guard<std::mutex> plk(pool.m);
            if (!pool.chunks.empty()) { c = std::move(pool.chunks.back()); pool.chunks.pop_back(); }
        }
        if (!c) c = std::make_unique<Chunk>();
        c->owner = nullptr;
        chunk_store_.push_back(std::move(c));
        return chunk_store_.back().get();
    }
    void return_spare(Chunk* c) {
        std::lock_guard<std::mutex> lk(spare_m_);
        spares_.push_back(c);
    }
    void recycle(Chunk* c) { c->owner->free_q.push(c); }

    // Lend a chunk to batches. Its loader gets a spare in its place right away, so it keeps
    // working while the batches are in flight. The chunk becomes a spare once the last batch
    // using it lets go.
    std::shared_ptr<const void> lend(Chunk* c) {
        Chunk* r = new_chunk();
        r->owner = c->owner;
        c->owner->free_q.push(r);
        c->owner = nullptr;
        return std::shared_ptr<const Chunk>(c, [this](const Chunk* p) { return_spare(const_cast<Chunk*>(p)); });
    }

    // The reader's next unit (they are read in the order they were claimed).
    Unit* wait_unit() {
        std::unique_lock<std::mutex> lk(claim_m_);
        unit_cv_.wait(lk, [&] { return stop_.load() || !units_.empty(); });
        if (units_.empty()) throw std::runtime_error("input pipeline closed");
        return units_.front().get();
    }
    void finish_unit() {
        std::lock_guard<std::mutex> lk(claim_m_);
        retired_.push_back(std::move(units_.front()));
        units_.pop_front();
        rd_unit_ = nullptr;
        retired_.erase(std::remove_if(retired_.begin(), retired_.end(),
                                      [](const std::unique_ptr<Unit>& u) { return u->loader_done.load(std::memory_order_acquire); }),
                       retired_.end());
    }

    // Next chunk of the current background file; nullptr at the end of the file.
    Chunk* pop_chunk() {
        for (;;) {
            if (cur_eof_) return nullptr;
            if (!rd_unit_) rd_unit_ = wait_unit();
            Chunk* c = nullptr;
            if (!rd_unit_->q.pop(c)) throw std::runtime_error("input pipeline closed");
            if (!c->error.empty()) {
                std::string e = c->error;
                recycle(c);
                cur_eof_ = true;
                throw std::runtime_error(e);
            }
            if (c->eof) {
                recycle(c);
                const bool last = rd_unit_->last;
                finish_unit();
                if (last) { cur_eof_ = true; return nullptr; }
                continue;
            }
            return c;
        }
    }

    // Whole records from [base+off, base+end), up to the first boundary at or past max_bytes.
    static size_t cut_records(const char* base, size_t off, size_t end, size_t max_bytes, uint64_t& packets) {
        const size_t target = off + max_bytes;
        packets = 0;
        while (off + kPcapRecordHeaderLen <= end) {
            const size_t rec_end = off + kPcapRecordHeaderLen + load_le<uint32_t>(base + off + 8);
            if (rec_end > end) break;
            off = rec_end;
            ++packets;
            if (off >= target) break;
        }
        return off;
    }

    // cut_records on a chunk, using the loader's marks when it found the reader's position.
    // Same result: the first boundary at or past pos + max_bytes, or the last whole record.
    static size_t cut_chunk(const Chunk& c, size_t pos, size_t max_bytes, uint64_t& packets) {
        const std::vector<uint32_t>& m = c.marks;
        const auto first = std::lower_bound(m.begin(), m.end(), pos);
        if (first == m.end() || *first != pos)
            return cut_records(c.data.data(), pos, c.len, max_bytes, packets);
        const size_t target = max_bytes > c.len - pos ? c.len : pos + max_bytes;
        auto last = std::lower_bound(first + 1, m.end(), target);
        if (last == m.end()) --last;
        packets = static_cast<uint64_t>(last - first);
        return *last;
    }

    // --io mmap, plain pcap: a batch is a range of the mapping.
    bool next_mapped(BatchInput& out, size_t max_bytes) {
        const size_t fsize = mapped_->size;
        if (map_off_ >= fsize) return false;
        mapped_->prefetch(map_off_ + 8 * max_bytes, max_bytes);   // readahead window for cold files
        uint64_t packets = 0;
        const size_t end = cut_records(mapped_->data, map_off_, fsize, max_bytes, packets);
        if (packets == 0) {   // an incomplete last record
            trunc_ = fsize - map_off_;
            bytes_out_ += trunc_;
            map_off_ = fsize;
            return false;
        }
        out.data = mapped_->data + map_off_;
        out.len = end - map_off_;
        out.packets = packets;
        out.hold = mapped_;
        bytes_out_ += out.len;
        map_off_ = end;
        return true;
    }

    // Background input (zstd, or plain pcap read in ranges): a batch is a range of a chunk.
    bool next_from_chunk(BatchInput& out, std::vector<char>& buf, size_t max_bytes) {
        for (;;) {
            if (!lent_) {
                Chunk* c;
                size_t pos;
                if (chunk_) {   // the first chunk, partly read by next_file() (the global header)
                    c = chunk_;
                    pos = chunk_pos_;
                    chunk_ = nullptr;
                    chunk_pos_ = 0;
                } else {
                    c = pop_chunk();
                    if (!c) return false;
                    pos = c->begin;
                }
                lent_hold_ = lend(c);
                lent_ = c;
                lent_pos_ = pos;
            }
            uint64_t packets = 0;
            const char* base = lent_->data.data();
            const size_t end = cut_chunk(*lent_, lent_pos_, max_bytes, packets);
            if (packets > 0) {
                out.data = base + lent_pos_;
                out.len = end - lent_pos_;
                out.packets = packets;
                out.hold = lent_hold_;
                bytes_out_ += out.len;
                lent_pos_ = end;
                return true;
            }
            // What is left of this chunk is the start of a record that continues in the next.
            const size_t rest = lent_->len - lent_pos_;
            const char* rest_ptr = base + lent_pos_;
            Chunk* c = pop_chunk();
            if (!c) {   // end of file: an incomplete last record
                trunc_ = rest;
                bytes_out_ += rest;
                lent_ = nullptr;
                lent_hold_.reset();
                return false;
            }
            if (rest <= c->begin) {   // join it up in front of the next chunk's data
                c->begin -= rest;
                std::memcpy(c->data.data() + c->begin, rest_ptr, rest);
                lent_ = nullptr;
                lent_hold_.reset();
                lent_hold_ = lend(c);
                lent_ = c;
                lent_pos_ = c->begin;
                continue;
            }
            // A record longer than the headroom (or a corrupt length): copy the rest of this
            // file, as --io read does.
            carry_.assign(rest_ptr, rest_ptr + rest);
            bytes_out_ += rest;
            lent_ = nullptr;
            lent_hold_.reset();
            chunk_ = c;
            chunk_pos_ = c->begin;
            mode_ = Mode::Copied;
            return next_copied(out, buf, max_bytes);
        }
    }

    // Copied into the caller's buffer (plain read(), --io read, or inline zstd). The
    // incomplete record at the end of a batch is carried into the next one.
    bool next_copied(BatchInput& out, std::vector<char>& buf, size_t max_bytes) {
        if (copy_eof_) return false;
        size_t len = carry_.size();
        if (buf.size() < len + max_bytes) buf.resize(len + max_bytes);
        if (len) std::memcpy(buf.data(), carry_.data(), len);
        carry_.clear();
        size_t cut = 0;
        uint64_t packets = 0;
        bool eof = false;
        for (;;) {
            while (len < buf.size()) {   // fill the buffer (chunks hand out up to 4 MiB at a time)
                const size_t r = read(buf.data() + len, buf.size() - len);
                if (r == 0) { eof = true; break; }
                len += r;
            }
            uint64_t n = 0;
            cut = cut_records(buf.data(), 0, len, SIZE_MAX, n);
            packets = n;
            if (cut > 0 || eof) break;
            // One record is bigger than the buffer: grow it and read more.
            const size_t need = kPcapRecordHeaderLen + (len >= kPcapRecordHeaderLen ? load_le<uint32_t>(buf.data() + 8) : 0);
            buf.resize(std::max(need, len + max_bytes));
        }
        if (cut < len) carry_.assign(buf.data() + cut, buf.data() + len);
        if (eof) {   // whatever is left can never become a whole record
            trunc_ = carry_.size();
            carry_.clear();
            copy_eof_ = true;
        }
        if (cut == 0) return false;
        out.data = buf.data();
        out.len = cut;
        out.packets = packets;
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
        else if (cur_ < files_.size() && files_[cur_].background) {
            got = read_from_chunks(dst, n);
        }
        bytes_out_ += got;
        return got;
    }

    size_t read_from_chunks(char* dst, size_t n) {
        size_t got = 0;
        while (got < n) {
            if (!chunk_ || chunk_pos_ == chunk_->len) {
                if (chunk_) { recycle(chunk_); chunk_ = nullptr; }
                Chunk* c = pop_chunk();
                if (!c) break;
                chunk_ = c;
                chunk_pos_ = c->begin;
            }
            const size_t take = std::min(n - got, chunk_->len - chunk_pos_);
            std::memcpy(dst + got, chunk_->data.data() + chunk_pos_, take);
            chunk_pos_ += take;
            got += take;
        }
        return got;
    }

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
        lent_hold_.reset();   // batches still in flight keep their own references
        lent_ = nullptr;
        lent_pos_ = 0;
        mapped_.reset();
        map_off_ = 0;
        // Drain the rest of an abandoned background file so its loaders can move on.
        if (cur_ < files_.size() && files_[cur_].background && !cur_eof_ && !stop_.load()) {
            try {
                while (Chunk* c = pop_chunk()) recycle(c);
            } catch (...) {}
        }
        cur_eof_ = false;
        chunk_pos_ = 0;
        carry_.clear();
        trunc_ = 0;
        file_done_ = false;
        copy_eof_ = false;
        mode_ = Mode::None;
    }

    std::vector<std::string> paths_;
    std::vector<FileState> files_;
    IoMode io_;
    std::vector<std::unique_ptr<Loader>> loaders_;
    size_t chunks_per_thread_;
    std::mutex claim_m_;                       // guards files_ planning, units_, claim_file_
    std::condition_variable unit_cv_;
    std::deque<std::unique_ptr<Unit>> units_;  // claimed and not yet read to the end
    std::vector<std::unique_ptr<Unit>> retired_;   // read to the end; freed once their loader is done
    size_t claim_file_ = 0;
    std::atomic<bool> stop_{false};
    bool shut_ = false;

    std::mutex spare_m_;
    std::vector<std::unique_ptr<Chunk>> chunk_store_;
    std::vector<Chunk*> spares_;

    size_t next_index_ = 0;
    size_t cur_ = static_cast<size_t>(-1);
    Mode mode_ = Mode::None;
    std::FILE* plain_ = nullptr;
#if MT_HAVE_ZSTD
    std::unique_ptr<ZReader> inline_z_;
#endif
    Unit* rd_unit_ = nullptr;         // the unit the reader is reading
    Chunk* chunk_ = nullptr;          // copied reading: the chunk being read
    size_t chunk_pos_ = 0;
    Chunk* lent_ = nullptr;           // zero-copy: the chunk batches are being cut from
    std::shared_ptr<const void> lent_hold_;
    size_t lent_pos_ = 0;
    std::shared_ptr<plat::MappedFile> mapped_;
    size_t map_off_ = 0;
    std::vector<char> carry_;
    uint64_t trunc_ = 0;
    bool file_done_ = false;          // next_batch() has returned false for this file
    bool copy_eof_ = false;           // copied reading reached the end of the file
    bool cur_eof_ = false;
    uint64_t bytes_out_ = 0;
};

// Capture timestamp of a pcap record header in nanoseconds since the epoch.
inline int64_t record_time_ns(const char* rec_hdr, bool nsec) {
    const uint32_t sec = load_le<uint32_t>(rec_hdr);
    const uint32_t frac = load_le<uint32_t>(rec_hdr + 4);
    return static_cast<int64_t>(sec) * 1000000000LL + static_cast<int64_t>(frac) * (nsec ? 1 : 1000);
}

}  // namespace mt
