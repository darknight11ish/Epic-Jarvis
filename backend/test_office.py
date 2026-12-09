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
ON, OFF = {"office": {"enabled": "on"}}, {}
ROWS = [["Item", "Cost"], ["Tea", "3"], ["=HYPERLINK(\"http://x\")", "+1"]]
DOC = [{"heading": "Plan"}, {"text": "First line."}, {"text": "Second <b>line</b> & more."}]
SLIDES = [{"title": "Hello", "bullets": ["One", "Two & three"]}, {"title": "End", "bullets": []}]

check("off by default", O.enabled(OFF) is False and O.enabled({"office": {"enabled": "off"}}) is False)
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
lp = O.plan("document", "Long", [{"text": "x" * 9000}], ON)
check("a long text is cut in the preview but says how much and is fully hashed",
      "more characters" in lp["preview"] and len(lp["preview"]) < 6200 and len(lp["sha256"]) == 64)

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

print(f"\n{len(PASSED)} ok, {len(FAILED)} failed")
sys.exit(1 if FAILED else 0)
