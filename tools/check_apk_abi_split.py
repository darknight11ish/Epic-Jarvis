#!/usr/bin/env python3
"""The published (arm64) APK and the emulator-tested (x86_64) APK are one app.

    python3 tools/check_apk_abi_split.py ARM64.apk X86_64.apk

CI builds one release APK per ABI. The emulator can only start the x86_64 one,
and the phone gets the arm64 one, so starting the first says something about
the second only if they differ in native libraries and nothing else. Checked:
each holds `lib/<its own ABI>/` only, both carry the same library names, and
every other entry (dex, resources, manifest, assets) is the same. META-INF/ is
left out, as it is where signatures live. The one difference allowed is a
library named in ARM64_ONLY, which only the phone's build carries.

Exit 0 when that holds, 1 otherwise.
"""

from __future__ import annotations

import sys
import zipfile

# Built for newer Arm chips only. NativeVariant.kt loads it when every core has
# the instructions; an x86_64 build of it does not exist.
ARM64_ONLY = {"libjarvis_llama_armv82.so"}


def split(path: str) -> tuple[set[str], set[str], dict[str, int]]:
    """(ABIs, native library names, {other entry: CRC}) of one APK."""
    abis: set[str] = set()
    libs: set[str] = set()
    rest: dict[str, int] = {}
    with zipfile.ZipFile(path) as zf:
        for info in zf.infolist():
            parts = info.filename.split("/")
            if parts[0] == "lib" and len(parts) == 3:
                abis.add(parts[1])
                libs.add(parts[2])
            elif parts[0] != "META-INF":
                rest[info.filename] = info.CRC
    return abis, libs, rest


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: check_apk_abi_split.py ARM64.apk X86_64.apk")
        return 1
    (abis_a, libs_a, rest_a), (abis_x, libs_x, rest_x) = split(argv[0]), split(argv[1])
    problems = []
    if abis_a != {"arm64-v8a"}:
        problems.append(f"{argv[0]} holds {sorted(abis_a)}, expected arm64-v8a only")
    if abis_x != {"x86_64"}:
        problems.append(f"{argv[1]} holds {sorted(abis_x)}, expected x86_64 only")
    if libs_a - ARM64_ONLY != libs_x:
        problems.append(f"native libraries differ: {sorted((libs_a - ARM64_ONLY) ^ libs_x)}")
    differ = sorted(n for n in rest_a.keys() | rest_x.keys() if rest_a.get(n) != rest_x.get(n))
    if differ:
        problems.append(f"{len(differ)} other entries differ: {differ[:10]}")
    for p in problems:
        print(f"FAIL: {p}")
    if not problems:
        print(f"Same app: {len(rest_a)} shared entries, {len(libs_a)} libraries per ABI.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
