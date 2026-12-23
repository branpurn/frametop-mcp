# Standalone Frametop MCP: C++ tests, --probe binaries, and helpers.
# Overlay ft-aicursor needs OpenVR + GBM; ./build.sh adds that when present.
CXX ?= g++
CXXFLAGS ?= -std=c++17 -O2 -Wall -Wextra
BUILD ?= build

.PHONY: all tests probes helpers test clean

all: tests probes helpers

$(BUILD):
	mkdir -p $(BUILD)

$(BUILD)/aicursor-test: tests/aicursor-test.cpp aicursor/image.h aicursor/protocol.h aicursor/world.h | $(BUILD)
	$(CXX) $(CXXFLAGS) -o $@ tests/aicursor-test.cpp

$(BUILD)/space3d-test: tests/space3d-test.cpp space3d/chaperone.h space3d/client.h space3d/mat.h space3d/protocol.h space3d/scene.h space3d/shapes.h space3d/world.h | $(BUILD)
	$(CXX) $(CXXFLAGS) -Werror -pthread -o $@ tests/space3d-test.cpp

$(BUILD)/ft-aicursor-probe: aicursor/ft-aicursor.cpp | $(BUILD)
	$(CXX) $(CXXFLAGS) -Wno-missing-field-initializers -DFT_PROBE_ONLY -o $@ aicursor/ft-aicursor.cpp

$(BUILD)/ft-space3d-probe: space3d/ft-space3d.cpp | $(BUILD)
	$(CXX) $(CXXFLAGS) -o $@ space3d/ft-space3d.cpp

$(BUILD)/ft-space3d: space3d/ft-space3d.cpp | $(BUILD)
	$(CXX) $(CXXFLAGS) -o $@ space3d/ft-space3d.cpp

tests: $(BUILD)/aicursor-test $(BUILD)/space3d-test
probes: $(BUILD)/ft-aicursor-probe $(BUILD)/ft-space3d-probe
helpers: $(BUILD)/ft-space3d

test: tests probes
	$(BUILD)/aicursor-test
	$(BUILD)/space3d-test

clean:
	rm -rf $(BUILD)
