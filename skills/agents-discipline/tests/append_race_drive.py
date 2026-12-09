#!/usr/bin/env python3
# E8 append race driver (CI measurement probe). Counts lines lost when NPROC processes append to one file.
# Usage: python tests/append_race_drive.py [REPEAT]. CI probe for TRDD-E8HHDEW0 (Windows lost write); NOT part of npm test. LEG5 (win32 only) is report only. SUMMARY lines give per-leg lost totals.
# Legs: 1 raw python os.write, 2 raw node fs.writeSync, 3 gate_check.py --log, 4 mixed python and node per process.
# Each child waits for a GO file, created after all children are started, so the writes overlap.
# Matching uses digit boundaries so that p0-l1 does not match inside p0-l10.
import os
import re
import shutil
import subprocess
import sys
import tempfile

NPROC = 6
NLINES = 15
SK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GC_PY = SK + "/scripts/gate_check.py"
GC_MJS = SK + "/scripts/gate-check.mjs"
NODE = "node"
PY = sys.executable
TOTAL = NPROC * NLINES
LINE_RE = re.compile("(?<![0-9])p([0-9]+)-l([0-9]+)(?![0-9])")
EXPECTED = set((i, j) for i in range(NPROC) for j in range(NLINES))
GATE_FILE = "# Gates" + chr(10) + chr(10) + "- [ ] G1: a" + chr(10) + "  EVIDENCE: pending" + chr(10)

RAW_PY = """
import os, sys, time
t0 = time.time()
while not os.path.exists(os.environ["E8_GO"]):
    if time.time() - t0 > 60:
        sys.exit(3)
    time.sleep(0.001)
p = os.environ["E8_PATH"]
i = os.environ["E8_I"]
n = int(os.environ["E8_N"])
fd = os.open(p, os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_BINARY", 0))
for j in range(n):
    os.write(fd, ("p" + i + "-l" + str(j) + chr(10)).encode())
os.close(fd)
"""

RAW_JS = """
const fs = require("fs");
const t0 = Date.now();
const cell = new Int32Array(new SharedArrayBuffer(4));
while (!fs.existsSync(process.env.E8_GO)) {
  if (Date.now() - t0 > 60000) { process.exit(3); }
  Atomics.wait(cell, 0, 0, 1);
}
const p = process.env.E8_PATH;
const i = process.env.E8_I;
const n = Number(process.env.E8_N);
const fd = fs.openSync(p, "a");
for (let j = 0; j < n; j++) { fs.writeSync(fd, "p" + i + "-l" + j + String.fromCharCode(10)); }
fs.closeSync(fd);
"""

RAW_WIN_APPEND = """
import ctypes, msvcrt, os, sys, time
from ctypes import wintypes
t0 = time.time()
while not os.path.exists(os.environ["E8_GO"]):
    if time.time() - t0 > 60:
        sys.exit(3)
    time.sleep(0.001)
p = os.environ["E8_PATH"]
i = os.environ["E8_I"]
n = int(os.environ["E8_N"])
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
create = k32.CreateFileW
create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
create.restype = wintypes.HANDLE
close_handle = k32.CloseHandle
close_handle.argtypes = [wintypes.HANDLE]
close_handle.restype = wintypes.BOOL
handle = create(p, 0x4 | 0x80 | 0x100 | 0x100000, 7, None, 4, 0x80, None)
if handle is None or handle == ctypes.c_void_p(-1).value:
    raise ctypes.WinError(ctypes.get_last_error())
try:
    fd = msvcrt.open_osfhandle(handle, 0)
except BaseException:
    close_handle(handle)
    raise
for j in range(n):
    os.write(fd, ("p" + i + "-l" + str(j) + chr(10)).encode())
try:
    os.fstat(fd)
    st = "ok"
except Exception as exc:
    st = "ERR " + repr(exc)
try:
    os.fsync(fd)
    sy = "ok"
except Exception as exc:
    sy = "ERR " + repr(exc)
print("LEG5 child " + i + " fstat=" + st + " fsync=" + sy, flush=True)
os.close(fd)
"""

GATE_WORKER = """
import os, subprocess, sys, time
t0 = time.time()
while not os.path.exists(os.environ["E8_GO"]):
    if time.time() - t0 > 60:
        sys.exit(3)
    time.sleep(0.001)
sb = os.environ["E8_SB"]
i = os.environ["E8_I"]
n = int(os.environ["E8_N"])
if os.environ["E8_MODE"] == "node":
    cmd0 = os.environ["E8_NODE"]
    script = os.environ["E8_GM"]
else:
    cmd0 = os.environ["E8_PY"]
    script = os.environ["E8_GC"]
first_rc = 0
for j in range(n):
    text = "p" + i + "-l" + str(j)
    r = subprocess.run([cmd0, script, "--scope", "api", "--log", text], cwd=sb, capture_output=True, text=True)
    if r.returncode != 0:
        sys.stderr.write(text + " rc=" + str(r.returncode) + " out=" + repr(r.stdout + r.stderr) + chr(10))
        if first_rc == 0:
            first_rc = r.returncode
sys.exit(first_rc)
"""


def base_env(extra):
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["E8_N"] = str(NLINES)
    env.update(extra)
    return env


def launch(cmds, envs, base):
    go = os.path.join(base, "GO")
    procs = []
    try:
        for cmd, env in zip(cmds, envs):
            env["E8_GO"] = go
            procs.append(subprocess.Popen(cmd, env=env))
        with open(go, "w", encoding="utf-8"):
            pass
    except BaseException:
        for proc in procs:
            proc.kill()
            proc.wait()
        raise
    rcs = []
    for proc in procs:
        try:
            rcs.append(proc.wait(timeout=600))
        except subprocess.TimeoutExpired:
            proc.kill()
            rcs.append(proc.wait())
    return rcs


def leg_raw(base, cmd):
    target = os.path.join(base, "race.txt")
    cmds = []
    envs = []
    for i in range(NPROC):
        cmds.append(list(cmd))
        envs.append(base_env({"E8_PATH": target, "E8_I": str(i)}))
    return launch(cmds, envs, base), target


def leg_gate(base, alt):
    sb = os.path.join(base, "sb")
    gates = os.path.join(sb, ".agents-discipline", "api", "gates")
    os.makedirs(gates)
    with open(os.path.join(gates, "leaf-1.md"), "w", encoding="utf-8") as fh:
        fh.write(GATE_FILE)
    approvals = os.path.join(base, "approvals")
    os.makedirs(approvals)
    cmds = []
    envs = []
    for i in range(NPROC):
        mode = "node" if (alt and i % 2 == 1) else "py"
        extra = {
            "E8_SB": sb, "E8_I": str(i), "E8_MODE": mode,
            "E8_PY": PY, "E8_NODE": NODE, "E8_GC": GC_PY, "E8_GM": GC_MJS,
            "AGENTS_DISCIPLINE_APPROVAL_DIR": approvals,
        }
        cmds.append([PY, "-c", GATE_WORKER])
        envs.append(base_env(extra))
    return launch(cmds, envs, base), os.path.join(sb, ".agents-discipline", "api", "status.log")


def read_found(path):
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except FileNotFoundError:
        raw = b""
    text = raw.decode("utf-8", errors="replace")
    found = set()
    for m in LINE_RE.finditer(text):
        found.add((int(m.group(1)), int(m.group(2))))
    return found, raw.count(b"\r")


def run_one(num, name, fn):
    base = tempfile.mkdtemp(prefix="e8-leg" + str(num) + "-")
    try:
        rcs, path = fn(base)
        found, crs = read_found(path)
        missing = sorted(EXPECTED - found)
        nonzero = [rc for rc in rcs if rc != 0]
        print("LEG" + str(num) + " " + name + " lost=" + str(len(missing)) + "/" + str(TOTAL) + " exit_codes=" + str(nonzero) + " cr=" + str(crs), flush=True)
        if missing:
            print("LEG" + str(num) + " missing " + str(missing), flush=True)
        return len(missing), nonzero
    except Exception as exc:
        print("LEG" + str(num) + " " + name + " ERROR " + repr(exc), flush=True)
        return None, None
    finally:
        shutil.rmtree(base, ignore_errors=True)


def main():
    repeat = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    legs = [
        (1, "raw-python", lambda base: leg_raw(base, [PY, "-c", RAW_PY])),
        (2, "raw-node", lambda base: leg_raw(base, [NODE, "-e", RAW_JS])),
        (3, "gate-python", lambda base: leg_gate(base, False)),
        (4, "gate-mixed", lambda base: leg_gate(base, True)),
    ]
    if sys.platform == "win32":
        legs.append((5, "append-handle", lambda base: leg_raw(base, [PY, "-c", RAW_WIN_APPEND])))
    totals = {num: 0 for num, _, _ in legs}
    ok = True
    for k in range(repeat):
        print("RUN " + str(k + 1) + "/" + str(repeat), flush=True)
        for num, name, fn in legs:
            lost, nonzero = run_one(num, name, fn)
            if lost is not None:
                totals[num] += lost
            if lost is None or nonzero:
                ok = False
            elif num in (3, 4) and lost > 0:
                ok = False
        if sys.platform != "win32":
            print("LEG5 skipped (not win32)", flush=True)
    for num, name, _ in legs:
        print("SUMMARY LEG" + str(num) + " " + name + " lost_total=" + str(totals[num]) + "/" + str(TOTAL * repeat), flush=True)
    print("RESULT " + ("PASS" if ok else "FAIL"), flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
