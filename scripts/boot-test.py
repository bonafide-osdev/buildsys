#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
"""Boot a BFOS CD image in qemu and check that it booted.

Runs qemu headless for a while, collecting the serial port, the Bochs/qemu
0xe9 debug port and the VGA text screen. The boot passes if:
  - qemu did not reset (a triple fault exits qemu, because of -no-reboot),
  - the success pattern and texts from the config file appear in the output, and
  - no failure pattern appears.

Config file (default config/boot-test.conf) lines, '#' starts a comment:
  marker = <python regex that must appear>
  says = <text that must appear too, but that can have other text in it: with
          several processors, programs can print at the same time>  (may be
          repeated. It has to be unlike what else is printed, whose letters
          could be taken for it)
  fail = <python regex that must not appear>   (may be repeated)
  ready = <text that says it's ready for keys to be pressed> (all of these, in any
          order)
  keys = <which keys to press then: qemu's names for them, split on spaces>
          (may be repeated)
  then = <text to wait for before the keys that come after this line. It has to be
            said after the last keys were pressed>
  screen = <text that must be on the screen at the end>   (may be repeated)
  seconds = <the longest to let it run>
  disk = <MiB>  (attach a blank raw disk of that size as the primary master)
  file = <NAME.TXT and its text>  (put this file on the disk, which then has one
          partition, with FAT on it. May be repeated)
  logical_file = <NAME.TXT and its text>  (put this in a logical partition of its own. The one
            for file is half of the disk then. May be repeated)
  cd_file = <DIR/NAME.BIN> </boot/name.bin>  (put this file from the CD on the disk too.
            May be repeated)
  virtio_file = <NAME.TXT and its text>  (give it a virtio disk of 4 MiB, without partitions, with
            this file on it. May be repeated: they're on the same disk)
  file_after = <NAME.TXT> <text>  (once it's ended, the hard disk's first partition has this file. Its
            lines have a space between them here. That's checked with fsck.fat too)
  virtio_after = <NAME.TXT> <text>  (the same, for the virtio disk)
  virtio_fat32 = <MiB>  (how big the virtio disk is, and it has FAT32)
  virtio_ext2 = <MiB>  (the same, for ext2)
                 A file's name can be in quotes, if it has spaces: "some file.txt" and its text
                 Text like "-> dir/other.txt" makes it a symbolic link to that, or checks that
                 it is one. (Short ones, and only for ext2)
  udp_echo = <port>  (answer UDP packets that come to this port of the computer that qemu's on,
            which is 10.0.2.2 for the machine: the answer is "heard " and the same)
  floppy = <KiB>  (put a blank floppy of that size, such as 1440, in drive A)
  floppy_file = <NAME.TXT> <text>  (make it a FAT disk with this file; can be repeated)
  machine = <which qemu to use>  (default i386; --machine is instead of this)
  qemu = <extra qemu arguments, split on spaces>  (may be repeated)
  settle = <how long to keep running once the marker shows up on the
            serial or debug port>  (default 2)

With --linux it runs programs instead: kernels that were built to run on
Linux, and their tests. Each has to end by itself with exit status 0, within
the time, and the marker is looked for in what they all printed.

Stopping soon after the marker keeps the test about booting: some old
revisions leak kernel resources and fall over after many thousands of
IPCs, long after a successful boot.
"""

import argparse
import os
import re
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time


def read_config(path):
    conf = {"marker": None, "says": [], "fail": [], "ready": [], "keys": [], "screen": [],
            "seconds": 10, "settle": 2,
            "qemu": [], "disk": 0, "file": [], "logical_file": [], "cd_file": [], "virtio_file": [], "virtio_after": [], "file_after": [], "udp_echo": 0, "floppy": 0, "virtio_fat32": 0, "virtio_ext2": 0, "floppy_file": [], "machine": "i386"}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.split("#", 1)[0].strip()
            if not line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip()
            if key in ("fail", "says", "screen", "ready", "file", "logical_file", "cd_file", "virtio_file",
                       "virtio_after", "file_after", "floppy_file"):
                conf[key].append(value)
            elif key == "qemu":
                conf[key] += value.split()
            elif key == "keys":  # (a list of what to wait for, and the keys to press then)
                if not conf["keys"]:
                    conf["keys"].append((None, []))
                conf["keys"][-1][1].extend(value.split())
            elif key == "then":
                conf["keys"].append((value, []))
            elif key in ("seconds", "settle", "disk", "floppy", "virtio_fat32", "virtio_ext2", "udp_echo"):
                conf[key] = int(value)
            elif key in ("marker", "machine"):
                conf[key] = value
            else:
                sys.exit(f"boot-test: unknown key {key!r} in {path}")
    if conf["marker"] is None:
        sys.exit(f"boot-test: no marker in {path}")
    if conf["keys"] and not conf["ready"]:
        sys.exit(f"boot-test: keys, but not when to press them, in {path}")
    if conf["file_after"] and not conf["disk"]:
        sys.exit(f"boot-test: file_after, but no hard disk, in {path}")
    if conf["virtio_after"] and not conf["virtio_file"]:
        sys.exit(f"boot-test: virtio_after, but no virtio disk, in {path}")
    if conf["floppy_file"] and not conf["floppy"]:
        sys.exit(f"boot-test: files, but no floppy for them, in {path}")
    if (conf["file"] or conf["cd_file"]) and not conf["disk"]:
        sys.exit(f"boot-test: files, but no disk for them, in {path}")
    return conf


def write_table(f, table, entries):
    """Write a partition table: each entry is its type, where it starts and its size."""
    f.seek(table * 512 + 446)
    for kind, start, size in entries:
        # (not bootable. The cylinders, heads and sectors aren't used)
        f.write(struct.pack("<B3sB3sII", 0, b"", kind, b"", start, size))
    f.seek(table * 512 + 510)
    f.write(b"\x55\xaa")


def format_fat(disk, start, size, cluster, label=None):
    """Make a FAT12 file system in part of the disk. Returns what mtools calls it."""
    where = f"{disk}@@{start * 512}"
    subprocess.run(["mformat", "-i", where, "-H", str(start), "-T", str(size), "-h", "16",
                    "-s", "63", "-c", str(cluster)] + (["-v", label] if label else []) + ["::"],
                   check=True)
    return where


def make_fat(disk, mib, files, logical):
    """Give the disk one partition, with these files on it. If there are logical files, it's half
    of the disk, and the rest is an extended partition: each of those has 1 MiB of that."""
    start, each = 63, 2048
    end = mib * 2048
    entries = [(1, start, end - start)]
    with open(disk, "r+b") as f:
        if logical:
            half = end // 2
            entries = [(1, start, half - start), (5, half, end - half)]
            for i in range(len(logical)):
                table = [(1, start, each - start)]
                if i + 1 < len(logical):
                    table.append((5, (i + 1) * each, each))
                write_table(f, half + i * each, table)
        write_table(f, 0, entries)
    add_files(format_fat(disk, start, entries[0][2], 8, "HARD"), files)
    for i, file in enumerate(logical):
        add_files(format_fat(disk, half + i * each + start, each - start, 1), [file])


def format_fat32(disk, label):
    """Make the whole disk a FAT32 file system."""
    subprocess.run(["mkfs.fat", "-F", "32", "-s", "1", "-n", label, disk], check=True,
                   stdout=subprocess.DEVNULL)
    return disk


def mke2fs(disk, root, *options, size=()):
    """Make an ext2 file system with what's in root. It's all the system's, not whoever's this is on Linux:
    users' numbers aren't the same there."""
    subprocess.run(["mke2fs", "-q", "-F", "-t", "ext2", *options, "-d", root, disk, *size],
                   check=True, stderr=subprocess.DEVNULL)
    names = [os.path.relpath(os.path.join(top, name), root)
             for top, dirs, files in os.walk(root) for name in dirs + files]
    said = subprocess.run(["debugfs", "-w", "-f", "-", disk], check=True, capture_output=True, text=True, input="".join(
        f'set_inode_field "/{name}" {field} 0\n' for name in names for field in ("uid", "gid")))
    wrong = [line for line in said.stderr.split("\n") if line and not line.startswith("debugfs ")]
    if wrong:
        raise SystemExit(f"{disk}: debugfs said {wrong[0]}")


def make_ext2(disk, files):
    """Make the whole disk an ext2 file system, with these files."""
    with tempfile.TemporaryDirectory() as root:
        for file in files:
            name, text = split_file(file)
            path = os.path.join(root, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if text.startswith("-> "):
                os.symlink(text[3:], path)
                continue
            with open(path, "w", encoding="utf-8") as f:
                f.write(text + "\n")
        mke2fs(disk, root, "-L", "VIRTIO")


def split_file(file):
    """A file's name (which can be in quotes), and its text."""
    if file.startswith('"'):
        name, _, text = file[1:].partition('" ')
    else:
        name, _, text = file.partition(" ")
    return name, text


def add_files(where, files):
    for file in files:
        name, text = split_file(file)
        subprocess.run(["mcopy", "-i", where, "-", "::" + name], input=text.encode() + b"\n",
                       check=True)


def check_disk(disk, files, which, ext2=False):
    """What's wrong with a disk (without partitions) that should have these files. It has FAT, or
    ext2."""
    wrong = []
    fsck = subprocess.run(["e2fsck", "-fn", disk] if ext2 else ["fsck.fat", "-n", disk],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, check=False,
                          universal_newlines=True)
    if fsck.returncode != 0:
        wrong.append(f"fsck found something wrong with the {which} disk: " + " ".join(fsck.stdout.split()))
    for entry in files:
        name, text = split_file(entry)
        read = ["debugfs", "-R", f'cat "{name}"', disk] if ext2 else ["mtype", "-i", disk, "::" + name]
        got = subprocess.run(read, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, check=False).stdout.decode("latin-1")
        got = " ".join(got.split("\n")).strip()
        if ext2 and text.startswith("-> "):
            got = subprocess.run(["debugfs", "-R", f'stat "{name}"', disk], stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, check=False).stdout.decode("latin-1")
            link = re.search('Fast link dest: "(.*)"', got)
            got = "-> " + link.group(1) if link else "no link"
        if got != text:
            wrong.append(f"{name} on the {which} disk has '{got}', not '{text}'")
    return wrong


def check_partition(disk, files, work):
    """The same, for a disk's first partition."""
    copy = os.path.join(work, "partition.img")
    with open(disk, "rb") as f:
        f.seek(446 + 8)
        start, size = struct.unpack("<II", f.read(8))
        f.seek(start * 512)
        with open(copy, "wb") as to:
            to.write(f.read(size * 512))
    return check_disk(copy, files, "hard")


def copy_from_cd(image, disk, files, work):
    """Put files that are on the CD on the disk's partition too, in directories."""
    where = f"{disk}@@{63 * 512}"
    for i, file in enumerate(files):
        name, _, source = file.partition(" ")
        copy = os.path.join(work, f"cd-file-{i}")
        if os.path.exists(copy):  # (from another time, when the CD could have had a different one)
            os.unlink(copy)
        subprocess.run(["osirrox", "-indev", image, "-extract", source, copy], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        directory = os.path.dirname(name)
        if directory:
            subprocess.run(["mmd", "-D", "s", "-i", where, "::" + directory], check=False)
        subprocess.run(["mcopy", "-i", where, copy, "::" + name], check=True)


def monitor(sock_path, *commands):
    """Give qemu these commands, one at a time."""
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.connect(sock_path)
    s.settimeout(2)
    try:
        s.recv(4096)
    except socket.timeout:
        pass
    for command in commands:
        s.sendall(command.encode() + b"\n")
        time.sleep(0.2)
    time.sleep(0.3)
    s.close()


def vga_text(path):
    """Turn a dump of the 80x25 VGA text buffer into lines of text."""
    try:
        with open(path, "rb") as f:
            data = f.read()
    except FileNotFoundError:
        return ""
    chars = data[0::2]
    lines = []
    for row in range(25):
        line = chars[row * 80:(row + 1) * 80]
        text = "".join(chr(c) if 32 <= c < 127 else " " for c in line)
        lines.append(text.rstrip())
    return "\n".join(lines).rstrip() + "\n"


def read_text(path):
    try:
        with open(path, "rb") as f:
            return f.read().decode("latin-1")
    except FileNotFoundError:
        return ""


def in_pieces(everything, text, most=5, least=3, short=1):
    """Does everything start with some of text, with the rest of it after that, in order ?

    In at most so many pieces, and each has at least so many characters, but for one that can be short. (Often that's its first
    letter.)"""
    ends = {(0, 0): 0}  # how much of it has been found, and in how many short pieces: the first place that it could end
    for _ in range(most):
        further = {}
        for (done, shorts), end in ends.items():
            for upto in range(done + 1, len(text) + 1):
                at = everything.find(text[done:upto], end)
                if at == -1 or (done == 0 and at != 0):
                    break
                now = (upto, shorts + (upto - done < least))
                if now[1] <= short:
                    further[now] = min(at + upto - done, further.get(now, len(everything)))
        if any(done == len(text) for done, _ in further):
            return True
        ends = further
    return False


def says(everything, text, others=120, near=600):
    """Is text there, even if what other processors printed is in the middle?

    Either it's in a few pieces that are near each other (a processor can stop
    for a while in the middle of printing), or in any number of them with at
    most so many other characters (two were printing at the same time)."""
    if text in everything:
        return True
    for m in re.finditer(re.escape(text[0]), everything):
        if in_pieces(everything[m.start():m.start() + len(text) + near], text):
            return True
    start = everything.find(text[0])
    while start != -1:
        end = start
        for c in text[1:]:
            end = everything.find(c, end + 1)
            if end == -1:
                return False
        if end - start < len(text) + others:
            return True
        start = everything.find(text[0], start + 1)
    return False


def missing(conf, everything):
    """What should be in the output, but isn't."""
    lacks = []
    if not re.search(conf["marker"], everything):
        lacks.append(f"marker /{conf['marker']}/ not found")
    for text in conf["says"]:
        if not says(everything, text):
            lacks.append(f"'{text}' not found")
    return lacks


def check(conf, out, problems):
    """Print the output and the verdict on it. Returns the exit status."""
    for name, text in out.items():
        print(f"----- {name} -----")
        print(text.rstrip())
    print("-----")

    everything = "\n".join(out.values())
    problems += missing(conf, everything)
    for text in conf["screen"]:
        if text not in out.get("vga", ""):
            problems.append(f"'{text}' isn't on the screen")
    for pattern in conf["fail"]:
        if re.search(pattern, everything):
            problems.append(f"failure pattern /{pattern}/ found")
    for problem in problems:
        print(f"boot-test: FAIL: {problem}")
    if not problems:
        print(f"boot-test: PASS (marker /{conf['marker']}/)")
    return 1 if problems else 0


def run_linux(conf, programs, work):
    out, problems = {}, []
    for program in programs:
        name = os.path.basename(program)
        log = os.path.join(work, name + ".log")
        with open(log, "wb") as f:
            try:
                status = subprocess.run([program], stdin=subprocess.DEVNULL, stdout=f,
                                        stderr=subprocess.STDOUT, check=False,
                                        timeout=conf["seconds"]).returncode
                if status != 0:
                    problems.append(f"{name} ended with status {status}")
            except subprocess.TimeoutExpired:
                problems.append(f"{name} didn't end in {conf['seconds']} seconds")
        out[name] = read_text(log)
    return check(conf, out, problems)


def udp_echo(port):
    """Answer UDP packets, until the test ends."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", port))

    def answer():
        while True:
            data, sender = sock.recvfrom(65536)
            sock.sendto(b"heard " + data, sender)

    threading.Thread(target=answer, daemon=True).start()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("image", nargs="+", help="the CD image, or programs with --linux")
    ap.add_argument("--linux", action="store_true", help="run programs, not a CD image")
    ap.add_argument("--config", default="config/boot-test.conf")
    ap.add_argument("--memory", type=int, default=128, help="the machine's memory, in MB")
    ap.add_argument("--machine", help="which qemu to use, instead of what the config says")
    ap.add_argument("--keep", help="directory to keep the logs in")
    args = ap.parse_args()

    conf = read_config(args.config)
    if args.machine:
        conf["machine"] = args.machine
    work = args.keep or tempfile.mkdtemp(prefix="boot-test.")
    os.makedirs(work, exist_ok=True)
    if args.linux:
        return run_linux(conf, args.image, work)
    if len(args.image) != 1:
        ap.error("only one CD image can be booted")
    serial = os.path.join(work, "serial.log")
    debugcon = os.path.join(work, "debugcon.log")
    vga = os.path.join(work, "vga.bin")
    mon = os.path.join(work, "monitor.sock")
    # A kept directory still holds the last run's logs, which would match the
    # marker before qemu truncates them
    for path in (serial, debugcon, vga):
        if os.path.exists(path):
            os.unlink(path)

    extra = list(conf["qemu"])
    if conf["disk"]:
        disk = os.path.join(work, "disk.img")
        with open(disk, "wb") as f:
            f.truncate(conf["disk"] * 1024 * 1024)
        if conf["file"] or conf["cd_file"]:
            make_fat(disk, conf["disk"], conf["file"], conf["logical_file"])
            copy_from_cd(args.image[0], disk, conf["cd_file"], work)
        extra += ["-drive", f"file={disk},format=raw,if=ide,index=0,media=disk"]
    virtio = os.path.join(work, "virtio.img")
    if conf["virtio_file"]:
        with open(virtio, "wb") as f:
            f.truncate((conf["virtio_fat32"] or conf["virtio_ext2"] or 4) * 1024 * 1024)
        if conf["virtio_ext2"]:
            make_ext2(virtio, conf["virtio_file"])
        elif conf["virtio_fat32"]:
            add_files(format_fat32(virtio, "VIRTIO"), conf["virtio_file"])
        else:
            add_files(format_fat(virtio, 0, 4 * 2048, 4, "VIRTIO"), conf["virtio_file"])
        extra += ["-drive", f"file={virtio},format=raw,if=none,id=virtio",
                  "-device", "virtio-blk-pci,drive=virtio"]
    if conf["floppy"]:
        floppy = os.path.join(work, "floppy.img")
        with open(floppy, "wb") as f:
            f.truncate(conf["floppy"] * 1024)
        if conf["floppy_file"]:
            subprocess.run(["mformat", "-i", floppy, "-f", str(conf["floppy"]), "-v", "FLOPPY",
                            "::"], check=True)
            add_files(floppy, conf["floppy_file"])
        extra += ["-drive", f"file={floppy},format=raw,if=floppy,index=0"]

    if conf["udp_echo"]:
        udp_echo(conf["udp_echo"])

    # (without KVM: each byte of what's printed takes long with that, so programs' lines get mixed)
    qemu = subprocess.Popen([
        "qemu-system-" + conf["machine"], "-accel", "tcg",
        "-m", str(args.memory),
        "-cdrom", args.image[0],
        "-boot", "d",
        "-display", "none",
        "-serial", "file:" + serial,
        "-debugcon", "file:" + debugcon,
        "-global", "isa-debugcon.iobase=0xe9",
        "-monitor", "unix:" + mon + ",server,nowait",
        "-no-reboot",
        "-smbios", "type=1,version=bfos-all",  # (every program: see helpers/programs.lua)
    ] + extra)

    reset, problems = False, []
    deadline = time.time() + conf["seconds"]
    seen = False
    waiting, pressed = list(conf["keys"]), 0  # (how much it had said when keys were last pressed)
    while time.time() < deadline:
        if qemu.poll() is not None:
            reset = True
            break
        if waiting:
            text, keys = waiting[0]
            said = read_text(debugcon)
            if all(says(said[pressed:], r) for r in (conf["ready"] if text is None else [text])):
                waiting.pop(0)
                pressed = len(said)
                monitor(mon, *("sendkey " + key for key in keys))
        if not waiting and not seen and not missing(conf, read_text(serial) + "\n" + read_text(debugcon)):
            seen = True
            deadline = min(deadline, time.time() + conf["settle"])
        time.sleep(0.2)

    if waiting:
        problems.append("it wasn't ready for keys" if waiting[0][0] is None else
                        f"it never said '{waiting[0][0]}', so no keys were pressed after that")
    if not reset:
        # (without quotes, a path that starts with a / is taken as dividing the size)
        monitor(mon, f'pmemsave 0xb8000 4000 "{vga}"')
        monitor(mon, "quit")
        try:
            qemu.wait(timeout=10)
        except subprocess.TimeoutExpired:
            qemu.kill()
            qemu.wait()

    out = {"serial": read_text(serial), "debugcon": read_text(debugcon)}
    out["vga"] = vga_text(vga)

    if reset:
        problems.append("qemu exited early (reset or triple fault)")
    else:
        if conf["virtio_file"]:
            problems += check_disk(virtio, conf["virtio_after"], "virtio", conf["virtio_ext2"] > 0)
        if conf["file"] or conf["cd_file"]:
            problems += check_partition(os.path.join(work, "disk.img"), conf["file_after"], work)
    return check(conf, out, problems)


if __name__ == "__main__":
    sys.exit(main())
