#!/usr/bin/env python3
r"""contrast_check: compute the contrast of the palette in assets/stagecraft-snippet.html and fail under the floor.

    python -I -B tests/contrast_check.py [path-to-snippet]

It parses the color tokens out of the snippet's style block (the light set on :root and :root[data-ws="default"], the dark
set in the prefers-color-scheme media rule and in the explicit dark rules) and checks, for each set:
  text tokens (--fg --muted --accent --ask --ok --warn) on --bg and on --surface: at least 7:1
  --line on --bg and on --surface: at least 3:1
  and the pairings the components use: --accent on --accent-soft, --ask on --ask-soft, --warn on --warn-soft,
  --bg on --accent (a pressed button), --bg on --fg (the toast): at least 7:1.
0.2.0 adds two more checks:
  reader.contrast "standard": the rules on :root[data-contrast="standard"] are laid over each palette and the same text pairs
  must reach 4.5:1 (the floor of that setting);
  the six workspace colours (--ws-orange and the others, a stripe on the header box) must reach 3:1 on --bg and --surface in both themes.
0.5.0 adds the two themes and the Lines choice (the same values as the parley header):
  the Orange palette (data-ptheme="orange") and the Neutral palette (data-ptheme="neutral", light and dark) are held to the same floors as the default one;
  every palette (default, the six home palettes, Orange, Neutral) carries --line-strong at least 7:1 on --bg and --surface (the Strong choice) and --ctl, the border of a control,
  at least 3:1 on both and equal to --line (the Subtle value, so Lines Off never takes the edge off a control);
  the Lines rules exist (strong takes --line-strong, accent takes --accent, off takes transparent) and are written to beat every palette rule.
0.5.0, second round:
  --line-strong is at least 1.5:1 away from --line (a Strong that looks like Subtle is a failure) and --line-faint (the Faint choice) is at least 1.5:1 on --bg and --surface
  and strictly quieter than --line on both;
  Neutral decides light or dark with the same predicate as every other palette (browser dark and host not data-theme=light, or host data-theme=dark): the rules are put through a
  small cascade (specificity, then source order) for the three host values in both browser settings, the winner must be the dark palette exactly when Auto is dark, and every
  Neutral rule carries its own six workspace colours at 3:1 on its own page and cards;
  every Lines rule out-ranks (or ties and follows) every rule that sets --line.
Exit 0 when every pair passes, 1 otherwise.
"""
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT = os.path.join(HERE, "..", "assets", "stagecraft-snippet.html")
TEXT = ["--fg", "--muted", "--accent", "--ask", "--ok", "--warn"]
NEWTHEME = re.compile(r'data-ptheme="(orange|neutral)"')   # 0.5.0: these rules are read by theme_palettes(), never by the base readers
PAIRS = [("--accent", "--accent-soft"), ("--ask", "--ask-soft"), ("--warn", "--warn-soft"), ("--bg", "--accent"), ("--bg", "--fg")]


def lum(h):
    h = h.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    r, g, b = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    f = lambda c: c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)


def ratio(a, b):
    la, lb = lum(a), lum(b)
    if la < lb:
        la, lb = lb, la
    return (la + 0.05) / (lb + 0.05)


def palettes(css):
    """{'light': {...}, 'dark': {...}} from the rules that define --bg."""
    sets = {"light": {}, "dark": {}}
    rule = re.compile(r"(@media[^{]*\{)?\s*([^{}@]+)\{([^{}]*--bg:[^{}]*)\}")
    for m in rule.finditer(css):
        media, sel, body = m.group(1) or "", m.group(2), m.group(3)
        if "data-home" in sel or NEWTHEME.search(sel):
            continue   # 0.4.4: the six home palettes are checked on their own (home_palettes); 0.5.0: so are Orange and Neutral (theme_palettes)
        dark = "prefers-color-scheme: dark" in media or 'data-ptheme="dark"' in sel or ('data-theme="dark"' in sel)
        toks = dict((k.strip(), v.strip()) for k, v in re.findall(r"(--[a-z-]+)\s*:\s*(#[0-9a-fA-F]{3,6})\s*;", body))
        sets["dark" if dark else "light"].update(toks)
    return sets


def token_sets(css, selector_part, token_re):
    """{'light': {...}, 'dark': {...}} of the tokens matching token_re in the rules whose selector contains selector_part (or, for an empty
    selector_part, in the rules that define the token at all)."""
    sets = {"light": {}, "dark": {}}
    rule = re.compile(r"(@media[^{]*\{)?\s*([^{}@]+)\{([^{}]*)\}")
    for m in rule.finditer(css):
        media, sel, body = m.group(1) or "", m.group(2), m.group(3)
        if selector_part and selector_part not in sel:
            continue
        if "data-home" in sel or NEWTHEME.search(sel):
            continue
        toks = dict((k.strip(), v.strip()) for k, v in re.findall(r"(%s)\s*:\s*(#[0-9a-fA-F]{3,6})\s*;" % token_re, body))
        if not toks:
            continue
        dark = "prefers-color-scheme: dark" in media or 'data-ptheme="dark"' in sel or 'data-theme="dark"' in sel
        sets["dark" if dark else "light"].update(toks)
    return sets


def home_palettes(css):
    """0.4.4: {'orange': {'light': {...}, 'dark': {...}}, ...} from the rules whose selector holds data-home="colour"."""
    out = {}
    rule = re.compile(r"(@media[^{]*\{)?\s*([^{}@]+)\{([^{}]*--bg:[^{}]*)\}")
    for m in rule.finditer(css):
        media, sel, body = m.group(1) or "", m.group(2), m.group(3)
        h = re.search(r'data-home="([a-z]+)"', sel)
        if not h:
            continue
        dark = "prefers-color-scheme: dark" in media or 'data-ptheme="dark"' in sel or 'data-theme="dark"' in sel
        toks = dict((k.strip(), v.strip()) for k, v in re.findall(r"(--[a-z-]+)\s*:\s*(#[0-9a-fA-F]{3,6})\s*;", body))
        out.setdefault(h.group(1), {"light": {}, "dark": {}})["dark" if dark else "light"].update(toks)
    return out


def theme_palettes(css):
    """0.5.0: {'orange': {...}, 'neutral-light': {...}, 'neutral-dark': {...}} from the rules whose selector holds data-ptheme="orange" or "neutral"."""
    out = {}
    rule = re.compile(r"(@media[^{]*\{)?\s*([^{}@]+)\{([^{}]*--bg:[^{}]*)\}")
    for m in rule.finditer(css):
        media, sel, body = m.group(1) or "", m.group(2), m.group(3)
        t = NEWTHEME.search(sel)
        if not t:
            continue
        name = t.group(1) if t.group(1) == "orange" else ("neutral-dark" if "prefers-color-scheme: dark" in media else "neutral-light")
        out.setdefault(name, {}).update(dict((k.strip(), v.strip()) for k, v in re.findall(r"(--[a-z-]+)\s*:\s*(#[0-9a-fA-F]{3,6})\s*;", body)))
    return out


def line_fails(p):
    """0.5.0: the Lines tokens of one palette: --line-strong 7:1 and at least 1.5:1 from --line, --line-faint at least 1.5:1 and quieter than --line,
    --ctl 3:1 on --bg and --surface and equal to --line."""
    fails = []
    for t in ("--line-strong", "--line-faint", "--ctl"):
        if t not in p:
            fails.append("%s missing" % t)
    if fails:
        return fails
    for bg in ("--bg", "--surface"):
        r = ratio(p["--line-strong"], p[bg])
        if r < 7.0:
            fails.append("--line-strong on %s %.2f (7:1)" % (bg, r))
        r = ratio(p["--ctl"], p[bg])
        if r < 3.0:
            fails.append("--ctl on %s %.2f (3:1)" % (bg, r))
        rf, rl = ratio(p["--line-faint"], p[bg]), ratio(p["--line"], p[bg])
        if rf < 1.5:
            fails.append("--line-faint on %s %.2f (1.5:1)" % (bg, rf))
        if rf >= rl:
            fails.append("--line-faint on %s %.2f is not quieter than --line %.2f" % (bg, rf, rl))
    r = ratio(p["--line-strong"], p["--line"])
    if r < 1.5:
        fails.append("--line-strong is only %.2f:1 from --line (1.5:1)" % r)
    if p["--ctl"].lower() != p["--line"].lower():
        fails.append("--ctl %s is not --line %s" % (p["--ctl"], p["--line"]))
    return fails


def spec(sel):
    """Specificity (ids, classes-attributes-pseudo-classes, types) of a simple selector made of html, :root, [attr] and :not([attr])."""
    s = sel.strip()
    b = len(re.findall(r"\[[^\]]*\]", s)) + len(re.findall(r":root", s))
    c = 1 if re.match(r"^html", s) else 0
    return (0, b, c)


def neutral_cascade(css):
    """0.5.0: put the Neutral rules through a small cascade for every host data-theme value (none, light, dark) and browser setting (light, dark).
    The winner must be the dark Neutral palette exactly when Auto is dark: (browser dark and host not light) or host dark. Every Neutral rule carries the six --ws colours, 3:1 on its own page and cards."""
    bad = 0
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)   # a comment is not part of a selector
    rules = []
    order = 0
    for m in re.finditer(r"(@media[^{]*\{)?\s*([^{}@]*data-ptheme=\"neutral\"\][^{}@]*)\{([^{}]*--bg:[^{}]*)\}", css):
        media, sel, body = m.group(1) or "", m.group(2).strip(), m.group(3)
        if "data-plines" in sel:
            continue
        toks = dict((k.strip(), v.strip()) for k, v in re.findall(r"(--[a-z-]+)\s*:\s*(#[0-9a-fA-F]{3,6})\s*;", body))
        rules.append({"sel": sel, "media_dark": "prefers-color-scheme: dark" in media, "toks": toks, "spec": spec(sel), "order": order})
        order += 1
    if len(rules) != 3:
        print("  FAIL Neutral: found %d rules, want 3 (light; dark under the browser setting; dark by the host attribute)" % len(rules))
        return 1
    for r in rules:
        ws = [k for k in r["toks"] if k.startswith("--ws-")]
        fails = []
        if len(ws) != 6:
            fails.append("%d workspace colours, want 6" % len(ws))
        for k in ws:
            for bgk in ("--bg", "--surface"):
                x = ratio(r["toks"][k], r["toks"][bgk])
                if x < 3.0:
                    fails.append("%s on %s %.2f (3:1)" % (k, bgk, x))
        bad += len(fails)
        print("  %s Neutral rule %s carries its own workspace colours at 3:1%s" % ("PASS" if not fails else "FAIL", ("[dark, browser]" if r["media_dark"] else ("[dark, host]" if 'data-theme="dark"' in r["sel"] else "[light]")), "" if not fails else " [" + "; ".join(fails) + "]"))

    def matches(r, host, browser):
        if r["media_dark"] and browser != "dark":
            return False
        if ':not([data-theme="light"])' in r["sel"] and host == "light":
            return False
        if 'data-theme="dark"' in r["sel"].replace(':not([data-theme="dark"])', "") and host != "dark":
            return False
        return True

    for host in ("none", "light", "dark"):
        for browser in ("light", "dark"):
            auto_dark = (browser == "dark" and host != "light") or host == "dark"
            hit = [r for r in rules if matches(r, host, browser)]
            win = max(hit, key=lambda r: (r["spec"], r["order"])) if hit else None
            is_dark = win is not None and lum(win["toks"]["--bg"]) < 0.2
            ok = win is not None and is_dark == auto_dark
            bad += 0 if ok else 1
            print("  %s Neutral with host data-theme=%s in a %s browser is %s (Auto is %s)" % ("PASS" if ok else "FAIL", host, browser, "dark" if is_dark else "light", "dark" if auto_dark else "light"))
    return bad


def lines_beat_palettes(css):
    """0.5.0: every Lines rule must out-rank, or tie with and follow, every rule that sets --line (so a palette can never win over the reader's Lines choice)."""
    bad = 0
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)   # a comment is not part of a selector
    setters, lines_rules = [], []
    pos = 0
    for m in re.finditer(r"(@media[^{]*\{)?\s*([^{}@]+)\{([^{}]*)\}", css):
        sel, body = m.group(2).strip(), m.group(3)
        if "data-plines" in sel:
            lines_rules.append((spec(sel.split(",")[0]), m.start(), sel))
        elif re.search(r"--line:\s*#", body) and ("data-home" in sel or "data-ptheme" in sel or "data-theme" in sel or "data-ws" in sel or sel.strip().startswith(":root")):
            setters.append((max(spec(x) for x in sel.split(",")), m.start(), sel))
    if not setters or not lines_rules:
        print("  FAIL no --line setters (%d) or no Lines rules (%d) found" % (len(setters), len(lines_rules)))
        return 1
    worst = max(setters)
    for sp, at, sel in lines_rules:
        loses = [s for s in setters if s[0] > sp or (s[0] == sp and s[1] > at)]
        ok = not loses
        bad += 0 if ok else 1
        print("  %s Lines rule %s (specificity %s) beats every rule that sets --line (highest %s)" % ("PASS" if ok else "FAIL", sel[:60], sp[1:], worst[0][1:]))
    return bad


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT
    html = io.open(path, encoding="utf-8").read()
    css = re.search(r"<style>(.*?)</style>", html, re.S).group(1)
    sets = palettes(css)
    bad = 0
    for name in ("light", "dark"):
        p = sets[name]
        need = set(TEXT + ["--bg", "--surface", "--line", "--accent-soft", "--ask-soft", "--warn-soft"])
        missing = sorted(need - set(p))
        if missing:
            print("FAIL %s palette is missing tokens: %s" % (name, ", ".join(missing)))
            bad += 1
            continue
        print("%s palette: %d tokens" % (name, len(p)))
        for t in TEXT:
            for bg in ("--bg", "--surface"):
                r = ratio(p[t], p[bg])
                ok = r >= 7.0
                bad += 0 if ok else 1
                print("  %s %s on %s %s: %.2f:1 (need 7:1)" % ("PASS" if ok else "FAIL", t, bg, p[t], r))
        for bg in ("--bg", "--surface"):
            r = ratio(p["--line"], p[bg])
            ok = r >= 3.0
            bad += 0 if ok else 1
            print("  %s --line on %s: %.2f:1 (need 3:1)" % ("PASS" if ok else "FAIL", bg, r))
        for a, b in PAIRS:
            r = ratio(p[a], p[b])
            ok = r >= 7.0
            bad += 0 if ok else 1
            print("  %s %s on %s: %.2f:1 (need 7:1)" % ("PASS" if ok else "FAIL", a, b, r))
        lf = line_fails(p)
        bad += len(lf)
        print("  %s lines (Strong 7:1, controls 3:1, controls equal Subtle)%s" % ("PASS" if not lf else "FAIL", "" if not lf else " [" + "; ".join(lf) + "]"))
    std = token_sets(css, 'data-contrast="standard"', r"--[a-z-]+")
    for name in ("light", "dark"):
        p = dict(sets[name])
        p.update(std[name])
        print("%s palette with reader.contrast standard: %d overridden token(s)" % (name, len(std[name])))
        if not std[name]:
            print("FAIL no standard-contrast rule found for the %s palette" % name)
            bad += 1
        for t in TEXT:
            for bg in ("--bg", "--surface"):
                r = ratio(p[t], p[bg])
                ok = r >= 4.5
                bad += 0 if ok else 1
                print("  %s %s on %s %s: %.2f:1 (need 4.5:1)" % ("PASS" if ok else "FAIL", t, bg, p[t], r))
        for a, b in PAIRS:
            r = ratio(p[a], p[b])
            ok = r >= 4.5
            bad += 0 if ok else 1
            print("  %s %s on %s: %.2f:1 (need 4.5:1)" % ("PASS" if ok else "FAIL", a, b, r))
    ws = token_sets(css, "", r"--ws-[a-z]+")
    for name in ("light", "dark"):
        toks = ws[name]
        if len(toks) != 6:
            print("FAIL %s workspace colours: found %d, want 6" % (name, len(toks)))
            bad += 1
        for t in sorted(toks):
            for bg in ("--bg", "--surface"):
                r = ratio(toks[t], sets[name][bg])
                ok = r >= 3.0
                bad += 0 if ok else 1
                print("  %s %s %s on %s: %.2f:1 (need 3:1) [%s]" % ("PASS" if ok else "FAIL", t, toks[t], bg, r, name))
    # 0.4.4: the six home palettes (reader.palette "home"), each light and dark, held to the same floors as the neutral one
    homes = home_palettes(css)
    if sorted(homes) != ["blue", "green", "orange", "pink", "purple", "yellow"]:
        print("FAIL home palettes found: %s, want the six colours" % ", ".join(sorted(homes)))
        bad += 1
    for col in sorted(homes):
        for name in ("light", "dark"):
            p = homes[col][name]
            need = set(TEXT + ["--bg", "--surface", "--line", "--accent-soft", "--ask-soft", "--warn-soft"])
            missing = sorted(need - set(p))
            if missing:
                print("FAIL home %s %s palette is missing tokens: %s" % (col, name, ", ".join(missing)))
                bad += 1
                continue
            worst = 99.0
            fails = []
            for t in TEXT:
                for bg in ("--bg", "--surface"):
                    r = ratio(p[t], p[bg]); worst = min(worst, r)
                    if r < 7.0:
                        fails.append("%s on %s %.2f" % (t, bg, r))
            for bg in ("--bg", "--surface"):
                r = ratio(p["--line"], p[bg])
                if r < 3.0:
                    fails.append("--line on %s %.2f (3:1)" % (bg, r))
            for a, b in PAIRS:
                r = ratio(p[a], p[b]); worst = min(worst, r)
                if r < 7.0:
                    fails.append("%s on %s %.2f" % (a, b, r))
            fails += line_fails(p)
            bad += len(fails)
            print("  %s home %s %s: lowest text pair %.2f:1%s" % ("PASS" if not fails else "FAIL", col, name, worst, "" if not fails else " [" + "; ".join(fails) + "]"))
    # 0.5.0: the Orange and Neutral palettes, held to the floors of the default one, then the Lines rules
    themes = theme_palettes(css)
    if sorted(themes) != ["neutral-dark", "neutral-light", "orange"]:
        print("FAIL theme palettes found: %s, want neutral-dark, neutral-light, orange" % ", ".join(sorted(themes)))
        bad += 1
    for name in sorted(themes):
        p = themes[name]
        need = set(TEXT + ["--bg", "--surface", "--line", "--accent-soft", "--ask-soft", "--warn-soft"])
        missing = sorted(need - set(p))
        if missing:
            print("FAIL theme %s is missing tokens: %s" % (name, ", ".join(missing)))
            bad += 1
            continue
        worst, fails = 99.0, []
        for t in TEXT:
            for bg in ("--bg", "--surface"):
                r = ratio(p[t], p[bg]); worst = min(worst, r)
                if r < 7.0:
                    fails.append("%s on %s %.2f" % (t, bg, r))
        for bg in ("--bg", "--surface"):
            r = ratio(p["--line"], p[bg])
            if r < 3.0:
                fails.append("--line on %s %.2f (3:1)" % (bg, r))
        for a, b in PAIRS:
            r = ratio(p[a], p[b]); worst = min(worst, r)
            if r < 7.0:
                fails.append("%s on %s %.2f" % (a, b, r))
        fails += line_fails(p)
        bad += len(fails)
        print("  %s theme %s: lowest text pair %.2f:1%s" % ("PASS" if not fails else "FAIL", name, worst, "" if not fails else " [" + "; ".join(fails) + "]"))
    if "orange" in themes and not (ratio("#ffffff", themes["orange"]["--surface"]) >= 7.0):
        print("FAIL Orange: white text on the card is under 7:1"); bad += 1
    for choice, want in (("strong", "--line: var(--line-strong)"), ("accent", "--line: var(--accent)"), ("faint", "--line: var(--line-faint)"), ("off", "--line: transparent")):
        ms = [m for m in re.finditer(r"([^{}@]*\[data-plines=\"%s\"\][^{}@]*)\{([^{}]*)\}" % choice, css)]
        ok = len(ms) >= 1 and any(want in m.group(2) for m in ms) and all(m.group(1).count(":root") >= 4 for m in ms)   # accent has a second rule: Neutral falls back to --ctl
        bad += 0 if ok else 1
        print("  %s Lines %s: rule found, takes %s, written with at least four :root to beat every palette rule" % ("PASS" if ok else "FAIL", choice, want.split(": ")[1]))
    bad += neutral_cascade(css)
    bad += lines_beat_palettes(css)
    # 0.3.2 adds the shortcut list, its toggle and the Method contents bar to this list; 0.3.3 replaces the toggle (gone) with the key button of Bind Shortcuts and the refusal line (--ask on the panel's own surface).
    # 0.3.1: the floating tabs, the strip and the draft line take their colours only from tokens that are checked above:
    # the tab's text and border are --accent on --surface (hover and open: --accent on --accent-soft), the strip and the draft line sit on --surface,
    # the draft line's text is --muted (on --surface: 7:1 above). A literal colour in one of these rules would escape the check, so none is allowed.
    for sel, want in (('.pb-ftab {', ("color: var(--accent)", "background: var(--surface)")), ('.pb-ftabs[data-mode="strip"][data-on="1"] {', ("background: var(--surface)",)), ('.pb-draft {', ("color: var(--muted)",)),
                     # 0.3.2: the shortcut list and its toggle, the contents bar of the Method tab: text --fg, --muted or --accent on --surface (checked above), borders --line or --accent
                     ('.pb-flist {', ("background: var(--surface)", "color: var(--fg)", "border: 1px solid var(--line)")), ('.pb-flist-dl dd {', ("color: var(--muted)",)),
                     ('.pb-opt .pb-bind-k {', ("color: var(--accent)", "background: var(--surface)", "border: 1px solid var(--accent)")), ('.pb-bindrow .pb-bind-m[data-bad="1"] {', ("color: var(--ask)",)), ('.pb-method-nav {', ("background: var(--surface)", "border: 1px solid var(--line)")),
                     ('.pb-method-nav a {', ("color: var(--accent)",))):
        m = re.search(re.escape(sel) + r"([^{}]*)\}", css)
        body = m.group(1) if m else ""
        decls = [d.strip() for d in body.split(";") if d.strip() and not d.strip().startswith("box-shadow")]   # a shadow is not a text or background colour
        literal = [c for d in decls for c in re.findall(r"#[0-9a-fA-F]{3,6}\b|rgba?\([^)]*\)", d)]
        ok = bool(m) and all(w in body for w in want) and not literal
        bad += 0 if ok else 1
        print("  %s %s uses palette tokens (%s)%s" % ("PASS" if ok else "FAIL", sel.strip(" {"), "; ".join(want), "" if ok else " [missing rule, token or a literal colour: %s]" % literal))
    print("RESULT:", "OK" if not bad else "%d failing pair(s)" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
