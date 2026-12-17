#!/usr/bin/env python3
"""Tests for the older-header part of scripts/inject_stagecraft.py (0.5.1). Run: python tests/test_inject_older_header.py

Stagecraft replaces the older artifact header of the parley skill. Before 0.5.1 it removed the WHOLE style block and the WHOLE script block that held the older
header, so a page whose own CSS or code shared those blocks lost them without a word. Now it takes out only the header's own rules and code, keeps the page's own,
says what it removed and kept, and refuses (changing nothing) when the two cannot be told apart. Every page here is made up; no name of a person appears.
"""
import contextlib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts"))
WORK = tempfile.mkdtemp(prefix="sc_oldhdr_")
for k, v in (("HOME", "home"), ("USERPROFILE", "home"), ("STAGECRAFT_HOME", "home/.stagecraft"), ("STAGECRAFT_GATE_LOG", "home/gate.log"), ("XDG_CONFIG_HOME", "home/.config"),
             ("APPDATA", "home/AppData"), ("LOCALAPPDATA", "home/AppData/Local")):
    os.environ[k] = os.path.join(WORK, v)
os.environ.pop("STAGECRAFT_SNIPPET", None)
import inject_stagecraft as I  # noqa: E402

FAILS, N = [], [0]


def check(name, ok, detail=""):
    N[0] += 1
    if not ok:
        FAILS.append(name)
        print("FAIL %s %s" % (name, detail))
    else:
        print("ok   %s" % name)


HDR_RULES = '''/* OLD-HEADER-RULE-MARK */
:root[data-ws="orange"] { --accent: #b34a00; }
@media (prefers-color-scheme: dark) { :root[data-ws="orange"] { --accent: #ff9a4d; } }
.themepick { color: var(--muted); }
html, body { background: var(--oldhdr-bg); color: var(--fg); }
.ah { display: flex; }
.ah b { font-weight: 600; }
.ah-rail { position: fixed; }
.ah-rail .lv button[aria-pressed="true"] { font-weight: 700; }
@media (max-width: 1140px) { .ah-rail { position: static; } }
html[data-railpos="top"] .ah-rail { top: 0; }
body[data-lvl="0"] .l1, body[data-lvl="0"] .l2 { display: none; }
'''
PAGE_RULES = '''/* PAGE-RULE-MARK */
.card { color: red; }
:root { --page-token: 1; }
html, body { margin: 0; }
@media (min-width: 900px) { .card { color: blue; } }
'''
HDR_BOX = '<div class="ah" id="ah"><b>OLDBOX-MARK</b></div>\n<div class="ah-rail" id="ah-rail"><input type="range"></div>\n'
AH_OBJ = 'var AH = { seat: "TESTSEAT", session: "s-1", home: "home-one", headless: false, questions: "", published: "2026-01-02 03:04" };\n'
# the header's own function; it holds a regular expression with quote marks in it, so a scanner that reads quotes inside a regex goes wrong
HDR_FN = '(function () {\n  var rail = document.getElementById("ah-rail"); var re = /["\']/g; var s = "a}b"; if (rail) { rail.hidden = re.test(s); }\n})();\n'


def page(style_page="", script_before="", script_after="", second_script=""):
    st = "<style>\n" + HDR_RULES + style_page + "</style>\n"
    sc = "<script>\n" + script_before + AH_OBJ + HDR_FN + script_after + "</script>\n"
    return "<!doctype html>\n<html><head><meta charset=\"utf-8\"><title>t</title>\n" + st + "</head>\n<body>\n" + HDR_BOX + '<h1 id="mine">Mine</h1>\n' + sc + second_script + "</body></html>\n"


def run(text, name="p.html"):
    path = os.path.join(WORK, name)
    open(path, "wb").write(text.encode("utf-8"))
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = I.main([path, "--seat", "TESTSEAT", "--session", "s-1", "--key", "k"])
    return rc, open(path, "rb").read().decode("utf-8"), out.getvalue() + err.getvalue()


def node_ok(text):
    node = shutil.which("node")
    if not node:
        return None
    for i, m in enumerate(re.finditer(r"<script\b(?![^>]*\bsrc=)[^>]*>(.*?)</script>", text, re.S)):
        p = os.path.join(WORK, "chk_%d.js" % i)
        open(p, "wb").write(m.group(1).encode("utf-8"))
        r = subprocess.run([node, "--check", p], capture_output=True)
        if r.returncode:
            return r.stderr.decode("utf-8", "replace")[:200]
    return True


# 1. the older header and nothing else: the blocks go whole, as before
src = page()
rc, out, msg = run(src)
check("header only: injected", rc == 0 and 'data-playbook' in out, msg)
check("header only: the older header is gone", 'OLDBOX-MARK' not in out and "var AH" not in out and "OLD-HEADER-RULE-MARK" not in out and ".ah-rail { position: fixed; }" not in out)
check("header only: its author values are carried", '"seat": "TESTSEAT"' in out)
check("header only: it says it removed both blocks whole", "style block: removed whole" in msg and "script block: removed whole" in msg, msg)
check("header only: the page's own heading stays", '<h1 id="mine">Mine</h1>' in out)

# 2. the page's own CSS shares the style block (the defect)
rc, out, msg = run(page(style_page=PAGE_RULES))
check("shared style: injected", rc == 0, msg)
for frag in (".card { color: red; }", ":root { --page-token: 1; }", "html, body { margin: 0; }", "@media (min-width: 900px) { .card { color: blue; } }", "PAGE-RULE-MARK"):
    check("shared style: kept %r" % frag, frag in out)
for frag in (".ah-rail { position: fixed; }", "OLD-HEADER-RULE-MARK", "html, body { background: var(--oldhdr-bg); color: var(--fg); }", ':root[data-ws="orange"] { --accent: #b34a00; }', 'html[data-railpos="top"] .ah-rail { top: 0; }'):
    check("shared style: removed %r" % frag, frag not in out)
check("shared style: it says what it kept", "kept the page's own" in msg and ".card" in msg, msg)

# 3. the page's own code shares the script block, before and after the header (the defect)
rc, out, msg = run(page(script_before="var BEFORE_MARK = 2;\n", script_after="(function () { window.AFTER_MARK = 3; })();\nvar TAIL_MARK = 4;\n"))
check("shared script: injected", rc == 0, msg)
check("shared script: the page's code before and after is kept", all(x in out for x in ("BEFORE_MARK", "AFTER_MARK", "TAIL_MARK")), msg)
check("shared script: the header's object and function are gone", "var AH" not in out and 'getElementById("ah-rail")' not in out)
check("shared script: its author values are carried", '"seat": "TESTSEAT"' in out)
check("shared script: it says what it kept", "script block: removed the older header" in msg and "kept the page's own code" in msg, msg)
nk = node_ok(out)
check("shared script: every inline script still parses (node --check)", nk is not False and nk is not None and nk is True or nk is None, str(nk))

# 3b. the page's code is a second function right after the header's: the older injector took both as the header (the Soundboard's case)
rc, out, msg = run(page(script_after="(function () { window.SECOND_FN_MARK = 5; })();\n"))
check("a second function after the header's: injected and kept", rc == 0 and "SECOND_FN_MARK" in out and "var AH" not in out, msg)

# 4. page code that uses AH cannot keep working without the header's object: refuse, change nothing
src = page(script_after="console.log(AH.seat);\n")
rc, out, msg = run(src)
check("page code uses AH: refused, nothing changed", rc == 1 and out == src and "uses AH" in msg, msg)

# 5. an at-rule that mixes the header's rules and the page's: refuse, change nothing
src = page(style_page="@media (min-width: 100px) { .ah { color: red; } .card { color: blue; } }\n")
rc, out, msg = run(src)
check("mixed @media: refused, nothing changed", rc == 1 and out == src and "both the older header's rules and other rules" in msg, msg)

# 6. a script that has var AH but not the header's function after it: refuse, change nothing
src = page().replace(HDR_FN, "(function () { window.NOT_THE_HEADER = 1; })();\n")
rc, out, msg = run(src)
check("an unrelated function after var AH: refused, nothing changed", rc == 1 and out == src and "never mentions ah-rail" in msg, msg)

# 7. the style block mentions .ah-rail but holds none of the header's rules: refuse
src = page().replace(HDR_RULES, "/* mine */\n.note .ah-rail-note { color: red; }\n")
rc, out, msg = run(src)
check("style with none of the header's own rules: refused, nothing changed", rc == 1 and out == src, msg)

# 8. the second run on a repaired page changes nothing
rc, out, msg = run(page(style_page=PAGE_RULES, script_before="var BEFORE_MARK = 2;\n"))
path = os.path.join(WORK, "p.html")
rc2 = io.StringIO()
with contextlib.redirect_stdout(rc2), contextlib.redirect_stderr(rc2):
    r2 = I.main([path, "--seat", "TESTSEAT", "--session", "s-1", "--key", "k"])
check("a second run changes nothing", r2 == 0 and open(path, "rb").read().decode("utf-8") == out and "unchanged" in rc2.getvalue(), rc2.getvalue())

# 9. the scanner: strings, comments, regular expressions and divisions
j = I.js_match
t = 'f(a, "x)", /[)]\\//g, b / 2, `t)`, /* ) */ c)'
check("js_match skips strings, regex literals, templates and comments", j(t, 1) == len(t) - 1, str(j(t, 1)))
check("js_match returns -1 when a bracket never closes", j("(a, b", 0) == -1)

print("\n%d checks, %d failed" % (N[0], len(FAILS)))
shutil.rmtree(WORK, ignore_errors=True)
print("ALL PASSED" if not FAILS else "FAILED: " + ", ".join(FAILS))
sys.exit(1 if FAILS else 0)
