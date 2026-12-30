# Changelog

## 0.5.4, 2026-12-30: a page no longer scrolls sideways on a phone, and an older page can be brought forward

- Found by running the demo's self-test at a true phone width for the first time. A headless Chrome window is never narrower than 500 px, so every earlier run that said 360 or 420 px was really 500 px. At a true 360 px the demo page scrolled 19 px sideways in all six tabs, and the Review list's table was 404 px wide in a 313 px column.
- The include file (`assets/stagecraft-snippet.html`), two changes. (1) The detail row in the header (the label, four buttons and the slider, set in one line) is wider than a 360 px window and pushed every page sideways; below 520 px it now wraps. This has been so for as long as the row has been in the header (0.3.2 fixed a 2 px overflow at 400 px and no more). In a study of 89 real pages built with the include, 86 scrolled sideways at 360 px; the wrap alone brings that to 43. (2) A table that the ladder cannot fit even after cutting, shrinking and wrapping (the Review list: a number column and a column of three buttons leave no room at 360 px) now stacks into small cards as the last resort, as a prose table already did, so the page does not scroll sideways. This applies only in a window of 720 px or less; in a wider window a table that fits no other way behaves as before (it scrolls). `tables.narrow_screen: page_scroll` is unchanged. A stacked table has no header row to click, so it cannot be sorted by header; the filter box still works (said in `references/layout.md`).
- Rollout for pages that already carry an older include (the injector leaves such a page alone, so it keeps its old include): `python scripts/inject_stagecraft.py <page> --upgrade` swaps only the include's style element and script element (found after the PB:STYLE and PB:SCRIPT marks, in the page's real markup) for this version's and brings `data-playbook` forward. The page's header box, its PB_CONFIG and its own scripts are not touched, and before writing, every other script of the page is checked to be byte for byte what it was. The page is read and written without newline translation: a CRLF page stays CRLF, a BOM is kept. A second run changes nothing; `--out` writes a copy; without `--out` the page is saved first as `<page>.pre-upgrade-<date>` beside it (never over an older copy) and the name is printed. A page with two includes, or with no `pb-top` header div, is refused with nothing written. New `tests/test_inject_upgrade.py`.
- New `tests/run_selftest_widths.py` and `tests/cdp_selftest.js`: the demo page's self-test at 12 headless widths (500 to 1920) and 5 true phone widths (320, 360, 375, 390, 414, through the DevTools protocol; node 22 or later), both modes, with Chrome profiles in a folder you choose (`--temp`) and removed after each run. `--quick` runs three widths. All 34 runs pass, 106 of 106 checks without capabilities and 111 of 111 with the stand-in.
- The demo's check "a filter re-runs the ladder" now proves the re-run (the ladder state or the column widths must change, unless the table is stacked), knows every ladder state (natural, font, taken, cut, wrapped, cut-floor, wrapped-floor, stacked) and fails on a name it does not know. In 0.5.3 an unknown name ranked as the mildest state; the new check found `cut-floor` at once.
- A page check that tests layout should include a true phone width (360 px), not a headless window of 500 px: see `references/layout.md`, "Check before publishing". `scripts/host_publish_check.py` is unchanged (it does not open a browser).
- The version is 0.5.4 in `SKILL.md`, the include file and the demo page. No setting of the include and no default of the include changed.

## 0.5.3, 2026-12-29: a prose table that spills out of its section stacks, and the demo's self-test passes at every window width

- The include file (`assets/stagecraft-snippet.html`): a table marked `data-pb-prose` (sentences in its cells) stacked into small cards only below a 640 pixel column. In a column a little wider than that, a long word that cannot break (a setting name such as `PB_CONFIG.defaults`, an address) could hold the table a few pixels wider than its section, so the table spilled out of it. Found by the demo's own layout lint at window widths of about 770 to 1180 pixels (the Method tab's "Hard-coded and assumed values" table, 5 pixels over at an 820 pixel window). The table now stacks when, after the ladder is reset, it still overflows its column. No setting and no default changed; a prose table that fits is laid out exactly as before.
- The demo page's self-test (`assets/demo-page.html`) was run for the first time at fifteen window widths from 360 to 1920 pixels, in both modes (without and with the capability stand-in). Before this release it passed at only six of those widths (520, 900, 1100, 1400, 1600 and 1920) and failed one to three checks at the rest. Three of the four failures were wrong assumptions in the test, not faults in the page: (1) "with measure the same paragraph stays held to its line length" wanted either a paragraph under two thirds of its column or the whole column, and failed on a 75 character cap that is 70 to 84 percent of a short column, which is held and not flagged; (2) "a filter re-runs the ladder" wanted the natural size at any window of 1141 pixels or more, but one long note row needs a smaller font in a column narrower than its note, so the test now asks that a filter never makes the ladder harsher than it was; (3) "T-101 never breaks at its hyphen" measured the height of a cell that its row had stretched (other cells wrapping at a phone width), and now counts the lines of the text itself. The fourth failure was the table above.
- The version is 0.5.3 in `SKILL.md`, the include file and the demo page. No setting or default changed.

## 0.5.2, 2026-12-17: the injector no longer writes inside a page's own script, and a link drawn after load is set at once

- `scripts/inject_stagecraft.py`. The injector took the first `<body ...>` and the last `</body>` it found in the page's text. A page whose only `<body>` sits inside a JavaScript string (a script that builds an iframe: `fr.srcdoc = '<!doctype html><html><head></head><body>' + ...`) got the style, the header and tens of thousands of characters of Stagecraft inside that string, and the page's own script no longer parsed; the run printed `injected` and nothing else. Now it reads the page's real markup first (a small reader that knows comments, the text of script, style, textarea, title and iframe, and the content of a template) and chooses its places there only: after the page's own `<body ...>`, else after its `</head>`, else after its leading doctype, title, meta, link and style tags; the script goes before the page's own `</body>`, else at the end. The older-header search reads the same real markup, so header-looking text inside a string or a comment is not an older header. A page that cannot be read safely (a comment, script, style, textarea, iframe or template that never closes) is refused with the reason, and nothing is written.
- The check after injecting: before the file is written, every real script of the page outside the header's own span must be byte for byte what it was (the only allowed differences are the older header's script taken out or cut back to the page's own code, and the scripts Stagecraft adds), and the content of every template, textarea and iframe of the page must be unchanged. If not, the injector writes nothing and prints which script differs.
- Links: a link drawn after load, or whose address changes, is set the moment it appears (a MutationObserver on added links and on `href` changes; the shape of parley 2.43). In 0.5.1 such a link was set only when it was pressed or focused. The demo's self-test has two checks for it: a late link with no press, and a link that cannot take focus or a press (hidden, tabindex -1, pointer events off).
- Tests: new `tests/test_inject_placement.py` (made-up pages: a body and a head end inside a script string, inside a comment, a textarea, a style, a template and an iframe, a real head end with one inside a string, a `</body>` inside a string after the real one, a script and a comment that never close, a forced bad place that the check catches, the older header together with the string-body shape, header-looking text in a string, the page reader and the check on their own). The demo's self-test has two new link checks. Built on 0.5.1.

## 0.5.1, 2026-12-17: links open in the browser by every way, the older header no longer takes the page's own code with it

- Links. A reader reported that a link opened in the Claude app instead of the browser. The default (`links.claude_pages` = `browser`) and the toggle (Options, "Claude links open in") are unchanged. What was missing: the rule ran in a click listener only, so a middle click (Chrome fires `auxclick`, not `click`) and a right-click "Open link in new tab" left the link as written. Now the include sets the link at load on every link, again on the link under the pointer or focus at pointerdown, mousedown, auxclick, click, contextmenu, focusin and Enter, and on every link when the reader changes the choice. The same function and values as the parley header.
- `scripts/inject_stagecraft.py`. When it replaced the older header it removed the whole style block and the whole script block that held the header's rules and code, so the page's own CSS and code in the same block went too, and the output said nothing about it. Now it takes out only the header's own rules and code, keeps the page's own, says what it removed and kept, and refuses, changing nothing, when it cannot tell the two apart (a page's own code that uses `AH`, a function after `var AH` that is not the header's, an @media block that mixes the header's rules and others, a style block with none of the header's rules).
- Checks. `scripts/host_publish_check.py` names the line and the call of each unguarded `window.claude` use, and no longer counts the include's own script (it reads `window.claude` once into `caps.present`, which the check cannot see). The include warns when tabs are declared and no block claims one.
- Skill text: a single wrapper around the whole page is one block for `data-pb-tab` (components.md, Named tabs).
- Tests: new `tests/test_inject_older_header.py` (31 checks, made-up pages); the demo page's self-test has two new link checks; `test_host_publish_check.py` has new cases. No colour, palette or setting default changed.
- Built on 0.5.0.

## 0.5.0, 2026-12-14: Orange and Neutral themes, and a Lines choice

- An update for all artifacts, built together with the parley header: the same attribute names and the same colour values in both headers.
- Theme gains Orange and Neutral (`data-ptheme="orange"` and `"neutral"`; setting `reader.theme`; the key `t` cycles five). Orange is one dark palette whatever the browser says: page #602c07, cards #78390c, white text (8.8:1 on the card); the cards are the lightest orange that still holds every tinted text token at 7:1. Neutral drops the account colour and follows the page's own light or dark setting exactly as Auto does (the browser, unless the host page sets data-theme); it sets the six workspace colours itself.
- New Lines choice beside Theme (`data-plines`, setting `reader.lines`): Subtle (today's line, the default, nothing moves), Strong (a tint of the line that reaches 7:1 on the page and the cards and is at least 1.5:1 from Subtle on every palette), Accent (the account colour; Neutral falls back to Subtle), Faint (Subtle mixed about halfway into the card colour, never under 1.5:1 on the page or the card; for a reader who finds the lines too prominent), Off (no edges on boxes, tables and tabs).
- New tokens in every palette: `--line-strong`, `--line-faint` and `--ctl`. `--ctl` is the border of a control (inputs, buttons, selects, chips, key caps) and is always the Subtle value, so Lines Off never takes the edge off a control. Page authors: use `--ctl` for a control's border and `--line` for a rule or a box.
- Orange and Neutral hold to the 7:1 floor and ignore the Standard contrast setting. The new rules carry `html:root:root:root` so they beat every account palette.
- `tests/contrast_check.py` checks the two themes, `--line-strong` (7:1 and at least 1.5:1 from Subtle), `--line-faint` (at least 1.5:1 on the page and the card, quieter than Subtle) and `--ctl` (3:1, equal to `--line`) on every palette, that Neutral decides light or dark as Auto does under every host setting and carries its own workspace colours, and that the Lines rules exist and win. The demo's own self-test counts 38 settings. The catalog (`options/catalog.json`) lists the new choices.
- Stagecraft only. The parley header has its own file and its own install.

## 0.4.6 text fixes, 2026-12-08 (the include file and its version are unchanged)

- New `scripts/host_publish_check.py` and `tests/test_host_publish_check.py`: the check a publishing host runs on one page before storing it. It removes comments that name the owner (the owner's word list comes from the host), parses every inline script, and exits 0 to store the page or 1 to refuse it, with one "refused:" line per problem. Read its header.
- `references/components.md` names `references/include-spec.md` as the reference for the include file.
- SKILL.md: "While `coach.tips` is on" named a value the option does not have; it now says unless `off`, with the two other values. The Files section names the checks in `tests/`, and step 5 of "Building a page" names the host check.

## 0.4.6, 2026-12-04: Important dates, feed or document, total rows

- Six points out of a review of a Stagecraft page.
- The floating block is now "Important dates" on every page. `PB_CONFIG.dates` lists dated events (`label`, `date`, `time`, `key`, `note`); the key date (the one marked `key`, else the first) is shown first and set apart; "Data through" sits beneath as its own part. A page with no `dates` shows the same block as before under the new title.
- "Behind" is defined: a source has a `kind`, "feed" (the default) or "document". Only a feed can be behind, and only against the newest feed; a document shows "dated <date>" and is never behind. The rule is the tooltip of the "Data through" title.
- A table row with `class="pb-total"` is a total row: heavy rule above and below, a tinted band, bold figures. It belongs in the tfoot so that sorting leaves it at the bottom.
- Skill text: a headline card whose series exists carries it; notes under a table are three or four bullets, each opening with its figure or date in bold.
- No setting default changed. Existing pages keep working: `sources` without `kind` are feeds.

## 0.4.5, 2026-12-02: shorter SKILL.md and references (no behaviour change)

- Moved word for word into the new `references/include-spec.md`, read only when changing the include file or the scripts: the pixel rules of the floating Options, Shortcuts and list of shortcuts, the reader-side notes of components.md (list of shortcuts, Bind Shortcuts, idle tab, author status, unsent text, link mechanics), the four test rows of the Files table, the full scrub text, and "Limits of this release".
- SKILL.md says the older parley header is replaced in one place (step 2 of "Building a page"), not four. The scrub section is shorter.
- The publish check section and the setting `check.mode` now say that the hook applies only where `hooks/stagecraft_gate.py` is registered in the person's settings file.
- `references/layout.md`, "Check before publishing": kept as the by-eye list, with a first line that says what the self-test already covers.
- Description cut from 862 to 337 characters, trigger words kept (publish a page, dashboard, report, tracker, a page that looks wrong).
- Version stays 0.4.5: no script, include file, demo or setting default changed.

## 0.4.5: close an idle tab (a signal, not a closer)

- A page can now tell a tab-closer browser extension how long its tab may sit idle. Options, Close this tab when idle: follow the extension's own setting (the default, nothing is sent), never, or after 15 minutes, 30 minutes, 1 hour or 2 hours. The choice is the reader's own, per page, kept in that browser only.
- The signal is window.top.postMessage({ type: "pb-tab-close", v: 1, idleMin: N }, "*"), sent at load when a choice is on and again on every change; idleMin 0 means off. data-pb-close-idle="N" on the html element is a fallback and is removed when off. The extension answers { type: "pb-tab-close-ack", v: 1, present: true, idleMin }; with no answer in one second the page says in one plain line that nothing will close the tab, and adds the address in PB_CONFIG.tabcloseHelp when the page gives one. The page itself never closes anything.
- Two settings: reader.tab_close (the default choice, "extension") and reader.tab_close_prompt ("off" by default; "on" shows a small skippable form once per page and browser).
- The demo page's self-test checks the signal, the attribute, off, no choice and the answer.

## 0.4.4: page colours "home"

- reader.palette gains "home": the whole page wears its account home's palette (orange, purple, green, yellow, blue or pink), light and dark, always high contrast. The colour comes from the page's own header home (PB_CONFIG.header.home, upper or lower case) or, with none, from the account's entry in reader.palette_map. With neither the neutral palette stays and one warning says why. The default stays "neutral"; no default is changed by this release.
- The six palettes are copied from the parley header snippet (sha1 9249e9231410). When that file changes colour, this one follows and the hash is noted here again.
- Two things differ from the parley values, both so the text pairs this skill checks reach 7 to 1: the tint behind the --ask text in the dark palettes (#3a1f05 to #221203, orange #40200f to #3b1d0e) and two orange tints (light --accent-soft #f6e6d2 to #f8ecdc, dark --accent-soft #3e2c14 to #302210). Text colours, backgrounds, lines and accents are exactly parley's. --warn and --warn-soft are this skill's own, the same in all six.
- tests/contrast_check.py now checks all six home palettes, light and dark (12 sets), against the same floors as the neutral one.

## 0.4.3: three page widths

- `layout.page_width` has three values: `wide` (the new default: up to `layout.max_width_px`, now 1440, centred, with a clear band each side), `fill` (no cap, the same band) and `reading` (one 980 pixel column). Before this, `fill` was the default and capped at 1600. A page whose reader chose `fill` or `reading` keeps that choice; the cap now applies to `wide` only.
- The reader changes the width per page without opening a settings file: a "Page width" choice in the Options panel and the `w` key (Wide, Fill, Reading). It is kept in the reader's browser, so two readers of one page do not affect each other.
- The clear band beside the content on a window wider than 1140 pixels is 128 pixels (was 120).
- The demo page's self-test has a check for the three widths and the `w` key; it passes at 1920, 1280 and 700 pixels in headless Chrome. Two older checks fail in that headless run at 1280 and 700 pixels exactly as they do on 0.4.2 (a filter-and-hidden-column ladder check and a measured-paragraph check); they are not caused by this change.
- The version is 0.4.3 in `SKILL.md`, the include file and the demo page. `layout.page_width` and `layout.max_width_px` changed their defaults; no other setting did.

## 0.4.2: no owner name in a served page

- New `scripts/served_scrub.py`: removes the comments (HTML, CSS, JS) that name the page's owner from a page's source, and nothing else. The owner's words are a local list (`scrub_terms.txt`), so the script itself names nobody. Dry run by default, `--apply` rewrites and saves the original. A page the lexer cannot read is left alone.
- New `tests/test_served_scrub.py`: made-up names, tricky inputs (`//` in a string or a regex, a quote in a regex, template literals, a CRLF page, an exempt marker), then `node --check` on every inline script before and after for any real page named.
- `SKILL.md` has a section on it, "What a served page must not carry". Why: a kit that keeps its history as comments puts the owner's name and dated rulings into the source of every page it builds, shared pages included.
- `references/publishing.md`, "Publishing as another account": says to read the whole saved copy of an existing page before an update (a large page's read returns only its head; a session that skips the rest is refused as unread), to allow the MCP server's tools when the artifact tools come from one, and to keep the route in one helper script.
- The version is 0.4.2 in `SKILL.md`, the include file and the demo page (the smoke test keeps the three equal); nothing else in the include file changed, and no setting or default changed.

## 0.4.1: a headless page says Source

- On a page published headless the header's owner line no longer reads "Questions: the author's question page". It reads "Source: link" and "question page": link opens the page the copy was made from, the second link opens the author's question page. One new optional header field, `source` (the http or https address of the page the copy was made from), and one optional field, `questions_label`, for the second link's words. With one address only that link shows; with neither the line is hidden. A page published from a live session is unchanged.
- The injector takes `--source URL`, and carries `source` over when it replaces an older header that has one.
- Two new text settings in the Header group, `header.question_link_live` and `header.question_link_headless` (51 settings in all; they act on the agent, no default of an existing setting changed): the person's own words for the question-page link on a live page and on a headless page. `options.py header-texts` reports what the person set; the injector writes it into `PB_CONFIG.header` as `questions_live` and `questions_label` unless the page gives its own, and the include file shows it as plain text cut at 40 characters. With neither set, every page the injector writes is byte for byte what it was.
- The version is 0.4.1 in `SKILL.md`, the include file and the demo page. No existing setting's default changed.

## 0.4.0: first public release

This is the first version published outside the project it grew in. Versions 0.1.0 to 0.3.4 were internal drafts and are not listed.

What the release contains:

- The include file (`assets/stagecraft-snippet.html`): author header, Options panel, themes, sortable and filterable tables, column tools, tooltips with history, summary cards and chips, signed rulings, ask cards, named tabs, a Log tab and a Method tab, a detail slider with one Pin to top button, a list of shortcuts that can be rebound, drafts that survive a refresh, and layout rules that make a page fit its window.
- A catalog of 49 settings in nine groups (`options/catalog.json`) and the script that reads and saves them (`scripts/options.py`), in three layers: the catalog's defaults, your own file, a project file.
- The injector (`scripts/inject_stagecraft.py`) that adds the include file to an existing page and replaces the older header of the parley skill when a page carries one.
- The optional publish check (`hooks/stagecraft_gate.py`): reminds or refuses, as `check.mode` and `method.tab` say.
- References for layout, components and publishing, a demo page on made-up data with a self-test that runs in a browser, and the seven-section Method tab skeleton.

Changed from the last internal draft (0.3.4), for the public release:

- The version is 0.4.0 in `SKILL.md`, the include file and the demo page.
- A README with install, the one command, the settings layers and the limits.
- Three small checks in `tests/`: the palette's contrast, the syntax of every inline script, and a smoke test that runs the scripts against an empty temporary home.
- The demo page and the include file no longer name a person, a session or a real page: the demo's sample link and session id are made up, and the test fixtures for link handling are written in two pieces.
- `SKILL.md` no longer points to the internal build log; the reference for every part is `references/components.md`.
- No setting's default changed.
