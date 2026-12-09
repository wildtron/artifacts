# Builds into ../build/cpp. Needs a C++26 compiler (GCC 16 or newer).
CXXFLAGS ?= -std=c++26 -Wall -Wextra -O2 -g
OUT = ../build/cpp

$(OUT)/mytop: mytop.cpp tui.hpp
	mkdir -p $(OUT)
	$(CXX) $(CXXFLAGS) mytop.cpp -o $@
