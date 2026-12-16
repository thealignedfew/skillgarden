# Changelog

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
