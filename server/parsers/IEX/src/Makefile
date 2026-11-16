# Build the IEX DEEP parser without the Vagrant VM.
#   Linux / Vagrant : make release
#   Windows (MSYS2) : mingw32-make release   (with C:\msys64\ucrt64\bin on PATH)
#
# Targets
#   release   -O2              -> official baseline build (what speedups are measured against)
#   debug-o0  no -O flag       -> same flags as the original Vagrantfile build
#   profile   -O2 -g -pg       -> gprof build; run it, then: gprof <exe> gmon.out > gprof.txt
#   split     -O2 split-by-first-letter variant (iex_parser_split.cpp)
#   mt        -O2 -pthread multithreaded parser (iex_parser_mt.cpp); output identical to release
#   tsan      ThreadSanitizer build of the MT parser. Linux/Vagrant only: MinGW has no TSan
#   all       release + debug-o0 + profile + split + mt

CXX      ?= g++
STD      := -std=c++17
WARN     := -Wall
UTILS    := ../../../utils

# Windows needs .exe so PowerShell/cmd will run the binary directly.
# MinGW gprof records NOTHING (empty flat profile) unless ASLR is disabled; -static
# also links libstdc++ into the exe so time spent in it is attributed by gprof.
ifeq ($(OS),Windows_NT)
  EXT := .exe
  # `rm` only exists if MSYS2/Git's usr/bin is on PATH; fall back to cmd's del.
  RM_F := $(if $(findstring rm.exe,$(shell where rm 2>&1)),rm -f,del /Q)
  PROF_LDFLAGS := -static -no-pie -Wl,--disable-dynamicbase,--disable-high-entropy-va
else
  EXT := .out
  RM_F := rm -f
  PROF_LDFLAGS :=
endif

COMMON_SRC := decode_messages.cpp $(UTILS)/logger.cpp
MAIN_SRC   := iex_parser.cpp
SPLIT_SRC  := iex_parser_split.cpp
MT_SRC     := iex_parser_mt.cpp
HEADERS    := decode_messages.h $(UTILS)/logger.h

RELEASE := iex_parser$(EXT)
DEBUG   := iex_parser_o0$(EXT)
PROFILE := iex_parser_prof$(EXT)
SPLIT   := iex_parser_split$(EXT)
MT      := iex_parser_mt$(EXT)
TSAN    := iex_parser_mt_tsan$(EXT)

.PHONY: all release debug-o0 profile split mt tsan clean

all: release debug-o0 profile split mt

release: $(RELEASE)
debug-o0: $(DEBUG)
profile: $(PROFILE)
split: $(SPLIT)
mt: $(MT)
tsan: $(TSAN)

$(RELEASE): $(MAIN_SRC) $(COMMON_SRC) $(HEADERS)
	$(CXX) $(STD) $(WARN) -O2 $(MAIN_SRC) $(COMMON_SRC) -o $@

$(DEBUG): $(MAIN_SRC) $(COMMON_SRC) $(HEADERS)
	$(CXX) $(STD) $(WARN) $(MAIN_SRC) $(COMMON_SRC) -o $@

$(PROFILE): $(MAIN_SRC) $(COMMON_SRC) $(HEADERS)
	$(CXX) $(STD) $(WARN) -O2 -g -pg $(MAIN_SRC) $(COMMON_SRC) $(PROF_LDFLAGS) -o $@

$(SPLIT): $(SPLIT_SRC) $(COMMON_SRC) $(HEADERS)
	$(CXX) $(STD) $(WARN) -O2 $(SPLIT_SRC) $(COMMON_SRC) -o $@

$(MT): $(MT_SRC) $(COMMON_SRC) $(HEADERS)
	$(CXX) $(STD) $(WARN) -O2 -pthread $(MT_SRC) $(COMMON_SRC) -o $@

$(TSAN): $(MT_SRC) $(COMMON_SRC) $(HEADERS)
	$(CXX) $(STD) $(WARN) -O1 -g -fsanitize=thread -pthread $(MT_SRC) $(COMMON_SRC) -o $@

clean:
	-$(RM_F) $(RELEASE) $(DEBUG) $(PROFILE) $(SPLIT) $(MT) $(TSAN) gmon.out
