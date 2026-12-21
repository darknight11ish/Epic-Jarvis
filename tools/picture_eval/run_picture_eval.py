"""run_picture_eval.py - a small scored test of looking closer at pictures:
find (where is X), zoom (read one part again) and the secret blackout on a
zoomed part, plus - on the owner's PC - whether the picture model reads a
zoomed part better than the whole picture.

    python3 tools/picture_eval/run_picture_eval.py                 # anywhere
    py -3 tools\\picture_eval\\run_picture_eval.py --reader real    # the PC's own text reader
    py -3 tools\\picture_eval\\run_picture_eval.py --reader real --model qwen2.5vl:7b
    ... --json result.json                                         # keep the numbers

THE PICTURES are drawn in memory by picture_cases.py (four cases: a settings
screen, a tall receipt, a busy dashboard, a screen with a made-up key in tiny
print). No picture file is kept in the repository and none is written.

THE READERS
  standin (default) - every word is a block of its own colour, "read" wherever
                      that colour is. Runs on any machine. It scores the
                      cutting, enlarging, finding and the blackout - NOT how
                      well letters are read. A full score here is the floor,
                      not a claim about real screenshots.
  real              - real letters, read by jarvis_ocr.read_text: whichever
                      reader this PC uses (Windows' own, or RapidOCR when it was
                      switched on). Needs Windows or RapidOCR; says so if not.

THE MODEL (only with --model, only with --reader real): the same model is
asked to read the WHOLE picture and then the ZOOMED part (the same request
shape Atlas sends, to Ollama at --url, which must be this PC). Scored by how
many of the words that part holds come back in its answer. This is the
number that says whether zooming helps the picture model; nothing here has
measured it yet.

Everything stays on this PC: the only address it ever calls is --url, and it
refuses any address that is not this PC.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
sys.path.insert(0, str(HERE))

import picture_cases as PC  # noqa: E402


def _load(backend: Path, need_framework: bool):
    sys.path.insert(0, str(backend))
    if (backend / "rebuilt").is_dir():
        sys.path.append(str(backend / "rebuilt"))
    try:
        import jarvis_framework  # noqa: F401
    except Exception:
        if need_framework:
            raise SystemExit("The real reader needs Atlas's own backend folder: pass --backend "
                             "with the folder Atlas runs from.")
        tmp = Path(tempfile.mkdtemp(prefix="picture-eval-"))
        fw = types.ModuleType("jarvis_framework")
        fw.CONFIG_DIR = fw.LOG_DIR = tmp
        fw.load_framework = lambda: {}
        fw.audit_log = lambda *a, **k: None
        fw.action_tier = lambda action: "ask"
        sys.modules["jarvis_framework"] = fw
    import jarvis_picture_look as PL
    return PL


def _inside(box, truth, pad=4):
    cx, cy = box[0] + box[2] / 2, box[1] + box[3] / 2
    return (truth[0] - pad <= cx <= truth[0] + truth[2] + pad
            and truth[1] - pad <= cy <= truth[1] + truth[3] + pad)


def _recall(words: list, text: str) -> float:
    if not words:
        return 1.0
    low = str(text or "").lower()
    return sum(1 for w in words if w.lower() in low) / len(words)


def run(reader_kind: str, PL, model: str = "", url: str = "") -> dict:
    out = {"reader": reader_kind, "model": model or None, "finds": [], "zooms": [],
           "started": time.strftime("%Y-%m-%d %H:%M:%S")}
    real = reader_kind == "real"
    if real:
        import jarvis_ocr
        reader_for = lambda case: jarvis_ocr.read_text  # noqa: E731
        draw = PC.draw_text
    else:
        # min_height 12: like a real reader, tiny print is missed in the whole
        # picture, so a zoom has something to win
        reader_for = lambda case: PC.block_reader(case, min_height=12)  # noqa: E731
        draw = PC.draw_blocks
    for case in PC.CASES:
        img, rd = draw(case), reader_for(case)
        truth = PC.drawn_boxes(case) if real else {w["text"]: w["box"] for w in PC.words_of(case)}
        for query, want in case["finds"]:
            got = PL.find(img, query, reader=rd)
            first = (got.get("matches") or [None])[0]
            boxes = [truth[t] for t in want if t in truth]
            union = (min(b[0] for b in boxes), min(b[1] for b in boxes),
                     max(b[0] + b[2] for b in boxes) - min(b[0] for b in boxes),
                     max(b[1] + b[3] for b in boxes) - min(b[1] for b in boxes))
            hit = bool(got.get("ok") and first and _inside(first["box"], union))
            out["finds"].append({"case": case["id"], "query": query, "hit": hit,
                                 "answer": got.get("answer") or got.get("why")})
        whole_words = ""
        try:
            whole_words = str(rd(img).get("text") or "")
        except Exception:
            pass
        for place, must, must_not in case["zooms"]:
            got = PL.zoom(img, place=place, reader=rd)
            words = got.get("words") or ""
            row = {"case": case["id"], "place": place, "ok": bool(got.get("ok")),
                   "zoom_recall": round(_recall(must, words), 3),
                   "whole_recall": round(_recall(must, whole_words), 3),
                   "outside_words_read": [w for w in must_not if w.lower() in words.lower()],
                   "why": got.get("why") or ""}
            if PC.FAKE_KEY in must_not:
                row["key_hidden"] = PC.FAKE_KEY not in json.dumps(
                    {k: v for k, v in got.items() if k != "png"})
            if model and got.get("ok"):
                ask_q = "Copy every word you can read."
                whole = PL.look(img, url=url, model=model, question=ask_q)
                part = PL.look(got["png"], url=url, model=model, question=ask_q)
                row["model_whole_recall"] = round(_recall(must, whole.get("said", "")), 3)
                row["model_zoom_recall"] = round(_recall(must, part.get("said", "")), 3)
                row["model_why"] = whole.get("why") or part.get("why") or ""
            out["zooms"].append(row)
    finds = out["finds"]
    zooms = [z for z in out["zooms"] if z["ok"]]
    out["score"] = {
        "find_hits": f"{sum(f['hit'] for f in finds)}/{len(finds)}",
        "zoom_recall": round(sum(z["zoom_recall"] for z in zooms) / max(1, len(zooms)), 3),
        "whole_picture_recall": round(sum(z["whole_recall"] for z in zooms) / max(1, len(zooms)), 3),
        "zooms_refused": len(out["zooms"]) - len(zooms),
        "keys_left_showing": sum(1 for z in out["zooms"] if z.get("key_hidden") is False),
    }
    if model:
        mz = [z for z in zooms if "model_zoom_recall" in z]
        out["score"]["model_whole_recall"] = round(
            sum(z["model_whole_recall"] for z in mz) / max(1, len(mz)), 3)
        out["score"]["model_zoom_recall"] = round(
            sum(z["model_zoom_recall"] for z in mz) / max(1, len(mz)), 3)
    return out


def report(res: dict) -> str:
    s = res["score"]
    lines = [f"Picture test - reader: {res['reader']}"
             + (f", model: {res['model']}" if res.get("model") else ""), ""]
    lines.append(f"  find landed on the right word:      {s['find_hits']}")
    lines.append(f"  words read in the zoomed parts:      {s['zoom_recall']:.0%}"
                 f"  (the same words read from the whole picture: {s['whole_picture_recall']:.0%})")
    lines.append(f"  zooms refused:                       {s['zooms_refused']}")
    lines.append(f"  made-up keys left showing:           {s['keys_left_showing']}  (must be 0)")
    if "model_zoom_recall" in s:
        lines.append(f"  model read, whole picture:           {s['model_whole_recall']:.0%}")
        lines.append(f"  model read, zoomed part:             {s['model_zoom_recall']:.0%}")
    misses = [f for f in res["finds"] if not f["hit"]]
    if misses:
        lines += ["", "  finds that missed:"]
        lines += [f"    {m['case']}: '{m['query']}' -> {m['answer']}" for m in misses]
    refused = [z for z in res["zooms"] if not z["ok"]]
    if refused:
        lines += ["", "  zooms refused:"]
        lines += [f"    {z['case']}: {z['place']} -> {z['why']}" for z in refused]
    if res["reader"] == "standin":
        lines += ["", "  This used the stand-in reader: it checks the cutting, enlarging,",
                  "  finding and blackout, not how well real letters are read.",
                  "  On the PC, run it again with --reader real (and --model)."]
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--reader", choices=("standin", "real"), default="standin")
    ap.add_argument("--model", default="", help="a picture model in Ollama on this PC")
    ap.add_argument("--url", default="http://127.0.0.1:11434")
    ap.add_argument("--backend", default=str(REPO / "backend"),
                    help="the folder Atlas runs from (for the real reader)")
    ap.add_argument("--json", default="", help="write the numbers to this file")
    a = ap.parse_args(argv)
    try:
        import PIL  # noqa: F401
    except Exception:
        print("Not run: this needs Pillow (pip install pillow), which draws the test pictures.")
        return 0
    if a.model and a.reader != "real":
        print("--model needs --reader real: the stand-in pictures are coloured blocks, "
              "not words a model could read.")
        return 2
    PL = _load(Path(a.backend), need_framework=False)
    if a.model and not PL.is_loopback(a.url):
        print("--url must be this PC (127.0.0.1 or localhost); nothing was sent.")
        return 2
    if a.reader == "real":
        import jarvis_ocr
        probe = jarvis_ocr.read_text(PC.draw_text(PC.CASES[0]))
        if not probe.get("ok"):
            print(f"Not run: this PC's text reader could not read a test picture - {probe.get('why')}")
            return 0
    res = run(a.reader, PL, model=a.model, url=a.url)
    print(report(res))
    if a.json:
        Path(a.json).write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n",
                                encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
