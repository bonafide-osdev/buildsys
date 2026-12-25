# Build BusyBox in SRC, and install it (see busybox.lua)
export PATH := $(STAGING)/usr/bin:$(PATH)
TO = $(DESTDIR)/tools/bin

all:
	cp bfos.c $(SRC)/libbb/
	cp config $(SRC)/.config
	$(MAKE) -C $(SRC) oldconfig < /dev/null
	$(MAKE) -C $(SRC) -j4 busybox busybox.links

# (each name is a link: BFOS's ext2 has those, but not symbolic ones)
install: all
	mkdir -p $(TO)
	cp $(SRC)/busybox $(TO)/
	for name in $$(sed 's,.*/,,' $(SRC)/busybox.links); do ln $(TO)/busybox $(TO)/$$name; done
	mkdir -p $(DESTDIR)/tools/share
	install -m 755 scripts.sh $(DESTDIR)/tools/share/

.PHONY: all install
