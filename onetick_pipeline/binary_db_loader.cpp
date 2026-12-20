// binary_db_loader.cpp
// -------------------------------------------------------------------------
// The prof's "skip the ASCII" path, integrated: binary load into the SAME
// persistent OneTick archive DB the pipeline already uses, via
// omd::ArchiveLoader::submit_tick (packed structs, no CSV / no stringify).
//
// Replaces, for the load step, what the pipeline did with:
//   feed.write(book.csv) + ascii_loader_daily.exe book.csv
// Reads a packed binary record stream (one record per tick) that session.py
// writes straight from its in-memory rows (raw['trd'], raw['prl'],
// book.normalize(raw['prl'])), and dump-writes three tick types:
//   T               (trades)      -> queried PASSTHROUGH;T
//   <VENUE>_LEVELS  (price levels) -> queried PASSTHROUGH;<VENUE>_LEVELS
//   PRL  (order-book state type)   -> queried OB_SNAPSHOT_FLAT;PRL
//
// Field schemas mirror server/dataloaders/generic + book.SCHEMA exactly, so
// the pipeline's verify() round-trips byte-for-byte.
//
// Build (OT=/onetick/Linux64bit/one_market_data/one_tick):
//   g++ -m64 -fPIC -std=c++11 -g -D_REENTRANT -D_POSIX_PTHREAD_SEMANTICS \
//       -D__USE_XOPEN2K8 -I$OT/include -I$OT/gen_src/cpp_include/client_lib -I. \
//       binary_db_loader.cpp -L$OT/bin -lonetick -lpthread -ldl -lrt \
//       -Wl,-rpath,$OT/bin -o binary_db_loader.exe
//
// Run (ONE_TICK_CONFIG must point at the session config whose locator maps
//      <dbname> to the archive dir):
//   binary_db_loader.exe -context DEFAULT -dbname NASDAQ -levels NASDAQ_LEVELS \
//                        -symbol AAPL -input ticks.bin
// -------------------------------------------------------------------------

#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cstdlib>
#include <string>

#include "client_lib/onetick.h"
#include "client_lib/OneTickLibVersionCheck.h"

// ---- wire record emitted by session.py (packed, little-endian) -----------
// rectype: 0 = trade (T), 1 = level (<VENUE>_LEVELS), 2 = book (PRL state)
#pragma pack(push, 1)
struct wire_rec {
    uint8_t  rectype;
    int64_t  cap_ns;        // col 0  (also the tick timestamp)
    int64_t  send_ns;       // col 1
    int64_t  msg_id;        // col 2
    int64_t  raw_ns;        // col 3
    double   price;         // T col7 / PRL col6 / BOOK col6
    int64_t  size;          // T col6 / PRL col7 / BOOK col7
    int32_t  event_flag;    // PRL col9
    int32_t  buy_sell_flag; // PRL/BOOK col10
    char     record_type[2];// PRL/BOOK col8 (1 char + NUL)
    char     trade_id[64];  // T col8
    char     sale_flags[128];// T col9
};
#pragma pack(pop)

// ---- OneTick stored tick layouts (schema derived from these) -------------
// Field names here BECOME the OneTick field names (they must match generic).
// 64-bit integer fields use omd::OT_int64 (the type the auto-detect template is
// specialized for -> TYPE_INT64); native long/int64_t hits the undefined generic.
struct trd_tick_t {
    omd::OT_int64 CAP_NS;
    omd::OT_int64 SEND_NS;
    omd::OT_int64 RAW_NS;
    omd::OT_int64 MESSAGE_ID;
    double        PRICE;
    omd::OT_int64 SIZE;
    char          TRADE_ID[64];
    char          SALE_FLAGS[128];
};

struct lvl_tick_t {
    omd::OT_int64 CAP_NS;
    omd::OT_int64 SEND_NS;
    omd::OT_int64 RAW_NS;
    omd::OT_int64 MESSAGE_ID;
    double        PRICE;
    omd::OT_int64 SIZE;
    char          RECORD_TYPE[2];
    int32_t       EVENT_FLAG;
    int32_t       BUY_SELL_FLAG;
    int32_t       TICK_STATUS;
};

struct book_tick_t {
    double  PRICE;
    int32_t SIZE;
    char    RECORD_TYPE[2];
    int32_t BUY_SELL_FLAG;
    int32_t TICK_STATUS;
    omd::OT_time_nsec DELETED_TIME;  // orderbook ticks require deleted_time (0 = active)
};

static std::string g_levels, g_symbol, g_input, g_archive, g_sorted;
static std::string g_context = "DEFAULT", g_dbname;
static int g_date = 0;   // YYYYMMDD archive date

static void usage(const char *p) {
    std::fprintf(stderr,
      "usage: %s -date <YYYYMMDD> -dbname <DB> -archive <dir> -sorted <dir> -levels <DB_LEVELS> -symbol <SYM> -input <f> [-context <C>]\n", p);
    std::exit(1);
}

// omd::OT_int64 struct fields auto-detect to TYPE_INT64 via plain ADD_FIELD.
#define ADD_I64(d, f) TICK_DESCRIPTOR_ADD_FIELD(d, f)

static omd::timeval_t tv_of(int64_t ns) {
    return omd::timeval_t((time_t)(ns / 1000000000LL), (long)((ns % 1000000000LL) / 1000LL), (ns % 1000LL) * 1000LL);
}

int main(int argc, char const *const *argv) {
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        auto next = [&](std::string &dst){ if (++i>=argc) usage(argv[0]); dst=argv[i]; };
        std::string val;
        if      (a=="-date")  { next(val); g_date=std::atoi(val.c_str()); }
        else if (a=="-context") next(g_context);
        else if (a=="-dbname")  next(g_dbname);
        else if (a=="-archive") next(g_archive);
        else if (a=="-sorted")  next(g_sorted);
        else if (a=="-levels")  next(g_levels);
        else if (a=="-symbol")  next(g_symbol);
        else if (a=="-input")   next(g_input);
        else usage(argv[0]);
    }
    if (g_archive.empty()||g_sorted.empty()||g_levels.empty()||g_symbol.empty()||g_input.empty()||
        g_dbname.empty()||!g_date)
        usage(argv[0]);

    omd::OneTickLib one_tick_app(NULL);
    // Use the private locator selected via ONE_TICK_CONFIG.
    omd::ArchiveLoader *loader =
        new omd::ArchiveLoader(g_date, g_context.c_str(), g_dbname.c_str(), NULL, false, false);
    bool track = false;

    // --- trade descriptor (type name = "T") ---
    omd::TickDescriptorForStruct<trd_tick_t> td("T", track);
    ADD_I64(td, CAP_NS);
    ADD_I64(td, SEND_NS);
    ADD_I64(td, RAW_NS);
    ADD_I64(td, MESSAGE_ID);
    TICK_DESCRIPTOR_ADD_FIELD(td, PRICE);
    ADD_I64(td, SIZE);
    TICK_DESCRIPTOR_ADD_FIELD(td, TRADE_ID);
    TICK_DESCRIPTOR_ADD_FIELD(td, SALE_FLAGS);
    omd::ArchiveLoader::TickDescriptorHandle th = loader->submit_tick_descriptor(td);

    // --- level descriptor (type name = "<VENUE>_LEVELS") ---
    omd::TickDescriptorForStruct<lvl_tick_t> ld(g_levels.c_str(), track);
    ADD_I64(ld, CAP_NS);
    ADD_I64(ld, SEND_NS);
    ADD_I64(ld, RAW_NS);
    ADD_I64(ld, MESSAGE_ID);
    TICK_DESCRIPTOR_ADD_FIELD(ld, PRICE);
    ADD_I64(ld, SIZE);
    TICK_DESCRIPTOR_ADD_FIELD(ld, RECORD_TYPE);
    TICK_DESCRIPTOR_ADD_FIELD(ld, EVENT_FLAG);
    TICK_DESCRIPTOR_ADD_FIELD(ld, BUY_SELL_FLAG);
    TICK_DESCRIPTOR_ADD_FIELD(ld, TICK_STATUS);
    omd::ArchiveLoader::TickDescriptorHandle lh = loader->submit_tick_descriptor(ld);

    // --- order-book state descriptor (type name = "PRL", key = PRICE+side) ---
    omd::TickDescriptorForStruct<book_tick_t> bd("PRL", track);
    TICK_DESCRIPTOR_ADD_FIELD(bd, PRICE);
    TICK_DESCRIPTOR_ADD_FIELD(bd, SIZE);
    TICK_DESCRIPTOR_ADD_FIELD(bd, RECORD_TYPE);
    TICK_DESCRIPTOR_ADD_FIELD(bd, BUY_SELL_FLAG);
    TICK_DESCRIPTOR_ADD_FIELD(bd, TICK_STATUS);
    TICK_DESCRIPTOR_ADD_FIELD(bd, DELETED_TIME);
    const char *keys[2] = {"PRICE", "BUY_SELL_FLAG"};
    bd.set_state_key_fields(keys, 2);
    omd::ArchiveLoader::TickDescriptorHandle bh = loader->submit_tick_descriptor(bd);

    // OneTick loaders require the full symbol as "<symbol>-<ticktype>"; the
    // ticktype suffix (not the descriptor name alone) is what the query filters.
    std::string sym_t = g_symbol + "-T";
    std::string sym_l = g_symbol + "-" + g_levels;
    std::string sym_b = g_symbol + "-PRL";

    FILE *in = g_input=="-" ? stdin : std::fopen(g_input.c_str(), "rb");
    if (!in) { std::fprintf(stderr, "cannot open %s\n", g_input.c_str()); return 2; }
    wire_rec r;
    unsigned long nt=0,nl=0,nb=0;
    static_assert(sizeof(wire_rec)==251, "wire layout changed");
    size_t n;
    while ((n=std::fread(&r, 1, sizeof(r), in)) == sizeof(r)) {
        if (r.rectype>2) { std::fprintf(stderr,"Invalid tick type\n"); return 3; }
        omd::timeval_t tv = tv_of(r.cap_ns);
        if (r.rectype == 0) {
            trd_tick_t t{};
            t.CAP_NS=r.cap_ns; t.SEND_NS=r.send_ns; t.RAW_NS=r.raw_ns; t.MESSAGE_ID=r.msg_id;
            t.PRICE=r.price; t.SIZE=r.size;
            std::strncpy(t.TRADE_ID, r.trade_id, sizeof(t.TRADE_ID)-1);
            std::strncpy(t.SALE_FLAGS, r.sale_flags, sizeof(t.SALE_FLAGS)-1);
            loader->submit_tick(sym_t.c_str(), th, tv, &t); ++nt;
        } else if (r.rectype == 1) {
            lvl_tick_t l{};
            l.CAP_NS=r.cap_ns; l.SEND_NS=r.send_ns; l.RAW_NS=r.raw_ns; l.MESSAGE_ID=r.msg_id;
            l.PRICE=r.price; l.SIZE=r.size;
            l.RECORD_TYPE[0]=r.record_type[0]; l.RECORD_TYPE[1]=0;
            l.EVENT_FLAG=r.event_flag; l.BUY_SELL_FLAG=r.buy_sell_flag; l.TICK_STATUS=0;
            loader->submit_tick(sym_l.c_str(), lh, tv, &l); ++nl;
        } else {
            book_tick_t b{};
            b.PRICE=r.price; b.SIZE=(int32_t)r.size;
            b.RECORD_TYPE[0]=r.record_type[0]; b.RECORD_TYPE[1]=0;
            b.BUY_SELL_FLAG=r.buy_sell_flag; b.TICK_STATUS=0;  // DELETED_TIME=0 via b{} default ctor
            loader->submit_tick(sym_b.c_str(), bh, tv, &b); ++nb;
        }
    }
    if (n || std::ferror(in) || !(nt+nl+nb)) {
        std::fprintf(stderr,"Empty, truncated or unreadable binary input\n");
        return 3;
    }
    std::fclose(in);
    loader->all_ticks_submitted();  // Required to commit the daily partition.
    delete loader;
    std::fprintf(stderr, "binary-submitted %lu T + %lu LEVELS + %lu BOOK ticks (no ascii)\n", nt, nl, nb);
    return 0;
}
