#!/usr/bin/env python3
"""Copy the vendored llama.cpp source into vendor/llama.cpp, file by file, from
a checkout of PrivateLM at the pinned commit, and refuse anything that does not
match licenses/llama.cpp-tree.sha256 (byte for byte, allowing only the Windows
line endings that manifest was written with).

    python3 vendor_from_manifest.py <path to .../cpp/llama.cpp in the checkout>

Only the files the manifest lists are copied (the same exclusions as the
2026-11-13 build: no examples, tests, tools, docs, python, scripts or
binaries). The manifest's own sha256 must equal the tree hash recorded in
PROVENANCE.json, so neither file can be changed alone. Standard library only;
no network. Used by .github/workflows/native-arm-build.yml.
"""
import hashlib
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
MANIFEST = os.path.join(HERE, "licenses", "llama.cpp-tree.sha256")
PROVENANCE = os.path.join(HERE, "PROVENANCE.json")
DEST = os.path.join(HERE, "vendor", "llama.cpp")


def sha(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def matches(path: str, digest: str) -> bool:
    """The file's bytes, or the same bytes with Windows line endings: the
    2026-11-13 manifest was written from a Windows checkout (git turned every
    LF into CRLF there), and a Linux checkout of the same commit has LF."""
    if sha(path) == digest:
        return True
    data = open(path, "rb").read()
    crlf = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
    return hashlib.sha256(crlf).hexdigest() == digest


def main(argv) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    src = os.path.abspath(argv[1])
    want_tree = json.load(open(PROVENANCE, encoding="utf-8"))["source"]["llama_cpp"]["tree_hash"]["sha256"]
    have_tree = sha(MANIFEST)
    if have_tree != want_tree:
        print(f"FAIL  manifest sha256 {have_tree} is not PROVENANCE's tree hash {want_tree}")
        return 1
    rows = []
    with open(MANIFEST, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line:
                continue
            path, digest = line.rsplit("\t", 1)
            if path.startswith("/") or ".." in path.split("/"):
                print(f"FAIL  unsafe path in manifest: {path}")
                return 1
            rows.append((path, digest))
    if os.path.exists(DEST):
        print(f"FAIL  {DEST} already exists; start from a clean checkout")
        return 1
    bad = 0
    for path, digest in rows:
        s = os.path.join(src, *path.split("/"))
        if not os.path.isfile(s):
            print(f"FAIL  missing {path}")
            bad += 1
            continue
        if not matches(s, digest):
            print(f"FAIL  {path}: {sha(s)} does not match {digest}")
            bad += 1
            continue
        d = os.path.join(DEST, *path.split("/"))
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copyfile(s, d)
    if bad:
        print(f"FAIL  {bad} of {len(rows)} files did not match; nothing should be built")
        shutil.rmtree(DEST, ignore_errors=True)
        return 1
    print(f"OK  {len(rows)} files copied, every one matching the manifest (tree {want_tree})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
