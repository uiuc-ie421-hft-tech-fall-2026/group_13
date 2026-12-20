// nasdaq_binary_loader.cpp
// -------------------------------------------------------------------------
// Binary OneTick loader for our pipeline (station 2 / loading).
//
// Purpose: the "skip the ASCII" path the prof asked for.  Instead of
//   pcap -> parser -> normalized CSV (ascii) -> ascii_loader -> OneTick DB
// this does
//   packed binary tick records -> omd::MemoryLoader::submit_tick(&struct) -> DB
// with NO stringify and NO re-parse anywhere.
//
// The parser (station 1) only has to emit the compact packed `wire_rec`
// stream below instead of CSV; everything stays in binary structs.
//
// Built against OneTick's client SDK (client_lib/onetick.h, libonetick.so).
// Modeled on $OT/examples/cplusplus/tick_memory_loader.cpp.
//
// NOTE: this uses omd::MemoryLoader (memory-mapped / intraday DB), which is
// what I proved compiles+runs on the VM.  For PERSISTENT historical archives
// swap in omd::ArchiveLoader (OneTickArchiveLoader.h) -- same submit_tick
// style API -- see the marked spot in main_func().
//
// Build (from this dir, OT=/onetick/Linux64bit/one_market_data/one_tick):
//   g++ -m64 -fPIC -std=c++11 -g -D_REENTRANT -D_POSIX_PTHREAD_SEMANTICS \
//       -D__USE_XOPEN2K8 -I$OT/include -I$OT/gen_src/cpp_include/client_lib -I. \
//       nasdaq_binary_loader.cpp -L$OT/bin -lonetick -lpthread -ldl -lrt \
//       -Wl,-rpath,$OT/bin -o nasdaq_binary_loader.exe
//
// Run:
//   sg onetick -c "export ONE_TICK_CONFIG=/onetick/client_data/config/one_tick_config.txt; \
//     ./nasdaq_binary_loader.exe -memorydbdir ./memdb -input ticks.bin"
// -------------------------------------------------------------------------

#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <string>
#include <vector>

#include "client_lib/onetick.h"
#include "client_lib/OneTickLibVersionCheck.h"

// ---- Wire format emitted by the parser (packed, little-endian) ----------
// One fixed record per tick.  rectype selects how it maps to a OneTick tick.
#pragma pack(push, 1)
struct wire_rec {
    uint64_t ts_ns;      // epoch nanoseconds
    uint8_t  rectype;    // 0 = price-level update (PRL), 1 = trade
    char     symbol[20]; // venue-augmented, null-padded, e.g. "AAPL.NASDAQ"
    double   price;      // PRL: level price ; TRADE: trade price
    int32_t  size;       // shares
    int32_t  level;      // PRL book depth (1 = top) ; TRADE: unused
    int32_t  action;     // PRL: 0 add / 1 update / 2 delete ; TRADE: unused
    int32_t  side;       // PRL: 0 bid / 1 ask ; TRADE: unused
};
#pragma pack(pop)

// ---- OneTick tick layouts (schema is auto-derived from these structs) ---
struct prl_tick_t {
    double PRICE;
    int    SIZE;
    int    LEVEL;
    int    ACTION;   // 0 add, 1 update, 2 delete
    int    SIDE;     // 0 bid, 1 ask
};

struct trade_tick_t {
    double PRICE;
    int    SIZE;
};

static std::string global_mmap_file_dir_name;
static std::string global_input_file;
static void parse_options(int argc, char const * const *argv);
static void usage(char const *prog);

static void main_func(char const *mmap_file_dir_name, char const *input_file)
{
    // ---- init the OneTick library first (reads ONE_TICK_CONFIG) ----------
    // Required before any loader/query object is created.
    omd::OneTickLib one_tick_app(NULL);

    // ---- open the loader -------------------------------------------------
    // Persistent swap: replace this line with
    //   omd::ArchiveLoader loader(<db/archive args>);
    // (same submit_tick_descriptor / submit_tick calls below).
    omd::MemoryLoader loader(mmap_file_dir_name);

    bool track_changes_flag = false;

    // ---- declare the two tick schemas from the C++ structs ---------------
    omd::TickDescriptorForStruct<prl_tick_t> prl_desc("prl_tick", track_changes_flag);
    TICK_DESCRIPTOR_ADD_FIELD(prl_desc, PRICE);
    TICK_DESCRIPTOR_ADD_FIELD(prl_desc, SIZE);
    TICK_DESCRIPTOR_ADD_FIELD(prl_desc, LEVEL);
    TICK_DESCRIPTOR_ADD_FIELD(prl_desc, ACTION);
    TICK_DESCRIPTOR_ADD_FIELD(prl_desc, SIDE);
    omd::MemoryLoader::TickDescriptorHandle prl_handle =
        loader.submit_tick_descriptor(prl_desc);

    omd::TickDescriptorForStruct<trade_tick_t> trd_desc("trade_tick", track_changes_flag);
    TICK_DESCRIPTOR_ADD_FIELD(trd_desc, PRICE);
    TICK_DESCRIPTOR_ADD_FIELD(trd_desc, SIZE);
    omd::MemoryLoader::TickDescriptorHandle trd_handle =
        loader.submit_tick_descriptor(trd_desc);

    // ---- stream packed records straight in, no ascii ---------------------
    FILE *in = std::fopen(input_file, "rb");
    if (!in) { std::fprintf(stderr, "cannot open input %s\n", input_file); std::exit(2); }

    wire_rec rec;
    unsigned long n_prl = 0, n_trd = 0;
    while (std::fread(&rec, sizeof(rec), 1, in) == 1) {
        omd::timeval_t tv((time_t)(rec.ts_ns / 1000000000ULL),
                          (long)((rec.ts_ns % 1000000000ULL) / 1000ULL)); // sec, usec
        char sym[32];
        std::snprintf(sym, sizeof(sym), "%.*s-%s",
                      (int)strnlen(rec.symbol, sizeof(rec.symbol)), rec.symbol,
                      rec.rectype == 1 ? "TRD" : "PRL");

        if (rec.rectype == 1) {
            trade_tick_t t;
            t.PRICE = rec.price;
            t.SIZE  = rec.size;
            loader.submit_tick(sym, trd_handle, tv, &t);
            ++n_trd;
        } else {
            prl_tick_t p;
            p.PRICE  = rec.price;
            p.SIZE   = rec.size;
            p.LEVEL  = rec.level;
            p.ACTION = rec.action;
            p.SIDE   = rec.side;
            loader.submit_tick(sym, prl_handle, tv, &p);
            ++n_prl;
        }
    }
    std::fclose(in);
    std::fprintf(stderr, "loaded %lu PRL + %lu TRADE ticks (binary, no ascii)\n",
                 n_prl, n_trd);
    // loader flushes on destruction (scope exit)
}

int main(int argc, char const * const *argv)
{
    parse_options(argc, argv);
    if (global_mmap_file_dir_name.empty() || global_input_file.empty())
        usage(argv[0]);
    main_func(global_mmap_file_dir_name.c_str(), global_input_file.c_str());
    return 0;
}

static void usage(char const *prog)
{
    std::fprintf(stderr,
        "usage: %s -memorydbdir <dir> -input <packed_ticks.bin>\n", prog);
    std::exit(1);
}

static void parse_options(int argc, char const * const *argv)
{
    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "-memorydbdir") == 0) {
            if (++i >= argc) usage(argv[0]);
            global_mmap_file_dir_name = argv[i];
        } else if (std::strcmp(argv[i], "-input") == 0) {
            if (++i >= argc) usage(argv[0]);
            global_input_file = argv[i];
        } else {
            std::fprintf(stderr, "unknown option %s\n", argv[i]);
            usage(argv[0]);
        }
    }
}
