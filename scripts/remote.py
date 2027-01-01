#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026-2027 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
"""Boot a CD on two machines in a graphics mode, and use the windows of one on the other.

remote.py IMAGE FONT [--keep DIR] [--machine i386] [--memory MB] [--processors N] [--cpu NAME]

FONT is libdraw's font/spleen-8x16.bdf. DIR/desk and DIR/laptop have what the machines said, and pictures of their screens.
(remote's own test, in its test directory, has what someone between them could try)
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
spec = importlib.util.spec_from_file_location("session", os.path.join(HERE, "session.py"))
session = importlib.util.module_from_spec(spec)
spec.loader.exec_module(session)
graphics, two = session.graphics, session.two

RED = (144, 32, 32)
NUMBER = r"\n\s+(\d\d\d \d\d\d)\n"
RANDOM = 130  # (seconds: how long it can take to have enough random numbers, without rdrand)


class Listening(two.Network):
    """The network, with someone who looks for some things in all that's sent with TCP."""

    def __init__(self, secrets):
        self.secrets = secrets
        self.heard = {}  # (what's been said to and from each, but not all of it: the end, as something can be in two packets)
        self.bytes = 0
        self.found = None
        super().__init__()

    def packet(self, came_from, packet):
        ip = packet[4 + 14:]
        if packet[4 + 12:4 + 14] == b"\x08\x00" and ip[9] == 6:
            tcp = ip[(ip[0] & 15) * 4:]
            data = tcp[(tcp[12] >> 4) * 4:]
            whole = self.heard.get(ip[12:20] + tcp[:4], b"") + data
            self.bytes += len(data)
            for secret in self.secrets:
                if secret in whole:
                    self.found = secret
            self.heard[ip[12:20] + tcp[:4]] = whole[-64:]
        super().packet(came_from, packet)


class Desk(session.Screen):
    """One machine's screen."""

    test = "remote"


def make_disk(work, name):
    """One with a home."""
    disk = os.path.join(work, name + ".img")
    with tempfile.TemporaryDirectory() as root:
        os.makedirs(os.path.join(root, "home", "tester"))
        with open(disk, "wb") as f:
            f.truncate(8 << 20)
        two.boot_test.mke2fs(disk, root, "-L", "hard")
        subprocess.run(["debugfs", "-w", "-R", "set_inode_field /home/tester uid 1", disk], check=True, capture_output=True)
    return disk


def console(m):
    """Look at crash's console."""
    m.press("f1", "ctrl-1")
    m.wait_screen("$", 15)


def windows(m):
    """Look at the windows."""
    m.press("f1", "f4")


def pair(desk, laptop, address):
    """They get to know each other."""
    print("remote: can they get to know each other ?")
    desk.type("remote pair laptop")
    desk.wait_screen("Waiting for the other one", 20)
    laptop.type(f"remote pair desk {address}")
    numbers = [m.wait_shown(NUMBER, 30) for m in (desk, laptop)]
    if numbers[0] != numbers[1]:
        raise two.Failed(f"their numbers are {numbers}")
    laptop.type("yes")
    laptop.wait_screen("Waiting for the other one to say yes", 15)
    if "knows 'desk'" in laptop.screen():
        raise two.Failed("only one has said yes")
    desk.type("yes")
    desk.wait_screen("knows 'laptop' now", 15)
    laptop.wait_screen("knows 'desk' now", 15)


def refuse(desk, laptop, address):
    """One of them says no."""
    print("remote: and not, if one of them says no ?")
    desk.type("remote pair other")
    desk.wait_screen("Waiting for the other one", RANDOM)
    laptop.type(f"remote pair other {address}")
    for m in (desk, laptop):
        m.wait_shown(NUMBER, RANDOM)
    desk.type("yes")
    laptop.type("no")
    desk.wait_screen("the other one didn't say yes", 15)
    laptop.wait_screen("you didn't say yes", 15)
    for m in (desk, laptop):
        m.type("remote list")
        m.wait_screen("0 known, and it's off", 15)


def check_windows(network, desk, laptop, font):
    """One's windows are on the other."""
    red = session.Window(font, "red", RED, (48, 64), (200, 150))
    laptop.type("remote show desk")
    laptop.wait_screen("can't connect to it", 30)
    desk.type("remote on")
    desk.wait_screen("It's on, and will be", 15)
    laptop.wait_screen("showing the windows of 'desk'", 30)
    session.run(desk, red.name, red.colour, red.width, red.height)
    windows(laptop)
    s = Desk(laptop)
    s.x, s.y = s.width // 2, s.height // 2
    s.windows.append(red)
    s.look("is the desk's window on the laptop ?")
    laptop.press("h", "shift-i", "spc")
    red.typed = "hI "
    s.look("can it be typed in, there ?")
    s.drag((red.x + red.width + 1, red.y + red.height + 1), (40, 30))
    red.width += 40
    red.height += 30
    s.look("and have another size ?")
    windows(desk)
    d = Desk(desk)
    d.x, d.y = d.width // 2, d.height // 2
    d.windows.append(red)
    desk.press("d")
    red.typed += "d"
    d.look("is it the same on the desk ?")
    if network.found is not None or network.bytes < red.width * red.height * 4:
        raise two.Failed(f"{network.found} was in the {network.bytes} bytes that were sent")
    print("remote: does it stop if there's no network ?")
    network.cut = True
    console(laptop)
    laptop.wait_screen("'desk' has gone", 40)
    network.cut = False
    end = time.time() + 60
    while laptop.screen().count("showing the windows of 'desk'") != 2:
        if time.time() > end:
            raise two.Failed("it didn't connect again:\n" + laptop.screen())
        time.sleep(1)
    windows(laptop)
    s.look("and come back when there is ?")
    print("remote: is one that's forgotten shut out ?")
    console(desk)
    desk.type("remote forget laptop")
    desk.wait_screen("doesn't know 'laptop' any more", 15)
    s.windows.remove(red)
    s.look("does it lose the window ?")
    console(laptop)
    laptop.wait_screen("it doesn't let this one in", 30)
    laptop.press("ctrl-c")
    time.sleep(1)
    laptop.type("remote list")
    laptop.wait_screen("1 known, and it's off", 15)
    desk.type("remote off")
    desk.wait_screen("It's off", 15)
    desk.type("remote list")
    desk.wait_screen("0 known, and it's off", 15)


def check_disk(disk):
    """Is the key only its owner's ?"""
    for name, mode in ((".remote", 0o700), (".remote/key", 0o600), (".remote/known", 0o600)):
        said = subprocess.run(["debugfs", "-R", f"stat /home/tester/{name}", disk], check=True, capture_output=True, text=True).stdout
        found = re.search(r"Mode:\s*(\d+)", said), re.search(r"User:\s*(\d+)", said)
        if None in found or (int(found[0][1], 8), found[1][1]) != (mode, "1"):
            raise two.Failed(f"{name} isn't private: {said}")


def main():
    """Run the checks."""
    ap = argparse.ArgumentParser()
    ap.add_argument("image", help="the CD image")
    ap.add_argument("font", help="the font that it draws with")
    ap.add_argument("--keep", help="directory to keep the logs in")
    ap.add_argument("--machine", default="i386", help="which qemu to use")
    ap.add_argument("--memory", type=int, default=128, help="each machine's memory, in MB")
    ap.add_argument("--processors", type=int, default=1, help="how many each has")
    ap.add_argument("--cpu", default="max", help="which processor qemu pretends to have (core2duo has no random numbers of its own)")
    args = ap.parse_args()
    work = os.path.abspath(args.keep or tempfile.mkdtemp(prefix="remote."))
    os.makedirs(work, exist_ok=True)
    font = graphics.read_font(args.font)
    # (the window's colour, as pixels, and what a session says first)
    network = Listening([bytes((*RED[::-1], 0)) * 8, b"BFOS"])
    machines, disks = [], []
    try:
        for number, name in enumerate(("desk", "laptop")):
            disks.append(make_disk(work, name))
            machines.append(graphics.Graphics(
                font, args, work, name, f"52:54:00:12:34:5{number}", f"socket,connect=127.0.0.1:{network.port}",
                ("-smp", str(args.processors), "-cpu", args.cpu, "-drive", f"file={disks[-1]},format=raw,if=ide,index=0"),
                programs="graphics"))
        ips = two.addresses(machines)
        for m in machines:
            m.crash()
        refuse(*machines, ips[0])
        pair(*machines, ips[0])
        check_windows(network, *machines, font)
        for m in machines:
            m.type("sync")
            m.type("showargs synced")
            m.wait_screen("[synced]", 20)
            m.never(two.BAD)
    except two.Failed as e:
        print(f"remote: FAIL: {e} (see {work})")
        for m in machines:
            if m.qemu.poll() is None:
                m.press("f1", "ctrl-1")
                time.sleep(5)
                print(f"{m.name}'s console:\n{m.screen()}")
        return 1
    finally:
        for m in machines:
            m.qemu.kill()
            m.qemu.wait()
    try:
        for disk in disks:
            check_disk(disk)
    except two.Failed as e:
        print(f"remote: FAIL: {e}")
        return 1
    print("remote: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
