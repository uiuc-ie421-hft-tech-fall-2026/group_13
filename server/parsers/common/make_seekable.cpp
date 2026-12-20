// make_seekable: rewrite a capture as a seekable .zst, so the CME and NASDAQ parsers can
// decompress one file on several threads.
//
// A normal .zst file is one zstd frame, and a frame can only be decompressed by one thread
// (about 1 GB/s), which limits the parsers on .zst input. This writes the same bytes as many
// independent frames of --frame-mb each, followed by a seek table: a skippable frame in the
// zstd seekable format (zstd's contrib/seekable_format) that lists each frame's size. The
// parsers read the table and decompress the frames in parallel (see PcapInput in
// mt_common.h). Any zstd decoder (zstd -d, zstdcat, Python zstandard) still reads the file,
// and gives back exactly the input.
//
// Frames end on pcap record boundaries (a frame holds whole records, unless one record is
// bigger than a frame), so the parsers' loader threads can find the records in each frame
// on their own, without waiting for the frame before it.
//
// Usage: make_seekable <in.pcap | in.pcap.zst> <out.pcap.zst> [--frame-mb 16] [--level 3] [--threads N]
#include <algorithm>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <deque>
#include <iostream>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <vector>
#include <zstd.h>

namespace {

struct Job {
    std::vector<char> in, out;
    size_t in_len = 0, out_len = 0;
    bool done = false;
    std::string error;
};

bool ends_with(const std::string& s, const std::string& suf) {
    return s.size() >= suf.size() && s.compare(s.size() - suf.size(), suf.size(), suf) == 0;
}

void put32(std::vector<char>& v, uint32_t x) {
    for (int i = 0; i < 4; ++i) v.push_back(static_cast<char>((x >> (8 * i)) & 0xFF));
}

[[noreturn]] void usage() {
    std::cerr << "Usage: make_seekable <in.pcap | in.pcap.zst> <out.pcap.zst> [--frame-mb 16] [--level 3] [--threads N]\n";
    std::exit(2);
}

}  // namespace

int main(int argc, char* argv[]) {
    if (argc < 3) usage();
    const std::string in_path = argv[1], out_path = argv[2];
    size_t frame_bytes = 16u << 20;
    int level = 3;
    unsigned threads = std::max(1u, std::thread::hardware_concurrency());
    for (int i = 3; i < argc; ++i) {
        std::string a = argv[i];
        if (i + 1 >= argc) usage();
        try {
            if (a == "--frame-mb") frame_bytes = static_cast<size_t>(std::stoul(argv[++i])) << 20;
            else if (a == "--level") level = std::stoi(argv[++i]);
            else if (a == "--threads") threads = static_cast<unsigned>(std::stoul(argv[++i]));
            else usage();
        } catch (...) { usage(); }
    }
    if (frame_bytes == 0 || frame_bytes > (1024u << 20) || threads == 0) usage();
    if (in_path == out_path) { std::cerr << "Error: output must differ from input\n"; return 1; }

    std::FILE* in = std::fopen(in_path.c_str(), "rb");
    if (!in) { std::cerr << "Error: cannot open " << in_path << "\n"; return 1; }
    std::FILE* out = std::fopen(out_path.c_str(), "wb");
    if (!out) { std::cerr << "Error: cannot create " << out_path << "\n"; return 1; }

    // Input: plain bytes, or a zstd stream decompressed on the fly.
    const bool zin = ends_with(in_path, ".zst");
    ZSTD_DCtx* dctx = zin ? ZSTD_createDCtx() : nullptr;
    std::vector<char> zbuf(1u << 20);
    ZSTD_inBuffer zin_buf{zbuf.data(), 0, 0};
    bool in_eof = false;
    bool mid_frame = false;   // the last call that made progress left a frame unfinished
    auto read_input = [&](char* dst, size_t n) -> size_t {   // fills dst unless the input ends
        if (!zin) return std::fread(dst, 1, n, in);
        ZSTD_outBuffer o{dst, n, 0};
        while (o.pos < o.size) {
            if (zin_buf.pos == zin_buf.size) {
                if (in_eof) break;
                const size_t got = std::fread(zbuf.data(), 1, zbuf.size(), in);
                if (got == 0) { in_eof = true; break; }
                zin_buf = ZSTD_inBuffer{zbuf.data(), got, 0};
            }
            const size_t out_before = o.pos, in_before = zin_buf.pos;
            const size_t r = ZSTD_decompressStream(dctx, &o, &zin_buf);
            if (ZSTD_isError(r)) throw std::runtime_error(std::string("zstd: ") + ZSTD_getErrorName(r));
            if (o.pos != out_before || zin_buf.pos != in_before) mid_frame = r != 0;
        }
        return o.pos;
    };

    // Jobs are compressed by the pool and written in order by this thread.
    std::mutex m;
    std::condition_variable cv;
    std::deque<std::shared_ptr<Job>> todo, inflight;   // todo: to compress; inflight: in file order
    bool no_more = false;
    std::vector<std::thread> pool;
    for (unsigned t = 0; t < threads; ++t) {
        pool.emplace_back([&] {
            ZSTD_CCtx* cctx = ZSTD_createCCtx();
            ZSTD_CCtx_setParameter(cctx, ZSTD_c_compressionLevel, level);
            ZSTD_CCtx_setParameter(cctx, ZSTD_c_contentSizeFlag, 1);
            for (;;) {
                std::shared_ptr<Job> j;
                {
                    std::unique_lock<std::mutex> lk(m);
                    cv.wait(lk, [&] { return !todo.empty() || no_more; });
                    if (todo.empty()) break;
                    j = todo.front();
                    todo.pop_front();
                }
                j->out.resize(ZSTD_compressBound(j->in_len));
                const size_t r = ZSTD_compress2(cctx, j->out.data(), j->out.size(), j->in.data(), j->in_len);
                {
                    std::lock_guard<std::mutex> lk(m);
                    if (ZSTD_isError(r)) j->error = ZSTD_getErrorName(r);
                    else j->out_len = r;
                    j->done = true;
                }
                cv.notify_all();
            }
            ZSTD_freeCCtx(cctx);
        });
    }

    std::vector<std::pair<uint32_t, uint32_t>> table;   // (compressed, decompressed) per frame
    uint64_t total_in = 0, total_out = 0;
    std::string error;
    auto write_ready = [&](bool all) {   // write finished jobs at the front, in order
        std::unique_lock<std::mutex> lk(m);
        while (!inflight.empty()) {
            if (!inflight.front()->done) {
                if (!all && inflight.size() < 2 * threads) return;
                cv.wait(lk, [&] { return inflight.front()->done; });
            }
            auto j = inflight.front();
            inflight.pop_front();
            lk.unlock();
            if (!j->error.empty()) error = j->error;
            else if (std::fwrite(j->out.data(), 1, j->out_len, out) != j->out_len) error = "write failed (disk full?)";
            else {
                table.emplace_back(static_cast<uint32_t>(j->out_len), static_cast<uint32_t>(j->in_len));
                total_in += j->in_len;
                total_out += j->out_len;
            }
            lk.lock();
        }
    };

    // Record walk: pcap global header (24 bytes), then records of a 16-byte header (incl_len
    // at +8, little-endian) and incl_len bytes. rec_next is the next record's offset.
    bool aligned = false;          // the input starts with a little-endian pcap magic
    uint64_t frame_start = 0, rec_next = 24;
    std::vector<char> carry;       // bytes after the last boundary of the previous frame
    try {
        for (;;) {
            auto j = std::make_shared<Job>();
            j->in.resize(frame_bytes);
            std::memcpy(j->in.data(), carry.data(), carry.size());
            const size_t got = read_input(j->in.data() + carry.size(), frame_bytes - carry.size());
            j->in_len = carry.size() + got;
            carry.clear();
            if (j->in_len == 0) break;
            if (frame_start == 0 && j->in_len >= 4) {
                const uint32_t magic = uint32_t(uint8_t(j->in[0])) | uint32_t(uint8_t(j->in[1])) << 8 |
                                       uint32_t(uint8_t(j->in[2])) << 16 | uint32_t(uint8_t(j->in[3])) << 24;
                aligned = magic == 0xA1B2C3D4u || magic == 0xA1B23C4Du;
            }
            if (aligned) {   // end the frame at its last record boundary, if the input goes on
                const uint64_t frame_end = frame_start + j->in_len;
                uint64_t big_end = 0;   // end of a record that starts the frame and outgrows it
                while (rec_next + 16 <= frame_end) {   // rec_next >= frame_start here
                    const char* h = j->in.data() + (rec_next - frame_start) + 8;
                    const uint32_t incl = uint32_t(uint8_t(h[0])) | uint32_t(uint8_t(h[1])) << 8 |
                                          uint32_t(uint8_t(h[2])) << 16 | uint32_t(uint8_t(h[3])) << 24;
                    if (rec_next + 16 + incl > frame_end) { big_end = rec_next + 16 + incl; break; }
                    rec_next += 16 + incl;
                }
                if (j->in_len == frame_bytes && rec_next > frame_start && rec_next < frame_end) {
                    const size_t cut = static_cast<size_t>(rec_next - frame_start);
                    carry.assign(j->in.data() + cut, j->in.data() + j->in_len);
                    j->in_len = cut;
                } else if (rec_next == frame_start && big_end) {
                    rec_next = big_end;   // the next frame starts inside it: walk on from its end
                }
            }
            frame_start += j->in_len;
            {
                std::lock_guard<std::mutex> lk(m);
                todo.push_back(j);
                inflight.push_back(j);
            }
            cv.notify_all();
            write_ready(false);
            if (!error.empty()) break;
        }
    } catch (const std::exception& e) {
        error = e.what();
    }
    {
        std::lock_guard<std::mutex> lk(m);
        no_more = true;
    }
    cv.notify_all();
    write_ready(true);
    for (auto& t : pool) t.join();
    if (std::ferror(in)) error = "read error on " + in_path;
    if (zin && error.empty() && mid_frame) error = "input .zst ends in the middle of a frame (truncated?)";

    // Seek table: skippable frame (magic 0x184D2A5E, size), entries (compressed u32,
    // decompressed u32), then the footer: number of frames u32, descriptor u8 (0: no
    // checksums), seekable magic 0x8F92EAB1.
    if (error.empty()) {
        std::vector<char> t;
        put32(t, 0x184D2A5Eu);
        put32(t, static_cast<uint32_t>(table.size() * 8 + 9));
        for (auto& e : table) { put32(t, e.first); put32(t, e.second); }
        put32(t, static_cast<uint32_t>(table.size()));
        t.push_back(0);
        put32(t, 0x8F92EAB1u);
        if (std::fwrite(t.data(), 1, t.size(), out) != t.size() || std::fflush(out) != 0) error = "write failed (disk full?)";
    }
    std::fclose(in);
    if (std::fclose(out) != 0 && error.empty()) error = "write failed (disk full?)";
    if (dctx) ZSTD_freeDCtx(dctx);
    if (!error.empty()) {
        std::cerr << "Error: " << error << "\n";
        std::remove(out_path.c_str());
        return 1;
    }
    std::printf("%s: %zu frames, %.1f MB -> %.1f MB (%.2fx)\n", out_path.c_str(), table.size(), total_in / 1e6,
                total_out / 1e6, total_out ? double(total_in) / total_out : 0.0);
    return 0;
}
