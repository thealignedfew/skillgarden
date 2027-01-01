"""Reduced public candidate: the compile still builds a page from a JSON source with the new template, still refuses a file path on a
page, and the built page passes the two render checks (links, sort). Made-up names; a fresh folder in the system temp folder (or
PARLEY_TEST_TMP), removed at exit. Needs node and jsdom on NODE_PATH for the render part; without them it says RENDER SKIPPED.
Run:  python -I -B tests/tcompile_smoke.py"""
import atexit, json, os, shutil, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
COMPILE = os.path.join(HERE, "..", "scripts", "parley_compile.py")
tmp = tempfile.mkdtemp(prefix="parley_smoke_", dir=os.environ.get("PARLEY_TEST_TMP") or None)
atexit.register(shutil.rmtree, tmp, True)
ok = []


def check(name, cond, got=""):
    ok.append(bool(cond))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else " (got %s)" % (str(got)[-600:],)))


def card(i, opened, **k):
    q = {"id": "Q%d" % i, "codename": "#demo_card%d" % i, "title": "Demo question %d" % i, "topic": "Demo", "opened": opened,
         "ask": "Pick one for demo %d?" % i, "steps": ["Read the card", "Answer in the box"], "dflt": "If you do nothing: nothing changes.",
         "origin": {"who": "demo-session", "when": opened, "what": "A made-up card for the smoke test."}, "checked": opened + ": checked."}
    q.update(k)
    return q


src = {"seat": "demo-session", "reviewer": "a reviewer", "updated": "2025-01-15 09:00 UTC", "version": "1", "phase": "demo",
       "questions": [card(1, "2025-01-10 09:00 UTC"), card(2, "2025-01-14 09:00 UTC")],
       "artifacts": {"columns": ["title", "link"], "rows": [["A page", "https://claude.ai/artifact/demo"]]}}
own = os.path.join(tmp, "demo_PARLEY.json")
json.dump(src, open(own, "w", encoding="utf-8"))
out = os.path.join(tmp, "demo_PARLEY.html")
r = subprocess.run([sys.executable, "-I", "-B", COMPILE, "--own", own, "--out", out], capture_output=True, text=True)
check("the compile builds the page", r.returncode == 0 and os.path.exists(out), r.stdout + r.stderr)
page = open(out, encoding="utf-8").read() if os.path.exists(out) else ""
check("the built page carries the new template generation", 'content="2.18.1"' in page, page[:300])
check("the built page carries the Links menu", 'id="plinks"' in page)
bad = dict(src, questions=[card(3, "2025-01-14 09:00 UTC", ask="See C:\\work\\plan for it?")])
own2 = os.path.join(tmp, "bad_PARLEY.json")
json.dump(bad, open(own2, "w", encoding="utf-8"))
out2 = os.path.join(tmp, "bad_PARLEY.html")
r2 = subprocess.run([sys.executable, "-I", "-B", COMPILE, "--own", own2, "--out", out2], capture_output=True, text=True)
check("a file path on a card is still refused, nothing written", r2.returncode != 0 and not os.path.exists(out2), r2.stdout + r2.stderr)
node = shutil.which("node")
if node and os.environ.get("NODE_PATH"):
    for js in ("render_links.js", "render_sort.js"):
        r3 = subprocess.run([node, os.path.join(HERE, js), out], capture_output=True, text=True)
        last = (r3.stdout.strip().splitlines() or [""])[-1]
        check("the built page passes %s (%s)" % (js, last), r3.returncode == 0, r3.stdout + r3.stderr)
else:
    print("RENDER SKIPPED: node or NODE_PATH (jsdom) not found")
print("ALL PASS (%d)" % len(ok) if all(ok) else "FAILED %d of %d" % (ok.count(False), len(ok)))
sys.exit(0 if all(ok) else 1)
