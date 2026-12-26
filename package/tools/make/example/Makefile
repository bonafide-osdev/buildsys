# Something small for make to build
CFLAGS = -O2 -Wall
OBJECTS = main.o sum.o

sums: $(OBJECTS)
	gcc -o $@ $(OBJECTS)

%.o: %.c sum.h
	gcc $(CFLAGS) -c -o $@ $<

# (these need a shell)
lines := $(shell cat *.c | wc -l)
# (most makefiles say this one, which is found with PATH)
count: SHELL = /bin/sh
count: sums
	@total=0; for f in *.c; do total=$$((total + $$(wc -l < $$f))); done; \
	echo "$$total of $(lines) lines" | tee count

broken:
	gcc -c none.c
