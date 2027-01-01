# engine_step16_test.ps1  hand-run test of the 0.3.0 engine features, on a temp settings folder. Nothing it runs can trim a process:
# every case that passes -Apply either ends before any trim (a run skipped for plentiful memory) or has no process it may touch
# (the targets are Code at stage 1, which is not allowed, or the only target is in exclusions).
# Run it from the ramgovern folder:  powershell -NoProfile -ExecutionPolicy Bypass -File .\tests\engine_step16_test.ps1
# Cases: A  strict number settings (skip_above_free_mb, storm_resume_minutes), the skip-when-memory-is-plentiful run and the state it leaves
#        B  a halt this engine wrote resumes after storm_resume_minutes, and every other halt stays
#        C  the exemption list (govern.exempt.json): kept out, expired, unreadable
#        D  the dry line counts 'exempt' and 'recheck'; the own-chain skip still works from the single process snapshot
# Not covered here (a storm cannot be made safely): the halt that writes govern.exempt.json and names the process in govern.stop.
# Exit code 0 = all passed, 1 = a failure, 2 = no failure but a case was skipped (it needs something this machine lacks).
$ErrorActionPreference = 'Stop'
$Engine = Join-Path (Split-Path -Parent $PSScriptRoot) 'govern.ps1'
$tmp = Join-Path $env:TEMP ('step16_' + [guid]::NewGuid().ToString('N').Substring(0, 8))
New-Item -ItemType Directory -Force -Path $tmp | Out-Null
$cfgPath = Join-Path $tmp 'govern.json'; $logPath = Join-Path $tmp 'govern.log'
$stopPath = Join-Path $tmp 'govern.stop'; $statePath = Join-Path $tmp 'govern.state.json'; $exPath = Join-Path $tmp 'govern.exempt.json'
$real = Get-Content -Raw -LiteralPath (Join-Path (Split-Path -Parent $PSScriptRoot) 'govern.json') | ConvertFrom-Json
$fails = 0; $skips = 0; $passes = 0
function Assert([bool]$cond, [string]$msg) { if ($cond) { Write-Output "PASS  $msg"; $script:passes++ } else { Write-Output "FAIL  $msg"; $script:fails++ } }
function Skip-Case([string]$msg) { Write-Output "SKIP  $msg"; $script:skips++ }
function Write-Cfg([bool]$enabled, [string[]]$targets, [string[]]$excl, [hashtable]$extra = @{}) {
    $c = $real.PSObject.Copy()
    $c.enabled = $enabled; $c.idle_seconds = 5; $c.log_path = $logPath; $c.stage = 1; $c.targets = $targets; $c.exclusions = $excl
    Add-Member -InputObject $c -NotePropertyName summary_hour_interval -NotePropertyValue 0 -Force
    foreach ($k in $extra.Keys) { Add-Member -InputObject $c -NotePropertyName $k -NotePropertyValue $extra[$k] -Force }
    ($c | ConvertTo-Json -Depth 5) | Set-Content -Path $cfgPath -Encoding UTF8
}
function Run-Engine([string[]]$extra) {
    $out = & powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $Engine -Config $cfgPath -MutexName 'Local\RamGovernStep16Test' @extra 2>&1
    return @{ code = $LASTEXITCODE; out = ($out -join "`n") }
}
function Line-Count { if (Test-Path $logPath) { return @(Get-Content $logPath).Count } else { return 0 } }
function New-Lines([int]$before) { if (Test-Path $logPath) { return @(Get-Content $logPath | Select-Object -Skip $before) } else { return @() } }
function Last-Line { if (Test-Path $logPath) { return (Get-Content $logPath | Select-Object -Last 1) } else { return '' } }
function Put-Stop([hashtable]$obj, [int]$ageMin) {
    ($obj | ConvertTo-Json) | Set-Content -Path $stopPath -Encoding ASCII
    (Get-Item -LiteralPath $stopPath).LastWriteTime = (Get-Date).AddMinutes(-$ageMin)
}
function Clear-Halt { Remove-Item $stopPath -Force -ErrorAction SilentlyContinue; Get-ChildItem $tmp -Filter 'govern.stop.cleared_*' -ErrorAction SilentlyContinue | Remove-Item -Force; Remove-Item (Join-Path $tmp 'govern.halt-noted') -Force -ErrorAction SilentlyContinue }
$engineText = Get-Content -Raw -LiteralPath $Engine
$noProc = @('Code')   # at stage 1 Code is not an allowed target, so a run with these targets has nothing it may touch

# ---- A: strict number settings ----
$tk = $null; $er = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile($Engine, [ref]$tk, [ref]$er)
$fn = $ast.Find({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'Get-Num' }, $true)
if ($fn) {
    Invoke-Expression $fn.Extent.Text
    $boolNotes = @()
    function N($v) { return [pscustomobject]@{ k = $v } }
    Assert ((Get-Num (N 5) 'k' 0 100) -eq 5) 'Get-Num: the number 5 reads as 5'
    Assert ((Get-Num (N '7.5') 'k' 0 100) -eq 7.5) 'Get-Num: the text 7.5 reads as 7.5'
    Assert ((Get-Num (N 500) 'k' 0 100) -eq 100) 'Get-Num: a value above the ceiling is held at the ceiling'
    Assert ((Get-Num (N 0) 'k' 3 100) -eq 0) 'Get-Num: an explicit 0 stays 0 (it means off)'
    $boolNotes = @()
    foreach ($bad in @('abc', -1, $true, '', '1e999')) { $x = Get-Num (N $bad) 'k' 0 100; Assert ($x -eq 0) "Get-Num: '$bad' keeps the default 0" }
    Assert ($boolNotes.Count -eq 5) "Get-Num: each of the 5 bad values left a note ($($boolNotes.Count))"
    Assert ((Get-Num ([pscustomobject]@{}) 'k' 9 100) -eq 9) 'Get-Num: an absent key gives the default'
} else { Skip-Case 'the engine has no Get-Num; case A (number readers) not run' }

# a run skipped for plentiful memory: START and one SKIP-FREE line, no trim, no DRY or APPLY line
if ($engineText -match 'SKIP-FREE') {
    Write-Cfg $true $noProc @('explorer', 'dwm') @{ skip_above_free_mb = 1; task_name = 'ramgovern_step16_test_none' }   # a task name that cannot exist: no cadence note on the line
    $b = Line-Count; $r = Run-Engine @('-Mode', 'task', '-Apply'); $new = New-Lines $b
    Assert ($r.code -eq 0) "skip_above_free_mb 1: exit 0 (got $($r.code))"
    Assert ($new.Count -eq 2 -and $new[0] -match ' task START: ' -and $new[1] -match ' task SKIP-FREE: free \d+ MB at or above skip_above_free_mb 1 MB; nothing trimmed this run') "skip_above_free_mb 1: START then one SKIP-FREE line: $($new -join ' | ')"
    Assert (-not ($new | Where-Object { $_ -match ' APPLY: | DRY: ' })) 'a skipped run writes no APPLY or DRY line'
    Write-Cfg $true $noProc @('explorer', 'dwm') @{ skip_above_free_mb = 1; storm_resume_minutes = 'abc'; task_name = 'ramgovern_step16_test_none' }
    $b = Line-Count; [void](Run-Engine @('-Mode', 'task', '-Apply')); $new = New-Lines $b
    Assert ($new.Count -eq 2 -and $new[1] -match ' task SKIP-FREE: .*nothing trimmed this run; .*storm_resume_minutes is not a number of zero or more, treated as 0') "a SKIP-FREE line carries the notes, so a bad setting is logged even when every run skips: $($new[1])"
    # the state a skipped run leaves: the quiet history of every tracked process starts again, the CPU baselines stay
    Write-Cfg $false @('claude') @('explorer', 'dwm') @{ claude_min_age_minutes = 0 }
    Remove-Item $statePath -Force -ErrorAction SilentlyContinue
    [void](Run-Engine @('-Mode', 'task'))
    $s0 = Get-Content -Raw $statePath | ConvertFrom-Json
    $p0 = @($s0.procs)
    if ($p0.Count -ge 1) {
        $t0 = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
        Start-Sleep -Seconds 2
        Write-Cfg $true @('claude') @('claude', 'explorer', 'dwm') @{ skip_above_free_mb = 1 }   # claude in exclusions: nothing it could trim, whatever happens
        [void](Run-Engine @('-Mode', 'task', '-Apply'))
        $s1 = Get-Content -Raw $statePath | ConvertFrom-Json
        $p1 = @($s1.procs)
        $allNew = (@($p1 | Where-Object { [long]$_.qs -ge $t0 }).Count -eq $p1.Count)
        Assert ($p1.Count -eq $p0.Count -and $allNew) "a skipped run restarts the quiet history of all $($p1.Count) tracked processes (qs refreshed) and keeps them"
        $same = $true; for ($i = 0; $i -lt $p0.Count; $i++) { if ([double]$p0[$i].cpu -ne [double]$p1[$i].cpu) { $same = $false } }
        Assert $same 'a skipped run keeps every CPU baseline as it was'
    } else { Skip-Case 'no claude.exe or Code process is tracked right now; the state check after a skipped run is not run' }
    # 0 = off, and a bad value is off with a note (dry runs: the note rides on the DRY line)
    Write-Cfg $false $noProc @('explorer', 'dwm') @{ skip_above_free_mb = 0 }
    [void](Run-Engine @('-Mode', 'task')); Assert ((Last-Line) -match ' task DRY: ' -and (Last-Line) -notmatch 'SKIP-FREE') 'skip_above_free_mb 0: no skip'
    foreach ($bad in @('abc', -5, $true)) {
        Write-Cfg $false $noProc @('explorer', 'dwm') @{ skip_above_free_mb = $bad }
        [void](Run-Engine @('-Mode', 'task'))
        Assert ((Last-Line) -match 'skip_above_free_mb is not a number of zero or more, treated as 0') "skip_above_free_mb as '$bad' is off and says so"
    }
    # 0.3.1: an older number setting given as text keeps its default and the log line says so (it used to switch the protection off silently)
    Write-Cfg $false $noProc @('explorer', 'dwm') @{ claude_min_age_minutes = 'two'; code_idle_runs = 'x' }
    [void](Run-Engine @('-Mode', 'task')); $ln = Last-Line
    Assert ($ln -match 'claude_min_age_minutes is not a number of zero or more, treated as 2' -and $ln -match 'code_idle_runs is not a number of zero or more, treated as 2') "a text value for an older number setting keeps its default and is named: $($ln.Substring(0, [math]::Min(120, $ln.Length)))"
    # 0.3.1: a skipped run with no readable state file still saves one, with its summary stamp
    Write-Cfg $true $noProc @('explorer', 'dwm') @{ skip_above_free_mb = 1; task_name = 'ramgovern_step16_test_none' }
    Remove-Item $statePath -Force -ErrorAction SilentlyContinue
    [void](Run-Engine @('-Mode', 'task', '-Apply'))
    $stOk = $false; try { $stOk = [bool]((Get-Content -Raw $statePath | ConvertFrom-Json).summary_last) } catch { }
    Assert $stOk 'a skipped run with no state file leaves one with summary_last, so the summaries are not rerun every run'
} else { Skip-Case 'the engine has no SKIP-FREE step; case A (skip run) not run' }

# ---- B: a halt this engine wrote resumes after storm_resume_minutes; every other halt stays ----
if ($engineText -match 'RESUMED') {
    $engineStop = @{ at = '2026-01-01 00:00:00 +00:00'; pid = 4242; name = 'fakeproc'; action = 'stop' }
    Write-Cfg $true $noProc @('explorer', 'dwm') @{ skip_above_free_mb = 1; storm_resume_minutes = 5 }   # a resumed run ends at the skip, so nothing is ever trimmed
    Clear-Halt; Set-Content -Path (Join-Path $tmp 'govern.halt-noted') -Value 'noted' -Encoding ASCII
    Put-Stop $engineStop 10
    $b = Line-Count; $r = Run-Engine @('-Mode', 'task', '-Apply'); $new = New-Lines $b
    $cleared = @(Get-ChildItem $tmp -Filter 'govern.stop.cleared_*')
    Assert ($r.code -eq 0 -and -not (Test-Path $stopPath) -and $cleared.Count -eq 1) "an engine-written halt older than storm_resume_minutes resumes: exit 0, govern.stop moved aside ($($cleared.Count) cleared file)"
    Assert ($new.Count -ge 1 -and $new[0] -match ' task RESUMED: govern.stop moved to govern\.stop\.cleared_\d{8}_\d{6}_\d{3} after 5 min; the halt was written at 2026-01-01 00:00:00 \+00:00 for pid 4242 \(fakeproc\)$') "the RESUMED line names the halt time and the process: $($new[0])"
    Assert ($new.Count -eq 3 -and $new[2] -match 'SKIP-FREE') "after RESUMED the run goes on to its own lines (START, SKIP-FREE): $($new.Count) lines"
    Assert (-not (Test-Path (Join-Path $tmp 'govern.halt-noted'))) 'a resume clears the hourly halt marker, so the next halt is noted at once'
    Put-Stop $engineStop 10
    [void](Run-Engine @('-Mode', 'task', '-Apply'))
    $cleared2 = @(Get-ChildItem $tmp -Filter 'govern.stop.cleared_*')
    Assert ($cleared2.Count -eq 2) "a second resume leaves a second cleared file; no name is reused ($($cleared2.Count))"
    $stays = @(
        @{ n = 'younger than storm_resume_minutes'; obj = $engineStop; age = 1; args = @('-Mode', 'task', '-Apply'); cfg = 5 },
        @{ n = 'a hand-made file (no action, no pid)'; obj = @{ test = $true }; age = 10; args = @('-Mode', 'task', '-Apply'); cfg = 5 },
        @{ n = 'action stop but no pid'; obj = @{ action = 'stop' }; age = 10; args = @('-Mode', 'task', '-Apply'); cfg = 5 },
        @{ n = 'storm_resume_minutes 0 (the default)'; obj = $engineStop; age = 600; args = @('-Mode', 'task', '-Apply'); cfg = 0 },
        @{ n = 'a dry run (no -Apply)'; obj = $engineStop; age = 10; args = @('-Mode', 'task'); cfg = 5 },
        @{ n = 'a self run'; obj = $engineStop; age = 10; args = @('-Mode', 'self', '-TargetPid', "$PID", '-Apply'); cfg = 5 })
    foreach ($c in $stays) {
        Clear-Halt
        Write-Cfg $true $noProc @('explorer', 'dwm') @{ skip_above_free_mb = 1; storm_resume_minutes = $c.cfg }
        Put-Stop $c.obj $c.age
        $r = Run-Engine $c.args
        Assert ($r.code -eq 3 -and (Test-Path $stopPath) -and @(Get-ChildItem $tmp -Filter 'govern.stop.cleared_*').Count -eq 0) "the halt stays: $($c.n) (exit $($r.code))"
    }
    Clear-Halt
    Write-Cfg $false $noProc @('explorer', 'dwm') @{ skip_above_free_mb = 1; storm_resume_minutes = 5 }   # enabled false
    Put-Stop $engineStop 10
    $r = Run-Engine @('-Mode', 'task', '-Apply')
    Assert ($r.code -eq 3 -and (Test-Path $stopPath)) "the halt stays when enabled is false (exit $($r.code))"
    Clear-Halt
    # 0.3.1: a run that waited for the run lock looks at govern.stop again once it has the lock
    Clear-Halt
    Write-Cfg $true $noProc @('explorer', 'dwm') @{ skip_above_free_mb = 1; task_lock_wait_seconds = 60; task_name = 'ramgovern_step16_test_none' }
    $spDir = Join-Path $tmp 'a folder with spaces'; New-Item -ItemType Directory -Force -Path $spDir | Out-Null
    Copy-Item -LiteralPath $Engine -Destination (Join-Path $spDir 'govern.ps1') -Force
    $mx2 = New-Object System.Threading.Mutex($false, 'Local\RamGovernStep16Test'); $held2 = $mx2.WaitOne(0)
    try {
        $b = Line-Count
        $proc = Start-Process -FilePath 'powershell.exe' -PassThru -WindowStyle Hidden -ArgumentList @('-NoLogo', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', ('"' + (Join-Path $spDir 'govern.ps1') + '"'), '-Config', ('"' + $cfgPath + '"'), '-MutexName', 'Local\RamGovernStep16Test', '-Mode', 'task', '-Apply')
        [void]$proc.Handle
        Start-Sleep -Seconds 6
        Put-Stop @{ test = $true } 0   # a halt written while the child waits for the lock
        $mx2.ReleaseMutex(); $held2 = $false
        $exited = $proc.WaitForExit(240000)
        $new = New-Lines $b
        Assert ($exited -and $proc.ExitCode -eq 3) "a run that waited for the lock stops when a halt appeared meanwhile: exit 3 (exited $exited)"
        if (@($new | Where-Object { $_ -match 'SKIP-HALT: govern.stop appeared while this run waited for the run lock' }).Count -eq 1) { Assert $true 'the halt that appeared during the wait is named in one SKIP-HALT line' }
        elseif (@($new | Where-Object { $_ -match 'SKIP-HALT: govern.stop present since' }).Count -ge 1) { Skip-Case 'the child started after the lock was released, so it saw the halt at its first look; the in-wait re-check was not exercised on this run' }
        else { Assert $false "no SKIP-HALT line after the halt: $($new -join ' | ')" }
    } finally { if ($held2) { try { $mx2.ReleaseMutex() } catch { } }; $mx2.Dispose(); Clear-Halt }
    # 0.3.1: a resume works from a folder whose path holds braces (the file name was built with a format string before)
    $braceDir = Join-Path $tmp 'with {braces} inside'; New-Item -ItemType Directory -Force -Path $braceDir | Out-Null
    $keepCfg = $cfgPath; $keepLog = $logPath; $keepStop = $stopPath
    $cfgPath = Join-Path $braceDir 'govern.json'; $logPath = Join-Path $braceDir 'govern.log'; $stopPath = Join-Path $braceDir 'govern.stop'
    Write-Cfg $true $noProc @('explorer', 'dwm') @{ skip_above_free_mb = 1; storm_resume_minutes = 5; task_name = 'ramgovern_step16_test_none' }
    Put-Stop $engineStop 10
    $r = Run-Engine @('-Mode', 'task', '-Apply')
    Assert ($r.code -eq 0 -and -not (Test-Path -LiteralPath $stopPath) -and @(Get-ChildItem -LiteralPath $braceDir -Filter 'govern.stop.cleared_*').Count -eq 1) "an engine-written halt resumes from a folder whose path holds braces (exit $($r.code))"
    $cfgPath = $keepCfg; $logPath = $keepLog; $stopPath = $keepStop
} else { Skip-Case 'the engine has no storm resume; case B not run' }

# ---- C and D: the exemption list ----
if ($engineText -match 'govern\.exempt\.json') {
    $claude = @(Get-Process -Name claude -ErrorAction SilentlyContinue)
    if ($claude.Count -ge 2) {
        Write-Cfg $false @('claude') @('explorer', 'dwm') @{ claude_min_age_minutes = 0 }
        Remove-Item $exPath -Force -ErrorAction SilentlyContinue
        [void](Run-Engine @('-Mode', 'task')); $base = Last-Line
        Assert ($base -match ' task DRY: \d+ idle of \d+ claude' -and $base -match ' exempt 0 recheck 0') "the dry line carries exempt and recheck counts (none exempt): $($base.Substring(0, [math]::Min(150, $base.Length)))"
        $far = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds() + 3600
        $items = @(); foreach ($p in $claude) { try { $items += @{ pid = [int]$p.Id; start = [int64]$p.StartTime.ToFileTimeUtc(); until = $far } } catch { } }
        (@{ items = $items } | ConvertTo-Json -Depth 4) | Set-Content -Path $exPath -Encoding ASCII
        [void](Run-Engine @('-Mode', 'task')); $ex = Last-Line
        $nEx = [int]([regex]::Match($ex, ' exempt (\d+) recheck')).Groups[1].Value
        Assert ($ex -match ' task DRY: 0 idle of ' -and $nEx -ge 1) "every listed claude.exe is kept out: 0 idle, exempt $nEx"
        $past = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds() - 10
        $items2 = @(); foreach ($p in $claude) { try { $items2 += @{ pid = [int]$p.Id; start = [int64]$p.StartTime.ToFileTimeUtc(); until = $past } } catch { } }
        (@{ items = $items2 } | ConvertTo-Json -Depth 4) | Set-Content -Path $exPath -Encoding ASCII
        [void](Run-Engine @('-Mode', 'task')); $exp = Last-Line
        Assert ($exp -match ' exempt 0 recheck 0') 'an expired entry exempts nothing'
        Set-Content -Path $exPath -Value '{not json' -Encoding ASCII
        [void](Run-Engine @('-Mode', 'task')); $un = Last-Line
        Assert ($un -match 'exempt list unreadable' -and $un -match ' exempt 0 recheck 0') 'an unreadable list is a note, and nothing is exempt'
        # a self run on an exempt process (any claude.exe that is not on this test's own chain) is skipped, and says exempt 1
        (@{ items = $items } | ConvertTo-Json -Depth 4) | Set-Content -Path $exPath -Encoding ASCII
        $own = @{}; $cur = $PID
        for ($i = 0; $i -lt 10 -and $cur; $i++) { $own[[int]$cur] = $true; $pp = (Get-CimInstance Win32_Process -Filter "ProcessId=$cur" -ErrorAction SilentlyContinue).ParentProcessId; if (-not $pp) { break }; $cur = [int]$pp }
        $victim = @($claude | Where-Object { -not $own.ContainsKey([int]$_.Id) } | Select-Object -First 1)
        if ($victim.Count -eq 1) {
            $r = Run-Engine @('-Mode', 'self', '-TargetPid', "$($victim[0].Id)"); $ll = Last-Line
            Assert ($r.code -eq 7 -and $ll -match 'self SKIPPED' -and $ll -match ' exempt 1 ') "a self run on an exempt claude.exe is skipped with exempt 1 (exit $($r.code))"
        } else { Skip-Case 'no claude.exe outside this test chain; the exempt self-run case is not run' }
        Remove-Item $exPath -Force -ErrorAction SilentlyContinue
    } else { Skip-Case 'fewer than 2 claude.exe processes; the exemption cases are not run' }
    # D the process snapshot: the engine's own C# helper (read out of govern.ps1 and compiled here) gives the same parent chain for this
    #   process as an independent per-process query, so the own-chain walk and the AI-host parents rest on correct data
    $mx = [regex]::Match($engineText, '(?s)\$code = @"\r?\n(.*?)\r?\n"@')
    if ($mx.Success -and $engineText -match 'public static string\[\] Snap') {
        Add-Type -TypeDefinition $mx.Groups[1].Value
        $parentOf = @{}; $names = @{}
        foreach ($rw in [WsTrim]::Snap()) { $q3 = $rw.Split('|'); $parentOf[[int]$q3[0]] = [int]$q3[1]; $names[[int]$q3[0]] = $q3[2] }
        $snapChain = @(); $c = [int]$PID
        for ($i = 0; $i -lt 10 -and $c -gt 0; $i++) { $snapChain += $c; if (-not $parentOf.ContainsKey($c)) { break }; $c = [int]$parentOf[$c] }
        $cimChain = @(); $c = [int]$PID
        for ($i = 0; $i -lt 10 -and $c -gt 0; $i++) {
            $cimChain += $c
            $cp = Get-CimInstance Win32_Process -Filter "ProcessId=$c" -ErrorAction SilentlyContinue
            if (-not $cp -or -not $cp.ParentProcessId) { break }
            $c = [int]$cp.ParentProcessId
        }
        $n = [math]::Min($snapChain.Count, $cimChain.Count)
        Assert ($n -ge 2 -and (($snapChain[0..($n - 1)]) -join ',') -eq (($cimChain[0..($n - 1)]) -join ',')) "the snapshot's parent chain for this process matches an independent query: [$($snapChain -join ',')] against [$($cimChain -join ',')]"
        Assert ($names[[int]$PID] -match '^powershell') "the snapshot names this process correctly ($($names[[int]$PID]))"
        Assert ($parentOf.Count -ge 20) "the snapshot lists the machine's processes ($($parentOf.Count))"
    } else { Skip-Case 'could not read the C# helper out of the engine; the snapshot case is not run' }
    # D the own chain from the single snapshot: a seat run on this test's own claude.exe ancestor is skipped as own
    $anc = 0; $cur = $PID
    for ($i = 0; $i -lt 10 -and $cur; $i++) {
        $cp = Get-CimInstance Win32_Process -Filter "ProcessId=$cur" -ErrorAction SilentlyContinue
        if (-not $cp) { break }
        if ($cp.Name -eq 'claude.exe') { $anc = [int]$cp.ProcessId; break }
        $cur = [int]$cp.ParentProcessId
    }
    if ($anc -gt 0) {
        Write-Cfg $false @('claude') @('explorer', 'dwm') @{ claude_min_age_minutes = 0 }
        $r = Run-Engine @('-Mode', 'seat', '-TargetPid', "$anc"); $ll = Last-Line
        Assert ($r.code -eq 7 -and $ll -match 'seat SKIPPED' -and $ll -match ' own 1' -and $ll -notmatch 'ERROR') "a seat run on this test's own claude.exe is skipped as own, from the single snapshot (exit $($r.code))"
    } else { Skip-Case 'no claude.exe ancestor; the own-chain case is not run' }
} else { Skip-Case 'the engine has no exemption list; cases C and D not run' }

Remove-Item -Recurse -Force $tmp
Write-Output "engine_step16_test: $passes passed, $fails failed, $skips skipped"
if ($fails -gt 0) { exit 1 } elseif ($skips -gt 0) { exit 2 } else { Write-Output 'engine_step16_test: ALL PASSED'; exit 0 }
