#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
"""Restart drivers while they're being used. What uses them shouldn't notice.

drivers.py IMAGE [--keep DIR] [--machine i386] [--memory MB] [--processors N] [--card e1000]

It says what it's checking as it does it, and looks at the disks from Linux at the end. What the
machine said is in DIR/drivers.
"""
import argparse
import hashlib
import http.server
import importlib.util
import os
import re
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("sata", os.path.join(HERE, "sata.py"))
sata = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sata)
two = sata.two

PAGE = 12  # MiB: what comes from the network
# Which disk each driver has, how many MiB are written to it (IDE's is slow, and NVMe's is made to be), and how
# often the driver's restarted
DISKS = {"virtio-blk": ("virt", 24, 100), "ahci": ("sata", 24, 100), "nvme": ("nvme", 12, 100), "ide": ("ide", 3, 500)}
CARDS = {"e1000": "e1000", "e1000e": "e1000", "rtl8139": "rtl8139", "virtio-net-pci": "virtio-net"}
# What only the driver that always crashes should say
CRASHER = r"PF @ 0x0 \{[^\n]*\n(?:(?!PF @|has crashed)[^\n]*\n){0,60}?[^\n]*'Crasher' has crashed"


class Slow(http.server.BaseHTTPRequestHandler):
    """A page that takes a few seconds to send, so that its card can be restarted before it ends."""
    page = b""

    def do_GET(self):  # pylint: disable=invalid-name
        """Send it."""
        self.send_response(200)
        self.end_headers()
        for at in range(0, len(self.page), 1 << 16):
            self.wfile.write(self.page[at:at + (1 << 16)])
            time.sleep(0.03)

    def log_message(self, *args):  # pylint: disable=arguments-differ
        """(It would print each one)"""


def make_disks(work):
    """An empty one for each driver. Returns where each is, and qemu's options for them."""
    disks = {}
    for name, _, _ in DISKS.values():
        disks[name] = os.path.join(work, name + ".img")
        with open(disks[name], "wb") as f:
            f.truncate(80 << 20)
        subprocess.run(["mke2fs", "-q", "-F", "-t", "ext2", "-L", name.upper(), disks[name]], check=True)
    # (With a slow disk there are requests that haven't finished when its driver ends. They can still finish until
    # the next one resets it, so nothing else can have the memory that they're for)
    slow = "throttling.iops-total=300"
    return disks, [
        "-drive", f"file={disks['virt']},format=raw,if=virtio",
        "-drive", f"file={disks['nvme']},format=raw,if=none,id=n,{slow}", "-device", "nvme,drive=n,serial=bfos",
        "-device", "ich9-ahci,id=sata", "-drive", f"file={disks['sata']},format=raw,if=none,id=s",
        "-device", "ide-hd,drive=s,bus=sata.0", "-drive", f"file={disks['ide']},format=raw,if=ide,index=0"]


def own_interrupts(m, count):
    """That many devices have interrupts that aren't shared, and always had the same ones."""
    print("drivers: do the devices that can have interrupts of their own ?")
    has = set(re.findall(r"PCI: (\S+) has an interrupt of its own \((\d+)\)", m.said()))
    if len(has) != count or len({where for where, _ in has}) != count or len({n for _, n in has}) != count:
        raise two.Failed(f"{count} devices should have their own interrupts, but it's {sorted(has)}")


def check(m, card, port, own):
    """Do all of it."""
    m.ready(90)
    end = time.time() + 30
    while len(re.findall("EXT2: found|ISO9660: found", m.said())) < len(DISKS) + 1 and time.time() < end:
        time.sleep(1)
    m.crash()

    print("drivers: is one that always crashes given up on ?")
    m.type("drivers")
    m.wait_screen("keeps crashing 0 devices, restarted 5 times", 10)

    m.type("cd /bfos/progs")
    for driver, (disk, big, wait) in DISKS.items():
        for what, says, times in (("write", "wrote", 6), ("check", "right:", 20 if driver == "nvme" else 4)):
            print(f"drivers: can a program {what} a file while {driver} is restarted ?")
            m.type(f"./restarts.bin {driver} {times} {wait} ./bigfile.bin {what} {big} /{disk}/new")
            m.wait_screen(f"{says} /{disk}/new", 120)
            m.wait_screen(f"{driver} was restarted {times} times", 60)

    print(f"drivers: does a connection survive {card} ending ?")
    m.type(f"run ./restarts.bin {card} 4 1000")
    sata.run(m, f"fetch 10.0.2.2:{port}/page /virt/page", f"{len(Slow.page)} bytes", 200)
    m.type("drivers")
    m.wait_shown(rf"({card})\.bin +Ethernet +running +1 device, restarted 4 times", 20)

    print("drivers: do the bus, the screen and the keyboard ?")
    m.type("drivers restart pci")
    m.type(f"drivers restart {card}")  # (it has to ask the bus about its device)
    for i, driver in enumerate(("keyboard", "video")):
        m.type(f"drivers restart {driver}")
        end = time.time() + 20
        while f"\nstill {i}" not in m.screen():
            if time.time() > end:
                raise two.Failed(f"{driver} isn't back")
            m.type(f"echo still {i}")  # (what's typed until it's back is lost)
            time.sleep(0.5)
    m.type("ping 10.0.2.2")
    m.wait_screen("4 answered", 20)
    own_interrupts(m, 4 if own else 3)
    m.type("sync")
    time.sleep(3)
    m.never(two.BAD)


def check_disks(disks):
    """Does Linux think that they're right too ? Returns what isn't."""
    wrong = []
    for name, big, _ in DISKS.values():
        disk = disks[name]
        right = os.path.join(os.path.dirname(disk), "right")
        sata.make_file(right, big)
        with open(right, "rb") as f:
            new = f.read()
        if subprocess.run(["e2fsck", "-fn", disk], check=False).returncode != 0:
            wrong.append(f"e2fsck doesn't like {name}")
        if sata.debugfs(disk, "cat new") != new:
            wrong.append(f"new on {name}")
    if sata.debugfs(disks["virt"], "cat page") != Slow.page:
        wrong.append("what came from the network")
    return wrong


def main():
    """Run the checks."""
    ap = argparse.ArgumentParser()
    ap.add_argument("image", help="the CD image")
    ap.add_argument("--keep", help="directory to keep the logs and disks in")
    ap.add_argument("--machine", default="i386", help="which qemu to use")
    ap.add_argument("--memory", type=int, default=128, help="the machine's memory, in MB")
    ap.add_argument("--processors", type=int, default=1, help="how many it has")
    ap.add_argument("--card", default="e1000", choices=CARDS, help="which network card")
    args = ap.parse_args()
    work = os.path.abspath(args.keep or tempfile.mkdtemp(prefix="drivers."))
    os.makedirs(work, exist_ok=True)
    Slow.page = b"".join(hashlib.sha256(b"%d" % i).digest() for i in range((PAGE << 20) // 32))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Slow)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    disks, extra = make_disks(work)
    two.ON_PURPOSE = CRASHER
    m = two.Machine(args, work, "drivers", "52:54:00:12:34:56", "user", extra + ["-smp", str(args.processors)], "drivers",
                    args.card)
    wrong = []
    try:
        check(m, CARDS[args.card], server.server_address[1], args.card in ("virtio-net-pci", "e1000e"))
    except two.Failed as e:
        wrong.append(str(e))
        print(m.screen())
        print("\n".join(line for line in m.said().split("\n") if re.search("DevMgr:|LOADER|VFS:|EXT2|NET:", line))[-5000:])
    finally:
        m.qemu.kill()
        m.qemu.wait()
    wrong = wrong or check_disks(disks)
    for what in wrong:
        print(f"drivers: FAIL: {what}")
    print("drivers: FAIL" if wrong else "drivers: PASS")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
