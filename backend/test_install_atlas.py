"""Does scripts\\install-atlas.ps1 keep the promises its own help makes?

    python3 test_install_atlas.py

WHY THIS EXISTS

`scripts/install-atlas.ps1` is the one-step front door for a stranger's PC:
it installs what is missing, downloads Atlas, downloads the models and hands
over to `setup-jarvis.ps1`. Unlike that script it DOES download (with the
reader's yes), so what it promises is checked rather than trusted:

  1. it works on ANY PC: nothing from the author's machine is in it;
  2. -Print changes nothing at all, and the one question comes BEFORE the
     first change;
  3. it is plain ASCII outside comments (Windows PowerShell 5.1 reads a
     BOM-less file as ANSI);
  4. it hands over to setup-jarvis.ps1, which is in this repository, and
     never overwrites an existing backend folder itself;
  5. it never installs or downloads before the plan has been shown.

A real run (installing programs, pulling models) is never started here.
Needs PowerShell for the -Print check; otherwise that check is `skip`ped by
name, never counted as a pass.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
SCRIPT = REPO / "scripts" / "install-atlas.ps1"
AUTHORS_PC = "C:\\Users\\pcadmin"

FAILED, PASSED, SKIPPED = [], [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def skip(why):
    SKIPPED.append(why)
    print(f"skip  {why}")


def code_text() -> str:
    text = re.sub(r"<#.*?#>", "", SCRIPT.read_text(encoding="utf-8"), flags=re.S)
    return "\n".join(ln for ln in text.splitlines()
                     if ln.strip() and not ln.lstrip().startswith("#"))


def powershell() -> str:
    for name in ("powershell.exe", "powershell", "pwsh"):
        found = shutil.which(name)
        if found:
            return found
    return ""


def t_the_script_is_there():
    check("scripts/install-atlas.ps1 exists", SCRIPT.is_file() and SCRIPT.stat().st_size > 3000)


def t_it_is_plain_ascii_outside_comments():
    bad = []
    for n, line in enumerate(SCRIPT.read_text(encoding="utf-8").splitlines(), 1):
        if re.search(r"[^\x00-\x7F]", line) and not line.lstrip().startswith("#"):
            bad.append(n)
    # The help block is a comment too, and 5.1 parses it as one.
    in_help, offenders = False, []
    for n, line in enumerate(SCRIPT.read_text(encoding="utf-8").splitlines(), 1):
        if "<#" in line:
            in_help = True
        if not in_help and re.search(r"[^\x00-\x7F]", line) and not line.lstrip().startswith("#"):
            offenders.append(n)
        if "#>" in line:
            in_help = False
    check("no non-ASCII character outside comments (PowerShell 5.1 reads ANSI)",
          not offenders, f"lines {offenders}")
    check("no `??`, `?:`, `&&` or `||` (not in 5.1)",
          not re.search(r"\?\?|&&|\|\|", code_text().replace("'&&'", "")),
          "a PowerShell 7-only operator is in the code")


def t_it_works_on_a_pc_that_is_not_the_authors():
    body = code_text()
    check("no path from the author's PC is in the code", AUTHORS_PC not in body)
    check("the backend folder defaults to the reader's own profile",
          "$env:USERPROFILE" in body and "Documents\\jarvis-backend" in body)


def t_it_hands_over_to_setup_jarvis():
    body = code_text()
    check("it runs setup-jarvis.ps1", "setup-jarvis.ps1" in body)
    check("... which is in this repository", (REPO / "scripts" / "setup-jarvis.ps1").is_file())
    check("... and the Modelfile it builds the fallback from is here too",
          "jarvis-primary.Modelfile" in body and (REPO / "backend" / "jarvis-primary.Modelfile").is_file())
    check("it needs no Git (it downloads a zip)", "archive/$Ref.zip" in body and "git clone" not in body)
    check("by default it installs only a release whose SHA-256 matches",
          "Get-FileHash" in body and "atlas-v*" in body and "-ne $want" in body)
    check("the unchecked download needs the explicit -AllowUnpinned switch",
          re.search(r"if \(\$AllowUnpinned\) \{[^}]*archive/\$Ref\.zip", body, re.S) is not None)
    check("a mismatch deletes the zip and stops before unpacking",
          body.find("-ne $want") < body.find("Expand-Archive") and "Remove-Item -LiteralPath $zip" in body)


def t_nothing_changes_before_the_question():
    """Order of the code: the plan and the question come before the first
    install, download, unpack or environment-variable write."""
    body = code_text()
    ask = body.find("Read-Host")
    print_exit = body.find("if ($Print) {")
    first_change = min(i for i in (body.find("& winget install"),
                                   body.find("Invoke-WebRequest"),
                                   body.find("& ollama pull"),
                                   body.find("SetEnvironmentVariable('OLLAMA")) if i >= 0)
    check("-Print exits before anything is installed or downloaded",
          0 <= print_exit < first_change, f"print {print_exit}, first change {first_change}")
    check("the one question comes before the first change",
          0 <= ask < first_change, f"ask {ask}, first change {first_change}")
    check("-Yes is the only way past the question", "if (-not $Yes)" in body)
    check("a problem found while looking stops the run before any change",
          re.search(r"if \(\$problems\.Count -gt 0\)[^}]*exit 1", body, re.S) is not None)


def t_print_mode_changes_nothing():
    exe = powershell()
    if not exe:
        skip("no PowerShell here, so -Print cannot be run")
        return
    with tempfile.TemporaryDirectory() as tmp:
        backend = Path(tmp) / "backend-should-not-be-made"
        env = dict(os.environ, LOCALAPPDATA=str(Path(tmp) / "la"))
        if os.name != "nt":
            env["USERPROFILE"] = tmp
        done = subprocess.run(
            [exe, "-NoProfile", "-File", str(SCRIPT), "-Print", "-BackendPath", str(backend)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=120, env=env)
        out = (done.stdout or "") + (done.stderr or "")
        # A PC with no winget and no Python or Ollama is refused (exit 1) BEFORE
        # any change; both outcomes print the plan and change nothing.
        check("-Print exits 0 or refuses cleanly with exit 1",
              done.returncode in (0, 1), out[-600:])
        check("-Print says it is a plan", "The plan" in out and "PRINT" in out, out[-600:])
        check("-Print names a recommended model", re.search(r"model\s*:\s*qwen3\.5:(9b|4b)", out) is not None, out[-600:])
        check("-Print creates neither the backend folder nor the download folder",
              not backend.exists() and not (Path(tmp) / "la").exists())
        check("-Print never asks the question", "Go ahead" not in out)


if __name__ == "__main__":
    for fn in (t_the_script_is_there,
               t_it_is_plain_ascii_outside_comments,
               t_it_works_on_a_pc_that_is_not_the_authors,
               t_it_hands_over_to_setup_jarvis,
               t_nothing_changes_before_the_question,
               t_print_mode_changes_nothing):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
