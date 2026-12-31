# Programs and libraries for trying shared libraries that aren't on the list which the boot loader has
# (see libtest.h). They're installed in /progs, and libinlib in /lib. Each is made by one.mk

LIB_ARGS = C_CODE=$@.c LIB_NAME=$@ SHARED_LIB=$@
USER_ARGS = C_CODE=$@.c MODULE_NAME=$@
AUTH = $(STAGING)/lib/libauth.a $(STAGING)/lib/libthing.a

PROGRAMS = uselibs usesgone nothing manyruns hungry nettest showargs manystops endings spawning filetest owntest bigfile movetest restarts rights xwjoin gewindow scribble gespeed widgets

all: $(PROGRAMS) crasher

libinlib libgone:
	$(MAKE) -f one.mk $(LIB_ARGS) SHARED_DEPS=$(STAGING)/lib/libc.so all

libbeside: libinlib
	$(MAKE) -f one.mk $(LIB_ARGS) SHARED_DEPS="libinlib.so $(STAGING)/lib/libc.so" all

uselibs: libbeside
	$(MAKE) -f one.mk $(USER_ARGS) LDOPTS="libbeside.so libinlib.so" all

usesgone: libgone
	$(MAKE) -f one.mk $(USER_ARGS) LDOPTS=libgone.so all

nothing:
	$(MAKE) -f one.mk $(USER_ARGS) all

showargs filetest owntest bigfile movetest:
	$(MAKE) -f one.mk $(USER_ARGS) LDOPTS="$(STAGING)/lib/libvfs.a $(AUTH)" all

spawning:
	$(MAKE) -f one.mk $(USER_ARGS) LDOPTS="$(STAGING)/lib/libvfs.a $(STAGING)/lib/libudp.a $(AUTH)" all

manyruns hungry manystops endings:
	$(MAKE) -f one.mk $(USER_ARGS) LDOPTS="$(AUTH)" all

restarts rights:
	$(MAKE) -f one.mk $(USER_ARGS) LDOPTS="$(STAGING)/lib/libdevmgr.a $(STAGING)/lib/libvfs.a $(AUTH)" all

crasher:
	$(MAKE) -f one.mk $(USER_ARGS) LDOPTS=$(STAGING)/lib/libdevmgr.a all

nettest:
	$(MAKE) -f one.mk $(USER_ARGS) LDOPTS="$(STAGING)/lib/libudp.a $(AUTH)" all

xwjoin gewindow scribble gespeed:
	$(MAKE) -f one.mk $(USER_ARGS) LDOPTS="$(STAGING)/lib/libge.a $(STAGING)/lib/libdraw.a $(STAGING)/lib/libudp.a $(AUTH)" all

widgets:
	$(MAKE) -f one.mk $(USER_ARGS) LDOPTS="$(STAGING)/lib/libwidget.a $(STAGING)/lib/libge.a $(STAGING)/lib/libdraw.a $(AUTH)" all

install: all
	mkdir -p $(DESTDIR)/progs $(DESTDIR)/lib $(DESTDIR)/boot
	cp $(PROGRAMS:=.bin) boot/libbeside.so $(DESTDIR)/progs/
	cp crasher.bin $(DESTDIR)/boot/
	cp boot/libinlib.so $(DESTDIR)/lib/

.PHONY: all install libinlib libgone libbeside crasher $(PROGRAMS)
