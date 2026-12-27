# git's own makefile reads this, for BFOS (see git.lua)
CC = i686-pc-bfos-gcc
AR = i686-pc-bfos-ar
CFLAGS = -Os -std=gnu99
prefix = /tools
# (cat: it writes to the screen itself, as there's no less)
DEFAULT_PAGER = cat
CURL_CFLAGS =
CURL_LDFLAGS = -lcurl -lmbedtls -lmbedx509 -lmbedcrypto -lz

# There's no fork (see bfos.patch and compat). Newer than 2.98, git might not do without Rust
COMPAT_CFLAGS += -DUSE_POSIX_SPAWN -I$(BFOS_COMPAT) -include bfos.h
NO_RUST = 1
CSPRNG_METHOD = arc4random
PTHREAD_LIBS =
NO_MKDTEMP = 1
NO_MMAP = 1
NO_POSIX_GOODIES = 1
NO_PRECOMPILED_HEADER = 1
NO_REGEX = 1
NO_SETITIMER = 1
NO_UNIX_SOCKETS = 1
NO_WRITEV = 1

# Nothing here has these
NO_EXPAT = 1
NO_GETTEXT = 1
NO_GITWEB = 1
NO_ICONV = 1
NO_OPENSSL = 1
NO_PERL = 1
NO_PYTHON = 1
NO_TCLTK = 1
