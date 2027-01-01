"""The compile's checks for choices, copy boxes, alerts, stages and updates, and the compiled time. Made-up names; a fresh folder
in the system temp folder (or PARLEY_TEST_TMP), removed at exit. Run:  python -I -B tests/tcompile_checks.py"""
import atexit, json, os, re, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
COMPILE = os.path.join(HERE, "..", "scripts", "parley_compile.py")
tmp = tempfile.mkdtemp(prefix="parley_checks_", dir=os.environ.get("PARLEY_TEST_TMP") or None)
atexit.register(shutil.rmtree, tmp, True)
ok = []


def check(name, cond, got=""):
    ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else " (got %s)" % (str(got)[-700:],)))


def card(i, **k):
    q = {"id": "Q%d" % i, "codename": "#demo_card%d" % i, "title": "Demo question %d" % i, "topic": "Demo", "opened": "2025-01-14 09:00 UTC",
         "ask": "Pick one for demo %d?" % i, "steps": ["Read the card", "Answer in the box"], "dflt": "If you do nothing: nothing changes.",
         "origin": {"who": "demo-session", "when": "2025-01-14 09:00 UTC", "what": "A made-up card."}, "checked": "2025-01-14 09:00 UTC: checked."}
    q.update(k)
    return q


def build(name, questions):
    src = {"seat": "demo-session", "reviewer": "a reviewer", "updated": "2025-01-15 09:00 UTC", "version": "1", "questions": questions}
    own = os.path.join(tmp, name + ".json")
    json.dump(src, open(own, "w", encoding="utf-8"))
    out = os.path.join(tmp, name + ".html")
    r = subprocess.run([sys.executable, "-I", "-B", COMPILE, "--own", own, "--out", out, "--stale-days", "0"], capture_output=True, text=True)
    return r, out


def data_of(out):
    t = open(out, encoding="utf-8").read()
    i = t.index("const DATA = ") + len("const DATA = ")
    return json.loads(t[i:t.index(";\n", i)])


# 1. choices: a malformed list and numbered parts run together
r, out = build("choices", [card(1, choices=[{"id": "A", "ask": "First?", "options": [{"key": "x", "recommended": True}, {"key": "x", "recommended": True}]}, {"ask": "Second?", "options": "yesno"}]),
                           card(2, ask="Answer both. 1: yes or no on the first thing? 2: which of the two for the second?")])
check("CHOICES says repeated keys, two recommended and a part with no id", r.returncode == 0 and "option keys repeat" in r.stdout and "2 options are marked recommended" in r.stdout and "has no 'id'" in r.stdout, r.stdout)
check("QUESTION SHAPE names a question that runs numbered parts together", "QUESTION SHAPE demo-session:Q2" in r.stdout, r.stdout)
# 2. an alert without its fired time is refused, nothing written
r, out = build("alert", [card(3, alert={"id": "A1", "kind": "limit", "why": "A limit is about to run out."})])
check("ALERT INCOMPLETE refuses an alert with no fired time, exit 3, nothing written", r.returncode == 3 and "ALERT INCOMPLETE" in r.stdout and not os.path.exists(out), r.stdout)
r, out = build("alert_ok", [card(4, alert={"id": "A1", "kind": "limit", "fired": "2025-01-14 09:05 UTC", "why": "A limit is about to run out."})])
check("a complete alert compiles", r.returncode == 0 and os.path.exists(out), r.stdout + r.stderr)
# 3. a control character in a list of copy boxes is refused
r, out = build("paste", [card(5, paste=[{"text": "echo one", "label": "First"}, {"text": "echo \x07two"}])])
check("PASTE CONTROL refuses a control character in the second box of a list", r.returncode == 3 and "PASTE CONTROL" in r.stdout and not os.path.exists(out), r.stdout)
# 4. a step's copy box may hold a path; a command inside a sentence is warned
r, out = build("boxes", [card(6, steps=[[1, "Run this:", {"text": "python -I scripts/run.py --in C:/work/data", "where": "a terminal"}]], ask="Shall I go ahead?"),
                         card(7, ask="Can you run python -I scripts/check.py --all and tell me?")])
check("a step's copy box holding a path is not a LINK", r.returncode == 0 and "LINK" not in r.stdout, r.stdout)
check("COMMAND INLINE names the command written inside a sentence", "COMMAND INLINE demo-session:Q7 ask" in r.stdout, r.stdout)
# 5. updates written as pairs or stamped strings are read as objects
r, out = build("pairs", [card(8, updates=[["2025-01-14 09:30 UTC", "Second note"], "2025-01-14 09:10 UTC: first note"])])
ups = data_of(out)["questions"][0]["updates"] if os.path.exists(out) else None
check("UPDATE SHAPE reads a pair and a stamped string as {when, text}", r.returncode == 0 and "UPDATE SHAPE" in r.stdout
      and ups == [{"when": "2025-01-14 09:30 UTC", "text": "Second note"}, {"when": "2025-01-14 09:10 UTC", "text": "first note"}], (r.stdout, ups))
# 6. stages and a yes or no in two rows
r, out = build("stages", [card(9, stage="waiting"), card(10, stage="completed", status="open"),
                          card(11, items={"columns": ["Pick", "Meaning"], "rows": [["yes", "go"], ["no", "stop"]]})])
check("STAGE UNKNOWN for a stage the page does not know", "STAGE UNKNOWN demo-session:Q9" in r.stdout, r.stdout)
check("STAGE AND STATUS DIFFER when they name different states", "STAGE AND STATUS DIFFER demo-session:Q10" in r.stdout, r.stdout)
check("YESNO ROWS for a yes row and a no row", "YESNO ROWS demo-session:Q11" in r.stdout, r.stdout)
# 7. the compiled time is kept when nothing changed, and moves when the data does
r1, out = build("stamp", [card(12)])
c1 = data_of(out)
r2, out = build("stamp", [card(12)])
c2 = data_of(out)
check("the same sources keep the same compiled time and key", c1.get("compiled") and c1.get("compiled") == c2.get("compiled") and c1.get("compiled_key") == c2.get("compiled_key"), (c1.get("compiled"), c2.get("compiled")))
r3, out = build("stamp", [card(12, ask="A changed question?")])
c3 = data_of(out)
check("changed data gives a new compiled key, and the time is in UTC", c3.get("compiled_key") != c1.get("compiled_key") and re.match(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2} UTC$", str(c3.get("compiled"))), (c3.get("compiled"), c3.get("compiled_key")))
print("ALL PASS (%d)" % len(ok) if all(ok) else "FAILED %d of %d" % (ok.count(False), len(ok)))
sys.exit(0 if all(ok) else 1)
