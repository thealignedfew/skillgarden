#!/usr/bin/env python3
"""Runs the demo page's own self-test in headless Chrome at many window widths, in both modes (without and with the capability stand-in).
    python tests/run_selftest_widths.py [--quick] [--temp FOLDER]
Widths from 500 px up use a headless window (a headless Chrome window is never narrower than 500 px). Phone widths (320, 360, 375, 390, 414)
use tests/cdp_selftest.js, which sets the viewport through the DevTools protocol and needs node 22 or later. --quick runs 360, 820 and 1280 only.
Chrome profiles go to --temp (else the system temp folder) and are removed when each run ends. Exit 0 only when every run has no FAIL line.
0.5.4. Before this runner the self-test had been run at 1400, 820 and 520 px only; it failed at 9 of 15 widths on 0.5.2 and, once run at a true 360 px,
showed the demo page scrolling 19 px sideways."""
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
DEMO = os.path.join(os.path.dirname(HERE), "assets", "demo-page.html")
HEADLESS = [500, 640, 700, 768, 820, 900, 1100, 1180, 1280, 1400, 1600, 1920]
PHONE = [320, 360, 375, 390, 414]


def find_chrome():
    for name in ("chrome", "google-chrome", "chromium", "chromium-browser", "msedge"):
        p = shutil.which(name)
        if p:
            return p
    for p in [os.path.join(os.environ[v], "Google", "Chrome", "Application", "chrome.exe") for v in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA") if os.environ.get(v)] + [
              "/usr/bin/google-chrome", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]:
        if os.path.isfile(p):
            return p
    return ""


def main():
    quick = "--quick" in sys.argv
    temp = None
    if "--temp" in sys.argv:
        temp = sys.argv[sys.argv.index("--temp") + 1]
        os.makedirs(temp, exist_ok=True)
    chrome = find_chrome()
    if not chrome:
        print("no Chrome or Edge found; nothing run")
        return 0
    url = "file:///" + DEMO.replace("\\", "/")
    bad = 0
    work = tempfile.mkdtemp(prefix="sc_widths_", dir=temp)
    try:
        for w in ([820, 1280] if quick else HEADLESS):
            for mode in ("selftest", "selftest-mock"):
                prof = os.path.join(work, "p")
                r = subprocess.run([chrome, "--headless=new", "--disable-gpu", "--user-data-dir=" + prof, "--window-size=%d,900" % w,
                                    "--virtual-time-budget=30000", "--dump-dom", url + "#" + mode], capture_output=True, timeout=180)
                dom = r.stdout.decode("utf-8", "replace")
                p = len(re.findall(r"^PASS", dom, re.M)); f = re.findall(r"^FAIL.*$", dom, re.M)
                print("%5d %-13s PASS=%d FAIL=%d" % (w, mode, p, len(f)))
                for l in f:
                    print("      " + l[:240])
                bad += len(f) + (0 if p else 1)
                shutil.rmtree(prof, ignore_errors=True)
        node = shutil.which("node")
        if not node:
            print("node not found: the phone widths (%s) were not run" % ", ".join(map(str, PHONE)))
        else:
            env = dict(os.environ)
            env["SC_TEMP"] = work
            env["SC_CHROME"] = chrome
            for mode in ("selftest", "selftest-mock"):
                r = subprocess.run([node, os.path.join(HERE, "cdp_selftest.js"), url, mode] + [str(w) for w in ([360] if quick else PHONE)],
                                   capture_output=True, timeout=900, env=env)
                out = r.stdout.decode("utf-8", "replace")
                print(out.rstrip())
                bad += len(re.findall(r"^\s+FAIL", out, re.M)) + (1 if r.returncode else 0)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    print("RESULT: " + ("OK" if not bad else "%d problem(s)" % bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
