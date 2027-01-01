# ramgovern

A Working Set Governor for Windows machines that run many Claude Code sessions at once.

Each Claude Code session is a `claude.exe` process that holds a few hundred MB of RAM even while it sits idle, waiting for its next prompt. VS Code adds an extension host per window. Run dozens of sessions and idle processes fill physical memory, the machine starts paging, and the window you are actually using lags.

ramgovern pages idle sessions out of RAM on a schedule. It never kills, suspends or restarts anything. A trimmed process keeps running and pulls its pages back the moment it needs them.

Not affiliated with Anthropic or Microsoft. "Claude Code", "VS Code" and "Windows" are named only to say what this works with.

Version 0.3.3. New in 0.2.0: an optional brake that slows background programs you name, a read-only sampler, a suggester that names programs worth braking, and a drive check. New in 0.2.1: a one-page dashboard, and the brake now puts back a program that was already slowed when it started. New in 0.2.2: the dashboard says "1 storm" and "1 error" when the count is one. New in 0.2.3: a halted engine leaves one line an hour in `govern.log`, the text "false" no longer turns trimming on, the brake checks its targets, remembers what it slowed and can put it back (`-Release`), and clears its own old files. New in 0.2.4: small brake follow-ups (see the changelog). New in 0.3.0: a storm halt can end by itself after a time you set (`storm_resume_minutes`, off by default), a scheduled run can be skipped when memory is plentiful (`skip_above_free_mb`, off by default), and the self-check says "needs a quiet machine" instead of failing when memory is short. Always on in 0.3.0: the process that tripped the storm rule is left alone for a day (when `storm_action` is `stop`), the front window and the AI-host parents are read again right before a trim, one process snapshot replaces per-process queries (a failed snapshot stops the run before any trim), and DRY and APPLY lines end their skipped counts with `exempt N recheck N`. New in 0.3.1: a run that waited for the run lock looks at `govern.stop` again, every number setting is read strictly (a text value keeps the default and says so; `stage` joined the strict reader in 0.3.2), a skipped run always keeps its summary stamp, ages are measured in UTC, the front window is checked once more per process right before its trim, and two self-check cases that failed on folder paths with a space and on machines with sessions older than a week are fixed. New in 0.3.2: square brackets in the settings or log path, and in the install path with one exception, work for the engine, its summary, the task registration, the brake, the sampler and the self-check (the exceptions are under Limits: the three Python helpers, `pagesin_sentinel_pattern`, and a look-alike folder beside the install folder), `stage` is read strictly and a fraction under 2 runs as stage 1 with a note, the skipped counts end `gone N` and an APPLY line says `trimmed T of N idle`, the dashboard no longer counts dry runs as storms, and a new hand-run test, `tests/engine_032_test.ps1`, checks the engine changes, including a real trim of one throwaway process it starts itself and the per-process re-check before a trim. New in 0.3.3: the `resident` figures on an `APPLY` line are on one basis, the processes actually trimmed (the idle set's size has its own token), and the post-tick hook reads only its own parent chain instead of a list of every process, and loads what only a trim needs only when it trims. How a process is trimmed is unchanged from 0.1.0. See [CHANGELOG.md](CHANGELOG.md).

## How it works

A **trim** is one Win32 call, `EmptyWorkingSet` (psapi), on one process. Windows moves that process's resident pages to the standby list, then to the compressed store, then to the pagefile. Nothing is lost and there is nothing to undo: the process faults pages back in on demand.

A trim on its own does not last, because idle sessions regrow within the hour as they wake for their own work. So `govern.ps1` runs on a scheduled task every 5 minutes and trims whatever is idle at that moment:

1. **Collect candidates.** At stage 1 that is every `claude.exe`. At stage 2 it also includes VS Code's extension-host processes (`Code.exe --type=utility --utility-sub-type=node.mojom.NodeService`).
2. **Run the idle test.** A candidate must use under 0.05 CPU-seconds across `idle_seconds` (default 10). It must also not have grown more than `recent_cpu_seconds` since the previous run. A VS Code host must have been quiet for `code_idle_runs` x `cadence_minutes`.
3. **Apply the guards.** These are never trimmed:
   - the foreground window's process;
   - any process on the Governor's own ancestor chain;
   - names in `exclusions`;
   - processes younger than the minimum age;
   - VS Code's main process, renderers, GPU, network-service and crashpad processes, whatever the settings say;
   - a VS Code host that is the direct parent of a live `claude.exe` or `codex.exe`. That host carries an AI coding extension, and trimming it just before its sessions wake makes it fault its whole heap back at once.
4. **Trim, then watch for 30 seconds.** The run records resident memory and free RAM before, at 2 s and at 30 s, and the system page-in rate.
5. **Halt on a storm.** If a trimmed process climbs above `storm_threshold_pct` of one CPU core over 10 s within those 30 s, that is a page-in storm. The Governor writes `govern.stop` and every later run exits at once until a person reads and deletes that file. While the file is there each hour's first run writes one `SKIP-HALT` line to `govern.log` saying how long it has been halted, so a quiet log is not the only sign. A trim that makes something thrash should stop the tool, not repeat every 5 minutes. With `storm_resume_minutes` above 0 (default 0, so a person decides), a halt the engine itself wrote ends by itself after that many minutes: only a scheduled run that may trim does it, the file is moved aside as `govern.stop.cleared_<stamp>`, a `RESUMED` line in `govern.log` names the halt time and the process, and, when `storm_action` is `stop`, that process is left alone for a day after the halt could end (`govern.exempt.json`; with `log` no exemption is written). A halt file you made by hand never resumes.

Every run writes one line to `govern.log`. Once an hour the scheduled run also writes `summary-YYYYMMDD.md`: runs, MB released, regrow between runs, storms, failures and a VS Code renderer watch.

### Optional: trim right after an unattended turn

If you run sessions unattended on a timer (a scheduler re-prompts each session every N minutes), the best moment to page a session out is right after its own scheduled turn ends. `govern_posttick.py` is a Claude Code **Stop hook** for that. Your scheduler writes `<posttick_state_dir>\<session_id>.json` with `{"last_tick": "<local ISO time>", "stopped": false}` whenever a scheduled turn starts. When the hook sees a Stop event within `posttick_window_seconds` of that tick, it spawns `govern.ps1 -Mode self` detached against its own session's `claude.exe` and exits; its own work takes well under 200 ms, though on a busy machine the Python start alone can take longer. Since 0.3.3 it finds its session by reading its own parent chain, so its time no longer grows with the number of processes on the machine; it falls back to a list of every process only when a step of the chain cannot be read, and its log line says which answered (`via chain` or `via snapshot`). Without those files the hook does nothing. Skip it if you have no unattended sessions; the scheduled task does the main work.

## Requirements

- Windows 10 or 11, Windows PowerShell 5.1 (built in). No admin rights: a user can trim their own processes.
- Python 3.8+ only for the optional Stop hook and its test.
- A pagefile. Trimmed pages go to the pagefile, so a machine with the pagefile disabled gains little.

## Install

1. Copy this folder anywhere, for example `C:\Tools\ramgovern\`. Everything finds its files relative to `govern.ps1`, and `govern.json`, the log, the state file and the summaries live beside it.
2. Look before you trim. This lists what would be released and changes nothing:
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\wstrim_probe.ps1
   powershell -NoProfile -ExecutionPolicy Bypass -File .\govern.ps1 -Mode task -List
   ```
3. Run the self-check. It uses a temp copy of the settings with `enabled: false`, so it never trims, and takes a few minutes (longer on a machine that is short of memory; a timing case that fails then is reported as `SKIP`, and a run with skips exits 2, so run it again when the machine is quiet):
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\govern_selfcheck.ps1
   ```
4. Register the scheduled task (once, as the user whose sessions should be trimmed):
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\register_task.ps1
   ```
   The task runs every 5 minutes but trims nothing while `govern.json` has `"enabled": false`. Each run writes a `DRY` line instead. Read a few of those first.
5. Turn it on: set `"enabled": true` in `govern.json`. The file is re-read every run, so there is nothing to restart.
6. Optional, stage 2: set `"stage": 2` to include idle VS Code extension hosts. Watch the log for a day at stage 1 first.
7. Optional, the Stop hook: add it to the `Stop` hooks in your Claude Code `settings.json`, with `async` so it never delays a turn:
   ```json
   { "hooks": [ { "type": "command", "command": "python", "args": ["-I", "C:/Tools/ramgovern/govern_posttick.py"], "timeout": 5, "async": true } ] }
   ```
   Run `python govern_posttick_test.py` first. It uses a temp folder and trims nothing. Run from a Claude Code session, its first case also proves the hook finds its own `claude.exe`; from a plain terminal that case checks the "no claude.exe ancestor" path instead.

8. Optional, the slash command: copy `SKILL.md` into a `ramgovern` folder in your Claude Code skills directory to get `/ramgovern status | on | off | pid <n>`.

## The brake and the drive check (0.2.0, optional)

Two more parts, both off until you set them up. Neither stops, suspends or kills anything.

**The brake.** While you are at the machine, it slows the background programs you list: fewer processor threads, below-normal priority, and low memory and disk priority. When you have been away for ten minutes each one gets back the affinity and priority it had before. It exists for programs that other programs start behind your back and that take most of the machine for minutes at a time (a scheduled spreadsheet refresh, an emulator, a sync client). It ships with no targets, so until you add one it only writes the memory and drive lines described below.

1. Check the sampler, which writes one read-only line every 15 seconds (free RAM, commit charge, total processor use, the application in front, seconds since the last key or mouse input, the five busiest processes). Together those lines show when you were at the machine and what you were using, so they stay on your disk and nothing sends them anywhere. The suggester and the dashboard's suggestion table use the application in front (as a share per program); nothing in this edition reads the idle seconds. The brake removes these files after `retain_days` while it is running (below); the sampler on its own removes nothing, so if you run only the sampler, delete old `samples-` files yourself. A pass costs a small fraction of one core. One run, one line:
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\sampler.ps1 -Once
   ```
   `register_brake.ps1` (step 4 below) runs it all day.
2. After a day or two, ask which programs are worth a brake:
   ```
   python scripts\brake_suggest.py --days 7
   ```
   It counts how often each program was among the five busiest, at half a core or more, while the machine was struggling (free RAM under 500 MB, commit over 95 percent, or processor use over 90 percent; change them with `--free-mb`, `--commit-pct`, `--cpu-pct`). A program that is often in front of you is your own work and is never suggested, and neither is anything on the protected list or already a target. A suggestion is a question for you, not an order.
3. Add a target only after you have seen it cause trouble. Copy `assets/brake.example.json` as `brake.json` in the ramgovern home and set `name` (the process name without `.exe`), a `match` that keeps your own copies out (a regex over the command line; empty means every copy), `enabled`, who approved it and why. The running brake re-reads the file within one interval and logs a `CONFIG loaded` line. A target with `"trigger": "stress"` is braked only while the machine is already struggling, whether or not you are there.
4. Register the two tasks, once, by hand. Look first:
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\register_brake.ps1 -DryRun
   powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\register_brake.ps1
   ```
   They run as you, without elevation, one copy each, started at logon.

The brake refuses a protected list even if `brake.json` names one: Windows itself, `claude`, `Code`, explorer, dwm, the Defender engine, PowerShell, conhost, Zoom, Chrome and Edge. The suggester also leaves out `python` and `node`, because slowing them slows your agents. A target name must be a plain program name: no wildcards, slashes or colons, and no `.exe`. A target that breaks that rule, or whose `match` is not a valid regular expression, is refused and named on the `CONFIG` line of `govern.log`; the other targets keep working. A helper is braked only if it is not on the protected list. The brake keeps `brake.state.json` beside `govern.log`: each slowed program with the affinity and priority it had, and its start time. If the brake is stopped or crashes while a program is slowed, the next start puts it back, and so does `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\brake.ps1 -Release`. If `brake.state.json` cannot be read, it is kept under a dated name (`brake.state.json.unreadable_...`), the log names the programs it can and says how to put one back by hand (restart it, or set its priority to Normal and its affinity to every processor in Task Manager). A program whose start time cannot be read is left alone, and the log says so. Memory and drive priority go back to the Windows defaults, not to whatever the program had before.

Undo a target by setting its `enabled` to false. To undo the brake: stop its scheduled task, run the `-Release` line above, then `Unregister-ScheduledTask -TaskName ramgovern-brake -Confirm:$false` and end its PowerShell process. Once a day, while it is running, the brake also deletes its own dated files (`procmem-`, `samples-` and `summary-` files, and any moved-aside `brake.state.json.unreadable_...` copy, by the date in the file name) that are older than `retain_days`, and it does this at its first start after you upgrade. The default is 14; `0` keeps everything; set it in `brake.json` before you upgrade if you want to keep older files. A moved-aside `brake.state.json.unreadable_...` copy is the only record of what the brake had slowed when its state file broke; it is removed with the other dated files after `retain_days`, so copy one somewhere else if you want to keep it. It never removes `govern.log`. Apart from this clean-up, the only file the edition removes is `govern.halt-noted`, which a resumed storm halt deletes after it moves `govern.stop` aside.

**The drive check.** Reads the brake's once-a-minute lines and says, in plain lines, whether a drive is short of room, saturated, or being written faster than its rating allows over five years, and lists drive errors from the last day:
```
python scripts\disk_health.py
```
It works without any settings. Copy `assets/drives.example.json` as `drives.json` to name your SSDs and give each disk's rated terabytes written; without that the endurance line is skipped and says so. It also reads the drives' own wear and temperature counters where Windows lets an ordinary user read them.

**Where the new parts keep their files.** In the ramgovern home: the folder named by the environment variable `RAMGOVERN_HOME`, or else the folder holding `govern.json` (the script's folder or the one above it), or else `.threadops\ramgovern` in your user profile. That is `brake.json`, `drives.json`, `govern.log`, `samples-YYYYMMDD.jsonl` and `procmem-YYYYMMDD.jsonl`.

**Tests.** `python -B -m unittest discover -s tests` runs 40 tests (`-B` keeps Python from leaving `__pycache__` folders in the install folder) on made-up samples, drives and dashboard data. They change no setting and start or stop no process; the dashboard test runs `tasklist` (a read-only list of running programs), because the dashboard script does. `tests/brake_scratch_test.ps1` is a separate, hand-run test that starts and stops its own throwaway `ping.exe` and `cmd.exe` programs and slows only those: its targets match a mark that only their own command lines carry (before 0.3.2 its first target matched every `ping.exe` on the machine). `tests/engine_032_test.ps1` is another hand-run test, of the 0.3.2 engine changes; it really trims, but only a throwaway process it starts itself (see Files).

**The dashboard (0.2.1, optional).** One page of free RAM now, the lowest free RAM today, how much of the last hour the machine struggled, trims and brakes today, a day-by-hour heat grid of when it struggled, and a table of programs the suggester would ask you about. It reads the sampler's lines, `govern.log` and `brake.json`, and a Method tab explains how every figure was worked out. It needs the `stagecraft` skill from the same repository installed; without it the script stops with a message and writes nothing.
```
python scripts\build_dashboard.py
```
The page is written to `dashboard\ramgovern-dashboard.html` in the ramgovern home; `--out`, `--days` and the limits that count as "struggling" (`--free-mb`, `--commit-pct`, `--cpu-pct`, `--late-pct`) can be changed. It is a capture, rebuilt whenever you run the script.

## Settings (`govern.json`)

The engine ignores keys it does not know. The table shows the shipped values. If a key is missing from the file the engine falls back to a cautious value: `enabled` false, `stage` 1, `targets` `["claude"]`, `exclusions` `["Code","explorer","dwm"]`; the others fall back to the values shown.

| Key | Shipped | What it does |
|---|---|---|
| `enabled` | `false` | Master switch. Off: every run only looks and writes a DRY line. On: idle processes are trimmed. |
| `stage` | `1` | 1 = `claude.exe` only. 2 = also VS Code extension hosts (limited by `code_types`). Read strictly: text that is not a number, a negative number, `NaN`, `Infinity`, `true` or `false`, a list such as `[2]` or an object keeps stage 1 with the note `stage is not a number of zero or more, treated as 1`. A value under 2 runs as stage 1: 0 and 1 with no note, a fraction (0.5, 1.5, 1.9999) with the one note `stage V is not a whole number, treated as 1`. The comparison is exact when the number's decimal form holds the value exactly; a value already rounded to 2 when the settings are read (`1.9999999999999999999e0`, written with an exponent, or a long run of nines) runs as stage 2 with no note. A value of 2 or more runs as stage 2; above 2 it carries the note `stage N treated as 2`, N as written (3.7, 40). A missing key is stage 1 with no note. The notes are on the run's `DRY`, `APPLY` or `SKIP-FREE` line only, not on `SKIPPED`, `REFUSED` or other lines. The idle set that `-List` prints has none (the run's line after it does); `-ListCode` prints none and shows the stage that runs, 1 or 2. |
| `targets` | `["claude","Code"]` | Process names (no `.exe`) the Governor may trim; the stage filters this list. |
| `code_types` | `["utility:NodeService"]` | Which VS Code process kinds may be trimmed. This list can only narrow; no other kind is ever trimmed. |
| `code_idle_runs` | `2` | Runs a VS Code host must stay quiet before it counts as idle (2 x 5 min = 10 minutes). |
| `code_min_age_minutes` | `10` | A VS Code process younger than this is never trimmed, so a new window's extension host can finish loading. 0 = off. |
| `claude_min_age_minutes` | `2` | The same for `claude.exe`. 0 = off. |
| `idle_seconds` | `10` | Seconds of near-zero CPU that make a process idle (5 to 300). |
| `foreground_guard` | `true` | Never trim the foreground window's process, or a process that used CPU since the last run. Off is for testing only. |
| `recent_cpu_seconds` | `0.5` | CPU time since the previous run above which a process counts as active and is skipped. |
| `cadence_minutes` | `5` | How often the task runs. Changing this does not re-register the task; the log notes a MISMATCH until the trigger matches. |
| `exclusions` | `["explorer","dwm"]` | Names never trimmed, whatever the stage. |
| `storm_threshold_pct` | `50` | Share of one CPU core, over 10 s within 30 s of a trim, that counts as a page-in storm (10 to 100). |
| `storm_action` | `"stop"` | `stop`: write `govern.stop` and halt until a person deletes it (or until `storm_resume_minutes`). `log`: record the storm and carry on. |
| `storm_resume_minutes` | `0` | A halt this engine wrote ends by itself after this many minutes, in a scheduled run (0 to 10080). 0 = wait for a person. A hand-made `govern.stop` never resumes. |
| `skip_above_free_mb` | `0` | A scheduled run that finds at least this much free memory (MB) writes one `SKIP-FREE` line and trims nothing. 0 = never skip. |
| `summary_hour_interval` | `1` | Hours between rolling daily summaries; the first run after 00:05 also finalizes the previous day. 0 = off. |
| `task_lock_wait_seconds` | `90` | How long a scheduled run waits for a post-turn run to release the run lock before giving up its slot (0 to 280). |
| `task_name` | `"ramgovern"` | Scheduled task name, used for the cadence check. If you register the task under another name (`register_task.ps1 -TaskName`), set it here too. |
| `log_path` | `""` | Log file; empty = `govern.log` beside `govern.json`. |
| `pagesin_sentinel_pattern` | `""` | Optional path pattern to an external monitor's JSON-lines samples (fields `t` and `pagesIn`), e.g. `C:\Monitor\samples-{0:yyyyMMdd}.jsonl`. The value is first filled in as a .NET format string with the local date and time (`{0:yyyyMMdd}` and the like; write a literal `{` or `}` twice), then read as a PowerShell wildcard path: `*` and `?` match file names (e.g. `C:\Monitor\samples-{0:yyyyMM}*.jsonl`), and `[` `]` are wildcard sets, so a folder whose name has a square bracket needs a backtick before each one (``C:\Mon `[x`]\cur.jsonl``). The last line of the matching file is quoted as `sentinel pagesIn <pagesIn>/s at <t>` on every `APPLY` line and in a storm's text; when several files match, the last line of each is read and the values are joined by spaces (`sentinel pagesIn 1 2/s at 11:00:00 11:00:05`). No match, or a last line that cannot be read as JSON, gives `n/a` with no note. A `DRY` run does not read it. |
| `posttick_window_seconds` | `120` | Stop hook only: a turn end counts as "just after a tick" within this many seconds of `last_tick`. |
| `posttick_state_dir` | `""` | Stop hook only: folder with the per-session tick files; empty = a `ticks` folder beside `govern.json`. |

## Reading the log

One line per run, stamped in local time with the UTC offset:

```
2026-01-15 09:30:42 +01:00 stage2 task APPLY: 41 idle of 97 claude,Code; resident 6210 -> 940 (2s) -> 1480 (30s) MB;
  free 2100 -> 7300 -> 6800 MB; cpu-within-30s 3 of 41; storm none; failed 0; 180 ms; regrow-since-last ...;
  skipped fg 1 recent 22 busy 18 own 0 quiet 4 young 2 claudehost 9 exempt 0 recheck 0 gone 0; trimmed 41 of 41 idle;
  idle-set resident 6210 MB; code trimmed ...; pagesin-max 4200/s; sentinel pagesIn n/a; steps-ms ...; run 43 s
```

(The sample is wrapped here; in the log it is one line.) The `stage1` or `stage2` after the stamp is `stage2` only when VS Code hosts were in that run's list (stage 2 with `Code` in `targets` and not in `exclusions`, or a hand run with `-IncludeCode`), so a stage 3 setting with `targets` `["claude"]` reads `stage1` and still carries `stage 3 treated as 2`. A `DRY` line reads `... DRY: N idle of M ...; resident A MB; free F MB; storm n/a; failed 0; ...`. On an `APPLY` line the storm field is `storm none`, or `storm pid N C cpu-s in W s, sentinel pagesIn X, own pagesin-max P/s`, followed by `HALTED govern.stop written` when `storm_action` is `stop`. The `free` figures are machine-wide free memory just before the trims, at about 2 s and at about 30 s (earlier when a storm with `storm_action` `stop` ends the watch). Since 0.3.3 the `resident` figures are on one basis: `A` sums the working sets of the processes actually trimmed, each read at the per-process check right before its trim, and the 2 s and 30 s figures sum the same processes that are still running at that sample, so a run that trimmed nothing reads `resident 0 -> 0 (2s) -> 0 (30s) MB`. A trimmed process that exits during the watch counts in `A` and not after, so its memory reads as released. `idle-set resident I MB`, after `trimmed T of N idle`, is the whole idle set's size at the idle test. Up to 0.3.2 that was the figure `A`, so older lines overstate what was released when `T` is below `N`, and the daily summary and the dashboard, which read `A`, carry that on older lines. A `DRY` line's `resident A MB` is the idle set itself, and the `code trimmed` note uses the same basis as `A`. The `skipped` counts say why candidates were left out. `recheck N` counts what was dropped by the late look (once, after the idle test) and the per-process look (right before each trim): the process was in front, a Code host while a Code window was in front, or, at the late look only, a Code host that had become the parent of a live `claude.exe` or `codex.exe`. Both looks run only when the run trims, so a `DRY` line always reads `recheck 0`. `gone N` is what exited, or was replaced by a new process with the same id, between the process listing and the idle test, or between the idle test and the trim; the per-process check right before a trim counts a process that failed its identity test there under `gone`. An `APPLY` line's `N idle of M` is the idle count before that per-process check, so it can read higher than what was trimmed; `trimmed T of N idle` follows the skipped counts and gives the number actually trimmed (`failed` counts a trim that returned an error, and what is left was dropped by `recheck` or `gone`). A `DRY` line trims nothing and carries no `trimmed` token. Other kinds: `START` (a task run began, with its launch delay and lock wait), `DRY` (not enabled, or no `-Apply`), `SKIP` (run lock busy), `SKIP-FREE` (a task run skipped because free memory was at or above `skip_above_free_mb`), `SKIP-HALT` (`govern.stop` is present), `RESUMED` (`govern.stop` was moved aside after `storm_resume_minutes`), `SKIPPED` / `REFUSED` (a single-process run that did not trim, and why), `ERROR`. A `START` with no matching `APPLY`, `DRY` or `SKIP-FREE` means a run stalled or was killed.

The scheduled task runs PowerShell under `conhost.exe --headless` so no window flashes every 5 minutes. As a side effect, Task Scheduler's Last Result always reads 0. Judge runs by the log.

## Engine modes and exit codes

```
govern.ps1 -Mode task [-Apply] [-List]        sweep everything (the scheduled task)
govern.ps1 -Mode seat -TargetPid N [-Apply]   one process, full idle test
govern.ps1 -Mode self -TargetPid N [-Apply]   one claude.exe, no idle test (the Stop hook's call)
govern.ps1 -ListCode                          show how every Code.exe is classified, then exit (read-only)
```

Exit codes: 0 ok, 1 error, 2 storm halted the run, 3 `govern.stop` present, 4 run lock busy, 5 bad arguments, 6 refused (wrong kind of process), 7 single-process run skipped its target.

## Files

| File | What |
|---|---|
| `govern.ps1` | The engine. |
| `govern.json` | Settings. Ships with `enabled: false`. |
| `govern_summary.ps1` | Daily summary writer; the engine calls it. |
| `register_task.ps1` | Registers the scheduled task for the current user. |
| `govern_selfcheck.ps1` | 16-case self-check of the engine, dry runs only. Run it after any engine edit. A timing check of its lock case that fails while free memory is under `-QuietFreeMB` (default 1500) is reported as `SKIP`, not `FAIL`; the last line counts passed, failed and skipped apart, and a run with skips exits 2, which is not a full pass. |
| `govern_posttick.py` | Optional Claude Code Stop hook: trims a session right after its own unattended turn. |
| `govern_posttick_test.py` | Test of the Stop hook, temp folder only. Its 200 ms limit applies to the hook's own time (the figure on its log line); the Python start is measured once and printed apart, and a miss is a `FAIL` whose line names the process count and CPU load (there is no `SKIP` since 0.3.3). It also checks the parent-chain walk against the list of every process, the fallback, and that a turn end with no tick state loads none of the modules a trim needs. |
| `wstrim_probe.ps1` | Stand-alone probe: what would one trim release right now? |
| `scripts/brake.ps1` | The brake. Slows listed background programs while you are at the machine; writes a memory and drive line a minute. |
| `scripts/sampler.ps1` | Read-only sampler: one line every 15 seconds for the suggester. |
| `scripts/brake_suggest.py` | Names programs worth a brake, from the sampler's lines. |
| `scripts/disk_health.py` | Drive check: free space, saturation, write endurance, drive errors. |
| `scripts/build_dashboard.py` | Builds the one-page dashboard (needs the `stagecraft` skill). |
| `scripts/register_brake.ps1` | Registers the brake and sampler tasks. `-DryRun` shows them first. |
| `assets/brake.example.json`, `assets/drives.example.json` | Example settings to copy into the ramgovern home. |
| `tests/` | 40 tests of the suggester, the drive check and the dashboard, on made-up data; `brake_scratch_test.ps1`, a hand-run test of the brake on throwaway programs; `engine_step16_test.ps1`, a hand-run test of the 0.3.0 engine settings in a temp folder (nothing it runs can trim a process); and `engine_032_test.ps1`, a hand-run test of the 0.3.2 engine changes in a temp folder. Unlike the others, `engine_032_test.ps1` really trims: it starts its own throwaway processes (copies of `powershell.exe` named `claude.exe`, in its temp folder) and may trim only those, each named by pid with `-Mode self -TargetPid`; a passing run trims exactly ONE of them and nothing else. It uses its own run lock, so it neither blocks nor waits for the scheduled task; do not run two copies at once. It takes about 9 to 15 minutes; exit 0 means all passed, 1 a failure, 2 a skipped case. |
| `SKILL.md` | Claude Code skill: `/ramgovern status | on | off | pid <n> | brake | drives`. |

Created at run time beside `govern.json`: `govern.log`, `govern.state.json` (CPU baselines between runs), `posttick.state.json`, `summary-YYYYMMDD.md`, and `govern.stop` after a storm (with `govern.halt-noted`, which keeps the hourly halt line to one an hour; a resumed halt leaves `govern.stop.cleared_<stamp>`), `govern.exempt.json` (the process that tripped the storm rule, for a day), and `brake.state.json` (and, if it was ever unreadable, a dated `brake.state.json.unreadable_...` copy) if you use the brake. The probe writes `wstrim_probe.log` beside itself when run with `-Apply`.

## Uninstall

```powershell
Unregister-ScheduledTask -TaskName ramgovern -Confirm:$false   # or your task_name
# if you registered the brake: stop its task, put back anything it slowed, then remove it
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\brake.ps1 -Release
Unregister-ScheduledTask -TaskName ramgovern-brake -Confirm:$false     # if you registered the brake
Unregister-ScheduledTask -TaskName ramgovern-sampler -Confirm:$false   # and the sampler
```

Then remove the Stop hook entry if you added one, and delete the folder. Trimmed processes need nothing: they regrow on their own.

## Limits and honest caveats

- Square brackets in a folder name work for the engine and for the files it reads and writes (`govern.json`, `log_path`, the state, halt, exemption and summary files), for the daily summary, the task registration, the brake, the sampler and the self-check: since 0.3.2 they read these paths as literal names, and Windows PowerShell 5.1 starts a script from a folder with brackets in its path. Four exceptions. The scheduled task starts the engine with `powershell.exe -File`, and Windows PowerShell 5.1 reads that path as a pattern too: if a folder beside an install folder whose name has brackets matches those brackets read as a pattern (`rg1` beside `rg[1]`) and holds a `govern.ps1`, the task starts that engine, with that folder's settings; keep no such folder beside it, or use an install folder name without brackets. (The engine's own call to the daily summary escapes the path, so it always runs the summary beside it.) `scripts/brake_suggest.py`, `scripts/build_dashboard.py` and `scripts/disk_health.py` find their `samples-` and `procmem-` files with a pattern that includes the folder, so in a folder with square brackets in its path they miss their own files, and if another folder's name matches the brackets read as a pattern (`rg1` for `rg[1]`) they read that folder's files instead, without a sign. `pagesin_sentinel_pattern` is a wildcard pattern on purpose, so a bracket in it needs a backtick before it (see Settings). The self-check and the hand-run tests keep their work files under `%TEMP%`, which must have no square bracket in its path. Spaces and braces in the path work.
- A setting that should be true or false must be the JSON `true` or `false` (the words in quotes are accepted too). Anything else, such as `1` or `"yes"`, is ignored with a note on the run's `DRY`, `APPLY` or `SKIP-FREE` line and the safe default is used: `enabled` stays false.
- A dashboard built with `--seat`, `--session` or `--account` shows those words in its header. Leave them out if you will share the page.
- The brake slows a program; it does not make a machine that is too small big enough. A program waiting on a slowed helper takes longer to finish, so check that a target is not something you are waiting on.

- A trim frees RAM but does not reduce **commit**. A machine that is short on commit (the pagefile limit) needs a larger pagefile or fewer processes, not trimming.
- Trimming costs page-ins later. If a trimmed process wakes, it reads its pages back from the pagefile, which is slower than RAM and slowest on a spinning disk. The idle test, the quiet history for VS Code hosts and the storm halt keep that cost small. Watch `cpu-within-30s` and the daily regrow table.
- The idle test sees CPU only. A process that is idle on CPU but about to be used (for example, a window you are about to click into) can be trimmed; it pages back in on first use.
- Windows only. The approach would carry to other process names, but the guards are written around `claude.exe`, `codex.exe` and VS Code's process model.

## Licence

MIT. See [LICENSE](LICENSE).

## Field study

[FIELD_STUDY.md](FIELD_STUDY.md) reports eight days of use on one workstation running about a hundred sessions (first draft).
