#!/usr/bin/env python3
"""Tests for `inject_stagecraft.py --upgrade` (0.5.4), on made-up pages. Run: python tests/test_inject_upgrade.py
An older include is made by injecting this skill's snippet with its version and a marker changed; --upgrade must swap the style and the script for the real ones,
bring data-playbook forward, leave every other byte of the page alone, change nothing the second time, and refuse a page that carries no Stagecraft."""
import io
import os
import re
import shutil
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

# patch 1 (a): a page that mostly uses LF but holds one CRLF is upgraded, not refused; its CRLF count and every byte outside the include are kept
mx = os.path.join(d, "mixed.html")
base = os.path.join(d, "base_old.html")   # a pristine page that carries the made-up OLDER include (the page above may have been upgraded by an earlier check)
io.open(base, "w", encoding="utf-8", newline="").write(
    "<!doctype html><html><head><title>t</title></head><body><h1>Made-up report</h1><p>text with <b>markup</b></p>"
    "<script>var MY_OWN = {a: 1}; /* the page's own script */</script></body></html>")
rc, out = run([base, "--snippet", oldp, "--seat", "SEAT-A", "--session", "s-1", "--key", "k9"])
raw0 = io.open(base, "rb").read()
check("the pristine older page carries the older include", rc == 0 and b"OLD-STYLE-MARKER" in raw0 and b'data-playbook="0.3.2"' in raw0, (rc, out))
# a real older include has fewer lines than this one, so upgrading it adds bare line feeds: that is what 0.5.4 wrongly refused on a page that holds any CRLF
old_short = old.replace("\n\n", "\n")
oldp2 = os.path.join(d, "old_short_snippet.html")
io.open(oldp2, "w", encoding="utf-8", newline="").write(old_short)
check("the shorter older snippet has fewer lines than the real one", old_short.count("\n") < snip.count("\n"))
base2 = os.path.join(d, "base_short.html")
io.open(base2, "w", encoding="utf-8", newline="").write("<!doctype html><html><head><title>t</title></head><body><h1>Made-up report</h1><p>x</p></body></html>")
rc, out = run([base2, "--snippet", oldp2, "--seat", "SEAT-A", "--session", "s-1", "--key", "k8"])
raw0m = io.open(base2, "rb").read()
raw_m = raw0m.replace(b"<h1>", b"\r\n<h1>", 1)
check("the mixed page really holds one CRLF and an older, shorter include", rc == 0 and raw_m.count(b"\r\n") == 1 and raw_m != raw0m and b"OLD-STYLE-MARKER" in raw_m, (rc, out))
io.open(mx, "wb").write(raw_m)
rc, out = run([mx, "--upgrade"])
up_m = io.open(mx, "rb").read()
check("a mostly-LF page that holds one CRLF is upgraded (it was refused with the wrong reason)", rc == 0 and up_m != raw_m and up_m.count(b"\r\n") == 1 and b'data-playbook="%s"' % cur.encode() in up_m, (rc, out))

# patch 1 (b): --out naming the page itself is an upgrade in place and keeps a backup
sf = os.path.join(d, "self.html")
io.open(sf, "wb").write(raw0)
rc, out = run([sf, "--upgrade", "--out", sf])
bk_s = [f for f in os.listdir(d) if f.startswith("self.html.pre-upgrade-")]
check("--out naming the page itself keeps a backup of the page", rc == 0 and len(bk_s) == 1 and io.open(os.path.join(d, bk_s[0]), "rb").read() == raw0 and io.open(sf, "rb").read() != raw0, (rc, out, bk_s))

# patch 1 (c): a pb-top div inside a comment before the real header div does not hide the real one
cm = os.path.join(d, "commented.html")
raw_c = raw0.replace(b"<body>", b'<body><!-- <div id="pb-top" data-playbook="9.9.9"></div> -->', 1)
check("the comment sits in the page", raw_c != raw0 and b'data-playbook="9.9.9"' in raw_c)
io.open(cm, "wb").write(raw_c)
rc, out = run([cm, "--upgrade"])
up_c = io.open(cm, "rb").read()
check("a header div inside an earlier comment is skipped, the real one is brought forward, the comment is kept", rc == 0 and b'<!-- <div id="pb-top" data-playbook="9.9.9"></div> -->' in up_c and b'data-playbook="%s"' % cur.encode() in up_c, (rc, out))

# patch 1 (d): a read-only page is refused up front, and no backup file is left behind
import stat
ro = os.path.join(d, "readonly.html")
io.open(ro, "wb").write(raw0)
os.chmod(ro, stat.S_IREAD)
rc, out = run([ro, "--upgrade"])
left = [f for f in os.listdir(d) if f.startswith("readonly.html.pre-upgrade-")]
os.chmod(ro, stat.S_IWRITE | stat.S_IREAD)
check("a read-only page is refused, not changed, and leaves no backup", rc == 1 and "cannot be written" in out and io.open(ro, "rb").read() == raw0 and not left, (rc, out, left))

# patch 1 (e): a write that fails must leave the page as it was (the old bytes, never empty) and must not leave a half-written output. The write is made to raise AFTER the file is opened,
# the way a full disk or a sync lock does (the model is the review's harness): a wrapper runs the injector with io.open patched so a write to any path holding "wf.html" raises.
harness = os.path.join(d, "failing_write.py")
io.open(harness, "w", encoding="utf-8", newline="").write(
    "import sys, io, runpy\n"
    "real = io.open\n"
    "class Bad:\n"
    "    def __init__(s, f): s.f = f\n"
    "    def __enter__(s): return s\n"
    "    def __exit__(s, *a): s.f.close()\n"
    "    def write(s, x): s.f.close(); raise OSError(28, 'No space left on device')\n"
    "def fake(p, mode='r', *a, **k):\n"
    "    f = real(p, mode, *a, **k)\n"
    "    if 'w' in mode and 'wf.html' in str(p).replace(chr(92), '/'): return Bad(f)\n"
    "    return f\n"
    "io.open = fake\n"
    "sys.argv = sys.argv[1:]\n"
    "runpy.run_path(sys.argv[0], run_name='__main__')\n")
def run_failing(args):
    r = subprocess.run([sys.executable, "-I", harness, INJ] + args, capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr).strip()
wf = os.path.join(d, "wf.html")
io.open(wf, "wb").write(raw0)
rc, out = run_failing([wf, "--upgrade"])
left = [f for f in os.listdir(d) if f.startswith("wf.html.pre-upgrade-") or ".tmp-" in f]
bk_ok = all(io.open(os.path.join(d, f), "rb").read() == raw0 for f in left if f.startswith("wf.html.pre-upgrade-"))
check("a failed in-place write leaves the page byte for byte as it was, no temporary file, and nothing that is not the original", rc == 1 and io.open(wf, "rb").read() == raw0 and not [f for f in left if ".tmp-" in f] and bk_ok and "No space" in out, (rc, out, left))
check("the message says what is true: the page was not replaced", "was not replaced" in out and "nothing was changed" not in out, out)
wo = os.path.join(d, "out_wf.html")
src2 = os.path.join(d, "src2.html")
io.open(src2, "wb").write(raw0)
rc, out = run_failing([src2, "--upgrade", "--out", wo])
check("a failed write to another file (--out) leaves no output file and no temporary file", rc == 1 and not os.path.exists(wo) and not [f for f in os.listdir(d) if ".tmp-" in f], (rc, out, os.listdir(d)))
io.open(wo, "wb").write(b"earlier output")
rc, out = run_failing([src2, "--upgrade", "--out", wo])
check("a failed write over an existing --out file leaves that file as it was", rc == 1 and io.open(wo, "rb").read() == b"earlier output" and io.open(src2, "rb").read() == raw0, (rc, out))
ok_left = [f for f in os.listdir(d) if ".tmp-" in f]
rc, out = run([src2, "--upgrade", "--out", os.path.join(d, "good_out.html")])
check("a successful upgrade leaves no temporary file", rc == 0 and not [f for f in os.listdir(d) if ".tmp-" in f] and not ok_left, (rc, out, ok_left))

shutil.rmtree(d, ignore_errors=True)   # patch 1: the test leaves no folder behind

print("")
if FAILS:
    print("%d FAILED: %s" % (len(FAILS), "; ".join(FAILS)))
    sys.exit(1)
print("ALL PASSED")
