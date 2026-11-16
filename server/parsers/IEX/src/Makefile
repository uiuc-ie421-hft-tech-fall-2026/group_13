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
#   mt-native -O3 -march=native -flto MT build, tuned to the CPU it is built on. Build it ON the
#             target box; the binary may not run on an older CPU.
#   pgo       mt-native + profile-guided optimization, trained on a real capture:
#               make pgo PGO_TRAIN=/path/to/slice_1gb.pcap
#   tsan      ThreadSanitizer build of the MT parser. Linux/Vagrant only: MinGW has no TSan
#
# All MT builds use -ffp-contract=off: with -march=native the compiler may otherwise fuse
# (ts_sec * 1e9) + (ts_usec * 1e3) into an FMA, which rounds differently and changes the
# capture timestamps, so the output would no longer match the baseline byte for byte.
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
  MT_LIBS := -lpsapi
  RUN := 
else
  EXT := .out
  RM_F := rm -f
  PROF_LDFLAGS :=
  MT_LIBS :=
  RUN := ./
endif

MT_FLAGS     := -O2 -pthread -ffp-contract=off
NATIVE_FLAGS := -O3 -march=native -flto=auto -pthread -ffp-contract=off
PGO_TRAIN    ?=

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
NATIVE  := iex_parser_mt_native$(EXT)
PGO     := iex_parser_mt_pgo$(EXT)

.PHONY: all release debug-o0 profile split mt mt-native pgo tsan clean

all: release debug-o0 profile split mt

release: $(RELEASE)
debug-o0: $(DEBUG)
profile: $(PROFILE)
split: $(SPLIT)
mt: $(MT)
tsan: $(TSAN)
mt-native: $(NATIVE)

$(RELEASE): $(MAIN_SRC) $(COMMON_SRC) $(HEADERS)
	$(CXX) $(STD) $(WARN) -O2 $(MAIN_SRC) $(COMMON_SRC) -o $@

$(DEBUG): $(MAIN_SRC) $(COMMON_SRC) $(HEADERS)
	$(CXX) $(STD) $(WARN) $(MAIN_SRC) $(COMMON_SRC) -o $@

$(PROFILE): $(MAIN_SRC) $(COMMON_SRC) $(HEADERS)
	$(CXX) $(STD) $(WARN) -O2 -g -pg $(MAIN_SRC) $(COMMON_SRC) $(PROF_LDFLAGS) -o $@

$(SPLIT): $(SPLIT_SRC) $(COMMON_SRC) $(HEADERS)
	$(CXX) $(STD) $(WARN) -O2 $(SPLIT_SRC) $(COMMON_SRC) -o $@

$(MT): $(MT_SRC) $(COMMON_SRC) $(HEADERS)
	$(CXX) $(STD) $(WARN) $(MT_FLAGS) $(MT_SRC) $(COMMON_SRC) $(MT_LIBS) -o $@

$(NATIVE): $(MT_SRC) $(COMMON_SRC) $(HEADERS)
	$(CXX) $(STD) $(WARN) $(NATIVE_FLAGS) $(MT_SRC) $(COMMON_SRC) $(MT_LIBS) -o $@

# Two builds with the same output name, so the profile files (.gcda) match up:
# 1) instrumented build, 2) training runs (ALL and sym.txt), 3) optimized rebuild.
pgo: $(MT_SRC) $(COMMON_SRC) $(HEADERS)
ifeq ($(strip $(PGO_TRAIN)),)
	$(error PGO_TRAIN is not set. Usage: make pgo PGO_TRAIN=/path/to/capture.pcap)
endif
	-$(RM_F) *.gcda
	$(CXX) $(STD) $(WARN) $(NATIVE_FLAGS) -fprofile-generate -fprofile-update=atomic $(MT_SRC) $(COMMON_SRC) $(MT_LIBS) -o $(PGO)
	$(RUN)$(PGO) $(PGO_TRAIN) pgo_train ALL --threads 4
	$(RUN)$(PGO) $(PGO_TRAIN) pgo_train ../sym.txt --threads 4
	$(CXX) $(STD) $(WARN) $(NATIVE_FLAGS) -fprofile-use -fprofile-correction -Wno-missing-profile $(MT_SRC) $(COMMON_SRC) $(MT_LIBS) -o $(PGO)
	-$(RM_F) pgo_train_trd.csv pgo_train_prl.csv pgo_train.txt *.gcda

$(TSAN): $(MT_SRC) $(COMMON_SRC) $(HEADERS)
	$(CXX) $(STD) $(WARN) -O1 -g -fsanitize=thread -pthread -ffp-contract=off $(MT_SRC) $(COMMON_SRC) -o $@

clean:
	-$(RM_F) $(RELEASE) $(DEBUG) $(PROFILE) $(SPLIT) $(MT) $(TSAN) $(NATIVE) $(PGO) gmon.out *.gcda
