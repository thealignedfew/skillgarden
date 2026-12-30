#!/usr/bin/env python3
"""Tests for `inject_stagecraft.py --upgrade` (0.5.4), on made-up pages. Run: python tests/test_inject_upgrade.py
An older include is made by injecting this skill's snippet with its version and a marker changed; --upgrade must swap the style and the script for the real ones,
bring data-playbook forward, leave every other byte of the page alone, change nothing the second time, and refuse a page that carries no Stagecraft."""
import io
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL = os.path.dirname(HERE)
INJ = os.path.join(SKILL, "scripts", "inject_stagecraft.py")
SNIP = os.path.join(SKILL, "assets", "stagecraft-snippet.html")
FAILS = []


def check(name, cond, detail=""):
    if cond:
        print("ok   " + name)
    else:
        FAILS.append(name)
        print("FAIL %s %s" % (name, detail))


def run(args):
    r = subprocess.run([sys.executable, "-I", INJ] + args, capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr).strip()


d = tempfile.mkdtemp(prefix="sc_upg_")
snip = io.open(SNIP, encoding="utf-8").read()
cur = re.search(r'PB\.version = "([^"]+)"', snip).group(1)
old = snip.replace('PB.version = "%s"' % cur, 'PB.version = "0.3.2"').replace('data-playbook="%s"' % cur, 'data-playbook="0.3.2"')
old = old.replace("/* Stagecraft %s. Tokens first" % cur, "/* Stagecraft 0.3.2. OLD-STYLE-MARKER Tokens first")
check("the made-up older snippet differs from the real one", old != snip)
oldp = os.path.join(d, "old_snippet.html")
io.open(oldp, "w", encoding="utf-8", newline="").write(old)

page = os.path.join(d, "page.html")
io.open(page, "w", encoding="utf-8", newline="").write(
    "<!doctype html><html><head><title>t</title></head><body><h1>Made-up report</h1><p>text with <b>markup</b></p>"
    "<script>var MY_OWN = {a: 1}; /* the page's own script */</script></body></html>")
rc, out = run([page, "--snippet", oldp, "--seat", "SEAT-A", "--session", "s-1", "--key", "k1"])
check("the page gets the older include", rc == 0 and "injected" in out, (rc, out))
text0 = io.open(page, encoding="utf-8").read()
check("the page carries the older version and the older style", 'data-playbook="0.3.2"' in text0 and "OLD-STYLE-MARKER" in text0)

# a page with no Stagecraft is refused by --upgrade
bare = os.path.join(d, "bare.html")
io.open(bare, "w", encoding="utf-8", newline="").write("<html><body><p>x</p></body></html>")
rc, out = run([bare, "--upgrade"])
check("--upgrade on a page with no Stagecraft is refused and the page is not changed", rc == 1 and io.open(bare, encoding="utf-8").read() == "<html><body><p>x</p></body></html>", (rc, out))

# the upgrade
up = os.path.join(d, "up.html")
rc, out = run([page, "--upgrade", "--out", up])
check("--upgrade runs and says what it did", rc == 0 and out.startswith("upgraded:") and "0.3.2 -> " + cur in out, (rc, out))
text1 = io.open(up, encoding="utf-8").read()
check("the older style marker is gone and the version is the current one", "OLD-STYLE-MARKER" not in text1 and 'data-playbook="%s"' % cur in text1 and 'data-playbook="0.3.2"' not in text1)
check("the page's own script and content are byte for byte what they were",
      "<script>var MY_OWN = {a: 1}; /* the page's own script */</script>" in text1 and "<h1>Made-up report</h1><p>text with <b>markup</b></p>" in text1)
check("the page's PB_CONFIG (its author values) is kept", '"seat": "SEAT-A"' in text1 and '"session": "s-1"' in text1)
check("the page now holds the real style and script text", (re.search(r"<!-- PB:SCRIPT -->\s*(<script\b[^>]*>.*?</script>)", text1, re.S).group(1).strip() == re.search(r"<!-- PB:SCRIPT -->\s*(.*?)\s*<!-- /PB:SCRIPT -->", snip, re.S).group(1).strip()))
rc, out = run([up, "--upgrade"])
check("a second --upgrade changes nothing", rc == 0 and out.startswith("unchanged:"), (rc, out))
rc, out = run([up])
check("a page that carries Stagecraft is still left alone without --upgrade", rc == 0 and out.startswith("unchanged:"), (rc, out))

# in place
rc, out = run([page, "--upgrade"])
check("--upgrade in place writes the page", rc == 0 and io.open(page, encoding="utf-8").read() == text1, (rc, out))

# a PB:SCRIPT mark that only looks like one (inside a JavaScript string of the page's own script) is not taken for the include's
tricky = os.path.join(d, "tricky.html")
io.open(tricky, "w", encoding="utf-8", newline="").write(
    "<!doctype html><html><head><title>t</title></head><body><p>x</p>"
    "<script>var S = '<!-- PB:SCRIPT --><script>alert(1)<\\/script>';</script></body></html>")
rc, out = run([tricky, "--snippet", oldp, "--seat", "SEAT-A", "--session", "s-1", "--key", "k2"])
rc2, out2 = run([tricky, "--upgrade"])
t2 = io.open(tricky, encoding="utf-8").read()
check("a mark inside the page's own script string is left alone", rc == 0 and rc2 == 0 and "var S = '<!-- PB:SCRIPT --><script>alert(1)<\\/script>';" in t2 and 'data-playbook="%s"' % cur in t2, (rc, out, rc2, out2))

# 0.5.4: a page that uses CRLF keeps every CRLF; the old code read the page with universal newlines and wrote LF only
cr = os.path.join(d, "crlf.html")
srcp = os.path.join(d, "page_for_crlf.html")
with io.open(srcp, "w", encoding="utf-8", newline="") as fh:
    fh.write("<!doctype html><html><head><title>t</title></head><body><h1>CRLF page</h1><p>a</p>\n<script>var A = 1;\nvar B = 2;\n</script></body></html>")
rc, out = run([srcp, "--snippet", oldp, "--seat", "SEAT-A", "--session", "s-1", "--key", "k3"])
raw = io.open(srcp, "rb").read().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
io.open(cr, "wb").write(raw)
n_before = raw.count(b"\n")
rc, out = run([cr, "--upgrade", "--out", cr + ".up"])
res = io.open(cr + ".up", "rb").read()
check("a CRLF page: every line break of the result is CRLF (no bare LF added, none turned into LF)", rc == 0 and res.count(b"\n") == res.count(b"\r\n") and res.count(b"\r\n") > 0, (rc, out, res.count(b"\n"), res.count(b"\r\n")))
check("a CRLF page: the page's own script keeps its CRLF byte for byte", b"<script>var A = 1;\r\nvar B = 2;\r\n</script>" in res)
rc, out = run([cr + ".up", "--upgrade"])
check("a CRLF page: a second --upgrade changes nothing", rc == 0 and out.startswith("unchanged:"), (rc, out))

# a BOM is kept
bomp = os.path.join(d, "bom.html")
io.open(bomp, "wb").write(b"\xef\xbb\xbf" + io.open(page, "rb").read().replace(cur.encode(), b"0.3.2"))
rc, out = run([bomp, "--upgrade", "--out", bomp + ".up"])
check("a BOM at the start of the page is kept", rc == 0 and io.open(bomp + ".up", "rb").read().startswith(b"\xef\xbb\xbf"), (rc, out))

# in place leaves a dated backup beside the page, never over an older one, and names it
ip = os.path.join(d, "inplace.html")
io.open(ip, "wb").write(raw)
rc, out = run([ip, "--upgrade"])
bks = sorted(f for f in os.listdir(d) if f.startswith("inplace.html.pre-upgrade-"))
check("in place: a dated backup is written beside the page and its name is printed", rc == 0 and len(bks) == 1 and bks[0] in out and io.open(os.path.join(d, bks[0]), "rb").read() == raw, (rc, out, bks))
io.open(ip, "wb").write(raw)
rc, out = run([ip, "--upgrade"])
bks2 = sorted(f for f in os.listdir(d) if f.startswith("inplace.html.pre-upgrade-"))
check("in place: a second backup does not overwrite the first", rc == 0 and len(bks2) == 2, (rc, out, bks2))

# two includes: refused, nothing written
two = os.path.join(d, "two.html")
t1 = io.open(cr + ".up", "rb").read().decode("utf-8")
blk = re.search(r"<!-- PB:SCRIPT -->\s*<script\b[^>]*>.*?</script>", t1, re.S).group(0)
io.open(two, "wb").write(t1.replace("</body>", blk + "</body>", 1).replace(cur, "0.3.2").encode("utf-8"))
before = io.open(two, "rb").read()
rc, out = run([two, "--upgrade"])
check("a page with two Stagecraft includes is refused and not changed", rc == 1 and "second include" in out and io.open(two, "rb").read() == before, (rc, out))

# no pb-top header div: refused, nothing written
nt = os.path.join(d, "notop.html")
io.open(nt, "wb").write(io.open(page, "rb").read().replace(b'id="pb-top"', b'id="pb-other"'))
before = io.open(nt, "rb").read()
rc, out = run([nt, "--upgrade"])
check("a page whose pb-top header div is missing is refused and not changed", rc == 1 and "pb-top" in out and io.open(nt, "rb").read() == before, (rc, out))

print("")
if FAILS:
    print("%d FAILED: %s" % (len(FAILS), "; ".join(FAILS)))
    sys.exit(1)
print("ALL PASSED")
