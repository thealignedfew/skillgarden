#!/usr/bin/env python3
"""Tests for scripts/host_publish_check.py, on made-up names. Run: python tests/test_host_publish_check.py"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(os.path.dirname(HERE), "scripts", "host_publish_check.py")
FAILS = []


def run(page_text, terms="\\bPat\\b|Quillfeather", extra=(), raw=None, env_terms=None):
    d = tempfile.mkdtemp()
    p = os.path.join(d, "page.html")
    with open(p, "wb") as fh:
        fh.write(raw if raw is not None else page_text.encode("utf-8"))
    args = [sys.executable, "-I", SCRIPT, p] + list(extra)
    env = dict(os.environ)
    env.pop("STAGECRAFT_SCRUB_TERMS", None)
    env["HOME"] = env["USERPROFILE"] = d                      # no ~/.stagecraft list
    tf = None
    if terms:
        tf = os.path.join(d, "terms.txt")
        with open(tf, "w", encoding="utf-8") as fh:
            fh.write("# test list\n" + terms + "\n")
        args += ["--terms", tf]
    r = subprocess.run(args, capture_output=True, text=True, env=env)
    after = open(p, "rb").read().decode("utf-8", "replace")
    shutil.rmtree(d, ignore_errors=True)   # patch 1: the test leaves no folder behind
    return r.returncode, r.stdout.strip().splitlines(), after


def check(name, cond, detail=""):
    if cond:
        print("ok   " + name)
    else:
        FAILS.append(name)
        print("FAIL %s %s" % (name, detail))


clean = "<!doctype html><html><head><title>t</title></head><body><p>hello</p><script>var a = 1;</script></body></html>"
rc, out, after = run(clean)
check("a clean page passes", rc == 0 and out and out[-1].startswith(("ok:", "note:")), (rc, out))

rc, out, after = run("<html><body><!-- Pat 2026-11-26: a ruling --><p>x</p><script>\n// Quillfeather wrote this\nvar a = 1;\n</script></body></html>")
check("owner comments are removed in place and the page passes", rc == 0 and "Pat" not in after and "Quillfeather" not in after and "var a = 1;" in after, (rc, out, after))
check("the removal is reported as a note, not a problem", any(l.startswith("note:") and "removed" in l for l in out), out)

rc, out, after = run("<html><body><script>var a = ;</script></body></html>")
check("a script that does not parse is refused", rc == 1 and any(l.startswith("refused:") and "does not parse" in l for l in out), (rc, out))

rc, out, after = run("<html><body><script>var a = 1;</script></body></html>", terms=None)
check("with no list of owner words the page is refused, not passed unscrubbed", rc == 1 and any("no list of the owner" in l for l in out), (rc, out))

rc, out, after = run("<html><body><script>var s = 'oops\n</script></body></html>")
check("a page whose comments cannot be read is refused with the reason", rc == 1 and any("cannot be checked" in l for l in out), (rc, out))

rc, out, after = run("<html><body><script>window.claude.use('db');</script></body></html>")
check("an unguarded window.claude call is a warning, not a refusal", rc == 0 and any(l.startswith("warning:") and "window.claude" in l for l in out), (rc, out))
rc, out, after = run("<html>\n<body>\n<script>\nvar a = 1;\nwindow.claude.use('db');\n</script></body></html>")
check("the unguarded call is named by its line and call (0.5.1)", any("line 5: window.claude.use" in l for l in out), (rc, out))
rc, out, after = run("<html><body>\n<!-- PB:SCRIPT -->\n<script>\nvar caps = { present: !!(window.claude && typeof window.claude.use === 'function') };\nasync function use(n) { return caps.present ? await window.claude.use(n) : null; }\n</script></body></html>")
check("the Stagecraft include's own script is not counted (0.5.1)", rc == 0 and not any("window.claude" in l for l in out), (rc, out))
rc, out, after = run("<html><body><script>if (window.claude && window.claude.use) { window.claude.use('db'); }</script></body></html>")
check("a guarded window.claude call draws no warning", rc == 0 and not any("window.claude" in l for l in out), (rc, out))

live = "<html><body><div data-artifact-header></div><script>var AH = { headless: false };</script></body></html>"
rc, out, after = run(live)
check("the live claude.ai header form gets a warning", rc == 0 and any("live claude.ai header" in l for l in out), (rc, out))
rc, out, after = run(live.replace("headless: false", "headless: true"))
check("the headless header form passes without a warning", rc == 0 and not any("header" in l for l in out), (rc, out))
rc, out, after = run("<html><body><p>no header at all</p></body></html>")
check("no header at all is fine on this host", rc == 0, (rc, out))

rc, out, after = run("", raw=b"")
check("an empty file is refused", rc == 1 and any("empty" in l for l in out), (rc, out))
rc, out, after = run("", raw=b"\xff\xfe\x00bad")
check("a file that is not UTF-8 is refused", rc == 1 and any("not UTF-8" in l for l in out), (rc, out))

rc, out, after = run("<html><body><script>var a = ;</script></body></html>", extra=["--no-node"])
check("--no-node skips the syntax check with a note", rc == 0 and any("skipped" in l for l in out), (rc, out))

rc, out, after = run("<html><body><p>Questions for Pat</p></body></html>")
check("a name in page text is a warning and the text is left as written", rc == 0 and "Questions for Pat" in after and any(l.startswith("warning:") and "outside comments" in l for l in out), (rc, out))

print("\n%s" % ("ALL PASSED" if not FAILS else "FAILED: " + ", ".join(FAILS)))
sys.exit(1 if FAILS else 0)
