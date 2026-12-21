- **2026-12-21 — The published phone APK is arm64 only:** The owner asked why the
  app grew and said yes to shrinking it. About a third of the 60 MB download was
  x86_64 libraries that only the CI emulator runs. CI's release build now makes
  one APK per ABI from one R8 run, publishes the arm64 one and starts the x86_64
  one on the emulator. This replaces "the emulator starts the exact published
  file": the arm64 file itself is no longer started by any machine before it is
  published. What stands in for that is `tools/check_apk_abi_split.py` (same dex,
  resources, manifest and library names), plus the signing, R8 keep and 16 KB
  checks on the arm64 file. Signing, SHA-256 manifest, file name, version number
  and the in-app updater are unchanged.
