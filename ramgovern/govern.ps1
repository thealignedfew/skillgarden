# govern.ps1  ramgovern engine (the Working Set Governor).
#
# Pages idle Claude Code sessions (claude.exe) and, at stage 2, idle VS Code extension hosts out of RAM. A trim is
# OpenProcess(SET_QUOTA|QUERY_INFORMATION) + psapi EmptyWorkingSet: pages go to the standby list, then the compressed store,
# then the pagefile; the process keeps running and faults pages back on demand. Nothing is killed or suspended, so there is
# nothing to undo.
#
#   -Mode task                  fleet sweep (what the scheduled task runs every cadence_minutes)
#   -Mode self -TargetPid N     one named claude.exe, no idle test (the post-turn trim of a session's own process)
#   -Mode seat -TargetPid N     one named process, full idle test
#   -Apply                      trims only when govern.json has enabled=true AND -Apply is passed; otherwise a DRY line
#   -List                       also prints the idle set, oldest first (stdout only, not the log)
#   -ListCode                   prints how every Code.exe is classified and which are eligible hosts, then exits (read-only)
#   -MutexName <name>           the run lock (default Local\RamGovernRun); govern_selfcheck.ps1 uses its own so it
#                               never blocks the scheduled task
#   -IncludeCode                hand runs only (gate tests): treat Code as allowed for this run even at stage 1; the scheduled
#                               task never passes it
#   -Config <path>              settings file (default: govern.json beside this script); govern.state.json and govern.stop
#                               live beside it
#
# Never touched: names in exclusions, the foreground window's process, every process on this run's own ancestor chain (modes
# task and seat), and anything not named claude at stage 1. At stage 2 Code.exe joins, but ONLY the utility processes with
# --utility-sub-type=node.mojom.NodeService (the extension hosts and their siblings), and only after they have shown no CPU
# growth for code_idle_runs x cadence_minutes. Code main, renderers, gpu, network service and crashpad are never trimmed,
# whatever govern.json says.
#
# Design notes (each one came from a failure seen in practice):
#   - Young-process exemption: a process younger than code_min_age_minutes / claude_min_age_minutes is never a candidate. A
#     freshly started extension host trimmed inside its own startup was reported unresponsive.
#   - Daily summary: in task mode the engine writes the daily summary itself, via govern_summary.ps1, once on the first run
#     after 00:05 local time for the previous day (final) and every summary_hour_interval hours for the current day (rolling),
#     guarded by summary_last in govern.state.json.
#   - START line: a task run writes 'task START' at entry with its launch-to-start time, and every APPLY and DRY line ends with
#     'steps-ms enum N summary N select N [trim N prep N sample N]'. A run that stalls or is killed leaves a START line with no
#     matching APPLY line.
#   - Run lock: -Mode task waits up to task_lock_wait_seconds (default 90, 0 = do not wait) for the run lock, because a
#     post-turn self run holds it for about 35 s and an instant exit would lose the task's slot (and a headless console host
#     reports every exit code as 0). Self and seat runs try once. Every lock-busy exit writes
#     '<mode> SKIP: run lock held, waited N ms', and the task START line carries 'lock-wait N ms'.
#   - AI extension hosts: a Code NodeService host that is the parent of a live claude.exe or codex.exe carries an AI coding
#     extension and is never a candidate (counted as 'claudehost N'). Those hosts wake on every scheduled turn of their child
#     sessions; a trim landing just before a burst of turns makes them fault their whole heap back and trips the storm rule.
#   - Storm rule: a trimmed process that climbs above storm_threshold_pct of one core for 10 s within 30 s of its trim is a
#     page-in storm. With storm_action 'stop' the engine writes govern.stop and every later run exits at once (code 3) until a
#     person reads and deletes that file. 0.3.0: with storm_resume_minutes above 0 a halt this engine wrote ends by itself after that
#     long (a scheduled task run with -Apply only; a hand-made file never), is moved aside as govern.stop.cleared_<stamp>, and a
#     'task RESUMED' line names the halt time and the process. The process that tripped the rule is also left alone for a day
#     (govern.exempt.json): for a day after the halt could end (storm_action stop only).
#   - Skip when memory is plentiful (0.3.0): with skip_above_free_mb above 0 a scheduled run that finds at least that much free
#     memory writes one 'task SKIP-FREE' line and trims nothing.
#   - Late re-read (0.3.0): right before a trim the foreground window and the AI-host parents are read again; a Code window in front
#     keeps every Code host out of the run, and the dry/apply line counts what this dropped as 'recheck N'.
#
# Log lines are stamped in the machine's local time with the UTC offset, e.g. '2026-01-15 09:30:00 +01:00'.
# Windows PowerShell 5.1 safe, ASCII only.
[CmdletBinding()]
param(
    [ValidateSet('task', 'self', 'seat')][string]$Mode = 'task',
    [int]$TargetPid = 0,
    [switch]$Apply,
    [switch]$List,
    [switch]$ListCode,
    [switch]$IncludeCode,
    [string]$MutexName = 'Local\RamGovernRun',
    [string]$Config = ''
)
if (-not $Config) { $Config = Join-Path $PSScriptRoot 'govern.json' }

$code = @"
using System;
using System.Runtime.InteropServices;
public static class WsTrim {
  [DllImport("psapi.dll", SetLastError=true)] static extern bool EmptyWorkingSet(IntPtr h);
  [DllImport("kernel32.dll", SetLastError=true)] static extern IntPtr OpenProcess(uint access, bool inherit, int pid);
  [DllImport("kernel32.dll", SetLastError=true)] static extern bool CloseHandle(IntPtr h);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr h, out uint pid);
  [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)] struct PE32 { public uint size; public uint usage; public uint pid; public IntPtr heap; public uint mod; public uint threads; public uint ppid; public int pri; public uint flags; [MarshalAs(UnmanagedType.ByValTStr, SizeConst=260)] public string exe; }
  [DllImport("kernel32.dll", SetLastError=true)] static extern IntPtr CreateToolhelp32Snapshot(uint f, uint pid);
  [DllImport("kernel32.dll", CharSet=CharSet.Unicode, EntryPoint="Process32FirstW")] static extern bool P32First(IntPtr h, ref PE32 e);
  [DllImport("kernel32.dll", CharSet=CharSet.Unicode, EntryPoint="Process32NextW")] static extern bool P32Next(IntPtr h, ref PE32 e);
  // "pid|ppid|name" for every process, from one snapshot; empty when the snapshot fails
  public static string[] Snap() {
    System.Collections.Generic.List<string> r = new System.Collections.Generic.List<string>();
    IntPtr h = CreateToolhelp32Snapshot(2, 0);
    if (h == new IntPtr(-1)) return r.ToArray();
    PE32 e = new PE32(); e.size = (uint)Marshal.SizeOf(typeof(PE32));
    if (P32First(h, ref e)) { do { r.Add(e.pid + "|" + e.ppid + "|" + e.exe); } while (P32Next(h, ref e)); }
    CloseHandle(h);
    return r.ToArray();
  }
  public static int Trim(int pid) {
    IntPtr h = OpenProcess(0x0100 | 0x0400, false, pid);   // PROCESS_SET_QUOTA | PROCESS_QUERY_INFORMATION
    if (h == IntPtr.Zero) return -Marshal.GetLastWin32Error();
    bool ok = EmptyWorkingSet(h);
    int err = ok ? 0 : Marshal.GetLastWin32Error();
    CloseHandle(h);
    return err;
  }
}
"@
Add-Type -TypeDefinition $code

$runWatch = [Diagnostics.Stopwatch]::StartNew()
$dir = Split-Path -Parent $Config
$statePath = Join-Path $dir 'govern.state.json'
$stopPath = Join-Path $dir 'govern.stop'

function Get-Stamp([DateTime]$UtcAt = [DateTime]::MinValue) {
    # local time with the real UTC offset, so both passes of the ambiguous fall-back hour stay distinct
    try {
        $tz = $govTz; if ($null -eq $tz) { $tz = [TimeZoneInfo]::Local }
        $utc = [DateTime]::UtcNow; if ($UtcAt -ne [DateTime]::MinValue) { $utc = [DateTime]::SpecifyKind($UtcAt, [DateTimeKind]::Utc) }
        $now = [TimeZoneInfo]::ConvertTimeFromUtc($utc, $tz)
        $off = $tz.GetUtcOffset($utc)
        $sign = '+'; if ($off -lt [TimeSpan]::Zero) { $sign = '-'; $off = $off.Negate() }
        return ('{0:yyyy-MM-dd HH:mm:ss} {1}{2:00}:{3:00}' -f $now, $sign, $off.Hours, $off.Minutes)
    } catch {
        return ('{0:yyyy-MM-dd HH:mm:ss} +00:00' -f [DateTime]::UtcNow)
    }
}
function Get-Cfg($obj, [string]$name, $default) {
    if ($null -ne $obj -and $obj.PSObject.Properties[$name] -and $null -ne $obj.$name) { return $obj.$name }
    return $default
}
function Limit($v, $lo, $hi) { if ($v -lt $lo) { return $lo }; if ($v -gt $hi) { return $hi }; return $v }
function Get-FreeMB { return [math]::Round((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 1KB) }
function Get-StartKey($p) { try { return $p.StartTime.ToFileTimeUtc() } catch { return 0 } }
function Get-SentinelPagesIn {
    # optional: newest sample of an external page-in monitor (JSON lines with fields t and pagesIn), named by
    # pagesin_sentinel_pattern, e.g. 'C:\Monitor\samples-{0:yyyyMMdd}.jsonl'; evidence beside CPU in a storm line
    if (-not $sentinelPattern) { return 'n/a' }
    try {
        $f = $sentinelPattern -f (Get-Date)
        $j = Get-Content -Path $f -Tail 1 -ErrorAction Stop | ConvertFrom-Json   # -Path on purpose: the setting is a pattern, so * and ? match (as in 0.3.1)
        # 0.3.2: an empty file, a blank last line, a bare number or a line without pagesIn printed an empty figure; it is n/a now
        if ($j -isnot [array] -and ($null -eq $j -or -not $j.PSObject.Properties['pagesIn'] -or "$($j.pagesIn)" -eq '')) { return 'n/a' }
        $at = $j.t; if ($at -is [DateTime]) { $at = $at.ToString('HH:mm:ss') }; if ("$at" -eq '') { $at = 'n/a' }
        return "$($j.pagesIn)/s at $at"
    } catch { return 'n/a' }
}
function Sum-WS($procs) { $s = 0.0; foreach ($p in $procs) { $s += $p.WorkingSet64 }; return [math]::Round($s / 1MB) }

# ---- settings, re-read every run ----
# A setting that should be true or false must be the JSON true or false (or the text true or false). Anything else keeps the safe
# default and leaves a note, because PowerShell reads the text "false" as True (0.2.3).
$boolNotes = @()
function Get-Bool($obj, [string]$name, [bool]$default) {
    if ($null -eq $obj -or -not $obj.PSObject.Properties[$name] -or $null -eq $obj.$name) { return $default }
    $v = $obj.$name
    if ($v -is [bool]) { return $v }
    if ($v -is [string]) { $t = $v.Trim().ToLower(); if ($t -eq 'true') { return $true }; if ($t -eq 'false') { return $false } }
    $script:boolNotes += "$name is not true or false, treated as $($default.ToString().ToLower())"
    return $default
}
# A number setting must be a JSON number (or numeric text) of zero or more. Anything else keeps the safe default and leaves a note (0.3.0).
function Get-Num($obj, [string]$name, [double]$default, [double]$max) {
    if ($null -eq $obj -or -not $obj.PSObject.Properties[$name] -or $null -eq $obj.$name) { return $default }
    $v = $obj.$name; $d = 0.0; $ok = $false
    if ($v -is [string]) { $ok = [double]::TryParse($v.Trim(), [Globalization.NumberStyles]::Float, [Globalization.CultureInfo]::InvariantCulture, [ref]$d) }
    elseif ($v -is [int] -or $v -is [long] -or $v -is [double] -or $v -is [decimal]) { $d = [double]$v; $ok = $true }
    if ($ok -and ([double]::IsNaN($d) -or [double]::IsInfinity($d) -or $d -lt 0)) { $ok = $false }
    if (-not $ok) { $script:boolNotes += "$name is not a number of zero or more, treated as $default"; return $default }
    if ($d -gt $max) { $d = $max }
    return $d
}
$cfg = $null; $cfgErr = $null
try { $cfg = Get-Content -Raw -LiteralPath $Config -ErrorAction Stop | ConvertFrom-Json } catch { $cfgErr = $_.Exception.Message }
$enabled = Get-Bool $cfg 'enabled' $false
# 0.3.2: stage is read strictly like the other number settings (text, a negative or a non-finite value, true or false, a list or an object
# keeps stage 1 and says so). A value of 2 or more runs as stage 2; above 2 the note "stage N treated as 2" below quotes N unclipped. A value
# under 2 runs as stage 1: 0 and 1 with no note, a fraction (0.5, 1.5, 1.9999) with the one note "stage V is not a whole number, treated
# as 1". A JSON number or numeric text is compared as a decimal when the decimal form holds it exactly; a value already rounded to 2
# when the settings are read (an exponent form such as 1.9999999999999999999e0, or a long run of nines) runs as stage 2 with no note.
# $stage ends as the int 1 or 2; the value as written is never cast to [int].
$nNotes = $boolNotes.Count
$stageRaw = Get-Num $cfg 'stage' 1 ([double]::MaxValue)
$sv = $null; if ($cfg -and $cfg.PSObject.Properties['stage']) { $sv = $cfg.stage }
$sd = [decimal]0; $haveDec = $false
if ($boolNotes.Count -eq $nNotes) {
    if ($sv -is [decimal]) { $sd = $sv; $haveDec = $true }
    elseif ($sv -is [string]) { $haveDec = [decimal]::TryParse($sv.Trim(), [Globalization.NumberStyles]::Float, [Globalization.CultureInfo]::InvariantCulture, [ref]$sd) }
}
if ($haveDec -and $sd -ge 0) { $stageRaw = $sd }
$stage = 1
if ($stageRaw -ge 2) { $stage = 2 }
elseif ($stageRaw -ne [math]::Floor($stageRaw)) { $boolNotes += "stage $stageRaw is not a whole number, treated as 1" }
$targets = @(Get-Cfg $cfg 'targets' @('claude'))
$idleSec = [int](Limit (Get-Num $cfg 'idle_seconds' 10 300) 5 300)   # every number setting in this file (stage included since 0.3.2) is read with Get-Num; text, a negative or a non-finite value keeps the default and says so
$fgGuard = Get-Bool $cfg 'foreground_guard' $true
$recentCpu = [double](Limit (Get-Num $cfg 'recent_cpu_seconds' 0.5 60) 0 60)
$cadence = [int](Limit (Get-Num $cfg 'cadence_minutes' 5 60) 1 60)
$exclusions = @(Get-Cfg $cfg 'exclusions' @('Code', 'explorer', 'dwm'))
$codeTypes = @(Get-Cfg $cfg 'code_types' @('utility:NodeService'))
$codeIdleRuns = [int](Limit (Get-Num $cfg 'code_idle_runs' 2 12) 1 12)
$codeMinAge = [double](Limit (Get-Num $cfg 'code_min_age_minutes' 10 10080) 0 10080)
$claudeMinAge = [double](Limit (Get-Num $cfg 'claude_min_age_minutes' 2 10080) 0 10080)
$sumInterval = [double](Limit (Get-Num $cfg 'summary_hour_interval' 1 24) 0 24)
$lockWaitSec = [double](Limit (Get-Num $cfg 'task_lock_wait_seconds' 90 280) 0 280)
$stormPct = [int](Limit (Get-Num $cfg 'storm_threshold_pct' 50 100) 10 100)
$stormAction = [string](Get-Cfg $cfg 'storm_action' 'stop')
# 0.3.0: minutes after which a halt this engine wrote ends by itself (0 = wait for a person), and the free memory, in MB, at or above
# which a whole scheduled run is skipped (0 = never skip)
$stormResume = Get-Num $cfg 'storm_resume_minutes' 0 10080
$skipAbove = Get-Num $cfg 'skip_above_free_mb' 0 1048576
$exemptPath = Join-Path $dir 'govern.exempt.json'
$taskName = [string](Get-Cfg $cfg 'task_name' 'ramgovern')
$sentinelPattern = [string](Get-Cfg $cfg 'pagesin_sentinel_pattern' '')
$logPath = [string](Get-Cfg $cfg 'log_path' '')
if (-not $logPath) { $logPath = Join-Path $dir 'govern.log' }
$logDir = Split-Path -Parent $logPath
if ($logDir -and -not (Test-Path -LiteralPath $logDir)) { New-Item -ItemType Directory -Force -Path $logDir | Out-Null }
$govTz = [TimeZoneInfo]::Local

function Write-Log([string]$line) { Add-Content -LiteralPath $logPath -Value $line -Encoding ASCII; Write-Output $line }

# ---- exit at once when a storm halted the Governor ----
# The exit is unchanged (code 3, nothing else runs). New in 0.2.3: a halted engine leaves one line an hour in govern.log, so a
# quiet log is not the only sign of a halt. The hour is kept by the time of govern.halt-noted beside govern.stop.
if (Test-Path -LiteralPath $stopPath) {
    # 0.3.0: a halt this engine wrote (action stop, with a pid) ends by itself after storm_resume_minutes, but only in a scheduled task run that
    # may trim. A hand-made file (no action or no pid), storm_resume_minutes 0 (the default), a dry run and every self or seat run never resume.
    $mayResume = $false; $so = $null
    if ($Mode -eq 'task' -and $Apply.IsPresent -and $enabled -and -not $cfgErr -and $stormResume -gt 0) {
        try {
            $so = Get-Content -Raw -LiteralPath $stopPath -ErrorAction Stop | ConvertFrom-Json
            $mayResume = ($so.action -eq 'stop' -and $so.pid -and (([DateTime]::UtcNow - (Get-Item -LiteralPath $stopPath).LastWriteTimeUtc).TotalMinutes -ge $stormResume))
        } catch { $mayResume = $false }
    }
    if ($mayResume) {
        $clr = $null
        try {
            $ts = (Get-Date).ToString('yyyyMMdd_HHmmss_fff'); $clr = "$stopPath.cleared_$ts"; $nn = 1
            while (Test-Path -LiteralPath $clr) { $ts = (Get-Date).ToString('yyyyMMdd_HHmmss_fff'); $clr = "$stopPath.cleared_${ts}_$nn"; $nn++ }   # a name is never reused
            Move-Item -LiteralPath $stopPath -Destination $clr -ErrorAction Stop
        } catch { $mayResume = $false; $clr = $null }
        if ($mayResume) {
            $pn = ''; if ($so.name) { $pn = " ($([string]$so.name))" }
            try { Write-Log "$(Get-Stamp) task RESUMED: govern.stop moved to $(Split-Path -Leaf $clr) after $stormResume min; the halt was written at $($so.at) for pid $($so.pid)$pn" } catch { }
            Remove-Item -LiteralPath (Join-Path $dir 'govern.halt-noted') -Force -ErrorAction SilentlyContinue
        }
    }
    if (-not $mayResume) {
        try {
            $notedPath = Join-Path $dir 'govern.halt-noted'
            if (-not (Test-Path -LiteralPath $notedPath) -or (([DateTime]::UtcNow - (Get-Item -LiteralPath $notedPath).LastWriteTimeUtc).TotalMinutes -ge 60)) {
                $since = ''; try { $since = Get-Stamp ((Get-Item -LiteralPath $stopPath).LastWriteTimeUtc) } catch { }
                Write-Log "$(Get-Stamp) task SKIP-HALT: govern.stop present since $since; no run is made until you read it and delete it"
                Set-Content -LiteralPath $notedPath -Value 'noted' -Encoding ASCII
            }
        } catch { }
        Write-Output "govern.stop present at $stopPath; exiting without a run"; exit 3
    }
}

# Stage 1 reaches claude only. Stage 2 adds Code, and only the kinds listed in $codeKinds below. -IncludeCode switches that
# on for one hand run (gate tests) without touching govern.json.
$allowedByStage = @('claude')
if ($stage -ge 2 -or $IncludeCode.IsPresent) { $allowedByStage = @('claude', 'Code') }
$targetsEff = @($targets); if ($IncludeCode.IsPresent -and ($targetsEff -notcontains 'Code')) { $targetsEff += 'Code' }
$exclEff = @($exclusions); if ($IncludeCode.IsPresent) { $exclEff = @($exclusions | Where-Object { $_ -ne 'Code' }) }
$names = @($targetsEff | Where-Object { ($allowedByStage -contains $_) -and ($exclEff -notcontains $_) })
$codeOn = ($names -contains 'Code')
# the only Code kind the engine will ever trim; code_types can narrow this list, never widen it
$codeKinds = @($codeTypes | Where-Object { $_ -eq 'utility:NodeService' })
$notes = @(); $notes += $boolNotes
if ($cfgErr) { $notes += "config unreadable ($cfgErr), defaults used" }
if ($stageRaw -gt 2) { $notes += "stage $stageRaw treated as 2" }
if ($IncludeCode.IsPresent) { $notes += 'IncludeCode hand run' }
$stageTag = 'stage1'; if ($codeOn) { $stageTag = 'stage2' }
$doApply = ($Apply.IsPresent -and $enabled -and -not $cfgErr)
if ($Apply.IsPresent -and -not $enabled) { $notes += 'enabled false' }

if (($Mode -ne 'task') -and ($TargetPid -le 0)) { Write-Output "mode $Mode needs -TargetPid"; exit 5 }

# ---- one run at a time ----
$mutex = New-Object System.Threading.Mutex($false, $MutexName)
$haveMutex = $false
$lockSw = [Diagnostics.Stopwatch]::StartNew()
try { $haveMutex = $mutex.WaitOne(0) } catch [System.Threading.AbandonedMutexException] { $haveMutex = $true }
# the task waits (bounded) for a post-turn self run to finish instead of losing its slot; self and seat runs try once
if (-not $haveMutex -and $Mode -eq 'task' -and $lockWaitSec -gt 0) {
    try { $haveMutex = $mutex.WaitOne([int]($lockWaitSec * 1000)) } catch [System.Threading.AbandonedMutexException] { $haveMutex = $true }
}
$lockWaitMs = [math]::Round($lockSw.Elapsed.TotalMilliseconds)
if (-not $haveMutex) {
    # a lock-busy exit leaves a line, so a scheduler that masks exit codes cannot hide a lost run
    try { Write-Log "$(Get-Stamp) $stageTag $Mode SKIP: run lock held, waited $lockWaitMs ms" } catch { }
    Write-Output 'another govern run holds the lock; exiting'; exit 4
}
# 0.3.1: a run that waited for the lock looks at govern.stop again: the run it waited for may have written one
if (Test-Path -LiteralPath $stopPath) {
    try { Write-Log "$(Get-Stamp) $Mode SKIP-HALT: govern.stop appeared while this run waited for the run lock; no run is made until you read it and delete it" } catch { }
    try { $mutex.ReleaseMutex() } catch { }
    Write-Output "govern.stop present at $stopPath; exiting without a run"; exit 3
}

try {
    # ---- START line at entry (task mode) and the per-step stopwatch ----
    $sw = [Diagnostics.Stopwatch]::StartNew(); $stepMs = [ordered]@{}
    if ($Mode -eq 'task') {
        $launchMs = -1; try { $launchMs = [math]::Round(((Get-Date) - (Get-Process -Id $PID).StartTime).TotalMilliseconds) } catch { }
        Write-Log "$(Get-Stamp) $stageTag task START: pid $PID, launch-to-start $launchMs ms, lock-wait $lockWaitMs ms"
    }
    # ---- state from the previous run ----
    $state = $null
    if (Test-Path -LiteralPath $statePath) { try { $state = Get-Content -Raw -LiteralPath $statePath | ConvertFrom-Json } catch { $state = $null } }
    $prevCpu = @{}
    if ($state -and $state.procs) { foreach ($e in @($state.procs)) { $prevCpu["$($e.pid)|$($e.start)"] = [double]$e.cpu } }
    # 0.3.0: a process that tripped the storm rule is left alone for a day (govern.exempt.json beside govern.json; entries expire by themselves)
    $exempt = @{}
    if (Test-Path -LiteralPath $exemptPath) {
        try { $nowX = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds(); foreach ($e in @((Get-Content -Raw -LiteralPath $exemptPath | ConvertFrom-Json).items)) { if ([long]$e.until -gt $nowX) { $exempt["$([int]$e.pid)|$([int64]$e.start)"] = [long]$e.until } } } catch { $notes += 'exempt list unreadable' }
    }

    # ---- foreground pid and own ancestors ----
    [uint32]$fg = 0
    [void][WsTrim]::GetWindowThreadProcessId([WsTrim]::GetForegroundWindow(), [ref]$fg)
    $ancestors = @{}
    # 0.3.0: one Toolhelp snapshot gives every parent link, so the own-chain walk and the parents of claude.exe and codex.exe need no
    # per-process query. A failed snapshot stops the run before anything is trimmed (the own chain would be unknown).
    function Read-Snap {
        $script:parentOf = @{}; $script:claudeHostPids = @{}
        foreach ($r in [WsTrim]::Snap()) {
            $q3 = $r.Split('|'); $script:parentOf[[int]$q3[0]] = [int]$q3[1]
            if (($q3[2] -eq 'claude.exe' -or $q3[2] -eq 'codex.exe') -and [int]$q3[1] -gt 0) { $script:claudeHostPids[[int]$q3[1]] = $true }
        }
        if ($script:parentOf.Count -eq 0) { throw 'process snapshot failed' }
    }
    Read-Snap
    $curId = [int]$PID
    for ($i = 0; $i -lt 10 -and $curId -gt 0; $i++) {
        $ancestors[$curId] = $true   # every process on this run's own chain is off limits (claude.exe or a Code host)
        if (-not $parentOf.ContainsKey($curId)) { break }
        $curId = [int]$parentOf[$curId]
    }

    # ---- Code.exe classification (read-only; the CPU history below is kept for the eligible hosts whatever the stage) ----
    function Get-CodeKind([string]$cl) {
        if ($cl -match '--type=([\w-]+)') { $t = $Matches[1] } else { return 'main' }
        if ($t -eq 'utility') {
            if ($cl -match '--utility-sub-type=([\w\.]+)') {
                $sub = $Matches[1]
                if ($sub -like '*NodeService') { return 'utility:NodeService' }
                if ($sub -like '*NetworkService') { return 'utility:NetworkService' }
            }
            return 'utility:other'
        }
        return $t   # renderer, gpu-process, crashpad-handler, zygote ...
    }
    $codeKind = @{}
    try { Get-CimInstance -Query "SELECT ProcessId, CommandLine FROM Win32_Process WHERE Name='Code.exe'" -ErrorAction Stop | ForEach-Object { $codeKind[[int]$_.ProcessId] = (Get-CodeKind ([string]$_.CommandLine)) } } catch { $notes += "enum error: $($_.Exception.Message)" }
    # a Code host that is the direct parent of a live claude.exe or codex.exe carries an AI coding extension and is never trimmed
    # (0.3.0: read with the snapshot above, and again right before the trim)
    function Get-CodeEligible {
        if ($codeKind.Count -eq 0) { return @() }
        return @(Get-Process -Name Code -ErrorAction SilentlyContinue | Where-Object { $codeKind.ContainsKey($_.Id) -and ($codeKinds -contains $codeKind[$_.Id]) })
    }
    $codeElig = @(Get-CodeEligible)
    $epochNow = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
    $qsPrev = @{}
    if ($state -and $state.procs) { foreach ($e in @($state.procs)) { if ($null -ne $e.qs) { $qsPrev["$($e.pid)|$($e.start)"] = [double]$e.qs } } }
    $codeQuietNeed = $codeIdleRuns * $cadence * 60 - 30

    if ($ListCode) {
        Write-Output ("Code.exe processes by kind: " + ((($codeKind.Values | Group-Object | Sort-Object Count -Descending | ForEach-Object { "$($_.Name) $($_.Count)" })) -join ', '))
        Write-Output "Code enabled for this run: $codeOn (stage $stage, quiet needed $codeQuietNeed s)"
        Write-Output 'eligible hosts (pid, started, resident MB, kind, quiet seconds, claudehost = parent of a live claude.exe or codex.exe, never trimmed):'
        foreach ($p in ($codeElig | Sort-Object { try { $_.StartTime } catch { [DateTime]::MaxValue } })) {
            $st = ''; try { $st = $p.StartTime.ToString('yyyy-MM-dd HH:mm:ss') } catch { }
            $k = "$($p.Id)|$(Get-StartKey $p)"; $q = 'none'; if ($qsPrev.ContainsKey($k)) { $q = [string]([math]::Max(0, $epochNow - [long]$qsPrev[$k])) }
            $ch = 'no'; if ($claudeHostPids.ContainsKey([int]$p.Id)) { $ch = 'claudehost' }
            Write-Output ('  {0,7}  {1}  {2,6}  {3}  {4}  {5}' -f $p.Id, $st, [math]::Round($p.WorkingSet64 / 1MB), $codeKind[$p.Id], $q, $ch)
        }
        exit 0
    }

    $nameStr = ($names -join ',')
    $all = @()
    $claudeNames = @($names | Where-Object { $_ -ne 'Code' })
    if ($claudeNames.Count -gt 0) { $all = @(Get-Process -Name $claudeNames -ErrorAction SilentlyContinue) }
    if ($codeOn) { $all = @($all) + @($codeElig) }
    $nAll = $all.Count

    # ---- cadence mismatch (task mode only) ----
    if ($Mode -eq 'task') {
        try {
            $tk = Get-ScheduledTask -TaskName $taskName -ErrorAction Stop
            $iv = $tk.Triggers[0].Repetition.Interval
            if ($iv) {
                $mins = [System.Xml.XmlConvert]::ToTimeSpan($iv).TotalMinutes
                if ([math]::Round($mins) -ne $cadence) { $notes += "MISMATCH cadence_minutes $cadence vs task trigger $([math]::Round($mins))" }
            }
        } catch { }
    }

    # ---- regrow at next run: the pids the previous task run trimmed, resident now against their 30 s figure ----
    $regrow = 'regrow-since-last none'
    if ($Mode -eq 'task' -and $state -and $state.last_trim) {
        $byId = @{}; foreach ($p in $all) { $byId["$($p.Id)|$(Get-StartKey $p)"] = $p }
        $n = 0; $w30 = 0.0; $wnow = 0.0
        foreach ($e in @($state.last_trim)) {
            $k = "$($e.pid)|$($e.start)"
            if ($byId.ContainsKey($k)) { $n++; $w30 += [double]$e.ws30; $wnow += ($byId[$k].WorkingSet64 / 1MB) }
        }
        if ($n -gt 0) { $regrow = "regrow-since-last $([math]::Round($wnow)) MB vs $([math]::Round($w30)) MB at 30 s for $n pids" }
    }

    $stepMs.enum = $sw.ElapsedMilliseconds; $sw.Restart()
    # ---- daily summary from inside the task: never allowed to delay or block a trim ----
    $summaryLast = @{ final_for = ''; rolling_at = [long]0 }
    if ($state -and $state.summary_last) {
        try {
            if ($state.summary_last.final_for) { $summaryLast.final_for = [string]$state.summary_last.final_for }
            if ($state.summary_last.rolling_at) { $summaryLast.rolling_at = [long]$state.summary_last.rolling_at }
        } catch { }
    }
    if ($Mode -eq 'task' -and $sumInterval -gt 0) {
        try {
            $nowL = [TimeZoneInfo]::ConvertTimeFromUtc([DateTime]::UtcNow, $govTz)
            $todayL = $nowL.ToString('yyyy-MM-dd'); $yestL = $nowL.AddDays(-1).ToString('yyyy-MM-dd')
            $sumScript = Join-Path $PSScriptRoot 'govern_summary.ps1'
            $sumJobs = @()
            if ((($nowL.Hour * 60 + $nowL.Minute) -ge 5) -and ($summaryLast.final_for -ne $yestL)) { $sumJobs += @{ date = $yestL; kind = 'final' } }
            if (($epochNow - $summaryLast.rolling_at) -ge ($sumInterval * 3600 - 60)) { $sumJobs += @{ date = $todayL; kind = 'rolling' } }
            foreach ($j in $sumJobs) {
                # 0.3.2: Windows PowerShell 5.1 reads a called script path as a pattern, so a look-alike folder beside an install folder with
                # brackets (rg1 beside rg[1]) ran its own summary script; the escaped path runs only the one beside this engine
                $sumCall = $sumScript; if ($PSVersionTable.PSVersion.Major -lt 6) { $sumCall = [Management.Automation.WildcardPattern]::Escape($sumScript) }
                $res = (& $sumCall -Date $j.date -Config $Config 2>&1 | Select-Object -Last 1)
                Write-Log "$(Get-Stamp) $stageTag task summary $($j.kind) $($j.date): $res"
                if ($j.kind -eq 'final') { $summaryLast.final_for = $j.date } else { $summaryLast.rolling_at = [long]$epochNow }
            }
        } catch { $notes += "summary error: $($_.Exception.Message)" }
    }

    $stepMs.summary = $sw.ElapsedMilliseconds; $sw.Restart()
    # ---- 0.3.0: skip a whole scheduled run when memory is plentiful (task -Apply only; skip_above_free_mb 0 = off). After the summary,
    # so a machine that always skips still gets its daily summaries ----
    if ($Mode -eq 'task' -and $doApply -and $skipAbove -gt 0) {
        $freeNow = Get-FreeMB
        if ($freeNow -ge $skipAbove) {
            $sfNotes = ''; if ($notes.Count -gt 0) { $sfNotes = '; ' + ($notes -join '; ') }   # a machine that always skips still logs a bad setting
            Write-Log "$(Get-Stamp) $stageTag task SKIP-FREE: free $freeNow MB at or above skip_above_free_mb $skipAbove MB; nothing trimmed this run$sfNotes"
            # the quiet history of every tracked process (claude.exe and the Code hosts) starts again, so a process that was busy during the
            # skipped runs is not judged quiet afterwards; the CPU baselines are kept
            try {
                if (-not $state) { $state = [pscustomobject]@{ updated = (Get-Stamp); mode = $Mode; procs = @(); last_trim = @() } }
                if ($state.procs) { foreach ($e in @($state.procs)) { Add-Member -InputObject $e -NotePropertyName qs -NotePropertyValue ([DateTimeOffset]::UtcNow.ToUnixTimeSeconds()) -Force } }
                $state | Add-Member -NotePropertyName summary_last -NotePropertyValue $summaryLast -Force
                ($state | ConvertTo-Json -Depth 5) | Set-Content -LiteralPath $statePath -Encoding ASCII
            } catch { }
            exit 0
        }
    }
    # ---- candidates ----
    $cand = $all
    if ($Mode -ne 'task') {
        if ($Mode -eq 'self' -and $codeKind.ContainsKey($TargetPid)) {
            Write-Log "$(Get-Stamp) $stageTag $Mode REFUSED: pid $TargetPid is Code.exe; self mode is for a session's own claude.exe only; nothing trimmed"
            exit 6
        }
        $cand = @($all | Where-Object { $_.Id -eq $TargetPid })
        if ($cand.Count -eq 0) {
            $why = "is not a running process named $nameStr (or is excluded)"
            if ($codeKind.ContainsKey($TargetPid)) {
                if ($codeOn) { $why = "is Code.exe of kind $($codeKind[$TargetPid]), which is never trimmed" } else { $why = "is Code.exe of kind $($codeKind[$TargetPid]), and Code is not enabled for this run" }
            }
            Write-Log "$(Get-Stamp) $stageTag $Mode REFUSED: pid $TargetPid $why; nothing trimmed"
            exit 6
        }
    }

    # ---- idle test ----
    $cpuA = @{}; foreach ($p in $cand) { $cpuA[$p.Id] = @{ cpu = [double]$p.CPU; start = (Get-StartKey $p) } }
    if ($Mode -ne 'self') { Start-Sleep -Seconds $idleSec }
    $now = @{}
    if ($cand.Count -gt 0) { Get-Process -Name $names -ErrorAction SilentlyContinue | ForEach-Object { $now[$_.Id] = $_ } }
    $skip = @{ fg = 0; recent = 0; own = 0; busy = 0; gone = 0; quiet = 0; young = 0; claudehost = 0; exempt = 0; recheck = 0 }
    $idle = New-Object System.Collections.ArrayList
    foreach ($p in $cand) {
        $id = $p.Id
        if (-not $now.ContainsKey($id) -or (Get-StartKey $now[$id]) -ne $cpuA[$id].start) { $skip.gone++; continue }
        $q = $now[$id]
        if ($fgGuard -and [uint32]$id -eq $fg) { $skip.fg++; continue }
        if ($codeKind.ContainsKey($id) -and $claudeHostPids.ContainsKey([int]$id)) { $skip.claudehost++; continue }
        $minAge = $claudeMinAge; if ($codeKind.ContainsKey($id)) { $minAge = $codeMinAge }
        if ($minAge -gt 0) {
            $ageMin = $null; try { $ageMin = ([DateTime]::UtcNow - $q.StartTime.ToUniversalTime()).TotalMinutes } catch { }
            if ($null -ne $ageMin -and $ageMin -lt $minAge) { $skip.young++; continue }
        }
        if ($exempt.ContainsKey("$id|$($cpuA[$id].start)")) { $skip.exempt++; continue }   # 0.3.0: tripped the storm rule within the last day
        if ($Mode -eq 'self') { [void]$idle.Add($q); continue }
        if ($ancestors.ContainsKey([int]$id)) { $skip.own++; continue }
        $c1 = [double]$q.CPU
        if (($c1 - $cpuA[$id].cpu) -ge 0.05) { $skip.busy++; continue }
        if ($codeKind.ContainsKey($id)) {
            # a Code host needs a quiet history, not just a quiet 10 s: the host of the window the user is typing in serves keystrokes
            $kq = "$id|$($cpuA[$id].start)"
            if (-not $qsPrev.ContainsKey($kq) -or (($epochNow - [long]$qsPrev[$kq]) -lt $codeQuietNeed)) { $skip.quiet++; continue }
        }
        if ($fgGuard) {
            $k = "$id|$($cpuA[$id].start)"
            if ($prevCpu.ContainsKey($k) -and (($c1 - $prevCpu[$k]) -gt $recentCpu)) { $skip.recent++; continue }
        }
        [void]$idle.Add($q)
    }
    # 0.3.0: the front window and the protected hosts are read again as late as possible, right before a trim; a Code window in front keeps
    # every Code host out of this run
    if ($doApply) {
        [uint32]$fg2 = 0; [void][WsTrim]::GetWindowThreadProcessId([WsTrim]::GetForegroundWindow(), [ref]$fg2)
        $fgIsCode = $false; try { $fgIsCode = ((Get-Process -Id ([int]$fg2) -ErrorAction Stop).ProcessName -eq 'Code') } catch { }
        Read-Snap
        $keep = New-Object System.Collections.ArrayList
        foreach ($q in $idle) {
            $isCode = $codeKind.ContainsKey($q.Id)
            if (($fgGuard -and ([uint32]$q.Id -eq $fg2 -or ($isCode -and $fgIsCode))) -or ($isCode -and $claudeHostPids.ContainsKey([int]$q.Id))) { $skip.recheck++ } else { [void]$keep.Add($q) }
        }
        $idle = $keep
    }
    $nIdle = $idle.Count
    $ws0 = Sum-WS $idle
    $free0 = Get-FreeMB
    $skipTxt = "skipped fg $($skip.fg) recent $($skip.recent) busy $($skip.busy) own $($skip.own)"
    $codeIdle = @($idle | Where-Object { $codeKind.ContainsKey($_.Id) })
    $codeNote = $null
    $skipYoung = " young $($skip.young)"
    if ($codeOn) { $skipTxt += " quiet $($skip.quiet)"; $codeNote = "code idle $($codeIdle.Count) of $($codeElig.Count) hosts, resident $(Sum-WS $codeIdle) MB" }
    $skipTxt += $skipYoung
    if ($codeOn) { $skipTxt += " claudehost $($skip.claudehost)" }
    $skipTxt += " exempt $($skip.exempt) recheck $($skip.recheck) gone $($skip.gone)"   # gone: exited or replaced since the listing, counted at the idle test and again at the per-process check before a trim
    function Save-State($trimList) {
        $nowAll = @(); if ($claudeNames.Count -gt 0) { $nowAll = @(Get-Process -Name $claudeNames -ErrorAction SilentlyContinue) }
        $nowAll = @($nowAll) + @(Get-CodeEligible)   # Code hosts are tracked (CPU only) at every stage so their quiet history exists when stage 2 starts
        $nowE = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
        $prevE = @{}
        if ($state -and $state.procs) { foreach ($e in @($state.procs)) { $qv = $nowE; if ($null -ne $e.qs) { $qv = [long]$e.qs }; $prevE["$($e.pid)|$($e.start)"] = @{ cpu = [double]$e.cpu; qs = $qv } } }
        $fresh = @{}
        foreach ($p in $nowAll) {
            $k = "$($p.Id)|$(Get-StartKey $p)"
            $c = [math]::Round([double]$p.CPU, 3)
            $qs = $nowE
            if ($prevE.ContainsKey($k)) { if (($c - $prevE[$k].cpu) -le $recentCpu) { $qs = $prevE[$k].qs } }
            $fresh[$k] = @{ cpu = $c; qs = $qs }
        }
        $merged = @{}
        if ($Mode -eq 'task') { foreach ($k in $fresh.Keys) { $merged[$k] = $fresh[$k] } }
        else {
            # seat and self runs refresh only the pids they touched; every other baseline keeps its previous-run value
            foreach ($k in $prevE.Keys) { if ($fresh.ContainsKey($k)) { $merged[$k] = $prevE[$k] } }
            foreach ($p in $cand) { $k = "$($p.Id)|$(Get-StartKey $p)"; if ($fresh.ContainsKey($k)) { $merged[$k] = $fresh[$k] } }
            foreach ($k in $fresh.Keys) { if (-not $merged.ContainsKey($k)) { $merged[$k] = $fresh[$k] } }
        }
        $procs = @()
        foreach ($k in $merged.Keys) { $a = $k.Split('|'); $procs += @{ pid = [int]$a[0]; start = [int64]$a[1]; cpu = $merged[$k].cpu; qs = [long]$merged[$k].qs } }
        $lt = @()
        if ($Mode -eq 'task') { $lt = $trimList }
        elseif ($state -and $state.last_trim) { $lt = @($state.last_trim) }
        $obj = @{ updated = (Get-Stamp); mode = $Mode; procs = $procs; last_trim = $lt; summary_last = $summaryLast }
        ($obj | ConvertTo-Json -Depth 5) | Set-Content -LiteralPath $statePath -Encoding ASCII
    }

    if ($Mode -ne 'task' -and $nIdle -eq 0) {
        Write-Log "$(Get-Stamp) $stageTag $Mode SKIPPED: pid $TargetPid not trimmed ($skipTxt); free $free0 MB; run $([math]::Round($runWatch.Elapsed.TotalSeconds)) s"
        Save-State @()
        exit 7
    }

    if ($List) {
        Write-Output "idle set, oldest first (pid, started, resident MB, kind):"
        $idle | Sort-Object { try { $_.StartTime } catch { [DateTime]::MaxValue } } | ForEach-Object {
            $st = ''; try { $st = $_.StartTime.ToString('yyyy-MM-dd HH:mm:ss') } catch { }
            $kd = 'claude'; if ($codeKind.ContainsKey($_.Id)) { $kd = "Code $($codeKind[$_.Id])" }
            Write-Output ('  {0,7}  {1}  {2,6}  {3}' -f $_.Id, $st, [math]::Round($_.WorkingSet64 / 1MB), $kd)
        }
    }

    $extras = @($regrow, $skipTxt, $codeNote) + $notes | Where-Object { $_ }

    $stepMs.select = $sw.ElapsedMilliseconds; $sw.Restart()
    # ---- dry run ----
    if (-not $doApply) {
        $extras = @($extras) + "steps-ms enum $($stepMs.enum) summary $($stepMs.summary) select $($stepMs.select)"
        $line = "$(Get-Stamp) $stageTag $Mode DRY: $nIdle idle of $nAll $nameStr; resident $ws0 MB; free $free0 MB; storm n/a; failed 0; 0 ms; $($extras -join '; '); run $([math]::Round($runWatch.Elapsed.TotalSeconds)) s"
        Write-Log $line
        Save-State @()
        exit 0
    }

    # ---- trim ----
    $trimmed = New-Object System.Collections.ArrayList
    $wsBefore = @{}   # 0.3.3: each trimmed pid's working set, read at its re-check right before its trim
    $fail = 0; $failCodes = @()
    $t0 = Get-Date
    foreach ($q in $idle) {
        if ($codeKind.ContainsKey($q.Id) -and ($codeKinds -notcontains $codeKind[$q.Id])) { continue }   # never reached; a Code kind outside the allowed list is not trimmed
        # 0.3.1: the front window and the process identity once more, per process, right before its trim (the steps since the late
        # re-read can take seconds on a loaded machine)
        [uint32]$fg3 = 0; [void][WsTrim]::GetWindowThreadProcessId([WsTrim]::GetForegroundWindow(), [ref]$fg3)
        if ($fgGuard -and [uint32]$q.Id -eq $fg3) { $skip.recheck++; continue }
        if ($fgGuard -and $codeKind.ContainsKey($q.Id) -and $fg3 -gt 0) {
            $fgIsCode3 = $false; try { $fgIsCode3 = ((Get-Process -Id ([int]$fg3) -ErrorAction Stop).ProcessName -eq 'Code') } catch { }
            if ($fgIsCode3) { $skip.recheck++; continue }
        }
        $chk = Get-Process -Id $q.Id -ErrorAction SilentlyContinue
        if (-not $chk -or ((Get-StartKey $chk) -ne $cpuA[$q.Id].start)) { $skip.gone++; continue }
        $wsNow = [double]$chk.WorkingSet64
        $r = [WsTrim]::Trim($q.Id)
        if ($r -eq 0) { [void]$trimmed.Add($q); $wsBefore[$q.Id] = $wsNow } else { $fail++; $failCodes += $r }
    }
    $trimMs = [math]::Round(((Get-Date) - $t0).TotalMilliseconds)
    $skipTxt = $skipTxt -replace ' recheck \d+ gone \d+', " recheck $($skip.recheck) gone $($skip.gone)"   # the per-process re-check above may have dropped more
    $sw.Restart()
    $ids = @($trimmed | ForEach-Object { $_.Id })
    # 0.3.3: the before figure on the APPLY line has the same basis as the 2 s and 30 s figures, the processes actually trimmed (up to 0.3.2
    # it summed the whole idle set, so a process dropped at the re-check, or a failed trim, read as memory released)
    $wsT0 = 0.0; foreach ($k in $wsBefore.Keys) { $wsT0 += $wsBefore[$k] }; $wsT0 = [math]::Round($wsT0 / 1MB)

    $pc = $null; try { $pc = New-Object System.Diagnostics.PerformanceCounter('Memory', 'Pages Input/sec'); [void]$pc.NextValue() } catch { $pc = $null }
    $cpuT = @{}; $startOf = @{}
    if ($ids.Count -gt 0) { Get-Process -Id $ids -ErrorAction SilentlyContinue | ForEach-Object { $cpuT[$_.Id] = [double]$_.CPU; $startOf[$_.Id] = (Get-StartKey $_) } }
    $samples = New-Object System.Collections.ArrayList
    [void]$samples.Add(@{ t = 0.0; cpu = $cpuT })
    $stepMs.prep = $sw.ElapsedMilliseconds
    $w = [Diagnostics.Stopwatch]::StartNew()
    $ws2 = 0; $free2 = 0; $pagesMax = 0; $storm = $null; $curProcs = @{}
    $thr = $stormPct / 100.0
    for ($i = 1; $i -le 15; $i++) {
        Start-Sleep -Seconds 2
        $t = $w.Elapsed.TotalSeconds
        $curProcs = @{}
        if ($ids.Count -gt 0) { Get-Process -Id $ids -ErrorAction SilentlyContinue | ForEach-Object { $curProcs[$_.Id] = $_ } }
        if ($i -eq 1) { $ws2 = Sum-WS $curProcs.Values; $free2 = Get-FreeMB }
        if ($pc) { try { $v = [math]::Round($pc.NextValue()); if ($v -gt $pagesMax) { $pagesMax = $v } } catch { } }
        $cpuNow = @{}; foreach ($k in $curProcs.Keys) { $cpuNow[$k] = [double]$curProcs[$k].CPU }
        if ($t -ge 10 -and -not $storm) {
            $base = $null
            foreach ($s in $samples) { if ($s.t -le ($t - 10)) { $base = $s } }
            if ($base) {
                $win = $t - $base.t
                foreach ($k in $cpuNow.Keys) {
                    if ($base.cpu.ContainsKey($k)) {
                        $d = $cpuNow[$k] - $base.cpu[$k]
                        if ($d -ge ($thr * $win)) { $storm = @{ pid = $k; cpu = [math]::Round($d, 2); win = [math]::Round($win, 1) }; break }
                    }
                }
            }
        }
        [void]$samples.Add(@{ t = $t; cpu = $cpuNow })
        if ($storm -and $stormAction -eq 'stop') { break }
    }
    $stepMs.sample = [math]::Round($w.Elapsed.TotalMilliseconds)
    $ws30 = Sum-WS $curProcs.Values
    $free30 = Get-FreeMB
    $cpuWithin = 0
    foreach ($k in $curProcs.Keys) { if ($cpuT.ContainsKey($k) -and (([double]$curProcs[$k].CPU - $cpuT[$k]) -gt 0.05)) { $cpuWithin++ } }

    $stormTxt = 'none'
    $sentinel = Get-SentinelPagesIn
    if ($storm) { $stormTxt = "pid $($storm.pid) $($storm.cpu) cpu-s in $($storm.win) s, sentinel pagesIn $sentinel, own pagesin-max $pagesMax/s" }
    if ($storm -and $stormAction -eq 'stop') {
        $stormName = ''; try { if ($curProcs.ContainsKey([int]$storm.pid)) { $stormName = [string]$curProcs[[int]$storm.pid].ProcessName } } catch { }
        $stopObj = @{ at = (Get-Stamp); pid = $storm.pid; name = $stormName; cpu_seconds = $storm.cpu; window_seconds = $storm.win; pagesin_max = $pagesMax; sentinel_pagesin = $sentinel; action = 'stop' }
        ($stopObj | ConvertTo-Json) | Set-Content -LiteralPath $stopPath -Encoding ASCII
        $stormTxt += ' HALTED govern.stop written'
        try {
            $xi = @(); foreach ($k in $exempt.Keys) { $ka = $k.Split('|'); $xi += @{ pid = [int]$ka[0]; start = [int64]$ka[1]; until = $exempt[$k] } }
            $xi += @{ pid = [int]$storm.pid; start = [int64]$startOf[[int]$storm.pid]; until = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds() + 86400 + [long]($stormResume * 60) }   # a day after the halt can end
            (@{ items = $xi } | ConvertTo-Json -Depth 4) | Set-Content -LiteralPath $exemptPath -Encoding ASCII
        } catch { $stormTxt += ' (exempt list not written)' }
    }
    $failTxt = "$fail"; if ($fail -gt 0) { $failTxt = "$fail (codes $((($failCodes | Select-Object -Unique) -join ',')))" }
    $codeNote2 = $null
    if ($codeOn) {
        $cT = @($trimmed | Where-Object { $codeKind.ContainsKey($_.Id) })
        $cLive = @($curProcs.Values | Where-Object { $codeKind.ContainsKey($_.Id) })
        $cB = 0.0; foreach ($q in $cT) { $cB += $wsBefore[$q.Id] }
        $codeNote2 = "code trimmed $($cT.Count) of $($codeIdle.Count) idle, resident $([math]::Round($cB / 1MB)) -> $(Sum-WS $cLive) MB at 30 s"
    }
    $extras = @($regrow, $skipTxt, "trimmed $($trimmed.Count) of $nIdle idle", "idle-set resident $ws0 MB", $codeNote2, "pagesin-max $pagesMax/s", "sentinel pagesIn $sentinel", "steps-ms enum $($stepMs.enum) summary $($stepMs.summary) select $($stepMs.select) trim $trimMs prep $($stepMs.prep) sample $($stepMs.sample)") + $notes | Where-Object { $_ }
    $line = "$(Get-Stamp) $stageTag $Mode APPLY: $nIdle idle of $nAll $nameStr; resident $wsT0 -> $ws2 (2s) -> $ws30 (30s) MB; free $free0 -> $free2 -> $free30 MB; cpu-within-30s $cpuWithin of $($trimmed.Count); storm $stormTxt; failed $failTxt; $trimMs ms; $($extras -join '; '); run $([math]::Round($runWatch.Elapsed.TotalSeconds)) s"
    Write-Log $line

    $lt = @(); foreach ($k in $curProcs.Keys) { $lt += @{ pid = $k; start = $startOf[$k]; ws30 = [math]::Round($curProcs[$k].WorkingSet64 / 1MB, 1) } }
    Save-State $lt
    if ($storm -and $stormAction -eq 'stop') { exit 2 }
    exit 0
}
catch {
    try { Write-Log "$(Get-Stamp) $stageTag $Mode ERROR: $($_.Exception.Message) at line $($_.InvocationInfo.ScriptLineNumber); nothing further trimmed" } catch { }
    exit 1
}
finally {
    if ($haveMutex) { try { $mutex.ReleaseMutex() } catch { } }
}
