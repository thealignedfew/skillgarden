# Changelog

All notable changes to headroom (called usage-mirror up to 1.0.0). The version is kept in the `SKILL.md` header, `scripts/common.py` (`VERSION`), the `user_agent` in `config.example.json` and here; the tests check that they agree.

## 1.1.4

- Fix: a model is priced only by its own name. Up to 1.1.3 a model missing from the rates file took the price of the longest listed name it started with, so Opus 5.5 and 5.6 were priced as Opus 5, Sonnet 5.5 and 5.6 as Sonnet 5, and Fable 5.2 as Fable 5, with no "unpriced" chip. The dollar figures for those models ran high, most of all for cache reads. Now only a trailing date (`-YYYYMMDD`) or a bracketed tag such as `[1m]` is taken off the name. A model still not listed is left unpriced, and the page says so, as the skill always promised.
- The example rates file is read again from the public pricing page (its `as_of` says when): 23 models, including Opus 5.6 and 5.5, Sonnet 5.6 and 5.5, Fable 5.2, Mythos 5.2 and Haiku 5.5. Haiku 5.5 costs more for prompts over 100,000 tokens. Only its lower price is listed, and the file's note says so.
- Your rates file is not updated for you. An update never overwrites the `rates.json` in your headroom home. Compare it with the new `rates.example.json` (or the pricing page) and copy the new models in. Until you do, the newer models show as unpriced, with the chip, instead of at the old, too-high price.
- Tests: a newer model is never priced as an older one whose name it starts with, and a date or a tag is still taken off.
- The meters, forecasts, charts and tables are unchanged.

## 1.1.3

- New: a page can say it is a sample. When the data holds a `sample_note` text (1 to 300 characters), `build_page.py` shows it in a notice under the page heading and writes "(made-up sample)" into the page title and "A made-up sample of the Headroom page" into the page description. Data without the key builds exactly the page it built before. The week generator sets the note, so a page built from the generated week says plainly that its numbers are made up.
- New: `python tests/make_week_fixture.py OUTDIR --now YYYY-MM-DDTHH:MM:SSZ` fixes the clock. The same seed and the same `--now` give the same week and the same page.
- Fix: the generator's notes now say what the code does (a compaction in about one session in eight, at a random time in the last six days), and an unused variable is gone.
- Tests: the sample note (title, description, notice, hostile text kept inert, bad values refused, with and without node), the `--now` reader, and the generated week page carrying its sample note.
- The meters, forecasts, charts and tables are unchanged.

## 1.1.2

- New: `tests/make_week_fixture.py`, a generator for one made-up week of use (two accounts, about sixty sessions, a quiet night, a busy midweek day, a lighter weekend, typed turns, a timed self-prompt loop, messages from other sessions, three priced models, an hourly history of both plan meters with one seven-day reset), and a current meter reading, so a sample page built from the page template looks like real use. `python tests/make_week_fixture.py OUTDIR --page` writes the week and builds `OUTDIR/out/headroom.html`. The same seed gives the same week.
- Tests: the muted grey is now also checked on a hovered table row, in both themes (the hover tint blended over the panel colour, where table rows sit: 4.81 to 1 in the light theme, 4.90 in the dark); and the week fixture is checked to build a full page with meter readings, priced models only, and identical output for the same seed.
- Nothing in the page, the scripts or the settings changes.

## 1.1.1

- Page: the muted grey (`--ink-3`) in the light theme is darker, from `#6B7483` to `#636C7B`. The old value gave 4.36 to 1 on the page background, under the 4.5 to 1 that small text needs; the new one gives 4.9 to 1 on the page background, 5.3 to 1 on white panels and 4.56 to 1 on the table-row tint. The dark theme was already above 5.6 to 1 and is unchanged.
- Page: a one-line meta description, so a link preview or a browser tab list says what the file is.
- Tests: the light and dark muted greys are checked against every background they sit on, and the description is checked.

## 1.1.0

- Renamed from usage-mirror to headroom: the skill name, the folder, the titles, the page file (`headroom.html`, was `usage_mirror.html`), the user agent (`headroom/1.1.0`), the test file (`tests/test_headroom.py`) and the text. Nothing else about the behaviour changed.
- New settings home: `~/.threadops/headroom`, or the folder named by the `HEADROOM_HOME` environment variable. The config is `<headroom home>/config.json`; the rates file, history and built page default to `rates.json`, `history/` and `out/` in the same folder unless the config names other places. `init_config.py` writes there.
- Old places kept as aliases, read only when `<headroom home>/config.json` is absent: the `USAGE_MIRROR_CONFIG` environment variable, then `~/.config/usage-mirror/config.json`. A one-line notice on stderr suggests moving the file. Paths written inside an old config keep working. The leak scan reads `HEADROOM_LEAK_TERMS` and still reads `USAGE_MIRROR_LEAK_TERMS`.
- `SKILL.md` carries the two sections every skill in the repository carries, "Your settings live outside this folder" (with `HEADROOM_HOME` and a private `headroom-house` skill for household rules) and "Propose improvements upstream". They replace "The settings rule" and "Contributing upstream".
- `config.example.json` and every document that names a path updated.

## 1.0.0

First public release, generalised from a private page that mirrored a fleet of sessions.

- Collector: reads Claude Code transcripts from any number of account homes, incrementally, one row per response, duplicate-safe; turn origins; compaction markers; titles. No message text is stored.
- Page: one self-contained HTML file. Totals, plan meters with forecast, daily and hourly history, outliers review, models and sessions tables, light and dark themes.
- Meters: live read of the account usage endpoint with the account's own sign-in, a saved-copy fallback, per-model weekly windows from both `seven_day_<name>` keys and the `limits` array, extra usage where reported, and a stored history of every reading.
- Forecast: straight-line run-out between consecutive readings, with the arithmetic shown.
- Outliers: a 12-hour review (any window length) with room for the agent's own observations.
- Settings live in a config file outside the skill folder (`USAGE_MIRROR_CONFIG`, an alias since 1.1.0); rates in a separate file; `config.example.json` and `rates.example.json` ship.
- `init_config.py` first-run helper, `leak_scan.py` publish gate, synthetic fixture and tests.
- Not included from the private original: Codex, desktop agent-mode and OpenHands collectors, the typed-housekeeping heuristic, the seat map and the public scrubbed view. See the whitepaper, open topics.
