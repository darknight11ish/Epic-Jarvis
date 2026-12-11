"""jarvis_office: preview-then-approve, off by default, no overwrite, safe cells,
and the files open in real readers where those are installed. No model, no network.

    python3 test_office.py
"""
import os
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import require_shipped  # noqa: E402
require_shipped("jarvis_office.py")
import jarvis_office as O  # noqa: E402

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


tmp = tempfile.mkdtemp()
out = os.path.join(tmp, "Atlas documents")
os.environ["JARVIS_OFFICE_FOLDER"] = out
ON, OFF = {"office": {"enabled": "on"}}, {"office": {"enabled": "off"}}
ROWS = [["Item", "Cost"], ["Tea", "3"], ["=HYPERLINK(\"http://x\")", "+1"]]
DOC = [{"heading": "Plan"}, {"text": "First line."}, {"text": "Second <b>line</b> & more."}]
SLIDES = [{"title": "Hello", "bullets": ["One", "Two & three"]}, {"title": "End", "bullets": []}]

check("switched off by the settings line, on otherwise (the folder list and the card are the real switch)",
      O.enabled(OFF) is False and O.enabled({}) is True and O.enabled(ON) is True)
check("plan while off is refused", O.plan("spreadsheet", "x", ROWS, OFF)["ok"] is False)
check("create while off is refused", O.create({"ok": True, "_content": []}, True, OFF)["ok"] is False)

p = O.plan("spreadsheet", "Budget: 2026/12", ROWS, ON)
check("plan returns a preview and writes nothing", p["ok"] and not os.path.exists(out), str(p))
check("file name is made safe", Path(p["path"]).name == "Budget 2026 12.xlsx", p["path"])
check("card text says nothing is overwritten", "overwritten" in p["card"] and p["action"] == "office_create_file")
check("create without approval refuses", O.create(p, False, ON)["ok"] is False and not os.path.exists(out))
check("create with a truthy non-True refuses", O.create(p, "yes", ON)["ok"] is False)

check("the card shows the full text and a fingerprint",
      "=HYPERLINK" in p["card"] and "Tea | 3" in p["preview"] and p["sha256"][:16] in p["card"], p["card"])
tam = dict(p, _content=[["changed after approval"]])
check("content changed after the card is refused", O.create(tam, True, ON)["ok"] is False and not os.path.exists(out))
lp = O.plan("document", "Long", [{"text": "x\ny" * 9000}], ON)
check("a long text is cut in the preview but says how much and is fully hashed",
      "more characters" in lp["preview"] and len(__import__("json").dumps({"text": lp["card"]})) < 4000 and len(lp["sha256"]) == 64)

r = O.create(p, True, ON)
check("approved create writes the file", r["ok"] and os.path.getsize(r["path"]) == r["bytes"], str(r))
r2 = O.create(p, True, ON)
check("a second create never overwrites", r2["ok"] and r2["path"] != r["path"] and "(2)" in r2["path"], str(r2))

d = O.create(O.plan("document", "Notes", DOC, ON), True, ON)
s = O.create(O.plan("slides", "Deck", SLIDES, ON), True, ON)
check("document and slides write", d["ok"] and s["ok"], f"{d} {s}")
for res in (r, d, s):
    z = zipfile.ZipFile(res["path"])
    check(f"{Path(res['path']).suffix} is a good zip", z.testzip() is None and z.namelist()[0] == "[Content_Types].xml")

x = zipfile.ZipFile(r["path"]).read("xl/worksheets/sheet1.xml").decode()
check("cells are text, never formulas", "<f>" not in x and "=HYPERLINK" in x and 't="inlineStr"' in x)

# refusals
check("unknown kind refused", O.plan("macro", "x", ROWS, ON)["ok"] is False)
check("empty content refused", O.plan("slides", "x", [], ON)["ok"] is False)
check("ragged rows refused", O.plan("spreadsheet", "x", ["a"], ON)["ok"] is False)
check("drive top refused", O.folder_check(Path("C:\\")) is not None and O.folder_check(Path("/")) is not None)
check("system folder refused", O.folder_check(Path("C:/Windows/Temp")) is not None)
check("relative folder refused", O.folder_check(Path("docs")) is not None)
os.environ["JARVIS_OFFICE_FOLDER"] = "/usr/lib/AppData/x" if os.name != "nt" else "C:\\Users\\x\\AppData\\x"
check("plan refuses a bad folder", O.plan("document", "x", DOC, ON)["ok"] is False)
os.environ["JARVIS_OFFICE_FOLDER"] = out
check("reserved name is changed", O.safe_name("CON", "document") == "CON file.docx")
big = O.plan("spreadsheet", "big", [["a"] * 500] * 5000, ON)
check("caps are applied", big["ok"] and "2000 rows" in big["summary"] and "50 columns" in big["summary"], str(big.get("summary")))
check("control characters are removed", "\x01" not in O._clean("a\x01b", 10))

# real readers, where installed
try:
    import openpyxl
    wb = openpyxl.load_workbook(r["path"])
    ws = wb.active
    check("openpyxl reads the sheet", ws["A1"].value == "Item" and ws["A3"].value.startswith("=HYPERLINK") and ws["A3"].data_type == "s", str(ws["A3"].data_type))
except ImportError:
    print("skip  openpyxl not installed")
try:
    import docx
    dd = docx.Document(d["path"])
    check("python-docx reads the document", [q.text for q in dd.paragraphs][:3] == ["Notes", "Plan", "First line."], str([q.text for q in dd.paragraphs]))
except ImportError:
    print("skip  python-docx not installed")
try:
    import pptx
    pr = pptx.Presentation(s["path"])
    texts = [[sh.text_frame.text for sh in sl.shapes] for sl in pr.slides]
    check("python-pptx reads the slides", len(pr.slides) == 2 and texts[0][0] == "Hello" and "Two & three" in texts[0][1], str(texts))
except ImportError:
    print("skip  python-pptx not installed")

# a bullets string is split into lines, not into letters
bs = O.plan("slides", "B", [{"title": "T", "bullets": "one\ntwo"}], ON)
check("slides: a bullets string becomes lines", "- one" in bs["preview"] and "- two" in bs["preview"] and "- o\n" not in bs["preview"], bs.get("preview"))
# the chat door
fold = os.path.join(tmp, "listed")
os.makedirs(fold)
ASK = lambda a: "ask"
st, card = O.prepare({"kind": "sheet", "title": "Trip costs", "rows": [["Item", "Cost"], ["Train", "40"]]},
                     tier_of=ASK, listed=[fold], framework=ON)
check("door: prepare plans inside the listed folder and writes nothing",
      st["path"].startswith(fold) and not os.listdir(fold) and "Train | 40" in card, card)
res = O.make(st, ON)
check("door: make writes the one file", res["ok"] and os.path.exists(res["path"]) and "Made" in res["say"], str(res))
check("door: a second file of the same name gets (2)",
      O.make(O.prepare({"kind": "excel", "title": "Trip costs", "rows": [["a"]]}, tier_of=ASK, listed=[fold], framework=ON)[0], ON)["path"].endswith("(2).xlsx"))
def refuses(args, **kw):
    try:
        O.prepare(args, framework=kw.pop("framework", ON), **kw)
        return None
    except ValueError as e:
        return str(e)
check("door: no listed folder is a plain refusal", "no folder" in (refuses({"kind": "doc", "text": "x"}, tier_of=ASK, listed=[]) or ""))
check("door: a looser tier is refused (the belt under the card)", "asks first" in (refuses({"kind": "doc", "text": "x"}, tier_of=lambda a: "auto", listed=[fold]) or "").lower() or "ask" in (refuses({"kind": "doc", "text": "x"}, tier_of=lambda a: "auto", listed=[fold]) or ""))
check("door: off switch refuses", refuses({"kind": "doc", "text": "x"}, tier_of=ASK, listed=[fold], framework=OFF) is not None)
check("door: unknown kind refused", "Say what to make" in (refuses({"kind": "macro"}, tier_of=ASK, listed=[fold]) or ""))
check("door: empty content refused", refuses({"kind": "doc", "text": ""}, tier_of=ASK, listed=[fold]) is not None)
check("door: a made file is never planned over an existing name",
      O.prepare({"kind": "doc", "title": "Trip costs", "text": "hello"}, tier_of=ASK, listed=[fold], framework=ON)[0]["path"].endswith("Trip costs.docx"))

# through the agent: the tool's own lookup name, prepare and run
try:
    import jarvis_agent as AG
except Exception as exc:                          # noqa: BLE001
    AG = None
    print(f"skip  jarvis_agent not importable here ({type(exc).__name__})")
if AG is not None:
    tool = AG.TOOLS["my_files"]
    check("agent: make_file is decided under office_create_file, convert and reads unchanged",
          tool.gate_lookup_name({"action": "make_file"}) == "office_create_file"
          and tool.gate_lookup_name({"action": "convert"}) == "convert_images"
          and tool.gate_lookup_name({"action": "find"}) == "file_read")
    O._listed_folders = lambda: [fold]
    O._tier = lambda a: "ask"
    st2, said = AG._prepare_my_files({"action": "make_file", "kind": "slides", "title": "Agent deck",
                                      "slides": [{"title": "Hi", "bullets": ["a", "b"]}]})
    check("agent: prepare returns the plan and the full-text card", said.count("[Slide 1] Hi") == 1 and st2["kind"] == "slides", said)
    r3 = AG._run_my_files({"action": "make_file"}, st2)
    check("agent: run writes the one file", r3.get("ok") and os.path.exists(r3["path"]), str(r3))
    check("agent: run with no plan writes nothing", AG._run_my_files({"action": "make_file"}, None).get("ok") is False)
    try:
        AG._prepare_my_files({"action": "make_file", "kind": "slides"})
        check("agent: a plan with no slides is refused", False)
    except ValueError:
        check("agent: a plan with no slides is refused", True)

print(f"\n{len(PASSED)} ok, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
