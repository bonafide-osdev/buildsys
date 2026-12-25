# crt0.o and libbfos.a (see posix.lua)
TOOLS = $(STAGING)/usr/bin/i686-pc-bfos-
FROM = $(STAGING)/lib
TO = $(DESTDIR)/usr/i686-pc-bfos
LIBRARIES = user vfs auth thing udp
# (what lib leaves out of the C library that's shared, as BFOS's own programs don't use it)
FROM_LIBC = regcomp regexec regerror regfree collate collcmp fnmatch glob scandir ftw nftw

all: crt0.o libbfos.a

crt0.o: $(FROM)/start.o $(FROM)/cstart.o $(FROM)/start_posix.o
	$(TOOLS)ld -r -o $(@) $(^)

# (ar's scripts can put libraries in one. cstart.o's in crt0.o already)
libbfos.a: $(LIBRARIES:%=$(FROM)/lib%.a)
	( echo "CREATE $(@)"; $(foreach l,$(^),echo "ADDLIB $(l)";) echo "SAVE"; echo "END" ) | $(TOOLS)ar -M
	$(TOOLS)ar d $(@) cstart.o
	$(TOOLS)ar x $(FROM)/libc.a $(FROM_LIBC:%=libc_a-%.o)
	$(TOOLS)ar r $(@) $(FROM_LIBC:%=libc_a-%.o)
	$(TOOLS)ranlib $(@)

# (the compiler came with newlib's headers: these are the others)
install: all
	mkdir -p $(TO)/lib $(TO)/include
	cp crt0.o libbfos.a $(FROM)/libm.a $(TO)/lib/
	cp $(FROM)/libc-shared.a $(TO)/lib/libc.a
	cp $(FROM)/libc-shared.a $(TO)/lib/libg.a
	cd $(STAGING)/include && find . -type f | while read -r f; do \
		[ -e "$(STAGING)/usr/i686-pc-bfos/include/$$f" ] || install -D -m 644 "$$f" "$(TO)/include/$$f"; \
	done

.PHONY: all install
