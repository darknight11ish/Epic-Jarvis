"""The Linux installer and updater plan correctly, and keep the project's rules.

`scripts/install-atlas-linux.sh` and `scripts/update-atlas-linux.sh` are the
Linux twins of `install-atlas.ps1` and `update-jarvis.ps1` (2026-12-12). A full
install needs a real Linux desktop PC, so this suite proves what can be proven
without one:
  - both scripts parse (`bash -n`);
  - `--print` on a pretend three-card PC (stand-in nvidia-smi, ollama,
    secret-tool and systemctl on a temporary PATH, and a temporary HOME)
    recommends the right model, plans the lanes, lists no problem, exits 0,
    and writes NOTHING under HOME;
  - with Ollama missing it names it and still changes nothing;
  - the scripts never use sudo, check the download's SHA-256, install the
    Python packages with their hashes checked, bind every lane to 127.0.0.1
    with the Windows lanes' settings, and never switch on linger themselves;
  - on Linux the desktop app builds a .deb and an AppImage, and the Windows
    build still makes exactly the msi and nsis installers.
Where there is no bash (Windows), the running half says NOT RUN - that is not
a pass.

    python3 test_linux_install.py
"""
from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
INSTALL = REPO / "scripts" / "install-atlas-linux.sh"
UPDATE = REPO / "scripts" / "update-atlas-linux.sh"
FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


STUBS = {
    "nvidia-smi": "#!/bin/sh\n"
                  "echo '0, GPU-aaaa-0000, NVIDIA GeForce RTX 2060, 12288'\n"
                  "echo '1, GPU-bbbb-1111, NVIDIA GeForce RTX 2080 SUPER, 8192'\n"
                  "echo '2, GPU-cccc-2222, NVIDIA GeForce RTX 2080 SUPER, 8192'\n",
    "ollama": "#!/bin/sh\nexit 0\n",
    "secret-tool": "#!/bin/sh\nexit 1\n",
    "systemctl": "#!/bin/sh\nexit 0\n",
}


def run(script, args, bindir, home, drop=()):
    for name, body in STUBS.items():
        p = bindir / name
        if name in drop:
            p.unlink(missing_ok=True)
            continue
        p.write_text(body, encoding="utf-8")
        p.chmod(p.stat().st_mode | stat.S_IEXEC)
    env = {
        "PATH": f"{bindir}{os.pathsep}/usr/bin{os.pathsep}/bin",
        "HOME": str(home),
        "LANG": "C.UTF-8",
    }
    done = subprocess.run(["bash", str(script), *args], capture_output=True, text=True,
                          env=env, timeout=60, stdin=subprocess.DEVNULL)
    return done.returncode, done.stdout + done.stderr


def running_half() -> None:
    for script in (INSTALL, UPDATE):
        done = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True)
        check(f"{script.name} parses", done.returncode == 0, done.stderr)

    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        bindir, home = tmp / "bin", tmp / "home"
        bindir.mkdir()
        home.mkdir()
        code, out = run(INSTALL, ["--print", "--lanes"], bindir, home)
        if "python   :" not in out:
            print("NOT RUN  the plan checks: this machine has no Python 3.11.5+ in /usr/bin"
                  " for the script to find. They did NOT run, and they did NOT pass.")
            return
        check("--print on a three-card PC exits 0", code == 0, out)
        check("... recommends the 9B model for the 12 GB card", "model    : qwen3.5:9b" in out, out)
        check("... plans both lanes on their ports and cards",
              "11436 using card 0" in out and "11435 using card 1" in out, out)
        check("... lists nothing to fix", "Fix these first" not in out, out)
        check("... and says nothing was changed", "PRINT mode: nothing was changed" in out, out)
        made = [str(p.relative_to(home)) for p in home.rglob("*")]
        check("... and wrote nothing under HOME", made == [], repr(made))

        code, out = run(INSTALL, ["--print"], bindir, home, drop=("ollama",))
        check("with Ollama missing, it names Ollama", "Ollama is not installed" in out, out)
        check("... and still changes nothing",
              code == 0 and [p for p in home.rglob("*")] == [], out)

        one = dict(STUBS)
        STUBS["nvidia-smi"] = "#!/bin/sh\necho '0, GPU-aaaa-0000, NVIDIA GeForce RTX 2060, 12288'\n"
        try:
            code, out = run(INSTALL, ["--print", "--lanes"], bindir, home)
        finally:
            STUBS.update(one)
        check("with one card, --lanes is refused in words", "It needs two or more" in out, out)

        code, out = run(UPDATE, ["--print"], bindir, home)
        check("the updater with no backend installed refuses, and changes nothing",
              code != 0 and "Install it first" in out and [p for p in home.rglob("*")] == [], out)


def text_half() -> None:
    inst = INSTALL.read_text(encoding="utf-8")
    upd = UPDATE.read_text(encoding="utf-8")
    for name, text in (("installer", inst), ("updater", upd)):
        code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
        check(f"the {name} never runs sudo", "sudo " not in code.replace("'sudo ", "").replace('"sudo ', ""))
        check(f"the {name} checks the download's SHA-256 against the published one",
              'sha256sum "$zip"' in text and '"$got" != "$want"' in text)
        check(f"the {name} installs packages with their hashes checked", "--require-hashes" in text)
        check(f"the {name} never switches on linger itself",
              all("enable-linger" not in line or line.lstrip().startswith(("say", "#"))
                  for line in text.splitlines()))
        check(f"the {name} opens no tunnel",
              not any(w in text.lower() for w in ("ngrok", "cloudflared", "tailscale funnel")))
    check("every lane listens on 127.0.0.1 only", "Environment=OLLAMA_HOST=127.0.0.1:$2" in inst)
    for setting in ("CUDA_VISIBLE_DEVICES=$3", "OLLAMA_VULKAN=0", "OLLAMA_MAX_LOADED_MODELS=1",
                    "OLLAMA_KV_CACHE_TYPE=q8_0", "OLLAMA_KEEP_ALIVE=-1", "OLLAMA_NUM_PARALLEL=1",
                    "OLLAMA_NO_CLOUD=1"):
        check(f"a lane carries the Windows lane setting {setting.split('=')[0]}",
              f"Environment={setting}" in inst)
    start_lane = (REPO / "scripts" / "start-lane.ps1").read_text(encoding="utf-8")
    check("... and start-lane.ps1 still sets OLLAMA_VULKAN=0, so the two agree",
          "OLLAMA_VULKAN" in start_lane)
    check("the lane unit names are the ones the backend looks for",
          "atlas-ollama-$1.service" in inst and
          'f"atlas-ollama-{lane_key}.service"' in
          (HERE / "jarvis_model_lanes.py").read_text(encoding="utf-8"))
    check("the backend service turns telemetry off like setup-jarvis.ps1 does",
          all(f"Environment={n}" in inst for n in
              ("HF_HUB_DISABLE_TELEMETRY=1", "DO_NOT_TRACK=1", "ANONYMIZED_TELEMETRY=False")))
    check("the updater never overwrites the settings file",
          '"./jarvis-framework.toml" ] && [ -f "$BACKEND/jarvis-framework.toml" ]; then continue' in upd)
    check("the updater never deletes from the backend folder",
          "rm " not in "\n".join(l for l in upd.splitlines() if "$BACKEND" in l))

    tauri = REPO / "jarvis-desktop" / "src-tauri"
    linux = json.loads((tauri / "tauri.linux.conf.json").read_text(encoding="utf-8"))
    base = json.loads((tauri / "tauri.conf.json").read_text(encoding="utf-8"))
    check("on Linux the desktop app builds a .deb and an AppImage",
          linux["bundle"]["targets"] == ["deb", "appimage"])
    check("the Windows build still makes exactly the msi and nsis installers",
          base["bundle"]["targets"] == ["msi", "nsis"])
    check("the Linux package asks for secret-tool, which saved keys need",
          "libsecret-tools" in linux["bundle"]["linux"]["deb"]["depends"])


def main() -> int:
    try:
        text_half()
        if shutil.which("bash") and os.name != "nt" and sys.platform.startswith("linux"):
            running_half()
        else:
            print("NOT RUN  the running half: this is not Linux with bash. It did NOT run, and it did NOT pass.")
    except Exception:
        traceback.print_exc()
        FAILED.append("the suite raised")
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
