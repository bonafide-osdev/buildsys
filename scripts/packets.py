#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
"""Boot a CD on a network where this is the only other computer, and send it strange packets.

packets.py IMAGE [--keep DIR] [--machine i386] [--memory MB]

What the machine said is in DIR/packets.
"""
import argparse
import importlib.util
import os
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("two", os.path.join(HERE, "two-machines.py"))
two = importlib.util.module_from_spec(spec)
spec.loader.exec_module(two)

PORT = 7010  # (of this computer. The network goes through it)
US, NOBODY, HOME = "169.254.7.7", "169.254.9.9", "127.0.0.1"
EVERYONE = "255.255.255.255"
MAC = bytes.fromhex("525400070707")
OTHER_MAC = bytes.fromhex("525400080808")
ICMP, TCP, UDP = 1, 6, 17
FIN, SYN, ACK = 1, 2, 16


def checksum(data):
    """The one that IP and what's in it have."""
    data += b"\0" * (len(data) % 2)
    total = sum(struct.unpack(f">{len(data) // 2}H", data))
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return ~total & 0xFFFF


def ip_packet(src, dst, proto, inside, ident=1, flags=0):
    """An IP packet."""
    head = struct.pack(">BBHHHBBH", 0x45, 0, 20 + len(inside), ident, flags, 64, proto, 0)
    head += socket.inet_aton(src) + socket.inet_aton(dst)
    return head[:10] + struct.pack(">H", checksum(head)) + head[12:] + inside


def udp(sport, dport, data):
    """A UDP packet, without a checksum."""
    return struct.pack(">HHHH", sport, dport, 8 + len(data), 0) + data


def icmp(what, code, rest):
    """An ICMP packet."""
    head = struct.pack(">BBH", what, code, 0)
    return struct.pack(">BBH", what, code, checksum(head + rest)) + rest


class Packet:  # pylint: disable=too-few-public-methods
    """An IP packet that's come."""

    def __init__(self, frame):
        self.to_mac = frame[:6]
        self.whole = frame[14:14 + struct.unpack(">H", frame[16:18])[0]]
        self.ident, self.flags = struct.unpack(">HH", self.whole[4:8])
        self.proto = self.whole[9]
        self.src, self.dst = (socket.inet_ntoa(self.whole[i:i + 4]) for i in (12, 16))
        self.inside = self.whole[(self.whole[0] & 15) * 4:]


class Network:
    """The network, and us on it. It answers ARP by itself."""

    def __init__(self):
        self.server = socket.create_server(("127.0.0.1", PORT))
        self.mac = MAC
        self.their_mac = None
        self.them = ""
        self.sock = None
        self.packets = []
        self.news = threading.Condition()
        threading.Thread(target=self.receive, daemon=True).start()

    def receive(self):
        """Keep what comes, until the machine's gone."""
        self.sock = self.server.accept()[0]
        stream = self.sock.makefile("rb")
        while len(size := stream.read(4)) == 4:
            frame = stream.read(struct.unpack(">I", size)[0])
            what = frame[12:14]
            self.their_mac = frame[6:12]
            if what == b"\x08\x06" and frame[20:22] == b"\0\x01" and frame[38:42] == socket.inet_aton(US):
                self.frame(frame[6:12], b"\x08\x06", frame[14:20] + b"\0\x02" + self.mac + frame[38:42] + frame[22:32])
            elif what == b"\x08\x00":
                with self.news:
                    self.packets.append(Packet(frame))
                    self.news.notify()

    def frame(self, to, what, data):
        """Send something, from our MAC address."""
        data = to + self.mac + what + data
        data += b"\0" * (60 - len(data))
        self.sock.sendall(struct.pack(">I", len(data)) + data)

    def send(self, packet):
        """Send the machine an IP packet, whoever it says that it's for."""
        self.frame(self.their_mac, b"\x08\x00", packet)

    def clear(self):
        """Forget what's come."""
        with self.news:
            self.packets.clear()

    def get(self, proto, seconds, want=lambda p: True):
        """The next packet like this, to us. None: there wasn't one."""
        end = time.time() + seconds
        with self.news:
            while True:
                while self.packets:
                    p = self.packets.pop(0)
                    if p.proto == proto and p.dst == US and want(p):
                        return p
                if time.time() >= end:
                    return None
                self.news.wait(end - time.time())


def need(what, message):
    """This has to be true. Returns it."""
    if not what:
        raise two.Failed(message)
    return what


def pings(net):
    """It answers its own, and nobody else's."""
    def answer(src, dst, seconds):
        net.clear()
        data = b"\0\x07\0\x01" + os.urandom(40)
        net.send(ip_packet(src, dst, ICMP, icmp(8, 0, data)))
        return net.get(ICMP, seconds, lambda p: p.inside[0] == 0 and p.inside[4:] == data)
    need(answer(US, net.them, 5), "it doesn't answer a ping")
    for src, dst in ((US, HOME), (US, "169.254.1.1"), (US, "10.0.0.1"), (US, EVERYONE)):
        need(not answer(src, dst, 1), f"it answered a ping to {dst}")
    need(answer(US, net.them, 5), "it doesn't answer pings any more")
    # (these can't be answered, but would be sent to someone)
    for src in (HOME, net.them, EVERYONE, "0.0.0.0"):
        net.clear()
        net.send(ip_packet(src, net.them, ICMP, icmp(8, 0, b"\0\x07\0\x01")))
        time.sleep(0.3)
        need(not [p for p in net.packets if p.proto == ICMP], f"it answered a ping from {src}")


def closed_ports(net):
    """It says so when nobody has a port, but not to everyone."""
    net.clear()
    sent = ip_packet(US, net.them, UDP, udp(5, 4321, b"anyone ?"))
    net.send(sent)
    p = need(net.get(ICMP, 5), "it didn't say that nobody has a port")
    need(p.inside[:2] == b"\x03\x03" and p.inside[8:] == sent[:28] and checksum(p.inside) == 0, "what it said is wrong")
    net.clear()
    net.send(ip_packet(US, EVERYONE, UDP, udp(5, 4321, b"anyone ?")))
    need(not net.get(ICMP, 1), "it said so to everyone")
    for _ in range(100):
        net.send(sent)
    time.sleep(1)
    count = len([p for p in net.packets if p.proto == ICMP])
    need(count <= 20, f"it said so {count} times")


def in_parts(net, ident, data, order, size=800):
    """Send it UDP data in parts, in this order."""
    inside = udp(5, 7007, data)
    parts = [(at, inside[at:at + size]) for at in range(0, len(inside), size)]
    for i in order(list(range(len(parts)))):
        at, part = parts[i]
        more = 0x2000 if i < len(parts) - 1 else 0
        net.send(ip_packet(US, net.them, UDP, part, ident, more | at // 8))


def joined(net):
    """Get one that's in parts. Returns what's in it."""
    parts, total = {}, None
    while total is None or sum(map(len, parts.values())) < total:
        p = need(net.get(UDP, 5), "there's no answer, or some of it's missing")
        at = (p.flags & 0x1FFF) * 8
        parts[at] = p.inside
        if not p.flags & 0x2000:
            total = at + len(p.inside)
    return b"".join(parts[at] for at in sorted(parts))


def fragments(net, m):
    """Packets in parts, both ways. (listen sends back what it gets)"""
    m.type("listen 7007")
    time.sleep(1)
    net.clear()
    # None of these are for it, or whole, so it's still waiting after them
    for src, dst in ((US, HOME), (US, "169.254.1.1"), (HOME, net.them), (net.them, net.them)):
        net.send(ip_packet(src, dst, UDP, udp(5, 7007, b"wrong")))
    in_parts(net, 50, b"wrong" * 500, lambda n: n[:-1])  # (the end's missing)
    net.send(ip_packet(US, net.them, UDP, udp(5, 7007, b"wrong" * 400)[:800], 51, 0x2000))
    net.send(ip_packet(US, net.them, UDP, b"overlaps" * 100, 51, 0x2000 | 50))
    net.send(ip_packet(US, net.them, UDP, b"wrong" * 160, 51, 100))
    need(not net.get(UDP, 1), "it took something that it shouldn't have")
    data = b"".join(b"%07d " % i for i in range(500))
    in_parts(net, 52, data, lambda n: n[::-1] + n[:2])
    need(joined(net)[8:] == data, "what it sent back is different")


def unreachable(net, m):
    """It finds out that it can't get somewhere, without waiting for too long."""
    m.type(f"fetch {NOBODY}/")
    m.wait_screen(f"{NOBODY}: Host is unreachable", 10)
    net.clear()
    m.type(f"fetch {US}:81/")
    p = need(net.get(TCP, 5), "it didn't try to connect")
    net.send(ip_packet(US, net.them, ICMP, icmp(3, 1, b"\0" * 4 + p.whole[:28])))
    m.wait_screen(f"{US}: Host is unreachable", 5)
    m.type(f"send {US} 4321 hello")
    p = need(net.get(UDP, 5, lambda p: p.inside[2:4] == struct.pack(">H", 4321)), "it didn't send anything")
    net.send(ip_packet(US, net.them, ICMP, icmp(3, 3, b"\0" * 4 + p.whole[:28])))
    m.wait_screen("Nobody has that port", 2)


def small_network(net, m, name, data):
    """Get a file from it, over a network that only has room for 1000 bytes in a packet."""
    def segment(flags, body=b"", options=b""):
        size = 20 + len(options)
        head = struct.pack(">HHIIBBHHH", 6000, 80, seq, ack, size // 4 << 4, flags, 0xFFFF, 0, 0) + options
        pseudo = socket.inet_aton(US) + socket.inet_aton(net.them) + struct.pack(">HH", TCP, size + len(body))
        total = checksum(pseudo + head + body)
        net.send(ip_packet(US, net.them, TCP, head[:16] + struct.pack(">H", total) + head[18:] + body))

    m.type(f"serve 80 {name}")
    time.sleep(1)
    net.clear()
    seq, ack, got, refused, done = 1000, 0, b"", 0, False
    segment(SYN, options=b"\x02\x04\x05\xb4")
    p = need(net.get(TCP, 5), "it doesn't answer")
    seq, ack = seq + 1, struct.unpack(">I", p.inside[4:8])[0] + 1
    request = b"GET / HTTP/1.0\r\n\r\n"
    segment(ACK, request)
    seq += len(request)
    while not done:
        p = need(net.get(TCP, 15), f"it stopped after {len(got)} bytes")
        if len(p.whole) > 1000:
            need(p.flags & 0x4000, "a big packet can be split up, so it'll never find out")
            net.send(ip_packet(US, net.them, ICMP, icmp(3, 4, struct.pack(">HH", 0, 1000) + p.whole[:28])))
            refused += 1
            continue
        body = p.inside[(p.inside[12] >> 4) * 4:]
        if struct.unpack(">I", p.inside[4:8])[0] == ack:
            got += body
            done = bool(p.inside[13] & FIN)
            ack += len(body) + done
        if body or done:
            segment(ACK)
    segment(FIN | ACK)
    need(got.split(b"\r\n\r\n", 1)[1] == data, "the file's different")
    need(0 < refused < 50, f"{refused} packets were too big")
    print(f"packets: got {len(data)} bytes, and {refused} packets were too big")


def new_card(net):
    """Our network card's another one now, and it notices."""
    net.mac = OTHER_MAC
    start = time.time()
    while time.time() - start < 50:
        net.clear()
        net.send(ip_packet(US, net.them, ICMP, icmp(8, 0, b"\0\x07\0\x01")))
        p = need(net.get(ICMP, 5), "it doesn't answer a ping")
        if p.to_mac == OTHER_MAC:
            print(f"packets: it noticed after {time.time() - start:.0f} seconds")
            return
        time.sleep(0.5)
    raise two.Failed("it still uses the old one")


def by_hand(net, m):
    """Say what its address is. We're the gateway, and know a name."""
    for wrong in ("169.254.7.9", "169.254.7.0/24", "127.0.0.1/8", f"169.254.7.9/24 {NOBODY}"):
        m.type(f"network 1 address {wrong}")
    m.wait_screen("Usage: network", 5)
    m.wait_screen("It can't be that", 5)
    old, new = net.them, "169.254.7.9"
    m.type(f"network 1 address {new}/24 {US} {US}")
    m.wait(f"device 1's address was set to {new}", 5)
    m.type("network")
    m.wait_screen(f"{new}, through {US}, DNS {US}", 5)
    net.clear()
    for them, answers in ((old, False), (new, True)):
        net.send(ip_packet(US, them, ICMP, icmp(8, 0, b"\0\x07\0\x01")))
        need(bool(net.get(ICMP, 2)) == answers, f"it's wrong about who has {them}")
    m.type("lookup bfos.test")
    p = need(net.get(UDP, 5, lambda p: p.inside[2:4] == b"\0\x35"), "it didn't ask for a name")
    need(p.src == new, f"it asked from {p.src}")
    question = p.inside[8:]
    answer = b"\xc0\x0c\0\x01\0\x01\0\0\0\x3c\0\x04" + socket.inet_aton("10.9.9.9")
    head = question[:2] + b"\x81\x80\0\x01\0\x01\0\0\0\0"
    sport = struct.unpack(">H", p.inside[:2])[0]
    net.send(ip_packet(US, new, UDP, udp(53, sport, head + question[12:] + answer)))
    m.wait_screen("10.9.9.9", 5)
    net.clear()
    m.type("send 10.9.9.9 4321 hello")
    time.sleep(1)
    need([p for p in net.packets if p.dst == "10.9.9.9" and p.to_mac == net.mac], "it doesn't use the gateway")
    # (we've no DHCP server, so it's the same as before)
    start = m.said().count("looking for a DHCP server")
    m.type("network 1 auto")
    time.sleep(1)
    need(m.said().count("looking for a DHCP server") > start, "it doesn't look for a DHCP server")
    m.type("network")
    m.wait_screen("has no address yet", 5)


def check(m, net, image):
    """Do all of it."""
    m.ready(60)
    net.them = m.wait(r"there's no DHCP server, so device 1's address is ([0-9.]+)", 40).group(1)
    m.crash()
    print("packets: does it only answer what's for it ?")
    pings(net)
    closed_ports(net)
    print("packets: can packets come and go in parts ?")
    fragments(net, m)
    print("packets: does it know when it can't get somewhere ?")
    unreachable(net, m)
    print("packets: does it find out how much a network has room for ?")
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["xorriso", "-osirrox", "on", "-indev", image, "-extract", "/boot/libc.so", d + "/f"],
                       check=True, stderr=subprocess.DEVNULL)
        with open(d + "/f", "rb") as f:
            small_network(net, m, "/bfos/boot/libc.so", f.read())
    print("packets: does it notice that a computer has another network card ?")
    new_card(net)
    print("packets: can someone say what its address is ?")
    by_hand(net, m)
    m.never(two.BAD.replace("|is damaged", ""))


def main():
    """Run the checks."""
    ap = argparse.ArgumentParser()
    ap.add_argument("image", help="the CD image")
    ap.add_argument("--keep", help="directory to keep the logs in")
    ap.add_argument("--machine", default="i386", help="which qemu to use")
    ap.add_argument("--memory", type=int, default=128, help="the machine's memory, in MB")
    args = ap.parse_args()
    work = os.path.abspath(args.keep or tempfile.mkdtemp(prefix="packets."))
    net = Network()
    m = two.Machine(args, work, "packets", "52:54:00:12:34:56", f"socket,connect=127.0.0.1:{PORT}")
    try:
        check(m, net, args.image)
    except two.Failed as e:
        print(f"packets: FAIL: {e}")
        print("\n".join(line for line in m.said().split("\n") if "NET" in line or "PF @" in line)[-3000:])
        return 1
    finally:
        m.qemu.kill()
        m.qemu.wait()
    print("packets: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
