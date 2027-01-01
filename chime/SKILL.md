---
name: chime
description: "Audible alerts and toasts for Claude Code sessions, so someone running many can hear which one needs them. Use when a reply must open with RED ALERT, MAJOR PROBLEM FOUND or a DECISION NEEDED phrase, when writing the closing Sound line, playing an alert mid-turn, changing a sound, or installing or repairing the hooks. Windows; ships no audio."
---

# chime

One script, one set of rules. Each kind of moment in a Claude Code session has its own sound, and a toast names the session, so a person running many sessions hears which one needs them without looking. Every account installs the skill once and points its hooks at the installed `scripts/chime.py`. A project never keeps its own copy of the script: two copies play twice per turn.

## How it works

- Three hooks run `scripts/chime.py`: `decision` when a turn ends (Stop), `prompt` when the person submits a prompt (UserPromptSubmit), `autocompact` before an automatic compaction (PreCompact; a house that has its own PreCompact script keeps that and installs no chime entry for it). Two optional hooks are for questions. `ask` (PreToolUse on AskUserQuestion) plays a chime and then says "This is <the session's name>. I have a question." in the session's own voice when a question dialog opens, and, only when text alerts are on, texts the person's phone. `notify` (Notification) only texts. Registering `ask` therefore turns that sound and speech on; to turn them off set `ask_voice` to false in `config.json` (the skill ships no `ask` sound, so the hook then plays nothing) or leave the hook unregistered. What leaves the machine when the name is spoken is said in `references/config.md`; the texts are in `references/red-alert.md`.
- At the end of a turn the script picks ONE sound from the reply's first line and from what started the turn, shows a toast, and plays the sound.
- The skill ships no audio. Every event's default sound is a short tone the script generates itself the first time it is needed, into the sounds folder of the person's chime home (see "Your settings live outside this folder"). Nothing is downloaded and nothing is written into this folder. A person can give any event their own mp3 or wav, or another generated tone.
- Python 3 and its standard library only. Sound and toasts work on Windows (PowerShell, the Windows media player, `winsound`). On other systems the script runs and decides but cannot play.
- It never blocks or fails a session. Every hook mode swallows its errors and exits 0.

## Install, repair, verify, contribute

Installing the skill for an account home, repairing its hooks, verifying a change with `CHIME_DRY_RUN=1`, proposing an improvement upstream, the optional third-party sound clips and the full command list are in `references/maintain.md`. Read it before you do any of them. An agent never changes a settings file, a hook or a permission without showing the person the exact edit and waiting for their yes, and nothing goes upstream without it. The sound clips `scripts/fetch_clips.py` can fetch belong to others: the person runs it, never an agent on its own, and downloads at their own responsibility.

## What plays, and when

The Stop hook picks ONE sound for each finished turn, from the reply's FIRST non-empty line only (leading markdown such as `**`, `#` or `>` is ignored). A phrase anywhere else in the reply plays nothing: a reply that only mentions a phrase is not an alarm.

| The reply's first line opens with | Plays | Toast |
|---|---|---|
| RED ALERT (capitals) | `red_alert` alone, then `relay` if the reply carries a baton | RED ALERT: seat, and the words after the phrase |
| MAJOR PROBLEM FOUND | `urgent`, `boing`, `important` (no `done`: a blocked turn did not finish the request) | URGENT + important: seat |
| URGENT DECISION NEEDED | `urgent` | URGENT: seat |
| IMPORTANT DECISION NEEDED, or Decision needed | `default`, `boing`, `important` | Important: seat |
| URGENT AND IMPORTANT | `urgent`, `boing`, `important` | URGENT + important: seat |
| none of these | by what started the turn, below | |

| What started the turn | Plays | Toast |
|---|---|---|
| the person's own prompt | `ack` the moment it arrives, then `done` when it finishes (not after MAJOR PROBLEM FOUND) | Finished: seat |
| a #KeepWarm or #StandReady tick (see the reprompt skill) | `tick`, `tick_ready`, `tick_high` or `tick_low` by loop, `tick_compaction` for #CompactionForm | none |
| another session's message | `peer` | Session message handled: seat |
| anything else (another cron prompt, a background task, a continuation) | nothing, unless the reply opens with a phrase or carries a baton | |

A reply with a `[BATON ...]` block at the start of a line plays `relay` after the opener sound, or in place of `tick`, `peer` or `default`: the person has something to paste. Auto-compaction plays `compact`, and so does a reply that hands over a compaction prompt (its first line opens #CompactionPrep or #SmartCompact, or a line opens "Type /compact"), always as the very last sound. A turn is never chimed twice.

All 21 events, what sets each off and its default tone are in `references/sounds.md`. Ticks, blocked seats, questions, brakes, mute, the clock, silence and the other loop behaviour are in `references/loops.md`. The low-usage alarm is in `references/usage.md`, and RED ALERT in `references/red-alert.md`.

## The two rules the prompt hook gives every session

The `prompt` hook prints both rules, in full once per session and after each compaction and as one short line on every other prompt, so a session does not need to read them here. The wording is a default in the script that a person's config can replace (`references/config.md`).

1. **Blocked on the person: say so loudly.** The reply's first line opens with MAJOR PROBLEM FOUND, and the session plays it mid-turn with `chime.py play major "<SEAT>" "<what is blocked>"` (`play urgent|important|compact|redalert` exist for the other levels). A baton line alone is not enough.
2. **Every reply ends with one Sound line**: the name of the sound the Stop hook will play, then the seat. The name only, never an explanation. The separator is a middle dot, or a spaced full stop when the middle dot is awkward to type.

   ```
   Sound: done · MY-SEAT
   Sound: done + default + boing + important · mid-turn: important · MY-SEAT
   ```

   While muted the line reads `Sound: muted (would play <name>) · SEAT`, and for a silenced sound `Sound: silenced (would play <name>) · SEAT`. The hook reads the seat from this line for the toast.

## Commands

All of them print one line of plain text, or one JSON object with `--json`. Pass `--by <seat>` on every command that changes something, so the change can be traced in `<chime home>/config_log.txt`.

```
chime.py sounds set <event> <file.mp3|file.wav>       copy a file (up to 5 MB) into the sounds folder and play it for that event
chime.py sounds generate <event> [--style STYLE]      make a short tone for that event
chime.py sounds reset <event>                         back to the skill's default for that event (the person's file stays)
chime.py play urgent|major|important|compact|redalert "<SEAT>" "<what>"
```

Only `.mp3` and `.wav` play. The rest (`sounds list`, `sounds styles`, `usage`, `redalert`, `text send`) is in the full command list in `references/maintain.md`; the low-usage alarm is in `references/usage.md`, RED ALERT in `references/red-alert.md`.

## Who called you

When a session plays a sound that needs the person, chime writes one line (the seat, the time, the sound names) and keeps a small page of them: `references/attention.md`. The play log that says whether each sound really played is described there too.

## The Soundboard

`soundboard/SOUNDBOARD.html` is a control page: every sound, a mute on each, a mute for each account's low-usage alarm, a clock in and out, and per sound "replace with my own file", "generate a tone" and "reset to default". It is published by the person's own Claude session as an artifact, and the session applies the page's requests with the commands above. See `soundboard/README.md` and `CONTRACT.md` (the request documents and the JSON the commands print). The page ships no audio.

## Your settings live outside this folder

This folder is replaced whole whenever the skill is updated, so anything kept inside it is lost. Never put local configuration, decisions, tweaks, sound files, notes or edited copies of this skill's files in this folder.

- A person's settings, choices and files go in the per-person folder `~/.threadops/<skill>`, or in the folder named by the environment variable `<SKILL>_HOME` when it is set. It is one folder per person, shared by all of that person's accounts. For this skill: `~/.threadops/chime`, and `CHIME_HOME`.
- A household's own rules for the skill (how it is used in your team, extra steps, preferences that are instructions rather than settings) go in a small private skill named `<skill>-house`, installed beside this one, which says: read the public skill, then these additions. For this skill: `chime-house`.
- An agent that is asked to customise, tune or extend this skill writes to those two places and nowhere else. If a request can only be met by changing a file in this folder, the agent says so and offers the pull request below instead of editing in place.

In this skill the person's settings are `<chime home>/config.json` (the same keys as `chime.json`, merged over it key by key), the sounds in `<chime home>/sounds/` (a path written `user:<file>` points there), and the mute and log files beside them. `references/config.md` lists every key.

## Never

- Run what `fetch_clips.py` downloads: it only saves audio files, and refuses anything that does not look like an mp3.
- Name a module in the config (`usage_server`, `stop_gate`, `tick_dir`) unless the person wrote that path themselves: chime imports and runs those files.
