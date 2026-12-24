#!/usr/bin/env python3
"""Boot the same CD on two machines that have a network to themselves, and check what they do.

two-machines.py IMAGE [--keep DIR] [--machine i386] [--memory MB]

It says what it's checking as it does it. What each machine said is in DIR/a and DIR/b.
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
spec = importlib.util.spec_from_file_location("boot_test", os.path.join(HERE, "boot-test.py"))
boot_test = importlib.util.module_from_spec(spec)
spec.loader.exec_module(boot_test)

PORT = 7000  # (of the computer that this is on. They talk through it)
KEYS = {" ": "spc", "/": "slash", ".": "dot", ":": "shift-semicolon", "-": "minus",
        "_": "shift-minus", '"': "shift-apostrophe"}


class Failed(Exception):
    """Something that should have happened didn't, or the other way around."""


class Machine:
    """One of them. mac is its network card's address. extra: more options for qemu."""

    def __init__(self, args, work, name, mac, network, extra=()):
        self.name = name
        self.work = os.path.join(work, name)
        os.makedirs(self.work, exist_ok=True)
        self.log = os.path.join(self.work, "debugcon.log")
        self.monitor = os.path.join(self.work, "monitor.sock")
        self.at = 0  # (how much of the log has been looked at)
        if os.path.exists(self.log):
            os.unlink(self.log)
        self.qemu = subprocess.Popen([
            "qemu-system-" + args.machine, "-m", str(args.memory), "-cdrom", args.image, "-boot", "d",
            "-display", "none", "-serial", "null", "-debugcon", "file:" + self.log,
            "-global", "isa-debugcon.iobase=0xe9", "-monitor", "unix:" + self.monitor + ",server,nowait",
            "-no-reboot", "-netdev", network + ",id=n", "-device", "e1000,netdev=n,mac=" + mac, *extra])

    def said(self):
        """All that it's said."""
        return boot_test.read_text(self.log)

    def wait(self, pattern, seconds):
        """Wait until it says this, after what's been waited for before. Returns the match."""
        end = time.time() + seconds
        while True:
            found = re.compile(pattern).search(self.said(), self.at)
            if found:
                self.at = found.end()
                return found
            if self.qemu.poll() is not None:
                raise Failed(f"{self.name} has stopped")
            if time.time() > end:
                raise Failed(f"{self.name} didn't say '{pattern}' in {seconds} seconds")
            time.sleep(0.2)

    def never(self, pattern):
        """It can't have said this at all."""
        found = re.search(pattern, self.said())
        if found:
            raise Failed(f"{self.name} said '{found.group(0)}'")

    def press(self, *keys):
        """Press some keys."""
        boot_test.monitor(self.monitor, *("sendkey " + key for key in keys))

    def type(self, text):
        """Type a line."""
        self.press(*(KEYS.get(c, "shift-" + c.lower() if c.isupper() else c) for c in text), "ret")

    def crash(self):
        """Log in, and start crash."""
        self.press("ctrl-1")
        self.type("tester")
        self.type("imatester")
        self.wait("has said 'yes' about 'tester'", 20)
        self.press("f2")
        self.type("crash")
        self.wait("'tester' is looking at 'crash'", 20)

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


BAD = r"PF @|has crashed|Assertion|(?i:panic)|DIDNT|is damaged|not sure how"


def addresses(a, b):
    """They choose addresses, as nothing gives them any: not the same one."""
    for m in (a, b):
        m.wait("KeyBoard: the console's id for us is 1", 60)
    ips = []
    for m in (a, b):
        ips.append(m.wait(r"there's no DHCP server, so device 1's address is ([0-9.]+)", 40).group(1))
    if "another computer has device 1's address" in a.said() + b.said():  # (it could be a later one)
        time.sleep(5)
        ips = [re.findall(r"so device 1's address is ([0-9.]+)", m.said())[-1] for m in (a, b)]
    if ips[0] == ips[1]:
        raise Failed(f"both of them are {ips[0]}")
    return ips


def talk(a, b, ips):
    """A program sends a message to one on the other machine, by its address and to everyone."""
    a.crash()
    b.crash()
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


def find(a, b):
    """They find each other. Returns what they're called."""
    a.at = b.at = 0  # (they could have done it already)
    ids = [m.wait(r"CLUSTER: this is machine (\w+)", 60).group(1) for m in (a, b)]
    a.wait(f"CLUSTER: found machine {ids[1]} at", 60)
    b.wait(f"CLUSTER: found machine {ids[0]} at", 60)
    return ids


def lose(a, b, ids):
    """One that stops for a while is waited for, but not for ever."""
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
    # (it doesn't know that any time has gone by)
    boot_test.monitor(b.monitor, "cont")
    b.wait(f"CLUSTER: machine {ids[0]} had given up on us", 10)
    b.wait(f"CLUSTER: found machine {ids[0]} at", 10)
    a.wait(f"CLUSTER: found machine {ids[1]} at", 10)


def main():
    """Run the checks."""
    ap = argparse.ArgumentParser()
    ap.add_argument("image", help="the CD image")
    ap.add_argument("--keep", help="directory to keep the logs in")
    ap.add_argument("--machine", default="i386", help="which qemu to use")
    ap.add_argument("--memory", type=int, default=128, help="each machine's memory, in MB")
    args = ap.parse_args()
    work = args.keep or tempfile.mkdtemp(prefix="two-machines.")
    machines = []
    try:
        # (the ends of these are the same, so the first address that they choose could be)
        machines.append(Machine(args, work, "a", "52:54:00:12:34:56", f"socket,listen=127.0.0.1:{PORT}"))
        time.sleep(1)
        machines.append(Machine(args, work, "b", "52:54:01:12:34:56", f"socket,connect=127.0.0.1:{PORT}"))
        a, b = machines
        print("two-machines: do they have addresses ?")
        ips = addresses(a, b)
        print(f"two-machines: can {ips[0]} talk to {ips[1]} ?")
        talk(a, b, ips)
        print("two-machines: can one get a file from the other ?")
        fetch(a, b, ips)
        print("two-machines: do they find each other, and notice when one's gone ?")
        ids = find(a, b)
        lose(a, b, ids)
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
