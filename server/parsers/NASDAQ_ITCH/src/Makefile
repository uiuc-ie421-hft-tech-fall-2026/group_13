# Build the multithreaded NASDAQ TotalView-ITCH 5.0 parser.
#   Linux           : make
#   Windows (MSYS2) : mingw32-make   (with C:\msys64\ucrt64\bin on PATH)
#
# Targets
#   mt        -O2 build (default)
#   mt-native -O3 -march=native -flto: build it ON the box that runs it
#   tsan      ThreadSanitizer build (Linux only; MinGW has no TSan)
#   seekable  make_seekable: rewrites a capture as a seekable .pcap.zst, which the parser
#             decompresses on several threads (needs libzstd; see ../../common/make_seekable.cpp)
#
# .pcap.zst input needs libzstd (MSYS2: mingw-w64-ucrt-x86_64-zstd; Debian/Ubuntu: libzstd-dev).
# It is detected automatically; ZSTD=0 builds without it (plain .pcap input only).

CXX    ?= g++
STD    := -std=c++17
WARN   := -Wall -Wextra -Wno-unused-parameter
COMMON := ../../common/mt_common.h

ZSTD ?= $(shell echo '\#include <zstd.h>' | $(CXX) -E -x c++ - >/dev/null 2>&1 && echo 1 || echo 0)

ifeq ($(OS),Windows_NT)
  EXT := .exe
  RM_F := $(if $(findstring rm.exe,$(shell where rm 2>&1)),rm -f,del /Q)
  SYS_LIBS := -lpsapi
  ZSTD_LIB := -l:libzstd.a
else
  EXT := .out
  RM_F := rm -f
  SYS_LIBS :=
  ZSTD_LIB := -lzstd
endif

ifeq ($(ZSTD),1)
  ZFLAGS := -DMT_HAVE_ZSTD=1
  ZLIBS  := $(ZSTD_LIB)
else
  ZFLAGS := -DMT_HAVE_ZSTD=0
  ZLIBS  :=
endif

SRC    := nasdaq_parser_mt.cpp
MT     := nasdaq_parser_mt$(EXT)
NATIVE := nasdaq_parser_mt_native$(EXT)
SEEK   := make_seekable$(EXT)
TSAN   := nasdaq_parser_mt_tsan$(EXT)

.PHONY: all mt mt-native tsan seekable clean
all: mt
mt: $(MT)
mt-native: $(NATIVE)
tsan: $(TSAN)
seekable: $(SEEK)

$(MT): $(SRC) $(COMMON)
	$(CXX) $(STD) $(WARN) -O2 -pthread $(ZFLAGS) $(SRC) $(ZLIBS) $(SYS_LIBS) -o $@

$(NATIVE): $(SRC) $(COMMON)
	$(CXX) $(STD) $(WARN) -O3 -march=native -flto=auto -pthread $(ZFLAGS) $(SRC) $(ZLIBS) $(SYS_LIBS) -o $@

$(TSAN): $(SRC) $(COMMON)
	$(CXX) $(STD) $(WARN) -O1 -g -fsanitize=thread -pthread $(ZFLAGS) $(SRC) $(ZLIBS) -o $@

$(SEEK): ../../common/make_seekable.cpp
	$(CXX) $(STD) $(WARN) -O2 -pthread ../../common/make_seekable.cpp $(ZSTD_LIB) -o $@

clean:
	-$(RM_F) $(MT) $(NATIVE) $(TSAN) $(SEEK)
