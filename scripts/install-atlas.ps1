<#
.SYNOPSIS
  Atlas on a new Windows PC in one step: look at the PC, say what it will do,
  ask once, then install what is missing, download Atlas, get the model and
  start it.

.DESCRIPTION
  docs\INSTALL.md is the long way: four programs, a git clone, three scripts
  and two model downloads, by hand. scripts\setup-jarvis.ps1 already chains the
  middle of that, but it needs the repository on disk first and needs Python
  and Ollama to be there already. This script is the missing front end. It
  needs NOTHING on the PC except Windows 11 (which has winget) and a working
  internet connection. No Git, no clone, no administrator window.

  What it does, in this order:

    1. LOOKS at the PC and changes nothing: Windows, winget, Python, Ollama,
       the graphics card and its memory, RAM, free disk space.
    2. Says in plain words what it found, which model it recommends and why,
       what it will install and how much it will download. Then ASKS once.
       -Print stops here, after the plan. Nothing is changed in -Print mode.
    3. Installs Python 3.12 and Ollama with winget, only the ones that are
       missing, for your account only.
    4. Downloads Atlas from this project's GitHub page (a zip, not a clone)
       into %LOCALAPPDATA%\Atlas\download, and unpacks it there.
    5. Downloads the model: the one it recommended for your graphics card, plus
       the older fallback model that chat and the setup script still wait for
       (about 5 GB; docs\INSTALL.md, step 4, explains why).
    6. Hands over to scripts\setup-jarvis.ps1, which puts the backend in your
       Documents folder, installs its Python packages, installs the desktop
       app from the published installer and starts Atlas.

  WHAT IT NEVER DOES. It never opens a public tunnel, never sends anything
  about your PC anywhere (the downloads go TO you; nothing is uploaded), never
  overwrites an existing backend folder or settings file (setup-jarvis.ps1
  refuses to), and never installs anything without the one question in step 2
  (or -Yes, which is that question answered in advance).

  Safe to run twice: whatever is already installed is recognised and skipped,
  and a model Ollama already has is not downloaded again.

  Honest about what has NOT been proven: this script has been parsed and its
  -Print mode run by the test suite, but a real run on a clean Windows PC has
  not been done yet. If a step fails it stops, says which one, and says that
  running it again is safe.

.PARAMETER Print
  Look and plan only. Prints what it found and every step it WOULD take.
  Nothing is installed, downloaded, written or started.

.PARAMETER Yes
  Skip the one question and go ahead. For a person who has already read the plan.

.PARAMETER Model
  Use this Ollama model instead of the one recommended for your graphics card,
  for example qwen3.5:4b.

.PARAMETER Ref
  Which version of Atlas to download: a branch name or tag on GitHub.
  Default: main.

.PARAMETER AllowUnpinned
  Install from -Ref (default main) with no fingerprint check. Without this
  switch the script installs only the newest atlas-v* release whose SHA-256
  matches the .sha256 file published beside it, and refuses otherwise.

.PARAMETER FromFolder
  Use an Atlas download that is already on this PC (the folder that holds
  scripts\ and jarvis-backend\) instead of downloading one. Mostly for testing.

.PARAMETER BackendPath
  Where the backend should live. Default: Documents\jarvis-backend under your
  own user folder.

.PARAMETER SkipModels
  Do not download any model. Atlas will not work until one is installed.

.PARAMETER SkipDesktop
  Do not install the desktop app (passed on to setup-jarvis.ps1).

.PARAMETER RunTests
  Let apply-patches.ps1 run its test suites (slow; off here by default so the
  first install is quick).

.EXAMPLE
  From PowerShell (Start menu, type PowerShell, Enter). This reads the plan
  and changes nothing:

  & ([scriptblock]::Create((Invoke-RestMethod 'https://raw.githubusercontent.com/darknight11ish/Epic-Jarvis/main/scripts/install-atlas.ps1'))) -Print

.EXAMPLE
  The same, for real:

  & ([scriptblock]::Create((Invoke-RestMethod 'https://raw.githubusercontent.com/darknight11ish/Epic-Jarvis/main/scripts/install-atlas.ps1')))

.EXAMPLE
  With the file already downloaded:

  powershell -ExecutionPolicy Bypass -File .\scripts\install-atlas.ps1 -Print
#>

[CmdletBinding()]
param(
    [switch] $Print,
    [switch] $Yes,
    [string] $Model = '',
    [string] $Ref = 'main',
    [switch] $AllowUnpinned,
    [string] $FromFolder = '',
    [string] $BackendPath = '',
    [switch] $SkipModels,
    [switch] $SkipDesktop,
    [switch] $RunTests
)

$ErrorActionPreference = 'Stop'

function Say($msg, $colour = 'Gray') { Write-Host $msg -ForegroundColor $colour }
function Title($msg) { Say ""; Say $msg White }
function Step($n, $msg) { Say ""; Say "  [$n/6] $msg" Cyan }

# Windows PowerShell 5.1 does not speak TLS 1.2 by default, and GitHub needs it.
try { [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12 } catch { }

$repoUrl   = 'https://github.com/darknight11ish/Epic-Jarvis'
$localApp  = $env:LOCALAPPDATA
if (-not $localApp) { $localApp = Join-Path $env:USERPROFILE 'AppData\Local' }
$workRoot  = Join-Path $localApp 'Atlas\download'
if (-not $BackendPath) { $BackendPath = Join-Path $env:USERPROFILE 'Documents\jarvis-backend' }

# The model sizes below are the download sizes quoted in docs\INSTALL.md.
$needDiskGb   = 25
$modelBigGb   = 6.5
$modelSmallGb = 3
$legacyGb     = 5

# ------------------------------------------------------------ 1. look
function Get-NvidiaCards {
    # nvidia-smi ships with the NVIDIA driver. No driver, no card we can use.
    $cards = @()
    $smi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
    if (-not $smi) {
        if ($env:SystemRoot) {
            $guess = Join-Path $env:SystemRoot 'System32\nvidia-smi.exe'
            if (Test-Path -LiteralPath $guess) { $smi = Get-Item -LiteralPath $guess }
        }
    }
    if ($smi) {
        $path = if ($smi.PSObject.Properties['Source']) { $smi.Source } else { $smi.FullName }
        $out = $null
        try { $out = & $path '--query-gpu=name,memory.total' '--format=csv,noheader,nounits' 2>$null } catch { $out = $null }
        foreach ($line in @($out)) {
            if ("$line" -match '^\s*(.+?),\s*(\d+)\s*$') {
                $cards += [pscustomobject]@{ Name = $Matches[1].Trim(); Gb = [math]::Round([int]$Matches[2] / 1024, 1) }
            }
        }
    }
    return $cards
}

function Get-RamGb {
    try {
        $b = (Get-CimInstance -ClassName Win32_ComputerSystem -ErrorAction Stop).TotalPhysicalMemory
        return [math]::Round($b / 1GB, 1)
    } catch { return $null }
}

function Get-FreeGb($path) {
    try {
        $root = [System.IO.Path]::GetPathRoot($path)
        $d = New-Object System.IO.DriveInfo($root)
        return [math]::Round($d.AvailableFreeSpace / 1GB, 1)
    } catch { return $null }
}

function Find-Tool($name) { return (Get-Command $name -ErrorAction SilentlyContinue) }

function Get-RecommendedModel($cards) {
    # The plan: a big card runs the everyday model; a smaller card or no usable
    # card gets the 4B model. Ollama and Atlas's own hardware screen
    # (Settings > Hardware and models) can change this afterwards.
    $best = 0
    foreach ($c in $cards) { if ($c.Gb -gt $best) { $best = $c.Gb } }
    if ($best -ge 10) {
        return [pscustomobject]@{ Name = 'qwen3.5:9b'; Gb = $modelBigGb
            Why = "your graphics card has $best GB, enough for the everyday model" }
    }
    if ($best -gt 0) {
        return [pscustomobject]@{ Name = 'qwen3.5:4b'; Gb = $modelSmallGb
            Why = "your graphics card has $best GB; the smaller model leaves room for longer chats (answers are a little less sharp)" }
    }
    return [pscustomobject]@{ Name = 'qwen3.5:4b'; Gb = $modelSmallGb
        Why = "no NVIDIA graphics card was found, so the model will run on the processor. That works, but it is slow; the smaller model keeps it usable" }
}

Title "Atlas - one-step install"
if ($Print) { Say "  mode : PRINT - this only looks and plans. Nothing is installed or changed." Yellow }

Title "Looking at this PC"
$problems = @()
$winVer = [Environment]::OSVersion.Version
Say ("  Windows : {0}" -f $winVer)
if ($env:OS -eq 'Windows_NT' -and $winVer.Major -lt 10) { $problems += "Atlas needs Windows 10 or 11. This is Windows $($winVer.Major)." }

$winget = Find-Tool 'winget'
$python = Find-Tool 'py'
if (-not $python) { $python = Find-Tool 'python' }
$ollama = Find-Tool 'ollama'
Say ("  winget  : {0}" -f $(if ($winget) { 'found' } else { 'not found' }))
Say ("  Python  : {0}" -f $(if ($python) { 'found' } else { 'not installed (will be installed)' }))
Say ("  Ollama  : {0}" -f $(if ($ollama) { 'found' } else { 'not installed (will be installed)' }))
if ((-not $python -or -not $ollama) -and -not $winget) {
    $problems += "Python or Ollama is missing and winget (Windows' own installer) is not available, so this script cannot install them. Install 'App Installer' from the Microsoft Store, or install Python 3.12 from python.org and Ollama from ollama.com, then run this again."
}

$cards = @(Get-NvidiaCards)
if ($cards.Count -gt 0) {
    foreach ($c in $cards) { Say ("  Graphics: {0}, {1} GB" -f $c.Name, $c.Gb) }
} else {
    Say "  Graphics: no NVIDIA card found (or its driver is not installed)" Yellow
}
$ram = Get-RamGb
if ($ram) { Say ("  Memory  : {0} GB" -f $ram) } else { Say "  Memory  : could not be read" Yellow }
$free = Get-FreeGb $env:USERPROFILE
if ($free) { Say ("  Disk    : {0} GB free on the drive that holds your user folder" -f $free) } else { Say "  Disk    : could not be read" Yellow }

if ($Model) {
    $rec = [pscustomobject]@{ Name = $Model; Gb = $modelBigGb; Why = "you chose it with -Model" }
} else {
    $rec = Get-RecommendedModel $cards
}
$downloadGb = 0.1
if (-not $SkipModels) { $downloadGb += $rec.Gb + $legacyGb }
if (-not $python) { $downloadGb += 0.1 }
if (-not $ollama) { $downloadGb += 1.5 }

if ($free -and $free -lt $needDiskGb) {
    $problems += ("Only {0} GB is free and about {1} GB is needed (models are large). Free some space, or run this again with -SkipModels and add a model later." -f $free, $needDiskGb)
}
if ($ram -and $ram -lt 8) {
    Say "  note    : $ram GB of memory is low. Atlas will run but may be slow." Yellow
}

Title "The plan"
Say ("  model        : {0}  (about {1} GB) - {2}." -f $rec.Name, $rec.Gb, $rec.Why)
if (-not $SkipModels) {
    Say ("  also         : the older fallback model qwen3:8b (about {0} GB); chat still waits for it." -f $legacyGb)
}
Say ("  will install : {0}" -f $(
    $list = @()
    if (-not $python) { $list += 'Python 3.12' }
    if (-not $ollama) { $list += 'Ollama' }
    $list += 'Atlas (downloaded from GitHub, no Git needed)'
    if (-not $SkipDesktop) { $list += 'the Atlas desktop app (signed installer, your account only)' }
    $list -join ', '))
Say ("  download size: about {0} GB in total" -f [math]::Round($downloadGb, 1))
Say "  where        : programs under your own user folder; Atlas's files in $BackendPath and $workRoot"
Say "  privacy      : nothing is uploaded; every download comes TO this PC."
Say "  undo         : delete those two folders and uninstall the programs from Windows Settings > Apps."

foreach ($p in $problems) { Say "  PROBLEM  $p" Red }
if ($problems.Count -gt 0) {
    Say ""
    Say "  Nothing was changed. Fix the line(s) above and run this again." Yellow
    exit 1
}

if ($Print) {
    Title "Done (PRINT mode)"
    Say "  Nothing above was run. To do it for real, run the same command without -Print." Yellow
    exit 0
}

if (-not $Yes) {
    Say ""
    $answer = Read-Host "  Go ahead with this plan? Type y and press Enter (anything else stops here)"
    if ($answer -notmatch '^\s*y(es)?\s*$') {
        Say "  Stopped. Nothing was changed." Yellow
        exit 0
    }
}

function Refresh-Path {
    $m = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $u = [Environment]::GetEnvironmentVariable('Path', 'User')
    $env:Path = (@($m, $u) | Where-Object { $_ }) -join ';'
}

function Fail($msg) {
    Say ""
    Say "  FAIL  $msg" Red
    Say "  Everything already done is recognised and skipped, so run this again once that is fixed." Yellow
    exit 1
}

# ------------------------------------------------------------ 2. programs
Step 1 "programs Atlas needs"
foreach ($app in @(
        @{ Have = $python; Id = 'Python.Python.3.12'; Label = 'Python 3.12' },
        @{ Have = $ollama; Id = 'Ollama.Ollama';      Label = 'Ollama' })) {
    if ($app.Have) { Say ("  already installed: {0}" -f $app.Label) Green; continue }
    Say ("  installing {0} with winget ..." -f $app.Label)
    & winget install --id $app.Id -e --scope user --accept-package-agreements --accept-source-agreements --silent
    # winget returns non-zero when a package is already current; the check
    # below is the real test.
    Refresh-Path
}
Refresh-Path
if (-not (Find-Tool 'py') -and -not (Find-Tool 'python')) { Fail "Python still is not found after installing it. Close this window, open a new PowerShell, and run this again." }
if (-not (Find-Tool 'ollama')) { Fail "Ollama still is not found after installing it. Close this window, open a new PowerShell, and run this again." }
Say "  ok" Green

# ------------------------------------------------------------ 3. Atlas
Step 2 "Atlas itself"
if ($FromFolder) {
    $src = (Resolve-Path -LiteralPath $FromFolder).Path
    Say "  using the download that is already at $src" Green
} else {
    New-Item -ItemType Directory -Force -Path $workRoot | Out-Null
    $zip = Join-Path $workRoot 'atlas.zip'
    if ($AllowUnpinned) {
        # The old way: whatever $Ref points at today, with nothing to check it against.
        $url = "$repoUrl/archive/$Ref.zip"
        Say "  downloading $url" Yellow
        Say "  WARNING: -AllowUnpinned. This download is NOT checked against a fingerprint." Yellow
        Invoke-WebRequest -Uri $url -OutFile $zip -UseBasicParsing
    } else {
        # Pinned: the newest published source release (tag atlas-v*), whose
        # fingerprint file sits beside it. Nothing is unpacked or run until the
        # SHA-256 of the zip matches.
        $api = 'https://api.github.com/repos/darknight11ish/Epic-Jarvis/releases?per_page=30'
        $rels = Invoke-RestMethod -Uri $api -Headers @{ 'User-Agent' = 'atlas-installer' }
        $rel = @($rels | Where-Object { $_.tag_name -like 'atlas-v*' -and -not $_.draft -and -not $_.prerelease }) | Select-Object -First 1
        if (-not $rel) { Fail "There is no published Atlas source release (a tag starting atlas-v) to check against, so I will not install. Re-run with -AllowUnpinned to install from '$Ref' without a check." }
        $zipAsset = @($rel.assets | Where-Object { $_.name -like 'atlas-source-*.zip' }) | Select-Object -First 1
        $shaAsset = @($rel.assets | Where-Object { $_.name -like 'atlas-source-*.zip.sha256' }) | Select-Object -First 1
        if (-not $zipAsset -or -not $shaAsset) { Fail "Release $($rel.tag_name) has no zip with a .sha256 file beside it, so I will not install it." }
        Say "  downloading $($zipAsset.name) from release $($rel.tag_name)"
        Invoke-WebRequest -Uri $zipAsset.browser_download_url -OutFile $zip -UseBasicParsing
        $want = ((New-Object System.Net.WebClient).DownloadString($shaAsset.browser_download_url)).Trim().Split()[0].ToLowerInvariant()
        $got = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLowerInvariant()
        if ($want -notmatch '^[0-9a-f]{64}$' -or $got -ne $want) {
            Remove-Item -LiteralPath $zip -Force -ErrorAction SilentlyContinue
            Fail "The download's SHA-256 ($got) does not match the published one ($want). It was deleted and nothing was installed."
        }
        Say "  SHA-256 matches the published fingerprint: $got" Green
    }
    $unpack = Join-Path $workRoot 'unpacked'
    if (Test-Path -LiteralPath $unpack) { Remove-Item -LiteralPath $unpack -Recurse -Force }
    Expand-Archive -LiteralPath $zip -DestinationPath $unpack -Force
    $inner = Get-ChildItem -LiteralPath $unpack -Directory | Select-Object -First 1
    if (-not $inner) { Fail "The download did not unpack into a folder." }
    $src = $inner.FullName
    Say "  unpacked to $src" Green
}
$setup = Join-Path $src 'scripts\setup-jarvis.ps1'
if (-not (Test-Path -LiteralPath $setup)) { Fail "scripts\setup-jarvis.ps1 is not in $src, so this is not an Atlas download." }

# ------------------------------------------------------------ 4. Ollama up
Step 3 "start Ollama"
[Environment]::SetEnvironmentVariable('OLLAMA_KV_CACHE_TYPE', 'q8_0', 'User')
[Environment]::SetEnvironmentVariable('OLLAMA_KEEP_ALIVE', '-1', 'User')
$env:OLLAMA_KV_CACHE_TYPE = 'q8_0'
$env:OLLAMA_KEEP_ALIVE = '-1'
$up = $false
& ollama list *> $null
if ($LASTEXITCODE -eq 0) { $up = $true }
if (-not $up) {
    Say "  Ollama is not answering yet; starting it in the background ..."
    Start-Process -FilePath (Find-Tool 'ollama').Source -ArgumentList 'serve' -WindowStyle Hidden | Out-Null
    for ($i = 0; $i -lt 30 -and -not $up; $i++) {
        Start-Sleep -Seconds 2
        & ollama list *> $null
        if ($LASTEXITCODE -eq 0) { $up = $true }
    }
}
if (-not $up) { Fail "Ollama did not start. Open it from the Start menu, wait for its tray icon, then run this again." }
Say "  ok" Green

# ------------------------------------------------------------ 5. models
Step 4 "models"
if ($SkipModels) {
    Say "  -SkipModels was given. Atlas will not answer until a model is installed (ollama pull $($rec.Name))." Yellow
} else {
    $have = (& ollama list 2>$null) -join "`n"
    foreach ($m in @($rec.Name, 'qwen3:8b')) {
        if ($have -match [regex]::Escape($m)) { Say "  already have $m" Green; continue }
        Say "  downloading $m - this is the slow part; it can take a while ..."
        & ollama pull $m
        if ($LASTEXITCODE -ne 0) { Fail "ollama pull $m failed (exit $LASTEXITCODE). Check the internet connection." }
    }
    if ($have -notmatch 'jarvis-primary') {
        $modelfile = Join-Path $src 'backend\jarvis-primary.Modelfile'
        Say "  building Atlas's tuned copy of the fallback model ..."
        & ollama create jarvis-primary -f $modelfile
        if ($LASTEXITCODE -ne 0) { Fail "ollama create jarvis-primary failed (exit $LASTEXITCODE)." }
    }
    Say "  ok" Green
}

# ------------------------------------------------------------ 6. hand over
Step 5 "backend, desktop app and start (scripts\setup-jarvis.ps1)"
$setupArgs = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $setup, '-BackendPath', $BackendPath)
if (-not $RunTests) { $setupArgs += '-SkipTests' }
if ($SkipDesktop) { $setupArgs += '-SkipDesktop' }
& powershell @setupArgs
if ($LASTEXITCODE -ne 0) { Fail "setup-jarvis.ps1 exited $LASTEXITCODE - read what it printed above." }

Step 6 "done"
Title "Atlas is installed"
Say "  Backend : $BackendPath" Green
Say "  Model   : $($rec.Name)" Green
Say "  Next    : open Atlas from the Start menu (the tray icon), and follow the short tour." Green
Say "  Later   : the phone app and pairing are optional; docs\INSTALL.md, part 3, covers them." DarkGray
Say ""
