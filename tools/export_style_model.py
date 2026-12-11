#!/usr/bin/env python3
"""Make the files Write like me's optional style model needs.

    python3 tools/export_style_model.py OUT_FOLDER

NOT RUN IN CI AND NOT RUN BY ATLAS. It needs a computer with internet, `torch`,
`transformers` and `onnx` installed, and it downloads StyleDistance
(huggingface.co/StyleDistance/styledistance, MIT licence, about 0.1 billion
parameters, a roberta-base fine-tune). The owner agrees to that download
before anyone runs it; nothing in the backend runs it or fetches anything.

It writes three files into OUT_FOLDER, which the owner then copies to
`<settings folder>/models/styledistance/` on his PC:

    model.onnx       the encoder, dynamic-quantised to int8 (about 125 MB)
    tokenizer.json   the model's own tokenizer
    manifest.json    {"sha256": {"model.onnx": ..., "tokenizer.json": ...}}
                     which jarvis_voiceprint re-checks every time it loads them

and then turns it on with `style_model = true` under `[voiceprint]` in
jarvis-framework.toml. The backend mean-pools over real tokens and normalises,
which is what the model's sentence-transformers pooling does; this script
REFUSES to run if the model's own `1_Pooling/config.json` says anything else,
so a wrong pooling cannot be shipped by accident.

Honest limit: written without being able to run it (no network or torch in the
session that wrote it). The first real run is its test; check the printed
similarity of two near-identical sentences is close to 1 before trusting it.
"""
import hashlib
import json
import sys
from pathlib import Path

MODEL = "StyleDistance/styledistance"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main(argv) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    out = Path(argv[1])
    out.mkdir(parents=True, exist_ok=True)
    import torch
    from huggingface_hub import hf_hub_download
    from transformers import AutoModel, AutoTokenizer

    pooling = json.loads(Path(hf_hub_download(MODEL, "1_Pooling/config.json")).read_text())
    if not pooling.get("pooling_mode_mean_tokens"):
        print(f"REFUSED: the model's pooling is {pooling}, not mean pooling; "
              "jarvis_voiceprint only does mean pooling.")
        return 1

    tok = AutoTokenizer.from_pretrained(MODEL)
    model = AutoModel.from_pretrained(MODEL).eval()
    sample = tok(["hey, running late"], return_tensors="pt", padding=True)
    fp32 = out / "model_fp32.onnx"
    torch.onnx.export(
        model, (sample["input_ids"], sample["attention_mask"]), str(fp32),
        input_names=["input_ids", "attention_mask"], output_names=["last_hidden_state"],
        dynamic_axes={"input_ids": {0: "b", 1: "t"}, "attention_mask": {0: "b", 1: "t"},
                      "last_hidden_state": {0: "b", 1: "t"}},
        opset_version=17)
    from onnxruntime.quantization import QuantType, quantize_dynamic
    quantize_dynamic(str(fp32), str(out / "model.onnx"), weight_type=QuantType.QInt8)
    fp32.unlink()
    tok.backend_tokenizer.save(str(out / "tokenizer.json"))
    manifest = {"model": MODEL, "licence": "MIT",
                "sha256": {"model.onnx": sha256(out / "model.onnx"),
                           "tokenizer.json": sha256(out / "tokenizer.json")}}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("wrote", [p.name for p in out.iterdir()])
    print("Check by hand: two near-identical sentences should score near 1 in "
          "jarvis_voiceprint.style_similarity before you trust this.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
