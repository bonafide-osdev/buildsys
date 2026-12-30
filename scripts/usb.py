#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
"""Use USB devices, and plug them in and unplug them. Then look at the disks from Linux.

usb.py IMAGE [--keep DIR] [--machine i386] [--memory MB] [--processors N]

It says what it's checking as it does it. What the machine said is in DIR/usb.
"""
import argparse
import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("sata", os.path.join(HERE, "sata.py"))
sata = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sata)
two = sata.two

BIG = 24  # MiB
FAT_BIG = 4
CONTROLLER = "xhci"


def make_disks(work):
    """One for the controller, one for a hub, and one that's plugged in later."""
    disks = {name: os.path.join(work, name + ".img") for name in ("fast", "hubfat", "later")}
    for path in disks.values():
        with open(path, "wb") as f:
            f.truncate(80 << 20)
    for name in ("fast", "later"):
        subprocess.run(["mke2fs", "-q", "-F", "-t", "ext2", "-L", name.upper(), disks[name]], check=True)
    two.boot_test.format_fat32(disks["hubfat"], "HUBFAT")
    return disks


def options(disks):
    """qemu's, for a controller with all of those. Port 2 has a hub, with another in its port 3."""
    bus = f"bus={CONTROLLER}.0"
    extra = ["-device", f"qemu-xhci,id={CONTROLLER}"]
    for name, path in disks.items():
        extra += ["-drive", f"file={path},format=raw,if=none,id={name}"]
    for device in ("usb-storage,drive=fast,id=sfast,port=1", "usb-hub,id=hub,port=2", "usb-hub,id=hub2,port=2.3",
                   "usb-storage,drive=hubfat,id=shubfat,port=2.3.1", "usb-kbd,id=kbd,port=2.1", "usb-mouse,id=mouse,port=2.2"):
        extra += ["-device", f"{device},{bus}"]
    return extra


def monitor(m, command):
    """Tell qemu to do something."""
    two.boot_test.monitor(m.monitor, command)


def plug(m, device):
    """Plug something in."""
    monitor(m, f"device_add {device},bus={CONTROLLER}.0")


def echo(m, text):
    """Is what's typed there ? (What's typed until a keyboard's ready is lost)"""
    end = time.time() + 20
    while f"\n{text}" not in m.screen():
        if time.time() > end:
            raise two.Failed(f"couldn't type '{text}'")
        m.type(f"echo {text}")
        time.sleep(0.5)


def check(m):
    """Do all of it."""
    m.ready(90)
    end = time.time() + 30
    while len(re.findall("EXT2: found|FAT: it's FAT32|ISO9660: found", m.said())) < 3 and time.time() < end:
        time.sleep(1)
    print("usb: does a keyboard that's behind a hub work ?")
    m.crash()  # (qemu's keys go to that one)
    echo(m, "AbC_:/9 usb")

    m.type("cd /bfos/progs")
    for disk, big in (("fast", BIG), ("hubfat", FAT_BIG)):
        print(f"usb: can a file be written on /{disk} ?")
        sata.run(m, f"./bigfile.bin write {big} /{disk}/new", f"wrote /{disk}/new")
        sata.run(m, f"./bigfile.bin check {big} /{disk}/new", f"right: /{disk}/new")
    for driver, times, wait in (("usb-storage", 6, 150), ("xhci", 3, 700)):
        print(f"usb: can one be written while {driver} is restarted ?")
        m.type(f"./restarts.bin {driver} {times} {wait} ./bigfile.bin write {BIG} /fast/{driver}")
        m.wait_screen(f"wrote /fast/{driver}", 120)
        m.wait_screen("restarts:", 60)
        time.sleep(3)  # (until the keyboard's back)
        sata.run(m, f"./bigfile.bin check {BIG} /fast/{driver}", f"right: /fast/{driver}")
        m.type("delete /fast/" + driver if driver == "usb-storage" else "echo")

    print("usb: does the mouse move ?")
    monitor(m, "mouse_move 20 30")
    monitor(m, "mouse_button 1")
    m.wait(r"CONSOLE: mouse \d+, button 1 at 20, 30", 20)
    monitor(m, "mouse_button 0")

    print("usb: can the keyboard be unplugged, and plugged in again ?")
    monitor(m, "device_del kbd")
    time.sleep(2)
    m.press("ctrl-1")  # (qemu's keys go to the PS/2 one now, which hasn't had a screen yet)
    echo(m, "with the other one")
    plug(m, "usb-kbd,id=kbd2,port=2.1")
    time.sleep(3)
    echo(m, "it is back")

    print("usb: and disks ?")
    plug(m, "usb-storage,drive=later,id=slater,port=3")
    sata.retry(m, "mounts", ":later:", 20)
    sata.run(m, f"./bigfile.bin write {FAT_BIG} /later/new", "wrote /later/new")
    m.type("sync")
    time.sleep(2)
    monitor(m, "device_del slater")
    time.sleep(1)
    sata.retry(m, "ls /later", "There isn't a /later", 20)
    monitor(m, "drive_add 0 file=" + os.path.join(os.path.dirname(m.work), "later.img") + ",format=raw,if=none,id=again")
    plug(m, "usb-storage,drive=again,id=sagain,port=3")
    sata.run(m, "echo", "$", 5)
    sata.retry(m, f"./bigfile.bin check {FAT_BIG} /later/new", "right: /later/new", 20)

    print("usb: is all that's behind a hub gone with it ?")
    monitor(m, "device_del hub")
    time.sleep(2)
    sata.retry(m, "ls /hubfat", "There isn't a /hubfat", 20)
    sata.run(m, f"./bigfile.bin check {BIG} /fast/xhci", "right: /fast/xhci")
    m.type("sync")
    time.sleep(3)
    if len(set(re.findall(r"PCI: \S+ has an interrupt of its own \(\d+\)", m.said()))) != 1:
        raise two.Failed("the controller doesn't have an interrupt of its own")
    m.never(two.BAD)


def check_disks(disks):
    """Does Linux think that they're right too ? Returns what isn't."""
    wrong = []
    right = os.path.join(os.path.dirname(disks["fast"]), "right")
    for name, file, big in (("fast", "new", BIG), ("fast", "xhci", BIG), ("later", "new", FAT_BIG)):
        sata.make_file(right, big)
        with open(right, "rb") as f:
            if sata.debugfs(disks[name], "cat " + file) != f.read():
                wrong.append(f"{file} on {name}")
    for name in ("fast", "later"):
        if subprocess.run(["e2fsck", "-fn", disks[name]], check=False).returncode != 0:
            wrong.append(f"e2fsck doesn't like {name}")
    return wrong


def main():
    """Run the checks."""
    ap = argparse.ArgumentParser()
    ap.add_argument("image", help="the CD image")
    ap.add_argument("--keep", help="directory to keep the logs and disks in")
    ap.add_argument("--machine", default="i386", help="which qemu to use")
    ap.add_argument("--memory", type=int, default=128, help="the machine's memory, in MB")
    ap.add_argument("--processors", type=int, default=1, help="how many it has")
    args = ap.parse_args()
    work = os.path.abspath(args.keep or tempfile.mkdtemp(prefix="usb."))
    os.makedirs(work, exist_ok=True)
    disks = make_disks(work)
    m = two.Machine(args, work, "usb", "52:54:00:12:34:56", "user", options(disks) + ["-smp", str(args.processors)], "usb")
    wrong = []
    try:
        check(m)
    except two.Failed as e:
        wrong.append(str(e))
        print(m.screen())
        print("\n".join(line for line in m.said().split("\n") if re.search("XHCI|USB-|DevMgr:|VFS:|EXT2", line))[-5000:])
    finally:
        m.qemu.kill()
        m.qemu.wait()
    wrong = wrong or check_disks(disks)
    for what in wrong:
        print(f"usb: FAIL: {what}")
    print("usb: FAIL" if wrong else "usb: PASS")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
