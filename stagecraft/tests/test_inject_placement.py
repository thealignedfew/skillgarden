#!/usr/bin/env python3
"""Tests for where scripts/inject_stagecraft.py puts its block (0.5.2). Run: python tests/test_inject_placement.py

Before 0.5.2 the injector took the first <body ...> and the last </body> it could find in the page TEXT. A page whose only <body> sat inside a JavaScript string
(a script that builds an iframe: fr.srcdoc = '<!doctype html><html><head></head><body>' + ...) got Stagecraft's block inside that string, and the page's own script
no longer ran; nothing warned. Now the injector chooses its places only in the page's real markup (never inside a script, a style, a comment, a textarea, an iframe or a
template), and after injecting it checks that every other script, and the content of every template, textarea and iframe, is byte for byte what it was, else it writes nothing.
Every page here is made up. The plain-text checks (str.find, a regular expression over a fixture that has no </script> inside a string) do not use the injector's own page
reader, so a fault in that reader cannot hide itself.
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
WORK = tempfile.mkdtemp(prefix="sc_place_")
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


def run(text, name="p.html"):
    path = os.path.join(WORK, name)
    open(path, "wb").write(text.encode("utf-8"))
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rc = I.main([path, "--seat", "TESTSEAT", "--session", "s-1", "--key", "k"])
    return rc, open(path, "rb").read().decode("utf-8"), out.getvalue() + err.getvalue()


def plain_scripts(text):
    """Script texts by a plain regular expression; valid only for fixtures that have no </script> inside a string."""
    return [m.group(1) for m in re.finditer(r"<script\b(?![^>]*\bsrc=)[^>]*>(.*?)</script>", text, re.S)]


def node_all(text):
    """True when every script of the page passes node --check, None when node is not installed, else the first error."""
    node = shutil.which("node")
    if not node:
        return None
    for i, s in enumerate(plain_scripts(text)):
        p = os.path.join(WORK, "chk_%d.js" % i)
        open(p, "wb").write(s.encode("utf-8"))
        r = subprocess.run([node, "--check", p], capture_output=True)
        if r.returncode:
            return r.stderr.decode("utf-8", "replace")[:200]
    return True


OWN_SCRIPT = ("<script>\nvar tpl = '<!doctype html><html><head></head><body>' + 'X' + '</body></html>';\n"
              "var more = \"</head><body class='b'>\";\nwindow.MINE = tpl + more;\n</script>\n")
PAGE_A = '<title>t</title>\n<meta charset="utf-8">\n<style>.x{color:red}</style>\n<h1 id="mine">Mine</h1>\n' + OWN_SCRIPT


def untouched(rc, out, msg, src, tag):
    check(tag + ": refused (exit 1)", rc == 1, msg)
    check(tag + ": the page was not changed", out == src)


# 1. the page of the defect: its only <body> and </head> are inside a script string
rc, out, msg = run(PAGE_A)
check("string body: injected", rc == 0 and "data-playbook" in out, msg)
check("string body: the page's own script is byte for byte what it was", plain_scripts(PAGE_A)[0] in plain_scripts(out), msg)
check("string body: no Stagecraft mark inside the page's own script", all("PB:" not in s and "data-playbook" not in s for s in plain_scripts(out) if "window.MINE" in s))
a = out.find("<!-- PB:STYLE -->")
check("string body: the style and header go after the leading tags, before the page's content", out.find("<style>.x{color:red}</style>") < a < out.find('<h1 id="mine">'), msg)
check("string body: the script goes after the page's own script (no real </body>)", out.find("<!-- PB:SCRIPT -->") > out.find("window.MINE"))
check("string body: it says where it put the block", "leading title, meta, link and style tags" in msg, msg)
nd = node_all(out)
check("string body: every script of the result passes node --check", nd in (True, None), nd)
rc2, out2, msg2 = run(out, "p_again.html")
check("string body: a second run changes nothing", rc2 == 0 and out2 == out and "unchanged" in msg2, msg2)

# 2. tag-looking text in a comment, a textarea, a style, a template and an iframe is no tag
traps = {
    "comment": "<!-- <body> </head> </body> -->\n",
    "textarea": "<textarea><body> </head> </body></textarea>\n",
    "style": "<style>.q::after{content:\"<body></head></body>\"}</style>\n",
    "template": "<template id=\"t\"><body><p>in</p></body><script>var inTpl = 1;</script></template>\n",
    "iframe": "<iframe srcdoc=\"x\"><body></head></body></iframe>\n",
}
for nm, trap in traps.items():
    src = "<title>t</title>\n" + trap + '<h1 id="mine">Mine</h1>\n<script>var own = 1;</script>\n'
    rc, out, msg = run(src, "trap_%s.html" % nm)
    check("%s: injected" % nm, rc == 0 and "data-playbook" in out, msg)
    check("%s: the trap text is byte for byte what it was" % nm, trap in out)
    ms = out.find("<!-- PB:STYLE -->")
    check("%s: the block is not inside the trap" % nm, ms >= 0 and not (out.find(trap) < ms < out.find(trap) + len(trap)), msg)
    check("%s: the page's own script stays" % nm, "<script>var own = 1;</script>" in out)

# 3. a real </head> and a </head> in a string: the block goes after the real one
src = "<!doctype html><html><head><title>t</title>\n<script>var s = \"</head><body>\";</script>\n</head>\n<h1 id=\"mine\">Mine</h1>\n"
rc, out, msg = run(src, "head_only.html")
check("real head end: injected", rc == 0, msg)
check("real head end: the block starts right after the real </head>", "</head>\n<!-- PB:STYLE -->" in out, msg)
check("real head end: the string is untouched", '<script>var s = "</head><body>";</script>' in out)

# 4. a normal page keeps its places; a </body> inside a script string after the real one is not chosen
src = "<!doctype html><html><head><title>t</title></head>\n<body>\n<h1 id=\"mine\">Mine</h1>\n</body>\n<script>var h = '</body></html>';</script>\n</html>\n"
rc, out, msg = run(src, "normal.html")
check("normal page: injected", rc == 0, msg)
check("normal page: the style and header go right after <body>", "<body>\n<!-- PB:STYLE -->" in out, msg)
check("normal page: the script goes before the real </body>", out.find("<!-- PB:SCRIPT -->") < out.find("</body>\n<script>var h"), msg)
check("normal page: the string is untouched", "<script>var h = '</body></html>';</script>" in out)

# 5. a page that cannot be read safely is refused, nothing written
src = "<title>t</title>\n<h1>Mine</h1>\n<script>var a = 1;\n"
rc, out, msg = run(src, "unclosed_script.html")
untouched(rc, out, msg, src, "script that never closes")
check("script that never closes: the message says why", "never closes" in msg, msg)
src = "<title>t</title>\n<!-- a comment that never closes\n<h1>Mine</h1>\n"
rc, out, msg = run(src, "unclosed_comment.html")
untouched(rc, out, msg, src, "comment that never closes")

# 6. the check after injecting: a place inside a script string (the old behaviour, forced) is caught and nothing is written
real_place = I.place


def old_place(text):
    b = re.search(r"<body[^>]*>", text, re.I)
    e = text.lower().rfind("</body>")
    return b.end(), (e if e >= 0 else None), "forced old behaviour"


I.place = old_place
try:
    rc, out, msg = run(PAGE_A, "forced_old.html")
finally:
    I.place = real_place
untouched(rc, out, msg, PAGE_A, "forced place inside a script string")
check("forced place inside a script string: the message says byte for byte", "byte for byte" in msg, msg)

# 7. the older header together with the defect's page shape: its blocks go, the page's own script stays whole
HDR_STYLE = ('<style>\n:root[data-ws="orange"] { --accent: #b34a00; }\n.ah { display: flex; }\n.ah-rail { position: fixed; }\n'
             'html[data-railpos="top"] .ah-rail { top: 0; }\n</style>\n')
HDR_BOX = '<div class="ah" id="ah"><b>OLDBOX-MARK</b></div>\n<div class="ah-rail" id="ah-rail"><input type="range"></div>\n'
HDR_SCRIPT = ('<script>\nvar AH = { seat: "TESTSEAT", session: "s-1", home: "home-one", headless: false, questions: "", published: "2026-01-02 03:04" };\n'
              '(function () {\n  var rail = document.getElementById("ah-rail"); if (rail) { rail.hidden = false; }\n})();\n</script>\n')
src = '<title>t</title>\n<meta charset="utf-8">\n' + HDR_STYLE + HDR_BOX + '<h1 id="mine">Mine</h1>\n' + OWN_SCRIPT + HDR_SCRIPT
rc, out, msg = run(src, "old_header_string_body.html")
check("older header and string body: injected", rc == 0 and "data-playbook" in out, msg)
check("older header and string body: the older header is gone", "OLDBOX-MARK" not in out and "var AH" not in out and ".ah-rail { position: fixed; }" not in out)
check("older header and string body: the page's own script is byte for byte what it was", plain_scripts(OWN_SCRIPT)[0] in plain_scripts(out))
check("older header and string body: no Stagecraft mark inside the page's own script", all("PB:" not in s for s in plain_scripts(out) if "window.MINE" in s))
check("older header and string body: its author values are carried", '"seat": "TESTSEAT"' in out)
nd = node_all(out)
check("older header and string body: every script passes node --check", nd in (True, None), nd)

# 8. the older header that is only text inside a script string is not an older header
src = '<title>t</title>\n<h1 id="mine">Mine</h1>\n<script>var h = \'<div id="ah"></div><div id="ah-rail"></div>\'; var NOT_HEADER = 1;</script>\n'
rc, out, msg = run(src, "fake_old_header.html")
check("header-looking text in a string: no older header is found, the page gets Stagecraft", rc == 0 and "data-playbook" in out and "removed the older header" not in msg, msg)
check("header-looking text in a string: the script is untouched", "<script>var h = '<div id=\"ah\"></div><div id=\"ah-rail\"></div>'; var NOT_HEADER = 1;</script>" in out)

# 9. the page reader on its own
H = I.HtmlMap("<!-- <body> --><textarea><body></textarea><template><template><body></template><body></template><BODY class=\"a>b\" data-x='>'>"
              "<script>var s = '<body>';</SCRIPT ><p title=\"a>b\">x</p></body>")
starts = [t[1] for t in H.tags if t[0] == "start"]
check("reader: only the real tags are tags", starts == ["textarea", "template", "body", "script", "p"], starts)
check("reader: a > inside a quoted attribute does not end the tag", [t for t in H.tags if t[1] == "body" and t[0] == "start"][0][3] > 100)
check("reader: a nested template is one region", len([r for r in H.regions if r[2] == "template"]) == 1)
check("reader: an unterminated script is a problem", I.HtmlMap("<script>var a;").problem != "")
check("reader: a closed page has no problem", I.HtmlMap("<p>x</p><script>1</script><!-- c -->").problem == "")

# 10. verify_scripts on its own
before = "<p>a</p><script>var a = 1;</script><template><script>var t = 1;</script></template><script>var b = 2;</script>"
try:
    I.verify_scripts(before, before.replace("var b = 2;", "var b = 2;//x"), {}, [])
    check("verify: a changed script is refused", False)
except I.Refuse as e:
    check("verify: a changed script is refused", "byte for byte" in str(e), str(e))
try:
    I.verify_scripts(before, before.replace("var t = 1;", "var t = 2;"), {}, [])
    check("verify: a changed template is refused", False)
except I.Refuse as e:
    check("verify: a changed template is refused", "template" in str(e), str(e))
try:
    I.verify_scripts(before, before + "<script>var add = 1;</script>", {}, ["var add = 1;"], "<script>var add = 1;</script>")
    check("verify: a script Stagecraft adds is allowed", True)
except I.Refuse as e:
    check("verify: a script Stagecraft adds is allowed", False, str(e))
try:
    I.verify_scripts(before, before.replace("<script>var a = 1;</script>", ""), {0: None}, [])
    check("verify: a script the older header removal takes out whole is allowed", True)
except I.Refuse as e:
    check("verify: a script the older header removal takes out whole is allowed", False, str(e))
try:
    I.verify_scripts(before, before.replace("<script>var a = 1;</script>", ""), {}, [])
    check("verify: a script that vanishes without a reason is refused", False)
except I.Refuse as e:
    check("verify: a script that vanishes without a reason is refused", True)

print("\n%d checks, %d failed" % (N[0], len(FAILS)))
shutil.rmtree(WORK, ignore_errors=True)
if FAILS:
    print("FAILED:", ", ".join(FAILS))
    sys.exit(1)
print("ALL PASSED")
