<#
.SYNOPSIS
  Does "guessing ahead" (speculative decoding) make General answer faster?
  Starts its own throwaway Ollama on port 11451 and compares guess-ahead OFF,
  the model's own default, and a few guess lengths. Changes nothing on your PC.

.DESCRIPTION
  WHY. A research note says Gemma 4 has a small "drafter" (an add-on that guesses
  the next few words so the big model only has to check them) worth up to 3x.
  That 3x is Google's own claim for its own tests. What the web says for
  Ollama on NVIDIA cards (2026-12-11, blogs and issue threads, NOT verified here):
    - Ollama 0.32 shipped it first on Apple Silicon (MLX) only.
    - Ollama 0.34 reportedly puts it in the model's default settings
      (draft_num_predict 3) for some models, CUDA included. A blog measured
      gemma4:26b at 1.9x on an RTX 4090. Whether YOUR tag, gemma4:26b-a4b-it-qat,
      carries it is exactly what this script finds out.
    - Switch-off knob: the option draft_num_predict = 0.
    - llama.cpp has it (--spec-type draft-mtp) but Atlas talks to Ollama, so
      only the Ollama route matters unless this test shows a gain worth more work.

  WHAT IT TRIES, on a private Ollama (port 11451, never your own):
    off      draft_num_predict = 0   (no guessing ahead: the honest baseline)
    default  nothing set             (whatever the model ships with)
    d2 d3 d4 draft_num_predict = 2, 3, 4
    ngram    off-the-model guessing from the chat itself (LLAMA_ARG_SPEC_TYPE=ngram-mod)
  Each is run on three prompts (fresh writing, tidy-up of a note, a short code
  fix), warm-up first, median of -Runs. Same seed, temperature 0, so the answers
  should be near-identical; the script counts how many answers differ from "off".

  WHAT IT WRITES. One JSON file at
  %LOCALAPPDATA%\JarvisOllama\measure\gemma-drafter-<date>.json and a table.
  It never touches ports 11434, 11435, 11436 or 11450, changes no setting, and
  stops only the Ollama it started. Text goes to 127.0.0.1 only.

  BEFORE YOU RUN IT. Switch Atlas to a small preset (Fast) or quit it so the cards
  are empty. The script checks and stops with a plain message if they are busy.

.PARAMETER Model     Default gemma4:26b-a4b-it-qat. Must already be downloaded.
.PARAMETER Context   Default 32768 (what General ships at).
.PARAMETER Runs      Timed answers per prompt, default 3.
.PARAMETER Cards     Which cards: 'all' (default, today's General) or a list of
                     card numbers like 1,2. Use the numbers from -Print.
.PARAMETER Variants  Default off,default,d2,d3,d4,ngram.
.PARAMETER Print     Only look: show cards, version and the model's own settings.
#>
[CmdletBinding()]
param(
    [string]$Model = 'gemma4:26b-a4b-it-qat',
    [int]$Context = 32768,
    [int]$Runs = 3,
    [string]$Cards = 'all',
    [string[]]$Variants = @('off', 'default', 'd2', 'd3', 'd4', 'ngram'),
    [int]$Port = 11451,
    [switch]$Print
)
$ErrorActionPreference = 'Stop'
[System.Net.WebRequest]::DefaultWebProxy = $null
function Say($t, $c = 'White') { Write-Host $t -ForegroundColor $c }
function Median($xs) {
    $s = @($xs | Sort-Object); if ($s.Count -eq 0) { return $null }
    $m = [math]::Floor($s.Count / 2)
    if ($s.Count % 2) { return $s[$m] } else { return ($s[$m - 1] + $s[$m]) / 2 }
}

if (-not (Get-Command nvidia-smi -ErrorAction SilentlyContinue)) { Say 'nvidia-smi was not found. Install the NVIDIA driver first.' Red; exit 1 }
$ollamaCmd = Get-Command ollama -ErrorAction SilentlyContinue
if (-not $ollamaCmd) { Say 'ollama was not found on this PC.' Red; exit 1 }

function Get-Cards {
    foreach ($r in (& nvidia-smi --query-gpu=index,uuid,name,memory.total,memory.used,display_active --format=csv,noheader,nounits)) {
        $p = $r -split ',\s*'; if ($p.Count -lt 6) { continue }
        [pscustomobject]@{ Index = [int]$p[0]; Uuid = $p[1]; Name = $p[2]; TotalMiB = [int]$p[3]; UsedMiB = [int]$p[4]; Display = ($p[5] -match 'Enabled') }
    }
}
$all = @(Get-Cards)
$set = if ($Cards -eq 'all') { $all } else { $want = $Cards -split ',' | ForEach-Object { [int]$_ }; @($all | Where-Object { $want -contains $_.Index }) }
if ($set.Count -eq 0) { Say 'No card matched -Cards.' Red; exit 1 }

Say ''; Say 'Cards that will be used' Cyan
foreach ($c in $set) { Say ("  index {0}  {1}  {2:N1} GiB  used now {3} MiB{4}" -f $c.Index, $c.Name, ($c.TotalMiB / 1024), $c.UsedMiB, $(if ($c.Display) { '  <- draws your monitor' } else { '' })) }
$ver = (& ollama --version 2>&1 | Out-String).Trim()
Say ''; Say "Your Ollama: $ver" Cyan
Say '  (Guess-ahead on NVIDIA is reported for Ollama 0.34 and newer. Older: expect no change.)' DarkGray

$have = (& ollama list 2>$null) -join "`n"
if ($have -notmatch [regex]::Escape($Model)) { Say "The model $Model is not downloaded. Run: ollama pull $Model  (this script will not)." Red; exit 1 }
$show = (& ollama show $Model 2>&1 | Out-String)
Say ''; Say "What $Model says about itself (look for draft_num_predict):" Cyan
Say $show DarkGray
$hasDraft = $show -match 'draft_num_predict'
Say ("  draft_num_predict in the model's own settings: {0}" -f $(if ($hasDraft) { 'YES' } else { 'NO (the model may have no drafter, then off/default/d2-d4 will all read the same)' })) Yellow
if ($Print) { Say ''; Say 'Print mode: nothing was started.' Green; exit 0 }

$busy = @($set | Where-Object { -not $_.Display -and $_.UsedMiB -gt 1500 })
if ($busy.Count -gt 0) { Say 'Some cards already hold a model, so numbers would be wrong. Switch Atlas to Fast (or quit it), wait a minute, run again.' Red; exit 1 }
try { Invoke-RestMethod "http://127.0.0.1:$Port/api/version" -TimeoutSec 2 | Out-Null; Say "Port $Port is already in use. Pick another with -Port." Red; exit 1 } catch { }

$prompts = [ordered]@{
    fresh = 'Explain, in about 250 words and in plain language, how a refrigerator keeps food cold.'
    tidy  = 'Rewrite this note with correct capitals and punctuation, keeping every fact: the meeting is on tuesday at 3pm in room 4. bring the budget sheet. the budget sheet has the q3 numbers. dont forget the q3 numbers are draft. send questions to sam before tuesday.'
    code  = "Fix the bug and show only the corrected function:`ndef average(xs):`n    total = 0`n    for x in xs:`n        total += x`n    return total / len(xs) + 1"
}
$optsFor = @{ off = @{ draft_num_predict = 0 }; default = @{}; d2 = @{ draft_num_predict = 2 }; d3 = @{ draft_num_predict = 3 }; d4 = @{ draft_num_predict = 4 }; ngram = @{ draft_num_predict = 0 } }
foreach ($v in $Variants) { if (-not $optsFor.ContainsKey($v)) { Say "Unknown variant '$v' (use off, default, d2, d3, d4, ngram)." Red; exit 1 } }

function Invoke-Gen($prompt, $extra) {
    $o = @{ num_ctx = $Context; num_predict = 256; temperature = 0; seed = 1 }
    foreach ($k in $extra.Keys) { $o[$k] = $extra[$k] }
    $body = @{ model = $Model; prompt = $prompt; stream = $false; keep_alive = -1; options = $o } | ConvertTo-Json -Depth 5
    Invoke-RestMethod "http://127.0.0.1:$Port/api/generate" -Method Post -Body $body -ContentType 'application/json' -TimeoutSec 900
}

$outDir = Join-Path $env:LOCALAPPDATA 'JarvisOllama\measure'
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
$outFile = Join-Path $outDir ("gemma-drafter-{0}.json" -f (Get-Date -Format 'yyyy-MM-dd-HHmm'))

# Two private servers at most: one plain, one with ngram-mod switched on.
$groups = [ordered]@{ plain = @($Variants | Where-Object { $_ -ne 'ngram' }); ngram = @($Variants | Where-Object { $_ -eq 'ngram' }) }
$results = @(); $offText = @{}
foreach ($g in $groups.Keys) {
    if ($groups[$g].Count -eq 0) { continue }
    Say ''; Say "=== private Ollama: $g ===" Cyan
    $env_ = [ordered]@{
        CUDA_VISIBLE_DEVICES = (($set | ForEach-Object { $_.Uuid }) -join ',')
        OLLAMA_HOST = "127.0.0.1:$Port"; OLLAMA_KV_CACHE_TYPE = 'q8_0'; OLLAMA_FLASH_ATTENTION = '1'
        OLLAMA_MAX_LOADED_MODELS = '1'; OLLAMA_NUM_PARALLEL = '1'; OLLAMA_KEEP_ALIVE = '-1'; OLLAMA_VULKAN = '0'; OLLAMA_NO_CLOUD = '1'
    }
    if ($set.Count -gt 1) { $env_['OLLAMA_SCHED_SPREAD'] = '1' }
    if ($g -eq 'ngram') { $env_['LLAMA_ARG_SPEC_TYPE'] = 'ngram-mod' }
    $saved = @{}
    foreach ($k in @($env_.Keys) + @('OLLAMA_SCHED_SPREAD', 'LLAMA_ARG_SPEC_TYPE')) { if (-not $saved.ContainsKey($k)) { $saved[$k] = [Environment]::GetEnvironmentVariable($k, 'Process') } }
    foreach ($k in @('OLLAMA_SCHED_SPREAD', 'LLAMA_ARG_SPEC_TYPE')) { if (-not $env_.Contains($k)) { [Environment]::SetEnvironmentVariable($k, $null, 'Process') } }
    foreach ($k in $env_.Keys) { [Environment]::SetEnvironmentVariable($k, $env_[$k], 'Process') }
    $proc = $null
    try {
        $proc = Start-Process -FilePath $ollamaCmd.Source -ArgumentList 'serve' -PassThru -WindowStyle Hidden
        $up = $false
        for ($i = 0; $i -lt 30; $i++) { Start-Sleep -Seconds 1; try { Invoke-RestMethod "http://127.0.0.1:$Port/api/version" -TimeoutSec 2 | Out-Null; $up = $true; break } catch { } }
        if (-not $up) { throw 'the private Ollama did not start within 30 seconds' }
        $null = Invoke-Gen 'Say hello in five words.' @{ draft_num_predict = 0 }
        $ps = (Invoke-RestMethod "http://127.0.0.1:$Port/api/ps").models | Select-Object -First 1
        $spill = if ($ps) { [math]::Round(($ps.size - $ps.size_vram) / 1GB, 2) } else { $null }
        foreach ($v in $groups[$g]) {
            $row = [ordered]@{ variant = $v; server = $g; options = $optsFor[$v]; model = $Model; context = $Context; cards = @($set | ForEach-Object { $_.Index }); spill_gib = $spill; ollama = $ver }
            try {
                $null = Invoke-Gen 'Say hello in five words.' $optsFor[$v]   # warm-up with this setting
                $diff = 0
                foreach ($pn in $prompts.Keys) {
                    $rates = @(); $last = $null
                    for ($i = 0; $i -lt $Runs; $i++) {
                        $r = Invoke-Gen $prompts[$pn] $optsFor[$v]
                        if ($r.eval_duration -gt 0) { $rates += [math]::Round($r.eval_count / ($r.eval_duration / 1e9), 2) }
                        $last = $r.response
                    }
                    $med = Median $rates
                    $row["tok_s_$pn"] = $med
                    $row["spread_pct_$pn"] = if ($rates.Count -gt 1 -and $med) { [math]::Round(100 * (($rates | Measure-Object -Maximum).Maximum - ($rates | Measure-Object -Minimum).Minimum) / $med, 1) } else { $null }
                    if ($v -eq 'off') { $offText[$pn] = $last } elseif ($offText.ContainsKey($pn) -and $offText[$pn] -ne $last) { $diff++ }
                }
                $row.answers_differing_from_off = if ($offText.Count -gt 0 -and $v -ne 'off') { $diff } else { $null }
                $row.status = if ($spill -gt 0.05) { 'LOADED WITH SPILL' } else { 'ok' }
                Say ("  {0,-8} fresh {1,6} tidy {2,6} code {3,6} tok/s" -f $v, $row.tok_s_fresh, $row.tok_s_tidy, $row.tok_s_code)
            } catch { $row.status = "DID NOT RUN: $($_.Exception.Message)"; Say "  $v : $($row.status)" Yellow }
            $results += [pscustomobject]$row
        }
    } catch { Say "  server group $g failed: $($_.Exception.Message)" Yellow }
    finally {
        if ($proc -and -not $proc.HasExited) {
            try { Stop-Process -Id $proc.Id -Force } catch { }
            Get-CimInstance Win32_Process -Filter "ParentProcessId=$($proc.Id)" -ErrorAction SilentlyContinue | ForEach-Object { try { Stop-Process -Id $_.ProcessId -Force } catch { } }
        }
        foreach ($k in $saved.Keys) { [Environment]::SetEnvironmentVariable($k, $saved[$k], 'Process') }
        Start-Sleep -Seconds 5
    }
}
$results | ConvertTo-Json -Depth 6 | Set-Content -Path $outFile -Encoding UTF8

Say ''; Say 'Results (tokens per second, higher is better; x = times faster than "off")' Cyan
$base = $results | Where-Object { $_.variant -eq 'off' -and $_.status -eq 'ok' } | Select-Object -First 1
$fmt = '{0,-8} {1,-8} {2,8} {3,8} {4,8} {5,7} {6,9}'
Say ($fmt -f 'variant', 'status', 'fresh', 'tidy', 'code', 'x fresh', 'x differ')
foreach ($r in $results) {
    $x = if ($base -and $base.tok_s_fresh -and $r.tok_s_fresh) { [math]::Round($r.tok_s_fresh / $base.tok_s_fresh, 2) } else { '' }
    Say ($fmt -f $r.variant, ($(if ($r.status -eq 'ok') { 'ok' } else { 'see json' })), $r.tok_s_fresh, $r.tok_s_tidy, $r.tok_s_code, $x, $r.answers_differing_from_off)
}
Say ''; Say 'How to read it' Cyan
Say '  WORTH KEEPING if a setting is at least 1.3x "off" on fresh AND code, spill is 0, and the' White
Say '  "differ" column is 0 or 1 (guessing ahead should not change the answers).' White
Say '  If off, default, d2, d3 and d4 all read about the same, the model has no drafter on this PC:' White
Say '  that is a real answer. Then the next step is the llama.cpp route, which is bigger work.' White
Say ''; Say "Full results file: $outFile" Green
Say 'Nothing on this PC was changed. Send that file back.' DarkGray
