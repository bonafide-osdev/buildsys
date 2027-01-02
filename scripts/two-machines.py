#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
"""Boot the same CD on two or three machines that have a network to themselves, and check what they do.

two-machines.py IMAGE [--keep DIR] [--machine i386] [--memory MB] [--kernel npm] [--three] [--loss PERCENT]

With --kernel npm, programs on them have connections to each other. --loss is for those: the
network loses that many packets, and as many come twice, and late.
It says what it's checking as it does it. What each machine said is in DIR/a, DIR/b and DIR/c.
"""
import argparse
import importlib.util
import os
import random
import re
import selectors
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("boot_test", os.path.join(HERE, "boot-test.py"))
boot_test = importlib.util.module_from_spec(spec)
spec.loader.exec_module(boot_test)

KEYS = {" ": "spc", "/": "slash", ".": "dot", ":": "shift-semicolon", "-": "minus", "=": "equal",
        "_": "shift-minus", '"': "shift-apostrophe", "+": "shift-equal", "'": "apostrophe", ",": "comma",
        "*": "shift-8"}


class Failed(Exception):
    """Something that should have happened didn't, or the other way around."""


class Kernels:
    """What the kernels say to each other: in the packets that cluster sends (see its cluster.h), which numbers them"""
    FRAMES = {11: "hold", 17: "ask", 18: "pages", 19: "state", 20: "go"}  # (enum net_frame_type in NPM's net/local.h)

    def __init__(self):
        self.streams = {}  # (from and to: the next packet's number, those that came before it, and what's in the stream)

    def heard(self, packet):
        """Which of those does this packet start ? (The packet has its Ethernet, IP and UDP headers)"""
        data = packet[4 + 14 + 20 + 8:]
        if len(data) < 24 or data[:4] != b"BFOD":
            return []
        to, sender, number, _, size = struct.unpack("<5I", data[4:24])
        stream = self.streams.setdefault((packet[4 + 14 + 12:4 + 14 + 20], to, sender), [1, {}, b""])
        if number < stream[0]:
            return []  # (it only says what has come, or it's been sent before)
        stream[1][number] = data[24:24 + size]
        found = []
        while stream[0] in stream[1]:
            before = len(stream[2])
            stream[2] += stream[1].pop(stream[0])
            stream[0] += 1
            found += self.frames(stream, before)
        return found

    def frames(self, stream, before):
        """What started in the last part of this ? (It keeps what's after the last whole one)"""
        found, at, all_of_it = [], 0, stream[2]
        while len(all_of_it) - at >= 8:
            size, kind = struct.unpack("<2I", all_of_it[at:at + 8])
            if before < at + 8:
                found.append(self.FRAMES.get(kind))
            if len(all_of_it) - at < 4 + (size + 3) // 4 * 4:
                break
            at += 4 + (size + 3) // 4 * 4
        stream[2] = all_of_it[at:]
        return found


class Network(threading.Thread):
    """What they're all connected to. (qemu sends each packet with its length before it)"""

    def __init__(self):
        super().__init__(daemon=True)
        self.listener = socket.create_server(("127.0.0.1", 0))
        self.port = self.listener.getsockname()[1]
        self.loss = 0  # (percent)
        self.cut = False  # (then nothing gets anywhere)
        self.counts = {"sent": 0, "lost": 0, "twice": 0, "late": 0}
        self.random = random.Random(7373)
        self.slow = 0  # (how many seconds later TCP's packets get there)
        self.bigs = 0  # (packets of more than 1000 bytes)
        self.kernels = Kernels()
        self.at_packet = None  # (something that the kernels say, how many of those, how many packets after that, and what to do then)
        self.waiting = {}  # what each machine has sent of a packet
        self.late = []  # (when, to, packet)
        self.start()

    def send(self, to, packet):
        """Give a packet to a machine."""
        try:
            to.sendall(packet)
        except OSError:
            self.waiting.pop(to, None)  # (it's been stopped)

    def packet(self, came_from, packet):
        """A machine has sent this, so the others get it. Or not."""
        if len(packet) > 1000:
            self.bigs += 1
        found = self.kernels.heard(packet)
        if self.at_packet:
            what, count, after, do = self.at_packet
            count -= found.count(what)
            if count <= 0 and after == 0:
                self.at_packet = None
                do()
            else:
                self.at_packet = (what, count, after - (count <= 0), do)
        for to in [m for m in self.waiting if m is not came_from]:
            self.counts["sent"] += 1
            luck = self.random.uniform(0, 100)
            if self.slow and not self.cut and packet[4 + 12:4 + 14] == b"\x08\x00" and packet[4 + 14 + 9] == 6:
                self.late.append((time.time() + self.slow, to, packet))
            elif self.cut or luck < self.loss:
                self.counts["lost"] += 1
            elif luck < self.loss * 2:
                self.counts["late"] += 1
                self.late.append((time.time() + self.random.uniform(0.001, 0.3), to, packet))
            else:
                self.send(to, packet)
                if luck < self.loss * 3:
                    self.counts["twice"] += 1
                    self.send(to, packet)

    def receive(self, machine):
        """A machine has sent something. false: it's gone."""
        try:
            got = machine.recv(65536)
        except OSError:
            got = b""
        data = self.waiting.pop(machine, b"") + got
        while len(data) >= 4 and len(data) >= 4 + struct.unpack(">I", data[:4])[0]:
            size = 4 + struct.unpack(">I", data[:4])[0]
            self.packet(machine, data[:size])
            data = data[size:]
        if got:
            self.waiting[machine] = data
        return bool(got)

    def run(self):
        """Pass on what they send."""
        select = selectors.DefaultSelector()
        select.register(self.listener, selectors.EVENT_READ)
        while True:
            for key, _ in select.select(0.005 if self.late else 0.1):
                if key.fileobj is self.listener:
                    machine = self.listener.accept()[0]
                    machine.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                    machine.settimeout(5)  # (one that's stopped doesn't receive anything)
                    self.waiting[machine] = b""
                    select.register(machine, selectors.EVENT_READ)
                elif not self.receive(key.fileobj):
                    select.unregister(key.fileobj)
            now = time.time()
            for late in [entry for entry in self.late if entry[0] <= now]:
                self.late.remove(late)
                self.send(late[1], late[2])


def is_cd(image):
    with open(image, "rb") as f:
        f.seek(0x8000)
        return f.read(6) == b"\x01CD001"


def starts_from(image, write):
    """qemu's options for a CD, or for a hard disk (see harddisk.py) if that's what it is. What's written to one
    is only kept if write says so."""
    if is_cd(image):
        return ["-cdrom", image, "-boot", "d"]
    return ["-drive", f"file={image},format=raw,if=ide,snapshot={'off' if write else 'on'}", "-boot", "c"]


def accelerator():
    """The options for qemu to use KVM, if it can (see build.sh)."""
    return ["-accel", "kvm" if os.access("/dev/kvm", os.R_OK | os.W_OK) else "tcg"]


NOISE = ("OTHER END IS GONE\n", "OTHER END CANT HANDLE THIS\n")


class Log:
    """What a machine says. at is how much of it has been looked at."""

    def __init__(self, of, file):
        self.of, self.file, self.at = of, file, 0

    def said(self):
        """All of it."""
        return boot_test.read_text(self.file).replace("\r", "")

    def skip(self):
        """What's been said already doesn't matter."""
        self.at = len(self.said())

    def wait(self, pattern, seconds):
        """Wait until it says this, after what's been waited for before. Returns the match."""
        end = time.time() + seconds
        while True:
            found = re.compile(pattern).search(self.said(), self.at)
            if found:
                self.at = found.end()
                return found
            if self.of.qemu.poll() is not None:
                raise Failed(f"{self.of.name} has stopped")
            if time.time() > end:
                raise Failed(f"{self.of.name} didn't say '{pattern}' in {seconds} seconds")
            time.sleep(0.2)


class Machine(Log):
    """One of them. mac is its network card's address. extra: more options for
    qemu. programs: which it starts (a set from helpers/programs.lua).
    card: which sort of network card. write: see starts_from. cd: False if extra has what it starts from. kvm: False if the test
    looks for whole lines of the log, as programs' lines get mixed with KVM. The kernels say what they do on the
    serial port too, so kernel has only their lines, which are whole."""

    def __init__(self, args, work, name, mac, network, extra=(), programs="net", card="e1000", write=False, kvm=True, cd=True):
        super().__init__(self, os.path.join(work, name, "debugcon.log"))
        self.name = name
        self.machine = args.machine
        self.work = os.path.join(work, name)
        os.makedirs(self.work, exist_ok=True)
        self.log = self.file
        self.kernel = Log(self, os.path.join(self.work, "kernel.log"))
        self.monitor = os.path.join(self.work, "monitor.sock")
        for log in (self.log, self.kernel.file):
            if os.path.exists(log):
                os.unlink(log)
        self.qemu = subprocess.Popen([
            "qemu-system-" + args.machine, *(accelerator() if kvm else ("-accel", "tcg")),
            "-m", str(args.memory), *(starts_from(args.image, write) if cd else ()),
            "-display", "none", "-serial", "file:" + self.kernel.file, "-debugcon", "file:" + self.log,
            "-global", "isa-debugcon.iobase=0xe9", "-monitor", "unix:" + self.monitor + ",server,nowait",
            "-no-reboot", "-smbios", "type=1,version=bfos-" + programs,
            "-netdev", network + ",id=n", "-device", card + ",netdev=n,mac=" + mac, *extra])

    def said(self):
        """All that it's said, without what the kernels can say in the middle of a program's line."""
        text = super().said()
        for noise in NOISE:
            text = text.replace(noise, "")
        # (if it's only said the start of one, that would move what's after it later)
        for noise in NOISE:
            for length in range(len(noise) - 1, 0, -1):
                if text.endswith(noise[:length]):
                    return text[:-length]
        return text

    def never(self, pattern):
        """It can't have said this at all."""
        for log in (self, self.kernel):
            said = re.sub(ON_PURPOSE, "", log.said())
            if log is self:
                said = said.replace("has crashed", "")  # (the kernel's log has that, and its lines are whole)
            found = re.search(pattern, said)
            if found:
                raise Failed(f"{self.name} said '{found.group(0)}'")

    def press(self, *keys):
        """Press some keys."""
        boot_test.monitor(self.monitor, *("sendkey " + key for key in keys))

    def type(self, text, enter=True):
        """Type a line."""
        self.press(*(KEYS.get(c, "shift-" + c.lower() if c.isupper() else c) for c in text), *(["ret"] if enter else []))

    def ready(self, seconds):
        """Wait until it has started, with a keyboard for the screen. (Either can be first, and with several
        processors what they say about it can be mixed up with something else)"""
        end = time.time() + seconds
        self.wait(".", seconds)  # (so qemu's running)
        while "Hit ctrl-1" not in self.screen():
            if time.time() > end:
                raise Failed(f"{self.name} didn't start in {seconds} seconds")
        while "Login:" not in self.screen():
            if time.time() > end:
                raise Failed(f"{self.name}'s keyboard doesn't work")
            if "Pairing successful" not in self.screen():
                self.press("ctrl-1")

    def join_mouse(self, number=r"\d+"):
        """Press both of the mouse's buttons, so that it's for the same screen as the keyboard. Until then it does nothing."""
        end = time.time() + 20
        while not re.search(rf"CONSOLE: mouse {number} is for screen \d+ now", self.said()):
            if time.time() > end:
                raise Failed(f"{self.name}'s mouse can't be used")
            boot_test.monitor(self.monitor, "mouse_button 3", "mouse_button 0")  # (left is 1, and right is 2)
            time.sleep(0.5)

    def crash(self, user="tester", password="imatester"):
        """Log in, and start crash. (It's ready)"""
        self.type(user)
        self.type(password)
        self.wait_either(f"has said 'yes' about '{user}'", "F2 to start a new program", 20)
        self.press("f2")
        self.type("crash")
        self.wait_either(f"'{user}' is looking at 'crash'", "crash 0.1 started", 20)

    def wait_either(self, pattern, text, seconds):
        """Wait until the log has a pattern, or the screen has some text. (With several processors, two programs' lines can
        be mixed in the log. What's on the screen isn't, but nobody can see that while there's a picture)"""
        end = time.time() + seconds
        while True:
            try:
                return self.wait(pattern, 0.5)
            except Failed:
                if text in self.screen():
                    return None
                if time.time() > end or self.qemu.poll() is not None:
                    raise

    def screen(self):
        """What's on its screen."""
        path = os.path.join(self.work, "vga.bin")
        if os.path.exists(path):
            os.unlink(path)
        boot_test.monitor(self.monitor, f'pmemsave 0xb8000 4000 "{path}"')
        time.sleep(0.5)
        return boot_test.vga_text(path)

    def wait_screen(self, text, seconds):
        """Wait until this is on its screen."""
        end = time.time() + seconds
        while text not in (screen := self.screen()):
            if time.time() > end:
                raise Failed(f"{self.name}'s screen doesn't have '{text}':\n{screen}")
            time.sleep(0.5)

    def wait_shown(self, pattern, seconds):
        """The same, for a pattern. Returns its first group."""
        end = time.time() + seconds
        while not (found := re.search(pattern, screen := self.screen())):
            if time.time() > end:
                raise Failed(f"{self.name}'s screen doesn't have '{pattern}':\n{screen}")
            time.sleep(0.5)
        return found.group(1)


# (endings has showargs do this, to see whether it hears about it)
ON_PURPOSE = r"PF @ 0x0 \{[^}]*\}\s+'showargs' has crashed|'rights' has crashed \(interrupt 0xD\)"
BAD = r"PF @|has crashed|Assertion|(?i:panic)|DIDNT|is damaged|not sure how"


def addresses(machines):
    """They choose addresses, as nothing gives them any: not the same one."""
    for m in machines:
        m.ready(60)
    ips = []
    for m in machines:
        ips.append(m.wait(r"there's no DHCP server, so device 1's address is ([0-9.]+)", 40).group(1))
    # (it could be a later one)
    if any("another computer has device 1's address" in m.said() for m in machines):
        time.sleep(5)
        ips = [re.findall(r"so device 1's address is ([0-9.]+)", m.said())[-1] for m in machines]
    if len(set(ips)) != len(ips):
        raise Failed(f"they're {ips}")
    return ips


def talk(a, b, ips):
    """A program sends a message to one on the other machine, by its address and to everyone."""
    for to in (ips[1], "255.255.255.255"):
        b.type("listen 7007")
        time.sleep(2)
        a.type(f"send {to} 7007 hello-{to[0]}")
        b.wait_screen(f"{ips[0]}:", 10)
        a.wait_screen(f"{ips[1]}:7007 said: hello-{to[0]}", 10)


def fetch(a, b, ips):
    """One gets a big file from the other, which has to be the same."""
    b.type("serve 80 /bfos/boot/libc.so")
    time.sleep(2)
    a.type(f"fetch {ips[1]}/ /mem/fetched")
    sent = b.wait_shown(r"Sent (\d+) bytes to " + ips[0], 60)
    got = a.wait_shown(r"Got (\d+) bytes", 30)
    if sent != got or int(got) < 100000:
        raise Failed(f"{sent} bytes were sent, but {got} got there")


def find(machines):
    """They find each other. Returns what they're called."""
    ids = []
    for m in machines:
        m.at = 0  # (they could have done it already)
        ids.append(m.wait(r"CLUSTER: this is machine (\w+)", 60).group(1))
    for m in machines:
        for other in set(ids) - {ids[machines.index(m)]}:
            m.at = 0
            m.wait(f"CLUSTER: found machine {other} at", 60)
    return ids


def lose(a, b, ids, connected):
    """One that stops for a while is waited for, but not for ever. (connected: so are its programs)"""
    before = len(b.said())
    if connected:
        b.type("run clustertest")
        a.wait(f"CLUSTERTEST: waiting for machine {ids[1]} to go", 30)
    boot_test.monitor(b.monitor, "stop")
    a.wait(f"CLUSTER: machine {ids[1]} is quiet", 15)
    time.sleep(8)
    boot_test.monitor(b.monitor, "cont")
    a.wait(f"CLUSTER: machine {ids[1]} is back", 10)
    a.type("machines")
    a.wait_screen(f"{ids[1]}  here", 10)
    start = time.time()
    boot_test.monitor(b.monitor, "stop")
    a.wait(f"CLUSTER: machine {ids[1]} is quiet", 15)
    a.wait(f"CLUSTER: machine {ids[1]} is dead", 40)
    if not 25 < time.time() - start < 40:
        raise Failed(f"it was dead after {time.time() - start:.0f} seconds, not 30")
    if connected:
        a.wait("CLUSTERTEST: it's gone", 5)
    # (it doesn't know that any time has gone by)
    boot_test.monitor(b.monitor, "cont")
    b.wait(f"CLUSTER: machine {ids[0]} had given up on us", 10)
    if connected:
        b.wait("CLUSTERTEST: whoever asked for tests is gone", 5)
        b.at = before
        b.wait(f"CLUSTER: machine {ids[0]} had given up on us", 5)
    b.wait(f"CLUSTER: found machine {ids[0]} at", 10)
    a.wait(f"CLUSTER: found machine {ids[1]} at", 10)


def cut(network, a, b, ids):
    """Neither of them can hear the other, so they give up on each other. Then they can again."""
    network.cut = True
    a.wait(f"CLUSTER: machine {ids[1]} is dead", 45)
    b.wait(f"CLUSTER: machine {ids[0]} is dead", 45)
    network.cut = False
    a.wait(f"CLUSTER: found machine {ids[1]} at", 10)
    b.wait(f"CLUSTER: found machine {ids[0]} at", 10)


def programs(a, others):
    """Programs on them have connections to each other (see cluster/test). Returns the machine
    whose one was stopped by that."""
    for m in [a] + others:
        m.type("run clustertest")
        m.wait("CLUSTERTEST: ready", 30)
    a.type("run clustertest")
    a.wait(f"CLUSTERTEST: testing with {len(others)} other machines", 30)
    # (one that stops for a while in the middle of it doesn't matter)
    a.wait("CLUSTERTEST: big messages: ok", 300)
    boot_test.monitor(others[0].monitor, "stop")
    time.sleep(8)
    boot_test.monitor(others[0].monitor, "cont")
    failed = a.wait(r"CLUSTERTEST: finished, (\d+) tests failed", 900).group(1)
    for line in re.findall("CLUSTERTEST: .*", a.said()):
        print("  " + line)
    if failed != "0":
        raise Failed(f"{failed} of clustertest's tests failed")
    stopped = [m for m in others if "CLUSTERTEST: stopping, as it was asked to" in m.said()]
    if len(stopped) != 1:
        raise Failed(f"{len(stopped)} of the programs stopped")
    return stopped[0]


def make_disk(image, work):
    """A disk that only the first machine has. Returns qemu's options for it."""
    disk = os.path.join(work, "only.img")
    os.makedirs(work, exist_ok=True)
    with tempfile.TemporaryDirectory() as root:
        with open(os.path.join(root, "only.txt"), "w", encoding="utf-8") as f:
            f.write("This is on the first machine\n")
        os.mkdir(os.path.join(root, "lib"))
        subprocess.run(["xorriso", "-osirrox", "on", "-indev", image,
                        "-extract", "/lib/libinlib.so", os.path.join(root, "lib/libinlib.so")],
                       check=True, stderr=subprocess.DEVNULL)
        with open(disk, "wb") as f:
            f.truncate(8 << 20)
        boot_test.mke2fs(disk, root, "-L", "HARD")
    return ["-drive", f"file={disk},format=raw,if=ide,index=0"]


def lose_program(a, b, ids, stop):
    """a has a program running on b, and stop (one of them) stops for so long that it's given up on."""
    a.type(f"on {ids[1]} showargs read {stop.name}")
    a.wait_screen(f"[read] [{stop.name}]", 30)
    a.skip()
    b.skip()
    b.kernel.skip()
    boot_test.monitor(stop.monitor, "stop")
    if stop is a:
        b.wait(f"CLUSTER: machine {ids[0]} is dead", 45)
        b.kernel.wait("PROCESS: .* is ended, as the machine that it was for is gone", 5)
    else:
        a.wait(f"CLUSTER: machine {ids[1]} is dead", 45)
    boot_test.monitor(stop.monitor, "cont")
    # (a's crash is waiting for a line to give it, so it finds out after that)
    (b if stop is a else a).wait("CLUSTER: found machine", 15)
    a.press("ret")
    a.wait_screen("showargs stopped without saying why", 15)
    if stop is b:
        b.kernel.wait("PROCESS: .* is ended, as the machine that it was for is gone", 15)
    for m, other in ((a, ids[1]), (b, ids[0])):
        m.at = m.said().rindex("CLUSTER: machine")
        m.wait(f"CLUSTER: found machine {other} at", 15)


def full(a, b, ids):
    """b has too little memory for a's program (or for all of it), so that's refused, and nothing else is wrong."""
    a.type(f"on {ids[1]} showargs return 5")
    a.wait_screen("(showargs returned 5)", 60)
    b.at = 0
    # (the first is too little to make a process, and the second for what's in it)
    for left, name in ((100, "showargs"), (200, "uselibs")):
        use = int(re.findall(r"\((\d+) pages are free\)", b.kernel.said())[-1]) - left
        b.type(f"showargs use {use}")
        b.wait_screen(f"It uses {use} pages", 60)
        a.type(f"on {ids[1]} {name}")
        a.wait_screen(f"Couldn't start {name}", 60)
        moving(a, b, ids, left, "here")
        b.press("ret")
        time.sleep(2)
        a.type(f"on {ids[1]} showargs return {left}")
        a.wait_screen(f"(showargs returned {left})", 60)


def moving(a, b, ids, pages, where="there"):
    """A program with this many more pages than it needs goes from a to b while it's running, or stays where it is if b
    has no room for it. (It says whether it noticed: see package/libtest/movetest.c)"""
    b.skip()
    b.kernel.skip()
    a.type(f"movetest to {pages} {ids[1]}")
    this = rf"movetest to {pages} \w+\n[^$]*"  # (what's after that on the screen)
    took = a.wait_shown(this + r"moving it said \d+, after (\d+) ms", 60 + pages // 25)
    moved(a, this, where)
    stopped = re.findall(r"NET: it was (stopped for \d+ ms, .*)", a.said())[-1] if where == "there" else "never stopped"
    print(f"  {pages} more pages: it was all right {where}, after {took} ms ({stopped})")
    if where == "there":
        b.wait("NET: '.*' has moved here from machine", 1)
        b.kernel.wait("Destroyed process", 10)


def moved(a, this, where="there"):
    """What does it say in the end ?"""
    said = a.wait_shown(this + r"movetest: (all right \w+|[^\n]* wrong)", 60)
    if said != f"all right {where}":
        raise Failed(f"a program that was moved didn't like it:\n{a.screen()}")


def travels(a, machines, ids):
    """One goes to each of the others, and then back. (The first doesn't have it for most of that, so it asks whichever does)"""
    a.type("movetest to 10 " + " ".join(ids[1:] + ids[1:2] + ["0"]))
    this = r"movetest to 10 [\w ]+\n[^$]*"
    a.wait_shown(this + r"(moving it said 1,[^$]*){" + str(len(ids) + 1) + "}", 300)
    moved(a, this)
    for m in machines:
        m.wait("NET: '.*' has moved here from machine", 1)


def long_arguments(a, ids):
    """200,000 bytes of them, for one that starts here and one that starts there. They're checked before it's moved, and after."""
    for where in (f"0 {ids[1]} 0", f"{ids[1]} 0 {ids[1]}"):
        a.type(f"movetest long 0 {where}")
        this = rf"movetest long 0 {where}\n[^$]*"
        a.wait_shown(this + r"(moving it said 1,[^$]*){2}", 120)
        moved(a, this)


def execs(a, b, ids):
    """What about a program that uses exec ? One with a console of its own starts another one, and waits for it. (See libauth's
    vfork.c.) So after that, only the one that waits is moved. Either way what it runs does all of its work, and then both end."""
    for when in ("before", "after"):
        a.type(f"run movetest exec /mem/exec-{when} 10")
        a.type("jobs")
        pid = a.wait_shown(r"\$jobs\n[^$]*?(\d+) +here +movetest\n[^$]*\$$", 15)
        if when == "after":
            time.sleep(13)
        a.kernel.skip()
        b.kernel.skip()
        a.type(f"move {pid} {ids[1]}")
        a.wait_shown(rf"\$move {pid} {ids[1]}\n(Moved)\n\$$", 60)
        time.sleep(20)
        a.type("jobs")
        a.wait_shown(r"\$jobs\n(?:\d+ +here +clustertest\n)*(\$)$", 30)
        there = len(re.findall("created process", b.kernel.said()[b.kernel.at:]))
        here = len(re.findall("created process", a.kernel.said()[a.kernel.at:]))
        a.type(f"movetest check /mem/exec-{when}")
        said = a.wait_shown(rf"exec-{when}\nmovetest: (.*numbers.*)", 30)
        print(f"  moved {when} it used exec: {said}. After that {there} started there, and {here} here")
        if "all right" not in said or there != 1 or here != (when == "before"):
            raise Failed("that isn't what should happen")


def swaps(a, ids):
    """One that someone waits for has another process take its place. So then that's what is moved, and it can use exec there."""
    a.type(f"movetest swap {ids[1]}")
    this = r"movetest swap \w+\n[^$]*"
    a.wait_shown(this + r"(moving it said 1\n[^$]*){3}", 120)
    moved(a, this)
    print("  one that used exec was moved each time")


def passes_through(a, machines, ids, lost):
    """One that was on a machine for a while doesn't need it any more."""
    last = [i for i in ids[1:] if i != ids[lost]][0]
    a.type(f"movetest to 20 {ids[lost]} {last} wait")
    this = r"movetest to 20 [\w ]+\n[^$]*"
    a.wait_shown(this + r"(moving it said 1,[^$]*){2}movetest: waiting", 60)
    a.at = len(a.said())
    boot_test.monitor(machines[lost].monitor, "stop")
    a.wait(f"CLUSTER: machine {ids[lost]} is dead", 45)
    boot_test.monitor(machines[lost].monitor, "cont")
    moved(a, this)
    # (and they find each other again)
    for m, i in zip(machines, ids):
        if m is not machines[lost]:
            m.at = m.said().rindex(f"CLUSTER: machine {ids[lost]} is dead")
            m.wait(f"CLUSTER: found machine {ids[lost]} at", 30)
            machines[lost].at = 0
            machines[lost].wait(f"CLUSTER: machine {i} had given up on us", 10)
            machines[lost].wait(f"CLUSTER: found machine {i} at", 30)


def free_pages(m):
    """How many pages did it have, when a process last ended ?"""
    return int(re.findall(r"\((\d+) pages are free\)", m.kernel.said())[-1])


def fail_once(network, a, b, ids, number, what, at):
    """While a program is moved, something happens at one of the packets: at is something that the kernels say, how many of
    those, and how many packets after that. (Connections are only held when it comes back, as whoever started it is on a. So
    for that it does.) Then the program is where it was or has got there, and hasn't noticed. Or it's gone, and whoever was
    connected to it knows. Returns what it said."""
    def cut():
        network.cut = True

    def stop(m):
        return lambda: boot_test.monitor(m.monitor, "stop")

    stopped = {"stop a": a, "stop b": b, "pause b": b}.get(what)
    for m in (a, b):
        m.skip()
    start = len(a.kernel.said())
    a.type(f"echo number {number}")
    a.wait_shown(rf"(\nnumber {number}\n)", 15)
    network.at_packet = (*at, stop(stopped) if stopped else cut) if what else None
    back = what is not None and at[0] == "hold"
    a.type(f"movetest lose 2 {ids[1]}" + (" 0" if back else ""))
    if what:
        end = time.time() + 60
        while network.at_packet:
            if time.time() > end:
                raise Failed(f"{what}: there was no packet {at}")
            time.sleep(0.05)
        if what == "pause b":
            time.sleep(8)
        else:
            for m, other in ((a, ids[1]), (b, ids[0])):
                if m is not stopped:
                    m.wait(f"CLUSTER: machine {other} is dead", 45)
        if stopped:
            boot_test.monitor(stopped.monitor, "cont")
        network.cut = False
        if what != "pause b":
            for m, other in ((a, ids[1]), (b, ids[0])):
                m.wait(f"CLUSTER: found machine {other} at", 40)
    this = rf"\nnumber {number}\n\$movetest lose 2 [\w ]+\n[^$]*"
    said = a.wait_shown(this + r"movetest: (all right [\w ]*\w|[^\n]* wrong)", 90)
    if not said.startswith("all right") or (what in (None, "pause b") and said == "all right without it"):
        raise Failed(f"{what} at packet {at}: a program that was moved said '{said}':\n{a.screen()}")
    # (there were two of them, one of which could have ended somewhere else. This can be before what's above)
    end = time.time() + 20
    while a.kernel.said()[start:].count("Destroyed process") < (1 if back or said == "all right there" else 2):
        if time.time() > end:
            raise Failed(f"{what} at packet {at}: they haven't all ended")
        time.sleep(0.2)
    time.sleep(2)
    return said


def failures(network, a, b, ids, every):
    """Things go wrong while a program's moved. every: at each of a lot of places, not just a few."""
    fail_once(network, a, b, ids, 1, None, None)
    before = [free_pages(m) for m in (a, b)]
    if every:
        places = [("ask", 1, 0), ("pages", 9, 0)] + [("state", 1, i) for i in range(4)] + [("go", 1, i) for i in range(5)]
        places += [("hold", 1, i) for i in range(10)]  # (which goes on until after "go", as there aren't many more packets)
        todo = [(what, at) for at in places for what in ("cut", "stop a", "stop b", "pause b")]
    else:
        todo = [("pause b", ("pages", 9, 0)), ("cut", ("hold", 1, 0)), ("stop b", ("state", 1, 1)), ("stop a", ("go", 1, 1)), ("pause b", ("go", 1, 0))]
    for i, (what, at) in enumerate(todo):
        said = fail_once(network, a, b, ids, i + 2, what, at)
        now = [free_pages(m) for m in (a, b)]
        print(f"  {what} at {at[0]} {at[1]} + {at[2]}: it was {said} ({now[0]} and {now[1]} pages are free)")
        if any(n < was - 32 for n, was in zip(now, before)):
            raise Failed(f"there were {before} pages free before that")


def jobs(network, a, b, ids, ip):
    """crash moves what it's started (another crash, with a screen of its own): while that waits for a key, writes a
    file, or gives one to a web browser. Then it moves itself."""
    def look(which):
        a.press("f1", f"ctrl-{which}")
        time.sleep(1)

    def move(what, where, says="Moved"):
        a.type(f"move {what} {where}")
        a.wait_shown(rf"\$move {what} {where}\n({says})\n\$$", 60)

    others = r"\$jobs\n(?:\d+ +here +clustertest\n)*"  # (those wait for the other machines to go)
    a.type("run crash")
    a.wait_screen("Started crash", 30)
    a.type("jobs")
    pid = a.wait_shown(others + r"(\d+) +here +crash\n", 15)
    move(pid, "12345678", "There's no machine with that id")
    move(pid, ids[1])
    a.type("jobs")
    a.wait_screen(f"{pid:5}  {ids[1]}  crash", 15)
    look(2)
    a.type("echo still here")
    a.wait_screen("\nstill here", 15)
    look(1)
    move(pid, "here")
    a.type("run movetest write /mem/numbers 20")
    a.type("jobs")
    writer = a.wait_shown(r"\$jobs\n[^$]*?(\d+) +here +movetest\n", 15)
    move(writer, ids[1])
    time.sleep(3)
    move(writer, "here")
    a.type("jobs")
    a.wait_shown(rf"\$jobs\n[^$]*?({writer}) +here +movetest\n[^$]*\$$", 15)  # (it's still writing)
    time.sleep(20)
    a.type("jobs")
    a.wait_shown(others + rf"({pid}) +here +crash\n\$$", 15)
    a.type("movetest check /mem/numbers")
    print(f"  one wrote {a.wait_shown(r'movetest: (.* numbers.*)', 30)}")
    if "numbers, all right" not in a.screen():
        raise Failed("not all of them are in the file, once each")
    look(2)
    a.type("serve 80 /hard/only.txt")
    look(1)
    move(pid, ids[1])
    b.type(f"fetch {ip}/")
    b.wait_screen("This is on the first machine", 30)
    look(2)
    a.wait_screen("Sent ", 30)
    # (and again, in the middle of sending one. The move's typed before, so that it can start at once)
    a.type("serve 80 /mem/numbers")
    look(1)
    a.type(f"move {pid} here", False)
    network.bigs = 0
    network.slow = 0.1  # (or it's all been sent while the program's being copied)
    b.type(f"fetch {ip}/ /mem/served")
    end = time.time() + 30
    while network.bigs < 20:
        if time.time() > end:
            raise Failed("the file isn't being sent")
        time.sleep(0.01)
    a.press("ret")
    a.wait_shown(rf"\$move {pid} {ids[1]}\nMoved\n\$move {pid} here\n(Moved)\n\$$", 60)
    if re.search(r"/mem/served\nGot", b.screen()):
        raise Failed("it had all been sent before the program had moved")
    b.wait_shown(r"/mem/served\nGot (\d+) bytes", 120)
    network.slow = 0
    b.type("movetest check /mem/served")
    b.wait_shown(r"movetest: (\d+) numbers, all right", 30)
    move(pid, ids[1])
    move("crash", ids[1])
    a.type("jobs")
    a.wait_shown(others + rf"({pid}) +{ids[1]} +crash\n\$$", 15)
    move(pid, "here")
    a.type("run showargs")
    a.wait_shown(r"Started showargs(\n)", 30)
    move("crash", "here")
    look(2)
    a.type("killme")
    look(1)
    time.sleep(2)
    a.type("jobs")
    a.wait_shown(others + r"(\$)$", 15)


def elsewhere(a, b, ids):
    """Programs that a starts on b, which are the same as any others for whoever uses a."""
    on = f"on {ids[1]} "
    b.at = len(b.said())
    a.type(on + "showargs return 7")
    a.wait_screen("It has 3: [showargs] [return] [7]", 60)
    a.wait_screen("(showargs returned 7)", 5)
    b.wait("NET: started a program for machine", 5)
    # (this one's libraries are beside it, and on the :lib: mount point)
    a.type(on + "uselibs")
    a.wait_screen("LIBTEST: both libraries work", 60)
    # (only a has this disk)
    a.type(on + 'showargs file "/hard/only.txt"')
    a.wait_screen("on the first machine", 60)
    a.type(on + "showargs lots")
    a.wait_screen("That was 10000", 60)
    a.type(on + "showargs read")
    a.wait_screen("It has 2: [showargs] [read]", 60)
    a.type("typed here")
    a.wait_screen("Line 1 is <typed here>", 10)
    a.press("ctrl-d")
    a.wait_screen("There were 1 lines", 10)
    a.type(on + "showargs exit 9")
    a.wait_screen("(showargs returned 9)", 60)
    a.type(on + "endings")  # (what it starts is on the first machine, so it has caps for those there)
    a.wait_screen("endings: all right", 60)
    stop(a, on, b, 9)


def stop(screen, on, machine, number):
    """Ctrl-C ends a program, which is on some machine, and all of its threads."""
    machine.kernel.skip()
    screen.type(f"{on}showargs busy {number}")
    screen.wait_screen(f"[busy] [{number}]", 60)
    screen.press("ctrl-c")
    machine.kernel.wait("Destroyed process 'showargs'", 15)


def shell(a, b, ids, ip, machines, all_ids):
    """A shell that a starts on b has a screen on a, a's address and a's files. It can start programs
    anywhere that a can, and end them."""
    a.type(f"on {ids[1]} crash")
    a.wait("LOADER: started 'crash' for user 1 on another machine", 60)
    a.press("f1", "ctrl-2")
    a.wait_screen("$", 60)
    a.type("serve 80 /hard/only.txt")
    a.wait_screen("$serve", 10)
    time.sleep(2)
    b.type(f"fetch {ip}/")
    b.wait_screen("This is on the first machine", 30)
    a.wait_screen("Sent ", 30)
    for i, m in enumerate(machines):
        stop(a, f"on {all_ids[i]} ", m, i + 1)
    a.type("manystops")
    a.wait_screen("200 were stopped", 240)
    a.type("killme")
    a.press("f1", "ctrl-1")
    time.sleep(1)
    a.type("echo back")
    a.wait_screen("\nback", 10)


def main():
    """Run the checks."""
    ap = argparse.ArgumentParser()
    ap.add_argument("image", help="the CD image")
    ap.add_argument("--keep", help="directory to keep the logs in")
    ap.add_argument("--machine", default="i386", help="which qemu to use")
    ap.add_argument("--memory", type=int, default=128, help="each machine's memory, in MB")
    ap.add_argument("--kernel", default="mm", choices=("mm", "npm"), help="what the image has")
    ap.add_argument("--three", action="store_true", help="have three machines")
    ap.add_argument("--jobs", action="store_true", help="only have a shell move programs")
    ap.add_argument("--failures", action="store_true", help="only move programs, with something going wrong in every place")
    ap.add_argument("--loss", type=float, default=0, help="how many packets to lose, in percent")
    args = ap.parse_args()
    work = args.keep or tempfile.mkdtemp(prefix="two-machines.")
    machines = []
    network = Network()
    try:
        # (the ends of these are the same, so the first address that they choose could be)
        for i, name in enumerate("abc" if args.three else "ab"):
            extra = make_disk(args.image, work) if name == "a" else []
            machines.append(Machine(args, work, name, f"52:54:0{i}:12:34:56",
                                    f"socket,connect=127.0.0.1:{network.port}", extra, "cluster"))
            time.sleep(1)
        a, b = machines[:2]
        print("two-machines: do they have addresses ?")
        ips = addresses(machines)
        print(f"two-machines: can {ips[0]} talk to {ips[1]} ?")
        for m in machines:
            m.crash()
            m.type("lock never")  # (it can be a long time between keys)
        talk(a, b, ips)
        print("two-machines: can one get a file from the other ?")
        fetch(a, b, ips)
        print("two-machines: do they find each other ?")
        ids = find(machines)
        if args.kernel == "npm":
            if args.jobs:
                jobs(network, a, b, ids, ips[0])
                long_arguments(a, ids)
                execs(a, b, ids)
                swaps(a, ids)
                for m in machines:
                    m.never(BAD)
                print("two-machines: PASS")
                return 0
            if args.failures:
                print("two-machines: what if something goes wrong while one's moved ?")
                failures(network, a, b, ids, True)
                for m in machines:
                    m.never(BAD)
                print("two-machines: PASS")
                return 0
            print("two-machines: can their programs talk to each other ?")
            network.loss = args.loss
            b = programs(a, machines[1:])
            print("two-machines: can one run programs on the other ?")
            pair = [ids[0], ids[machines.index(b)]]
            elsewhere(a, b, pair)
            print("two-machines: can one be moved while it's running ?")
            for pages in (0, 1000, 7680):
                moving(a, b, pair, pages)
            travels(a, machines, ids)
            long_arguments(a, pair)
            if args.three:
                print("two-machines: does it matter if a machine that it's been on is lost ?")
                passes_through(a, machines, ids, machines.index(b))
            network.loss = 0
            full(a, b, pair)
            shell(a, b, pair, ips[0], machines, ids)
            print("two-machines: can a shell move programs, and itself ?")
            jobs(network, a, b, pair, ips[0])
            execs(a, b, pair)
            swaps(a, pair)
            if not args.three:
                print("two-machines: what if something goes wrong while one's moved ?")
                failures(network, a, b, pair, False)
            print("two-machines: and if either of them is lost ?")
            lose_program(a, b, pair, a)
            lose_program(a, b, pair, b)
            print(f"two-machines: the network: {network.counts}")
        print("two-machines: do they notice when one's gone ?")
        lose(a, b, [ids[0], ids[machines.index(b)]], args.kernel == "npm")
        if args.three:
            print("two-machines: do they manage without the network ?")
            cut(network, a, b, [ids[0], ids[machines.index(b)]])
        for m in machines:
            m.never(BAD)
    except Failed as e:
        print(f"two-machines: FAIL: {e}")
        return 1
    finally:
        for m in machines:
            m.qemu.kill()
            m.qemu.wait()
    print("two-machines: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
