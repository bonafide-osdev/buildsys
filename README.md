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

    ./build.sh              # build targets/bfos-x86.lua, whose kernel is MM
    ./build.sh bfos-AMD64   # the same for AMD64 (svn r1344)
    ./build.sh npm-x86      # with NPM, the other kernel (svn r1074)
    ./build.sh mm-linux     # build just MM, as a Linux program (svn r977)
    ./build.sh initldr-AMD64 # build initldr for AMD64 (svn r1149), with a kernel to test it
    ./build.sh bfos-tools   # build the compiler for BFOS, and what's made with it (see below)
    ./check-code.sh         # lint, build, and boot the image in qemu

`build.sh` builds the container when needed, fetches buildsyspp at the
commit in `config/buildsyspp.version` into `tools/`, and runs it. The boot
image ends up in `output/bfos-x86/install/boot.cd`.

Component sources are pinned in `config/versions-*.lua`. 
When `BFOS_REPOS` points at local clones of the component repositories
they are used instead of the server.

The C library is [newlib](https://sourceware.org/newlib/): `package/newlib`
downloads its release into `dl/`, checks it against `Digest`, and applies
`bfos.patch`, which is all that we've changed (its licences are in the
release's `COPYING.NEWLIB`). Our own parts (the system calls, malloc, locks and
threads) are in the `lib` repository.

`config/boot-test*.conf` say what successful boot output looks like.
The other tests use KVM if there's a `/dev/kvm` (`BFOS_KVM=0` says not to).

## Starting from a hard disk

ext3 disks can be used too. Changes go to the journal first, so if BFOS stops in the middle of some, it puts the disk right itself
when it's started again. (`mke2fs -t ext3` makes one. An ext2 disk is read-only after that, until e2fsck has been used.)

Files on ext2 disks have an owner, and a mode as on Linux. In crash, `share FILE USER read` (or `write`, or `no`) lets another
user have one of yours, and for a directory, what's made in it from then on. Linux knows those as ACLs. What the system owns is
everyone's, as far as their mount points let them. `scripts/owners.py` tries all of that.

`scripts/harddisk.py` makes a disk with GRUB and an ext2 partition, which has what's on the CD. BFOS can write to it:

    ./build.sh --run python3 scripts/harddisk.py output/bfos.img
    qemu-system-i386 -m 512 -drive file=output/bfos.img,format=raw

## Drivers

A driver that crashes is started again, up to 5 times in a minute, and what was using it carries on: disks stay mounted,
and connections stay open. In crash, `drivers` lists them, and `drivers restart NAME` restarts one (the user needs
`allow drivers` in `package/users/users.txt`). `scripts/drivers.py` tries that with the disks, network cards, PCI, the
screen and the keyboard.

Disks can be IDE, SATA (AHCI), NVMe, virtio or USB. An NVMe one with qemu:

    qemu-system-i386 -m 512 -cdrom output/bfos-x86/install/boot.cd \
        -drive file=disk.img,format=raw,if=none,id=disk -device nvme,drive=disk,serial=1

## USB

Keyboards, sticks and other disks work, on USB 3 controllers (xHCI), USB 2 ones (EHCI) and the USB 1 ones that Intel
and VIA made (UHCI). They can be plugged in at any time (after hubs too). With qemu:

    qemu-system-i386 -m 512 -cdrom output/bfos-x86/install/boot.cd -device qemu-xhci -device usb-kbd \
        -drive file=stick.img,format=raw,if=none,id=stick -device usb-storage,drive=stick

A keyboard that isn't for a screen yet is once ctrl-1 is hit on it. (Do `sync` before a stick is taken out.) Mice are
for windows, and each has to be told that it's for a screen too: press its left and right buttons together. It goes with the
keyboard that was used last. `scripts/usb.py` tries all of that, and its `--controller` says which sort to use.

"BFOS with one processor", in the boot loader's menu, is for a computer that has trouble when it uses them all. (There's
one with a graphics mode too.)

## Windows

"BFOS in a graphics mode", in the boot loader's menu, starts with a screen to log in at. It says how to use a keyboard
there (ctrl-1), and then a mouse. Once you've logged in, it shows your windows. F1 is the console's menu: F4 goes back to your
windows, and F3 logs out. Your programs carry on, and your windows are there the next time. F1 on the login screen is for logging
in with text, which is also what there is if the graphics engine doesn't start, and F4 goes back. `scripts/login.py` tries all of that.

A program could draw something that looks like the login screen, to be told your password. Programs never get F1 or Alt-F8, so those
show which it is: on the real one, F1 asks for your name in text, and Alt-F8 does nothing. Otherwise, F1 is the menu of whoever left
it there, and Alt-F8 locks the screen and says who that is.

Alt-F2 there is for starting a program: choose one, or type its name and arguments (`crash`, for example). One that
has a window of its own only gets that (try `scribble`, to draw with the mouse), and one that prints something gets a
terminal. That can be any size: long lines are split again to fit. A terminal is another way to see one of the console's, so it's also in the list on F1. Shift with Page Up, or
the mouse's wheel, shows what has gone off the top. The mouse chooses text there, Ctrl-Shift-C copies it, and Ctrl-Shift-V types what was
copied. (Ctrl-C and Ctrl-V, in other windows.)

Several people can use one screen, each with a keyboard and a mouse. Hit alt-F5 on a keyboard, and then click the mouse
that goes with it: those have their own pointer and window now. Alt-F5 again puts them back with the others. Alt-F6 there is
for someone else to log in: they get their own windows, and nobody can use the other's. Alt-F6 again logs them out. (F1 to
F3 only work from the first keyboard, as they're for the whole screen.) Alt-F7 lets someone else use the window that you're
in: its title says who can, and it's forgotten once either of you logs out.

A screen that nobody has used for 10 minutes is locked: what you were doing goes on, but it can't be seen until you give your password.
`Alt-F8` (or `lock`, in crash) does that at once. `lock after 20` changes how many minutes it takes, `lock never` stops it, and that's
kept in your home. (package/users/users.txt has what it is until then.) If several people are using a screen, it's only locked for the
one who's gone away. Their windows aren't there for the others then, but for those that they've shared. Someone else can still use a
locked screen: `Alt-F5`, a click, and `Alt-F6` to log in.

If the graphics engine crashes, it's started again, and your windows are back a few seconds later. (Not where you'd moved them to. If
someone else had a seat there, the screen's locked first.) It isn't if that's happened more than five times in a minute: the text
console is still there, and `drivers restart graphics-engine` tries again. `scripts/engine.py` tries that, and `Alt-F11`.

Each user's windows belong to their session (`session`), which the first program with a window starts. Programs use
`libge` for theirs, and `libwidget` for what's usually in one: buttons, lists, menus, and so on (`widgets` has one of each).
`scripts/widgets.py` tries those.

You can use one machine's windows on another, encrypted. First they have to get to know each other: in crash, on one (say, the
desk) and then on the other (the laptop), where ADDRESS is the desk's:

    remote pair laptop
    remote pair desk ADDRESS

Both show a number, and want a `yes` if it's the same on both. Then `remote on` lets the machines that the desk knows use its
windows, until `remote off`, and `remote show desk` on the laptop shows them there. (`remote forget laptop`, on the desk, is
for when the laptop's lost.) Your home has to be on an ext2 disk, so that nobody else can read the key. On a processor that doesn't
make random numbers itself (`rdrand`), which qemu's usual one doesn't, they're made from when devices interrupt. So `remote` can
have to wait for some typing, or for the network. `scripts/remote.py` tries it with two machines.

BFOS can also show the windows of a session of [xw-multiplexer](https://github.com/sparlane/xw-multiplexer) on the
computer that qemu's on:

    XWM_FRAME_COMPRESS=0 xw-server --socket try &
    WAYLAND_DISPLAY=try foot &
    socat TCP-LISTEN:5900,bind=127.0.0.1 UNIX:$XDG_RUNTIME_DIR/xwm-try.viewer.sock &
    qemu-system-i386 -m 512 -cdrom output/bfos-x86/install/boot.cd

and then, in crash:

    run /bfos/progs/xwjoin.bin 10.0.2.2 5900

And the other way round, that computer can show BFOS's windows, with this instead of `xw-server` and `foot`:

    socat TCP-LISTEN:5900,bind=127.0.0.1 UNIX-LISTEN:$XDG_RUNTIME_DIR/xwm-bfos.viewer.sock &
    xw-view --session bfos

and then `session` at the end of the same line in crash. (None of that is encrypted or asks who anyone is, so it's only
for this computer.)

Windows are moved by their title, or anywhere in them with alt, and alt-tab brings the last one to the front. The cross
in a title asks its program to close it. Its edges change its size, and `Alt-F11` gives it all of the screen, or puts it back. `scripts/session.py`, `scripts/terminal.py` and `scripts/seats.py` try BFOS's own
windows, and `scripts/windows.py` tries
xw-multiplexer's, in a container that has `xw-server` (`./build.sh --xwm`).

## Programs from somewhere else

BFOS itself is made with a bare metal compiler. Programs that weren't written for it
are made with `i686-pc-bfos-gcc` (`package/tools/cross-gcc`), which defines
`__bfos__`, and links them with what connects them to the file systems before `main`
(`package/tools/posix`). The `bfos-tools` target makes that compiler, then uses it to make
one that runs on BFOS, and puts it all on a disk, `output/bfos-tools/install/tools.img`.
It takes about an hour the first time, so nothing else needs it.

BFOS has the disk at `/tools`, and crash looks for programs in `/tools/bin`:

    qemu-system-i386 -m 512 -cdrom output/bfos-x86/install/boot.cd \
        -drive file=output/bfos-tools/install/tools.img,format=raw,if=virtio

It has make, nasm, and BusyBox's shell and small programs, too: `sh` is a shell like another system's, and scripts
that start with `#!/bin/sh` work.

The compilers are gcc, g++ and gdc (D programs run on `libd`, so there's no Phobos).

buildsyspp is on it as well (`buildsys`, from `package/tools/buildsyspp`), and downloads what packages need with
curl (`wget` there is a small script for that). git is too, for what's on a disk there and for `git://`, `http://`
and `https://`, but not SSH. HTTPS needs random numbers, and says so if there aren't enough yet (on a processor without
`rdrand`, such as qemu's usual one). Then try again after some typing.
`/tools/share/buildsyspp` is a small project to try (copy it to `/mem` and run its `try.sh`).

`scripts/tools.py` tries what's on it.

BFOS can build itself with those: the target `self-x86` is for buildsyspp there, and builds all of
bfos-x86 but the CD. It gets the source with git, and newlib's archive with curl.
This has it do that, copy it over what it started from, and start from that:

    ./build.sh --run python3 scripts/self.py
