#!/usr/bin/env python3
"""Boot a CD with the tools disk (target bfos-tools), and run what's on that from crash.

tools.py IMAGE TOOLS [--keep DIR] [--machine i386] [--memory MB] [--processors N]

The disk isn't changed: qemu keeps what's written somewhere else. What the machine said is in
DIR/tools.
"""
import argparse
import functools
import hashlib
import http.server
import importlib.util
import os
import subprocess
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("two", os.path.join(HERE, "two-machines.py"))
two = importlib.util.module_from_spec(spec)
spec.loader.exec_module(two)


WEB = 8000  # (the web server's port)


class Web(http.server.BaseHTTPRequestHandler):
    """git's own program for web servers has the repositories, and what's in /file/ is a file of the first one."""

    def __init__(self, env, *args):
        self.env = env
        super().__init__(*args)

    def log_message(self, *args):
        """Not on the screen."""

    def give(self, status, headers, data):
        """Answer."""
        self.send_response(status)
        for name, value in headers:
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        """Or do_POST."""
        if self.path in ("/file/one", "/file/none"):
            file = os.path.join(self.env["GIT_PROJECT_ROOT"], "repo", self.path[6:])
            if not os.path.exists(file):
                self.give(404, (), b"")
                return
            with open(file, "rb") as f:
                self.give(200, (), f.read())
            return
        path, _, query = self.path.partition("?")
        length = self.headers.get("Content-Length", "0")
        env = dict(self.env, PATH_INFO=path, QUERY_STRING=query, REQUEST_METHOD=self.command, REMOTE_ADDR="10.0.2.15",
                   CONTENT_TYPE=self.headers.get("Content-Type", ""), CONTENT_LENGTH=length,
                   HTTP_CONTENT_ENCODING=self.headers.get("Content-Encoding", ""),
                   GIT_PROTOCOL=self.headers.get("Git-Protocol", ""))
        said = subprocess.run(["git", "http-backend"], env=env, input=self.rfile.read(int(length)), stdout=subprocess.PIPE,
                              check=True).stdout
        head, _, data = said.partition(b"\r\n\r\n")
        headers = [line.split(": ", 1) for line in head.decode().split("\r\n")]
        status = [value for name, value in headers if name == "Status"]
        self.give(int(status[0].split()[0]) if status else 200, [h for h in headers if h[0] != "Status"], data)

    do_POST = do_GET


def hello(m):
    """C and C++."""
    print("tools: do programs from the compiler work ?")
    m.type("hello 1 2")
    m.wait_screen("Hello from hello, with 2 arguments, in /", 30)
    m.wait_screen("a temporary file", 15)
    m.wait_screen("3.143 and the time's right", 15)
    m.type("hellopp")
    m.wait_screen("C++ from hellopp", 30)
    m.wait_screen("one=0 three=2 two=1 43.5", 15)
    m.type("threads")
    m.wait_screen("threads: all right", 60)


def compilers(m):
    """The same programs, compiled there."""
    print("tools: does binutils work ?")
    m.type("ld --version")
    m.wait_screen("GNU ld (GNU Binutils)", 30)
    print("tools: can it compile C ?")
    m.type("gcc -O2 -Wall -o /mem/mine /tools/share/hello.c")
    m.type("/mem/mine a b c")
    m.wait_screen("with 3 arguments, in /", 240)
    m.wait_screen("3.143 and the time's right", 15)
    print("tools: and C++ ?")
    m.type("g++ -O2 -Wall -o /mem/minepp /tools/share/hellopp.cpp")
    m.type("cd /mem")
    m.type("./minepp")
    m.wait_screen("C++ from ./minepp", 600)
    m.wait_screen("one=0 three=2 two=1 43.5", 15)
    print("tools: and D ?")
    m.type("gdc -O2 -o /mem/hellod /tools/share/hello.d")
    m.type("/mem/hellod")
    m.wait_screen("D says meow caught, 2 and 1", 300)


def scripts(m):
    """The shell, and make with it."""
    print("tools: does the shell work ?")
    m.type("/tools/share/scripts.sh one 'two words'")
    m.wait_screen("scripts: all right", 120)
    m.type("hello shell")
    m.wait_screen("system returned 12, and popen reads", 30)
    print("tools: and make ?")
    m.type("cp -r /tools/share/example /mem/example")
    m.type("cd /mem/example")
    m.type("make count")
    m.wait_screen("19 of 19 lines", 300)
    m.type("./sums")
    m.wait_screen("made by make: 321", 15)
    m.type("make sums")
    m.wait_screen("'sums' is up to date", 30)
    m.type("make broken")
    m.wait_screen("[Makefile:20: broken] Error 1", 60)
    print("tools: and nasm ?")
    m.type("nasm -f elf32 -o /mem/hello.o /tools/share/nasm/hello.asm")
    m.type("gcc -o /mem/asm /mem/hello.o")
    m.type("/mem/asm")
    m.wait_screen("assembled here: 42", 120)


def buildsyspp(m):
    """The program that builds all of this."""
    print("tools: and buildsyspp ?")
    m.type("cp -r /tools/share/buildsyspp /mem/packages")
    m.type("cd /mem/packages")
    m.type("./try.sh")
    m.wait_screen("buildsyspp: all right", 600)


def git(m):
    """What buildsyspp gets source with."""
    print("tools: and git ?")
    m.type("cd /")
    m.type("/tools/share/git/try.sh /mem/git")
    m.wait_screen("git: all right", 300)
    print("tools: can it get something from here ?")
    repo = os.path.join(m.work, "repo")
    env = dict(os.environ, HOME=m.work, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="a", GIT_AUTHOR_EMAIL="a@example.com",
               GIT_COMMITTER_NAME="a", GIT_COMMITTER_EMAIL="a@example.com")

    def here(*args):
        return subprocess.run(["git", "-C", repo, *args], check=True, env=env, stdout=subprocess.PIPE, text=True).stdout

    os.makedirs(repo)
    here("init", "-q", "-b", "main")
    for name in ("one", "two"):
        with open(os.path.join(repo, name), "wb") as f:
            f.write(os.urandom(500000))
        here("add", name)
        here("commit", "-q", "-m", name)
    here("config", "http.receivepack", "true")
    server = subprocess.Popen(["git", "daemon", "--export-all", "--listen=127.0.0.1", "--base-path=" + m.work, repo], env=env)
    web = http.server.ThreadingHTTPServer(("127.0.0.1", WEB), functools.partial(Web, dict(env, GIT_PROJECT_ROOT=m.work,
                                                                                          GIT_HTTP_EXPORT_ALL="1")))
    threading.Thread(target=web.serve_forever, daemon=True).start()
    try:
        for name, url in (("got", "git://10.0.2.2"), ("web", f"http://10.0.2.2:{WEB}")):
            m.type(f"git clone -q {url}/repo /mem/{name}")
            m.type(f"git -C /mem/{name} log --oneline")
            m.wait_screen(" one\n", 60)
            m.type(f"git -C /mem/{name} fsck --no-progress")
            m.type(f"git -C /mem/{name} rev-parse HEAD")
            m.wait_screen(f"/mem/{name} rev-parse HEAD\n" + here("rev-parse", "HEAD"), 60)
            m.type(f"git -C /mem/{name} status --short --branch")
            m.wait_screen("## main...origin/main\n$", 15)
        print("tools: and send something back ?")
        m.type("git -C /mem/web push -q origin HEAD:refs/heads/back")
        m.type("echo it is sent")
        m.wait_screen("\nit is sent", 30)
        if here("rev-parse", "back") != here("rev-parse", "HEAD"):
            raise two.Failed("what it pushed isn't here")
        print("tools: does curl work ?")
        with open(os.path.join(repo, "one"), "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        m.type(f"curl -s -o /mem/one http://10.0.2.2:{WEB}/file/one")
        m.type("sha256sum /mem/one")
        m.wait_screen(digest, 30)
        m.type(f"curl -f http://10.0.2.2:{WEB}/file/none")
        m.wait_screen("(curl returned 22)", 15)
    finally:
        web.shutdown()
        web.server_close()
        server.terminate()
        server.wait()


def main():
    """Run the checks."""
    ap = argparse.ArgumentParser()
    ap.add_argument("image", help="the CD image")
    ap.add_argument("tools", help="the tools disk")
    ap.add_argument("--keep", help="directory to keep the logs in")
    ap.add_argument("--machine", default="i386", help="which qemu to use")
    ap.add_argument("--memory", type=int, default=512, help="the machine's memory, in MB")
    ap.add_argument("--processors", type=int, default=1, help="how many it has")
    args = ap.parse_args()
    work = os.path.abspath(args.keep or tempfile.mkdtemp(prefix="tools."))
    disk = f"file={os.path.abspath(args.tools)},format=raw,if=virtio,snapshot=on"
    m = two.Machine(args, work, "tools", "52:54:00:12:34:56", "user",
                    ("-smp", str(args.processors), "-drive", disk), "all")
    try:
        m.ready(60)
        m.crash()
        for part in (hello, compilers, scripts, buildsyspp, git):
            part(m)
    except two.Failed as e:
        print(f"tools: FAIL: {e}")
        print(m.screen())
        print(m.said()[-2500:])
        return 1
    finally:
        m.qemu.kill()
        m.qemu.wait()
    print("tools: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
