# hide-lane-window.ps1 - stop the owners' Ollama lane tasks showing a PowerShell window.
#
# THE OWNER'S QUESTION, 2026-10-28: "why does a powershell open automatically?
# is that necessary? can it be done behind the scenes".
#
# WHAT IT REALLY IS. Not a Jarvis window. This PC's two Ollama lanes are two
# Windows logon tasks (`Jarvis Ollama - Everyday model (RTX 2060)` and
# `Jarvis Ollama - Coding model (RTX 2080 Super)`), and each task's action is
# `powershell.exe -NoProfile -NoLogo -NonInteractive -ExecutionPolicy Bypass
#  -File "%LOCALAPPDATA%\JarvisOllama\start-lane.ps1" -Lane ... -Port ...`.
# Task Scheduler runs an interactive task's console program in the owner's own
# session, so that console is a real, visible window: at every logon, and every
# time Jarvis restarts a lane that died (`jarvis_model_lanes.py` runs
# `schtasks /run /tn <name>`, and the task's own action is what draws the
# window). Measured on this PC on 2026-10-28, with the app's own backend child
# correctly hidden (`proctree.rs` passes CREATE_NO_WINDOW):
#
#   powershell.exe -NoProfile -NoLogo -NonInteractive -ExecutionPolicy Bypass
#     -File "C:\Users\...\JarvisOllama\start-lane.ps1" ...
#   parent: svchost.exe (the Task Scheduler service)
#   task:   "Jarvis Ollama - Everyday model (RTX 2060)", LogonType=Interactive
#
# WHY A SCRIPT RATHER THAN A CODE CHANGE. Nothing in this repository starts
# that process: the task and its command line live in Windows, not here, and
# `jarvis_model_lanes.py` deliberately runs the OWNER'S OWN task rather than
# building a command line of its own. So the window is hidden where it is
# drawn - in the task's action - and this script is the one-time fix. It does
# not start, stop or restart a lane, and it does not touch `start-lane.ps1`.
#
# HOW TO USE IT. One line, in a normal PowerShell window (no administrator
# needed; these are the owner's own tasks):
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\hide-lane-window.ps1 -Check
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\hide-lane-window.ps1 -Apply
#
# `-Check` (the default) writes NOTHING and prints what each task would say.
# `-Apply` makes the task start its PowerShell with NO window (below), backs the
# original task up first, and reads it back afterwards. `-Show` puts the
# ordinary visible window back (for watching a lane start while fixing a
# problem). `-Undo` puts the newest backup back. Nothing else about the task
# changes: same PowerShell, same arguments, same triggers, same "only when the
# user is logged on" principal, so `jarvis_model_lanes.task_running()` still
# sees it running.
#
# WHAT "NO WINDOW" IS (2026-12-14). The owner, again: "two powershell windows
# always open when i restart my computer. i want this to not be visible". The
# first version of this script only added `-WindowStyle Hidden`, and that is
# reliably enough on Windows 11: PowerShell hides a window that has already been
# drawn, so it can flash at every logon, and where Windows Terminal is the
# default terminal the console can be handed to Terminal, whose window the flag
# does not hide. (Neither is measured on the owner's PC; both are the known
# behaviour of the flag, and the reason not to rely on it.) So `-Apply` now runs the task's PowerShell through
# Windows' own console host with no window at all:
#
#   %SystemRoot%\System32\conhost.exe --headless <powershell> -WindowStyle Hidden <the same arguments>
#
# `conhost.exe` ships with Windows (nothing is installed), `--headless` gives
# the program a console that is never drawn, and conhost stays running exactly
# as long as the PowerShell inside it, so Task Scheduler's "Running" still
# means the lane is up. A PC with no conhost.exe gets the older
# `-WindowStyle Hidden` form instead, and says so. A task already in the older
# form is moved to the windowless one.
#
# WHO RUNS IT (2026-12-14). The owner runs it whenever he likes, and since this
# date Atlas's own backend update runs it too (`tools/update_backend.py`, its
# `MODEL WINDOWS:` line), with `-Apply` unless the desktop's "Show the model
# servers' windows" switch is on, in which case `-Show`. The desktop's switch
# also runs it at once. Before this date nothing in the repository ran it
# (`decisions.d/2026-12-14-atlas-hides-the-model-server-windows.md` says why
# that changed).
#
# WHAT IS LOST. The window was the only place `start-lane.ps1`'s output showed.
# That output already goes to a log file (`%LOCALAPPDATA%\JarvisOllama\logs\
# main.log` and `coding.log`, the same files `health.ps1` reads), so a failure
# is still diagnosable after this; what goes away is the live scrollback. If a
# lane ever fails to start, read that log - and `-Undo` restores the window if
# watching it is what is wanted.
#
# PowerShell 5.1 runs this (the owner's PC has 5.1): nothing here uses a
# PowerShell 7-only spelling - no null-coalescing operator, no null-conditional
# access, and `$IsWindows` is read only behind a version guard.

[CmdletBinding()]
param(
    [switch]$Check,
    [switch]$Apply,
    [switch]$Show,
    [switch]$Undo
)

$ErrorActionPreference = 'Stop'

$Prefix     = 'Jarvis Ollama'
$BackupRoot = Join-Path $env:LOCALAPPDATA 'JarvisOllama\lane-window-backup'
$Hidden     = '-WindowStyle Hidden'
$Headless   = '--headless'

function Say([string]$m) { Write-Output $m }

$picked = 0
foreach ($one in @($Apply, $Show, $Undo)) { if ($one) { $picked = $picked + 1 } }
if ($picked -gt 1) {
    Say 'Give only one of -Apply, -Show or -Undo. Nothing was changed.'
    exit 2
}
# No switch at all is the same as -Check: the safe direction is the default.
$write = ([bool]$Apply) -or ([bool]$Show)
$restore = [bool]$Undo
# What a write turns each task into: 'windowless' (-Apply) or 'visible' (-Show).
$want = 'windowless'
if ($Show) { $want = 'visible' }

if (-not $IsWindows -and $PSVersionTable.PSVersion.Major -ge 6) {
    Say 'This is not Windows: there are no Task Scheduler tasks to look at here. Nothing was changed.'
    exit 0
}
$tasksModule = Get-Module -ListAvailable -Name ScheduledTasks
if (-not $tasksModule) {
    Say 'This PC has no ScheduledTasks module, so its tasks cannot be read. Nothing was changed.'
    exit 2
}
Import-Module ScheduledTasks -ErrorAction Stop

# Windows' own console host. `--headless` gives the program a console that is
# never drawn. Missing only on a very old Windows; then -Apply falls back.
$Conhost = Join-Path $env:SystemRoot 'System32\conhost.exe'
$HaveConhost = Test-Path $Conhost

function Lane-Tasks {
    Get-ScheduledTask -TaskName ($Prefix + '*') -ErrorAction SilentlyContinue
}

function Safe-Name([string]$name) {
    return ($name -replace '[^A-Za-z0-9 ._-]', '_')
}

function Is-PowerShell([string]$exe) {
    return ($exe -match '(?i)(^|\\)(powershell|pwsh)(\.exe)?"?$')
}

function Quote-Exe([string]$exe) {
    if ($exe -match '\s' -and $exe -notmatch '^".*"$') { return '"' + $exe + '"' }
    return $exe
}

function Strip-Hidden([string]$arguments) {
    # Only the exact flag this script adds is removed; anything else stays.
    $out = $arguments -replace '(?i)(^|\s)-WindowStyle\s+Hidden(?=\s|$)', ' '
    return $out.Trim()
}

# One task's PowerShell action, read into its parts. A separate variable rather
# than a return value, because every line this script prints is also
# Write-Output (so a run can be pasted into a file and still read), and a
# function that prints AND returns would hand the caller an array of both.
#   form  : 'visible' | 'hidden-flag' | 'windowless' | 'refused' | 'other'
#   ps    : the PowerShell the task runs (inside conhost or not)
#   args  : that PowerShell's arguments, WITHOUT the hiding flag
#   action: the Task Scheduler action object it came from
$script:lane = $null

function Read-Lane($task) {
    $found = $null
    foreach ($a in $task.Actions) {
        $exe = "$($a.Execute)".Trim()
        $arg = "$($a.Arguments)"
        if (Is-PowerShell $exe) {
            $found = @{ action = $a; ps = $exe.Trim('"'); args = $arg; wrapped = $false }
        } elseif ($exe -match '(?i)(^|\\)conhost(\.exe)?"?$' -and $arg -match '(?i)^\s*--headless\s+("[^"]+"|\S+)\s*(.*)$') {
            $inner = $Matches[1].Trim('"')
            if (Is-PowerShell $inner) {
                $found = @{ action = $a; ps = $inner; args = $Matches[2]; wrapped = $true }
            }
        }
    }
    if (-not $found) {
        $script:lane = @{ form = 'other' }
        return
    }
    $arguments = "$($found.args)"
    if ($found.wrapped) {
        $found['form'] = 'windowless'
    } elseif ($arguments -match '(?i)-WindowStyle\s+Hidden(\s|$)') {
        $found['form'] = 'hidden-flag'
    } elseif ($arguments -match '(?i)-WindowStyle') {
        $found['form'] = 'refused'
    } else {
        $found['form'] = 'visible'
    }
    $found['args'] = Strip-Hidden $arguments
    $script:lane = $found
}

function Show-Task($task) {
    Read-Lane $task
    Say ("  task      : {0}  [{1}]" -f $task.TaskName, $task.State)
    switch ($script:lane.form) {
        'other' {
            Say '  action    : not PowerShell - this script leaves it alone.'
        }
        'refused' {
            Say ("  program   : {0}" -f $script:lane.ps)
            Say '  window    : a DIFFERENT -WindowStyle is set on purpose. Refusing to guess; nothing was changed.'
        }
        'windowless' {
            Say ("  program   : {0} inside conhost.exe {1}" -f $script:lane.ps, $Headless)
            Say ("  arguments : {0}" -f $script:lane.args)
            Say '  window    : NONE - it runs with no window at all.'
        }
        'hidden-flag' {
            Say ("  program   : {0}" -f $script:lane.ps)
            Say ("  arguments : {0} {1}" -f $Hidden, $script:lane.args)
            Say '  window    : asked to hide, which can still flash or leave a Terminal window at logon.'
        }
        default {
            Say ("  program   : {0}" -f $script:lane.ps)
            Say ("  arguments : {0}" -f $script:lane.args)
            Say '  window    : VISIBLE - Task Scheduler runs this console program in your session.'
        }
    }
}

# True when the task is already what a write would make it.
function Is-Done([string]$form) {
    if ($want -eq 'visible') { return ($form -eq 'visible') }
    if ($HaveConhost) { return ($form -eq 'windowless') }
    return ($form -eq 'windowless' -or $form -eq 'hidden-flag')
}

if ($restore) {
    if (-not (Test-Path $BackupRoot)) {
        Say "No backups under $BackupRoot. Nothing was restored."
        exit 2
    }
    $newest = Get-ChildItem $BackupRoot -Directory | Sort-Object Name -Descending | Select-Object -First 1
    if (-not $newest) {
        Say "No backups under $BackupRoot. Nothing was restored."
        exit 2
    }
    Say ("Restoring the tasks saved in {0}" -f $newest.FullName)
    $files = Get-ChildItem $newest.FullName -Filter '*.xml'
    if (-not $files) {
        Say 'That backup folder holds no task files. Nothing was restored.'
        exit 2
    }
    foreach ($file in $files) {
        $name = [System.IO.Path]::GetFileNameWithoutExtension($file.Name)
        try {
            $xml = Get-Content $file.FullName -Raw
            Register-ScheduledTask -TaskName $name -Xml $xml -Force | Out-Null
            Say ("  restored  : {0}" -f $name)
        } catch {
            Say ("  FAILED    : {0} - {1}" -f $name, $_.Exception.Message)
            exit 1
        }
    }
    Say 'Done. Start the tasks again (or log on) for the change to take effect.'
    exit 0
}

$tasks = @(Lane-Tasks)
if ($tasks.Count -eq 0) {
    Say ("No task named '{0}*' on this PC, so there is no lane window to hide." -f $Prefix)
    Say 'That is not a fault: a PC that starts Ollama another way has nothing here.'
    exit 0
}

if (-not $write) {
    Say 'CHECK ONLY - nothing here changes anything. (`-Apply` hides the windows; `-Show` brings them back.)'
    $bad = 0
    foreach ($task in $tasks) {
        Say ''
        Show-Task $task
        if ($script:lane.form -eq 'visible') { $bad = $bad + 1 }
        if ($script:lane.form -eq 'hidden-flag') { $bad = $bad + 1 }
        if ($script:lane.form -eq 'refused') { $bad = $bad + 1 }
    }
    Say ''
    if ($bad -gt 0) {
        Say ("{0} task(s) could show a window. Run this again with -Apply to run them with none." -f $bad)
    } else {
        Say 'Nothing to change.'
    }
    exit 0
}

# The backup folder is made only when a task is about to change, so an update
# that runs this every time does not leave an empty folder behind each run.
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$backupDir = Join-Path $BackupRoot $stamp

$changed = 0
foreach ($task in $tasks) {
    Say ''
    Show-Task $task
    $form = $script:lane.form
    if ($form -eq 'other' -or $form -eq 'refused') { continue }
    if (Is-Done $form) {
        Say '  change    : none needed.'
        continue
    }
    $action = $script:lane.action
    $inner = $script:lane.args

    if (-not (Test-Path $backupDir)) {
        New-Item -ItemType Directory -Path $backupDir -Force | Out-Null
        Say ("Backup folder: {0}" -f $backupDir)
    }
    $backupFile = Join-Path $backupDir ((Safe-Name $task.TaskName) + '.xml')
    try {
        Export-ScheduledTask -TaskName $task.TaskName | Set-Content -Path $backupFile -Encoding UTF8
    } catch {
        Say ("  FAILED    : could not save the original task ({0}). Nothing was changed for it." -f $_.Exception.Message)
        continue
    }
    Say ("  backup    : {0}" -f $backupFile)

    if ($want -eq 'visible') {
        $newExe = $script:lane.ps
        $newArgs = $inner
        $expect = 'visible'
    } elseif ($HaveConhost) {
        $newExe = $Conhost
        $newArgs = $Headless + ' ' + (Quote-Exe $script:lane.ps) + ' ' + $Hidden + ' ' + $inner
        $expect = 'windowless'
    } else {
        Say '  note      : this PC has no conhost.exe, so the window is only asked to hide.'
        $newExe = $script:lane.ps
        $newArgs = $Hidden + ' ' + $inner
        $expect = 'hidden-flag'
    }
    try {
        $splat = @{ Execute = $newExe; Argument = $newArgs }
        if ("$($action.WorkingDirectory)" -ne '') {
            $splat['WorkingDirectory'] = "$($action.WorkingDirectory)"
        }
        $newAction = New-ScheduledTaskAction @splat
        Set-ScheduledTask -TaskName $task.TaskName -Action $newAction | Out-Null
    } catch {
        Say ("  FAILED    : {0}. Nothing was changed for it." -f $_.Exception.Message)
        continue
    }

    # Read it BACK: the task is the authority, not the write that was asked for.
    $check = Get-ScheduledTask -TaskName $task.TaskName
    Read-Lane $check
    if ($script:lane.form -eq $expect -and $script:lane.args -eq $inner) {
        if ($expect -eq 'visible') {
            Say '  changed   : the task now shows its window again.'
        } else {
            Say '  changed   : the task now starts with no window.'
        }
        $changed = $changed + 1
    } else {
        Say ("  FAILED    : the task was written but does not read back as '{0}'. Use -Undo." -f $expect)
        exit 1
    }
}

Say ''
if ($changed -eq 0) {
    Say 'Nothing was changed.'
} elseif ($want -eq 'visible') {
    Say ("{0} task(s) changed. The next logon, and the next time Atlas restarts a lane, will show its window." -f $changed)
    Say ("To undo this: run this again with -Undo (newest backup: {0})." -f $backupDir)
} else {
    Say ("{0} task(s) changed. The next logon, and the next time Atlas restarts a lane, will not show a window." -f $changed)
    Say ("To undo this: run this again with -Undo (newest backup: {0})." -f $backupDir)
}
exit 0
