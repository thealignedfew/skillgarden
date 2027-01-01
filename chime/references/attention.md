# The attention log: which session called you

When a session plays a sound that needs you (a decision phrase, MAJOR PROBLEM FOUND, RED ALERT, the question sounds, a blocked or ignored tick), chime writes one line and rewrites a small page. Nobody has to remember which session it was.

## What is written

One line per such turn in `<chime home>/attention.jsonl`:

    {"e": 1798605425, "t": "2026-12-29 23:37:05 EST", "seat": "PAYROLL-MGR", "group": "PAYROLL",
     "sounds": ["default", "boing", "important"], "parley": "https://claude.ai/<the seat's page>", "acct": "work"}

- `t` is US Eastern time to the second (EST or EDT), worked out from the clock alone, so it is right whatever zone the PC is set to.
- `seat` is the seat named on the reply's Sound line (or the mid-turn alert's name); a reply with no Sound line gives "a session". `tab` is added only when the session has a CUSTOM tab title (one the person or the seat gave it with /rename) that differs from the seat. The AI-made title is a summary of the session's topic and is never written.
- `group` is the seat name up to its first hyphen, or `other` when the name has no seat shape.
- `sounds` are the names that really played: a sound that was muted or silenced is not listed, and a turn whose attention sounds were all silenced writes no line.
- `parley` and `acct` come from `~/.threadops/parley/pages.json` (written by the parley compile) when it has the seat, and only a `https://claude.ai/` address is kept. Without that file both are empty.
- Never written: the reply text, the question, a topic (not even in the tab title: see `tab` above), a phone number.
- Not written: tick sounds, done, peer, relay, compaction, brakes and low-usage sounds.

## The page

`<chime home>/attention.html` is rewritten after every line. Newest first, a chip per work group, a filter box, sortable columns, the seat a link to its parley. It reloads itself every 20 seconds. `chime.py attention open` opens it in the default browser, `chime.py attention page` prints its path, and `chime.py attention list [--group PAYROLL] [--n 20]` prints the newest lines in the terminal.

## Ageing and two writers

A line older than 7 days is dropped on the next write, and the file keeps at most 2,000 lines. The file is read, extended and replaced whole under `attention.lock` (cleared after 10 seconds if a dead process left it). A writer that cannot take the lock within about 2 seconds writes anyway: a possible lost neighbour line is better than a lost line. The replace is atomic, so the file is always whole. When a dictation in progress hands a turn's sounds to the detached holder, the holder writes the one line for the turn.

Where it lives: the log and the page sit in the chime home (about 370 KB at most). Nothing here can stop a sound or raise an error into a hook. In dry-run mode (`CHIME_DRY_RUN=1`) nothing is written unless `CHIME_ATTN_TEST=1` is set, so a manual probe leaves no line.

## The play log: did the sound play?

`play_log.txt` (in the folder named by `log_dir`, else the chime home) has one line per sound that was asked for, so a missing sound can be traced:

    2026-12-30 18:12:36 | PAYROLL-MGR | ask | voice | PLAYED (powershell exit 0)

- The columns are the time the sound was asked for, the seat (a seat id from the reply's Sound line or the mid-turn alert, else "a session": never a tab title, never any text of a reply or question), the event, the sound's name and what happened.
- What happened: `PLAYED` (PowerShell ran the player and exited 0; a file the media player cannot open also exits 0, so this means the player ran, not that sound came out), `FAILED` (the player did not run or exited with an error, whose first words follow), `MUTED` (the mute file, a Zoom meeting window or the clock, named in brackets), `SILENCED` (silenced on the Soundboard) or `PLAY` (a dry run, written only when `CHIME_PLAY_LOG=1`).
- A question dialog opening is one `ask` line whose sound column reads `voice` (the chime has its own line, and the words are spoken in the session's own voice: see `ask_voice` in `references/config.md`); a dialog the gate refuses is one line `ask | SKIPPED (gate refused)` and nothing sounds or is texted for it.
- A turn held for dictation says how long it waited (`held 12.3 s for dictation`), and one that waited behind another turn's sounds says that too.
- The file is cut to its last 1,000 lines (at most about 100 KB) once it passes 200 KB, through a temporary file and an atomic replace under `play_log.txt.lock`. A log that cannot be written never stops a sound.
- `hold_log.txt` (a line for each turn that waited 0.5 s or more) follows the same folder, the same seat rule and the same cut.
