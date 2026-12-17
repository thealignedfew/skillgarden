#!/usr/bin/env python3
r"""host_publish_check: the check a host runs on one page before it stores it.

    python host_publish_check.py <page.html> [--terms FILE] [--no-node]

Exit 0: store the page (it may have been rewritten in place by the scrub). Any other exit: refuse the publish and show
the agent the lines printed, one plain line per problem, each starting "refused:". A passing run may still print lines
starting "warning:" or "note:"; a host may show them to the agent and does not have to.

Checks, in this order:
  1. The file exists, can be read as UTF-8 and is not empty.
  2. The owner-name scrub (served_scrub.py, the same folder): every comment that names the owner is removed in place.
     The owner's words come from a list the host holds (--terms FILE, the STAGECRAFT_SCRUB_TERMS environment variable,
     scrub_terms.txt beside this script, or ~/.stagecraft/scrub_terms.txt). With no list the scrub cannot run, so the
     page is REFUSED rather than passed unscrubbed. A page whose comments cannot be read (an unterminated string, tag
     or comment) is refused with the reason.
  3. Every inline script parses (node --check). Node is optional: without it this one check is skipped and a
     "note:" line says so. --no-node skips it on purpose, with the same note.
  4. A script that calls window.claude with no guard gets a "warning:" (not a refusal in this version) that names the line and the call:
     off claude.ai there is no window.claude, so the call needs a fallback.
  5. The header: a page that carries the headless form of the artifact header passes; one that carries the live
     claude.ai form (its author status reads a claude.ai page database) gets a "warning:". No header is fine here.

Standard library only (Python 3.8 or later), except the optional Node for check 3.
"""
import argparse
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

SCRIPT_RE = re.compile(r"<script\b([^>]*)>(.*?)</script\s*>", re.S | re.I)
GUARD_BEFORE = re.compile(r"typeof\s+window\.claude|window\.claude\s*(&&|\|\||\?)|if\s*\(\s*!?\s*window\.claude\b|window\.claude\s*\)|['\"]claude['\"]\s+in\s+window")   # a guard anywhere in the 200 characters before the call
CLAUDE_CALL = re.compile(r"window\.claude\s*\.\s*[A-Za-z_]+")


def problems_for(path, terms_file, use_node):
    refused, warnings, notes = [], [], []
    try:
        raw = open(path, "rb").read()
    except OSError as ex:
        return ["refused: the page file cannot be read (%s)" % ex.__class__.__name__], warnings, notes
    if not raw.strip():
        return ["refused: the page is empty"], warnings, notes
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError:
        return ["refused: the page is not UTF-8 text"], warnings, notes

    if terms_file:
        os.environ["STAGECRAFT_SCRUB_TERMS"] = "|".join(
            ln.strip() for ln in io.open(terms_file, encoding="utf-8") if ln.strip() and not ln.strip().startswith("#"))
    import served_scrub as S
    if S.OWNER.pattern == "(?!x)x":
        return ["refused: no list of the owner's words is available (scrub_terms.txt, STAGECRAFT_SCRUB_TERMS or --terms), so the owner-name scrub cannot run"], warnings, notes

    rep = S.scrub_file(path, apply=True)
    if not rep["ok"]:
        refused.append("refused: the page's comments cannot be checked (%s), so the owner-name scrub cannot run" % rep["reason"])
        return refused, warnings, notes
    if rep["removed"]:
        notes.append("note: %d comment(s) naming the owner were removed from the page" % len(rep["removed"]))
    if rep["residual"]:
        warnings.append("warning: the owner's name appears %d time(s) outside comments (page text or script) and was left as written" % len(rep["residual"]))

    text = open(path, "rb").read().decode("utf-8")
    blocks, starts = [], []
    for m in SCRIPT_RE.finditer(text):
        if S._script_is_js(m.group(1)):
            blocks.append((m.group(1), m.group(2)))
            starts.append(m.start(2))

    if blocks:
        node = shutil.which("node") if use_node else None
        if not node:
            notes.append("note: the script syntax check was skipped (%s)" % ("switched off" if not use_node else "Node was not found"))
        else:
            for i, (attrs, body) in enumerate(blocks, 1):
                if not body.strip():
                    continue
                ext = ".mjs" if re.search(r"type\s*=\s*[\"']?module", attrs, re.I) else ".js"
                fd, tmp = tempfile.mkstemp(suffix=ext)
                try:
                    with os.fdopen(fd, "w", encoding="utf-8") as fh:
                        fh.write(body)
                    try:
                        r = subprocess.run([node, "--check", tmp], capture_output=True, encoding="utf-8", errors="replace", timeout=30)
                    except subprocess.TimeoutExpired:
                        notes.append("note: the syntax check of script %d timed out and was skipped" % i)
                        continue
                    if r.returncode:
                        first = (r.stderr.strip().splitlines() or ["syntax error"])
                        msg = next((l for l in first if "Error" in l), first[0]).strip()[:160]
                        refused.append("refused: script %d on the page does not parse (%s)" % (i, msg))
                finally:
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass

    unguarded = []
    for (attrs, body), start in zip(blocks, starts):
        if re.search(r"<!--\s*PB:SCRIPT\s*-->\s*<script\b[^>]*>\s*$", text[max(0, start - 600):start]):
            continue   # the Stagecraft include's own script: it reads window.claude once into caps.present and guards every use by that, which this check cannot see
        for m in CLAUDE_CALL.finditer(body):
            if not GUARD_BEFORE.search(body[max(0, m.start() - 200):m.start()]):
                unguarded.append((text.count("\n", 0, start + m.start()) + 1, m.group(0)))
    if unguarded:
        where = "; ".join("line %d: %s" % (ln, re.sub(r"\s+", "", call)) for ln, call in unguarded[:5]) + ("; and %d more" % (len(unguarded) - 5) if len(unguarded) > 5 else "")
        warnings.append("warning: %d call(s) to window.claude have no guard (%s); off claude.ai there is no window.claude, so each needs a fallback" % (len(unguarded), where))

    if "data-artifact-header" in text:
        if re.search(r"headless\s*:\s*true", text):
            pass
        elif re.search(r"headless\s*:\s*false", text):
            warnings.append("warning: the page carries the live claude.ai header, whose author status reads a claude.ai page database; use the headless form on this host")
    return refused, warnings, notes


def main():
    ap = argparse.ArgumentParser(description="Check one HTML page before a host stores it.")
    ap.add_argument("page")
    ap.add_argument("--terms", default="", help="file holding the owner's words, one regular expression per line")
    ap.add_argument("--no-node", action="store_true", help="skip the script syntax check")
    a = ap.parse_args()
    refused, warnings, notes = problems_for(a.page, a.terms, not a.no_node)
    for l in refused + warnings + notes:
        print(l)
    if refused:
        return 1
    if not (warnings or notes):
        print("ok: the page passes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
