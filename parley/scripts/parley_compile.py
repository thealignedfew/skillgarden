#!/usr/bin/env python3
r"""parley_compile.py: build a parley page from its owner's fragment and, for a manager session, its
direct reports' fragments.

Every session keeps its parley data on disk as <SEAT>_PARLEY.json (the page's DATA object as JSON). A
manager session (one that answers for others) compiles its page from its own fragment plus each
report's fragment, so the crew's questions land on one page.

  python parley_compile.py --own <MANAGER>_PARLEY.json --out <MANAGER>_PARLEY.html \
      [--report <SEAT>_PARLEY.json ...] [--template <path>] [--refresh] [--warn-links-elsewhere] [--stale-days N] [--status <file>]

--out is created from the template (assets/parley-template.html beside this script) if it does not
exist, otherwise only its DATA object is replaced, so a page's own experiments survive. A lock file
(<out>.lock) stops two sessions compiling the same page at once; a lock older than 10 minutes is stale.
Prints what it compiled, including any card ID that appears in more than one fragment, so a shared
ask can be asked once. Then publish --out with the Artifact tool as usual.

--refresh rebuilds --out from the template even when it exists (keeping only the DATA), which is how a
page picks up a new template version. Without it a page keeps its own markup.

--status names a JSON file holding the page's status documents (what the page saved when the reviewer clicked,
read from the page's database); a card the fragment says is completed while its status document says otherwise
is printed as STATUS DIFFERS, because the page shows the document.

The page carries "compiled", the time its content last changed, and "compiled_key", a hash of its data and its
template mark: compiling the same sources with the same template again keeps the old time.

Environment: PARLEY_DELEGATED_FILE turns on the optional delegation registry and names the JSON file it is written
to (for example ~/.parley/delegated.json). Unset, no registry is written and the compile says nothing about it.
Nothing reads the file unless you wire up a companion that does.

Checks printed on every compile:
  UNCHECKED  a card with no "checked" note. Before a card surfaces, look in the system of record and the
             other sessions' records for whether it is already done, then say what you looked at in "checked".
  LIST MISSING  a card that asks about many items but carries no "items" table.
  CARD ID  an id with spaces, commas or brackets; the page saves its status under the cleaned id it prints. Put an
           "also" list in the title, not the id.
  QUESTION LATE  an ask that runs past two sentences with no "context"; lead with the question, move the rest to "context".
  QUESTION SHAPE  a question that runs two or more numbered parts together; give each part as "choices".
  CHOICES    a "choices" list with a part that has no id, no ask (when there are several), no options, repeated keys,
             or more than one recommended option.
  YESNO ROWS  an "items" table of exactly two rows, yes and no; a yes or no question is one pick ("choices": "yesno").
  STEPS MISSING  an open card with no "steps" and no numbered steps in its ask; say what the reviewer should do, one step per line.
  ORIGIN MISSING  an open card with no "origin"; name who asked, when, what and why, or the project, thread and an https link.
  ASK EQUALS TITLE  a card whose question is its title word for word; the page shows it once, so make the title a short name.
  ITEMS      an "items" table whose rows are not lists, or whose row ids repeat.
  CONTEXT LONG  an open card whose context runs past 600 characters; keep the current state in three sentences.
  HISTORY ON CARD  an open card whose context reads like a progress log (done, in progress, pending, PROGRESS);
             history goes to the activity log.
  PASTE STALE  a copy box on a card whose newest date is more than a day old; remove it once it has been pasted or its task is done.
  COPY BOX EMPTY  a copy box with no text to copy (the page shows none).
  COMMAND INLINE  a command written inside a sentence; a command the reviewer must run goes in a copy box, on its own.
  UPDATES MISSING / UPDATES ORDER / UPDATE UNDATED / UPDATE EMPTY / UPDATE SHAPE  the "updates" list is absent on a long
             card, not newest first, missing its stamp, empty, or written as [when, text] pairs or plain text (read as
             {when, text}; write objects).
  CODENAME MISSING  an open card with no codename and an id that is not of the form PROJECT_Topic.
  PASTE SHARED  one paste on two cards.
  CARD STALE  an open card (not Completed, Superseded or For information) whose newest dated line (the newest update,
             the checked line, or opened) is more than --stale-days days old (default 3; 0 switches the check off). A
             warning only: recheck the card against the system of record, write a dated checked line, re-rate it,
             rewrite or close it. scripts/parley_stale.py prints the same list on its own.
  TOPIC LONG  a card's "topic" (the short name the page groups by) runs past 40 characters.
  STAGE UNKNOWN / STAGE AND STATUS DIFFER  a stage the page does not know (it shows the card as Open), or a stage and
             a status that name different states.
  ALERT UPDATES STALE  an open alert card whose checked line is more than a day newer than its newest dated update.
  COPY BOX PAGE OLD / CHOICES PAGE OLD  an existing page whose template is too old to draw list pastes, a step's copy
             box or choice buttons; compile again with --refresh.

Checks that refuse (nothing is written):
  PASTE CONTROL  a copy box holding a control character (usually a lost backslash escape such as backslash-a, which would
             put a bell byte on the clipboard). Exit code 3.
  OPENED MISSING  a card, open or closed, with no parsable "opened" (YYYY-MM-DD HH:MM, the time the author session added
             the card, never its latest edit). A card with "when" but no "opened" takes "when"; a placeholder minute (09:4x)
             reads as 09:40. Exit code 3.
  ALERT INCOMPLETE  a card whose "alert" lacks id, why, or a fired time with a zone. Exit code 3.
  LINK       a file path (drive letter or UNC) or a word ending in .md, .doc, .docx, .xls, .xlsx, .pdf or .txt anywhere on
             the page: open cards, closed cards, activity, work, decisions and changes. Put the content on the card as
             "explain" blocks instead. A copy box is not a link. Exit code 4. --warn-links-elsewhere downgrades the
             closed-card, activity, work, decisions and changes hits to one warning.
"""
import argparse
import datetime
import hashlib
import io
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATE = os.path.join(HERE, "..", "assets", "parley-template.html")
START, END_TAG = "const DATA = ", "</script>"
CLOSED = ("done", "completed", "superseded", "info")


DELEGATED_FILE = os.path.expanduser(os.environ.get("PARLEY_DELEGATED_FILE") or "")   # opt-in: unset means no registry


def register_delegations(frags):
    """Record which sessions' parleys are delegated to a manager, so an optional companion (an alerting tool, say) can keep
    a delegated session quiet. A fragment with delegated.to is listed; one without it is removed. Opt-in: does nothing
    unless PARLEY_DELEGATED_FILE is set."""
    if not DELEGATED_FILE:
        return
    try:
        try:
            with io.open(DELEGATED_FILE, encoding="utf-8") as fh:
                reg = json.load(fh)
        except Exception:
            reg = {}
        before = json.dumps(reg, sort_keys=True)
        for f in frags:
            seat, dl = f.get("seat"), f.get("delegated") or {}
            if not seat:
                continue
            mb = f.get("mothball") or {}
            if dl.get("to"):
                reg[seat] = {"to": dl.get("to"), "at": dl.get("at"), "url": dl.get("url")}
                if mb.get("relaunch"):
                    reg[seat]["mothballed"] = mb.get("at") or True
            elif mb.get("relaunch"):                 # sleeping with no manager: still listed
                reg[seat] = {"to": "(mothballed)", "at": mb.get("at"), "mothballed": mb.get("at") or True}
            else:
                reg.pop(seat, None)
        if json.dumps(reg, sort_keys=True) != before:
            os.makedirs(os.path.dirname(DELEGATED_FILE) or ".", exist_ok=True)
            tmp = DELEGATED_FILE + ".tmp"
            with io.open(tmp, "w", encoding="utf-8", newline="\n") as fh:
                json.dump(reg, fh, indent=1, sort_keys=True)
            os.replace(tmp, DELEGATED_FILE)
            print("DELEGATIONS %s" % (", ".join("%s -> %s" % (k, v.get("to")) for k, v in sorted(reg.items())) or "none"))
    except Exception as e:
        print("DELEGATIONS not recorded: %r" % (e,))


def numbered_parts(text):
    """How many numbered parts a question runs together, counting 1, 2, 3 ... in a row from 1.
    A part marker is a number of one or two digits followed by ':', '.' or ')' and a space, at the start or after a space or '(':
    "Answer 1 and 2. 1: yes or no ... 2: if yes ..." has two. A decimal like 2.30 is not a marker."""
    nums = set(int(n) for n in re.findall(r"(?:^|(?<=[\s(]))(\d{1,2})\s?[:.)](?=\s)", str(text or "")))
    k = 0
    while k + 1 in nums:
        k += 1
    return k


def choice_problems(cs):
    """What is wrong with a card's "choices", as plain sentences. Empty when it is fine or absent."""
    if cs is None or cs == [] or cs is True:
        return []
    if isinstance(cs, str):
        return [] if re.match(r"^\s*yes\s*/?\s*no\s*$", cs, re.I) else ["'choices' as text must be \"yesno\"; anything else is a list of parts"]
    if isinstance(cs, dict):
        cs = [cs]
    if not isinstance(cs, list):
        return ["'choices' must be a list of parts {id, ask, options}"]
    out, ids = [], []
    for i, c in enumerate(cs):
        if not isinstance(c, dict):
            out.append("part %d is not an object {id, ask, options}" % (i + 1))
            continue
        cid = str(c.get("id") or "").strip()
        if not cid:
            out.append("part %d has no 'id'; its click is saved under that id" % (i + 1))
        ids.append(cid)
        if len(cs) > 1 and not str(c.get("ask") or "").strip():
            out.append("part %s has no 'ask'; with several parts each one says what it asks" % (cid or i + 1))
        ops = c.get("options")
        if ops is None or (isinstance(ops, str) and re.match(r"^\s*yes\s*/?\s*no\s*$", ops, re.I)):
            continue
        if not isinstance(ops, list) or not ops:
            out.append("part %s: 'options' must be a list, or \"yesno\"" % (cid or i + 1))
            continue
        keys = [str((o.get("key") if o.get("key") is not None else o.get("label")) if isinstance(o, dict) else o).strip() for o in ops]
        if any(not k or k == "None" for k in keys):
            out.append("part %s: an option has neither 'key' nor 'label'" % (cid or i + 1))
        dup = sorted(set(k for k in keys if keys.count(k) > 1))
        if dup:
            out.append("part %s: option keys repeat (%s); the page keeps the first" % (cid or i + 1, ", ".join(dup)))
        rec = [o for o in ops if isinstance(o, dict) and o.get("recommended")]
        if len(rec) > 1:
            out.append("part %s: %d options are marked recommended; mark one" % (cid or i + 1, len(rec)))
    dup = sorted(set(x for x in ids if x and ids.count(x) > 1))
    if dup:
        out.append("part ids repeat (%s); each part needs its own id" % ", ".join(dup))
    return out


# Copy boxes. A card's "paste" is a string (the old single box), a list of boxes, or one box; a box is a string or {text, label, where}.
# A step may end in a box (an object), or a list of boxes: [2, "Run this:", {"text": "...", "where": "..."}].
def copy_boxes(q):
    """Every copy box a card carries as (name, text, shown): name "" for the old single string paste, "paste 2 of 3" for a list entry,
    "step 2" for a step's box. text is None when the box has no usable text; shown is False for such a box."""
    out = []
    pv = q.get("paste")
    if isinstance(pv, str):
        if pv:
            out.append(("", pv, True))
    elif isinstance(pv, (list, dict)):
        ents = pv if isinstance(pv, list) else [pv]
        for i, e in enumerate(ents, 1):
            t = e if isinstance(e, str) else (e.get("text") if isinstance(e, dict) else None)
            ok = isinstance(t, str) and bool(t.strip())
            out.append(("paste %d of %d" % (i, len(ents)) if len(ents) > 1 else "paste", t if isinstance(t, str) else None, ok))
    elif pv:
        out.append(("paste", None, False))
    steps = q.get("steps")
    if isinstance(steps, list):
        for n, st in enumerate(steps, 1):
            if not isinstance(st, list):
                continue
            for m in st[2:]:
                if isinstance(m, (list, dict)):
                    ents = m if isinstance(m, list) else [m]
                    for e in ents:
                        t = e if isinstance(e, str) else (e.get("text") if isinstance(e, dict) else None)
                        out.append(("step %s" % (st[0] if st and st[0] not in (None, "") else n), t if isinstance(t, str) else None, isinstance(t, str) and bool(t.strip())))
    return out


# COMMAND INLINE. A command the reviewer must run sits in a copy box, never inside a sentence. This reads text for the shapes of a command written inline.
_GIT = r"(?:status|add|commit|push|pull|clone|checkout|switch|restore|reset|rebase|merge|log|diff|fetch|branch|stash|tag|remote|config|init|show|cherry-pick|apply|clean|rm|mv|worktree|submodule)"
_CMD_RX = [
    ("python", re.compile(r"(?<![\w.-])python3?(?:\.exe)?\s+(?:-{1,2}[A-Za-z]|[\"'~.]|[\w./\\:~-]*[\\/]|[\w.-]+\.py\b)", re.I)),
    ("powershell", re.compile(r"(?<![\w.-])(?:powershell|pwsh)(?:\.exe)?\s+(?:-{1,2}[A-Za-z]|[\"'&.]|[\w./\\:~-]*[\\/]|[\w.-]+\.ps1\b|[A-Z][a-z]+-[A-Z][A-Za-z]+)")),
    ("git", re.compile(r"(?<![\w.-])git\s+(?:" + _GIT + r"\b|-{1,2}[A-Za-z])", re.I)),
    ("wsl", re.compile(r"(?<![\w.-])wsl(?:\.exe)?\s+(?:-{1,2}[A-Za-z]|[~/])", re.I)),
    ("schtasks", re.compile(r"(?<![\w.-])schtasks(?:\.exe)?\s+[/-][A-Za-z]", re.I)),
    ("icacls", re.compile(r"(?<![\w.-])icacls(?:\.exe)?\s+(?:[\"'%$.~]|[A-Za-z]:[\\/]|[\\/])", re.I)),
    ("&", re.compile(r"(?:^|[\s:;(])&\s*[\"']")),
    ("script", re.compile(r"(?<![\w])[\w.\\/:~-]*\.(?:ps1|py)\s+(?:-{1,2}[A-Za-z]|[\"']|[\w.-]*[\\/][\w./\\:~-]*|[\w-]+\.[A-Za-z0-9]{1,5}\b)")),
    ("flag", re.compile(r"(?:^|\s)--[A-Za-z][\w-]*")),
    ("cmdlet", re.compile(r"(?<![\w-])[A-Z][a-z]+-[A-Z][A-Za-z]+\s+-[A-Za-z]+")),
    ("tool", re.compile(r"(?<![\w.-])(?:gh\s+(?:api|pr|repo|auth|issue|run|release)\b|gcloud\s+[a-z]|bq\s+(?:query|ls|show|load|mk|head|cp|extract|update)\b|(?:npm|npx|pip)\s+(?:install|run|i\b|-)|curl\s+(?:-|https?:)|robocopy\s|taskkill\s+/|netsh\s+[a-z])", re.I)),
]
_CMD_WORDS = re.compile(r"^(?:python3?|py|node|npm|npx|pip|git|gh|wsl|pwsh|powershell|schtasks|icacls|curl|bq|gcloud|cmd|reg|net|taskkill|robocopy|bash|sh|claude|winget|choco|setx?|cd|dir|ls|cat|grep|sed|copy|move|del|rm|mv|cp|mkdir|sc)$", re.I)
_DET = re.compile(r"\b(?:the|a|an|this|that|our|their|its|your|my|no)\s+$", re.I)


def inline_command(text):
    """Returns a short snippet of text when it reads as a command written inline, else None."""
    t = str(text or "")
    for span in re.findall(r"`([^`\n]+)`", t):
        sp = span.strip()
        toks = sp.split()
        if len(toks) >= 2 and (_CMD_WORDS.match(toks[0]) or re.match(r"^[A-Z][a-z]+-[A-Z][A-Za-z]+$", toks[0]) or re.match(r"^&\s*[\"']", sp)
                               or (re.match(r"^[\w./\\:~-]+$", toks[0]) and any(re.match(r"^--?[A-Za-z]", x) for x in toks[1:]))
                               or re.search(r"\.(?:ps1|py)$", toks[0])):
            return sp[:70]
    for name, rx in _CMD_RX:
        for m in rx.finditer(t):
            if name == "git" and _DET.search(t[max(0, m.start() - 12):m.start()]):
                continue
            return t[m.start():m.start() + 70].strip()
    return None


def pair_updates(d):
    """A card's update written as a [when, text] pair, or as a string opening with its stamp ("2025-01-15 07:30 UTC: text"), is read
    as {when, text}; any other entry that is not an object is said."""
    if not isinstance(d, dict):
        return d
    seat, n = d.get("seat") or "?", 0
    for q in d.get("questions") or []:
        ups = q.get("updates") if isinstance(q, dict) else None
        if not isinstance(ups, list):
            continue
        for i, u in enumerate(ups):
            if isinstance(u, (list, tuple)) and 1 <= len(u) <= 2 and all(isinstance(x, str) for x in u):
                ups[i] = {"when": u[0], "text": u[1] if len(u) > 1 else ""}
                n += 1
            elif isinstance(u, str):
                # the zone is a known name or an offset, only after a time, and never the first letters of a longer word
                m = re.match(r"(\d{4}-\d{2}-\d{2}(?:[ T]\d{1,2}:\d{2}(?::\d{2})?(?:\s*(?:Z|UTC|GMT|ET|[ECMP][SD]T|[+-]\d{2}:?\d{2})(?![A-Za-z0-9]))?)?)\s*[:,-]?\s*(.*)\Z", u, re.S)
                ups[i] = {"when": m.group(1), "text": m.group(2)} if m else {"when": "", "text": u}
                n += 1
            elif not isinstance(u, dict):
                print("UPDATE SHAPE %s:%s: updates[%d] is neither an object nor a [when, text] pair; write {when, points or text}" % (seat, q.get("id"), i))
    if n:
        print("UPDATE SHAPE %s: %d update(s) written as [when, text] pairs or plain text were read as {when, text}; write them as objects" % (seat, n))
    return d


def load(p):
    with io.open(p, encoding="utf-8") as fh:
        return pair_updates(json.load(fh))


def closed_of(q, extra=()):
    return str(q.get("status") or q.get("stage") or "open").lower() in CLOSED + tuple(extra)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--own", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--report", action="append", default=[])
    ap.add_argument("--template", default=TEMPLATE)
    ap.add_argument("--refresh", action="store_true", help="rebuild --out from the template, keeping only DATA")
    ap.add_argument("--warn-links-elsewhere", action="store_true", help="only warn (do not refuse) on paths or document names outside open cards")
    ap.add_argument("--status", help="a JSON file of the page's status documents; prints STATUS DIFFERS for a card completed only in the fragment")
    ap.add_argument("--stale-days", type=int, default=3,
                    help="warn CARD STALE for an open card whose newest dated line is older than this many days; 0 switches it off")
    a = ap.parse_args()
    lock = a.out + ".lock"
    if os.path.exists(lock) and time.time() - os.path.getmtime(lock) < 600:
        print("LOCKED: %s is held (another session is compiling); try again shortly" % lock)
        return 2
    io.open(lock, "w").write(str(os.getpid()))
    try:
        data = load(a.own)
        reports = []
        frags = [data]
        for rp in a.report:
            r = load(rp)
            frags.append(r)
            reports.append({k: r.get(k) for k in ("seat", "version", "phase", "updated", "loop", "capacity", "remote_control", "account",
                                                   "questions", "activity", "work", "mothball")})
        data["reports"] = reports
        register_delegations(frags)
        # Every card shows when the author session added it. Refuse, do not warn.
        stamp = re.compile(r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}")
        # A placeholder minute ("09:4x") reads as its ten (09:40).
        tens = re.compile(r"(\d{4}-\d{2}-\d{2}[ T]\d{2}:\d)[xX]")
        missing = []
        for f in [data] + reports:
            for q in f.get("questions") or []:
                for k in ("opened", "when"):
                    if isinstance(q.get(k), str):
                        q[k] = tens.sub(r"\g<1>0", q[k], count=1)
                if not stamp.match(str(q.get("opened") or "")) and stamp.match(str(q.get("when") or "")):
                    q["opened"] = q["when"]
                if not stamp.match(str(q.get("opened") or "")):
                    missing.append("%s:%s" % (f.get("seat"), q.get("id")))
        if missing:
            for tag in missing:
                print("OPENED MISSING %s: set 'opened' to the YYYY-MM-DD HH:MM the author session added the card (never its latest edit)" % tag)
            print("NOT COMPILED: %d card(s) without an opened time; nothing was written" % len(missing))
            return 3
        # An alert card: "alert" is {id, kind, fired, why, evidence, merit_question}. The page needs id and why to show the block, and
        # fired, with a zone, to order the section: refuse one without them.
        fired_rx = re.compile(r"(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})(?::\d{2})?\s*(?:Z|UTC|GMT|[ECMP][SD]T|[+-]\d{2}:?\d{2})(?![A-Za-z0-9])")
        bad_alert = []
        for f in [data] + reports:
            for q in f.get("questions") or []:
                al = q.get("alert")
                if al is None:
                    continue
                tag = "%s:%s" % (f.get("seat"), q.get("id"))
                if not isinstance(al, dict):
                    bad_alert.append("ALERT INCOMPLETE %s: 'alert' must be an object {id, kind, fired, why, evidence}" % tag)
                    continue
                gone = [k for k in ("id", "why") if not (isinstance(al.get(k), str) and al.get(k).strip())]
                fm = fired_rx.match(str(al.get("fired") or "").strip())
                ok_time = False
                if fm:
                    try:
                        datetime.datetime.strptime(fm.group(1) + " " + fm.group(2), "%Y-%m-%d %H:%M")
                        ok_time = True
                    except ValueError:
                        ok_time = False
                if not ok_time:
                    gone.append("fired (YYYY-MM-DD HH:MM with a zone, for example 2025-01-15 17:15 UTC)")
                if gone:
                    bad_alert.append("ALERT INCOMPLETE %s: the alert lacks %s" % (tag, ", ".join(gone)))
        if bad_alert:
            for line in bad_alert:
                print(line)
            print("NOT COMPILED: %d card(s) with an incomplete alert; nothing was written" % len(bad_alert))
            return 3
        # work.columns must be strings, and a paste belongs to one card.
        for f in [data] + reports:
            w = f.get("work") or {}
            if any(not isinstance(c, str) for c in w.get("columns") or []):
                w["columns"] = [c if isinstance(c, str) else str(c.get("name") or c.get("label") or c) if isinstance(c, dict) else str(c)
                                for c in w["columns"]]
                print("WORK COLUMNS of %s coerced to strings" % f.get("seat"))
        pastes = {}
        for f in [data] + reports:
            for q in f.get("questions") or []:
                for tx in set(t.strip() for _n, t, ok in copy_boxes(q) if ok or _n == ""):     # every box; a card that repeats one text counts once
                    pastes.setdefault(tx, []).append("%s:%s" % (f.get("seat"), q.get("id")))
        for ids in pastes.values():
            if len(ids) > 1:
                print("PASTE SHARED by %s: a paste belongs to one card; fix the fragments" % ", ".join(ids))
        # A copy box must not hold a control character: a Python backslash-a written into a card would reach the clipboard as a bell byte.
        bad = []
        for f in [data] + reports:
            for q in f.get("questions") or []:
                if any(isinstance(t, str) and any(ord(ch) < 32 and ord(ch) not in (9, 10, 13) for ch in t) for _n, t, _ok in copy_boxes(q)):
                    bad.append("%s:%s" % (f.get("seat"), q.get("id")))
        if bad:
            for tag in bad:
                print("PASTE CONTROL %s: the paste box holds a control character (a lost backslash escape such as backslash-a or backslash-b); fix the text" % tag)
            print("NOT COMPILED: %d paste box(es) with control characters; nothing was written" % len(bad))
            return 3
        # The daily recheck: an open card whose newest dated line is old is flagged (a warning only; the exit code does not change).
        # A card's "topic" passes through as written; a long one is flagged.
        day_rx = re.compile(r"(20\d\d)-(\d\d)-(\d\d)")
        today = datetime.date.today()

        def newest_day(q):
            texts = [str(u.get("when") or "") for u in (q.get("updates") or []) if isinstance(u, dict)]
            texts += [str(q.get("checked") or ""), str(q.get("opened") or "")]
            days = []
            for s in texts:
                for y, m, d in day_rx.findall(s):
                    try:
                        day = datetime.date(int(y), int(m), int(d))
                    except ValueError:
                        continue
                    if day <= today + datetime.timedelta(days=1):      # a date in the future is a plan, not a check
                        days.append(day)
            return max(days) if days else None
        if a.status:      # a card closed only in the fragment is reopened by the page, which shows its status document
            try:
                raw = json.load(io.open(a.status, encoding="utf-8"))
            except (OSError, ValueError) as e:
                raw = None
                print("STATUS FILE %s: cannot read it (%s)" % (a.status, e))
            docs = {}
            if isinstance(raw, dict) and isinstance(raw.get("documents") or raw.get("docs"), list):
                raw = raw.get("documents") or raw.get("docs")
            if isinstance(raw, dict):
                for k, v in raw.items():
                    if isinstance(v, dict):
                        docs[str(k).split("/")[-1]] = v
            elif isinstance(raw, list):
                for d in raw:
                    if isinstance(d, dict):
                        k = d.get("id") or d.get("doc_id") or d.get("_id") or d.get("path")
                        v = d.get("data") if isinstance(d.get("data"), dict) else d.get("fields") if isinstance(d.get("fields"), dict) else d
                        if k:
                            docs[str(k).split("/")[-1]] = v
            dkey = lambda i: re.sub(r"[^A-Za-z0-9_.-]+", "-", str(i)).strip("-") or "card"
            for f in [data] + reports:
                for q in f.get("questions") or []:
                    said = str(q.get("status") or "").lower() in ("done", "completed", "closed") or str(q.get("stage") or "").lower() == "completed"
                    d = docs.get(dkey(q.get("id")))
                    st = str((d or {}).get("stage") or "").lower()
                    if said and d is not None and st and st not in ("completed", "superseded"):
                        print("STATUS DIFFERS %s:%s: the fragment says completed, the page's status document says '%s'; the page shows the document, "
                              "so set its stage too, or the card stays open" % (f.get("seat"), q.get("id"), st))
        stale = 0
        for f in [data] + reports:
            for q in f.get("questions") or []:
                tag = "%s:%s" % (f.get("seat"), q.get("id"))
                tp = q.get("topic")
                if tp is not None and not isinstance(tp, str):
                    q["topic"] = tp = str(tp)
                if tp and len(tp.strip()) > 40:
                    print("TOPIC LONG %s: %d characters; a topic is a short name to group by (40 at most), for example a product or a project" % (tag, len(tp.strip())))
                if a.stale_days <= 0:
                    continue
                if closed_of(q):
                    continue
                nd = newest_day(q)
                age = (today - nd).days if nd else None
                if age is not None and age > a.stale_days:
                    stale += 1
                    print("CARD STALE %s %d days: no dated line since %s; recheck it against the system of record, write a dated 'checked' line, re-rate it, rewrite or close it" % (tag, age, nd.isoformat()))
        if stale:
            print("STALE %d open card(s) older than %d day(s); the daily recheck is due" % (stale, a.stale_days))
        # Stages the page cannot read, a stage and a status that disagree, and an open alert card whose record is only its checked line. Warnings only.
        STAGE_KEYS = ("open", "blocked", "started", "review", "completed", "deferred", "info", "superseded")
        LEGACY = {"open": "open", "working": "started", "done": "completed", "deferred": "deferred"}

        def page_stage(word):      # the template's normalize(): a stage key, else an old status word, else Open
            w = str(word or "").strip().lower()
            return w if w in STAGE_KEYS else LEGACY.get(w, "open")

        def state_class(st):
            return "closed" if st in ("completed", "superseded") else "info" if st == "info" else "open"
        stamp_rx = re.compile(r"(20\d\d)-(\d\d)-(\d\d)[ T](\d\d):(\d\d)")

        def first_stamp(x):
            m = stamp_rx.search(str(x or ""))
            if not m:
                return None
            try:
                return datetime.datetime(*[int(g) for g in m.groups()])
            except ValueError:
                return None
        for f in [data] + reports:
            for q in f.get("questions") or []:
                tag = "%s:%s" % (f.get("seat"), q.get("id"))
                shown = page_stage(q.get("stage") or q.get("status") or "open")
                stg = str(q.get("stage") or "").strip()
                if stg and stg.lower() not in STAGE_KEYS and stg.lower() not in LEGACY:
                    print("STAGE UNKNOWN %s: stage '%s' is not a stage the page knows, so it shows the card as Open; use one of %s" % (tag, stg, ", ".join(STAGE_KEYS)))
                stt = str(q.get("status") or "").strip()
                if stg and stt:
                    a1, a2 = state_class(page_stage(stg)), state_class(page_stage(stt))
                    if a1 != a2:
                        print("STAGE AND STATUS DIFFER %s: stage '%s' reads as %s on the page, status '%s' reads as %s to the compile and the stale check; "
                              "make them name the same state" % (tag, stg, a1, stt, a2))
                if shown in ("completed", "superseded"):
                    continue
                al = q.get("alert")
                if isinstance(al, dict) and al:
                    ups = [first_stamp(u.get("when")) for u in (q.get("updates") or []) if isinstance(u, dict)]
                    ups = [u for u in ups if u]
                    newest = max(ups) if ups else first_stamp(q.get("opened"))
                    chk = first_stamp(q.get("checked"))
                    if newest and chk and (chk - newest).total_seconds() > 24 * 3600:
                        print("ALERT UPDATES STALE %s: the newest dated update is %s, the checked line is %s; on an alert card add a dated update at least "
                              "once a day and on every change of fact" % (tag, newest.strftime("%Y-%m-%d %H:%M"), chk.strftime("%Y-%m-%d %H:%M")))
        # Check before surfacing; a ruling on many items puts the list on the card.
        many = re.compile(r"\b\d{2,}\s+(?:\w+\s+){0,2}(?:merges?|items?|rows?|records?|bills?|vendors?|contacts?|journals?|entries|lines?|invoices?|accounts?|files?|names?)\b", re.I)
        for f in [data] + reports:
            for q in f.get("questions") or []:
                tag = "%s:%s" % (f.get("seat"), q.get("id"))
                if closed_of(q, ("deferred",)):
                    continue
                # Ids that break the status control, and questions buried in context.
                qid = str(q.get("id") or "")
                key = re.sub(r"^-+|-+$", "", re.sub(r"[^A-Za-z0-9_.-]+", "-", qid)) or "card"
                if key != qid:
                    print("CARD ID %s: not a clean document id; its status is saved as status/%s. Put an 'also' list in the title" % (tag, key))
                ask = str(q.get("question") or q.get("ask") or "")
                if not q.get("question") and not q.get("context") and not re.match(r"\s*QUESTION FOR YOU:", ask, re.I) and (
                        len(re.findall(r"[.?!](?:\s|$)", ask)) > 2 or len(ask) > 280):
                    print("QUESTION LATE %s: lead with the one-sentence question in 'ask'; move the rest to 'context'" % tag)
                # A card names the actions to take and where it comes from.
                if not q.get("steps") and not re.search(r"(?:^|\s)1[.)]\s.*(?:^|\s)2[.)]\s", str(q.get("ask") or ""), re.S):
                    print("STEPS MISSING %s: give the actions the reviewer should take as 'steps', one per line" % tag)
                norm = lambda x: re.sub(r"[^a-z0-9]+", "", str(x or "").lower())
                if q.get("title") and norm(q.get("title")) == norm(ask):
                    print("ASK EQUALS TITLE %s: the page shows it once, as the question; make the title a short name for the card" % tag)
                if not q.get("origin"):
                    print("ORIGIN MISSING %s: add 'origin' {who, when, what, why} or {project, thread, link (https only)} so the reviewer can rebuild the context" % tag)
                # A card carries the open ask and the current state only.
                ctx = str(q.get("context") or "")
                # Long cards become timestamped updates, newest first, as lists; a card is named by a thread codename, not a serial.
                ups = q.get("updates")
                if isinstance(ups, list) and ups:
                    stamps = [str(u.get("when") or "") for u in ups if isinstance(u, dict)]
                    if any(not re.match(r"\d{4}-\d{2}-\d{2}", w) for w in stamps):
                        print("UPDATE UNDATED %s: every entry in 'updates' starts with its YYYY-MM-DD HH:MM stamp in 'when'" % tag)
                    if stamps != sorted(stamps, reverse=True):
                        print("UPDATES ORDER %s: 'updates' must run newest first" % tag)
                    if any(isinstance(u, dict) and not u.get("points") and not u.get("text") for u in ups):
                        print("UPDATE EMPTY %s: each update carries 'points' (a list) or 'text'" % tag)
                elif len(ctx) > 600:
                    print("UPDATES MISSING %s: %d characters of context and no 'updates'; split it into timestamped blocks, newest first, with lists" % (tag, len(ctx)))
                if not q.get("codename") and not re.match(r"^[A-Za-z]+_[A-Za-z0-9]+$", qid):
                    print("CODENAME MISSING %s: name the card by its thread codename ('codename': '#PROJECT_TopicCamelCase'); a bare serial like Y56 means nothing to the reader" % tag)
                if len(ctx) > 600 and not (isinstance(ups, list) and ups):
                    print("CONTEXT LONG %s: %d characters; keep the current state in three sentences, history goes to the activity log" % (tag, len(ctx)))
                if re.search(r"\bPROGRESS\b", ctx) or len(re.findall(r"\b(?:done|in progress|pending|completed)\b", ctx, re.I)) >= 3:
                    print("HISTORY ON CARD %s: the context reads like a progress log; keep the current state, move the history to the activity log" % tag)
                opened = None      # a copy box's age runs from the card's newest date, not from 'opened' alone
                for _w in [q.get("opened"), q.get("when")] + [u.get("when") for u in (q.get("updates") or []) if isinstance(u, dict)]:
                    _m = re.match(r"(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2})", str(_w or ""))
                    if _m and (opened is None or _m.groups() > opened.groups()):
                        opened = _m
                boxes = copy_boxes(q)
                if boxes and opened and time.time() - time.mktime(time.strptime(" ".join(opened.groups()), "%Y-%m-%d %H:%M")) > 86400:
                    for bn, _t, shown in boxes:
                        if bn == "":
                            print("PASTE STALE %s: the paste box is over a day old; remove it once it has been pasted or its task is done" % tag)
                        elif shown:
                            print("PASTE STALE %s (%s): the copy box is over a day old; remove it once it has been pasted or its task is done" % (tag, bn))
                for bn, _t, shown in boxes:
                    if not shown and bn != "":
                        print("COPY BOX EMPTY %s (%s): no text to copy, so no box is shown; a paste is a string, a list of boxes or {text, label, where}, and a step's box is {text, label, where}" % (tag, bn))
                # A command the reviewer must run sits in a copy box on its own line, never inside a sentence. A warning.
                ups_ = q.get("updates") if isinstance(q.get("updates"), list) else []
                fields = [("question", q.get("question")), ("ask", q.get("ask")), ("dflt", q.get("dflt")), ("default", q.get("default"))]
                for si, st in enumerate(q.get("steps") if isinstance(q.get("steps"), list) else []):
                    fields.append(("steps[%d]" % si, st[1] if isinstance(st, list) and len(st) > 1 else st if isinstance(st, str) else None))
                for ui, u in enumerate(ups_):
                    if isinstance(u, dict):
                        pts = u.get("points") if isinstance(u.get("points"), list) else [u.get("points")]
                        fields += [("updates[%d].points[%d]" % (ui, pi), pt) for pi, pt in enumerate(pts)] + [("updates[%d].text" % ui, u.get("text"))]
                for fname, ftext in fields:
                    hit = inline_command(ftext) if isinstance(ftext, str) else None
                    if hit:
                        print("COMMAND INLINE %s %s: a command is written inside a sentence (%s); put it in a copy box, one box per command unless they run together, and say which window" % (tag, fname, hit))
                if not q.get("checked"):
                    print("UNCHECKED %s: confirm in the system of record and the other seats' records that it is not already done; say what you checked in 'checked'" % tag)
                it = q.get("items")
                if it:
                    rows = it.get("rows") or []
                    if any(not isinstance(r, list) for r in rows):
                        print("ITEMS %s: every row must be a list of cells" % tag)
                    else:
                        k = int(it.get("key") or 0)
                        keys = [str(r[k]) if len(r) > k else "" for r in rows]
                        dup = sorted(set(x for x in keys if keys.count(x) > 1))
                        if dup:
                            print("ITEMS %s: row ids repeat (%s); give each row a unique id in column %d" % (tag, ", ".join(dup[:5]), k))
                        # a yes or no question is one pick, not two rows the reviewer could both approve
                        if len(rows) == 2 and sorted(x.strip().lower() for x in keys) == ["no", "yes"]:
                            print("YESNO ROWS %s: a yes or no question is one pick, not two rows the reviewer could both approve; give it as 'choices' "
                                  "[{id, ask, options: \"yesno\"}] at the card's next real change" % tag)
                    if any(not isinstance(c, str) for c in it.get("columns") or []):
                        it["columns"] = [str(c) for c in it["columns"]]
                elif many.search("%s %s" % (q.get("ask") or "", q.get("title") or "")):
                    print("LIST MISSING %s: it asks about many items; put them on the card as 'items' (columns, rows), approve, hold or strike per row" % tag)
                # A question in several numbered parts goes on the card as "choices", one block with buttons per part.
                for msg in choice_problems(q.get("choices")):
                    print("CHOICES %s: %s" % (tag, msg))
                if not q.get("choices") and not q.get("items") and numbered_parts(ask) >= 2:
                    print("QUESTION SHAPE %s: the question holds %d numbered parts in one paragraph; give each part as 'choices' "
                          "[{id, ask, options: [{key, label, recommended}]}] so each is its own block with buttons (a yes or no part: options \"yesno\")" % (tag, numbered_parts(ask)))
        # No file path or document name anywhere on a page: the card carries what the reader needs, in 'explain' blocks.
        path_rx = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]:[\\/]|\\\\[A-Za-z0-9_.$-]+\\|(?<![\w/])[\w.-]+\.(?:md|docx?|xlsx?|pdf|txt)\b", re.I)

        def walk(x, where):
            if isinstance(x, dict):
                for k, v in x.items():
                    if k == "paste":                              # a command or note to paste is not a document link
                        continue
                    if k in ("comments", "comment"):              # the reviewer's verbatim words may contain anything
                        continue
                    yield from walk(v, where + "." + str(k))
            elif isinstance(x, list):
                for i, v in enumerate(x):
                    if where.endswith(".steps") and isinstance(v, list):          # a step's copy box is a command to paste, like a paste box
                        v = [w for w in v if not isinstance(w, (dict, list))]
                    yield from walk(v, where + "[%d]" % i)
            elif isinstance(x, str):
                m = path_rx.search(x)
                if m:
                    yield where, x[max(0, m.start() - 20):m.end() + 30].replace("\n", " ")
        hard, soft = [], []
        for f in [data] + reports:
            seat = f.get("seat")
            for q in f.get("questions") or []:
                closed = closed_of(q, ("deferred",))
                for where, snip in walk(q, "%s:%s" % (seat, q.get("id"))):
                    (soft if closed else hard).append((where, snip))
            for sec in ("activity", "work", "decisions", "changes"):
                for where, snip in walk(f.get(sec), "%s:%s" % (seat, sec)):
                    soft.append((where, snip))
        for where, snip in hard:
            print("LINK %s: %s" % (where, snip))
        if soft:
            print("LINKS ELSEWHERE %d: paths or document names in closed cards, activity, work, decisions or changes; reword them%s"
                  % (len(soft), "" if not a.warn_links_elsewhere else " (warning only: --warn-links-elsewhere)"))
            if not a.warn_links_elsewhere:
                for where, snip in soft[:20]:
                    print("LINK %s: %s" % (where, snip))
                hard = hard or soft
        if hard:
            print("LINKS %d: no document links or file paths on a parley; put the content on the card as 'explain' blocks" % len(hard))
            raise SystemExit(4)
        seen = {}
        for owner, qs in [(data.get("seat"), data.get("questions"))] + [(r["seat"], r["questions"]) for r in reports]:
            for q in qs or []:
                if closed_of(q):        # a copy closed on one side is not a card asked twice
                    continue
                seen.setdefault(q.get("id"), []).append(owner)
        src = a.out if os.path.exists(a.out) and not a.refresh else a.template
        page = io.open(src, encoding="utf-8").read()
        # An existing page keeps its own markup, which draws a list paste, a step's box or choice buttons wrongly until it is rebuilt with --refresh.
        mv = re.search(r'name="parley-template" content="(\d+)\.(\d+)', page)
        new_shapes = [("%s:%s" % (f.get("seat"), q.get("id"))) for f in [data] + reports for q in f.get("questions") or [] if any(n != "" and _s for n, _t, _s in copy_boxes(q))]
        if new_shapes and src != a.template and (not mv or (int(mv.group(1)), int(mv.group(2))) < (2, 25)):
            print("COPY BOX PAGE OLD %s: its template is %s, which does not draw a list paste or a step's copy box (%s); compile again with --refresh" % (
                a.out, "%s.%s" % mv.groups() if mv else "older than 2.25", ", ".join(new_shapes[:4])))
        with_choices = [("%s:%s" % (f.get("seat"), q.get("id"))) for f in [data] + reports for q in f.get("questions") or [] if q.get("choices")]
        if with_choices and src != a.template and (not mv or (int(mv.group(1)), int(mv.group(2))) < (2, 30)):
            print("CHOICES PAGE OLD %s: its template is %s, which draws no buttons for 'choices' (%s); compile again with --refresh" % (
                a.out, "%s.%s" % mv.groups() if mv else "older than 2.30", ", ".join(with_choices[:4])))
        i = page.index(START)
        j = page.index(END_TAG, i)       # the DATA script holds nothing else, so replace up to its close
        # "compiled" is the time the page's content last changed. It is kept when "compiled_key", a hash of the page's data (less these
        # two fields) and its template mark, is unchanged, so the same sources and the same template give the same page.
        before = io.open(a.out, encoding="utf-8").read() if os.path.exists(a.out) else ""
        bi = before.find(START)
        old = before[bi:before.find(END_TAG, bi)] if bi >= 0 else ""

        def last(key):
            hits = re.findall(r'"%s":\s*"([^"\n]*)"' % key, old)
            return hits[-1] if hits else None
        d = dict(data)
        d.pop("compiled", None)
        d.pop("compiled_key", None)
        key = hashlib.sha256((json.dumps(d, sort_keys=True, ensure_ascii=False) + "|" + ("%s.%s" % mv.groups() if mv else "")).encode("utf-8")).hexdigest()[:16]
        stamp_now = last("compiled") if last("compiled_key") == key else None
        if not stamp_now:
            stamp_now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        d["compiled"] = stamp_now
        d["compiled_key"] = key
        out = page[:i] + START + json.dumps(d, indent=2, ensure_ascii=False) + ";\n" + page[j:]
        if src == a.template:
            out = out.replace("<title>Parley: SEAT-ID</title>", "<title>Parley: %s</title>" % data.get("seat", "SEAT-ID"), 1)
        tmp = a.out + ".tmp"
        io.open(tmp, "w", encoding="utf-8", newline="\n").write(out)
        os.replace(tmp, a.out)
        print("COMPILED %s: own %d cards, %d report tab(s): %s" % (
            a.out, len(data.get("questions") or []), len(reports),
            ", ".join("%s (%d cards)" % (r["seat"], len(r["questions"] or [])) for r in reports) or "none"))
        for qid, owners in seen.items():
            if len(owners) > 1:
                print("SHARED card id %s appears in %s: ask it once on the manager's Parley tab" % (qid, ", ".join(owners)))
        return 0
    finally:
        try:
            os.remove(lock)
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(main())
