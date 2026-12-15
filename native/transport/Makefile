CXX ?= g++
PYTHON ?= python3
BIN ?= ../build
CXXFLAGS ?= -O2
FLAGS = $(CXXFLAGS) -std=c++17 -Wall -Wextra -Wpedantic
.PHONY: all schema check-schema

all: $(BIN)/nexus-writer $(BIN)/libnexus-ring.so
schema:
	$(PYTHON) -B generate.py
check-schema:
	$(PYTHON) -B generate.py --check
$(BIN)/nexus-writer: writer.cpp ring.hpp schema.hpp
	@mkdir -p "$(@D)"
	$(CXX) $(FLAGS) "$<" -o "$@"
$(BIN)/libnexus-ring.so: bridge.cpp ring.hpp schema.hpp
	@mkdir -p "$(@D)"
	$(CXX) $(FLAGS) -fPIC -shared "$<" -o "$@"

