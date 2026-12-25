#!/usr/bin/env python3
"""Have BFOS build BFOS, and then see if what it built works.

./build.sh --run python3 scripts/self.py [--keep DIR] [--memory MB]

bfos-x86 and bfos-tools have to be built first: this boots that CD with that tools disk, a disk with the source of
all that bfos-x86 has, and one to work on. (newlib comes built.) Then it makes a CD with what BFOS built, and runs
programs.py with that. It takes over an hour.
"""
import argparse
import filecmp
import glob
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.dirname(HERE)
BUILT = os.path.join(TOP, "output", "bfos-x86")
spec = importlib.util.spec_from_file_location("two", os.path.join(HERE, "two-machines.py"))
two = importlib.util.module_from_spec(spec)
spec.loader.exec_module(two)


def run(*args, **more):
    return subprocess.run(args, check=True, **more)


def ext2(image, size, label, *more):
    run("mke2fs", "-q", "-F", "-t", "ext2", "-I", "128", "-L", label, *more, image, size)


def get_source(to):
    """What each package was built from, for build.sh."""
    os.makedirs(to)
    with open(os.path.join(HERE, "self", "build.sh")) as f:
        packages = f.read().split("for p in ")[1].split("; do")[0].replace("\\", " ").split()
    for p in packages:
        repos = glob.glob(os.path.join(BUILT, p, "work", "*", ".git"))
        if not repos:
            continue  # (libtest is in this repository)
        os.makedirs(os.path.join(to, p))
        tar = run("git", "-c", "safe.directory=*", "-C", os.path.dirname(repos[0]), "archive", "HEAD",
                  stdout=subprocess.PIPE).stdout
        run("tar", "xf", "-", "-C", os.path.join(to, p), input=tar)
    for d, name in (("bfos/build-helpers", "build"), ("libtest", "libtest"), ("users", "users")):
        shutil.copytree(os.path.join(TOP, "package", d), os.path.join(to, name))
    shutil.copytree(os.path.join(BUILT, "newlib", "new", "staging"), os.path.join(to, "newlib"))


def build(args, work, disks):
    """On BFOS."""
    extra = []
    for d, snapshot in disks:
        extra += ["-drive", f"file={d},format=raw,if=virtio,snapshot={snapshot}"]
    m = two.Machine(args, work, "self", "52:54:00:12:34:56", "user", tuple(extra), "all")
    try:
        m.ready(60)
        m.crash()
        m.type("sh /self/build.sh /self/src /work/w")
        m.wait_screen("self: ", 3 * 3600)
        if "self: built everything" not in m.screen():
            raise two.Failed("it didn't build")
        m.type("sync")
        m.type("echo is it all written")  # (crash does one thing at a time)
        m.wait_screen("\nis it all written", 60)
    except two.Failed as e:
        print(f"self: FAIL: {e}")
        print(m.screen())
        print(m.said()[-2500:])
        return False
    finally:
        m.qemu.kill()
        m.qemu.wait()
    return True


def make_cd(work, disk):
    """Our CD, with the files that BFOS built instead."""
    out, root = os.path.join(work, "out"), os.path.join(work, "cd")
    os.makedirs(out)
    os.makedirs(root)
    run("e2fsck", "-fn", disk, stdout=subprocess.DEVNULL)
    subprocess.run(["debugfs", "-R", f"rdump /w/root {out}", disk], check=True, stderr=subprocess.DEVNULL)
    run("tar", "xf", glob.glob(os.path.join(BUILT, "image", "rootfs", "new", "install", "rootfs.tar"))[0], "-C", root)
    count = same = 0
    out = os.path.join(out, "root")
    for d, _, files in os.walk(out):
        for f in files:
            new = os.path.join(d, f)
            old = os.path.join(root, os.path.relpath(new, out))
            count += 1
            same += filecmp.cmp(new, old, False)
            shutil.copyfile(new, old)
    print(f"self: {count} files, and {same} are the same as ours (which another compiler made)")
    cd = os.path.join(work, "self.cd")
    run("sh", os.path.join(TOP, "package", "image", "disk", "create-grub-menu.sh"), cwd=root)
    run("grub-mkrescue", "-o", cd, root, "--", "-volid", "BFOS", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return cd


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", help="a new directory, to keep the logs and disks in")
    ap.add_argument("--machine", default="i386", help="which qemu to use")
    ap.add_argument("--memory", type=int, default=1024, help="the machine's memory, in MB")
    args = ap.parse_args()
    args.image = os.path.join(BUILT, "install", "boot.cd")
    work = os.path.abspath(args.keep or tempfile.mkdtemp(prefix="self."))
    disk = os.path.join(work, "disk")
    get_source(os.path.join(disk, "src"))
    shutil.copy(os.path.join(HERE, "self", "build.sh"), disk)
    source, ours = os.path.join(work, "self.img"), os.path.join(work, "work.img")
    ext2(source, "128M", "self", "-d", disk)
    ext2(ours, "1G", "work")
    tools = os.path.join(TOP, "output", "bfos-tools", "install", "tools.img")
    print("self: BFOS is building BFOS", flush=True)
    if not build(args, work, ((tools, "on"), (source, "on"), (ours, "off"))):
        return 1
    cd = make_cd(work, ours)
    print("self: does that work ?", flush=True)
    result = subprocess.run([sys.executable, os.path.join(HERE, "programs.py"), cd], check=False).returncode
    print("self: " + ("PASS" if result == 0 else "FAIL"))
    return result


if __name__ == "__main__":
    sys.exit(main())
