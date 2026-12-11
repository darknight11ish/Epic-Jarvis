<#
.SYNOPSIS
  Does the General model run as fast on TWO graphics cards as on all three?
  Starts its own throwaway Ollama on port 11451, one card-set at a time, and
  measures speed, memory and spill. Changes nothing on your PC.

.DESCRIPTION
  WHY THIS EXISTS. General runs gemma4:26b-a4b-it-qat across all three cards.
  That model is a "mixture of experts": it holds 26 billion numbers but only
  uses about 4 billion for each word it writes. So it may not need all three
  cards to be fast. If two cards are as fast, the third is free for other jobs
  and the card that draws your monitor stays quiet.

  WHAT IT TRIES (each on a fresh private Ollama, port 11451, never your own):
    all3        every card (today's setup - the baseline)
    no-display  every card EXCEPT the one that draws your monitor
                (the 2060 plus the headless 2080 SUPER; about 20 GB)
    pair-2080s  only the two 2080 SUPER cards (about 16 GB - it may not fit,
                and "does not fit" is a real answer, not a failure)

  The card that draws your monitor is found for you: nvidia-smi says
  display_active=Enabled for it. Nothing is guessed from card names.

  WHAT IT WRITES. Only one results file (JSON), at
  %LOCALAPPDATA%\JarvisOllama\measure\general-pairs-<date>.json, and a table on
  screen. It never touches ports 11434, 11435, 11436 or 11450, never changes a
  setting or environment variable, and stops only the Ollama it started itself.
  No conversation text is sent anywhere but 127.0.0.1.

  BEFORE YOU RUN IT. Switch Atlas to a small preset first (for example Fast),
  or quit Atlas, so General's model is NOT sitting in the cards. The script
  checks this and stops with a plain message if the cards are busy.

.PARAMETER Model
  The model to measure. Default: gemma4:26b-a4b-it-qat. It must already be
  downloaded (ollama list). This script never downloads anything.

.PARAMETER Context
  Window size in tokens. Default 32768, the size General ships at.

.PARAMETER Runs
  Timed answers per prompt, after one warm-up. Default 3. The median is
  reported with the spread, because these cards' speed moves with their clocks.

.PARAMETER Configs
  Which card-sets to try. Default: all3, no-display, pair-2080s.

.PARAMETER SpecType
  Optional. Sets LLAMA_ARG_SPEC_TYPE on the private Ollama (for example
  ngram-mod: the engine guesses the next few words from words already in the
  conversation). Run the script once without it and once with it, and compare.
  This is NOT the Gemma 4 "drafter" model - see docs\MEASURE-GENERAL-GPU-PAIRS.md.

.PARAMETER Print
  Only look: list the cards, say which config would use which, start nothing.

.EXAMPLE
  .\scripts\measure-general-gpu-pairs.ps1 -Print

.EXAMPLE
  .\scripts\measure-general-gpu-pairs.ps1
#>
[CmdletBinding()]
param(
    [string]$Model = 'gemma4:26b-a4b-it-qat',
    [int]$Context = 32768,
    [int]$Runs = 3,
    [string[]]$Configs = @('all3', 'no-display', 'pair-2080s'),
    [string]$SpecType = '',
    [int]$Port = 11451,
    [switch]$Print
)

$ErrorActionPreference = 'Stop'
# Talk to this PC directly, never through a proxy.
[System.Net.WebRequest]::DefaultWebProxy = $null

function Say($t, $c = 'White') { Write-Host $t -ForegroundColor $c }
function Median($xs) {
    $s = @($xs | Sort-Object)
    if ($s.Count -eq 0) { return $null }
    $m = [math]::Floor($s.Count / 2)
    if ($s.Count % 2) { return $s[$m] } else { return ($s[$m - 1] + $s[$m]) / 2 }
}

# ---------------------------------------------------------------- the cards
$smi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
if (-not $smi) { Say 'nvidia-smi was not found. Install the NVIDIA driver first.' Red; exit 1 }
$ollamaCmd = Get-Command ollama -ErrorAction SilentlyContinue
if (-not $ollamaCmd) { Say 'ollama was not found on this PC.' Red; exit 1 }

function Get-Cards {
    $rows = & nvidia-smi --query-gpu=index,uuid,name,memory.total,memory.used,display_active --format=csv,noheader,nounits
    foreach ($r in $rows) {
        $p = $r -split ',\s*'
        if ($p.Count -lt 6) { continue }
        [pscustomobject]@{
            Index = [int]$p[0]; Uuid = $p[1]; Name = $p[2]
            TotalMiB = [int]$p[3]; UsedMiB = [int]$p[4]
            Display = ($p[5] -match 'Enabled')
        }
    }
}
$cards = @(Get-Cards)
if ($cards.Count -eq 0) { Say 'No NVIDIA cards were reported.' Red; exit 1 }

Say ''
Say 'Cards on this PC' Cyan
foreach ($c in $cards) {
    $tag = if ($c.Display) { '  <- draws your monitor' } else { '' }
    Say ("  index {0}  {1}  {2:N1} GiB  used now {3} MiB{4}" -f $c.Index, $c.Name, ($c.TotalMiB / 1024), $c.UsedMiB, $tag)
}

$display = @($cards | Where-Object { $_.Display })
$sets = [ordered]@{}
$sets['all3'] = @($cards)
$sets['no-display'] = @($cards | Where-Object { -not $_.Display })
$sets['pair-2080s'] = @($cards | Where-Object { $_.Name -match '2080' })

Say ''
Say 'Plan' Cyan
foreach ($k in $Configs) {
    if (-not $sets.Contains($k)) { Say "  $k : unknown config name (use all3, no-display, pair-2080s)" Red; exit 1 }
    $gb = (($sets[$k] | Measure-Object TotalMiB -Sum).Sum) / 1024
    Say ("  {0,-11}: cards {1}  ({2:N1} GiB in total)" -f $k, (($sets[$k] | ForEach-Object { $_.Index }) -join ' + '), $gb)
}
if ($display.Count -eq 0) {
    Say '  note: no card reports display_active=Enabled, so "no-display" is the same as "all3".' Yellow
}
if ($Print) { Say ''; Say 'Print mode: nothing was started.' Green; exit 0 }

# ----------------------------------------------------------- safety checks
$have = (& ollama list 2>$null) -join "`n"
if ($have -notmatch [regex]::Escape($Model)) {
    Say "The model $Model is not downloaded. Run:  ollama pull $Model   (this script will not do it)." Red; exit 1
}
$busy = @($cards | Where-Object { -not $_.Display -and $_.UsedMiB -gt 1500 })
if ($busy.Count -gt 0) {
    Say 'Some cards are already holding a model, so the numbers would be wrong:' Red
    foreach ($b in $busy) { Say ("  index {0} has {1} MiB in use" -f $b.Index, $b.UsedMiB) Red }
    Say 'Switch Atlas to a small preset (or quit it), wait a minute, and run this again.' Yellow
    exit 1
}
try {
    Invoke-RestMethod "http://127.0.0.1:$Port/api/version" -TimeoutSec 2 | Out-Null
    Say "Port $Port already answers - something else is using it. Pick another with -Port." Red; exit 1
} catch { }

# ------------------------------------------------------------------ prompts
$fresh = 'Explain, in about 250 words and in plain language, how a refrigerator keeps food cold.'
$tidyText = 'the meeting is on tuesday at 3pm in room 4. bring the budget sheet. the budget sheet has the q3 numbers. dont forget the q3 numbers are draft. send questions to sam before tuesday.'
$tidy = "Rewrite this note with correct capitals and punctuation, keeping every fact: $tidyText"
$prompts = [ordered]@{ fresh = $fresh; tidy = $tidy }

function Invoke-Gen($prompt) {
    $body = @{
        model = $Model; prompt = $prompt; stream = $false; keep_alive = -1
        options = @{ num_ctx = $Context; num_predict = 256; temperature = 0; seed = 1 }
    } | ConvertTo-Json -Depth 5
    Invoke-RestMethod "http://127.0.0.1:$Port/api/generate" -Method Post -Body $body -ContentType 'application/json' -TimeoutSec 900
}

$outDir = Join-Path $env:LOCALAPPDATA 'JarvisOllama\measure'
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
$outFile = Join-Path $outDir ("general-pairs-{0}{1}.json" -f (Get-Date -Format 'yyyy-MM-dd-HHmm'), $(if ($SpecType) { "-$SpecType" } else { '' }))
$results = @()

foreach ($name in $Configs) {
    $set = $sets[$name]
    Say ''
    Say ("=== {0}: cards {1} ===" -f $name, (($set | ForEach-Object { $_.Index }) -join ' + ')) Cyan
    $row = [ordered]@{ config = $name; cards = @($set | ForEach-Object { $_.Index }); model = $Model; context = $Context; spec = $SpecType }

    # Environment for the private server only (this PowerShell window, undone below).
    $saved = @{}
    $env_ = [ordered]@{
        CUDA_VISIBLE_DEVICES = (($set | ForEach-Object { $_.Uuid }) -join ',')
        OLLAMA_HOST = "127.0.0.1:$Port"
        OLLAMA_KV_CACHE_TYPE = 'q8_0'
        OLLAMA_FLASH_ATTENTION = '1'
        OLLAMA_MAX_LOADED_MODELS = '1'
        OLLAMA_NUM_PARALLEL = '1'
        OLLAMA_KEEP_ALIVE = '-1'
        OLLAMA_VULKAN = '0'
        OLLAMA_NO_CLOUD = '1'
    }
    if ($set.Count -gt 1) { $env_['OLLAMA_SCHED_SPREAD'] = '1' }
    if ($SpecType) { $env_['LLAMA_ARG_SPEC_TYPE'] = $SpecType }
    foreach ($k in @($env_.Keys) + @('OLLAMA_SCHED_SPREAD', 'LLAMA_ARG_SPEC_TYPE')) {
        if (-not $saved.ContainsKey($k)) { $saved[$k] = [Environment]::GetEnvironmentVariable($k, 'Process') }
    }
    foreach ($k in @('OLLAMA_SCHED_SPREAD', 'LLAMA_ARG_SPEC_TYPE')) { if (-not $env_.Contains($k)) { [Environment]::SetEnvironmentVariable($k, $null, 'Process') } }
    foreach ($k in $env_.Keys) { [Environment]::SetEnvironmentVariable($k, $env_[$k], 'Process') }
    $row.env = $env_

    $proc = $null
    try {
        $proc = Start-Process -FilePath $ollamaCmd.Source -ArgumentList 'serve' -PassThru -WindowStyle Hidden
        $up = $false
        for ($i = 0; $i -lt 30; $i++) {
            Start-Sleep -Seconds 1
            try { Invoke-RestMethod "http://127.0.0.1:$Port/api/version" -TimeoutSec 2 | Out-Null; $up = $true; break } catch { }
        }
        if (-not $up) { throw 'the private Ollama did not start within 30 seconds' }

        $t0 = Get-Date
        $warm = Invoke-Gen 'Say hello in five words.'
        $row.cold_load_s = [math]::Round(((Get-Date) - $t0).TotalSeconds, 1)

        $ps = (Invoke-RestMethod "http://127.0.0.1:$Port/api/ps").models | Select-Object -First 1
        if (-not $ps) { throw 'the model is not listed after loading' }
        $row.size_gib = [math]::Round($ps.size / 1GB, 2)
        $row.vram_gib = [math]::Round($ps.size_vram / 1GB, 2)
        $row.spill_gib = [math]::Round(($ps.size - $ps.size_vram) / 1GB, 2)
        $row.context_loaded = $ps.context_length

        foreach ($pn in $prompts.Keys) {
            $rates = @()
            for ($i = 0; $i -lt $Runs; $i++) {
                $r = Invoke-Gen $prompts[$pn]
                if ($r.eval_duration -gt 0) { $rates += [math]::Round($r.eval_count / ($r.eval_duration / 1e9), 2) }
            }
            $med = Median $rates
            $spread = if ($rates.Count -gt 1 -and $med) { [math]::Round(100 * (($rates | Measure-Object -Maximum).Maximum - ($rates | Measure-Object -Minimum).Minimum) / $med, 1) } else { $null }
            $row["tok_s_$pn"] = $med
            $row["spread_pct_$pn"] = $spread
            $row["runs_$pn"] = $rates
        }

        $after = @(Get-Cards)
        $row.per_card_mib = @($after | ForEach-Object { [ordered]@{ index = $_.Index; used_mib = $_.UsedMiB; display = $_.Display } })
        $row.status = if ($row.spill_gib -gt 0.05) { 'LOADED WITH SPILL' } else { 'ok' }
    } catch {
        $row.status = "DID NOT RUN: $($_.Exception.Message)"
        Say ("  {0}" -f $row.status) Yellow
    } finally {
        if ($proc -and -not $proc.HasExited) {
            try { Stop-Process -Id $proc.Id -Force } catch { }
            # Ollama starts its model runner as a child; stop only children of OUR server.
            Get-CimInstance Win32_Process -Filter "ParentProcessId=$($proc.Id)" -ErrorAction SilentlyContinue | ForEach-Object { try { Stop-Process -Id $_.ProcessId -Force } catch { } }
        }
        foreach ($k in $saved.Keys) { [Environment]::SetEnvironmentVariable($k, $saved[$k], 'Process') }
        Start-Sleep -Seconds 5
    }
    $results += [pscustomobject]$row
}

$results | ConvertTo-Json -Depth 6 | Set-Content -Path $outFile -Encoding UTF8

# ------------------------------------------------------------------- report
Say ''
Say 'Results (words per second = tokens per second; higher is better)' Cyan
$fmt = '{0,-11} {1,-9} {2,9} {3,9} {4,8} {5,8} {6,10}'
Say ($fmt -f 'config', 'status', 'fresh t/s', 'tidy t/s', 'size GiB', 'spill', 'cold load s')
foreach ($r in $results) {
    Say ($fmt -f $r.config, ($(if ($r.status -eq 'ok') { 'ok' } else { 'see json' })), $r.tok_s_fresh, $r.tok_s_tidy, $r.size_gib, $r.spill_gib, $r.cold_load_s)
}
$base = $results | Where-Object { $_.config -eq 'all3' -and $_.status -eq 'ok' } | Select-Object -First 1
Say ''
Say 'How to read it' Cyan
Say '  A smaller card-set WINS only if all three are true:' White
Say '    1. spill is 0 (nothing pushed out to slow system memory);' White
Say '    2. its "fresh t/s" is at least 90% of all3 (the spread column in the json says how noisy it is);' White
Say '    3. the card that draws your monitor holds nothing (per_card_mib, display=true, near its idle level).' White
if ($base) {
    foreach ($r in $results | Where-Object { $_.config -ne 'all3' -and $_.status -eq 'ok' }) {
        $pct = if ($base.tok_s_fresh) { [math]::Round(100 * $r.tok_s_fresh / $base.tok_s_fresh, 0) } else { $null }
        Say ("  {0}: {1}% of all3's speed, spill {2} GiB" -f $r.config, $pct, $r.spill_gib) Green
    }
}
Say ''
Say "Full results file: $outFile" Green
Say 'Nothing on this PC was changed. Send that file back and the winner can be made the default.' DarkGray
