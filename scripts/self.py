#!/usr/bin/env python3
"""Have BFOS build BFOS and put that where it starts from, and then see if it works.

./build.sh --run python3 scripts/self.py [--keep DIR] [--memory MB] [--processors N]

bfos-x86 and bfos-tools have to be built first: this makes a hard disk that starts that BFOS (see harddisk.py), and
one with the source of all that it has. BFOS builds that with the tools disk, on a disk to work on, and copies what
it made over what it started from. Then programs.py starts from there.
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


def load(name, file):
    """Another of these scripts."""
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, file))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


two = load("two", "two-machines.py")
harddisk = load("harddisk", "harddisk.py")


def run(*args, **more):
    return subprocess.run(args, check=True, **more)


def ext2(image, size, label, *more):
    run("mke2fs", "-q", "-F", "-t", "ext2", "-I", "128", "-L", label, *more, image, size)


def get_source(to):
    """What each package was built from, and these files, for buildsyspp."""
    for package in sorted(os.listdir(os.path.join(TOP, "package"))):
        for repo in glob.glob(os.path.join(BUILT, package, "work", "*", ".git")):
            name = os.path.basename(os.path.dirname(repo))
            os.makedirs(os.path.join(to, "src", name))
            tar = run("git", "-c", "safe.directory=*", "-C", os.path.dirname(repo), "archive", "HEAD",
                      stdout=subprocess.PIPE).stdout
            run("tar", "xf", "-", "-C", os.path.join(to, "src", name), input=tar)
    ours = os.path.join(to, "buildsys")
    for d in ("config", "helpers", "package", "targets"):
        shutil.copytree(os.path.join(TOP, d), os.path.join(ours, d))
    os.makedirs(os.path.join(ours, "dl"))
    for tarball in glob.glob(os.path.join(TOP, "dl", "newlib-*.tar.gz")):
        shutil.copy(tarball, os.path.join(ours, "dl"))


def build(args, work, disks):
    """On BFOS."""
    extra = ["-smp", str(args.processors)]
    for d, snapshot in disks:
        extra += ["-drive", f"file={d},format=raw,if=virtio,snapshot={snapshot}"]
    m = two.Machine(args, work, "self", "52:54:00:12:34:56", "user", tuple(extra), "all",
                    write=True)
    try:
        m.ready(60)
        m.crash()
        m.type("cp -r /self/buildsys /work/b")
        m.type("cd /work/b")
        m.type(f"buildsys targets/self-x86 --keep-going --parallel-packages 2 -- job-limit={args.processors}")
        if m.wait_shown("BuildSys: (Finished|Building: Failed)", 3 * 3600) != "Finished":
            raise two.Failed("it didn't build")
        m.type("cp -r output/self-x86/image/rootfs/work/root/. /bfos/")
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


def unpack(disk, what, to):
    """Get a directory out of an ext2 file system."""
    os.makedirs(to)
    run("e2fsck", "-fn", disk, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    run("debugfs", "-R", f"rdump {what} {to}", disk, stderr=subprocess.DEVNULL)
    return os.path.join(to, os.path.basename(what))


def look(work, image, disk, before):
    """Is everything that BFOS built where it starts from ? before is what was there."""
    files = os.path.join(work, "files")
    run("dd", f"if={image}", f"of={files}", "bs=1M", "skip=1", "conv=sparse", "status=none")
    built, now = unpack(disk, "/b/output/self-x86/image/rootfs/work/root", os.path.join(work, "built")), os.path.join(work, "now")
    for d in os.listdir(built):
        unpack(files, "/" + d, os.path.join(now, d))
    count = same = missing = 0
    for d, _, names in os.walk(built):
        for name in names:
            path = os.path.relpath(os.path.join(d, name), built)
            count += 1
            same += filecmp.cmp(os.path.join(d, name), os.path.join(before, path), False)
            there = os.path.join(now, path.split("/")[0], path)
            if not os.path.exists(there) or not filecmp.cmp(os.path.join(d, name), there, False):
                missing += 1
                print(f"self: {path} isn't what BFOS built")
    print(f"self: {count} files, and {same} are the same as ours (which another compiler made)")
    return count > 0 and missing == 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep", help="a new directory, to keep the logs and disks in")
    ap.add_argument("--machine", default="i386", help="which qemu to use")
    ap.add_argument("--memory", type=int, default=1024, help="the machine's memory, in MB")
    ap.add_argument("--processors", type=int, default=3, help="how many it has")
    args = ap.parse_args()
    work = os.path.abspath(args.keep or tempfile.mkdtemp(prefix="self."))
    args.image, before = os.path.join(work, "bfos.img"), os.path.join(work, "before")
    os.makedirs(before)
    harddisk.unpack("bfos-x86", before)
    harddisk.make(args.image, before)
    disk = os.path.join(work, "disk")
    get_source(disk)
    source, ours = os.path.join(work, "self.img"), os.path.join(work, "work.img")
    ext2(source, "256M", "self", "-d", disk)
    ext2(ours, "1G", "work")
    tools = os.path.join(TOP, "output", "bfos-tools", "install", "tools.img")
    print("self: BFOS is building BFOS", flush=True)
    if not build(args, work, ((tools, "on"), (source, "on"), (ours, "off"))):
        return 1
    if not look(work, args.image, ours, before):
        print("self: FAIL")
        return 1
    print("self: does it start from that, and work ?", flush=True)
    result = subprocess.run([sys.executable, os.path.join(HERE, "programs.py"), args.image], check=False).returncode
    print("self: " + ("PASS" if result == 0 else "FAIL"))
    return result


if __name__ == "__main__":
    sys.exit(main())
