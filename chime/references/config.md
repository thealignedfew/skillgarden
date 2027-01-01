# Configuration

Two files, and only the second is the person's.

1. `<skill folder>/chime.json` holds the skill's defaults. It is replaced by every update. Do not edit it.
2. `<chime home>/config.json` holds the person's overrides, with the same keys, merged over the defaults key by key. `<chime home>` is `~/.threadops/chime`, or the folder named by the environment variable `CHIME_HOME`. It is written by `chime.py sounds set|generate|reset` and may be edited by hand. A missing, unreadable or wrongly typed value means the default: it never stops a sound, and `sounds set` refuses to rewrite a `config.json` it cannot read.

Keys named `names`, `labels`, `account_names`, `words`, `spoken_names` and `texts` are merged one level deep (an entry in the person's file replaces the same entry, other entries stay).

## Sound keys

One key per event (see `sounds.md`): `urgent`, `important`, `boing`, `default`, `tick`, `tick_ready`, `tick_high`, `tick_low`, `peer`, `compact`, `relay`, `tick_compaction`, `ack`, `done`, `questions`, `low_health`, `brakes`, `red_alert`, `escalate`, `abandon`, `ignored`. A value is one of:

- `gen:<style>` a tone the script generates (the skill's defaults);
- `user:<file>` a file in `<chime home>/sounds/` (a missing file falls back to the skill's default);
- `sounds/<file>` a file in the skill's own folder (the skill ships none);
- an absolute path to an `.mp3` or `.wav`;
- `""` for no sound (useful for `ack`).

## Other keys

| Key | Default | Meaning |
|---|---|---|
| `names` | each event's own name | the name of each event on the closing Sound line |
| `labels` | a label for `red_alert` | a plain-words label per event for the Soundboard |
| `account_names` | none | an account home's folder name to the short name shown in the usage toast, for example `{"work": "WORK"}` |
| `sessions_glob` | none | a glob of session registry files (`*.json` with `sessionId`, `name`, `nameSource`, `cwd`) used to name a session when its transcript has no title |
| `usage_server` | none | path of a Python file offering `fetch_raw()` or `fetch_usage()`; without it there is no low-usage alarm (`usage.md`) |
| `usage_alert_pct` | 90 | the alert line, percent |
| `usage_alert_every_min` | 30 | at most one alarm per account per this many minutes |
| `usage_log_from_pct` | 70 | readings at or above this are logged |
| `questions_cooldown_min` | 120 | minutes between `questions` plays across the machine |
| `ignore_after_ticks` | 4 | needy #StandReadyHigh ticks before a seat is ignored |
| `question_addressees` | `["you"]` | the names a "Questions for ..." line may be addressed to |
| `speak_names` | `attention` | `attention`, `all` or `off`. With the optional `edge-tts` package installed, the words chime speaks (a session's name, and for a question dialog the sentence "This is <name>. I have a question.", which includes that name) are sent to an online text-to-speech service, the read-aloud service of Microsoft Edge that the package calls, to be turned into audio; each distinct sentence is sent once and the audio is kept on your PC. Without that package nothing leaves your machine and the Windows voice speaks. |
| `ask_voice` | true | the `ask` hook (a question dialog opening) plays a chime and then says "This is <the session's spoken name>. I have a question." in the session's own voice, the one its name is spoken in after every other sound. `false` turns the chime and the voice off: chime ships no `ask` sound, so the hook then plays nothing unless you give the `ask` event a sound of your own in `config.json`. Muted, or the event `ask` silenced on the soundboard, plays neither. `speak_names: off` does not silence it. With the optional `edge-tts` package installed, the words chime speaks (a session's name, and for a question dialog the sentence "This is <name>. I have a question.", which includes that name) are sent to an online text-to-speech service, the read-aloud service of Microsoft Edge that the package calls, to be turned into audio; each distinct sentence is sent once and the audio is kept on your PC. Without that package nothing leaves your machine and the Windows voice speaks. `chime.py sounds list` (and so the Soundboard's card for the event) words the ask event as "a chime, then the session's own voice" while `ask_voice` is on, unless `labels.ask` sets other words; it lists a file only if you gave `ask` a sound of your own, which is what plays for `ask_voice: false` |
| `ask_chime` | `boing` | the sound before the words (a key of the sound table); `ask` itself is refused and falls back to `boing` |
| `ask_gate_check` | true | the `ask` hook consults the question-dialog gate where the account home's `settings.json` registers it (a script of your own, for example `relay-baton/scripts/ask_gate.py` if you keep such a skill, registered as a PreToolUse hook on AskUserQuestion; none ships with chime, and without one this key does nothing) and the session started after the registration: the hook asks that gate whether it would refuse this dialog, and a refused dialog makes no ask sound and no ask text (the session asks in text instead, and its decision phrase rings and texts). Chime reads the settings file, the folder listing and the session's transcript, and it imports the gate script and calls its `decide()` function, so that script runs inside the hook; chime writes nothing there. The check is optional and is for a script of your own at that path: without such a script nothing happens. The registration time is the stamp in the name of the newest `settings.json.pre-askgate-YYYYMMDD-HHMMSS` backup beside `settings.json` (the registering edit leaves it); two starts must both be at least two minutes after the registration: the session's (the first timestamp in its transcript) and the process's (the creation time of the nearest ancestor of the hook whose image is `claude.exe`, read through Windows). A process that started earlier has no gate (it reads its hooks when it starts, and one process can begin a second transcript, so the transcript alone does not tell), so a dialog there opens even while the gate would say "refused": chime sounds and texts for it as before. So do a home with no such backup, a transcript that shows no start time, a process that cannot be found or read (no `claude.exe` above the hook, another system), a session resumed after the registration (its transcript is old), any error, and `false` here |
| `words`, `spoken_names`, `voice_pool` | none, none, twelve English neural voices and more | how a session's name is spoken (`loops.md`) |
| `seat_id_regex` | none | a regular expression for the shape of a seat id, used to find one in a reply ("Sent by X", "[X]", "seat X") |
| `seat_suffix_regex` | none | a suffix of a session title that is not read aloud |
| `mute_file` | `~/.chime_muted` | the file whose existence mutes chime |
| `mute_during_zoom` | true | mute while a Zoom meeting is open |
| `hold_during_dictation`, `dictation_apps`, `dictation_hold_max_s` | true, `["wispr flow"]`, 300 | wait while a dictation app records |
| `head_gain` | 1.2 | volume factor for a lead session |
| `peer_prefixes` | none | text at the start of a prompt that marks it as another session's relayed message (a literal prefix, not a regex) |
| `notification_prefixes` | none | text at the start of a prompt that marks it as a system notification, not the person |
| `tick_dir` | `~/.reprompt/scripts` | the folder of the reprompt skill's scripts, whose `keepwarm_common` module holds the tick counters |
| `rules_text` | `full_once` | how often the prompt hook injects the whole rules block. `full_once`: the whole block on a session's first prompt and on the first prompt after each compaction, one short line (350 characters at most) on every other prompt, plus the clock-out, mute, silenced-sound or RED ALERT notice only when it differs from what the session was last shown. `full_always`: the whole block on every prompt (how chime behaved before version 21). `short_always`: the short line only. Any other value is `full_once` |
| `stop_gate` | none | path of an optional Python file with `decide(data, config())` and `config()`; when it says `block`, this stop is not the end of the turn and chime stays quiet |
| `transcripts_glob` | `~/.claude/projects/*/*.jsonl` | where `soundboard_sync.py roster` finds session transcripts; when the glob has a `*` followed by a folder named `home` that wildcard is read as the account folder |

`usage_server`, `stop_gate`, `tick_dir` and the question-dialog gate of `ask_gate_check` name files chime imports and runs. Set them only to code you wrote or trust.

`log_dir` is a folder for the logs that record what each turn did: `play_log.txt` (see `references/attention.md`, "The play log"), `hold_log.txt` and `ack_log.txt` (one line per prompt sound, with no prompt text). Leave it out and the first two sit in the chime home and `ack_log.txt` in a `chime` folder under the system temp folder; set it, for example `"log_dir": "~/chime-logs"`, to keep all three in another folder. The attention, text and usage logs stay in the chime home.

## text_alerts: a push text for each fired red alert

One key, a block of its own, off unless `enabled` is true. It holds a secret (the topic), so keep `config.json` out of any shared or published folder.

| Key | Default | What it does |
|---|---|---|
| `enabled` | false | `true` turns the texts on |
| `route` | `ntfy` | the push service; `ntfy` is the only one built |
| `server` | `https://ntfy.sh` | the ntfy server; a plain https address with no path (a self-hosted server works). `http` is accepted only for this machine's own address, for tests |
| `topic` | none | the topic name, 20 to 64 letters, digits, `-` or `_`; make it long and random, because anyone who knows it can read and send to it |
| `daily_cap` | 6 | red alert texts a day, 1 to 500; 0 means no cap; the next is logged and not sent |
| `priority` | `high` | ntfy priority: `min`, `low`, `default`, `high` or `urgent` |
| `link` | none | an https address added to the text when the alert names no page of its own |
| `on_questions` | false | `true` (with `enabled` true) also texts when a reply's first line opens URGENT DECISION NEEDED, IMPORTANT DECISION NEEDED (or Decision needed), URGENT AND IMPORTANT or MAJOR PROBLEM FOUND (or a non-tick reply whose closing "Questions for ..." count went up), and lets a script ask for a text with `chime.py text send` (see `references/red-alert.md`) |
| `question_daily_cap` | 0 | texts a day for these, 1 to 500; 0 (the default) means no cap; counted apart from `daily_cap` (in `text_count_q.json`) so a red alert is never held back by it; one held back by a cap is logged as held back |
| `question_repeat_hours` | 3 | the same seat with the same first line sends one text in this many hours, 0 to 72 (fractions allowed; 0 turns the repeat check off); digits in the line are ignored, so a tick count or a clock time does not make a new question; state in `text_questions.json` |
| `question_permission_prompts` | false | `true` also texts for permission and dialog prompts (the `notify` hook); off by default because permission prompts are frequent. The AskUserQuestion text (the `ask` hook) is always the fixed line "has a question for you", never the question's words |
| `question_text_line` | false | `true` adds a short synopsis to the text: the reply's first line without its opening phrase and without web addresses, at most 100 characters; by default the text has the phrase, the seat and a page link and nothing from the reply. Write first lines as you would a red alert title: no money, names or secrets, because the push server is a public service |
| `question_only_when_out` | false | `true` sends these texts only while the person is clocked out |
| `question_quiet_hours` | none | a window such as `"23:00-08:00"` (local time, 24-hour; `"23:00 to 08:00"` also works). While it is open an ordinary question text (IMPORTANT DECISION NEEDED, a new question count, the `ask` and `notify` hooks) is held, not sent, and one digest text goes out with the first reply or question text after the window ends. URGENT DECISION NEEDED, URGENT AND IMPORTANT, MAJOR PROBLEM FOUND and red alert texts always go at once. Unset, unreadable or equal ends means no window (texts send at any hour, as before). Held texts are in `text_held.json`; `chime.py text check` names the window and the count |

```
"text_alerts": {"enabled": true, "route": "ntfy", "topic": "<a long random name>", "daily_cap": 6}
```

`chime.py redalert text-check` shows the state without printing the topic. The rules for what is sent are in `references/red-alert.md`.

## texts: every sentence chime injects

The prompt hook, the clock, mute, silence, brakes and red alert paragraphs are defaults in `scripts/chime.py` (`DEFAULT_TEXTS`). The config key `texts` replaces any of them by key; a text whose `%` placeholders do not fit is ignored and the default is used.

| Key | Placeholders, in order |
|---|---|
| `prompt_rules` | the Python path, the script path |
| `prompt_rules_short` | none (at most 350 characters; the line a session gets on every prompt after the first) |
| `rules_status_clear` | none (said once when an earlier clock-out, mute or silenced-sound notice no longer holds) |
| `grid` | 22: the sound names (urgent, default, boing, important, urgent, boing, important, tick, tick_high, tick_low, peer, done, ack, urgent, escalate), the ignore count (`%d`), abandon, ignored, questions, the cooldown in minutes (`%d`), relay, compact |
| `clock_out` | since, an optional " (note)" |
| `clock_in` | since |
| `silenced` | the silenced names, comma separated |
| `muted` | the reason |
| `person_clocked_out` | none |
| `brakes_rules` | none |
| `ra_base`, `ra_merited`, `ra_not_merited`, `ra_advice_not_merited` (one `%s`: a date), `ra_example_tag`, `ra_example_note`, `ra_default_by` | the red alert paragraph and commands. `ra_default_by` (default "the person") is the name a verdict or example is recorded under when `redalert verdict` or `redalert example` is given no `--by`: a session passes `--by` with its own name, or its verdict is recorded as the person's own |

A person who keeps their own wording does it here, in their `config.json`, so an update to the skill never overwrites it.
