# Build buildsyspp for BFOS: see buildsyspp.lua

SOURCES := $(shell find src -name '*.cpp') sha256.cpp
OBJS := $(SOURCES:%.cpp=build/%.o)

# (tar is found in PATH there)
CXXFLAGS := -std=gnu++17 -Os -Wall -Wextra -D_GNU_SOURCE -DTAR_CMD='"tar"' -Isrc -Icompat -isystem boost

all: buildsys

buildsys: $(OBJS)
	$(TOOL)g++ -s -o $@ $^ -llua

build/%.o: %.cpp
	@mkdir -p $(@D)
	$(TOOL)g++ $(CXXFLAGS) -c -o $@ $<

install: buildsys
	mkdir -p $(DESTDIR)/tools/bin
	cp buildsys $(DESTDIR)/tools/bin/

.PHONY: all install
