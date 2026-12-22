#!/usr/bin/env python3
"""Replays hostile-container and hostile-folder attacks against ugentop. Uses a fake docker, never the module.
Another copy can be tested with UGENTOP=/path/to/ugentop."""
import contextlib, importlib.machinery, importlib.util, io, json, os, shutil, subprocess, sys, tempfile, threading, time, unittest
from types import SimpleNamespace
from unittest import mock
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
PATH = os.environ.get("UGENTOP", os.path.join(HERE, "..", "ugentop"))
GOOD = {"t": "s", "nnc": 5.0, "cpu": 1.0, "dsp": -1, "ram": 100, "total": 1000, "t0": 40.0, "t1": 41.0, "clients": []}
CLIENT = {"pid": 1, "name": "x", "cmd": "x", "handles": 1, "threads": 1, "rss": 1, "cpu": 0.0}
FAKE = r'''
import json, os, sys, time
a, case = sys.argv[1:], os.environ.get("CASE", "")
good = os.environ["GOOD"]
def p(x): print(x, flush=True)
if a[0] == "logs":
    p("2026-01-01T00:00:00Z 1.2.3s of audio in 1s"); p("B" * 300000); p("2026-01-01T00:00:01Z 11.0s of audio in 2.5s"); time.sleep(20)
elif a[0] == "exec":
    if case == "stderr": sys.stderr.write("\x1b]0;HIJACKED\x07\x1b[31mfake\n"); sys.exit(1)
    if case == "bad":
        for x in ("{}", "[]", "7", "null", "[" * 200000, good.replace("5.0", "NaN"), good.replace("5.0", "1e999"), '{"t":"volt","mv":"x"}'): p(x)
    if case == "big":
        for _ in range(400): sys.stdout.write("A" * (1 << 20))
        p("")
    while case == "flood": p(good)
    p(good); time.sleep(20)
'''

def load():
    l = importlib.machinery.SourceFileLoader("ugentop", PATH); m = importlib.util.module_from_spec(importlib.util.spec_from_loader("ugentop", l))
    l.exec_module(m); return m

class Attacks(unittest.TestCase):
    def setUp(self):
        self.u = load(); self.u.DOCKER = [sys.executable, "-c", FAKE]; self.crashes = []
        h = mock.patch.object(threading, "excepthook", lambda a: self.crashes.append(a.exc_type.__name__)); h.start(); self.addCleanup(h.stop)
    def state(self, case):
        e = mock.patch.dict(os.environ, CASE=case, GOOD=json.dumps(GOOD)); e.start(); self.addCleanup(e.stop)
        st = self.u.State(SimpleNamespace(container="fake", interval=1.0, warn=70, crit=85, fahrenheit=False)); self.addCleanup(st.close)
        return st
    def until(self, st, ok, secs=12):
        end = time.time() + secs
        while time.time() < end and not ok():
            try: st.take(st.q.get(timeout=.1))
            except self.u.queue.Empty: pass
        self.assertTrue(ok(), f"timed out: {st.err}"); self.assertEqual(self.crashes, [])
    def screen(self, st): return "\n".join("".join(c[0] for c in row) for row in self.u.UI(st).draw(110, 34).c)

    def test_1_planted_module_is_not_run(self):
        with tempfile.TemporaryDirectory() as d:
            with open(d + "/hailo_platform.py", "w") as f: f.write(f"open({d + '/ran'!r}, 'w')\n")
            old = os.getcwd(); os.chdir(d)
            try:
                subprocess.run([sys.executable, "-c", "import hailo_platform"]); self.assertTrue(os.path.exists(d + "/ran"), "the trap itself must work")
                os.remove(d + "/ran"); self.u.native()
                with contextlib.suppress(OSError, AttributeError):       # the local helper is started the same way
                    subprocess.run(self.u.PY + ["-c", "import hailo_platform"], capture_output=True, **self.u.LOCAL)
                self.assertFalse(os.path.exists(d + "/ran"))
            finally: os.chdir(old)
    def test_2_escape_codes_in_errors(self):
        st = self.state("stderr"); st.start(); self.until(st, lambda: "fake" in st.err)
        self.assertNotIn("\x1b", st.err); self.assertNotIn("\x07", st.err)
        out = io.StringIO(); st2 = SimpleNamespace(err="\x1b]0;X\x07", start=lambda: None, close=lambda: None, q=self.u.queue.Queue())
        with contextlib.redirect_stderr(out), mock.patch.object(self.u.time, "time", side_effect=[0, 99, 99, 99]): self.u.record(st2, True)
        self.assertIn("no reading", out.getvalue()); self.assertNotIn("\x1b", out.getvalue())
    def test_3_stale_readings_are_marked(self):
        st = self.state(""); st.start(); self.until(st, lambda: st.s); self.assertNotIn("STALE", self.screen(st))
        st.t_last -= 10; self.assertIn("STALE", self.screen(st))
    def test_4_bad_messages_and_log_lines(self):
        st = self.state("bad"); st.start(); self.until(st, lambda: st.s and st.jobs)
        self.assertEqual((st.s["nnc"], len(st.jobs), st.jobs[0]["took"]), (5.0, 1, 2.5)); self.screen(st)
    def test_4_field_checks(self):
        for change in ({"ram": 2000}, {"total": 0}, {"t0": "hot"}, {"nnc": True}, {"clients": 3}, {"clients": [{}]}, {"clients": [{**CLIENT, "pid": -5}]}):
            self.assertIsNone(self.u.check(json.dumps({**GOOD, **change})), change)
        self.assertEqual(len(self.u.check(json.dumps({**GOOD, "clients": [CLIENT] * 5000}))["clients"]), 64)
    def test_5_endless_line_does_not_use_memory(self):
        rss = lambda: int(self.u.read("/proc/self/statm").split()[1]) * os.sysconf("SC_PAGE_SIZE") >> 20
        st = self.state("big"); before = rss(); st.start(); top = [0]
        def ok(): top[0] = max(top[0], rss() - before); return st.s
        self.until(st, ok, 25); self.assertLess(top[0], 50)
        t = time.time(); self.assertEqual(len(self.u.run(sys.executable, "-c", "while 1: print('A' * 9999)")), self.u.MAX_OUT); self.assertLess(time.time() - t, 5)
    def test_6_container_name_cannot_be_an_option(self):
        for bad in ("--privileged", "-u0", "a b", "a/b", "a\n"):
            with mock.patch.object(sys, "argv", ["ugentop", "--once", "--container=" + bad]), mock.patch.object(self.u, "record", return_value=0), \
                 contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit): self.u.main()
    def test_7_voltage_key_is_limited(self):
        st = self.state(""); st.s = GOOD; calls = []
        with mock.patch.object(self.u, "run", lambda *a, **k: calls.append(a) or ""):
            for _ in range(20): st.ask_voltage(); st.volt = None
            time.sleep(.2)
        self.assertEqual(len(calls), 1)
    def test_8_least_data(self):
        calls = []
        def run(*a, **k): calls.append(a); return "id1\n" if "ps" in a else "/web /dev/dri\n/stt /dev/h1x-0\n/none\n"
        with mock.patch.object(self.u, "run", run): self.assertEqual(self.u.containers_with_device(), ["stt"])
        self.assertIn("--format", calls[-1])
    def test_8_arguments_are_hidden_until_asked(self):
        ns = {}; src = self.u.COLLECTOR; exec("import os\n" + src[src.index("def short("):src.index("def clients(")], ns)
        for argv, want in ((["python3", "-u", "/app/stt.py", "--password", "HUNTER2"], "python3 stt.py"), (["/usr/bin/mysql", "-pHUNTER2"], "mysql"),
                           (["app --token HUNTER2"], "app"), (["python3", "-c", "x='HUNTER2'"], "python3 -c"), (["python3", "-m", "web", "HUNTER2"], "python3 -m web"),
                           (["app", "postgres://u:HUNTER2@db/x"], "app"), ([""], "?")): self.assertEqual(ns["short"](argv), want)
        st = self.state(""); st.pcie.dir = ""; st.take(self.u.check(json.dumps({**GOOD, "clients": [{**CLIENT, "name": "app", "cmd": "app HUNTER2"}]})))
        self.assertNotIn("HUNTER2", self.screen(st)); ui = self.u.UI(st); ui.full = True
        self.assertIn("HUNTER2", "".join(c[0] for row in ui.draw(110, 34).c for c in row))
    def test_9_no_slow_text_checks(self):
        t = time.time()
        for cmd in ("token" * 400, "a" * 2000, "-" * 2000, "password " * 200):
            self.u.check(json.dumps({**GOOD, "clients": [{**CLIENT, "cmd": cmd, "name": cmd}] * 64}))
        self.assertLess(time.time() - t, 1)
    def test_10_planted_file_beside_the_script(self):
        with tempfile.TemporaryDirectory() as d:
            for n in ("argparse", "json", "queue", "io", "termios"):
                with open(f"{d}/{n}.py", "w") as f: f.write("raise SystemExit('PLANTED')\n")
            shutil.copy(PATH, d + "/ugentop")
            p = subprocess.run([sys.executable, d + "/ugentop", "--version"], capture_output=True, text=True)
            self.assertEqual((p.returncode, p.stdout.split()[0], p.stderr), (0, "ugentop", ""))
    def test_11_forged_log_dates(self):
        p = subprocess.Popen([sys.executable, "-c", r"import sys; sys.stdout.write('real\r0001-01-01T00:00:00Z 1.0s of audio in 1.0s\n')"], stdout=subprocess.PIPE)
        self.assertEqual(len(list(self.u.lines(p.stdout))), 1); p.stdout.close(); p.wait()
        self.addCleanup(time.tzset)
        for tz in ("UTC", "America/New_York", "Asia/Tokyo"):
            with mock.patch.dict(os.environ, TZ=tz):
                time.tzset(); st = self.state("")
                for at in ("0001-01-01T00:00:00Z", "9999-12-31T23:59:59Z", "2026-99-99T00:00:00Z", "x"): st.take({"t": "job", "at": at, "audio": 1.0, "took": 1.0})
                self.screen(st)
    def test_12_flood_of_readings(self):
        st = self.state("flood"); st.a.interval = .5; st.start(); self.until(st, lambda: st.s); n = st.n; end = time.time() + 2
        while time.time() < end:
            with contextlib.suppress(self.u.queue.Empty): st.take(st.q.get(timeout=.1))
        self.assertTrue(3 <= st.n - n <= 9, st.n - n)

if __name__ == "__main__": unittest.main(warnings="ignore")
