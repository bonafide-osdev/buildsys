# BFOS buildsys

Builds BFOS with [buildsyspp](https://github.com/alliedtelesis/buildsyspp),
inside a Docker container.

## Setup

The build container needs the i686-elf cross toolchain, built with
crosstool-ng from `toolchain/i686-elf.config`.
Copy the resulting `toolchain-i686-elf.tar.xz` into
`docker/toolchains/`.

## Building

    ./build.sh              # build targets/bfos-x86.lua
    ./build.sh mno-x86      # build MNO, a kernel of its own (svn r884)
    ./build.sh npm-x86      # build NPM, which follows it (svn r933)
    ./build.sh mm-linux     # build MM, another (svn r977), as a Linux program
    ./build.sh mm-x86       # build it as a kernel (svn r1038)
    ./check-code.sh         # lint, build, and boot the image in qemu

`build.sh` builds the container when needed, fetches buildsyspp at the
commit in `config/buildsyspp.version` into `tools/`, and runs it. The boot
image ends up in `output/bfos-x86/install/boot.cd`.

Component sources are pinned in `config/versions-bfos.lua`. 
When `BFOS_REPOS` points at local clones of the component repositories
they are used instead of the server.

`config/boot-test.conf` says what successful boot output looks like.
