"""Checks design.md section 2: the deck's pure-logic and rendering modules
import with no console, framebuffer, serial port or subprocess-only tools.

    python android/port/check_pure_modules.py

Imports each module named in design.md's "Unchanged" rows from ../../src
with the console modules (curses, fcntl, termios, tty) made unimportable,
which is the position an embedded Python in an Android app is in. Each
module runs in its own interpreter so one import cannot satisfy another's.
Prints which modules import cleanly, and what else each one pulled in
from src/. Ends ALL PASS. Reads src/ and changes nothing in it.
"""
import os
import subprocess
import sys

SRC = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "src"))
UNCHANGED = ["qsolog", "session", "logform", "activities", "menus", "wspr", "wsprsched",
             "wsprbands", "bandplan", "bandmodes", "config", "grid", "wsprlog", "render",
             "decall"]   # decall: not in the table, but menus imports it inside digi_menu
ADAPTED = ["colors"]   # design.md: schemes carry over, console palette code does not
BLOCKED = ["curses", "_curses", "fcntl", "termios", "tty"]

PROBE = r"""
import importlib.abc, sys
BLOCKED = set(sys.argv[2].split(","))
class Block(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path, target=None):
        if name.split(".")[0] in BLOCKED:
            raise ImportError(f"blocked: {name}")
for b in BLOCKED:
    sys.modules.pop(b, None)
sys.meta_path.insert(0, Block())
sys.path.insert(0, sys.argv[3])
before = set(sys.modules)
__import__(sys.argv[1])
import os
src = sorted(m for m in set(sys.modules) - before
             if getattr(sys.modules[m], "__file__", "") and
             os.path.dirname(os.path.abspath(sys.modules[m].__file__)) == sys.argv[3]
             and m != sys.argv[1])
print(",".join(src))
"""


def probe(mod):
    p = subprocess.run([sys.executable, "-I", "-c", PROBE, mod, ",".join(BLOCKED), SRC],
                       capture_output=True, text=True, cwd="/")
    err = p.stderr.strip().splitlines()[-1] if p.returncode else ""
    return p.returncode == 0, p.stdout.strip(), err


fails = 0
for mod in UNCHANGED:
    ok, deps, err = probe(mod)
    fails += not ok
    print(f"  {'ok  ' if ok else 'FAIL'}  {mod:11} {('needs ' + deps) if deps else ''}{err}")
for mod in ADAPTED:
    ok, _, err = probe(mod)
    print(f"  {'note' if not ok else 'ok  '}  {mod:11} {'needs an adapter: ' + err if not ok else 'imports as is'}")
print("ALL PASS" if not fails else f"{fails} FAILED")
sys.exit(1 if fails else 0)
