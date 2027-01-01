# brake_scratch_test.ps1  hand-run test of scripts\brake.ps1 against throwaway programs (0.2.3).
# Run it from a normal PowerShell window; it takes two to five minutes on a busy machine. It starts a few ping.exe and cmd.exe
# processes of its own, slows and releases only those (its targets match a mark that only their own command lines carry), and stops them at the end. Its
# settings, log and state live in a temp folder. It never touches a real program or the real brake.json.
# Cases:
#   1  invalid targets (a bad regex, a wildcard name, a name ending in .exe) are refused and named in the CONFIG line, a protected
#      name is refused as protected, and the one good target is braked
#   2  the brake writes brake.state.json while it slows a program
#   3  a brake that is stopped while a program is slowed leaves it slowed; the next start puts it back (RELEASE (start ...))
#   4  helpers are braked when named and not protected; a protected helper (conhost.exe) is left alone
#   7  an unreadable brake.state.json is moved aside under a dated name, the log says so, and a fresh empty one is written
#   6  the daily prune removes this tool's own dated files older than retain_days (default 14) and nothing else
#   5  brake.ps1 -Release puts back every program the state file records (two programs here), matched by id and start time
#   last  nothing the test started is still running at the end, read from the process table (0.3.2)
# Exit code 0 = all passed, 1 = a failure.
$ErrorActionPreference = 'Stop'
$brake = Join-Path $PSScriptRoot '..\scripts\brake.ps1'
if (-not (Test-Path -LiteralPath $brake)) { throw "brake.ps1 not found at $brake" }
$brake = (Resolve-Path -LiteralPath $brake).Path
$tmp = Join-Path $env:TEMP ('brake_test_' + [guid]::NewGuid().ToString('N').Substring(0, 8))
New-Item -ItemType Directory -Path $tmp | Out-Null
$fails = 0
function Assert($ok, $msg) { if ($ok) { Write-Output "PASS  $msg" } else { $script:fails++; Write-Output "FAIL  $msg" } }
function Set-Cfg($targets) {
    (@{ interval_sec = 5; threads = 2; active_window_sec = 100000; targets = $targets } | ConvertTo-Json -Depth 6) | Set-Content -Path (Join-Path $tmp 'brake.json') -Encoding ASCII
}
function Start-Brake([string[]]$more = @()) {
    $a = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$brake`"", '-Config', (Join-Path $tmp 'brake.json'), '-Log', (Join-Path $tmp 'govern.log')) + $more
    Start-Process powershell -ArgumentList $a -PassThru -WindowStyle Hidden
}
function Wait-Line([string]$rx, [int]$sec) {
    $end = (Get-Date).AddSeconds($sec); $log = Join-Path $tmp 'govern.log'
    while ((Get-Date) -lt $end) { if ((Test-Path $log) -and (Select-String -Path $log -Pattern $rx -Quiet)) { return $true }; Start-Sleep 2 }
    return $false
}
function Aff($id) { $p = Get-Process -Id $id -ErrorAction SilentlyContinue; if ($p) { return [int64]$p.ProcessorAffinity }; return -1 }
$started = @(); $brakes = @(); $kids = @(); $t0 = (Get-Date).AddSeconds(-1)
try {
    $n = [Environment]::ProcessorCount
    $all = if ($n -ge 64) { [int64]-1 } else { ([int64]1 -shl $n) - 1 }
    # ---- cases 1 to 3: one throwaway ping ----
    # 0.3.2: an address no other program pings, so the target below matches this ping only
    $ping = Start-Process ping.exe -ArgumentList '-t', '127.57.43.21' -PassThru -WindowStyle Hidden; $started += $ping
    Set-Cfg @(
        @{ name = 'PING'; match = '127\.57\.43\.21'; enabled = $true },
        @{ name = 'broken'; match = '[unclosed'; enabled = $true },
        @{ name = 'chro*'; enabled = $true },
        @{ name = 'notepad.exe'; enabled = $true },
        @{ name = 'explorer'; enabled = $true })
    $before = Aff $ping.Id
    $b1 = Start-Brake; $brakes += $b1
    Assert (Wait-Line 'brake BRAKE: PING' 480) 'case 1: the good target is braked'
    $cfgLine = (Select-String -Path (Join-Path $tmp 'govern.log') -Pattern 'CONFIG loaded' | Select-Object -First 1).Line
    Assert ($cfgLine -match 'refused as protected \[explorer\]') 'case 1: explorer is refused as protected'
    Assert ($cfgLine -match 'broken: match is not a valid regular expression') 'case 1: a bad regex is refused and named'
    Assert ($cfgLine -match 'chro\*: a program name has no wildcards') 'case 1: a wildcard name is refused and named'
    Assert ($cfgLine -match 'notepad.exe: write the name without .exe') 'case 1: a name ending in .exe is refused and named'
    Assert ((Aff $ping.Id) -ne $before) 'case 1: the ping now runs on fewer processors'
    Assert ((Get-Content (Join-Path $tmp 'brake.state.json') -Raw) -match [string]$ping.Id) 'case 2: brake.state.json names the slowed program'
    Stop-Process -Id $b1.Id -Force; Start-Sleep 2
    Assert ((Aff $ping.Id) -ne $before) 'case 3: a stopped brake leaves the program slowed'
    Set-Cfg @()
    $today = (Get-Date).ToString('yyyyMMdd')
    foreach ($f in 'procmem-20200101.jsonl', 'samples-20200101.jsonl', 'summary-20200101.md', 'notes-20200101.txt', 'brake.state.json.unreadable_20200101_000000_000', "procmem-$today.jsonl") { Set-Content -Path (Join-Path $tmp $f) -Value 'x' -Encoding ASCII }
    $b2 = Start-Brake; $brakes += $b2
    Assert (Wait-Line 'RELEASE \(start' 240) 'case 3: the next start logs a RELEASE (start ...) line'
    Assert ((Aff $ping.Id) -eq $before) 'case 3: and the program has the processors it had before'
    Assert (Wait-Line 'PRUNE: removed 4 file' 120) 'case 6: the daily prune removes the four old dated files (procmem, samples, summary, a moved-aside state copy)'
    Assert ((-not (Test-Path (Join-Path $tmp 'procmem-20200101.jsonl'))) -and (-not (Test-Path (Join-Path $tmp 'summary-20200101.md'))) -and (-not (Test-Path (Join-Path $tmp 'brake.state.json.unreadable_20200101_000000_000')))) 'case 6: the old files are gone'
    Assert ((Test-Path (Join-Path $tmp 'notes-20200101.txt')) -and (Test-Path (Join-Path $tmp "procmem-$today.jsonl")) -and (Test-Path (Join-Path $tmp 'govern.log'))) 'case 6: a file of another name, the file dated today and govern.log are kept'
    Stop-Process -Id $b2.Id -Force
    # ---- case 7: an unreadable state file is moved aside, named in the log, and a fresh one is written ----
    Set-Content -Path (Join-Path $tmp 'brake.state.json') -Value 'this is not json {' -Encoding ASCII
    $b2b = Start-Brake; $brakes += $b2b
    Assert (Wait-Line 'ERROR reading brake.state.json: .*kept as brake.state.json.unreadable_' 240) 'case 7: an unreadable state file is named in the log and kept under a dated name'
    Assert (@(Get-ChildItem -Path $tmp -Filter 'brake.state.json.unreadable_*').Count -eq 1) 'case 7: the unreadable file is moved aside, not overwritten'
    Assert ((Get-Content (Join-Path $tmp 'brake.state.json') -Raw).Trim() -eq '[]') 'case 7: a fresh, empty state file is written'
    Stop-Process -Id $b2b.Id -Force
    # ---- cases 4 and 5: a cmd with two children ----
    Remove-Item (Join-Path $tmp 'govern.log') -Force
    $cmd = Start-Process cmd.exe -ArgumentList '/c', 'title BRAKETESTMARK & ping -t 127.0.0.1' -PassThru -WindowStyle Hidden; $started += $cmd
    Start-Sleep 3
    $kids = @(Get-CimInstance Win32_Process -Filter "ParentProcessId=$($cmd.Id)" | ForEach-Object { Get-Process -Id $_.ProcessId -ErrorAction SilentlyContinue })
    $kidPing = $kids | Where-Object { $_.Name -eq 'PING' } | Select-Object -First 1
    $kidHost = $kids | Where-Object { $_.Name -eq 'conhost' } | Select-Object -First 1
    Set-Cfg @(@{ name = 'cmd'; match = 'BRAKETESTMARK'; helpers = @('ping.exe', 'conhost.exe'); enabled = $true })
    $b3 = Start-Brake; $brakes += $b3
    Assert (Wait-Line 'brake BRAKE: cmd' 240) 'case 4: the target is braked'
    Start-Sleep 3
    if ($kidPing) { Assert ((Aff $kidPing.Id) -ne $all) 'case 4: the named helper (ping.exe) is braked' }
    if ($kidHost) { Assert ((Aff $kidHost.Id) -eq $all) 'case 4: the protected helper (conhost.exe) is left alone' }
    Stop-Process -Id $b3.Id -Force; Start-Sleep 2
    [void](Start-Process powershell -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$brake`"", '-Config', (Join-Path $tmp 'brake.json'), '-Log', (Join-Path $tmp 'govern.log'), '-Release') -PassThru -WindowStyle Hidden -Wait -RedirectStandardOutput (Join-Path $tmp 'rel.txt'))
    $out = (Get-Content (Join-Path $tmp 'rel.txt') -Raw).Trim()
    $want = 1 + $(if ($kidPing) { 1 } else { 0 })
    Assert ($out -match "released $want program") "case 5: -Release says it put back $want program(s) (got: $out)"
    Assert ((Aff $cmd.Id) -eq $all) 'case 5: the cmd has all its processors again'
    if ($kidPing) { Assert ((Aff $kidPing.Id) -eq $all) 'case 5: the helper has all its processors again' }
} finally {
    foreach ($x in $started + $brakes + @($kids)) { if ($x) { Get-Process -Id $x.Id -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue } }
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
}
# Last check: from the process table, not from the lists above, find every process this test started that is still running.
# Its own processes are those started after the test began whose command line carries one of its marks, the cmd's children,
# and any child of those. Each one found is a failure; it is named, then stopped by its id.
$marks = @('127.57.43.21', 'BRAKETESTMARK', (Split-Path -Leaf $tmp))
function Test-Mark([string]$c) { foreach ($m in $marks) { if ($c.Contains($m)) { return $true } }; return $false }
$left = @()
for ($i = 0; $i -lt 10; $i++) {
    $recent = @(Get-CimInstance Win32_Process | Where-Object { $_.CreationDate -ge $t0 })
    $ids = @($recent | Where-Object { Test-Mark "$($_.CommandLine)" } | ForEach-Object { [int]$_.ProcessId }) + @($kids | Where-Object { $_ } | ForEach-Object { [int]$_.Id })
    $left = @($recent | Where-Object { ($ids -contains [int]$_.ProcessId) -or ($ids -contains [int]$_.ParentProcessId) })
    if ($left.Count -eq 0) { break }
    Start-Sleep 1
}
foreach ($p in $left) {
    $fails++
    Write-Output ('FAIL  still running after the test: pid ' + $p.ProcessId + ' ' + $p.Name + ' started ' + $p.CreationDate.ToString('HH:mm:ss') + ': ' + $p.CommandLine)
    Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
}
if ($left.Count -eq 0) { Write-Output 'PASS  nothing this test started is still running (read from the process table)' }
Write-Output ('brake_scratch_test: ' + $(if ($fails -eq 0) { 'ALL PASSED' } else { "$fails FAILED" }))
exit $(if ($fails -eq 0) { 0 } else { 1 })
