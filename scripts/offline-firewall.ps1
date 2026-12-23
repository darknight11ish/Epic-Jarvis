<#
Atlas offline mode: the OPTIONAL Windows firewall block, on top of the switch
inside Atlas. Atlas works without it. Run it yourself, in PowerShell opened
with "Run as administrator":

  -On        add the block
  -Off       take it away again
  -ShowOnly  list the programs it would block, and change nothing (no admin)

It stops python.exe, ollama.exe and Docker reaching PUBLIC internet addresses.
This PC, your home network and Meshnet (100.64.x.x to 100.127.x.x) stay open.
It blocks those programs for everything you use them for, not only Atlas.
#>
param([switch]$On, [switch]$Off, [switch]$ShowOnly, [string[]]$Program = @())

$ErrorActionPreference = 'Stop'
$group = 'Atlas offline mode'
$public = @(
    '1.0.0.0-9.255.255.255', '11.0.0.0-100.63.255.255', '100.128.0.0-126.255.255.255',
    '128.0.0.0-169.253.255.255', '169.255.0.0-172.15.255.255',
    '172.32.0.0-192.167.255.255', '192.169.0.0-223.255.255.255', '2000::/3')

function Get-AtlasPrograms {
    $found = @($Program)
    foreach ($name in 'python', 'pythonw', 'ollama') {
        $found += @(Get-Command "$name.exe" -All -ErrorAction SilentlyContinue | ForEach-Object { $_.Source })
    }
    if (Get-Command py.exe -ErrorAction SilentlyContinue) {
        $ErrorActionPreference = 'Continue'
        foreach ($line in (& py.exe -0p 2>$null)) {
            if ("$line" -match '([A-Za-z]:\\.*python\.exe)\s*$') { $found += $Matches[1] }
        }
        $ErrorActionPreference = 'Stop'
    }
    foreach ($exe in @($found)) {
        if ($exe -like '*python.exe') { $found += ($exe -replace 'python\.exe$', 'pythonw.exe') }
    }
    $found += "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe"
    $found += "$env:LOCALAPPDATA\Programs\Ollama\ollama app.exe"
    $found += "$env:ProgramFiles\Docker\Docker\resources\com.docker.backend.exe"
    # The Microsoft Store's "python.exe" is a stand-in, not a program to block.
    $found | Where-Object { $_ -and ($_ -notlike '*\WindowsApps\*') -and (Test-Path -LiteralPath $_) } |
        Sort-Object -Unique
}

if (@($On, $Off, $ShowOnly | Where-Object { $_ }).Count -ne 1) {
    Write-Host 'Use exactly one of -On, -Off or -ShowOnly.'
    exit 2
}
if ($ShowOnly) {
    Write-Host 'Would block these programs from the public internet:'
    Get-AtlasPrograms | ForEach-Object { Write-Host "  $_" }
    exit 0
}
$me = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $me.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Host 'Nothing changed. Open PowerShell with "Run as administrator" and run it again.'
    exit 1
}
Get-NetFirewallRule -Group $group -ErrorAction SilentlyContinue | Remove-NetFirewallRule
if ($Off) {
    Write-Host 'The firewall block is off.'
    exit 0
}
$programs = @(Get-AtlasPrograms)
foreach ($exe in $programs) {
    New-NetFirewallRule -DisplayName "$group - $exe" -Group $group -Direction Outbound `
        -Action Block -Program $exe -RemoteAddress $public | Out-Null
    Write-Host "Blocked: $exe"
}
Write-Host "The firewall block is on for $($programs.Count) programs. Undo it with -Off."
