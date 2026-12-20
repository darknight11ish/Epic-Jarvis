"""Write the phone's Moonshine token list from Moonshine's tokenizer.json.

The phone only ever DECODES (token ids -> words), so it does not need the
2 MB tokenizer.json with its merge table: it needs each id's piece, in id
order. This writes one piece per line, with three escapes so a piece that
holds a line break stays on its line:

    backslash -> \\\\      carriage return -> \\r      line feed -> \\n

Run it with the tokenizer.json that ships with the model:

    py -3 tools/gen_moonshine_tokens.py path/to/tokenizer.json \
        jarvis-client/app/src/main/assets/speech/moonshine-tiny/tokens.txt

The tokenizer.json used for the shipped list is the one in Useful Sensors'
`useful-moonshine-onnx` package on PyPI (moonshine_onnx/assets/tokenizer.json),
the same one their own `transcribe()` decodes with. Ids the tokenizer marks
special (<unk>, <s>, </s> and the <<ST_n>> markers) are written as an empty
line: the phone skips them, exactly as `decode(skip_special_tokens=True)` does.
"""

import json
import sys


def pieces(tokenizer: dict) -> list:
    vocab = tokenizer["model"]["vocab"]
    special = {a["id"] for a in tokenizer.get("added_tokens", []) if a.get("special")}
    size = max(max(vocab.values()), max(special, default=-1)) + 1
    out = [""] * size
    for piece, i in vocab.items():
        out[i] = "" if i in special else piece
    for a in tokenizer.get("added_tokens", []):
        if not a.get("special"):
            out[a["id"]] = a["content"]
    return out


def escape(piece: str) -> str:
    return piece.replace("\\", "\\\\").replace("\r", "\\r").replace("\n", "\\n")


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    with open(argv[1], encoding="utf-8") as f:
        tok = json.load(f)
    lines = [escape(p) for p in pieces(tok)]
    with open(argv[2], "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print(f"wrote {len(lines)} pieces to {argv[2]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
