<#
.SYNOPSIS
  Update BOTH halves of Atlas in one command: the backend on your PC and the
  desktop app.

.DESCRIPTION
  Updating Atlas used to be two jobs in two windows, done in a particular
  order: run scripts\apply-patches.ps1 to patch the backend, then rebuild and
  reinstall the desktop app (docs\INSTALL.md, "Updating everything"). Doing
  them apart is not just more steps - it is the order that matters. The desktop
  app is a client of the backend: it asks the backend what it can do, and tells
  you to run apply-patches.ps1 when the backend is older than the app. So an
  app updated alone is an app that spends its time saying "your PC's Atlas
  cannot do that yet", and a backend patched alone waits for an app that knows
  about the new features.

  This script is that whole sequence, in the one order that works:

    1. Work out which folder is the backend (a saved setting, or -BackendPath).
    2. Get the newest code, without touching anything if it cannot.
    3. Close Atlas (the desktop app, and any Atlas you started in PowerShell).
       A running Atlas holds the files the patches change, and the desktop app
       restarts a backend it supervises, so this has to happen first.
    4. Patch the backend - by running scripts\apply-patches.ps1, unchanged. That
       script still rehearses every patch on a throwaway copy, backs everything
       up, and refuses to leave you half-applied. This script adds no patching
       of its own.
       A deploy-managed backend (one carrying DEPLOY-MANIFEST beside VERSION) is
       handed to tools\update_backend.py instead. That tool verifies the
       published release's signed source record (atlas-source-v1, the release's
       version and full commit, against the pinned minisign key - the same key
       and signed text the desktop app and the phone check) before it checks
       out or runs anything from the release's commit. A manifest whose commit
       or version was changed without re-signing, or whose signature is
       missing, malformed or made with another key, is refused: nothing is
       deployed in its place, and this script never adds a --ref override.
    5. Update the desktop app. The published installer is tried first (it is
       seconds), and its minisign signature is checked against the app's own
       update key before it is run; building here is the fallback (it needs the
       build tools and takes minutes). Which one is used, and why, is printed.
    6. Start Atlas again, and run the live check (backend\selftest.py
       --preflight).

  EVERY STEP IS CHECKED BEFORE IT CHANGES ANYTHING. If the backend folder is
  wrong, or Atlas is still running and you did not say -Force, this ends with
  "NOT DONE - nothing was changed", truthfully: nothing has been touched yet.

  Run it again any time. It works out what is already done and does the rest.

  What this script does NOT do: it never approves anything for you, it never
  installs an update on its own (you ran it - that is the decision), and it
  never prints a token or a key. A downloaded desktop installer is verified
  against the app's own minisign public key BEFORE it is run; if it cannot be
  verified, nothing is installed and the app is built from this folder instead.
  The backend half's release commit is verified against the same key's signed
  source record before it is used (see step 4). A developer's own
  tools\update_backend.py --ref <commit> run is the documented separate path.
  The app's own Settings -> Updates button remains the other signed route; see
  the note in docs\INSTALL.md.

.PARAMETER BackendPath
  The folder holding jarvis_hud.py. Left out, it uses the JARVIS_BACKEND
  setting that scripts\install-backend.ps1 saved; if that is not set either,
  the script says how to set it and changes nothing.

.PARAMETER Print
  Work everything out, print exactly what it would do, and change nothing. Use
  it to see the plan before letting it run.

.PARAMETER FromSource
  Build the desktop app from this folder instead of downloading the published
  installer. Use it when you are working on the app itself, or when you would
  rather not run a downloaded installer.

.PARAMETER SkipDesktop
  Update only the backend. The desktop app is left exactly as it is.

.PARAMETER SkipPatches
  Update only the desktop app (and the check): do not run
  apply-patches.ps1 at all. This exists for scripts\setup-jarvis.ps1, which
  patches the backend itself as one of its own steps and then calls this
  script for the desktop half - without this, the patcher would run twice on a
  first install, rehearsing all 121 patches a second time for no reason.

.PARAMETER SkipTests
  Passed straight to apply-patches.ps1: apply the patches without running the
  test suites afterwards. The update is then applied but NOT proven.

.PARAMETER NoCheck
  Do not run the live check at the end.

.PARAMETER Force
  Close a running Atlas rather than asking you to. This stops the backend
  process, so anything Atlas was doing at that moment is cut off.

.EXAMPLE
  From the folder this repository was unzipped or cloned into. One line:

  powershell -ExecutionPolicy Bypass -File .\scripts\update-jarvis.ps1

  See what it would do first, changing nothing:

  powershell -ExecutionPolicy Bypass -File .\scripts\update-jarvis.ps1 -Print

  The backend only:

  powershell -ExecutionPolicy Bypass -File .\scripts\update-jarvis.ps1 -SkipDesktop
#>

[CmdletBinding()]
param(
    [string] $BackendPath = '',
    [switch] $Print,
    [switch] $FromSource,
    [switch] $SkipPatches,
    [switch] $SkipDesktop,
    [switch] $SkipTests,
    [switch] $NoCheck,
    [switch] $Force
)

$ErrorActionPreference = 'Stop'

# Windows PowerShell 5.1 asks Windows for its TLS settings, and on a PC where
# that answer is old, every HTTPS call to GitHub fails with "the underlying
# connection was closed" - which reads like GitHub being down. 1.2 is added to
# whatever is already allowed, and never taken away.
try {
    [Net.ServicePointManager]::SecurityProtocol =
        [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
} catch { }

# --- how this script talks -----------------------------------------------------
#
# Same four words as apply-patches.ps1, so a run of either reads the same way:
# ok (done), skip (not done, and the reason is beside it), FAIL (a real
# problem), note (worth knowing, not a problem yet).
function Say($msg, $colour = 'Gray') { Write-Host $msg -ForegroundColor $colour }
function Ok($msg)   { Write-Host "  ok    $msg" -ForegroundColor Green }
function Warn($msg) { Write-Host "  skip  $msg" -ForegroundColor Yellow }
function Bad($msg)  { Write-Host "  FAIL  $msg" -ForegroundColor Red }
function Info($msg) { Write-Host "  note  $msg" -ForegroundColor Cyan }
function Step($n, $of, $title) {
    Write-Host ""
    Write-Host "[$n/$of] $title" -ForegroundColor Cyan
}

# Take the secret shapes R4 names out of ONE line before it reaches a log.
#
# The desktop app keeps the same rule in Rust (log_scrub.rs). This script's log
# is a PowerShell transcript - it records whatever the script prints - so the
# filter is applied to a child program's output BEFORE it is printed or
# appended below, and Finish-Run makes a final pass over the written files.
# Windows PowerShell 5.1 compatible on purpose: no `??`, no ternary.
function Scrub-LogLine {
    param([string] $Line)
    if ([string]::IsNullOrEmpty($Line)) { return $Line }
    $s = $Line
    # A pairing / device token.
    $s = [regex]::Replace($s, 'jdk1\.[A-Za-z0-9._-]+', '[REDACTED_PAIR_TOKEN]')
    # `Authorization: Bearer <token>` - the token is the SECOND word.
    $s = [regex]::Replace($s, '(?i)(authorization|x-jarvis-token|token|auth)\s*[:=]\s*Bearer\s+[A-Za-z0-9._~+/=-]+', '$1=[REDACTED]')
    $s = [regex]::Replace($s, '(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{16,}', 'Bearer [REDACTED]')
    # A header, query or assignment secret: keep the name, lose the value.
    $s = [regex]::Replace($s, '(?i)\b(x-jarvis-token|authorization|password|secret|token|sig|key)\s*[:=]\s*[^\s"&'']+', '$1=[REDACTED]')
    # The known API-key shapes.
    $s = [regex]::Replace($s, 'sk-[A-Za-z0-9_-]{16,}', '[REDACTED_API_KEY]')
    $s = [regex]::Replace($s, 'gh[pousr]_[A-Za-z0-9]{20,}', '[REDACTED_API_KEY]')
    $s = [regex]::Replace($s, 'AIza[0-9A-Za-z_-]{30,}', '[REDACTED_API_KEY]')
    # A long hex/base64 blob right after token/key/sig, separator or not.
    $s = [regex]::Replace($s, '(?i)\b(token|key|sig|secret|password)\s*[:=]?\s*([A-Fa-f0-9]{32,}|[A-Za-z0-9+/=_-]{32,})', '$1=[REDACTED]')
    return $s
}

# Scrub ONE log file in place, best effort. Used by Protect-LogFiles below and
# for the live check's own saved output.
function Protect-LogFile {
    param([string] $Path)
    if (-not $Path) { return }
    if (-not (Test-Path -LiteralPath $Path)) { return }
    try {
        $lines = @(Get-Content -LiteralPath $Path -ErrorAction Stop)
        $changed = $false
        $out = foreach ($line in $lines) {
            $clean = Scrub-LogLine ([string]$line)
            if ($clean -ne $line) { $changed = $true }
            $clean
        }
        if ($changed) {
            Set-Content -LiteralPath $Path -Value $out -Encoding UTF8 -ErrorAction Stop
        }
    } catch { }
}

# Stop the transcript and scrub the run log and the child log. Called from
# Finish-Run, the one place every ending goes through. Best effort: a log that
# cannot be re-read is left alone rather than failing a finished update.
function Protect-LogFiles {
    $paths = @($script:RunLog, $script:ChildLog)
    $any = $false
    foreach ($p in $paths) { if ($p) { $any = $true } }
    if (-not $any) { return }
    try { Stop-Transcript | Out-Null } catch { }
    foreach ($p in $paths) { Protect-LogFile $p }
}

# --- what this run did, and how it ends ---------------------------------------
#
# One place decides how the run ends (Finish-Run), so a run that stopped early
# can never print "done" on its way out. $script:Problems are real problems;
# $script:Notes are things worth reading that are not failures.
$script:Problems = New-Object System.Collections.ArrayList
$script:Notes    = New-Object System.Collections.ArrayList
$script:Changed  = $false
$script:RunLog   = $null
$script:NativeOutput = @()
$script:InstallLine = $null
# A throwaway source copy, when this folder had no git pull to do. Deleted at
# the end of the run - by Finish-Run, which is the one place every ending goes
# through, because the copy is still being read while the backend is patched.
$script:TempSource = $null
# A file the children's own output is appended to. A transcript does not capture
# a child process's output, so without this a failing npm or cargo left no trace
# in the log the owner is asked to send.
$script:ChildLog = $null
# What happened to the desktop half: 'done', 'skipped', 'failed' or 'none'.
# The closing banner is built from this rather than from what was asked for, so
# a run that skipped or failed the app can never print "the desktop app is up to
# date".
$script:DesktopState = 'none'

function Add-Problem($msg) { [void]$script:Problems.Add([string]$msg) }
function Add-Note($msg)    { [void]$script:Notes.Add([string]$msg) }

# --- the settings a normal launch has --------------------------------------------
#
# An update started from the phone, from chat or on a timer runs in a helper that
# is given only a short list of environment variables, so the pairing token cannot
# ride along. This script then started Atlas with that short list: every OLLAMA_*
# setting and CUDA_DEVICE_ORDER were missing and the big model did not load
# (measured 2026-12-31). So what is missing is put back from what Windows stored
# for this PC and this account, before anything else runs.
#
# Only MISSING names are added, never a changed one. A name that looks like a
# secret is left out: this script and what it runs never need one (the app reads
# its own, env_repair.rs). Windows normally stores no Atlas token at all.
# USERNAME is left out because the PC-wide copy of it says SYSTEM.
function Restore-MissingEnvironment {
    param($Machine = $null, $User = $null)
    try {
        if ($null -eq $Machine) { $Machine = [Environment]::GetEnvironmentVariables('Machine') }
        if ($null -eq $User) { $User = [Environment]::GetEnvironmentVariables('User') }
    } catch { return @() }
    # The account's own value wins over the PC-wide one, as Windows does it.
    $stored = @{}
    foreach ($from in @($Machine, $User)) {
        foreach ($k in @($from.Keys)) { $stored["$k"] = "$($from[$k])" }
    }
    $added = @()
    foreach ($name in @($stored.Keys | Sort-Object)) {
        if ($name -eq 'USERNAME' -or $name -match 'TOKEN|KEY|PASSWORD|PASSWD|SECRET|CREDENTIAL|AUTH') { continue }
        if (-not $stored[$name]) { continue }
        if ($null -ne [Environment]::GetEnvironmentVariable($name, 'Process')) { continue }
        [Environment]::SetEnvironmentVariable($name, $stored[$name], 'Process')
        $added += $name
    }
    return $added
}

# Start the desktop app with the environment a normal launch has: without the
# settings that only mean something inside this update (a backend that inherits
# JARVIS_INSIDE_PATCHER behaves as if it were still being patched), and without
# the compiler folders a build here added to PATH. Put back afterwards.
function Start-DesktopApp {
    param([string] $Exe)
    $names = @('JARVIS_INSIDE_PATCHER', 'JARVIS_UPDATE_AUTOMATIC', 'JARVIS_UPDATE_RELEASE_COMMIT',
               'JARVIS_UPDATE_RELEASE_VERSION',
               'JARVIS_UPDATE_RELEASE_SOURCE_SIGNATURE', 'PYTHONIOENCODING', 'PATH', 'INCLUDE', 'LIB', 'LIBPATH')
    $saved = @{}
    foreach ($n in $names) { $saved[$n] = [Environment]::GetEnvironmentVariable($n, 'Process') }
    # $null removes a variable: passed straight to .NET it would be set empty.
    $put = { param($n, $v)
        if ($null -eq $v) { Remove-Item -LiteralPath "Env:$n" -ErrorAction SilentlyContinue }
        else { Set-Item -LiteralPath "Env:$n" -Value $v } }
    try {
        foreach ($n in $names) {
            if ($script:EnvAtStart -and $n -match '^(PATH|INCLUDE|LIB|LIBPATH)$') {
                & $put $n $script:EnvAtStart[$n]
            } elseif ($n -ne 'PATH' -and
                      $null -eq [Environment]::GetEnvironmentVariable($n, 'User') -and
                      $null -eq [Environment]::GetEnvironmentVariable($n, 'Machine')) {
                & $put $n $null
            }
        }
        Start-Process -FilePath $Exe | Out-Null
    } finally {
        foreach ($n in $names) { & $put $n $saved[$n] }
    }
}

# Start Jarvis Desktop again, but only when THIS run closed it. Used by the two
# failure paths that end before the normal restart: without it, a run that
# stopped after closing the app leaves the owner with no app running and a line
# that says the app was "left alone".
function Restart-AppIfWeClosedIt {
    if (-not $script:AppWasRunning) { return }
    $again = Get-InstalledDesktop
    if ($again -and $again.Exe -and (Test-Path -LiteralPath $again.Exe)) {
        try {
            Start-DesktopApp $again.Exe
            Ok "started the desktop app again (this run had closed it)"
        } catch {
            Warn "the desktop app was closed by this run and could not be started again"
        }
    } else {
        Warn "the desktop app was closed by this run - start it from the Start menu"
    }
}

# The end of every run. Never returns.
function Finish-Run {
    param([string] $Kind = 'done')
    $bar = ('=' * 68)
    Write-Host ""
    if ($script:Problems.Count -gt 0) {
        Write-Host $bar -ForegroundColor Red
        Write-Host " DONE WITH PROBLEMS - do not trust this update yet" -ForegroundColor Red
        Write-Host $bar -ForegroundColor Red
        $n = 0
        foreach ($p in $script:Problems) { $n++; Write-Host "  $n. $p" -ForegroundColor Red }
        if ($script:Changed) {
            Write-Host ""
            Write-Host "Files WERE changed before this went wrong - the notes below say which, and" -ForegroundColor Yellow
            Write-Host "apply-patches.ps1's own last screen and log say exactly what it did." -ForegroundColor Yellow
        } else {
            Write-Host ""
            Write-Host "Nothing was changed by this run." -ForegroundColor Green
        }
    } elseif ($Kind -eq 'print') {
        Write-Host $bar -ForegroundColor Yellow
        Write-Host " PRINTED ONLY - nothing was changed" -ForegroundColor Yellow
        Write-Host $bar -ForegroundColor Yellow
    } elseif ($Kind -eq 'stopped') {
        Write-Host $bar -ForegroundColor Red
        if ($script:Changed) {
            Write-Host " NOT DONE - Atlas was left as it was (see the notes)" -ForegroundColor Red
        } else {
            Write-Host " NOT DONE - nothing was changed" -ForegroundColor Red
        }
        Write-Host $bar -ForegroundColor Red
    } else {
        Write-Host $bar -ForegroundColor Green
        $patched = -not $SkipPatches
        if (-not $patched -and $script:DesktopState -eq 'skipped') {
            Write-Host " DONE - nothing to do: both halves were skipped by your switches" -ForegroundColor Green
        } elseif (-not $patched -and $script:DesktopState -eq 'failed') {
            Write-Host " DONE - the desktop app was NOT updated (see the notes)" -ForegroundColor Yellow
        } elseif (-not $patched) {
            Write-Host " ALL DONE - the desktop app is up to date" -ForegroundColor Green
        } elseif ($script:DesktopState -eq 'skipped') {
            Write-Host " ALL DONE - the backend is patched (the desktop app was left alone)" -ForegroundColor Green
        } elseif ($script:DesktopState -eq 'failed') {
            Write-Host " DONE - the backend is patched, but the desktop app was NOT updated" -ForegroundColor Yellow
        } else {
            Write-Host " ALL DONE - the backend is patched and the desktop app is up to date" -ForegroundColor Green
        }
        Write-Host $bar -ForegroundColor Green
    }
    foreach ($t in $script:Notes) { Write-Host "  note  $t" -ForegroundColor Yellow }
    if ($script:InstallLine -and $Kind -ne 'stopped' -and $script:Problems.Count -eq 0) {
        Write-Host ""
        Write-Host "Next time, this one line does the whole update:" -ForegroundColor Cyan
        Write-Host "    $($script:InstallLine)" -ForegroundColor Cyan
    }
    if ($script:RunLog) {
        Write-Host ""
        Write-Host "Log of this run (this script's own output; apply-patches.ps1 keeps its" -ForegroundColor Gray
        Write-Host "own log of what it changed):" -ForegroundColor Gray
        Write-Host "    $($script:RunLog)" -ForegroundColor Gray
        # A transcript does not capture a child process's output, so npm, cargo,
        # git and the patcher write theirs here as well.
        if ($script:ChildLog -and (Test-Path -LiteralPath $script:ChildLog)) {
            Write-Host "What the programs it ran printed (npm, cargo, git):" -ForegroundColor Gray
            Write-Host "    $($script:ChildLog)" -ForegroundColor Gray
        }
    }
    # The throwaway source copy, if this run made one. Silently best-effort: a
    # leftover folder in %TEMP% is not worth failing a finished update over.
    if ($script:TempSource) {
        Remove-Item -LiteralPath $script:TempSource -Recurse -Force -ErrorAction SilentlyContinue
    }
    # R4: the last thing a run does is take the secret shapes out of the two
    # log files it just wrote (and stop the transcript first).
    Protect-LogFiles
    if ($script:Problems.Count -gt 0) { exit 1 }
    if ($Kind -eq 'stopped') { exit 1 }
    exit 0
}

trap {
    Write-Host ""
    $failure = Scrub-LogLine ([string]$_.Exception.Message)
    Write-Host "  FAIL  The script stopped unexpectedly: $failure" -ForegroundColor Red
    Add-Problem "The script stopped unexpectedly: $failure"
    # This run may be the reason nothing is running any more.
    Restart-AppIfWeClosedIt
    Finish-Run
}

# --- small helpers -------------------------------------------------------------

# Run a program and give back its exit code, with its output on screen.
#
# Native programs write to stderr when they fail, and a run with
# $ErrorActionPreference='Stop' turns the first stderr line into a terminating
# error that hides the real message (the trap CLAUDE.md records). So the
# preference is loosened around the call and put back afterwards.
#
# THE CHILD'S OUTPUT IS KEPT OUT OF THE RETURN VALUE. This used to be
# `& $Exe @Arguments; return $LASTEXITCODE`, which hands the caller the child's
# output AND the exit code as one array - and `$code -ne 0` on an array is TRUE
# whenever the array holds anything, so a child that PRINTED something was always
# read as a failure. A real first install found it: npm ci finished with "exit 0"
# in npm's own log and this script reported "npm ci failed", then skipped the
# build. Anything that prints while succeeding - npm, cargo, git - hit the same
# trap.
#
# -OnLine is called with each line AS IT ARRIVES. Keeping them all until the
# program ended left the phone on "getting the update ready" for the whole of a
# nine-minute backend half (measured 2026-12-25): its progress is read from them.
#
# KEEP THIS FUNCTION SELF-CONTAINED. The CI powershell-5 job lifts
# `function Invoke-Native \{.*?\n\}` out of this file with a regex and runs it
# standalone against `cmd` (R4, PR #713: a call to Scrub-LogLine here made that
# harness throw "not recognized"). It may use built-ins only, never another
# function in this script. Output handling - including the R4 scrub at the
# screen/log write points - lives in Invoke-NativeLogged below, and production
# callers use it so nothing is printed unscrubbed.
function Invoke-Native {
    param([string] $Exe, [string[]] $Arguments, [scriptblock] $OnLine)
    $seen = New-Object System.Collections.ArrayList
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        # A line that came in on stderr is an ErrorRecord, and "$errorRecord"
        # gives back its TYPE NAME - so npm's and cargo's messages were written
        # into the log as "System.Management.Automation.RemoteException". A real
        # run showed it. Its message is what is wanted.
        & $Exe @Arguments 2>&1 | ForEach-Object {
            if ($_ -is [System.Management.Automation.ErrorRecord]) { $line = "$($_.Exception.Message)" }
            else { $line = "$_" }
            [void]$seen.Add($line)
            if ($OnLine) { $null = & $OnLine $line }
        }
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prev
    }
    $script:NativeOutput = @($seen)
    return $code
}

# Run a program the way every production step does: exit code returned to the
# caller, its output printed and logged through the scrubber as it arrives.
function Invoke-NativeLogged {
    param([string] $Exe, [string[]] $Arguments, [string] $LogTo = '')
    return Invoke-Native -Exe $Exe -Arguments $Arguments -OnLine {
        param($raw)
        $clean = Scrub-LogLine ([string]$raw)
        if ($LogTo) { try { $clean | Out-File -LiteralPath $LogTo -Append -Encoding utf8 } catch { } }
        Write-Host $clean
    }
}

# One value out of the registry, read fresh rather than from this process.
#
# install-backend.ps1 writes JARVIS_BACKEND for the Windows account. A
# PowerShell window that was already open when it ran does not have it, which
# is exactly the window someone then runs this script in - so the registry is
# read, not $env:.
function Get-StoredUserVariable($name) {
    try {
        $item = Get-ItemProperty -LiteralPath 'HKCU:\Environment' -Name $name -ErrorAction Stop
        return [string]$item.$name
    } catch {
        return $null
    }
}

# Which Python. NOT simply `python`: on a fresh Windows 11 that name is a
# Microsoft Store shortcut that does not run Python at all. py -3 first - the
# launcher the python.org installer puts in C:\Windows - and each candidate is
# actually RUN, because a name on PATH proves nothing. Returns $null when there
# is none.
function Find-Python {
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        foreach ($cand in @('py -3', 'python', 'python3')) {
            $parts = $cand -split ' '
            $cmd = Get-Command $parts[0] -CommandType Application -ErrorAction SilentlyContinue |
                   Select-Object -First 1
            if (-not $cmd) { continue }
            $pre = @()
            if ($parts.Count -gt 1) { $pre = @($parts[1..($parts.Count - 1)]) }
            $out = @(& $cmd.Source @pre -c "import sys; print(sys.executable)" 2>$null)
            if ($LASTEXITCODE -ne 0 -or $out.Count -lt 1) { continue }
            $exe = "$($out[0])".Trim()
            if (-not $exe -or -not (Test-Path -LiteralPath $exe)) { continue }
            return @{ Exe = $exe; Via = $cand }
        }
    } finally {
        $ErrorActionPreference = $prev
    }
    return $null
}

# --- is anything using the backend right now ----------------------------------

# Is this Python process the Atlas that runs THIS backend folder?
#
# The same rule apply-patches.ps1 uses, verbatim, so the two agree about what
# "Atlas is running" means - and this one matters more, because this script
# CLOSES what it names. It used to be "a Python process whose command line
# contains the backend folder, OR contains jarvis_hud.py", which named the
# wrong process twice over: the owner's app in ITS folder for a run against
# another one, and any `python.exe <backend folder>\test_x.py` (how the test
# runner starts every suite). The incident, the port probe that was rejected
# and what the rule still cannot see are written out at length above the copy
# of this function in scripts\apply-patches.ps1; the two are kept identical and
# backend/test_apply_outcomes.py checks that they are. A process started with
# `py -3` is `python.exe` here, which is why the process name is matched
# loosely.
function Test-NamesThisBackendsHud {
    param([string] $Cmd, [string] $Backend)

    if (-not $Cmd) { return $false }
    $bp = ([string]$Backend).TrimEnd('\', '/')
    if (-not $bp) { return $false }

    # 1. The shape the desktop app starts it with - the whole path:
    #    python.exe "C:\...\Desktop program\jarvis_hud.py"
    if ($Cmd.IndexOf($bp + '\jarvis_hud.py', [StringComparison]::OrdinalIgnoreCase) -ge 0) { return $true }
    if ($Cmd.IndexOf($bp + '/jarvis_hud.py', [StringComparison]::OrdinalIgnoreCase) -ge 0) { return $true }

    # 2. A launch that names no folder: `py -3 jarvis_hud.py` from inside the
    #    backend folder, or `python -m jarvis_hud`. See "cannot do" above.
    if ($Cmd -match '(^|[\s"''=])jarvis_hud\.py([\s"'']|$)') { return $true }
    if ($Cmd -match '-m\s+jarvis_hud([\s"''=]|$)') { return $true }

    # 3. The same file spelled another way: an 8.3 short name, ./.., a forward
    #    slash. Resolve each candidate's folder and compare it with the folder
    #    being patched. Reached only when the command line already names
    #    jarvis_hud.py somewhere, so the common path above stays cheap.
    foreach ($m in [regex]::Matches($Cmd, '(?i)[^\s"'']*jarvis_hud\.py')) {
        $t = $m.Value.Trim('"', "'")
        $dir = Split-Path -Path $t -Parent
        if (-not $dir) { continue }
        $cand = $dir
        # A relative one is read against the folder being patched, the only
        # folder whose Atlas this check is about.
        if (-not [System.IO.Path]::IsPathRooted($dir)) { $cand = Join-Path $bp $dir }
        try {
            $full = (Get-Item -LiteralPath $cand -ErrorAction Stop).FullName.TrimEnd('\', '/')
            if ($full -eq $bp) { return $true }
        } catch { }
    }
    return $false
}

# A Python process that IS this backend folder's Atlas. A program that will
# not say what it is running (an elevated one) cannot be judged at all; its pid
# comes back in $script:UnreadablePython and the caller says so out loud rather
# than reading it as "not Atlas".
function Get-RunningBackend($Backend) {
    $found = @()
    $script:UnreadablePython = @()
    try {
        $bp = (Resolve-Path -LiteralPath $Backend).Path
        $rows = @()
        if (Get-Command Get-CimInstance -ErrorAction SilentlyContinue) {
            foreach ($p in @(Get-CimInstance -ClassName Win32_Process -ErrorAction Stop)) {
                $rows += @{ Id = [int]$p.ProcessId; Name = "$($p.Name)"; Cmd = "$($p.CommandLine)" }
            }
        } else {
            foreach ($l in @(& ps -eo 'pid=,comm=,args=' 2>$null)) {
                $m = [regex]::Match("$l", '^\s*(\d+)\s+(\S+)\s+(.*)$')
                if ($m.Success) { $rows += @{ Id = [int]$m.Groups[1].Value; Name = $m.Groups[2].Value; Cmd = $m.Groups[3].Value } }
            }
        }
        foreach ($r in $rows) {
            if ($r.Id -eq $PID) { continue }
            if ($r.Name -notmatch '^(py|pyw|python[0-9.]*|pythonw[0-9.]*)(\.exe)?$') { continue }
            if (-not $r.Cmd) { $script:UnreadablePython += "$($r.Id)"; continue }
            if (Test-NamesThisBackendsHud -Cmd $r.Cmd -Backend $bp) {
                $found += @{ Id = $r.Id; What = "python (pid $($r.Id))" }
            }
        }
    } catch { }
    return $found
}

# The desktop app, if it is running.
#
# THREE NAMES, because a real first install showed the one-name version was
# wrong: tauri.conf.json calls the product "Jarvis Desktop", but the file the
# installer puts down is jarvis-desktop.exe, so the process is `jarvis-desktop`.
# Looking only for 'Jarvis Desktop' meant a running app was never seen - so this
# script would never close it, and never knew to start it again either.
function Get-DesktopApp {
    foreach ($name in @('Jarvis Desktop', 'jarvis-desktop', 'JarvisDesktop')) {
        $found = @(Get-Process -Name $name -ErrorAction SilentlyContinue)
        if ($found.Count -gt 0) { return $found[0] }
    }
    return $null
}

# Where the desktop app is installed, and which version, from the entry the
# installer wrote - so this works whether or not the app is running. Falls back
# to the running process, then to the two folders a per-user install uses.
function Get-InstalledDesktop {
    foreach ($key in @(
        'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall',
        'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall',
        'HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall')) {
        if (-not (Test-Path -LiteralPath $key)) { continue }
        foreach ($child in @(Get-ChildItem -LiteralPath $key -ErrorAction SilentlyContinue)) {
            $v = Get-ItemProperty -LiteralPath $child.PSPath -ErrorAction SilentlyContinue
            if (-not $v -or -not $v.DisplayName) { continue }
            if ("$($v.DisplayName)" -notmatch 'Jarvis Desktop') { continue }
            $exe = $null
            if ($v.DisplayIcon) { $exe = ("$($v.DisplayIcon)" -replace ',\d+$', '').Trim('"') }
            if (-not $exe -and $v.InstallLocation) {
                foreach ($leaf in @('jarvis-desktop.exe', 'Jarvis Desktop.exe')) {
                    $cand = Join-Path "$($v.InstallLocation)" $leaf
                    if (Test-Path -LiteralPath $cand) { $exe = $cand; break }
                }
            }
            if ($exe -and (Test-Path -LiteralPath $exe)) {
                return @{ Exe = $exe; Version = "$($v.DisplayVersion)"; Where = 'the installed app' }
            }
        }
    }
    $run = Get-DesktopApp
    if ($run -and $run.Path -and (Test-Path -LiteralPath $run.Path)) {
        return @{ Exe = "$($run.Path)"; Version = ''; Where = 'the running app' }
    }
    # The folders a per-user Tauri install uses. A real install put down
    # `Jarvis Desktop\jarvis-desktop.exe` and the registry's InstallLocation
    # found it; these are the fallbacks for a missing or stale registry entry.
    foreach ($cand in @(
        (Join-Path $env:LOCALAPPDATA 'Jarvis Desktop\jarvis-desktop.exe'),
        (Join-Path $env:LOCALAPPDATA 'Jarvis Desktop\Jarvis Desktop.exe'),
        (Join-Path $env:LOCALAPPDATA 'JarvisDesktop\jarvis-desktop.exe'),
        (Join-Path $env:LOCALAPPDATA 'Programs\Jarvis Desktop\Jarvis Desktop.exe'))) {
        if ($cand -and (Test-Path -LiteralPath $cand)) {
            return @{ Exe = $cand; Version = ''; Where = 'the usual install folder' }
        }
    }
    return $null
}

# --- the published desktop installer -------------------------------------------

# Where the desktop app looks for its own updates. Read out of the app's own
# configuration rather than written here, so this script and the app cannot
# disagree about where a release lives.
function Get-UpdateEndpoint($Repo) {
    $conf = Join-Path $Repo 'jarvis-desktop\src-tauri\tauri.conf.json'
    if (-not (Test-Path -LiteralPath $conf)) { return $null }
    try {
        $j = Get-Content -LiteralPath $conf -Raw | ConvertFrom-Json
        $ep = @($j.plugins.updater.endpoints)[0]
        if ($ep) { return "$ep" }
    } catch { }
    return $null
}

# The release page's reply as TEXT, whichever shape Windows hands back.
#
# THE TRAP, measured 2026-10-30 against the real release page. GitHub serves
# latest.json as a download, not as a web page: the reply's Content-Type is
# application/octet-stream, so Invoke-WebRequest puts the BYTES in .Content
# instead of a string. BOTH Windows PowerShell 5.1 and 7 do it (measured:
# System.Byte[], 4159 bytes). Piping a Byte[] into ConvertFrom-Json does not
# throw - it unrolls the array into ONE BYTE PER PIPELINE ITEM, each byte is
# parsed as its own tiny JSON document (123 is '{', 10 is a newline), and the
# result is an Object[] of 4159 numbers whose .version is empty. The
# `-not $m.version` guard below then read that as "no release was found", the
# caller printed "no published desktop installer was found", and the updater
# quietly built from source - every run, silently, which is the defect.
#
# So decode first, as UTF-8, because JSON is UTF-8. A reply that is already
# text (a text Content-Type, or Invoke-RestMethod) is passed through unchanged,
# so both shapes are accepted and neither is guessed at.
function Get-ReleaseReplyText {
    param($Reply)
    if ($null -eq $Reply) { return '' }
    if ($Reply -is [byte[]]) { return [System.Text.Encoding]::UTF8.GetString($Reply) }
    # A 5.1 reply can also arrive as an Object[] of bytes; the measured shape
    # above is a Byte[], and this branch is only so an odd one is still read.
    if ($Reply -is [System.Array]) { return [System.Text.Encoding]::UTF8.GetString([byte[]]$Reply) }
    return [string]$Reply
}

# The rolling release's small manifest (latest.json): the newest published
# desktop version, the installer's address, and its signature. $null when
# there is no release, or the PC cannot reach GitHub - which is a normal state,
# not a failure: the app is then built from this folder instead. The signature
# is not enough on its own: Install-DesktopFromRelease verifies the download
# against the app's own public key before anything runs.
function Get-DesktopRelease($Endpoint) {
    if (-not $Endpoint) { return $null }
    try {
        $resp = Invoke-WebRequest -Uri $Endpoint -UseBasicParsing -TimeoutSec 20
    } catch {
        return $null
    }
    try {
        # Get-ReleaseReplyText, not $resp.Content: the reply is bytes (above).
        $m = (Get-ReleaseReplyText $resp.Content) | ConvertFrom-Json
    } catch {
        return $null
    }
    if (-not $m -or -not $m.version) { return $null }
    $entry = $null
    foreach ($k in @('windows-x86_64-nsis', 'windows-x86_64')) {
        $cand = $m.platforms.$k
        if ($cand -and $cand.url) { $entry = $cand; break }
    }
    if (-not $entry) { return $null }
    # An UNSIGNED release is refused here, deliberately: desktop-release.yml
    # publishes nothing without a signature, so a manifest entry with no
    # signature is not a published build. The app refuses one for the same
    # reason.
    if (-not $entry.signature) { return $null }
    try {
        $url = [Uri]"$($entry.url)"
    } catch {
        return $null
    }
    if ($url.Scheme -ne 'https') { return $null }
    # The installer must come from the same host the manifest did. That is a
    # second lock, not the signature: a manifest that points somewhere else is
    # refused before its signature is even considered.
    try {
        $mine = [Uri]$Endpoint
        if ($url.Host -ne $mine.Host) { return $null }
    } catch {
        return $null
    }
    $commit = ''
    $mc = [regex]::Match("$($m.notes)", 'commit ([0-9a-fA-F]{7,40})')
    if ($mc.Success) { $commit = $mc.Groups[1].Value }
    return @{
        Version   = "$($m.version)"
        Url       = "$($entry.url)"
        Signature = "$($entry.signature)"
        Commit    = $commit
        Date      = "$($m.pub_date)"
    }
}

# Where this folder sits compared with the published release.
#
# The one case where downloading the published installer is WRONG: the folder
# holds a build made from work that is not in that release. Installing the
# release over it would replace newer code with older. `git merge-base
# --is-ancestor` answers it exactly - ONE DIRECTION AT A TIME:
#
#   'same'          the release was built from this exact commit, and this
#                   folder has no uncommitted changes on top of it
#   'dirty'         this folder stands ON the release's commit but its tracked
#                   files have uncommitted changes (staged or not), so a build
#                   from this folder is NOT the release and installing the
#                   release over it would silently replace that work: build
#   'release-ahead' this folder does not have that commit (or has it only on a
#                   branch that is not this one), so the release is newer - and
#                   the folder is CLEAN, so installing it replaces nothing
#   'release-ahead-dirty'
#                   the same, but the folder BEHIND the release has uncommitted
#                   changes: installing the release over them would silently
#                   replace that work, so build instead (DEF-020's other half)
#   'local-ahead'   the release's commit IS in this folder's history and this
#                   folder has moved past it: a genuinely newer local build,
#                   which the release would downgrade
#   'published-ahead' the same, but everything past the release is already on
#                   origin/main and the folder is CLEAN: nothing of the owner's
#                   own is in it, so the signed release is installed
#   'unknown'       no .git (an unzipped download), no git on PATH, or two
#                   unrelated histories: the question cannot be answered
#
# THE TRAP THIS FIXES, measured 2026-10-30. The old check here was
# `Test-LocalAtLeastAsNew`, and it asked only
# `merge-base --is-ancestor <release> HEAD`. That is TRUE for BOTH 'same' and
# 'local-ahead', because --is-ancestor counts the commit itself as an ancestor.
# Its caller read TRUE as "build from source", so a folder sitting ON the
# release's own commit - the state a `git pull` leaves whenever the release is
# current, and the state right after an update - rebuilt the app from source
# instead of installing the signed release that IS that code. Equality is
# therefore asked FIRST, and only a folder that has moved PAST the release
# keeps its own build.
#
# The two directions are two separate commands on purpose: one call can never
# tell 'same' from 'ahead', which is exactly what the old code could not see.
#
# DEF-020 (found 2026-10-30, fixed 2026-10-31): the commit being equal is not
# the FILES being equal. A folder standing ON the released commit can carry
# uncommitted work - the state a developer's checkout is in all day - and
# installing the signed release over it silently replaces that work. The same
# data-loss shape exists in the other direction: a folder BEHIND the release,
# with uncommitted work, would have the released build installed over it. So
# `git status --porcelain --untracked-files=no` is asked ONCE, before the
# identity questions, and used in both places a release could be installed
# over uncommitted work:
#
#   equality  -> 'dirty'               (build)
#   behind    -> 'release-ahead-dirty' (build)
#
# any tracked change (staged or not, including a deletion) makes the folder
# dirty. Untracked files are ignored on purpose: they are build output and
# scratch, and a build does not ship them. If `git status` itself fails, the
# folder counts as dirty - the clean state is never assumed.
function Get-LocalVsRelease($Repo, $Commit) {
    if (-not $Commit) { return 'unknown' }
    if (-not (Test-Path -LiteralPath (Join-Path $Repo '.git'))) { return 'unknown' }
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) { return 'unknown' }
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        # One question, two uses: are this folder's TRACKED files changed?
        # Asked before the identity questions so both install branches can see
        # it. A failed `git status` counts as dirty: never assume clean.
        $dirtyLines = @(& git -C $Repo status --porcelain --untracked-files=no 2>&1)
        $dirty = $LASTEXITCODE -ne 0
        if (-not $dirty) {
            $dirty = @($dirtyLines | Where-Object { "$_".Trim() -ne '' }).Count -gt 0
        }
        $rel = @(& git -C $Repo rev-parse --verify --quiet "$Commit^{commit}" 2>&1)
        if ($LASTEXITCODE -ne 0 -or $rel.Count -eq 0) {
            # This PC does not have that commit at all, so the release is ahead
            # of this folder (or comes from a history it does not share). If
            # the folder has uncommitted work, installing the release would
            # replace it - so build instead and let the caller say why.
            if ($dirty) { return 'release-ahead-dirty' }
            return 'release-ahead'
        }
        $relSha = "$($rel[0])".Trim()
        $head = @(& git -C $Repo rev-parse --verify --quiet 'HEAD^{commit}' 2>&1)
        if ($LASTEXITCODE -ne 0 -or $head.Count -eq 0) { return 'unknown' }
        $headSha = "$($head[0])".Trim()
        # Equal FIRST: this is the case the old check could not see.
        if ($headSha -eq $relSha) {
            # DEF-020: equality is the COMMIT, and this folder is the working
            # tree. Uncommitted work on top of the released commit means a
            # build from this folder is not the release, and the release would
            # replace that work - so build, and say why.
            if ($dirty) { return 'dirty' }
            return 'same'
        }
        $null = & git -C $Repo merge-base --is-ancestor $relSha $headSha 2>&1
        if ($LASTEXITCODE -eq 0) {
            # Past the release. That is only "your own newer build" if the
            # folder holds something GitHub's main does not. This script has
            # just run `git pull`, so merges since the last release put every
            # ordinary folder here, and building then replaced the signed
            # release with an unsigned 0.2.0 that did not install (2026-12-23).
            if (-not $dirty) {
                $null = & git -C $Repo merge-base --is-ancestor $headSha refs/remotes/origin/main 2>&1
                if ($LASTEXITCODE -eq 0) { return 'published-ahead' }
            }
            return 'local-ahead'
        }
        $null = & git -C $Repo merge-base --is-ancestor $headSha $relSha 2>&1
        if ($LASTEXITCODE -eq 0) {
            # Behind the release. A CLEAN folder installs it (the update path,
            # unchanged); uncommitted work must be built instead, never
            # replaced - the same data-loss shape as the equality case.
            if ($dirty) { return 'release-ahead-dirty' }
            return 'release-ahead'
        }
        return 'unknown'
    } finally {
        $ErrorActionPreference = $prev
    }
}

function Test-InstallerSignature($File, $Signature, $Repo) {
    # Verify one downloaded installer against the app's own minisign key.
    #
    # The app (tauri-plugin-updater) checks the same signature before it installs;
    # Windows PowerShell has no minisign verifier of its own, so the small Python
    # helper beside this script does the check. Returns $true only when the bytes
    # verify. Anything else - no key, no verifier, no Python, a bad signature -
    # refuses: an unverified download is never run (security audit, 2026-10-18:
    # supply chain H-2).
    $conf = Join-Path $Repo 'jarvis-desktop\src-tauri\tauri.conf.json'
    $pubkey = ''
    try {
        $j = Get-Content -LiteralPath $conf -Raw | ConvertFrom-Json
        $pubkey = "$($j.plugins.updater.pubkey)".Trim()
    } catch { }
    if (-not $pubkey) {
        Bad "the app's configuration names no update public key, so this download cannot be verified and will not run."
        return $false
    }
    $verifier = Join-Path $PSScriptRoot 'verify_minisign.py'
    if (-not (Test-Path -LiteralPath $verifier)) {
        Bad "the minisign verifier (scripts\verify_minisign.py) is missing, so this download cannot be verified and will not run."
        return $false
    }
    $py = Find-Python
    if (-not $py) {
        Bad "no working Python was found, so this download cannot be verified and will not run."
        return $false
    }
    Info "checking the download's minisign signature against the app's own update key"
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $out = @()
    try {
        $out = @(& $py.Exe $verifier '--pubkey-base64' $pubkey '--signature-base64' "$Signature" '--file' $File 2>&1)
        $code = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $prevEap
    }
    if ($code -eq 0) {
        Ok "the download's signature is verified against the app's own update key."
        return $true
    }
    Bad "the update was NOT installed because its signature did not verify."
    if ($out.Count -gt 0) {
        Say (($out | Select-Object -Last 3 | ForEach-Object { "        $_" }) -join "`n")
    }
    Info "nothing was run. Use Atlas's own Settings -> Updates, or -FromSource to build here."
    return $false
}

# Run an installer with no windows and no questions.
#
# /S is NSIS's silent switch, which the desktop app's own bundle accepts (its
# updater config uses /P, the same switch with a progress bar). The installer
# is a per-user one - it writes under your own %LOCALAPPDATA% - so this needs
# no administrator window.
function Invoke-SilentInstaller($Exe) {
    Info "installing it now - no clicks, usually under a minute"
    $p = $null
    try {
        # Not -Wait: that also waits for every program the installer starts,
        # so this script could sit here for good (seen 2026-12-23).
        $p = Start-Process -FilePath $Exe -ArgumentList '/S' -PassThru -ErrorAction Stop
        if ($p) { $null = $p.Handle }  # without this, 5.1 loses the exit code
    } catch {
        Bad "the installer could not be started: $($_.Exception.Message)"
        return $false
    }
    if (-not $p) { Bad 'the installer did not run'; return $false }
    if (-not $p.WaitForExit(300000)) {
        Bad "the installer had not finished after 5 minutes, so the app may not have been replaced"
        return $false
    }
    if ($p.ExitCode -ne 0) {
        Bad "the installer exited with code $($p.ExitCode), so the app may not have been replaced"
        return $false
    }
    return $true
}

function Install-DesktopFromRelease($Release, $Repo, [switch] $DryRun) {
    $leaf = Split-Path -Leaf ([Uri]$Release.Url).AbsolutePath
    if ($leaf -notmatch '\.exe$') {
        Bad "the release points at '$leaf', which is not an installer"
        return $false
    }
    if ($DryRun) {
        Info "would download $leaf (version $($Release.Version)), verify its minisign"
        Info "signature against the app's own update key, and install it silently."
        Info "A download that does not verify is never run; -FromSource builds instead."
        return $true
    }
    $dest = Join-Path ([IO.Path]::GetTempPath()) $leaf
    Info "downloading $leaf from the project's own release page"
    $took = [Diagnostics.Stopwatch]::StartNew()
    try {
        Invoke-WebRequest -Uri $Release.Url -OutFile $dest -UseBasicParsing -TimeoutSec 900
    } catch {
        Bad "the download failed: $($_.Exception.Message)"
        Info "the app was not changed; run this again, or add -FromSource to build it here"
        return $false
    }
    if (-not (Test-Path -LiteralPath $dest)) { Bad 'the download finished but no file was written'; return $false }
    $size = (Get-Item -LiteralPath $dest).Length
    $hash = (Get-FileHash -LiteralPath $dest -Algorithm SHA256).Hash
    Ok ("downloaded {0:N1} MB" -f ($size / 1MB))
    Say ("TIME  downloading the app: {0:N0} s" -f $took.Elapsed.TotalSeconds)
    Info "SHA-256 of what was downloaded: $hash"
    if (-not (Test-InstallerSignature $dest $Release.Signature $Repo)) {
        Remove-Item -LiteralPath $dest -Force -ErrorAction SilentlyContinue
        Info "the app was not changed; the download was removed."
        return $false
    }
    $took.Restart()
    if (-not (Invoke-SilentInstaller $dest)) { return $false }
    Say ("TIME  installing the app: {0:N0} s" -f $took.Elapsed.TotalSeconds)
    Ok "the desktop app was replaced with version $($Release.Version)"
    # The installer has run, so the copy in %TEMP% has done its job. Best
    # effort: a leftover file is not worth failing a finished update over.
    Remove-Item -LiteralPath $dest -Force -ErrorAction SilentlyContinue
    return $true
}

# --- building the desktop app here ---------------------------------------------

# Visual Studio's compiler is not on PATH in a normal PowerShell window, and
# Rust's MSVC toolchain needs it to link. vswhere finds the installation and
# vcvars64.bat sets the environment up; both are part of the Build Tools that
# docs\INSTALL.md step 2.1 installs. Best effort: when it cannot be found,
# nothing is broken yet - the build step says what actually went wrong.
function Import-VsEnvironment {
    if (Get-Command cl.exe -ErrorAction SilentlyContinue) { return $true }
    $vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
    if (-not (Test-Path -LiteralPath $vswhere)) { return $false }
    $prev = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        $inst = @(& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath 2>$null | Select-Object -First 1)
    } finally {
        $ErrorActionPreference = $prev
    }
    if (-not $inst) { return $false }
    $vcvars = Join-Path "$inst" 'VC\Auxiliary\Build\vcvars64.bat'
    if (-not (Test-Path -LiteralPath $vcvars)) { return $false }
    $lines = @()
    try {
        $lines = @(& cmd.exe /c "`"$vcvars`" >nul 2>&1 && set")
    } catch {
        return $false
    }
    foreach ($l in $lines) {
        $i = "$l".IndexOf('=')
        if ($i -lt 1) { continue }
        $name = "$l".Substring(0, $i)
        $val = "$l".Substring($i + 1)
        if ($name -match '^(PATH|INCLUDE|LIB|LIBPATH)$') {
            [Environment]::SetEnvironmentVariable($name, $val, 'Process')
        }
    }
    return [bool](Get-Command cl.exe -ErrorAction SilentlyContinue)
}

# What building here would need, in words that name the one command per gap.
function Test-BuildTools {
    $missing = @()
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { $missing += 'Node.js (winget install OpenJS.NodeJS.LTS)' }
    if (-not (Get-Command cargo -ErrorAction SilentlyContinue)) { $missing += 'Rust (winget install Rustlang.Rustup)' }
    if (-not (Get-Command cl.exe -ErrorAction SilentlyContinue) -and -not (Test-Path -LiteralPath (Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'))) {
        $missing += 'the C++ build tools (winget install Microsoft.VisualStudio.2022.BuildTools -e --override "--quiet --wait --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended")'
    }
    return $missing
}

function Build-AndInstallDesktop($Repo, [switch] $DryRun) {
    $dir = Join-Path $Repo 'jarvis-desktop'
    if (-not (Test-Path -LiteralPath (Join-Path $dir 'package.json'))) {
        Bad "there is no jarvis-desktop folder beside this script's repository folder"
        return $false
    }
    $missing = @(Test-BuildTools)
    if ($missing.Count -gt 0) {
        Bad "the desktop app cannot be built here - missing:"
        foreach ($m in $missing) { Say "          $m" Red }
        Info "install what is listed (one line, then a NEW PowerShell window), or add"
        Info "-FromSource later; the backend has been updated already."
        return $false
    }
    if ($DryRun) {
        Info "would run 'npm ci' and 'npm run tauri build' in $dir, then install the -setup.exe silently"
        Info "this is the slow part - several minutes"
        return $true
    }
    if (Import-VsEnvironment) { Ok "Visual Studio's build environment is loaded" }
    else { Warn "Visual Studio's compiler was not found on PATH; if the build fails to link, that is why" }

    Push-Location -LiteralPath $dir
    try {
        Info "running npm ci (a minute or two the first time)"
        if ((Invoke-NativeLogged 'npm' @('ci', '--no-audit', '--no-fund') -LogTo $script:ChildLog) -ne 0) {
            Bad "npm ci failed - the app was not rebuilt"
            return $false
        }
        Info "building the app (several minutes; you can leave this window alone)"
        if ((Invoke-NativeLogged 'npm' @('run', 'tauri', 'build') -LogTo $script:ChildLog) -ne 0) {
            Bad "the build failed - the app was not replaced"
            return $false
        }
    } finally {
        Pop-Location
    }
    $bundle = Join-Path $dir 'src-tauri\target\release\bundle\nsis'
    $setup = @(Get-ChildItem -LiteralPath $bundle -Filter '*-setup.exe' -ErrorAction SilentlyContinue |
               Sort-Object LastWriteTime -Descending | Select-Object -First 1)
    if ($setup.Count -eq 0) {
        Bad "the build finished but no installer was found in: $bundle"
        return $false
    }
    Ok "built $($setup[0].Name)"
    if (-not (Invoke-SilentInstaller $setup[0].FullName)) { return $false }
    Ok "the desktop app was replaced with the build from this folder"
    return $true
}

# --- the running backend --------------------------------------------------------

# Wait until something answers on the PC's own address, so the live check runs
# against an Atlas that is actually up. The handshake answers 401 to a caller
# with no token, and that is still an answer.
function Wait-BackendUp {
    param([int] $Seconds = 45)
    $deadline = (Get-Date).AddSeconds($Seconds)
    while ((Get-Date) -lt $deadline) {
        try {
            $r = Invoke-WebRequest -Uri 'http://127.0.0.1:4719/api/version' -UseBasicParsing -TimeoutSec 3
            if ($r.StatusCode -ge 200 -and $r.StatusCode -lt 500) { return $true }
        } catch {
            $resp = $null
            try { $resp = $_.Exception.Response } catch { }
            if ($resp -and $resp.StatusCode) {
                $code = [int]$resp.StatusCode
                if ($code -ge 200 -and $code -lt 500) { return $true }
            }
        }
        Start-Sleep -Milliseconds 1500
    }
    return $false
}

# ===============================================================================
# The run
# ===============================================================================

$RepoRoot = Split-Path -Parent $PSScriptRoot
$Stamp    = Get-Date -Format 'yyyy-MM-dd-HHmmss'
$Total    = 6

# First, so every step below (the checks included) sees what a normal launch does.
$restored = @(Restore-MissingEnvironment)
$script:EnvAtStart = @{}
foreach ($n in @('PATH', 'INCLUDE', 'LIB', 'LIBPATH')) {
    $script:EnvAtStart[$n] = [Environment]::GetEnvironmentVariable($n, 'Process')
}

Say ""
Say "Atlas update - the backend on this PC, and the desktop app, in one command"
Say ""
if ($restored.Count -gt 0) {
    Info "put back $($restored.Count) Windows settings this run started without: $($restored -join ', ')"
}

if (-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'apply-patches.ps1'))) {
    Bad "This script must sit in the repository's scripts folder."
    Say "  It updates by running scripts\apply-patches.ps1, which is not beside it." Cyan
    Say "  Run the copy of this file inside the folder you unzipped or cloned." Cyan
    Finish-Run 'stopped'
}

$script:InstallLine = 'powershell -ExecutionPolicy Bypass -File "' + (Join-Path $PSScriptRoot 'update-jarvis.ps1') + '"'

# --- 1. which folder is the backend -------------------------------------------
Step 1 $Total 'Finding the backend folder'

if (-not $BackendPath) {
    $stored = Get-StoredUserVariable 'JARVIS_BACKEND'
    if (-not $stored) { $stored = $env:JARVIS_BACKEND }
    if ($stored) {
        $BackendPath = "$stored".Trim()
        Ok "using the folder saved by install-backend.ps1:"
        Say "          $BackendPath"
    }
}
if (-not $BackendPath) {
    Bad "No backend folder is known, and none was given."
    if (Test-Path -LiteralPath (Join-Path $RepoRoot 'jarvis-backend\jarvis_hud.py')) {
        # This repository publishes the backend (jarvis-backend\), and the
        # folder is only absent when Atlas has never been installed here - in
        # which case the install command is the right one, not this one.
        Say "  Atlas does not look installed on this PC yet. Run the install command" Cyan
        Say "  first - it copies the published folder into place and patches it:" Cyan
        Say "      powershell -ExecutionPolicy Bypass -File .\scripts\setup-jarvis.ps1" Cyan
        Say "  Then this command updates both halves from then on." Cyan
        Finish-Run 'stopped'
    }
    Say "  Tell this PC once where jarvis_hud.py lives (one line, changes nothing" Cyan
    Say "  inside the folder), then run this again:" Cyan
    Say "      powershell -ExecutionPolicy Bypass -File .\scripts\install-backend.ps1 -BackendPath `"D:\your\backend\folder`"" Cyan
    Say "  Or name it on this command: ... update-jarvis.ps1 -BackendPath `"D:\your\backend\folder`"" Cyan
    Finish-Run 'stopped'
}
if (-not (Test-Path -LiteralPath $BackendPath)) {
    Bad "There is no folder at: $BackendPath"
    Finish-Run 'stopped'
}
if (-not (Test-Path -LiteralPath (Join-Path $BackendPath 'jarvis_hud.py'))) {
    Bad "That folder has no jarvis_hud.py in it, so it is not the backend folder:"
    Say "          $BackendPath" Red
    Say "  docs\INSTALL.md step 1.3 says which folder is the one." Cyan
    Finish-Run 'stopped'
}
$BackendPath = (Resolve-Path -LiteralPath $BackendPath).Path
Ok "backend: $BackendPath"
Ok "repository: $RepoRoot"

# A log of this run, beside apply-patches.ps1's own logs. -Print writes nothing
# anywhere, so it does not start one.
if (-not $Print) {
    try {
        $logDir = Join-Path $BackendPath '_jarvis-logs'
        New-Item -ItemType Directory -Force -Path $logDir | Out-Null
        $script:RunLog = Join-Path $logDir "update-jarvis-$Stamp.txt"
        $script:ChildLog = Join-Path $logDir "update-jarvis-$Stamp-children.txt"
        Start-Transcript -LiteralPath $script:RunLog -Append | Out-Null
    } catch {
        $script:RunLog = $null
    }
}
if ($Print) {
    Say ""
    Say "  -Print: this run will report the plan and change nothing." Yellow
}

# --- 1b. the deploy route, when this backend is deploy-managed ------------------
#
# A backend the deploy tool has sealed carries DEPLOY-MANIFEST beside VERSION.
# Such an install is updated by tools\update_backend.py, which runs the same
# patcher and then proves the bounded checks at a chosen pace - so THIS script
# hands the BACKEND half to that tool, then does the desktop half itself. It only
# ends "done" when both halves are on the same version. A patch-only backend
# (no manifest: the ordinary case) carries on exactly as it always did.
#
# This runs before anything patching-shaped, and before the git pull below: the
# deploy tool pins the release commit itself (DEF-099), so there is nothing for
# this folder to pull first.
#
# THE RELEASE COMMIT IS VERIFIED BY THE TOOL, NEVER TAKEN ON TRUST HERE. This
# script passes no --ref (the developer-only escape), adds no pin of its own and
# does not decide which commit is safe: tools\update_backend.py verifies the
# published manifest's source_signature against the pinned minisign key and
# checks out only the commit that proves. A pin in the environment is at most a
# hint and must match that verified manifest; the phone's helper also passes the
# signed record, which the tool checks again. So the documented manual command
# is protected before any checkout or execution.
if (-not $SkipPatches) {
    $deployManifest = Join-Path $BackendPath 'DEPLOY-MANIFEST'
    $deployVersion  = Join-Path $BackendPath 'VERSION'
    $deployTool     = Join-Path $RepoRoot 'tools\update_backend.py'
    if ((Test-Path -LiteralPath $deployManifest -PathType Leaf) -and
        (Test-Path -LiteralPath $deployVersion -PathType Leaf)) {
        Info "route: tools\update_backend.py (found DEPLOY-MANIFEST beside VERSION)"
        if ($Print) {
            Info "would run: py -3 -B `"$deployTool`" --repo `"$RepoRoot`" --backend `"$BackendPath`" --mode responsive"
            Finish-Run 'print'
        }
        # 2026-12-11: this used to need the `py` launcher on PATH and stopped
        # without it - which is what the owner's PC did when an update was
        # started from inside Atlas (the app's own process has a thinner PATH
        # than a terminal). Find-Python tries py -3, python and python3, RUNS
        # each, and hands back the interpreter's full path. -B still keeps
        # Python from writing __pycache__ into the repository folder.
        $py = Find-Python
        if (-not $py) {
            Bad "no working Python was found (tried py -3, python, python3), so tools\update_backend.py cannot be run"
            Add-Problem 'the backend is deploy-managed, but no working Python was found to run tools\update_backend.py'
            Finish-Run 'stopped'
        }
        Info "python: $($py.Exe) (found via $($py.Via))"
        Say ""
        # No --ref and no manifest override: the tool verifies the release's
        # signed source record before it checks out or runs anything.
        $code = Invoke-NativeLogged $py.Exe @('-u', '-B', $deployTool, '--repo', $RepoRoot, '--backend', $BackendPath, '--mode', 'responsive') -LogTo $script:ChildLog
        Say ""
        if ($code -ne 0) {
            Bad "tools\update_backend.py exited $code - read its own screen above"
            if (-not $SkipDesktop) { Warn "the desktop app was not touched, because the backend half did not finish" }
            if ($script:RunLog) {
                Write-Host "Log of this run: $($script:RunLog)" -ForegroundColor Gray
            }
            # Finish-Run would end with 1 whatever the tool said; a caller has to
            # be able to tell this tool's refusal (2) from a failure (1), so this
            # route ends with the tool's own code after the same log scrub.
            $undone = @($script:NativeOutput | Where-Object { "$_" -like 'UNDO: *' }) | Select-Object -Last 1
            Protect-LogFiles
            # Last on purpose: the phone's status shows the last line.
            if ($undone) { Write-Host (Scrub-LogLine ([string]$undone)) }
            exit $code
        }
        Ok "the backend was updated by tools\update_backend.py"
        $script:Changed = $true

        # --- the desktop half ---------------------------------------------
        # It used to be skipped here (measured 2026-12-24: backend 0.2.1029,
        # app still 0.2.1027, reported done). "Done" now means both match.
        if ($SkipDesktop) {
            Warn "the desktop app was left alone (-SkipDesktop)"
            $script:DesktopState = 'skipped'
            Finish-Run 'done'
        }
        $want = ([string](Get-Content -LiteralPath $deployVersion -Raw)).Trim()
        $have = Get-InstalledDesktop
        if ($have -and $have.Version -eq $want) {
            # The same number is not proof. When the backend tool cannot read
            # the published release it deploys the newest code and keeps the
            # OLD number (measured 2026-12-27: HTTP 404, "ALL DONE", app never
            # updated). So ask what is published before calling this done.
            $newest = $null
            if (-not $FromSource) { $newest = Get-DesktopRelease (Get-UpdateEndpoint $RepoRoot) }
            if (-not $FromSource -and -not $newest) {
                $script:DesktopState = 'failed'
                Add-Problem "NOT CHECKED: the backend and the desktop app both say $want, but the published release could not be read, so there may be a newer one. Run this again in a few minutes."
                Finish-Run 'done'
            }
            $older = $false
            if ($newest) {
                try { $older = [version]"$($newest.Version)" -gt [version]$want } catch { $older = $false }
            }
            if (-not $older) {
                Ok "the desktop app is already $want, the same as the backend"
                $script:DesktopState = 'done'
                Finish-Run 'done'
            }
            Warn "version $($newest.Version) is published, newer than $want, so the desktop app is updated"
        }
        Step 5 $Total 'Updating the desktop app'
        # Only the published installer: this folder may be older than the
        # release the backend just came from, so building here could go back.
        # It is looked for BEFORE the app is closed, so a PC that lost its
        # connection keeps its app open instead of closing it for nothing.
        $release = $null
        if (-not $FromSource) {
            $release = Get-DesktopRelease (Get-UpdateEndpoint $RepoRoot)
            if (-not $release) { Bad "no published desktop installer was found (or GitHub was not reachable), so the app was left as it is" }
        }
        $canInstall = [bool]($FromSource -or $release)
        $app = $null
        if ($canInstall) { $app = Get-DesktopApp }
        $wasRunning = [bool]$app
        if ($app -and $Force) {
            try { Stop-Process -Id $app.Id -Force -ErrorAction Stop; Ok "closed the desktop app" }
            catch { Bad "could not close the desktop app: $($_.Exception.Message)" }
            Start-Sleep -Seconds 2
        } elseif ($app) {
            Say "  Please close the desktop app now (tray icon, then 'Quit Atlas')." Yellow
            Say "  Waiting up to 90 seconds for that..." Yellow
            $deadline = (Get-Date).AddSeconds(90)
            while ((Get-DesktopApp) -and (Get-Date) -lt $deadline) { Start-Sleep -Seconds 3 }
        }
        $desktopDone = $false
        if (-not $canInstall) {
            # Said above.
        } elseif (Get-DesktopApp) {
            Bad "the desktop app is still running, so it was not updated"
        } elseif ($FromSource) {
            $desktopDone = Build-AndInstallDesktop $RepoRoot
        } else {
            $desktopDone = Install-DesktopFromRelease $release $RepoRoot
        }
        $now = Get-InstalledDesktop
        if ($now -and $now.Exe -and ($wasRunning -or $desktopDone)) {
            try { Start-DesktopApp $now.Exe; Ok "started the desktop app" }
            catch { Warn "the desktop app could not be started automatically: $($_.Exception.Message)" }
        }
        $nowVersion = if ($now -and $now.Version) { $now.Version } else { 'unknown' }
        if ($desktopDone -and $nowVersion -eq $want) {
            Ok "both halves are on $want"
            $script:DesktopState = 'done'
        } elseif ($desktopDone -and $release -and $nowVersion -eq "$($release.Version)") {
            # A newer release was published between the two halves.
            $script:DesktopState = 'failed'
            Add-Problem "HALF DONE: the desktop app is on the newer $nowVersion and the backend is on $want. Restart Atlas and it finishes the backend."
        } else {
            $script:DesktopState = 'failed'
            Add-Problem "HALF DONE: the backend is on $want, but the desktop app was not updated (it is $nowVersion). Press Update on the PC, or run this again."
        }
        Finish-Run 'done'
    }
    Info "route: scripts\apply-patches.ps1 (no DEPLOY-MANIFEST beside VERSION)"
}

# --- 2. the newest code --------------------------------------------------------
Step 2 $Total 'Getting the newest code'

# The scripts and patches that DO the update come from this folder. When it is
# a git checkout, pulling is the newest copy of them; an unzipped download has
# no git history, and this script will not fetch and run a source archive it
# cannot verify - the code already in the folder is used. Either way this only
# reads - the folder you are in is never rewritten.
$SourceRoot = $RepoRoot
$isGit = Test-Path -LiteralPath (Join-Path $RepoRoot '.git')
if ($isGit -and (Get-Command git -ErrorAction SilentlyContinue)) {
    # Is there anywhere to pull FROM? A branch made on this PC - which is what a
    # first install is run from - has no upstream, and `git pull` then answers
    # with three lines about tracking information. A real first install showed
    # exactly that, and it reads like a failure. Asked about first, so the plain
    # answer replaces git's.
    $upstream = ''
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { $up = @(& git -C $RepoRoot rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>$null) } finally { $ErrorActionPreference = $prevEap }
    if ($up -and $up.Count -gt 0) { $upstream = "$($up[0])".Trim() }
    if ($env:JARVIS_UPDATE_RELEASE_COMMIT) {
        # Atlas started this run for one release whose signature it checked, and
        # has already moved the folder there. Pulling would run unchecked code;
        # the backend tool checks the signed record again before it uses it.
        Info "this run is for one checked release, so nothing is pulled"
    } elseif (-not $upstream) {
        Info "this branch has no remote to pull from (it was made on this PC), so the"
        Info "code already in this folder is used"
    } elseif ($Print) {
        Info "would run: git pull (in $RepoRoot)"
    } else {
        Info "git pull (the code in this folder is what patches your backend)"
        $code = Invoke-NativeLogged 'git' @('-C', $RepoRoot, 'pull', '--ff-only') -LogTo $script:ChildLog
        if ($code -ne 0) {
            Warn "git pull did not finish cleanly, so the code already in this folder is used"
            Info "that is what happens on a branch with local changes, or with no network"
        } else {
            Ok "this folder is up to date"
            # A git pull does rewrite files in this folder, so a run that stops
            # later must not claim nothing was touched.
            $script:Changed = $true
            Add-Note "this run updated the repository folder with git pull (your backend and apps were not touched by that)"
        }
    }
} elseif ($isGit) {
    Warn "this folder is a git checkout but git is not installed, so it cannot be updated"
    Info "winget install Git.Git -e    (then open a NEW PowerShell window)"
} else {
    # An unzipped download: no git, and no signature-checked way to fetch a
    # newer source archive from here. Downloading main.zip and running its
    # patcher would execute code this script cannot verify, so it is not done
    # (security audit, 2026-10-18: supply chain H-2). The code already on disk
    # is used; the owner gets a plain instruction for getting newer patches.
    Warn "this folder was unzipped rather than cloned, so there is no git history to pull"
    Info "the code already here is used. To get newer patches, download the repository"
    Info "again (or clone it), then run this script from that copy."
}

$apply = Join-Path $SourceRoot 'scripts\apply-patches.ps1'
if (-not $SkipPatches -and -not (Test-Path -LiteralPath $apply)) {
    Bad "there is no scripts\apply-patches.ps1 in the copy to patch from: $SourceRoot"
    Finish-Run 'stopped'
}

# --- 3. nothing may be using the backend while it is patched -------------------
Step 3 $Total 'Closing Atlas'

$app = Get-DesktopApp
$running = @(Get-RunningBackend $BackendPath)
# Read once, here, because the answer decides whether the app is started again
# at the end - and by then this detection has already been re-run and found
# nothing running.
$script:AppWasRunning = [bool]$app

if ($app) { Ok "the desktop app is running (it will be closed, then started again)" }
if ($running.Count -eq 0 -and -not $app) { Ok "nothing is using the backend" }
# A Python program that would not say what it is running cannot be judged: say
# so rather than reading it as "not Atlas".
if ($script:UnreadablePython.Count -gt 0) {
    Warn "$($script:UnreadablePython.Count) Python program(s) would not say what they are running (pid $($script:UnreadablePython -join ', ')). If one of them is Atlas, this check cannot see it."
}

if ($Print) {
    if ($app) { Info "would close the desktop app and any Atlas it started" }
    if ($running.Count -gt 0) { foreach ($r in $running) { Info "would close $($r.What)" } }
} elseif ($app -or $running.Count -gt 0) {
    if ($Force) {
        foreach ($r in $running) {
            try { Stop-Process -Id $r.Id -Force -ErrorAction Stop; Ok "closed $($r.What)" }
            catch { Bad "could not close $($r.What): $($_.Exception.Message)" }
        }
        if ($app) {
            try { Stop-Process -Id $app.Id -Force -ErrorAction Stop; Ok "closed the desktop app" }
            catch { Bad "could not close the desktop app: $($_.Exception.Message)" }
        }
        Start-Sleep -Seconds 2
    } else {
        # Closing it FOR the owner would kill whatever answer was in flight, so
        # this waits instead - and it waits before anything has been changed,
        # which is why stopping here is free.
        Say ""
        Say "  Atlas has to be closed while the update is applied - it holds the files" Yellow
        Say "  the patches change. Please close it now:" Yellow
        # What was FOUND, named one by one. The old wording printed the desktop
        # app line only when the app process existed, so a run that found only a
        # left-behind python window printed "Please close it now:" followed by a
        # bare line starting with "or" - which reads like a missing sentence.
        if ($app) { Say "      the desktop app: right-click its tray icon, then 'Quit Atlas'" Yellow }
        foreach ($r in $running) {
            Say "      $($r.What) - close the window that started it, or end that process" Yellow
        }
        Say "  Waiting up to 90 seconds for that..." Yellow
        $deadline = (Get-Date).AddSeconds(90)
        while ((Get-Date) -lt $deadline) {
            Start-Sleep -Seconds 3
            $app = Get-DesktopApp
            $running = @(Get-RunningBackend $BackendPath)
            if (-not $app -and $running.Count -eq 0) { break }
        }
        if ($app -or $running.Count -gt 0) {
            Bad "Atlas is still running, so the update has not started."
            if ($app) { Say "          the desktop app is still running" Red }
            foreach ($r in $running) { Say "          $($r.What)" Red }
            Say "  Close it, then run this command again. Or add  -Force  and this will" Cyan
            Say "  close it for you (anything it was doing at that moment is cut off)." Cyan
            Add-Problem 'Atlas was still running, so the update did not start.'
            Finish-Run 'stopped'
        }
        Ok "closed - carrying on"
    }
    $app = Get-DesktopApp
    $running = @(Get-RunningBackend $BackendPath)
    if ($app -or $running.Count -gt 0) {
        Bad "something is still using the backend folder after closing:"
        if ($app) { Say "          the desktop app is still running" Red }
        foreach ($r in $running) { Say "          $($r.What)" Red }
        Add-Problem 'Something was still using the backend folder, so the update did not start.'
        Finish-Run 'stopped'
    }
}

# --- 4. patch the backend ------------------------------------------------------
Step 4 $Total 'Patching the backend'

$applyArgs = @('-BackendPath', $BackendPath)
if ($SkipTests) { $applyArgs += '-SkipTests' }

if ($SkipPatches) {
    # Only scripts\setup-jarvis.ps1 uses this: it ran apply-patches.ps1 itself a
    # moment ago and calls this script for the desktop half, so the patcher is
    # not run a second time - a second run rehearses all 121 patches again for
    # no new information.
    Warn "the backend was left as it is (-SkipPatches): apply-patches.ps1 is not run here"
} elseif ($Print) {
    Info "would run: powershell -ExecutionPolicy Bypass -File `"$apply`" $($applyArgs -join ' ')"
    Info "apply-patches.ps1 rehearses every patch on a copy first, backs your files up,"
    Info "and changes nothing at all if any patch would not apply."
} else {
    Info "running apply-patches.ps1 (it rehearses every patch on a copy first)"
    Say ""
    # From here on this run may have changed the backend's files, and that has
    # to be said even when the patcher exits non-zero - which is the ORDINARY
    # case of "every patch went on, then a test suite failed" (apply-patches.ps1
    # applies first and tests afterwards). Setting this only on success is how
    # the closing screen came to say "Nothing on your PC was changed" about a
    # backend that had just been patched.
    $script:Changed = $true
    $code = Invoke-NativeLogged 'powershell' (@('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $apply) + $applyArgs) -LogTo $script:ChildLog
    Say ""
    if ($code -ne 0) {
        # The desktop app is NOT touched: it is a client of this backend, and
        # updating it against a backend that just failed would be the one
        # combination that cannot work.
        Bad "apply-patches.ps1 exited $code - read its own last screen above"
        Info "that can mean two different things, and its own screen says which: it"
        Info "refused and changed nothing, or it put the patches on and a test failed."
        Info "Do not start Atlas until that screen has been read; if it says the files"
        Info "may be half updated, paste the restore line it printed."
        Add-Problem "the backend update did not finish cleanly (apply-patches.ps1 exited $code) - its own screen above says whether any file was changed"
        Restart-AppIfWeClosedIt
        Finish-Run
    }
    Ok "the backend was patched (details and the log are in apply-patches.ps1's own output)"
}

# --- 5. the desktop app --------------------------------------------------------
Step 5 $Total 'Updating the desktop app'

$installed = Get-InstalledDesktop
if ($installed) {
    if ($installed.Version) { Ok "desktop app installed: version $($installed.Version) ($($installed.Where))" }
    else { Ok "desktop app found ($($installed.Where))" }
} else {
    Warn "the desktop app does not look installed on this PC"
}

$desktopDone = $false
if ($SkipDesktop) {
    Warn "the desktop app was left alone (-SkipDesktop)"
    $script:DesktopState = 'skipped'
} else {
    $release = $null
    if ($FromSource) {
        Warn "building from this folder (-FromSource), so the published installer is not used"
    } else {
        $endpoint = Get-UpdateEndpoint $RepoRoot
        if (-not $endpoint) {
            Warn "this repository's copy of the desktop app names no update address"
        } else {
            if ($Print) {
                # Said out loud, because it is the one thing a plan run does over
                # the network: -Print changes nothing, but it does read this one
                # small file so the plan can say which route it would take.
                Info "asking the release page for the newest desktop version (a read, not a download)"
            }
            $release = Get-DesktopRelease $endpoint
            if (-not $release) {
                Warn "no published desktop installer was found (or GitHub was not reachable)"
                Info "that is normal before the update signing key is set up - see docs\INSTALL.md,"
                Info "'The desktop installer, and the update signing key'"
            } else {
                Ok "published desktop version: $($release.Version)"
                # Which route, and why, is decided by commit ancestry and the
                # working tree - see Get-LocalVsRelease.
                # Only a folder that has moved PAST the release, or that has
                # uncommitted work on top of it (while ON or BEHIND the
                # release), keeps its own build; a CLEAN folder standing ON the
                # release's commit installs the signed release, because that
                # release is exactly this code - and so does a CLEAN folder
                # behind it, which is the ordinary update path.
                if ($release.Commit) {
                    $where = Get-LocalVsRelease $RepoRoot $release.Commit
                    if ($where -eq 'dirty') {
                        Warn "this folder is at the released commit $($release.Commit), but it has uncommitted"
                        Info "changes on top of it - so this is not the released code, and using the release"
                        Info "would replace those changes. Building this folder instead, so they are kept"
                        $release = $null
                    } elseif ($where -eq 'release-ahead-dirty') {
                        Warn "this folder is behind the released code, but it has uncommitted changes -"
                        Info "installing the release would replace those changes. Building this folder instead,"
                        Info "so they are kept"
                        $release = $null
                    } elseif ($where -eq 'published-ahead') {
                        Info "this folder has newer published code than version $($release.Version), and"
                        Info "nothing of your own - installing the signed release"
                    } elseif ($where -eq 'local-ahead') {
                        Info "this folder has moved past $($release.Commit) (your own build of newer"
                        Info "code), so installing that release over it would go backwards - building instead"
                        $release = $null
                    } elseif ($where -eq 'same') {
                        Info "this folder is at the released commit $($release.Commit), so the signed"
                        Info "release is exactly this code - using it instead of rebuilding"
                    } elseif ($where -eq 'unknown') {
                        # The comparison needs git history. An unzipped download
                        # has none, and two unrelated histories cannot be
                        # compared at all. Saying so is the difference between
                        # "this release is newer" and "I cannot tell" - and a
                        # folder holding newer code than the release would
                        # otherwise be quietly replaced by it.
                        Warn "this folder is not a git checkout, or shares no history with the release, so I"
                        Info "cannot tell whether it is newer than published version $($release.Version). Installing"
                        Info "the published one; add -FromSource to build this folder's own copy instead"
                    }
                }
            }
        }
    }

    if ($FromSource -or -not $release) {
        $desktopDone = Build-AndInstallDesktop $RepoRoot -DryRun:$Print
    } else {
        $desktopDone = Install-DesktopFromRelease $release $RepoRoot -DryRun:$Print
    }
    if (-not $Print) {
        if ($desktopDone) {
            $script:Changed = $true
            $script:DesktopState = 'done'
        } else {
            $script:DesktopState = 'failed'
            Add-Note 'the desktop app was NOT updated - the backend was. Read the lines above.'
        }
    }
}

# --- 6. start it again, and check it -------------------------------------------
Step 6 $Total 'Starting Atlas and checking it'

if ($Print) {
    if ($script:AppWasRunning -or $installed) { Info "would start the desktop app again" }
    if ($NoCheck) { Info "would not wait for Atlas or run the live check (-NoCheck)" }
    else { Info "would wait for Atlas to answer, then run backend\selftest.py --preflight" }
} else {
    $started = $false
    # Re-read, rather than deciding from the version read before the install: on
    # a FIRST install the app did not exist then, so `$installed` is $null and
    # this branch used to be skipped - the app was installed and never started.
    $again = Get-InstalledDesktop
    if ($script:AppWasRunning -or ($desktopDone -and $again)) {
        if ($again -and $again.Exe) {
            try {
                Start-DesktopApp $again.Exe
                $started = $true
                Ok "started the desktop app"
            } catch {
                Warn "the desktop app could not be started automatically: $($_.Exception.Message)"
            }
        }
    }
    if (-not $started) {
        if ($again -and $again.Exe) {
            Info "start it with: `"$($again.Exe)`""
        } else {
            Info "start Jarvis Desktop from the Start menu (tray icon, then 'Show or hide the Atlas bar')"
        }
    }

    if ($NoCheck) {
        # Nothing is going to look at the backend, so there is no reason to sit
        # here for 45 seconds waiting for it to answer.
        Warn "the live check was skipped (-NoCheck), so this did not wait for Atlas to answer"
    } else {
        if (Wait-BackendUp -Seconds 45) {
            Ok "Atlas is answering on this PC"
        } else {
            Warn "Atlas is not answering on 127.0.0.1:4719 yet"
            Info "the desktop app starts it when 'Let Jarvis Desktop start and stop Atlas' is on;"
            Info "docs\INSTALL.md step 1.8 starts it by hand"
        }
        $py = Find-Python
        $selftest = Join-Path $SourceRoot 'backend\selftest.py'
        if (-not $py) {
            Warn "no working Python was found, so the live check was not run"
        } elseif (-not (Test-Path -LiteralPath $selftest)) {
            Warn "backend\selftest.py was not found, so the live check was not run"
        } else {
            Say ""
            Say "Running the live check (it changes nothing). It ends with 'N pass, N fail, N warn'." Cyan
            Say ""
            $env:JARVIS_BACKEND = $BackendPath
            $env:PYTHONIOENCODING = 'utf-8'
            $preflightOut = $null
            if ($script:RunLog) {
                $preflightOut = Join-Path (Split-Path -Parent $script:RunLog) "preflight-$Stamp.txt"
            }
            $prev = $ErrorActionPreference
            $ErrorActionPreference = 'Continue'
            try {
                if ($preflightOut) {
                    & $py.Exe $selftest --preflight 2>&1 | Tee-Object -FilePath $preflightOut
                } else {
                    & $py.Exe $selftest --preflight 2>&1
                }
                $code = $LASTEXITCODE
            } finally {
                $ErrorActionPreference = $prev
            }
            if ($preflightOut) { Protect-LogFile $preflightOut }
            if ($preflightOut) { Info "the check's output is saved in: $preflightOut" }
            if ($code -ne 0) {
                Add-Note "the live check above reported failures (exit $code). The update itself finished; each FAIL line says what to do."
            } else {
                Ok "the live check finished with no failures"
            }
        }
    }
}

if ($Print) { Finish-Run 'print' } else { Finish-Run 'done' }
