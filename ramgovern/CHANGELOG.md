# Changelog

## 0.2.4

Small follow-ups to the 0.2.3 brake, found in review. Nothing else changes.

- Fix: a slowed program that left the target list while its start time could not be read was dropped from the record without a word, so it stayed slowed with no trace. The log now says `NOT RELEASED, start time unreadable` (once) and the record keeps it; if its id now belongs to another program the log says that and drops it without touching it.
- Hardening: a moved-aside `brake.state.json.unreadable_...` copy gets a name with milliseconds and a counter, so one is never overwritten by another.
- Housekeeping: those moved-aside copies are removed with the other dated files after `retain_days`, and the README lists them among the files made at run time.
- Tests: `tests/brake_scratch_test.ps1` checks that an old moved-aside copy is pruned with the other dated files (still 22 checks); its first wait is longer for a busy machine.

## 0.2.3

From 0.2.3 the brake deletes its own dated files (`procmem-`, `samples-` and `summary-` files) older than 14 days at its first start. To keep older files, put `"retain_days": 0` in `brake.json` before you upgrade (`0` turns the clean-up off; a larger number keeps more). Without a `brake.json`, or with no such line in it, the default of 14 applies.

Found by reading 0.2.2 as an outside implementer would. Each fix has a test.

- Fix: a halted engine was silent. While `govern.stop` is present the engine still exits at once, and now also writes one `SKIP-HALT` line an hour to `govern.log` (kept to one an hour by `govern.halt-noted`). `govern_selfcheck.ps1` checks it.
- Fix: the text `"false"` for `enabled` was read as true, because PowerShell treats any non-empty string as true. `enabled` and `foreground_guard` now accept only `true` or `false` (a boolean or those words); anything else keeps the safe default and says so in the log line.
- Fix, brake: a bad `match` expression or a target with no name stopped the whole cycle before the release step, so a program slowed earlier stayed slowed. Targets are now checked when `brake.json` loads and the bad one is refused, by name, on the `CONFIG` line; target selection runs inside its own error handler and an error there releases what is slowed.
- Hardening, brake state file: written to a temporary file and renamed over the old one; if it cannot be read it is kept under a dated name and the log names what it can; a program whose start time cannot be read is never braked or released by id. `govern_posttick.py` now reads `enabled` by the same rule as the engine.
- Fix, brake: a stopped or crashed brake left programs slowed, and the documented undo did the same. The brake now writes `brake.state.json` (program, start time, affinity, priority) and puts everything back at its next start; `brake.ps1 -Release` does it on demand. A program is matched by id and start time, so a reused id is never touched.
- Fix, brake: the protected list could be walked around with a wildcard name such as `chro*`, and helpers were never checked against it. Wildcards, slashes, colons and `.exe` in a target name are refused, and a protected helper is skipped. Helper patterns are escaped.
- New: the brake removes its own dated files (`procmem-`, `samples-`, `summary-`) older than `retain_days` (default 14, `0` keeps everything), once a day. It removes nothing else and never `govern.log`.
- Hardening: the dashboard's settings block escapes `<` so no header text can close the script tag; the post-tick hook accepts only plain session ids and passes its test-probe path in the environment, not in script text.
- Docs: the sampler's presence trace and its retention, the memory and drive priority caveat on release, and the dashboard header caveat.
- Tests: 34 Python tests (the dashboard test for the header, four post-tick cases), `govern_selfcheck.ps1` for the halt line and the text `"false"`, and `tests/brake_scratch_test.ps1`, which runs the brake against throwaway programs (22 checks). The post-tick test accepts `RAMGOVERN_TEST_MAX_MS` for a busy machine and waits up to a minute for its test child.
- Everything else is unchanged from 0.2.2.

## 0.2.2

- Fix: the dashboard's brake tile now reads "1 storm, 1 error in 1 day" when a count is one, instead of "1 storms, 1 errors in 1 days".
- 33 tests (2 new, for the wording).
- Everything else is unchanged from 0.2.1.

## 0.2.1

- New: a one-page dashboard (`scripts/build_dashboard.py`). Free RAM now, lowest free RAM today, struggling share of the last hour, trims and brakes today, a day-by-hour heat grid, the suggester's table and a Method tab. Needs the `stagecraft` skill from the same repository; without it the script stops with a message and writes nothing.
- Fix: a program that was already slowed when the brake started (for example after the brake was restarted) is now put back to every processor and normal priority on release, instead of staying slowed.
- 31 tests (10 new, for the dashboard).
- The trim engine, the sampler, the suggester and the drive check are unchanged.

## 0.2.0

New, all optional and off until you set them up. The trim engine (`govern.ps1`, `govern.json`) is unchanged from 0.1.0.

- The brake (`scripts/brake.ps1`): slows the background programs you list while you are at the machine, then puts each back as it found it. Never stops, suspends or kills. Ships with no targets and a protected list it will not touch. A target can be braked only while the machine is struggling (`"trigger": "stress"`).
- The sampler (`scripts/sampler.ps1`): one read-only line every 15 seconds, for the suggester.
- The suggester (`scripts/brake_suggest.py`): names programs that were often among the five busiest while the machine struggled. A suggestion is a question for you.
- The drive check (`scripts/disk_health.py`): free space, saturated drives, writes against the maker's rating, drive errors. Settings are optional (`assets/drives.example.json`).
- `scripts/register_brake.ps1`: registers the brake and sampler as logon tasks, with `-DryRun` to look first.
- 21 tests (`tests/`), on made-up data.
- Settings and data for the new parts live in the ramgovern home (`RAMGOVERN_HOME`, else the folder holding `govern.json`, else `.threadops\ramgovern` in your profile).

Not in 0.2.0, planned: engine changes that let a storm halt end by itself, skip trimming when RAM is plentiful and cover Chrome renderers (0.3.0).

## 0.1.0

First release: the trim engine, its settings, the scheduled task, a self-check, the optional Stop hook, the daily summary and a field study.
