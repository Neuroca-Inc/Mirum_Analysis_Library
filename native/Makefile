CXX ?= g++
PYTHON ?= python3
BIN ?= build
CPPFLAGS += -DGLFW_INCLUDE_NONE -Ivendor -Ivendor/glfw/include -Ivendor/imgui -Ivendor/imgui/backends -Ivendor/imgui/misc/cpp -Ivendor/implot
CXXFLAGS ?= -O1
CXXFLAGS += -std=c++17 -pthread -MMD -MP
LIBS := -l:libGL.so.1 -l:libEGL.so.1 -ldl -pthread
SRC := vendor/imgui/imgui.cpp vendor/imgui/imgui_widgets.cpp vendor/imgui/imgui_draw.cpp vendor/imgui/imgui_tables.cpp vendor/imgui/misc/cpp/imgui_stdlib.cpp vendor/imgui/backends/imgui_impl_glfw.cpp vendor/imgui/backends/imgui_impl_opengl3.cpp vendor/implot/implot.cpp vendor/implot/implot_items.cpp
OBJ := $(SRC:%.cpp=$(BIN)/%.o)
.PHONY: all vendor writer
all: $(BIN)/nexus writer
vendor: $(OBJ)
writer:
	$(MAKE) -C transport BIN="$(if $(filter /%,$(BIN)),$(BIN),../$(BIN))"
$(BIN)/nexus: $(BIN)/main.o $(OBJ) $(BIN)/libglfw.so.3
	$(CXX) $(filter %.o,$^) $(LIBS) -L$(BIN) -l:libglfw.so.3 -Wl,-rpath,'$$ORIGIN' -o "$@"
$(BIN)/libglfw.so.3: find_glfw.py
	@mkdir -p "$(BIN)"
	"$(PYTHON)" find_glfw.py "$@"
$(BIN)/vendor/implot/implot_items.o: CPPFLAGS += -DIMPLOT_CUSTOM_NUMERIC_TYPES='(float)(double)'
$(BIN)/%.o: %.cpp
	@mkdir -p "$(@D)"
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -c "$<" -o "$@"
-include $(OBJ:.o=.d) $(BIN)/main.d

# Standalone headless checks for every live tab. Supply a fresh directory
# outside the application to $(BIN)/test-live --test DIRECTORY.
$(BIN)/test-live: ../tests/test_live.cpp live.hpp live_signal.hpp transport/ring.hpp transport/schema.hpp $(OBJ)
	$(CXX) $(CPPFLAGS) $(CXXFLAGS) -I. "$<" $(filter-out %/imgui_impl_glfw.o %/imgui_impl_opengl3.o,$(OBJ)) -o "$@"
