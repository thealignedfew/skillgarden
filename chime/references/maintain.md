# chime: install, repair, verify, contribute

Moved word for word from SKILL.md on 2026-12-01 so an ordinary turn does not pay for it. Read this file before you install the skill, repair its hooks, verify a change, run the full command list, propose an improvement upstream, or fetch the optional clips. Everything in it still applies; the rules in SKILL.md (the sound tables, the two per-turn rules, "Never") apply as before.

## Install

An agent installs this skill for one account home like this. It never changes a settings file on its own: it shows the exact edit and waits for the person's yes.

1. Copy this whole folder to `<account home>/skills/chime/` (for a default setup, `~/.claude/skills/chime/`).
2. Show the person the three hook entries below, with `<python>` and `<skill folder>` filled in with real paths. After their yes, add them to `<account home>/settings.json`, keeping every other setting as it is. Write the file atomically and check that it is still valid JSON.
3. Find and remove any other hook entry that runs a sound or alert script (project `.claude/settings.local.json` files too). Keeping one would play every turn twice. Never remove an entry that runs `chime.py` itself, whatever its mode (`decision`, `prompt`, `autocompact`, `ask`, `notify`), or a hook the person or their house rules name as theirs (for example a PreCompact script of their own); and add no chime entry for an event another script of theirs already covers.
4. Verify (see "Verifying").

```json
{
  "hooks": {
    "Stop": [{"hooks": [{"type": "command", "command": "\"<python>\" \"<skill folder>/scripts/chime.py\" decision", "timeout": 40}]}],
    "PreCompact": [{"matcher": "auto", "hooks": [{"type": "command", "command": "\"<python>\" \"<skill folder>/scripts/chime.py\" autocompact", "timeout": 40}]}],
    "UserPromptSubmit": [{"hooks": [{"type": "command", "command": "\"<python>\" \"<skill folder>/scripts/chime.py\" prompt", "timeout": 40}]}]
  }
}
```

If the account already has hooks of these kinds, add these entries to the existing lists rather than replacing them.

Two more hooks are optional and are not part of the three above: `PreToolUse` with matcher `^AskUserQuestion$` running `chime.py ask`, and `Notification` running `chime.py notify` (both async, timeout 10). `ask` plays a chime and then says "This is <the session's name>. I have a question." in the session's own voice when a question dialog opens; to keep it silent set `ask_voice` to false in `config.json` (the skill ships no `ask` sound, so nothing then plays). Both hooks text the person's phone when a session is stuck on a question, and only when text alerts are on (see `references/red-alert.md`). Add them only on the person's yes, and tell them that `ask` makes sound and speech. If they are already in settings.json, a repair leaves them in place.

## Verifying

`CHIME_DRY_RUN=1` makes the script print its decision (`TOAST title | body`, `PLAY key (name) vol`) instead of playing it. Point `CHIME_HOME`, `TEMP` and the user profile at a scratch folder so nothing real is touched, then feed the Stop hook one test reply per row of the tables above through a fake transcript: each first-line phrase, a reply that mentions a phrase past its first line (must play `done` or `default`, not the phrase), a duplicate of the same turn (must print `SKIPPED duplicate`), an `autocompact` call, and a `prompt` call (must print valid UserPromptSubmit JSON carrying the two rules). Check that the toast names the seat from the Sound line. Then play one real sound per account to confirm the audio path.

## Propose improvements upstream

When a person or their agent makes a significant improvement to this skill (a fix, a new behaviour, a better default, a clearer instruction), the agent offers, once, to propose it to the public repository (github.com/thealignedfew/skillgarden) as a pull request from a fork. Before asking, it says in plain words what would be shared: the changed files and a short summary of why.

- Nothing is sent without the person's yes. A no is final for that change: the agent does not ask again.
- Nothing personal goes into it: no names, accounts, paths, addresses, settings or sound files from the person's own chime home, no transcripts, no credentials. The agent reads the diff for these before showing it.
- The change is made against the unmodified public skill, never against a customised copy.
- Every pull request is reviewed and tested by the maintainers before any merge, and none is merged automatically. See `CONTRIBUTING.md` in the repository.

## Optional: real sound clips

`scripts/fetch_clips.py` fetches third-party sound clips named in `clips.json` into the person's sounds folder, only when the person runs it. Nothing runs it automatically, and nothing here needs it. The clips are owned by others: the person downloads them for their own local use and is responsible for that download. Run `fetch_clips.py --list` to see the manifest and `--check` to see which clips are present, then give a clip to an event with `chime.py sounds set <event> <file>`.

## The full command list

All of them print one line of plain text, or one JSON object with `--json`. Pass `--by <seat>` on every command that changes something, so the change can be traced in `<chime home>/config_log.txt`.

```
chime.py sounds list [--json]                         each event, its file, whether it is a default, the person's own or a generated tone, and "accepts" (the file types the player plays)
chime.py sounds set <event> <file.mp3|file.wav>       copy a file (up to 5 MB) into the sounds folder and play it for that event
chime.py sounds generate <event> [--style STYLE]      make a short tone for that event; styles: beep double rise fall chord alarm tick soft
chime.py sounds generate --all-missing                make a tone for every event whose chosen file is missing
chime.py sounds reset <event>                         back to the skill's default for that event (the person's file stays)
chime.py sounds styles [--json]                       the recipe of every style, as data
chime.py usage status [--json]                        every account's last usage reading and mute
chime.py usage mute <ACCOUNT> [--cycle | --until "YYYY-MM-DD HH:MM"] [--by SEAT] [--why "text"]
chime.py usage unmute <ACCOUNT> [--by SEAT]
chime.py redalert check|fire|card|uncarded|verdict|list|example ...   the red alert log and each alert's card (references/red-alert.md)
chime.py redalert text-check|text-test|text-send ...                  the phone text (also `chime.py text check|test|send ...`; references/red-alert.md)
chime.py play urgent|major|important|compact|redalert "<SEAT>" "<what>"
```

Only `.mp3` and `.wav` play; other formats are refused with a plain message. `<ACCOUNT>` is a name from the config's `account_names`, an account folder name, or `this`.
