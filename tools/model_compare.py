r"""Compare the local models: speed, context size, plain answers, tool use.

    py -3 tools\model_compare.py run                      (every installed chat model)
    py -3 tools\model_compare.py run --models gemma4:26b qwen3.5:9b --parts speed context
    py -3 tools\model_compare.py run --max-ctx 32768      (do not test above 32k)
    py -3 tools\model_compare.py table                    (newest result per model)
    py -3 tools\model_compare.py context gemma4:26b       (its context rows in words)

Results are saved, dated, in the model-benchmarks folder inside Atlas's config
folder (nothing is overwritten), as a .json and a .md table. It never switches
the model Atlas uses. Needs Ollama on this PC; see jarvis_model_compare.py.
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "backend"))
import jarvis_model_compare as C  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--models", nargs="+")
    r.add_argument("--parts", nargs="+", choices=C.PARTS, default=list(C.PARTS))
    r.add_argument("--max-ctx", type=int, default=None)
    r.add_argument("--url", default=C.DEFAULT_BASE)
    r.add_argument("--out", default=None, help="folder for the results (default: the config folder)")
    sub.add_parser("table").add_argument("--out", default=None)
    c = sub.add_parser("context")
    c.add_argument("model")
    c.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    if a.cmd == "run":
        models = a.models or C.installed(a.url)
        if not models:
            print("No chat models found in Ollama.")
            return 1
        print("Testing:", ", ".join(models), "- this can take a long time and uses the graphics cards.")
        doc = C.run(models, a.parts, base=a.url, max_ctx=a.max_ctx, out_dir=a.out, say=print)
        print(C.table([doc]))
        print("Saved:", doc["saved_to"])
        return 0
    docs = C.load_all(a.out)
    print(C.table(docs) if a.cmd == "table" else C.context_detail(docs, a.model))
    return 0


if __name__ == "__main__":
    sys.exit(main())
