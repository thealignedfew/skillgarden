#!/usr/bin/env python3
r"""inject_stagecraft: add the Stagecraft snippet to an HTML page that another script built.

For page builders that cannot paste the snippet by hand (a script that writes the page, a headless publish). Call it once
after the page is written:

    python inject_stagecraft.py <page.html> [--out <new.html>] [--seat NAME] [--session UUID] [--account NAME]
        [--headless] [--questions URL] [--source URL] [--published "YYYY-MM-DD HH:MM"] [--period-min 50] [--key KEY] [--snippet PATH]
        [--defaults-json FILE] [--upgrade]

It is idempotent: a page that already carries data-playbook and an element with id pb-options is left alone (exit 0).
The style and the header markup go first in the page content (right after <body ...> when there is one, otherwise after the
page's </head>, otherwise after the leading doctype, title, meta, link and style tags). 0.5.2: the places are chosen in the page's real
markup only, never inside a script, a style, a comment, a textarea, an iframe or a template (a <body> inside a JavaScript string is no body),
and before the file is written every other script of the page, and the content of every template, textarea and iframe, is checked to be byte
for byte what it was; a page that cannot be read safely, or whose scripts would change, is refused and nothing is written (exit 1). If the page does not define PB_CONFIG, a small config script is added just
before Stagecraft script, which goes last (before </body> when there is one). Without --out the page is changed in place.
Page defaults (0.2.0): the reader's settings go into PB_CONFIG.defaults. They come from `options.py page-config` (the three-layer
read: catalog, the person's file, a project file) unless --defaults-json names a file holding that JSON object. A page that
defines PB_CONFIG without a defaults key gets one extra line, PB_CONFIG.defaults = PB_CONFIG.defaults || {...}, before the
Stagecraft script; a page that already has a defaults key is not touched. If the settings cannot be read the page is injected
without defaults (Stagecraft then uses the catalog defaults) and a note says so.

The older header (0.3.4; 0.5.1: only its own rules and code are taken out of a block the page shares, and the page's own stay). Stagecraft replaces the artifact header of the parley skill (its style block, its header box and detail
slider, its script with `var AH = {...}`; both use the element ids ah, ah-rail, ah-lvl and ah-pin). A page carrying both shows two
headers, two sliders and two Pin to top buttons, so this script REMOVES the older header, whether the page has Stagecraft yet or
not, and carries its author values (seat, session, home as the account, headless, questions, source, published, period_min) into
PB_CONFIG.header: a value the page already gives there wins; a value given on the command line beats the older header's. A page
with Stagecraft and the older header is repaired (the older header goes, nothing else changes). If the older header cannot be found
whole (a style block, a header box, a slider and a script that holds `var AH` and nothing else but its own function) nothing is
changed and the script exits 1 with a message that says what it found. Running it twice changes nothing the second time.
Upgrading (0.5.4): `--upgrade` brings the Stagecraft style and script of a page that already carries them up to this skill's version, and nothing else. The
page's header box, its PB_CONFIG, its own scripts and its content stay as they are (the new script runs on an older header; the page's author values live in PB_CONFIG.header).
Only the style element after the PB:STYLE mark and the script element after the PB:SCRIPT mark are swapped, found in the page's real markup; the data-playbook version of the
header is brought forward; every other script of the page is checked to be byte for byte what it was or nothing is written. Running it again changes nothing.
Exit 0 on success or no-op, 1 on error.
"""
import argparse
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_SNIPPET = os.path.join(HERE, "..", "assets", "stagecraft-snippet.html")
LEADING = re.compile(r"\A(\s*(?:<!--.*?-->|<title>.*?</title>|<meta[^>]*>|<link[^>]*>|<style[^>]*>.*?</style>)\s*)*",
                     re.S | re.I)


class OldHeaderPartial(Exception):
    """The older header is there but cannot be found whole, so nothing is removed."""


def part(text, name):
    m = re.search(r"<!-- PB:%s -->\s*(.*?)\s*<!-- /PB:%s -->" % (name, name), text, re.S)
    if not m:
        raise ValueError("marked part PB:%s not found in the snippet" % name)
    return m.group(1)


def read_header_texts():
    """0.4.1: the question-link words the person (or a project file) set, as {"questions_live": ..., "questions_label": ...}; {} when none or when they cannot be read."""
    try:
        r = subprocess.run([sys.executable, "-I", "-B", os.path.join(HERE, "options.py"), "header-texts"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
        d = json.loads(r.stdout.decode("utf-8")) if r.returncode == 0 else {}
        return {k: v for k, v in d.items() if k in ("questions_live", "questions_label") and isinstance(v, str) and v.strip()} if isinstance(d, dict) else {}
    except Exception:
        return {}


def read_defaults(path):
    """The page defaults as a dict, or None when they cannot be read."""
    try:
        if path:
            data = json.load(io.open(path, encoding="utf-8"))
        else:
            r = subprocess.run([sys.executable, "-I", "-B", os.path.join(HERE, "options.py"), "page-config"],
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)
            if r.returncode != 0:
                return None
            data = json.loads(r.stdout.decode("utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


# ---------------------------------------------------------------- the older header (parley artifact-header snippet)
def stagecraft_zones(text):
    """Character spans that belong to Stagecraft's own parts, so they are never taken for the older header: the style block and the script block after their
    PB:STYLE and PB:SCRIPT marks, and the div#pb-top after the PB:HEADER mark (the injector writes the opening marks only; the demo has both)."""
    zones = []
    for n in ("STYLE", "SCRIPT"):
        m = re.search(r"<!-- PB:%s -->\s*<%s\b[^>]*>.*?</%s>" % (n, n.lower(), n.lower()), text, re.S)
        if m:
            zones.append(m.span())
    m = re.search(r"<!-- PB:HEADER -->\s*(<div\b[^>]*\bid\s*=\s*[\"']pb-top[\"'][^>]*>)", text)
    if m:
        e = div_end(text, m.start(1))
        if e:
            zones.append((m.start(), e))
    return zones


def in_zone(zones, i):
    return any(a <= i < b for a, b in zones)


def div_end(text, start):
    """The end (just past the closing tag) of the div that opens at start, counting nested divs; None when it never closes."""
    depth = 0
    for m in re.finditer(r"<(/?)div\b[^>]*>", text[start:], re.I):
        depth += -1 if m.group(1) else 1
        if depth == 0:
            return start + m.end()
    return None


def js_string(tok):
    if tok[0] == '"':
        return json.loads(tok)
    body = tok[1:-1].replace('\\"', '"').replace("\\'", "'").replace('"', '\\"')
    return json.loads('"' + body + '"')


def js_object_end(s, i):
    """The index of the } that closes the { at s[i], skipping strings and comments; -1 when it never closes."""
    depth, k, n = 0, i, len(s)
    while k < n:
        c = s[k]
        if c in "\"'":
            q = c
            k += 1
            while k < n and s[k] != q:
                k += 2 if s[k] == "\\" else 1
        elif s.startswith("/*", k):
            e = s.find("*/", k + 2)
            if e < 0:
                return -1
            k = e + 1
        elif s.startswith("//", k):
            e = s.find("\n", k)
            if e < 0:
                return -1
            k = e
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return k
        k += 1
    return -1


def parse_ah(body):
    """The plain values of the AH object (the text between its braces): {key: str | bool | int | None}. A value that is not a plain one is an error."""
    body = re.sub(r"/\*.*?\*/", "", body, flags=re.S)
    body = re.sub(r"(?m)^\s*//.*$", "", body)
    out, i, n = {}, 0, len(body)
    pair = re.compile(r"\s*,?\s*([A-Za-z_$][\w$]*|\"[^\"]*\"|'[^']*')\s*:\s*")
    value = re.compile(r"\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'|true|false|null|-?\d+(?:\.\d+)?")
    while i < n:
        if not body[i:].strip() or re.fullmatch(r"\s*,\s*", body[i:]):
            break
        m = pair.match(body, i)
        if not m:
            raise OldHeaderPartial("the AH object holds something that is not a key and a plain value: %r" % body[i:i + 40].strip())
        key = m.group(1).strip("\"'")
        v = value.match(body, m.end())
        if not v:
            raise OldHeaderPartial("AH.%s is not a plain value (a string, true, false, null or a number): %r" % (key, body[m.end():m.end() + 40].strip()))
        t = v.group(0)
        out[key] = js_string(t) if t[0] in "\"'" else (True if t == "true" else False if t == "false" else None if t == "null" else (float(t) if "." in t else int(t)))
        i = v.end()
        if not re.match(r"\s*(,|$)", body[i:]):
            raise OldHeaderPartial("after AH.%s comes %r, not a comma" % (key, body[i:i + 30].strip()))
    return out


# ---- 0.5.1: tell the older header's own rules and code apart from the page's own, instead of removing whole blocks
_REGEX_AFTER = set("(,=:[!&|?{};+-*%<>~^")
_REGEX_WORDS = ("return", "typeof", "case", "in", "of", "delete", "void", "throw", "new", "else", "do")


def js_match(s, i):
    """The index of the bracket that closes the ( [ or { at s[i], skipping strings, template text, comments and regular-expression literals; -1 when it never closes."""
    pairs = {"(": ")", "[": "]", "{": "}"}
    stack, k, n, prev, word = [], i, len(s), "", ""
    while k < n:
        c = s[k]
        if c in "\"'":
            q = c
            k += 1
            while k < n and s[k] != q:
                k += 2 if s[k] == "\\" else 1
            prev, word = "s", ""
        elif c == "`":
            k += 1
            while k < n and s[k] != "`":
                k += 2 if s[k] == "\\" else 1
            prev, word = "s", ""
        elif s.startswith("/*", k):
            e = s.find("*/", k + 2)
            if e < 0:
                return -1
            k = e + 1
        elif s.startswith("//", k):
            e = s.find("\n", k)
            if e < 0:
                return -1
            k = e
        elif c == "/" and (prev == "" or prev in _REGEX_AFTER or word in _REGEX_WORDS):
            k += 1
            in_class = False
            while k < n and (in_class or s[k] != "/") and s[k] != "\n":
                if s[k] == "\\":
                    k += 1
                elif s[k] == "[":
                    in_class = True
                elif s[k] == "]":
                    in_class = False
                k += 1
            prev, word = "s", ""
        elif c in pairs:
            stack.append(pairs[c])
            prev, word = c, ""
        elif c in ")]}":
            if not stack or stack.pop() != c:
                return -1
            if not stack:
                return k
            prev, word = c, ""
        elif c.isspace():
            pass
        elif c.isalnum() or c in "_$":
            word = (word + c) if (prev == "w") else c
            prev = "w"
        else:
            prev, word = c, ""
        k += 1
    return -1


def code_is_empty(code):
    """True when a piece of script holds nothing but comments, spaces and semicolons."""
    return not re.sub(r"/\*.*?\*/", "", re.sub(r"(?m)//.*$", "", re.sub(r"/\*.*?\*/", "", code, flags=re.S)), flags=re.S).replace(";", "").strip()


def css_strip_comments(css):
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def css_items(css):
    """The top-level items of a style text: [(start, end, prelude, body)] where body is None for a statement such as @import. start includes any comments in front of the item;
    the second value returned is the tail (comments and spaces after the last item). Raises OldHeaderPartial when the text does not parse."""
    items, k, n = [], 0, len(css)
    start = 0
    while True:
        j = k
        while j < n and (css[j].isspace() or css.startswith("/*", j)):
            if css.startswith("/*", j):
                e = css.find("*/", j + 2)
                if e < 0:
                    raise OldHeaderPartial("a comment in the style block does not close")
                j = e + 2
            else:
                j += 1
        if j >= n:
            return items, css[start:]
        p = j
        depth = 0
        while p < n:
            c = css[p]
            if c in "\"'":
                q = c
                p += 1
                while p < n and css[p] != q:
                    p += 2 if css[p] == "\\" else 1
            elif css.startswith("/*", p):
                e = css.find("*/", p + 2)
                if e < 0:
                    raise OldHeaderPartial("a comment in the style block does not close")
                p = e + 1
            elif c in "([":
                depth += 1
            elif c in ")]":
                depth -= 1
            elif depth == 0 and c in "{;":
                break
            p += 1
        if p >= n:
            raise OldHeaderPartial("the style block has text that does not end in a rule")
        prelude = css_strip_comments(css[j:p]).strip()
        if css[p] == ";":
            items.append((start, p + 1, prelude, None))
            k = start = p + 1
            continue
        d, q2 = 0, p
        while q2 < n:
            c = css[q2]
            if c in "\"'":
                q = c
                q2 += 1
                while q2 < n and css[q2] != q:
                    q2 += 2 if css[q2] == "\\" else 1
            elif css.startswith("/*", q2):
                e = css.find("*/", q2 + 2)
                if e < 0:
                    raise OldHeaderPartial("a comment in the style block does not close")
                q2 = e + 1
            elif c == "{":
                d += 1
            elif c == "}":
                d -= 1
                if d == 0:
                    break
            q2 += 1
        if q2 >= n:
            raise OldHeaderPartial("a rule in the style block does not close")
        items.append((start, q2 + 1, prelude, css[p + 1:q2]))
        k = start = q2 + 1


_HEADER_SEL = [re.compile(x) for x in (r"^:root\[data-ws=", r"^\.themepick(?![\w-])", r"^\.ah(?![\w-])", r"^\.ah-", r"^html\[data-railpos=", r"^body\[data-lvl=")]


def split_selectors(prelude):
    out, depth, cur = [], 0, ""
    for c in prelude:
        if c in "([":
            depth += 1
        elif c in ")]":
            depth -= 1
        if c == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += c
    out.append(cur.strip())
    return [re.sub(r"\s+", " ", x) for x in out if x]


def header_rule(prelude, body):
    """True when a rule is the older header's own: every selector starts with a selector only the header uses. The header's plain `html, body` rule counts only while it
    sets nothing but background and color. An at-rule (@media) counts when everything inside it does; mixed raises OldHeaderPartial."""
    if prelude.startswith("@"):
        if not re.match(r"@(media|supports)\b", prelude) or body is None:
            return False
        inner, tail = css_items(body)
        flags = [header_rule(pre, b) for (_, _, pre, b) in inner]
        if flags and all(flags):
            return True
        if any(flags):
            raise OldHeaderPartial("a %s block in the style holds both the older header's rules and other rules (%s)" % (prelude.split("{")[0].strip()[:40], ", ".join(pre[:30] for (_, _, pre, b), f in zip(inner, flags) if not f)[:90]))
        return False
    sels = split_selectors(prelude)
    if sels == ["html", "body"] or sels == ["body", "html"]:
        props = set(re.findall(r"([\w-]+)\s*:", css_strip_comments(body or "")))
        return bool(props) and props <= {"background", "color"}
    return bool(sels) and all(any(rx.match(x) for rx in _HEADER_SEL) for x in sels)


def split_style(inner):
    """(kept text, number of header rules, names of the rules kept): the style text without the older header's own rules."""
    items, tail = css_items(inner)
    kept, gone, kept_names = [], 0, []
    for a, b, pre, body in items:
        if body is not None and header_rule(pre, body):
            gone += 1
        else:
            kept.append(inner[a:b])
            kept_names.append(pre.split("{")[0].strip()[:40])
    return "".join(kept), gone, kept_names


class Refuse(Exception):
    """0.5.2: the page cannot be changed safely; nothing is written and the message says why."""


_RAW_TEXT = ("script", "style", "textarea", "title", "xmp", "iframe", "noembed", "noframes")
_TAG_RE = re.compile(r"<([a-zA-Z][^\s/>]*)((?:\"[^\"]*\"|'[^']*'|[^'\">])*)>")
_END_RE = re.compile(r"</([a-zA-Z][^\s/>]*)[^>]*>")


class _El(object):
    """An element found by html_map, with the few match-object methods the older-header search uses: start()/end() for the whole element, start(1)/end(1)/group(1) for its content."""

    def __init__(self, text, a, cs, ce, b, attrs):
        self.text, self.a, self.cs, self.ce, self.b, self.attrs = text, a, cs, ce, b, attrs

    def start(self, g=0):
        return self.cs if g == 1 else self.a

    def end(self, g=0):
        return self.ce if g == 1 else self.b

    def group(self, g=0):
        return self.text[self.cs:self.ce] if g == 1 else self.text[self.a:self.b]


class HtmlMap(object):
    """0.5.2: where the page's real markup is. A browser reads the text inside a script, a style, a textarea, a title, an iframe and a comment as text, and the
    content of a template as a separate document, so a tag-looking piece of text there (a <body> inside a JavaScript string that builds an iframe) is no tag.
    tags: real start and end tags (kind, name, a, b, attrs); regions: (a, b, kind) for the text a tag search must never choose a point in;
    scripts and styles: the real elements; problem: a sentence when a comment, script, style, textarea, title or template never closes (else "")."""

    def __init__(self, text):
        self.text, self.tags, self.regions, self.scripts, self.styles, self.problem = text, [], [], [], [], ""
        n, i = len(text), 0
        while True:
            i = text.find("<", i)
            if i < 0 or i >= n - 1:
                break
            if text.startswith("<!--", i):
                e = text.find("-->", i + 4)
                if e < 0:
                    self.regions.append((i, n, "comment"))
                    self.problem = self.problem or "a comment opens at character %d and never closes" % i
                    break
                self.regions.append((i, e + 3, "comment"))
                i = e + 3
                continue
            if text[i + 1] in "!?":
                e = text.find(">", i)
                i = (e + 1) if e >= 0 else n
                continue
            m = _END_RE.match(text, i)
            if m and text[i + 1] == "/":
                self.tags.append(("end", m.group(1).lower(), i, m.end(), ""))
                i = m.end()
                continue
            m = _TAG_RE.match(text, i)
            if not m:
                i += 1
                continue
            name = m.group(1).lower()
            self.tags.append(("start", name, i, m.end(), m.group(2)))
            i = m.end()
            if name in _RAW_TEXT:
                c = re.compile(r"</%s(?=[\s/>])" % name, re.I).search(text, i)
                ce = c.start() if c else n
                if not c:
                    self.problem = self.problem or "a %s opens at character %d and never closes" % (name, self.tags[-1][2])
                gt = text.find(">", ce)
                b = (gt + 1) if (c and gt >= 0) else n
                self.regions.append((i, ce, name))
                el = _El(text, self.tags[-1][2], i, ce, b, m.group(2))
                if name == "script":
                    self.scripts.append(el)
                elif name == "style":
                    self.styles.append(el)
                if c:
                    self.tags.append(("end", name, ce, b, ""))
                i = b
            elif name == "template":
                depth, k, cs = 1, i, i
                for t in re.compile(r"<(/?)template(?=[\s/>])", re.I).finditer(text, i):
                    depth += -1 if t.group(1) else 1
                    if depth == 0:
                        k = t.start()
                        break
                if depth:
                    self.problem = self.problem or "a template opens at character %d and never closes" % self.tags[-1][2]
                    k = n
                self.regions.append((cs, k, "template"))
                gt = text.find(">", k)
                i = (gt + 1) if (not depth and gt >= 0) else n

    def in_region(self, i):
        """True when character i lies inside text that is no markup (a comment, the text of a script and so on, a template's content)."""
        return any((a < i < b) if kind == "comment" else (a <= i <= b) for a, b, kind in self.regions)

    def first_start(self, name):
        return next((t for t in self.tags if t[0] == "start" and t[1] == name), None)

    def last_end(self, name):
        return next((t for t in reversed(self.tags) if t[0] == "end" and t[1] == name), None)

    def divs_with_id(self, ident):
        """The real div start tags whose id is exactly ident, as match-like objects (start() is the tag's start)."""
        out = []
        for k, nm, a, b, attrs in self.tags:
            if k == "start" and nm == "div" and re.search(r"""(?:^|\s)id\s*=\s*(?:"%s"|'%s'|%s(?=\s|$))""" % ((re.escape(ident),) * 3), attrs, re.I):
                out.append(_El(self.text, a, b, b, b, attrs))
        return out


def script_texts(text):
    """The text of every real script element of a page, in order."""
    return [e.group(1) for e in HtmlMap(text).scripts]


_LEAD_RE = re.compile(r"\A(\s*(?:<!--.*?-->|<!doctype[^>]*>|</?html\b[^>]*>|<head\b[^>]*>|<title>.*?</title>|<meta[^>]*>|<link[^>]*>|<base[^>]*>|<style[^>]*>.*?</style>)\s*)*", re.S | re.I)


def place(text):
    """0.5.2: where the style and header go (top) and where the script goes (bottom, None = the end of the text), chosen only in real markup.
    Top: after the page's own <body ...>, else after its </head>, else after the leading doctype, title, meta, link and style tags.
    Bottom: before the page's own </body>. Raises Refuse when the text cannot be read safely."""
    H = HtmlMap(text)
    if H.problem:
        raise Refuse("this page cannot be read safely (%s), so no place for Stagecraft can be chosen" % H.problem)
    body, head, end = H.first_start("body"), H.last_end("head"), H.last_end("body")
    if body:
        top, how = body[3], "after the page's own body tag"
    elif head:
        top, how = head[3], "after the page's own head end tag (the page has no body tag of its own)"
    else:
        top, how = _LEAD_RE.match(text).end(), "after the leading title, meta, link and style tags (the page has no body or head end tag of its own)"
    bottom = end[2] if end else None
    for label, pt in (("top", top), ("bottom", bottom)):
        if pt is not None and H.in_region(pt):
            raise Refuse("the %s place chosen (character %d) is inside text that is not markup; refusing" % (label, pt))
    if bottom is not None and bottom < top:
        raise Refuse("the page's end body tag comes before its start place; refusing")
    return top, bottom, how


def verify_scripts(before, after, changed, inserted, inserted_text=""):
    """0.5.2: every real script of the page outside the header's own span must be byte for byte what it was. before: the page text before; after: the text about to be
    written; changed: {index of a script in before: None (removed whole) or its new text (the older header taken out)}; inserted: the texts of the scripts Stagecraft adds,
    inserted_text: everything Stagecraft adds (the content of any template, textarea or iframe in it is allowed to be new; the page's own must be unchanged).
    Raises Refuse, so nothing is written, when they differ."""
    want = []
    for idx, s in enumerate(script_texts(before)):
        if idx in changed:
            if changed[idx] is None:
                continue
            s = changed[idx]
        want.append(s)
    got = script_texts(after)
    for t in inserted:
        if t in got:
            got.remove(t)
    inserted_regions = [inserted_text[a:b] for a, b, k in HtmlMap(inserted_text).regions if k in ("template", "textarea", "iframe")]
    kept = lambda x: [x[a:b] for a, b, k in HtmlMap(x).regions if k in ("template", "textarea", "iframe")]   # a template's content (it holds scripts the page builds from), a textarea, an iframe
    was, now = kept(before), kept(after)
    for t in inserted_regions:
        if t in now:
            now.remove(t)
    if now != was:
        raise Refuse("the content of a template, textarea or iframe of the page would not be byte for byte what it was; nothing was written")
    if got != want:
        for k in range(max(len(got), len(want))):
            g, w = (got[k] if k < len(got) else None), (want[k] if k < len(want) else None)
            if g != w:
                raise Refuse("a script of the page would not be byte for byte what it was (the %s script of the page differs: %s characters before, %s after); nothing was written"
                             % (("%d%s" % (k + 1, "st" if k == 0 else "nd" if k == 1 else "rd" if k == 2 else "th")), len(w) if w is not None else "no", len(g) if g is not None else "no"))
        raise Refuse("the page's scripts would not be byte for byte what they were; nothing was written")


def find_old_header(text):
    """None when the page carries no older header. Otherwise (spans to remove, author values); raises OldHeaderPartial when it is there but not whole."""
    zones = stagecraft_zones(text)
    # Stagecraft's own header is inside its marked header; without markers, inside the div#pb-top
    H = HtmlMap(text)   # 0.5.2: only real markup counts; a header-looking piece of text inside a script string, a comment or a template is not the older header
    pbtop = next(iter(H.divs_with_id("pb-top")), None)
    if pbtop and not in_zone(zones, pbtop.start()):
        e = div_end(text, pbtop.start())
        if e:
            zones.append((pbtop.start(), e))
    styles = [m for m in H.styles if not in_zone(zones, m.start()) and ".ah-rail" in m.group(1)]
    boxes = [m for m in H.divs_with_id("ah") if not in_zone(zones, m.start())]
    rails = [m for m in H.divs_with_id("ah-rail") if not in_zone(zones, m.start())]
    scripts = [m for m in H.scripts if not in_zone(zones, m.start()) and re.search(r"\bvar\s+AH\s*=", m.group(1))]
    if not (styles or boxes or rails or scripts):
        return None
    found = "style block %d, header box %d, detail slider %d, script with var AH %d" % (len(styles), len(boxes), len(rails), len(scripts))
    if len(styles) != 1 or len(boxes) != 1 or len(rails) != 1 or len(scripts) != 1:
        raise OldHeaderPartial("the older header is not there whole (found: %s; one of each is needed)" % found)
    spans, report = [], []
    st = styles[0]
    a = st.start()
    kept_css, n_gone, kept_names = split_style(st.group(1))
    if not css_strip_comments(kept_css).strip():
        pre = re.search(r"<!--\s*Artifact header \(parley skill(?:(?!-->).)*-->\s*\Z", text[:a], re.S)   # the comment a hand paste brings
        spans.append((pre.start() if pre else a, st.end()))
        report.append("style block: removed whole (%d header rules, %d characters)" % (n_gone, st.end() - st.start()))
    else:
        if not n_gone:
            raise OldHeaderPartial("the style block that mentions .ah-rail holds none of the older header's own rules, so nothing in it can be taken out")
        spans.append((st.start(1), st.end(1), "\n" + kept_css.strip("\n") + "\n"))
        report.append("style block: removed %d header rules, kept the page's own %d (%s)" % (n_gone, len(kept_names), ", ".join(kept_names)[:120]))
    be = div_end(text, boxes[0].start())
    re_ = div_end(text, rails[0].start())
    if be is None or re_ is None:
        raise OldHeaderPartial("the older header box or slider does not close (found: %s)" % found)
    spans.append((boxes[0].start(), be))
    spans.append((rails[0].start(), re_))
    sc = scripts[0]
    code = sc.group(1)
    k = re.search(r"\bvar\s+AH\s*=\s*\{", code)
    oe = js_object_end(code, k.end() - 1)
    if oe < 0:
        raise OldHeaderPartial("the AH object in the older header's script does not close")
    ah = parse_ah(code[k.end():oe])
    p = oe + 1
    while p < len(code) and (code[p].isspace() or code[p] == ";"):
        p += 1
    m_iife = re.match(r"\(\s*function\s*\(\s*\)\s*\{", code[p:])
    if not m_iife:
        raise OldHeaderPartial("the script that holds var AH does not go on with the header's own function, so it cannot be taken out")
    close = js_match(code, p)   # the ) that closes ( function () { ... }
    m_call = re.match(r"\s*\(\s*\)\s*;?", code[close + 1:]) if close > 0 else None
    if not m_call:
        raise OldHeaderPartial("the header's function in the script that holds var AH does not close as ( function () { ... } ) ()")
    e = close + 1 + m_call.end()
    if "ah-rail" not in code[p:e]:
        raise OldHeaderPartial("the function after var AH is not the older header's (it never mentions ah-rail)")
    before, rest = code[:k.start()], code[e:]
    keep = [x for x in (before, rest) if not code_is_empty(x)]
    change = (sc.start(), None)   # 0.5.2: which script of the page the removal touches, and what it becomes (None: gone)
    if not keep:
        spans.append((sc.start(), sc.end()))
        report.append("script block: removed whole (%d characters)" % (sc.end() - sc.start()))
    else:
        own = "\n".join(x.strip("\n") for x in keep)
        if re.search(r"\bAH\b", css_strip_comments(re.sub(r"(?m)//.*$", "", own))):
            raise OldHeaderPartial("the script that holds the older header also holds the page's own code, and that code uses AH, so the header cannot be taken out of it")
        spans.append((sc.start(1), sc.end(1), "\n" + own + "\n"))
        change = (sc.start(), "\n" + own + "\n")
        report.append("script block: removed the older header (%d characters), kept the page's own code (%d characters)" % (e - k.start(), len(own)))
    return spans, ah, report, change


def remove_spans(text, spans):
    """Each span is (a, b), taken out, or (a, b, replacement), swapped for the replacement (0.5.1: the page's own rules and code stay)."""
    for sp in sorted(spans, key=lambda x: x[0], reverse=True):
        a, b = sp[0], sp[1]
        if len(sp) == 3:
            text = text[:a] + sp[2] + text[b:]
            continue
        m = re.match(r"[ \t]*\r?\n", text[b:])   # take the line break after the removed part when that leaves an empty line
        if m and (a == 0 or text[a - 1] in "\r\n"):
            b += m.end()
        text = text[:a] + text[b:]
    return text


def carried(ah):
    """The author values of an older header, as PB_CONFIG.header keys; the older header's home (a colour) stands in for the account."""
    h = {}
    for k in ("seat", "session", "questions", "source", "published"):
        if isinstance(ah.get(k), str):
            h[k] = ah[k]
    acct = ah.get("account") if isinstance(ah.get("account"), str) and ah.get("account") else ah.get("home")
    if isinstance(acct, str) and acct:
        h["account"] = acct
    if isinstance(ah.get("headless"), bool):
        h["headless"] = ah["headless"]
    pm = ah.get("period_min", ah.get("period"))
    if isinstance(pm, (int, float)) and not isinstance(pm, bool) and pm > 0:
        h["period_min"] = int(pm)
    return h


def jsdump(v, **kw):
    return json.dumps(v, **kw).replace("</", "<\\/")


def carry_script(fix, detail_off, have_config):
    """The script that puts the older header's author values into PB_CONFIG: the page's own values win."""
    if not have_config:
        conf = {"header": fix}
        if detail_off:
            conf["detail"] = False
        return "<script>\nvar PB_CONFIG = %s;\n</script>\n" % jsdump(conf, indent=2)
    return ("<script>\n/* author values carried over from the older header by inject_stagecraft.py; the page's own values win */\n"
            "PB_CONFIG.header = Object.assign(%s, PB_CONFIG.header);\n%s</script>\n"
            % (jsdump(fix), "if (PB_CONFIG.detail === undefined) PB_CONFIG.detail = false;\n" if detail_off else ""))


def write_atomic(dest, text):
    """0.5.4 patch 1: write the text to a temporary file in the same folder as dest, then os.replace it over dest. dest is the old bytes or the new bytes, never empty
    or half written; if anything fails the temporary file is removed and dest is untouched."""
    tmp = os.path.join(os.path.dirname(os.path.abspath(dest)), "." + os.path.basename(dest) + ".tmp-%d" % os.getpid())
    try:
        with io.open(tmp, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        os.replace(tmp, dest)
    except BaseException:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
        raise


def upgrade_page(a, text, dest):
    """0.5.4: swap the page's Stagecraft style element and script element for this skill's, and bring data-playbook forward. Returns the exit code.
    text is the page read WITHOUT newline translation, so every CRLF of the page is still there; the new parts are written with the page's own line ending."""
    H = HtmlMap(text)
    if H.problem:
        raise Refuse("this page cannot be read safely (%s)" % H.problem)
    snip = io.open(a.snippet, encoding="utf-8").read()
    new = {"style": part(snip, "STYLE").strip(), "script": part(snip, "SCRIPT").strip()}
    crlf = text.count("\r\n")
    eol = "\r\n" if crlf > text.count("\n") - crlf else "\n"
    if eol != "\n":
        new = {k_: v_.replace("\n", eol) for k_, v_ in new.items()}
    ver = re.search(r'PB\.version\s*=\s*"([^"]+)"', snip)
    ver = ver.group(1) if ver else ""
    spans = {}
    for n in ("style", "script"):
        mk = "<!-- PB:%s -->" % n.upper()
        found = [m for m in re.finditer(r"%s\s*(<%s\b[^>]*>.*?</%s>)" % (re.escape(mk), n, n), text, re.S) if not H.in_region(m.start())]
        if not found:
            raise Refuse("the page has no %s element after a PB:%s mark in its real markup, so there is nothing to upgrade" % (n, n.upper()))
        if len(found) > 1:
            raise Refuse("the page carries %d Stagecraft %s elements (a second include); upgrade needs exactly one, so remove the extra by hand first" % (len(found), n))
        spans[n] = (found[0].start(1), found[0].end(1))
    tagm = next((t_ for t_ in re.finditer(r"<div\b[^>]*\bid\s*=\s*[\"']pb-top[\"'][^>]*>", text) if not H.in_region(t_.start())), None)   # patch 1: a pb-top div inside a comment before the real one no longer hides it
    old_ver = None
    if tagm:
        v = re.search(r'\bdata-playbook\s*=\s*(["\'])([^"\']+)\1', tagm.group(0))
        old_ver = v.group(2) if v else None
    if not old_ver:
        raise Refuse("the include's header div (id pb-top with a data-playbook version) was not found in the page's real markup, so its version cannot be brought forward")
    if new["style"] == text[spans["style"][0]:spans["style"][1]].strip() and new["script"] == text[spans["script"][0]:spans["script"][1]].strip():
        print("unchanged: %s already carries Stagecraft %s" % (a.page, ver))
        if a.out:
            write_atomic(a.out, text)
        return 0
    old_script_start = spans["script"][0]
    idx = [i_ for i_, e_ in enumerate(H.scripts) if e_.start() == old_script_start]
    if len(idx) != 1:
        raise Refuse("the page's Stagecraft script could not be matched to one script element of its real markup")
    tag = re.sub(r'(\bdata-playbook\s*=\s*)(["\'])%s\2' % re.escape(old_ver), lambda mm: '%s"%s"' % (mm.group(1), ver), tagm.group(0), count=1)
    edits = [(spans["script"][0], spans["script"][1], new["script"]), (spans["style"][0], spans["style"][1], new["style"]), (tagm.start(), tagm.end(), tag)]
    out = text
    for a_, b_, r_ in sorted(edits, reverse=True):   # the later place first, so an earlier one keeps its place
        out = out[:a_] + r_ + out[b_:]
    inner = new["script"][new["script"].index(">") + 1:new["script"].rindex("</script>")]
    verify_scripts(text, out, {idx[0]: inner}, [])
    # 0.5.4: the line endings of every byte outside the replaced parts are the page's own; prove it before writing
    if eol == "\r\n" and any(v_.count("\n") != v_.count("\r\n") for v_ in new.values()):
        raise Refuse("the upgrade would add bare line feeds to a page that uses CRLF; nothing was written")
    if out.count("\r\n") - sum(v_.count("\r\n") for v_ in new.values()) + sum(text[spans[n_][0]:spans[n_][1]].count("\r\n") for n_ in new) != text.count("\r\n"):
        raise Refuse("the upgrade would change a line ending outside the replaced parts; nothing was written")
    note = ""
    in_place = (not a.out) or (os.path.exists(a.out) and os.path.samefile(a.out, a.page))   # patch 1: --out naming the page itself is an upgrade in place, so it keeps a backup too
    if os.path.exists(dest) and not os.access(dest, os.W_OK):
        raise Refuse("%s cannot be written (it is read-only or locked), so nothing was changed and no backup was made" % dest)
    bk = ""
    if in_place:
        base = a.page + ".pre-upgrade-" + time.strftime("%Y%m%d")
        bk, k_ = base, 1
        while os.path.exists(bk):
            k_ += 1
            bk = "%s-%d" % (base, k_)
        shutil.copyfile(a.page, bk)
        note = "; the page before the change is saved as %s" % bk
    try:
        write_atomic(dest, out)
    except Exception as e_:   # patch 1: dest is untouched (the write goes to a temporary file first); the backup stays unless dest is proven byte-equal to it
        kept = ""
        try:
            same = bool(bk) and os.path.exists(dest) and io.open(dest, "rb").read() == io.open(bk, "rb").read()
        except Exception:
            same = False
        if same:
            os.remove(bk)
        elif bk:
            kept = "; the page before the change is saved as %s" % bk
        raise Refuse("%s could not be written (%s); it was not replaced%s" % (dest, e_, kept))
    print("upgraded: %s -> %s (Stagecraft %s -> %s; style and script replaced, nothing else changed, line endings kept)%s" % (a.page, dest, old_ver, ver, note))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Add the Stagecraft snippet to an HTML page.")
    ap.add_argument("page")
    ap.add_argument("--out", default="")
    ap.add_argument("--snippet", default=os.environ.get("STAGECRAFT_SNIPPET", DEFAULT_SNIPPET))
    ap.add_argument("--seat", default="")
    ap.add_argument("--session", default="")
    ap.add_argument("--account", default="")
    ap.add_argument("--headless", action="store_true")
    ap.add_argument("--questions", default="")
    ap.add_argument("--source", default="")        # 0.4.1: a headless page says "Source: link, question page"
    ap.add_argument("--published", default="")
    ap.add_argument("--period-min", type=int, default=None)
    ap.add_argument("--key", default="")
    ap.add_argument("--defaults-json", default="")
    ap.add_argument("--upgrade", action="store_true")   # 0.5.4: bring the page's Stagecraft style and script up to this skill's version
    a = ap.parse_args(argv)
    try:
        text = io.open(a.page, encoding="utf-8").read()
        dest = a.out or a.page
        has_sc = "data-playbook" in text and re.search(r"""id\s*=\s*["']pb-options["']""", text)
        if a.upgrade:
            if not has_sc:
                print("ERROR: %s carries no Stagecraft, so there is nothing to upgrade (run it without --upgrade to add it)" % a.page, file=sys.stderr)
                return 1
            return upgrade_page(a, io.open(a.page, encoding="utf-8", newline="").read(), dest)   # no newline translation: every CRLF of the page stays
        old = find_old_header(text)   # raises OldHeaderPartial before anything is changed
        orig, changed, old_note = text, {}, ""
        if old:
            changed = {i_: old[3][1] for i_, e_ in enumerate(HtmlMap(text).scripts) if e_.start() == old[3][0]}
            text = remove_spans(text, old[0])
            old_note = "removed the older header (its style rules, header box, detail slider and script) and carried its author values into PB_CONFIG.header; " + "; ".join(old[2])
            if re.search(r"BEGIN Log tab scaffold", text):
                old_note += "; note: the older Log tab scaffold (parley part 4) is also in this page and was left alone, Stagecraft builds its own Log tab"
        if has_sc:
            if not old:
                print("unchanged: %s already carries Stagecraft" % a.page)
                if a.out:
                    io.open(a.out, "w", encoding="utf-8", newline="").write(text)
                return 0
            own = re.sub(r"<!-- PB:(STYLE|SCRIPT) -->\s*<(style|script)\b[^>]*>.*?</\2>", "", text, flags=re.S)   # the page's own text, without Stagecraft's style and script
            cfg = carry_script(carried(old[1]), old[1].get("detail") is False, "PB_CONFIG" in own)
            H = HtmlMap(text)
            if H.problem:
                raise Refuse("this page cannot be read safely (%s)" % H.problem)
            at = next((a_ for a_, b_, k_ in H.regions if k_ == "comment" and text.startswith("<!-- PB:SCRIPT -->", a_)), -1)   # 0.5.2: the real mark, not text that looks like it
            if at < 0:
                e_ = H.last_end("body")
                at = e_[2] if e_ else -1
            text = (text[:at] + cfg + text[at:]) if at >= 0 else (text.rstrip() + "\n" + cfg)
            verify_scripts(orig, text, changed, script_texts(cfg), cfg)
            io.open(dest, "w", encoding="utf-8", newline="").write(text)
            print("repaired: %s -> %s; %s" % (a.page, dest, old_note))
            return 0
        snip = io.open(a.snippet, encoding="utf-8").read()
        style, header, script = part(snip, "STYLE"), part(snip, "HEADER"), part(snip, "SCRIPT")
        cfg = ""
        defaults = read_defaults(a.defaults_json)
        if defaults is None:
            print("note: the settings could not be read, so no defaults were written; Stagecraft uses its own defaults.")
        fix = carried(old[1]) if old else {}
        htexts = read_header_texts()   # 0.4.1: the person's own words for the question-page link; a value the page gives wins
        if "PB_CONFIG" not in text:
            h = {"seat": "unknown author", "session": "", "account": "", "headless": False, "questions": "", "published": "", "period_min": 50}
            h.update(fix)   # the older header's values beat the defaults, a value given on the command line beats both
            for k_, v_ in htexts.items():
                h.setdefault(k_, v_)
            for k, v in (("seat", a.seat), ("session", a.session), ("account", a.account), ("questions", a.questions), ("source", a.source), ("published", a.published)):
                if v:
                    h[k] = v
            if a.headless:
                h["headless"] = True
            if a.period_min is not None:
                h["period_min"] = a.period_min
            if not h["session"] and h["headless"]:
                h["session"] = "headless run, no live session"
            if not h["published"]:
                h["published"] = time.strftime("%Y-%m-%d %H:%M")
            conf = {"header": h}
            if old and old[1].get("detail") is False:
                conf["detail"] = False
            if defaults is not None:
                conf["defaults"] = defaults
            if a.key:
                conf["key"] = a.key
            cfg = "<script>\nvar PB_CONFIG = %s;\n</script>\n" % jsdump(conf, indent=2)
        else:
            if old:
                cfg += carry_script(fix, old[1].get("detail") is False, True)
            if htexts:     # each line sets its key only when the page's own header leaves it empty: a page's own value wins
                cfg += "<script>\nPB_CONFIG.header = PB_CONFIG.header || {};\n" + "".join("if (PB_CONFIG.header.%s == null) PB_CONFIG.header.%s = %s;\n" % (k_, k_, jsdump(v_)) for k_, v_ in sorted(htexts.items())) + "</script>\n"
            if defaults is not None and not re.search(r"(\bdefaults[\"']?\s*:\s*\{|PB_CONFIG\.defaults\s*=)", text):
                cfg += "<script>\nPB_CONFIG.defaults = PB_CONFIG.defaults || %s;\n</script>\n" % jsdump(defaults)
        top = "<!-- PB:STYLE -->\n" + style + "\n<!-- PB:HEADER -->\n" + header + "\n"
        bottom = cfg + "<!-- PB:SCRIPT -->\n" + script + "\n"
        at, end, how = place(text)   # 0.5.2: a place in the page's real markup only, never inside a script, a style, a comment, a textarea or a template
        if end is not None:
            text = text[:end] + bottom + text[end:]
        else:
            text = text.rstrip() + "\n" + bottom
        text = text[:at] + "\n" + top + text[at:]
        verify_scripts(orig, text, changed, script_texts(top + bottom), top + bottom)   # 0.5.2: every other script of the page is byte for byte what it was, or nothing is written
        io.open(dest, "w", encoding="utf-8", newline="").write(text)
        print("injected: %s -> %s (style and header %s)" % (a.page, dest, how))
        if old_note:
            print(old_note)
        if a.headless:
            print("note: headless page; declare no capabilities, the status box will say the author is not watching.")
        else:
            print("publish: declare capabilities db, user (scope profile) and comments so rulings, answers, "
                  "option mirroring and comments work; without them those parts are read-only.")
        return 0
    except OldHeaderPartial as e:
        print("ERROR: %s. Nothing was changed. Remove the older header by hand (its style block, its header box and detail slider, and "
              "the script that holds var AH), or keep the page as it is and do not add Stagecraft to it." % e, file=sys.stderr)
        return 1
    except Refuse as e:
        print("ERROR: %s. Nothing was changed; the page was not written. Place the include by hand (see references/include-spec.md) or fix the page's markup first." % e, file=sys.stderr)
        return 1
    except Exception as e:  # report, never a traceback
        print("ERROR: %s: %s" % (e.__class__.__name__, e), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
