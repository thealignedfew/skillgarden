#!/usr/bin/env python
# govern_posttick_test.py  hand-fed stdin test of govern_posttick.py.
# Feeds the hook a Stop-event JSON for a fake session and checks, per case: exit 0, empty stdout and stderr, the hook's own time
# under 200 ms (the figure on its log line: its imports and work, not the Python start, which is measured once and printed apart;
# a miss is a FAIL and the line names the process count and CPU load; there is no SKIP since 0.3.3), and the one log line the
# hook writes in --dry --log-all mode. Three more cases (0.3.3) load the hook as a module: the parent-chain walk gives the
# same claude.exe as the snapshot walk when it reads every hop (and the hook's own answer always equals the snapshot walk's), the
# snapshot answers when a hop cannot be read, and a process whose parent has exited
# has no ancestor. And a turn end with no tick state loads none of subprocess, ctypes or datetime.
# Cases: tick just written, human turn (old tick), absent state file, stopped, last_tick null, govern.json enabled false,
# govern.stop present, already trimmed for this tick, and one real detached spawn of a harmless probe command to prove the
# child outlives the hook. Nothing is trimmed, and everything (settings, log, state) lives in a temp folder.
import sys
import os
import json
import time
import tempfile
import subprocess
import datetime
import shutil
import re
import statistics
import importlib.util

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "govern_posttick.py")
PY = sys.executable
fails = 0
def env_num(name, default):
    # a malformed or non-finite value is a usage error, not a silently disabled check
    import math
    try:
        v = float(os.environ.get(name, str(default)))
        if not math.isfinite(v) or v <= 0:
            raise ValueError
        return v
    except ValueError:
        print("govern_posttick_test: %s must be a positive number" % name)
        sys.exit(2)


HARD_MS = 2500   # a hook that spawns a child must not wait for it (the probe child sleeps 3 s): past this it is a FAIL on any machine


def load_figure():
    # the process count and the CPU busy share over a quarter second, for a line that missed its time limit
    try:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.windll.kernel32
        arr = (wintypes.DWORD * 8192)()
        got = wintypes.DWORD()
        procs = got.value // 4 if ctypes.windll.psapi.EnumProcesses(arr, ctypes.sizeof(arr), ctypes.byref(got)) else -1

        def times():
            ft = [wintypes.FILETIME() for _ in range(3)]
            k32.GetSystemTimes(*[ctypes.byref(f) for f in ft])
            return [(f.dwHighDateTime << 32) | f.dwLowDateTime for f in ft]
        a = times()
        time.sleep(0.25)
        b = times()
        idle, total = b[0] - a[0], (b[1] - a[1]) + (b[2] - a[2])
        cpu = 100.0 * (total - idle) / total if total else -1
        return "load: %d processes, CPU %.0f%% busy" % (procs, cpu)
    except Exception as e:
        return "load: unreadable (%s)" % type(e).__name__


def python_start_ms():
    # the bare interpreter start, the part of each call that is not the hook's own; the median of three
    walls = []
    for _ in range(3):
        a = time.perf_counter()
        subprocess.run([PY, "-I", "-c", "pass"], capture_output=True)
        walls.append((time.perf_counter() - a) * 1000)
    return statistics.median(walls)


# the hook's own work must take under 200 ms; RAMGOVERN_TEST_MAX_MS changes the limit
MAX_MS = env_num("RAMGOVERN_TEST_MAX_MS", 200)
START_MS = python_start_ms()
print("python start (python -I -c pass, median of 3): %.0f ms; the limit below applies to the hook's own time" % START_MS)
tmp = tempfile.mkdtemp(prefix="posttick_test_")
import atexit
atexit.register(lambda: shutil.rmtree(tmp, ignore_errors=True))   # removed on every way out, an exception included
kw = os.path.join(tmp, "ticks")
os.makedirs(kw)
log_path = os.path.join(tmp, "govern.log")
base_cfg = {"enabled": True, "posttick_window_seconds": 120, "log_path": log_path}


def gov_dir(name, enabled=True, stop=False, trimmed=None):
    d = os.path.join(tmp, "gov_" + name)
    os.makedirs(d, exist_ok=True)
    cfg = dict(base_cfg)
    cfg["enabled"] = enabled
    json.dump(cfg, open(os.path.join(d, "govern.json"), "w"))
    if stop:
        open(os.path.join(d, "govern.stop"), "w").write("{}")
    if trimmed:
        json.dump(trimmed, open(os.path.join(d, "posttick.state.json"), "w"))
    return d


DEFAULT_GOV = gov_dir("default")


def now_iso(offset_s=0):
    return (datetime.datetime.now() + datetime.timedelta(seconds=offset_s)).isoformat(timespec="seconds")


def run(case, state, expect, gov=None, extra=None, wait_file=None, raw_sid=None):
    global fails
    sid = raw_sid if raw_sid is not None else "testcase-" + case
    if state is not None and raw_sid is None:
        json.dump(state, open(os.path.join(kw, sid + ".json"), "w"))
    args = [PY, "-I", HOOK, "--state-dir", kw, "--log-all", "--govern-dir", gov or DEFAULT_GOV]
    args += extra if extra is not None else ["--dry"]
    ev = json.dumps({"session_id": sid, "transcript_path": "C:\\x\\" + sid + ".jsonl", "hook_event_name": "Stop"})
    t0 = time.perf_counter()
    r = subprocess.run(args, input=ev, capture_output=True, text=True)
    ms = (time.perf_counter() - t0) * 1000
    lines = open(log_path, encoding="ascii", errors="replace").read().splitlines() if os.path.exists(log_path) else []
    key = "none" if raw_sid is not None else sid[:24]
    last = [ln for ln in lines if "session " + key in ln][-1:] or [""]
    expects = expect if isinstance(expect, tuple) else (expect,)
    ok = (r.returncode == 0 and r.stdout == "" and r.stderr == "" and any(e in last[0] for e in expects))   # the logic; the time limit is judged below
    note = ""
    if wait_file:
        for _ in range(240):     # a loaded machine can take tens of seconds to start the child; poll up to 60 s
            if os.path.exists(wait_file):
                break
            time.sleep(0.25)
        present = os.path.exists(wait_file)
        ok = ok and present
        note = " child-wrote-file=%s" % present
    m = re.search(r"; (\d+) ms$", last[0])
    own = float(m.group(1)) if m else None
    if own is None:
        ok = False
        note += " (no own-time figure on the log line)"
    verdict = "PASS" if ok else "FAIL"
    if ok and wait_file and ms >= HARD_MS:
        verdict = "FAIL"; fails += 1
        note += " (the hook took %.0f ms with a child that sleeps 3 s: it waited for its child; hard limit %.0f ms)" % (ms, HARD_MS)
    elif ok and own >= MAX_MS:
        verdict = "FAIL"; fails += 1
        note += " (own time %.0f ms, limit %.0f ms; %s)" % (own, MAX_MS, load_figure())
    elif not ok:
        fails += 1
    print("%s  %-22s exit=%d out=%d err=%d own %s ms, wall %.0f ms%s | %s" % (verdict, case, r.returncode, len(r.stdout),
          len(r.stderr), "?" if own is None else "%.0f" % own, ms, note, last[0][:150]))


good = {"stopped": False, "last_tick": now_iso(-3)}
# under a Claude Code session the hook finds its claude.exe and would trim it; from a plain terminal it finds none
run("tick-just-written", good, ("WOULD TRIM claude pid", "no claude.exe ancestor found"))
run("human-turn-old-tick", {"stopped": False, "last_tick": now_iso(-2400)}, "outside the 120 s window")
run("absent-state-file", None, "state absent or unreadable")
run("stopped", {"stopped": True, "last_tick": now_iso(-3)}, "stopped is true")
run("last-tick-null", {"stopped": False, "last_tick": None}, "last_tick null")
run("govern-disabled", good, "enabled not true", gov=gov_dir("disabled", enabled=False))
run("govern-stop-present", good, "govern.stop present", gov=gov_dir("stop", stop=True))
run("already-trimmed", good, "already trimmed for this tick",
    gov=gov_dir("trimmed", trimmed={"testcase-already-trimmed": good["last_tick"]}))
probe = os.path.join(tmp, "probe.txt")
run("real-detached-spawn", dict(good, last_tick=now_iso(-2)), "SPAWNED", gov=gov_dir("spawn"),
    extra=["--spawn-probe", probe], wait_file=probe)

# 0.2.3: a session id that is not a plain file name is refused before any path is built, and a probe path with a quote in it
# reaches the child as data, not as script text
outside = os.path.join(tmp, "outside.json")
json.dump(good, open(outside, "w"))
run("separator-in-session-id", good, "characters a file name cannot take", raw_sid="..\\outside")
quoted = os.path.join(tmp, "probe'quote.txt")
run("probe-path-with-quote", dict(good, last_tick=now_iso(-2)), "SPAWNED", gov=gov_dir("spawn2"),
    extra=["--spawn-probe", quoted], wait_file=quoted)

# 0.2.3: the hook reads "enabled" by the same rule as the engine: true or the text true goes on, the text yes does not
run("enabled-as-text-true", good, ("WOULD TRIM claude pid", "no claude.exe ancestor found"), gov=gov_dir("texttrue", enabled="true"))
run("enabled-as-text-yes", good, "enabled not true", gov=gov_dir("textyes", enabled="yes"))



# 0.3.3: the claude.exe ancestor, by the parent chain and by the snapshot, in this test's own process
def check(case, ok, detail):
    global fails
    if not ok:
        fails += 1
    print("%s  %-22s %s" % ("PASS" if ok else "FAIL", case, detail))


try:
    spec = importlib.util.spec_from_file_location("posttick_hook", HOOK)
    hook = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(hook)
    chain_fn, snap_fn = hook.chain_ancestor, hook.snapshot_ancestor
except Exception as e:
    hook = chain_fn = snap_fn = None
    check("chain-walk-present", False, "the hook has no chain_ancestor and snapshot_ancestor (%s)" % type(e).__name__)
if hook is not None:
    c, s = chain_fn(), snap_fn()
    p0, which0 = hook.claude_ancestor()
    # None from the chain means a hop could not be read (some shells start processes the chain cannot open); the hook then asks
    # the snapshot, so its own answer must still equal the snapshot's. Only a chain that read every hop must match the snapshot.
    check("ancestor-equals-snapshot", p0 == s and (c is None or c == s),
          "answer %s via %s; chain %s, snapshot %s (0 means no claude.exe above this process, None a hop the chain could not read)"
          % (p0, which0, c, s))
    hook.chain_ancestor = lambda: None   # a hop that cannot be read
    p, which = hook.claude_ancestor()
    hook.chain_ancestor = chain_fn
    check("unreadable-hop-fallback", (p, which) == (s, "snapshot"), "answer %s via %s, snapshot alone %s" % (p, which, s))
    # a process whose parent has exited: the chain cannot open the parent, and the snapshot finds no claude.exe either
    orphan_out = os.path.join(tmp, "orphan.txt")
    code = ("import importlib.util,sys,time,os\n"
            "time.sleep(1.5)\n"
            "s=importlib.util.spec_from_file_location('h',sys.argv[1]);h=importlib.util.module_from_spec(s);s.loader.exec_module(h)\n"
            "open(sys.argv[2],'w').write('%s %s' % h.claude_ancestor())\n")
    launcher = ("import subprocess,sys\n"
                "subprocess.Popen([sys.executable,'-I','-B','-c',sys.argv[1],sys.argv[2],sys.argv[3]],creationflags=0x08000000|0x00000200,"
                "stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,close_fds=True)\n")
    subprocess.run([PY, "-I", "-B", "-c", launcher, code, HOOK, orphan_out], capture_output=True)
    for _ in range(80):
        if os.path.exists(orphan_out) and open(orphan_out).read():
            break
        time.sleep(0.25)
    got = open(orphan_out).read() if os.path.exists(orphan_out) else "nothing written"
    check("orphan-has-no-ancestor", got.split(" ")[0] == "0", "the orphan's answer: %s" % got)

# 0.3.3: a turn end with no tick state (most of them) loads none of the modules only a trim needs; -X importtime lists every
# import on stderr (this is the one case where the hook's stderr is not empty: the interpreter writes it, not the hook)
ev = json.dumps({"session_id": "testcase-lazy", "hook_event_name": "Stop"})
r = subprocess.run([PY, "-I", "-X", "importtime", HOOK, "--state-dir", kw, "--govern-dir", DEFAULT_GOV], input=ev,
                   capture_output=True, text=True)
loaded = sorted({ln.rsplit("|", 1)[-1].strip() for ln in r.stderr.splitlines()} & {"subprocess", "ctypes", "datetime"})
check("noop-imports-lazy", r.returncode == 0 and r.stdout == "" and not loaded,
      "modules a trim needs, loaded on a turn end with no tick state: %s" % (", ".join(loaded) or "none"))

shutil.rmtree(tmp, ignore_errors=True)
print("govern_posttick_test: %d failed" % fails)
if fails:
    print("govern_posttick_test: %d FAILED" % fails)
    sys.exit(1)
print("govern_posttick_test: ALL PASSED")
sys.exit(0)
