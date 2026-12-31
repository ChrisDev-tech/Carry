HEADERS := $(wildcard src/*.hpp)
# Local offline builds may have a private set of headers and a static archive.
JSON_LIB := $(wildcard vendor/lib/libjson-c.a)
INCLUDES := $(if $(wildcard vendor/include),-Ivendor/include)
LIBS := -ldl -lutil -pthread -lncursesw -l:libcurl.so.4 $(if $(JSON_LIB),$(JSON_LIB),-ljson-c)

.PHONY: all
all: Carry

Carry: src/main.cpp $(HEADERS) $(JSON_LIB) Makefile
	$(CXX) $(CPPFLAGS) $(INCLUDES) -O2 -Wall -std=c++17 $(CXXFLAGS) $< -o $@.tmp \
	  $(LDFLAGS) $(LIBS) $(LDLIBS)
	mv -f $@.tmp $@

.PHONY: carry-benchmark-helper
carry-benchmark-helper:
	@test -n "$$BENCH_BIN"
	$(CXX) $(CPPFLAGS) $(INCLUDES) -O2 -Wall -std=c++17 $(CXXFLAGS) tools/benchmark.cpp \
	  -o "$$BENCH_BIN" $(LDFLAGS) $(LIBS) $(LDLIBS)

.PHONY: check
check: Carry
	@set -eu; \
	work=$$(mktemp -d); trap 'rm -r -- "$$work"' EXIT; \
	$(CXX) $(CPPFLAGS) $(INCLUDES) -O2 -Wall -std=c++17 $(CXXFLAGS) tests/context.cpp \
	  -o "$$work/context" $(LDFLAGS) $(LIBS) $(LDLIBS); \
	"$$work/context"; \
	BENCH_BIN="$$work/benchmark" $(MAKE) --no-print-directory carry-benchmark-helper; \
	unset CARRY_DATA CARRY_TEST_EXE CARRY_EDITION CARRY_STRATA_ROOT CARRY_STRATA_SETUP APPIMAGE; export TERM=xterm PYTHONDONTWRITEBYTECODE=1; \
	for test in tests/test-*.py; do \
	  if [ "$$test" = tests/test-appimage.py ] && [ ! -x 'dist/Carry.AppImage' ] && [ ! -x 'dist/Carry CPU only.AppImage' ] && [ -z "$${CARRY_TEST_APPIMAGE_FULL:-}" ] && [ -z "$${CARRY_TEST_APPIMAGE_CPU:-}" ]; then \
	    echo "AppImage ontbreekt, test overgeslagen"; continue; \
	  fi; \
	  echo "$$test"; python3 "$$test"; \
	done; \
	full_image=$${CARRY_TEST_APPIMAGE_FULL:-"$$PWD/dist/Carry.AppImage"}; \
	if [ -x "$$full_image" ]; then \
	  CARRY_TEST_EXE="$$(realpath -- "$$full_image")" python3 tests/test-strata.py; \
	fi

# Refresh comment-only function navigation before submitting source changes.
.PHONY: source-map
source-map:
	python3 tools/source-map.py
