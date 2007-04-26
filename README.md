# BFOS buildsys

Builds BFOS with [buildsyspp](https://github.com/alliedtelesis/buildsyspp),
inside a Docker container.

## Setup

The build container needs the i686-elf and x86_64-elf cross toolchains, built
with crosstool-ng from `toolchain/i686-elf.config` and
`toolchain/x86_64-elf.config`. Copy the resulting
`toolchain-i686-elf.tar.xz` and `toolchain-x86_64-elf.tar.xz` into
`docker/toolchains/`.

## Building

    ./build.sh              # build targets/bfos-x86.lua
    ./build.sh mm-linux     # build MM, another kernel (svn r977), as a Linux program
    ./build.sh mm-x86       # build it as a kernel (svn r1038), with initldr to start it
    ./build.sh mm-AMD64     # the same for AMD64 (svn r1344)
    ./build.sh initldr-AMD64 # build initldr for AMD64 (svn r1149), with a kernel to test it
    ./check-code.sh         # lint, build, and boot the image in qemu

`build.sh` builds the container when needed, fetches buildsyspp at the
commit in `config/buildsyspp.version` into `tools/`, and runs it. The boot
image ends up in `output/bfos-x86/install/boot.cd`.

Component sources are pinned in `config/versions-bfos.lua`. 
When `BFOS_REPOS` points at local clones of the component repositories
they are used instead of the server.

The C library is [newlib](https://sourceware.org/newlib/): `package/newlib`
downloads its release into `dl/`, checks it against `Digest`, and applies
`bfos.patch`, which is all that we've changed (its licences are in the
release's `COPYING.NEWLIB`). Our own parts (the system calls, malloc, locks and
threads) are in the `lib` repository.

`config/boot-test.conf` says what successful boot output looks like.
