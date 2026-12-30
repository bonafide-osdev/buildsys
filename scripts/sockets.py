#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
"""Boot a CD, and try the standard socket calls, with real servers on this computer.

sockets.py IMAGE [--keep DIR] [--machine i386] [--memory MB]

The program is package/libtest's nettest. What the machine said is in DIR/sockets.
"""
import argparse
import http.server
import importlib.util
import os
import socket
import struct
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("two", os.path.join(HERE, "two-machines.py"))
two = importlib.util.module_from_spec(spec)
spec.loader.exec_module(two)

ECHO, RESET, HOLD, UDP, WEB = 7001, 7002, 7003, 7005, 7006  # (nettest.c has these too)
PAGE = b"This page came from a real web server\n"


def echo(sock):
    """Send back all that comes."""
    while data := sock.recv(65536):
        sock.sendall(data)


def reset(sock):
    """Give up on them: close sends a reset.

    (Not at once: qemu could hear of it before it's told them that they're connected, and then it
    says that nobody's there.)
    """
    time.sleep(0.5)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))


def serve(port, talk):
    """Have a thread for each connection to this port."""
    server = socket.create_server(("127.0.0.1", port), backlog=50)

    def one(sock):
        try:
            with sock:
                talk(sock)
        except OSError as e:
            print(f"sockets: port {port}: {e}")

    def every():
        while True:
            threading.Thread(target=one, args=(server.accept()[0],), daemon=True).start()

    threading.Thread(target=every, daemon=True).start()


class Web(http.server.BaseHTTPRequestHandler):
    """A web server, with one page."""

    def do_GET(self):  # pylint: disable=invalid-name
        """Send it."""
        found = self.path == "/page"
        self.send_response(200 if found else 404)
        self.end_headers()
        self.wfile.write(PAGE if found else b"")

    def log_message(self, *args):  # pylint: disable=arguments-differ
        """Say nothing."""


def check(m):
    """Do all of it."""
    ended = threading.Event()

    def hold(sock):
        if sock.recv(1) == b"":
            ended.set()

    serve(ECHO, echo)
    serve(RESET, reset)
    serve(HOLD, hold)
    two.boot_test.udp_echo(UDP)
    web = http.server.ThreadingHTTPServer(("127.0.0.1", WEB), Web)
    threading.Thread(target=web.serve_forever, daemon=True).start()

    m.ready(60)
    m.crash()
    print("sockets: do the socket calls work ?")
    m.type("run /bfos/progs/nettest.bin")
    took = m.wait(r"NETTEST: (.* there and back took .*)", 120).group(1)
    print(f"sockets: {took}")
    m.wait("NETTEST: finished, and 0 were wrong", 60)
    if not ended.wait(10):
        raise two.Failed("a program ended, but its connection didn't")
    print("sockets: can crash get a web page ?")
    m.type(f"fetch 10.0.2.2:{WEB}/page")
    m.wait_screen(PAGE.decode().strip(), 15)
    m.type(f"fetch 10.0.2.2:{WEB}/nothing")
    m.wait_screen("404", 15)
    m.never(two.BAD)


def not_everyone(args, work):
    """Someone who isn't allowed to can't change the network, but can look at it."""
    m = two.Machine(args, work, "visitor", "52:54:00:12:34:57", "user", card=args.card)
    try:
        m.ready(60)
        m.crash("visitor", "justlooking")
        m.type("network 1 auto")
        m.wait_screen("You're not allowed to", 10)
        m.type("network")
        m.wait_screen("1: 52:54:00:12:34:57 10.0.2.15, through 10.0.2.2", 10)
        m.type("drivers")
        m.wait_screen("You're not allowed to use devmgr", 10)
        m.never(two.BAD)
    finally:
        m.qemu.kill()
        m.qemu.wait()


def main():
    """Run the checks."""
    ap = argparse.ArgumentParser()
    ap.add_argument("image", help="the CD image")
    ap.add_argument("--keep", help="directory to keep the logs in")
    ap.add_argument("--machine", default="i386", help="which qemu to use")
    ap.add_argument("--memory", type=int, default=128, help="the machine's memory, in MB")
    ap.add_argument("--card", default="e1000", help="its network card (e1000, rtl8139 or virtio-net-pci)")
    args = ap.parse_args()
    work = os.path.abspath(args.keep or tempfile.mkdtemp(prefix="sockets."))
    m = two.Machine(args, work, "sockets", "52:54:00:12:34:56", "user", card=args.card)
    try:
        check(m)
        if args.card == "e1000":  # (it's the same for all of them)
            print("sockets: who can change the network ?")
            not_everyone(args, work)
    except two.Failed as e:
        print(f"sockets: FAIL: {e}")
        print("\n".join(line for line in m.said().split("\n")
                        if "NET" in line or "PF @" in line)[-3000:])
        return 1
    finally:
        m.qemu.kill()
        m.qemu.wait()
    print("sockets: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
