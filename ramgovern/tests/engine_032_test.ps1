# engine_032_test.ps1  hand-run test of the 0.3.2 and 0.3.3 engine follow-ups, on a temp settings folder. Run it from the ramgovern folder:
#   powershell -NoProfile -ExecutionPolicy Bypass -File .\tests\engine_032_test.ps1
# Nothing it runs can trim a process it did not start: every case that passes -Apply either ends before any trim, has no process it may touch,
# or trims ONE throwaway claude.exe copy that the test itself starts (cases R0 to R5, selected by -Mode self -TargetPid).
# Cases: S  stage is read strictly like every other number setting
#        P  square brackets in the settings folder, the log path, the halt, state and exempt files; the sentinel setting stays a pattern
#        G  the skipped counts end gone N, and an APPLY line says trimmed T of N idle
#        R  the re-check right before a trim, on a real trim of a throwaway process (about 3 minutes: each trim waits out its 30 s watch)
#        U  the daily summary (govern_summary.ps1) run on the real log lines this test wrote
#        0.3.3: the APPLY line's resident before figure counts only the processes trimmed (R2 to R5, U), the idle set on its own token
# Exit code 0 = all passed, 1 = a failure, 2 = no failure but a case was skipped (it needs something this machine lacks).
# An unexpected error stops the cases and counts as a failure; the temp folder is still removed and the result line still printed.
$ErrorActionPreference = 'Stop'
$fails = 0; $skips = 0; $passes = 0
$Engine = Join-Path (Split-Path -Parent $PSScriptRoot) 'govern.ps1'
$tmp = Join-Path $env:TEMP ('e032_' + [guid]::NewGuid().ToString('N').Substring(0, 8))
New-Item -ItemType Directory -Force -Path $tmp | Out-Null
try {   # the cases below are not indented under this try; its catch and finally are at the end of the file
$cfgPath = Join-Path $tmp 'govern.json'; $logPath = Join-Path $tmp 'govern.log'
$stopPath = Join-Path $tmp 'govern.stop'; $statePath = Join-Path $tmp 'govern.state.json'; $exPath = Join-Path $tmp 'govern.exempt.json'
$real = Get-Content -Raw -LiteralPath (Join-Path (Split-Path -Parent $PSScriptRoot) 'govern.json') | ConvertFrom-Json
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
    $ErrorActionPreference = 'Continue'   # local to this function: a line the engine writes to stderr is read as output and cannot end the test
    $out = & powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $Engine -Config $cfgPath -MutexName 'Local\RamGovern032Test' @extra 2>&1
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

# ---- S: stage read strictly ----
# Every run here is a DRY run (no -Apply) or a skipped-for-plentiful-memory run at a stage that cannot reach Code, and the target is Code
# only, so nothing can be trimmed. A stage that is allowed to reach Code is only ever run without -Apply.
# The rule: a value under 2 runs as stage 1, and a fraction there says 'stage V is not a whole number, treated as 1'. A value of 2 or more
# runs as stage 2, and above 2 says 'stage N treated as 2' with N as written. A value that is not a number of zero or more keeps stage 1
# with the reader's note. No value gets two stage notes.
Assert ($engineText -match '\$stageRaw = Get-Num \$cfg .stage. ') 'the engine reads stage with the strict number reader (the S cases below run against it)'
$castPat = 'Cannot convert|Cannot process argument|CategoryInfo|FullyQualifiedErrorId|At line:'
$stageNote = 'stage is not a number of zero or more, treated as 1'
$anyStageNote = 'stage is not|stage \S+ treated|stage \S+ is not a whole'
function Stage-Notes([string]$ln) { return ([regex]::Matches($ln, 'stage is not a number|stage \S+ treated as|stage \S+ is not a whole')).Count }
function Stage-Dry($v, [bool]$absent = $false, [string]$rawJson = '') {
    # $rawJson: the stage value written into the settings file as raw JSON text (for numbers ConvertTo-Json would rewrite)
    Write-Cfg $false $noProc @('explorer', 'dwm') @{ stage = $v }
    if ($absent) { $o = Get-Content -Raw -LiteralPath $cfgPath | ConvertFrom-Json; [void]$o.PSObject.Properties.Remove('stage'); ($o | ConvertTo-Json -Depth 5) | Set-Content -LiteralPath $cfgPath -Encoding UTF8 }
    if ($rawJson) {
        $j = Get-Content -Raw -LiteralPath $cfgPath
        if (-not $j.Contains('"RAWSTAGE"')) { throw 'the RAWSTAGE placeholder is not in the settings file' }
        Set-Content -LiteralPath $cfgPath -Value $j.Replace('"RAWSTAGE"', $rawJson) -Encoding UTF8
    }
    $b = Line-Count; $r = Run-Engine @('-Mode', 'task'); $new = New-Lines $b
    return @{ r = $r; line = (@($new | Where-Object { $_ -match ' task DRY: ' }) | Select-Object -Last 1) }
}
# not a number of zero or more: stage 1, exit 0, no cast error in the output, the note on the DRY line.
# 'Infinity', '-Infinity' and 'NaN' are the texts that reach the reader's non-finite check: Windows PowerShell 5.1 parses them as non-finite
# doubles. '1e999' does not reach it there (.NET Framework cannot parse it, so it is plain text). No JSON number reaches it either:
# ConvertFrom-Json rejects 1e999 and JSON has no NaN or Infinity. The first assert shows this runtime parses them as the cases assume.
$dd = 0.0; $nf = [Globalization.NumberStyles]::Float; $inv = [Globalization.CultureInfo]::InvariantCulture
Assert ([double]::TryParse('Infinity', $nf, $inv, [ref]$dd) -and [double]::IsInfinity($dd) -and [double]::TryParse('NaN', $nf, $inv, [ref]$dd) -and [double]::IsNaN($dd)) 'this runtime parses Infinity and NaN as non-finite numbers, so those cases reach the non-finite check'
foreach ($bad in @('two', $true, -1, 'x', '', '1e999', 'Infinity', '-Infinity', 'NaN')) {
    $s = Stage-Dry $bad; $ln = [string]$s.line
    Assert ($s.r.code -eq 0 -and $s.r.out -notmatch $castPat) "stage '$bad': exit 0 and no cast error in the output (exit $($s.r.code))"
    Assert ($ln -match ' stage1 task DRY: ' -and $ln.Contains($stageNote) -and (Stage-Notes $ln) -eq 1) "stage '$bad': runs as stage 1 and the DRY line says so, once: $ln"
}
# valid whole values: no stage note, and the stage tag shows what ran
$s = Stage-Dry 1; $ln = [string]$s.line
Assert ($s.r.code -eq 0 -and $ln -match ' stage1 task DRY: ' -and $ln -notmatch $anyStageNote) "stage 1: stage1, exit 0, no stage note: $ln"
$s = Stage-Dry 2; $ln = [string]$s.line
Assert ($s.r.code -eq 0 -and $ln -match ' stage2 task DRY: ' -and $ln -notmatch $anyStageNote) "stage 2: stage2, exit 0, no stage note: $ln"
$s = Stage-Dry 'RAWSTAGE' $false '2.0'; $ln = [string]$s.line
Assert ($s.r.code -eq 0 -and $ln -match ' stage2 task DRY: ' -and $ln -notmatch $anyStageNote) "stage as the JSON number 2.0: stage2, no stage note: $ln"
$s = Stage-Dry '2'; $ln = [string]$s.line
Assert ($s.r.code -eq 0 -and $ln -match ' stage2 task DRY: ' -and $ln -notmatch $anyStageNote) "stage as the text 2: stage2, no stage note: $ln"
$s = Stage-Dry $null $true; $ln = [string]$s.line
Assert ($s.r.code -eq 0 -and $ln -match ' stage1 task DRY: ' -and $ln -notmatch $anyStageNote) "stage absent: default stage1, no stage note: $ln"
$s = Stage-Dry 0; $ln = [string]$s.line
Assert ($s.r.code -eq 0 -and $ln -match ' stage1 task DRY: ' -and $ln -notmatch $anyStageNote) "stage 0: runs as stage1, no stage note, as before: $ln"
# under 2: a fraction runs as stage 1 and its one note names stage 1 (0.3.1 rounded 1.5 and up to stage 2; 0.5 is not stage 0)
foreach ($v in @(0.5, 1.5, 1.9999)) {
    $s = Stage-Dry $v; $ln = [string]$s.line
    Assert ($s.r.code -eq 0 -and $ln -match ' stage1 task DRY: ' -and $ln.Contains("stage $v is not a whole number, treated as 1") -and (Stage-Notes $ln) -eq 1) "stage ${v}: stage1, one note naming stage 1: $ln"
}
# a fraction just below 2, as a JSON number and as text: still stage 1 (it must not round up to 2 through a double)
foreach ($form in @('number', 'text')) {
    if ($form -eq 'number') { $s = Stage-Dry 'RAWSTAGE' $false '1.99999999999999999' } else { $s = Stage-Dry '1.99999999999999999' }
    $ln = [string]$s.line
    Assert ($s.r.code -eq 0 -and $ln -match ' stage1 task DRY: ' -and $ln.Contains('stage 1.99999999999999999 is not a whole number, treated as 1') -and (Stage-Notes $ln) -eq 1) "stage 1.99999999999999999 as a JSON ${form}: stage1, one note naming stage 1: $ln"
}
# 2 or more: stage 2; above 2 one note 'stage N treated as 2' with N as written (no fraction note, no clipping, 32-bit range or not)
$above = @(@{ v = 3; n = '3' }, @{ v = 40; n = '40' }, @{ v = 2.5; n = '2.5' }, @{ v = 2.6; n = '2.6' }, @{ v = 3.7; n = '3.7' },
    @{ v = 99999999999; n = '99999999999' }, @{ v = 1e300; n = '1E+300' }, @{ v = '1e300'; n = '1E+300' })
foreach ($c in $above) {
    $s = Stage-Dry $c.v; $ln = [string]$s.line
    Assert ($s.r.code -eq 0 -and $s.r.out -notmatch $castPat -and $ln -match ' stage2 task DRY: ' -and $ln.Contains("stage $($c.n) treated as 2") -and (Stage-Notes $ln) -eq 1) "stage $($c.v) ($($c.v.GetType().Name)): runs as stage 2 with the one note 'stage $($c.n) treated as 2': $ln"
}
# a stage note rides on a SKIP-FREE line too (stage that cannot reach Code; the run ends before any trim)
foreach ($bad in @('two', -1)) {
    Write-Cfg $true $noProc @('explorer', 'dwm') @{ stage = $bad; skip_above_free_mb = 1; task_name = 'ramgovern_032_test_none' }
    $b = Line-Count; $r = Run-Engine @('-Mode', 'task', '-Apply'); $new = New-Lines $b
    $sf = [string](@($new | Where-Object { $_ -match ' task SKIP-FREE: ' }) | Select-Object -Last 1)
    Assert ($r.code -eq 0 -and $r.out -notmatch $castPat -and $sf -match ' stage1 task SKIP-FREE: ' -and $sf.Contains($stageNote)) "stage '$bad' on a SKIP-FREE line: exit 0, stage1, note present: $sf"
}

# ---- P: square brackets in paths ----
# Every path the engine reads or writes is taken literally, so a folder named with [ and ] works for govern.json, log_path, the state,
# halt, halt-noted and exemption files, the daily summary, and for the install folder itself. The helpers below are the literal-path twins
# of the ones above (the originals use -Path, which reads a [ ] in a name as a pattern).
$brDir = Join-Path $tmp 'with [brackets] inside'
[void][IO.Directory]::CreateDirectory($brDir)
$keepCfgE = $cfgPath; $keepLogE = $logPath; $keepStopE = $stopPath; $keepStateE = $statePath; $keepExE = $exPath
$cfgPath = Join-Path $brDir 'govern.json'; $logPath = Join-Path $brDir 'govern.log'; $stopPath = Join-Path $brDir 'govern.stop'
$statePath = Join-Path $brDir 'govern.state.json'; $exPath = Join-Path $brDir 'govern.exempt.json'
$notedE = Join-Path $brDir 'govern.halt-noted'
function Lp-Cfg([bool]$enabled, [string[]]$targets, [string[]]$excl, [hashtable]$extra = @{}) {
    $c = $real.PSObject.Copy()
    $c.enabled = $enabled; $c.idle_seconds = 5; $c.log_path = $logPath; $c.stage = 1; $c.targets = $targets; $c.exclusions = $excl
    Add-Member -InputObject $c -NotePropertyName summary_hour_interval -NotePropertyValue 0 -Force
    foreach ($k in $extra.Keys) { Add-Member -InputObject $c -NotePropertyName $k -NotePropertyValue $extra[$k] -Force }
    ($c | ConvertTo-Json -Depth 5) | Set-Content -LiteralPath $cfgPath -Encoding UTF8
}
function Lp-Run([string[]]$extra) { try { return (Run-Engine $extra) } catch { return @{ code = -1; out = $_.Exception.Message } } }
function Lp-Count { if (Test-Path -LiteralPath $logPath) { return @(Get-Content -LiteralPath $logPath).Count } else { return 0 } }
function Lp-New([int]$before) { if (Test-Path -LiteralPath $logPath) { return @(Get-Content -LiteralPath $logPath | Select-Object -Skip $before) } else { return @() } }
function Lp-PutStop([hashtable]$obj, [int]$ageMin) {
    ($obj | ConvertTo-Json) | Set-Content -LiteralPath $stopPath -Encoding ASCII
    (Get-Item -LiteralPath $stopPath).LastWriteTime = (Get-Date).AddMinutes(-$ageMin)
}
function Lp-Cleared { return @(Get-ChildItem -LiteralPath $brDir -Filter 'govern.stop.cleared_*' -ErrorAction SilentlyContinue) }
function Lp-ClearHalt {
    Remove-Item -LiteralPath $stopPath -Force -ErrorAction SilentlyContinue
    foreach ($f in (Lp-Cleared)) { Remove-Item -LiteralPath $f.FullName -Force -ErrorAction SilentlyContinue }
    Remove-Item -LiteralPath $notedE -Force -ErrorAction SilentlyContinue
}

# P1: settings, log and state in a bracket folder: a dry run reads the settings, writes START and DRY to the log there, and leaves its state file
Lp-ClearHalt
Lp-Cfg $true $noProc @('explorer', 'dwm')
$b = Lp-Count; $r = Lp-Run @('-Mode', 'task'); $new = Lp-New $b
Assert ($r.code -eq 0) "brackets: a dry run with settings and log in a folder with brackets exits 0 (exit $($r.code))"
Assert (@($new | Where-Object { $_ -match ' task START: ' }).Count -eq 1 -and @($new | Where-Object { $_ -match ' task DRY: ' }).Count -eq 1) "brackets: the START and DRY lines are written to the log in the bracket folder ($($new.Count) new lines)"
Assert ($new.Count -ge 1 -and -not ($new -join ' ' -match 'config unreadable')) 'brackets: the settings were read (a log line, and no config unreadable note)'
Assert (Test-Path -LiteralPath $statePath) 'brackets: the dry run leaves govern.state.json in the bracket folder'

# P2: a halt in the bracket folder stops the run (exit 3), says so in the log there, and leaves the hourly marker there
Lp-ClearHalt
Lp-PutStop @{ test = $true } 10
$b = Lp-Count; $r = Lp-Run @('-Mode', 'task'); $new = Lp-New $b
Assert ($r.code -eq 3) "brackets: a halt file in the bracket folder stops the run, exit 3 (exit $($r.code))"
Assert ($r.code -eq 3 -and (Test-Path -LiteralPath $stopPath)) 'brackets: the halt file stays in place after the stopped run'
Assert (@($new | Where-Object { $_ -match 'task SKIP-HALT: govern.stop present since' }).Count -eq 1) "brackets: one SKIP-HALT line is written to the log in the bracket folder ($($new.Count) new lines)"
Assert (Test-Path -LiteralPath $notedE) 'brackets: govern.halt-noted is written in the bracket folder'
Lp-ClearHalt

# P3: an engine-written halt resumes in the bracket folder (storm_resume_minutes), is moved aside there, and the hourly marker is cleared
$engineStopE = @{ at = '2026-01-01 00:00:00 +00:00'; pid = 4242; name = 'fakeproc'; action = 'stop' }
Lp-Cfg $true $noProc @('explorer', 'dwm') @{ skip_above_free_mb = 1; storm_resume_minutes = 5 }   # a resumed run ends at the skip, so nothing is ever trimmed
Set-Content -LiteralPath $notedE -Value 'noted' -Encoding ASCII
Lp-PutStop $engineStopE 10
$b = Lp-Count; $r = Lp-Run @('-Mode', 'task', '-Apply'); $new = Lp-New $b
Assert ($r.code -eq 0 -and -not (Test-Path -LiteralPath $stopPath) -and (Lp-Cleared).Count -eq 1) "brackets: an engine-written halt resumes from a folder with brackets in its path: exit 0, govern.stop moved aside ($((Lp-Cleared).Count) cleared file, exit $($r.code))"
Assert (@($new | Where-Object { $_ -match ' task RESUMED: govern.stop moved to govern\.stop\.cleared_' }).Count -eq 1) 'brackets: the RESUMED line is written to the log in the bracket folder'
Assert (-not (Test-Path -LiteralPath $notedE)) 'brackets: a resume removes the hourly halt marker in the bracket folder'
Lp-ClearHalt

# P4: a skipped run (skip_above_free_mb 1) leaves its state file with the summary stamp, in the bracket folder
Lp-Cfg $true $noProc @('explorer', 'dwm') @{ skip_above_free_mb = 1 }
Remove-Item -LiteralPath $statePath -Force -ErrorAction SilentlyContinue
$b = Lp-Count; $r = Lp-Run @('-Mode', 'task', '-Apply'); $new = Lp-New $b
Assert ($r.code -eq 0 -and @($new | Where-Object { $_ -match ' task SKIP-FREE: ' }).Count -eq 1) "brackets: a run with skip_above_free_mb 1 writes one SKIP-FREE line in the bracket folder (exit $($r.code))"
$stOkE = $false; try { $stOkE = [bool]((Get-Content -Raw -LiteralPath $statePath | ConvertFrom-Json).summary_last) } catch { }
Assert $stOkE 'brackets: the skipped run leaves govern.state.json with summary_last in the bracket folder'

# P5: the exemption file in the bracket folder is found and read (an unreadable one leaves a note; a readable empty one leaves none)
Lp-Cfg $false $noProc @('explorer', 'dwm')
Set-Content -LiteralPath $exPath -Value '{not json' -Encoding ASCII
$b = Lp-Count; $r = Lp-Run @('-Mode', 'task'); $new = Lp-New $b
Assert ($r.code -eq 0 -and (($new -join ' ') -match 'exempt list unreadable')) 'brackets: an unreadable govern.exempt.json in the bracket folder is found and noted'
Set-Content -LiteralPath $exPath -Value '{"items":[]}' -Encoding ASCII
$b = Lp-Count; $r = Lp-Run @('-Mode', 'task'); $new = Lp-New $b
Assert ($r.code -eq 0 -and @($new | Where-Object { $_ -match ' task DRY: ' }).Count -eq 1 -and -not (($new -join ' ') -match 'exempt list unreadable')) 'brackets: a readable govern.exempt.json in the bracket folder raises no note'
Remove-Item -LiteralPath $exPath -Force -ErrorAction SilentlyContinue

# P6: the daily summary (govern_summary.ps1) reads the settings and log and writes its file in the bracket folder
Lp-Cfg $false $noProc @('explorer', 'dwm') @{ summary_hour_interval = 1 }
foreach ($f in (Get-ChildItem -LiteralPath $brDir -Filter 'summary-*.md' -ErrorAction SilentlyContinue)) { Remove-Item -LiteralPath $f.FullName -Force }
Remove-Item -LiteralPath $statePath -Force -ErrorAction SilentlyContinue
$b = Lp-Count; $r = Lp-Run @('-Mode', 'task'); $new = Lp-New $b
$sumFilesE = @(Get-ChildItem -LiteralPath $brDir -Filter 'summary-*.md' -ErrorAction SilentlyContinue)
Assert ($r.code -eq 0 -and $sumFilesE.Count -ge 1 -and @($new | Where-Object { $_ -match ' task summary (final|rolling) .*: wrote ' }).Count -ge 1) "brackets: the summary files are written in the bracket folder ($($sumFilesE.Count) files, exit $($r.code))"

# P7: log_path in a folder with brackets that does not exist yet, settings in a plain folder: the folder is made and the line is written there
$cfgPath = $keepCfgE; $statePath = $keepStateE; $stopPath = $keepStopE
$logPath = Join-Path (Join-Path $tmp 'later [x] logs') 'deeper [y]\govern.log'
Write-Cfg $true $noProc @('explorer', 'dwm')
$r = Lp-Run @('-Mode', 'task')
Assert ($r.code -eq 0 -and (Test-Path -LiteralPath $logPath)) "brackets: log_path in a new folder with brackets is created and written, settings in a plain folder (exit $($r.code))"
$l7 = ''; if (Test-Path -LiteralPath $logPath) { $l7 = (Get-Content -LiteralPath $logPath | Select-Object -Last 1) }
Assert ($l7 -match ' task DRY: ') "brackets: the DRY line is in that log: $l7"

# P8: the install folder itself has brackets in its path, and the settings are the default govern.json beside the engine
$instDir = Join-Path $tmp 'install [3] copy'
[void][IO.Directory]::CreateDirectory($instDir)
foreach ($f in 'govern.ps1', 'govern_summary.ps1') { Copy-Item -LiteralPath (Join-Path (Split-Path -Parent $Engine) $f) -Destination (Join-Path $instDir $f) -Force }
# a look-alike folder beside it (its name matches the brackets read as a pattern) holds a decoy summary script that only leaves a mark
$decoyDir = Join-Path $tmp 'install 3 copy'; [void][IO.Directory]::CreateDirectory($decoyDir)
$decoyMark = Join-Path $decoyDir 'decoy_ran.txt'
Set-Content -LiteralPath (Join-Path $decoyDir 'govern_summary.ps1') -Value ('[IO.File]::WriteAllText("' + $decoyMark + '", "ran")') -Encoding ASCII
$cI = $real.PSObject.Copy(); $cI.enabled = $false; $cI.idle_seconds = 5; $cI.stage = 1; $cI.targets = $noProc; $cI.exclusions = @('explorer', 'dwm')
if ($cI.PSObject.Properties['log_path']) { $cI.log_path = '' }
Add-Member -InputObject $cI -NotePropertyName summary_hour_interval -NotePropertyValue 1 -Force
($cI | ConvertTo-Json -Depth 5) | Set-Content -LiteralPath (Join-Path $instDir 'govern.json') -Encoding UTF8
$outI = $null; $codeI = -1
try { $outI = & powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File (Join-Path $instDir 'govern.ps1') -MutexName 'Local\RamGovern032Test' -Mode task 2>&1; $codeI = $LASTEXITCODE } catch { $outI = $_.Exception.Message }
$logI = Join-Path $instDir 'govern.log'
$linesI = @(); if (Test-Path -LiteralPath $logI) { $linesI = @(Get-Content -LiteralPath $logI) }
Assert ($codeI -eq 0) "brackets: the engine started from a folder with brackets in its path, default settings beside it, exits 0 (exit $codeI)"
Assert (@($linesI | Where-Object { $_ -match ' task DRY: ' }).Count -eq 1) "brackets: install folder: the default log beside the engine holds the DRY line ($($linesI.Count) lines)"
Assert (@($linesI | Where-Object { $_ -match ' task summary (final|rolling) .*: wrote ' }).Count -ge 1 -and @(Get-ChildItem -LiteralPath $instDir -Filter 'summary-*.md').Count -ge 1) 'brackets: install folder: govern_summary.ps1 is started from the bracket folder and writes its file there'

Assert (-not (Test-Path -LiteralPath $decoyMark)) 'brackets: install folder: the summary that ran is the one beside the engine, not the decoy in the look-alike folder beside it'

$cfgPath = $keepCfgE; $logPath = $keepLogE; $stopPath = $keepStopE; $statePath = $keepStateE; $exPath = $keepExE

# P9: pagesin_sentinel_pattern stays a pattern, as in 0.3.1 (the one path setting read with -Path): * matches a file name, and no match
# gives n/a. The figure is read only on APPLY runs, so the engine's own Get-SentinelPagesIn is loaded from its source and called here.
$sentDir = Join-Path $tmp 'sentinel'
[void][IO.Directory]::CreateDirectory($sentDir)
[IO.File]::WriteAllText((Join-Path $sentDir 'cur-a.jsonl'), ('{"t":"09:00:00","pagesIn":5}' + "`n" + '{"t":"09:00:01","pagesIn":123}' + "`n"))
$pTok = $null; $pErr = $null
$sentAst = [System.Management.Automation.Language.Parser]::ParseFile($Engine, [ref]$pTok, [ref]$pErr).Find({ param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $n.Name -eq 'Get-SentinelPagesIn' }, $true)
if (-not $sentAst) { Assert $false 'the engine defines Get-SentinelPagesIn (test and engine have drifted)' }
else {
    . ([scriptblock]::Create($sentAst.Extent.Text))
    $sentinelPattern = Join-Path $sentDir 'cur-*.jsonl'
    $sp = Get-SentinelPagesIn
    Assert ($sp -eq '123/s at 09:00:01') "pagesin_sentinel_pattern with * finds the file and quotes its last line: $sp"
    $sentinelPattern = Join-Path $sentDir 'none-*.jsonl'
    $sp = Get-SentinelPagesIn
    Assert ($sp -eq 'n/a') "pagesin_sentinel_pattern that matches no file gives n/a: $sp"
}

# ---- G: gone and trimmed counts in the log ----
# Nothing here can trim: the engine source is read as text, and the one engine run is a dry run on a target that matches nothing.
$srcDry = [regex]::Match($engineText, '\$skipTxt \+= " exempt \$\(\$skip\.exempt\) recheck \$\(\$skip\.recheck\) gone \$\(\$skip\.gone\)"')
Assert $srcDry.Success 'the skipped-counts builder (DRY, APPLY and SKIPPED lines share it) ends with exempt, recheck and gone, in that order'
Assert ($engineText -match [regex]::Escape("-replace ' recheck \d+ gone \d+', "" recheck `$(`$skip.recheck) gone `$(`$skip.gone)""")) 'the APPLY path rewrites recheck and gone after the per-process check, not recheck alone'
$srcApply = [regex]::Match($engineText, '\$extras = @\(\$regrow, \$skipTxt, "trimmed \$\(\$trimmed\.Count\) of \$nIdle idle", ')
Assert $srcApply.Success 'the APPLY line builder puts trimmed T of N idle right after the skipped counts'
$dryBuilder = [regex]::Match($engineText, '(?s)# ---- dry run ----.*?Write-Log \$line')
Assert ($dryBuilder.Success -and $dryBuilder.Value -match '\$extras -join' -and $dryBuilder.Value -notmatch 'trimmed') 'the DRY line builder uses the shared extras and has no trimmed token (nothing is trimmed on a dry run)'
Assert ($engineText -match '\$skip = @\{[^}]*gone = 0') 'the gone counter is still the one the idle test and the per-process check increment'
# a dry run on a target that matches nothing: the line carries gone with value 0, after recheck, and no trimmed token
Write-Cfg $false @('ramgovern_no_such_process') @('explorer', 'dwm')
[void](Run-Engine @('-Mode', 'task')); $gl = Last-Line
Assert ($gl -match ' task DRY: 0 idle of 0 ' -and $gl -match ' exempt 0 recheck 0 gone 0(;| run )') "a dry run line carries gone 0 after recheck: $($gl.Substring(0, [math]::Min(200, $gl.Length)))"
Assert ($gl -notmatch ' trimmed \d+ of ') 'a dry run line has no trimmed token'
# the real APPLY lines (R2 to R5) carry gone and trimmed T of N idle; the daily summary is run on them after the R cases (case U)

# ---- R: the per-process re-check right before a real trim ----
# Every other case here avoids a trim. These cases make ONE real trim, on ONE throwaway process this test starts: a copy of powershell.exe
# named claude.exe, run with -Mode self -TargetPid <its pid>. Self mode keeps only the candidate whose pid was named, so no other
# claude.exe, Code.exe or Chrome can be reached; the engine is first run dry and with enabled false to show what it selects. The throwaway
# is stopped in a finally block by the pid this test started, after its start time and path are checked. Nothing is ever stopped by name.
# The re-check itself (the front window and the start key, read again per process) only runs at the moment of a trim, so it is driven by
# two kinds of derived copy of the engine, made in the temp folder by exact text replacement (the shipped engine is never edited):
#   pause   a copy that waits just before the trim loop on a marker file; the test acts in that gap (ends the throwaway, or alters the
#           start key the engine recorded) and then lets the engine go on
#   fgseam  a copy whose per-process front-window read returns the throwaway pid (the comparison and the recheck count are tested; the
#           Win32 read itself is not, because the test must not take the front window away from the person using the machine)
# Cases: R0 source order, R1 what is selected (dry, enabled false, a non-claude pid refused), R2 the real trim, R3 start key mismatch,
#        R4 the process ends after selection, R5 the front-window check. R2 to R5 each take about 35 s (the engine watches 30 s after a trim).
# Not covered: a real change of the front window between the late re-read and the trim, and a real pid reuse.
$rcDir = Join-Path $tmp 'rc'
New-Item -ItemType Directory -Force -Path $rcDir | Out-Null
$rcExe = Join-Path $rcDir 'claude.exe'
$rcSrc = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$rcAll = New-Object System.Collections.ArrayList
# the two places the derived copies attach to (LF line ends); each must occur exactly once in the engine, or R0 and R3 to R5 fail
$rcAnchorPause = '    $t0 = Get-Date' + [string][char]10 + '    foreach ($q in $idle) {'
$rcAnchorFg = '[uint32]$fg3 = 0; [void][WsTrim]::GetWindowThreadProcessId([WsTrim]::GetForegroundWindow(), [ref]$fg3)'
function Rc-Start {
    $ready = Join-Path $rcDir ('ready_' + [guid]::NewGuid().ToString('N').Substring(0, 6))
    $cmd = '$b = New-Object byte[] 41943040; for ($i = 0; $i -lt $b.Length; $i += 4096) { $b[$i] = 1 }; [IO.File]::WriteAllText($env:RC_READY, "1"); Start-Sleep -Seconds 600'
    $enc = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($cmd))
    $env:RC_READY = $ready
    $p = Start-Process -FilePath $rcExe -ArgumentList @('-NoProfile', '-NonInteractive', '-EncodedCommand', $enc) -WindowStyle Hidden -PassThru
    [Environment]::SetEnvironmentVariable('RC_READY', $null)
    $t = @{ proc = $p; id = [int]$p.Id; key = $p.StartTime.ToFileTimeUtc(); ready = $false }
    [void]$rcAll.Add($t)
    $dl = (Get-Date).AddSeconds(40)
    while ((Get-Date) -lt $dl -and -not $p.HasExited) { if (Test-Path -LiteralPath $ready) { $t.ready = $true; break }; Start-Sleep -Milliseconds 200 }
    return $t
}
function Rc-Stop($t) {
    # by the pid this test started, and only when the start time and the path still match the process this test started
    if (-not $t) { return }
    try {
        $q = Get-Process -Id $t.id -ErrorAction Stop
        if ($q.StartTime.ToFileTimeUtc() -eq $t.key -and $q.Path -eq $rcExe) { Stop-Process -Id $t.id -Force -ErrorAction Stop }
    } catch { }
    # wait for the exit through the handle this test holds on its own process, so its exe is no longer in use when the temp folder goes
    try { [void]$t.proc.WaitForExit(15000) } catch { }
}
function Rc-Safe($t) {
    # true only for the throwaway this test started: alive, same start time, named claude, running from the copy in the temp folder
    if (-not $t -or -not $t.ready) { return $false }
    try {
        $q = Get-Process -Id $t.id -ErrorAction Stop
        return ($q.StartTime.ToFileTimeUtc() -eq $t.key -and $q.ProcessName -eq 'claude' -and $q.Path -eq $rcExe)
    } catch { return $false }
}
function Rc-Ws($t) { try { return [math]::Round((Get-Process -Id $t.id -ErrorAction Stop).WorkingSet64 / 1MB, 1) } catch { return -1 } }
function Rc-Cfg { Write-Cfg $true @('claude') @('explorer', 'dwm') @{ claude_min_age_minutes = 0 } }
function Rc-Derive([string]$dest, [string]$pauseExtra, [bool]$pause, [bool]$fgSeam) {
    # a copy of the engine with test-only text added; every anchor must occur exactly once, or the copy is not made
    $nl = [string][char]10
    $txt = ([IO.File]::ReadAllText($Engine)).Replace(([string][char]13 + $nl), $nl)
    if ($pause) {
        $anchor = $rcAnchorPause
        if ($txt.IndexOf($anchor) -lt 0 -or $txt.IndexOf($anchor) -ne $txt.LastIndexOf($anchor)) { return $false }
        $ins = '    [IO.File]::WriteAllText($env:RC_MARK, "paused")' + $nl +
            '    $rcDeadline = (Get-Date).AddSeconds(90)' + $nl +
            '    while (-not (Test-Path -LiteralPath $env:RC_GO) -and (Get-Date) -lt $rcDeadline) { Start-Sleep -Milliseconds 100 }' + $nl
        if ($pauseExtra) { $ins += '    ' + $pauseExtra + $nl }
        $txt = $txt.Replace($anchor, $ins + $anchor)
    }
    if ($fgSeam) {
        $a2 = $rcAnchorFg
        if ($txt.IndexOf($a2) -lt 0 -or $txt.IndexOf($a2) -ne $txt.LastIndexOf($a2)) { return $false }
        $txt = $txt.Replace($a2, '[uint32]$fg3 = [uint32]$TargetPid')
    }
    [IO.File]::WriteAllText($dest, $txt, [Text.Encoding]::ASCII)
    return $true
}
function Rc-RunAt([string]$eng, [int]$tpid) {
    $ErrorActionPreference = 'Continue'   # local to this function, as in Run-Engine
    $out = & powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $eng -Config $cfgPath -MutexName 'Local\RamGovern032Test' -Mode self -TargetPid $tpid -Apply 2>&1
    return @{ code = $LASTEXITCODE; out = ($out -join "`n") }
}
function Rc-RunPaused([string]$eng, [int]$tpid, [scriptblock]$whilePaused) {
    $mark = Join-Path $rcDir 'mark'; $go = Join-Path $rcDir 'go'; $outF = Join-Path $rcDir 'eng.out'
    Remove-Item -LiteralPath $mark, $go, $outF -Force -ErrorAction SilentlyContinue
    $env:RC_MARK = $mark; $env:RC_GO = $go
    $argStr = '-NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + $eng + '" -Config "' + $cfgPath + '" -MutexName Local\RamGovern032Test -Mode self -TargetPid ' + $tpid + ' -Apply'
    $p = Start-Process -FilePath 'powershell.exe' -ArgumentList $argStr -WindowStyle Hidden -PassThru -RedirectStandardOutput $outF
    $null = $p.Handle
    [Environment]::SetEnvironmentVariable('RC_MARK', $null); [Environment]::SetEnvironmentVariable('RC_GO', $null)
    $reached = $false
    $dl = (Get-Date).AddSeconds(60)
    while ((Get-Date) -lt $dl -and -not $p.HasExited) { if (Test-Path -LiteralPath $mark) { $reached = $true; break }; Start-Sleep -Milliseconds 100 }
    if ($reached) { & $whilePaused }
    [IO.File]::WriteAllText($go, 'go')
    if (-not $p.WaitForExit(120000)) { try { $p.Kill() } catch { } }   # the engine run this test started
    $code = -1; try { $code = $p.ExitCode } catch { }
    return @{ reached = $reached; code = $code }
}

try {
    $rcReady = $false
    try { Copy-Item -LiteralPath $rcSrc -Destination $rcExe -Force; $rcReady = (Test-Path -LiteralPath $rcExe) } catch { $rcReady = $false }

    # R0 source order: in the trim loop the per-process front-window read, then the start-key check, then the one Trim call
    $rcNTrim = ([regex]::Matches($engineText, [regex]::Escape('[WsTrim]::Trim('))).Count
    $rcIFg = $engineText.IndexOf('[uint32]$fg3 = 0;')
    $rcIFgCmp = $engineText.IndexOf('[uint32]$q.Id -eq $fg3')
    $rcIChk = $engineText.IndexOf('$chk = Get-Process -Id $q.Id')
    $rcIGone = $engineText.IndexOf('(Get-StartKey $chk) -ne $cpuA[$q.Id].start')
    $rcITrim = $engineText.IndexOf('[WsTrim]::Trim($q.Id)')
    Assert ($rcNTrim -eq 1 -and $rcITrim -gt 0) 'R0: the engine has exactly one trim call'
    Assert ($rcIFg -gt 0 -and $rcIFgCmp -gt $rcIFg -and $rcIChk -gt $rcIFgCmp -and $rcIGone -gt $rcIChk -and $rcITrim -gt $rcIGone) 'R0: the front-window read, its comparison and the start-key check all come before the trim call'
    $rcLF = $engineText.Replace(([string][char]13 + [string][char]10), [string][char]10)
    foreach ($an in @($rcAnchorPause, $rcAnchorFg)) {
        Assert ($rcLF.IndexOf($an) -ge 0 -and $rcLF.IndexOf($an) -eq $rcLF.LastIndexOf($an)) "R0: the engine has the derived-copy anchor exactly once: $($an.Replace([string][char]10, ' | ').Trim())"
    }

    if (-not $rcReady) { Skip-Case 'could not copy powershell.exe for the throwaway; the real-trim cases R1 to R5 are not run' }
    else {
        # R1 what the engine selects, with nothing trimmed: a dry run, and enabled false with -Apply, both on the throwaway
        $t = Rc-Start
        if (-not (Rc-Safe $t)) { Skip-Case 'the throwaway claude.exe did not start or is not identifiable; cases R1 and R2 are not run' }
        else {
            $w0 = Rc-Ws $t
            Rc-Cfg
            $r = Run-Engine @('-Mode', 'self', '-TargetPid', "$($t.id)"); $ll = Last-Line
            Assert ($r.code -eq 0 -and $ll -match 'self DRY: 1 idle of \d+ claude' -and $ll -notmatch 'ERROR') "R1: a dry self run on the throwaway selects exactly it: 1 idle (exit $($r.code))"
            Write-Cfg $false @('claude') @('explorer', 'dwm') @{ claude_min_age_minutes = 0 }
            $r = Run-Engine @('-Mode', 'self', '-TargetPid', "$($t.id)", '-Apply'); $ll = Last-Line
            Assert ($r.code -eq 0 -and $ll -match 'self DRY: 1 idle of' -and $ll -match 'enabled false') "R1: -Apply with enabled false stays a dry run (exit $($r.code))"
            Rc-Cfg
            $r = Run-Engine @('-Mode', 'self', '-TargetPid', "$PID", '-Apply'); $ll = Last-Line
            Assert ($r.code -eq 6 -and $ll -match 'self REFUSED' -and $ll -match 'not a running process named claude') "R1: self mode refuses a pid that is not a claude.exe, so the run can reach nothing else (exit $($r.code))"
            Assert ((Rc-Ws $t) -ge ($w0 * 0.8)) "R1: the throwaway was not trimmed by the dry runs ($w0 MB, now $(Rc-Ws $t) MB)"

            # R2 a real trim of the throwaway succeeds
            Clear-Halt
            $w1 = Rc-Ws $t
            $r = Run-Engine @('-Mode', 'self', '-TargetPid', "$($t.id)", '-Apply'); $ll = Last-Line
            $w2 = Rc-Ws $t
            Assert ($r.code -eq 0 -and $ll -match 'self APPLY: 1 idle of \d+ claude' -and $ll -match 'cpu-within-30s \d+ of 1;' -and $ll -match 'failed 0;' -and $ll.Contains(' recheck 0 gone 0; trimmed 1 of 1 idle;') -and $ll -notmatch 'ERROR') "R2: a real self trim of the throwaway ends as trimmed 1 of 1 idle, failed 0, recheck 0 gone 0 (exit $($r.code)): $ll"
            $mm = [regex]::Match($ll, 'resident (\d+) -> (\d+) \(2s\)')
            Assert ($mm.Success -and [int]$mm.Groups[2].Value -lt [int]$mm.Groups[1].Value) "R2: the engine line shows the resident size falling ($($mm.Groups[1].Value) -> $($mm.Groups[2].Value) MB)"
            $mi = [regex]::Match($ll, '; idle-set resident (\d+) MB;')
            Assert ($mm.Success -and [int]$mm.Groups[1].Value -ge 15 -and $mi.Success -and [int]$mi.Groups[1].Value -ge 15) "R2 (0.3.3): the before figure is the trimmed throwaway's size, at least 15 MB, and the idle set has its own token ($($mm.Groups[1].Value) MB, idle-set $($mi.Groups[1].Value) MB)"
            Assert ($w2 -ge 0 -and ($w1 - $w2) -ge 15) "R2: the throwaway working set fell by at least 15 MB, measured outside the engine ($w1 -> $w2 MB)"
            Assert (Rc-Safe $t) 'R2: the throwaway is still running after the trim (a trim pages out, it does not stop anything)'
        }
        Rc-Stop $t

        # R3 the start-key check drops a process whose recorded start key no longer matches: the throwaway is ALIVE and is not trimmed
        $t = Rc-Start
        $ePause = Join-Path $rcDir 'govern_pause_key.ps1'
        if (-not (Rc-Safe $t)) { Skip-Case 'the throwaway claude.exe did not start; case R3 not run' }
        elseif (-not (Rc-Derive $ePause '$cpuA[$TargetPid].start = [int64]$cpuA[$TargetPid].start + 1' $true $false)) { Assert $false 'R3: the engine text must have the trim-loop anchor exactly once (test and engine have drifted)' }
        else {
            Rc-Cfg; Clear-Halt
            $w1 = Rc-Ws $t; $n0 = Line-Count
            $rp = Rc-RunPaused $ePause $t.id { }
            $ll = Last-Line; $w2 = Rc-Ws $t
            Assert ($rp.reached -and $rp.code -eq 0 -and (Line-Count) -eq ($n0 + 1) -and $ll -match 'self APPLY: 1 idle of' -and $ll -match 'cpu-within-30s 0 of 0;' -and $ll -match 'failed 0;' -and $ll.Contains(' recheck 0 gone 1; trimmed 0 of 1 idle;') -and $ll -notmatch 'ERROR') "R3: a start key that no longer matches drops the process before the trim and counts it as gone: gone 1, trimmed 0 of 1 idle, failed 0 (exit $($rp.code)): $ll"
            Assert ((Rc-Safe $t) -and $w2 -ge ($w1 * 0.8)) "R3: the live throwaway was left alone ($w1 -> $w2 MB)"
            Assert ($ll.Contains('; resident 0 -> 0 (2s) -> 0 (30s) MB;') -and $ll -match '; idle-set resident [1-9]\d* MB;') "R3 (0.3.3): nothing was trimmed, so the line reports no memory released (resident 0 -> 0 -> 0) and the idle set's size is on its own token: $ll"
        }
        Rc-Stop $t

        # R4 the throwaway ends between the selection and the trim: the re-check drops it, so no trim is tried on a pid that is gone
        $t = Rc-Start
        if (-not (Rc-Safe $t)) { Skip-Case 'the throwaway claude.exe did not start; case R4 not run' }
        elseif (-not (Rc-Derive $ePause '' $true $false)) { Assert $false 'R4: the engine text must have the trim-loop anchor exactly once (test and engine have drifted)' }
        else {
            Rc-Cfg; Clear-Halt
            $n0 = Line-Count
            $rp = Rc-RunPaused $ePause $t.id { Rc-Stop $t; [void]$t.proc.WaitForExit(15000) }
            $ll = Last-Line
            Assert ($rp.reached -and $rp.code -eq 0 -and (Line-Count) -eq ($n0 + 1) -and $ll -match 'self APPLY: 1 idle of' -and $ll -match 'cpu-within-30s 0 of 0;' -and $ll -match 'failed 0;' -and $ll.Contains(' recheck 0 gone 1; trimmed 0 of 1 idle;') -and $ll -notmatch 'ERROR') "R4: a process that ended after selection is dropped before the trim and counted as gone: gone 1, trimmed 0 of 1 idle, failed 0 (exit $($rp.code)): $ll"
            Assert ($ll.Contains('; resident 0 -> 0 (2s) -> 0 (30s) MB;') -and $ll -match '; idle-set resident [1-9]\d* MB;') "R4 (0.3.3): nothing was trimmed, so the line reports no memory released (resident 0 -> 0 -> 0) and the idle set's size is on its own token: $ll"
        }
        Rc-Stop $t

        # R5 the per-process front-window check drops the pid and counts it as recheck (the read is faked in the derived copy)
        $t = Rc-Start
        $eFg = Join-Path $rcDir 'govern_fgseam.ps1'
        if (-not (Rc-Safe $t)) { Skip-Case 'the throwaway claude.exe did not start; case R5 not run' }
        elseif (-not (Rc-Derive $eFg '' $false $true)) { Assert $false 'R5: the engine text must have the per-process front-window read exactly once (test and engine have drifted)' }
        else {
            Rc-Cfg; Clear-Halt
            $w1 = Rc-Ws $t
            $r = Rc-RunAt $eFg $t.id; $ll = Last-Line
            $w2 = Rc-Ws $t
            Assert ($r.code -eq 0 -and $ll -match 'self APPLY: 1 idle of' -and $ll.Contains(' recheck 1 gone 0; trimmed 0 of 1 idle;') -and $ll -match 'cpu-within-30s 0 of 0;' -and $ll -match 'failed 0;' -and $ll -notmatch 'ERROR') "R5: a pid that is in front at the moment of its trim is dropped and counted: recheck 1 gone 0, trimmed 0 of 1 idle (exit $($r.code)): $ll"
            Assert ((Rc-Safe $t) -and $w2 -ge ($w1 * 0.8)) "R5: the throwaway was left alone ($w1 -> $w2 MB)"
            Assert ($ll.Contains('; resident 0 -> 0 (2s) -> 0 (30s) MB;') -and $ll -match '; idle-set resident [1-9]\d* MB;') "R5 (0.3.3): nothing was trimmed, so the line reports no memory released (resident 0 -> 0 -> 0) and the idle set's size is on its own token: $ll"
        }
        Rc-Stop $t

        # R6 the gone count at the idle test: a seat dry run (no -Apply, enabled false) on the throwaway, which this test ends during the
        # engine's 20 s idle wait; the line must say gone 1, not recheck 1
        $t = Rc-Start
        if (-not (Rc-Safe $t)) { Skip-Case 'the throwaway claude.exe did not start; case R6 not run' }
        else {
            Write-Cfg $false @('claude') @('explorer', 'dwm') @{ claude_min_age_minutes = 0; idle_seconds = 20 }; Clear-Halt
            $n0 = Line-Count
            $outF6 = Join-Path $rcDir 'r6.out'
            $argStr6 = '-NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + $Engine + '" -Config "' + $cfgPath + '" -MutexName Local\RamGovern032Test -Mode seat -TargetPid ' + $t.id
            $p6 = Start-Process -FilePath 'powershell.exe' -ArgumentList $argStr6 -WindowStyle Hidden -PassThru -RedirectStandardOutput $outF6
            $null = $p6.Handle
            Start-Sleep -Seconds 8
            Rc-Stop $t   # the throwaway this test started, ended during the idle wait
            if (-not $p6.WaitForExit(120000)) { try { $p6.Kill() } catch { } }   # the engine run this test started
            $code6 = -1; try { $code6 = $p6.ExitCode } catch { }
            $ll = Last-Line
            Assert ($code6 -eq 7 -and (Line-Count) -eq ($n0 + 1) -and $ll -match ' seat SKIPPED: pid ' -and $ll.Contains(' recheck 0 gone 1)')) "R6: a process that ends during the idle wait is counted as gone, not recheck (exit $code6): $ll"
        }
        Rc-Stop $t
    }
} finally {
    foreach ($tt in $rcAll) { Rc-Stop $tt }
    foreach ($ev in @('RC_READY', 'RC_MARK', 'RC_GO')) { [Environment]::SetEnvironmentVariable($ev, $null) }
}

# ---- U: the daily summary reads the real lines this test wrote ----
# govern_summary.ps1 (read-only on everything but its own summary file) is run on this test's own log, which now holds the real DRY lines
# of the S, G and R cases and, when the throwaway ran, the real APPLY lines of R2 to R5 with their gone and trimmed T of N idle tokens.
# Its trimmed count comes from 'cpu-within-30s C of T'; the test's figure comes from the 'trimmed T of N idle' tokens, so the two readings
# meet only if the reader still reads the lines right. The dashboard reader (scripts/build_dashboard.py) is not run here: it has no mode
# that reads a log without building its whole page, which needs the stagecraft skill; tests/test_dashboard.py tests its log reader.
$sumLines = @(); if (Test-Path -LiteralPath $logPath) { $sumLines = @(Get-Content -LiteralPath $logPath) }
$sumApply = @($sumLines | Where-Object { $_ -match ' (task|self|seat) APPLY: ' })
$sumDate = (Get-Date).ToString('yyyy-MM-dd'); if ($sumApply.Count -gt 0) { $sumDate = $sumApply[-1].Substring(0, 10) }
$dayLines = @($sumLines | Where-Object { $_.StartsWith($sumDate) })
$expApply = @($dayLines | Where-Object { $_ -match ' stage\d (task|self|seat) APPLY: ' }).Count
$expDry = @($dayLines | Where-Object { $_ -match ' stage\d (task|self|seat) DRY: ' }).Count
$expTrim = 0; foreach ($l in $dayLines) { $m = [regex]::Match($l, ' APPLY: .*; trimmed (\d+) of \d+ idle;'); if ($m.Success) { $expTrim += [int]$m.Groups[1].Value } }
# 0.3.3: memory released at 2 s, from the runs that trimmed something only; a run that trimmed nothing must add nothing
$expRel = 0; foreach ($l in $dayLines) {
    $m = [regex]::Match($l, ' APPLY: .*?resident (\d+) -> (\d+) \(2s\).*; trimmed (\d+) of \d+ idle;')
    if ($m.Success -and [int]$m.Groups[3].Value -gt 0) { $expRel += [int]$m.Groups[1].Value - [int]$m.Groups[2].Value }
}
$sumOut = Join-Path $tmp 'summary_out'; [void][IO.Directory]::CreateDirectory($sumOut)
$sumCfg = Join-Path $tmp 'summary_settings.json'
(@{ log_path = $logPath } | ConvertTo-Json) | Set-Content -LiteralPath $sumCfg -Encoding UTF8
function Run-Summary {
    $ErrorActionPreference = 'Continue'   # local to this function, as in Run-Engine
    $out = & powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File (Join-Path (Split-Path -Parent $PSScriptRoot) 'govern_summary.ps1') -Config $sumCfg -Date $sumDate -OutDir $sumOut 2>&1
    return @{ code = $LASTEXITCODE; out = ($out -join "`n") }
}
$sr = Run-Summary
$sumFile = Join-Path $sumOut ('summary-' + $sumDate.Replace('-', '') + '.md')
$sumMd = ''; if (Test-Path -LiteralPath $sumFile) { $sumMd = Get-Content -Raw -LiteralPath $sumFile }
Assert ($sr.code -eq 0 -and $sumMd.Length -gt 0) "U: govern_summary.ps1 reads this test's log and writes its summary (exit $($sr.code))"
Assert ($sumMd.Contains("| Runs with a trim (task / self / seat) | $expApply (") -and $sumMd.Contains("| Dry runs | $expDry |")) "U: the summary counts the $expApply APPLY and $expDry DRY lines the test wrote on $sumDate"
Assert ($sumMd.Contains("| Processes trimmed, all runs | $expTrim |")) "U: the summary's trimmed count equals the sum of the APPLY lines' trimmed T of N idle tokens ($expTrim)"
$relM = [regex]::Match($sumMd, '\| Resident released at 2 s, summed over runs \| (-?\d+) MB \|')
Assert ($relM.Success -and [int]$relM.Groups[1].Value -eq $expRel) "U (0.3.3): the summary's memory released at 2 s comes only from runs that trimmed something ($expRel MB expected, summary says $($relM.Groups[1].Value) MB)"

} catch {
    Write-Output "FAIL  the test stopped on an unexpected error: $($_.Exception.Message) (line $($_.InvocationInfo.ScriptLineNumber))"
    $fails++
} finally {
    foreach ($ev in @('RC_READY', 'RC_MARK', 'RC_GO')) { [Environment]::SetEnvironmentVariable($ev, $null) }
    # the temp folder goes last; a file still in use is retried for up to 10 s, and a folder left behind is named, never an error
    $rmOk = $false
    for ($i = 0; $i -lt 20 -and -not $rmOk; $i++) {
        try { Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction Stop; $rmOk = $true }
        catch { if (-not (Test-Path -LiteralPath $tmp)) { $rmOk = $true } else { Start-Sleep -Milliseconds 500 } }
    }
    if (-not $rmOk) { Write-Output "NOTE  could not remove the temp folder $tmp; remove it by hand" }
}
Write-Output "engine_032_test: $passes passed, $fails failed, $skips skipped"
if ($fails -gt 0) { exit 1 } elseif ($skips -gt 0) { exit 2 } else { Write-Output 'engine_032_test: ALL PASSED'; exit 0 }
