"""jarvis_office.py - the safe core of the office helpers (2026-12-09).

WHAT IT IS, IN PLAIN WORDS
    Makes a NEW spreadsheet (.xlsx), document (.docx) or slide deck (.pptx)
    from text you give it, in one folder on this PC. It never opens, edits or
    overwrites a file you already have, and it never runs Word, Excel or
    PowerPoint. The files are written directly, with the standard library only.

THE TWO STEPS (the approval card sits between them)
    plan(...)    checks the request and returns a PREVIEW (file name, folder,
                 size, what is in it). Writes nothing. The card shows this.
    create(plan) writes the file, and only when the caller passes
                 approved=True, which only an approved card may do.

THE RULES IT KEEPS
    * Off until you give it a folder: the chat door (`my_files` action
      `make_file`) writes only inside a folder you listed under "Folders Atlas
      may look in", which is empty by default, and every file asks first (the
      gate action `office_create_file`, tier ask, refused at any other tier).
      `[office] enabled = "off"` in jarvis-framework.toml switches the door off
      even then. (The first version said "on to enable"; 2026-12-11 the owner
      chose the chat door, and a feature with no way to switch it on is no
      feature - see decisions.d/2026-12-11-office-files-chat-door.md.)
    * Without a listed folder (the core's own tests), one output folder
      (`[office] folder`, else "Atlas documents" in the Documents folder).
      Never a drive's top, never Windows, Program Files or AppData. The file
      name is made safe; an existing file is never overwritten (a second one
      gets " (2)").
    * Spreadsheet cells are written as plain text, never as formulas, so a
      cell that starts with = + - or @ cannot run anything when opened.
    * Local only: no network, no import of any sender, memory or learner.
    * Size caps on rows, columns, slides, paragraphs and characters.
    The chat door is `prepare()` and `make()` below, reached from jarvis_agent.py.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import zipfile
from pathlib import Path
from typing import Optional
from xml.sax.saxutils import escape

try:
    import jarvis_framework as fw
except Exception:                                   # noqa: BLE001
    fw = None

KINDS = ("spreadsheet", "document", "slides")
EXT = {"spreadsheet": ".xlsx", "document": ".docx", "slides": ".pptx"}
MAX_ROWS = 2000
MAX_COLS = 50
MAX_CELL = 2000
MAX_PARAS = 1000
MAX_SLIDES = 60
MAX_BULLETS = 12
MAX_TEXT = 500
ACTION = "office_create_file"           # the gate action the door will use (ask tier)

_LOCK = threading.RLock()
OFF_MESSAGE = ("The office helpers are switched off in the settings file "
               "(`[office] enabled = \"off\"`). Remove that line and I will make new files "
               "in a folder you listed.")
NO_FOLDER = ("I have no folder to put it in. Add a folder under \"Folders Atlas may look in\" "
             "(Settings), then ask again - I only make new files inside a folder you listed.")
NOT_ASKED = ("I will not make a file unless it asks you first, and \"What asks first\" is set "
             "to {tier} for this. Put it back to ask.")

_BAD_XML = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]")
_BAD_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}
_REFUSED_PARTS = ("windows", "program files", "program files (x86)", "appdata", "programdata", "system32")


def enabled(framework: Optional[dict] = None) -> bool:
    """On unless `[office] enabled` says "off". The real switch is that a file
    is only ever made inside a folder the owner listed (empty by default) and
    that every file asks first; this line is the kill switch on top."""
    try:
        if framework is None:
            import jarvis_framework
            framework = jarvis_framework.load_framework() or {}
        raw = (framework.get("office") or {}).get("enabled")
    except Exception:                               # noqa: BLE001 - fail closed
        return False
    return str(raw if raw is not None else "on").strip().lower() not in ("off", "false", "no", "0")


def _clean(text, limit: int) -> str:
    return _BAD_XML.sub("", str(text if text is not None else ""))[:limit]


def folder_check(path: Path) -> Optional[str]:
    """None if this folder may be written to, else the plain reason it may not."""
    try:
        p = Path(os.path.expanduser(str(path)))
        if not p.is_absolute():
            return "The folder must be a full path."
        parts = [x.lower() for x in p.parts]
        if len(parts) <= 1 or (len(parts) == 2 and p.drive):
            return "I will not write to the top of a drive."
        if any(x in _REFUSED_PARTS for x in parts):
            return "I will not write into a system or program folder."
        if len(parts) <= 3 and parts[-1] in ("users", "home"):
            return "I will not write straight into the whole user folder."
        import jarvis_documents
        why = jarvis_documents.off_limits(str(p), write=True)
        if why:
            return why
    except Exception:                               # noqa: BLE001
        return "That folder is not usable."
    return None


def output_folder(framework: Optional[dict] = None) -> Path:
    custom = ""
    try:
        if framework is None and fw is not None:
            framework = fw.load_framework() or {}
        custom = str((framework or {}).get("office", {}).get("folder") or "").strip()
    except Exception:                               # noqa: BLE001
        custom = ""
    custom = os.environ.get("JARVIS_OFFICE_FOLDER") or custom
    if custom:
        return Path(os.path.expanduser(custom))
    return Path(os.path.expanduser("~")) / "Documents" / "Atlas documents"


def safe_name(title: str, kind: str) -> str:
    base = _BAD_NAME.sub(" ", _clean(title, 200)).strip(" .")
    base = re.sub(r"\s+", " ", base)[:80].strip(" .") or "Atlas file"
    if base.lower() in _RESERVED:
        base += " file"
    return base + EXT[kind]


def _free_path(folder: Path, name: str) -> Path:
    p = folder / name
    n = 2
    stem, ext = os.path.splitext(name)
    while p.exists():
        p = folder / f"{stem} ({n}){ext}"
        n += 1
    return p


# -------------------------------------------------------------------- writers --

def _col(n: int) -> str:
    s = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def _xlsx(title: str, rows: list) -> bytes:
    body = []
    for i, row in enumerate(rows, 1):
        cells = "".join(
            f'<c r="{_col(j)}{i}" t="inlineStr"><is><t xml:space="preserve">{escape(c)}</t></is></c>'
            for j, c in enumerate(row) if c != "")
        body.append(f'<row r="{i}">{cells}</row>')
    sheet = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
             f'<sheetData>{"".join(body)}</sheetData></worksheet>')
    name = escape(re.sub(r"[\[\]:*?/\\]", " ", title)[:31].strip() or "Sheet1", {'"': "&quot;"})
    parts = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>',
        "xl/workbook.xml": f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="{name}" sheetId="1" r:id="rId1"/></sheets></workbook>',
        "xl/_rels/workbook.xml.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
        "xl/worksheets/sheet1.xml": sheet,
    }
    return _zip(parts)


def _docx(title: str, paras: list) -> bytes:
    def p(text, style=None):
        st = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
        return f'<w:p>{st}<w:r><w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p>'
    out = [p(title, "Title")] + [p(t, "Heading1" if h else None) for h, t in paras]
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
           f'<w:body>{"".join(out)}</w:body></w:document>')
    styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
              '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
              '<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:rPr><w:b/><w:sz w:val="48"/></w:rPr></w:style>'
              '<w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/><w:basedOn w:val="Normal"/><w:rPr><w:b/><w:sz w:val="32"/></w:rPr></w:style>'
              '</w:styles>')
    parts = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/_rels/document.xml.rels": '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>',
        "word/document.xml": doc,
        "word/styles.xml": styles,
    }
    return _zip(parts)


_NS = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
       'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
       'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"')
_HDR = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
_GRP = ('<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>')


def _box(i: int, name: str, x: int, y: int, cx: int, cy: int, paras: list, size: int, bold: bool) -> str:
    runs = "".join(
        f'<a:p><a:r><a:rPr lang="en-US" sz="{size}" b="{1 if bold else 0}"/><a:t>{escape(t)}</a:t></a:r></a:p>'
        for t in paras) or '<a:p><a:endParaRPr lang="en-US"/></a:p>'
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{i}" name="{name}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
            f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
            f'<p:txBody><a:bodyPr wrap="square"/><a:lstStyle/>{runs}</p:txBody></p:sp>')


def _pptx(title: str, slides: list) -> bytes:
    n = len(slides)
    parts = {}
    ct = ['<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
          '<Default Extension="xml" ContentType="application/xml"/>',
          '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>',
          '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>',
          '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>',
          '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>']
    for i in range(1, n + 1):
        ct.append(f'<Override PartName="/ppt/slides/slide{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>')
    parts["[Content_Types].xml"] = f'{_HDR}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">{"".join(ct)}</Types>'
    R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    parts["_rels/.rels"] = f'{_HDR}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="{R}/officeDocument" Target="ppt/presentation.xml"/></Relationships>'
    ids = "".join(f'<p:sldId id="{255 + i}" r:id="rId{i + 1}"/>' for i in range(1, n + 1))
    parts["ppt/presentation.xml"] = (f'{_HDR}<p:presentation {_NS}><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
                                     f'<p:sldIdLst>{ids}</p:sldIdLst><p:sldSz cx="12192000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>')
    rels = [f'<Relationship Id="rId1" Type="{R}/slideMaster" Target="slideMasters/slideMaster1.xml"/>']
    rels += [f'<Relationship Id="rId{i + 1}" Type="{R}/slide" Target="slides/slide{i}.xml"/>' for i in range(1, n + 1)]
    parts["ppt/_rels/presentation.xml.rels"] = f'{_HDR}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">{"".join(rels)}</Relationships>'
    parts["ppt/slideMasters/slideMaster1.xml"] = (
        f'{_HDR}<p:sldMaster {_NS}><p:cSld><p:spTree>{_GRP}</p:spTree></p:cSld>'
        '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
        '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>')
    parts["ppt/slideMasters/_rels/slideMaster1.xml.rels"] = (
        f'{_HDR}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'<Relationship Id="rId1" Type="{R}/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
        f'<Relationship Id="rId2" Type="{R}/theme" Target="../theme/theme1.xml"/></Relationships>')
    parts["ppt/slideLayouts/slideLayout1.xml"] = (
        f'{_HDR}<p:sldLayout {_NS} type="blank"><p:cSld name="Blank"><p:spTree>{_GRP}</p:spTree></p:cSld></p:sldLayout>')
    parts["ppt/slideLayouts/_rels/slideLayout1.xml.rels"] = (
        f'{_HDR}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        f'<Relationship Id="rId1" Type="{R}/slideMaster" Target="../slideMasters/slideMaster1.xml"/></Relationships>')
    parts["ppt/theme/theme1.xml"] = (
        f'{_HDR}<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="Atlas"><a:themeElements>'
        '<a:clrScheme name="Atlas"><a:dk1><a:srgbClr val="000000"/></a:dk1><a:lt1><a:srgbClr val="FFFFFF"/></a:lt1><a:dk2><a:srgbClr val="1F2937"/></a:dk2><a:lt2><a:srgbClr val="F3F4F6"/></a:lt2>'
        '<a:accent1><a:srgbClr val="2563EB"/></a:accent1><a:accent2><a:srgbClr val="059669"/></a:accent2><a:accent3><a:srgbClr val="D97706"/></a:accent3><a:accent4><a:srgbClr val="DC2626"/></a:accent4><a:accent5><a:srgbClr val="7C3AED"/></a:accent5><a:accent6><a:srgbClr val="0891B2"/></a:accent6>'
        '<a:hlink><a:srgbClr val="2563EB"/></a:hlink><a:folHlink><a:srgbClr val="7C3AED"/></a:folHlink></a:clrScheme>'
        '<a:fontScheme name="Atlas"><a:majorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont><a:minorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont></a:fontScheme>'
        '<a:fmtScheme name="Atlas"><a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst>'
        '<a:lnStyleLst><a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln><a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln><a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst>'
        '<a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>'
        '<a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst></a:fmtScheme>'
        '</a:themeElements></a:theme>')
    for i, (head, bullets) in enumerate(slides, 1):
        shapes = _box(2, "Title", 609600, 365760, 10972800, 1000000, [head], 3600, True)
        shapes += _box(3, "Body", 609600, 1600000, 10972800, 4600000, bullets, 2400, False)
        parts[f"ppt/slides/slide{i}.xml"] = f'{_HDR}<p:sld {_NS}><p:cSld><p:spTree>{_GRP}{shapes}</p:spTree></p:cSld></p:sld>'
        parts[f"ppt/slides/_rels/slide{i}.xml.rels"] = (
            f'{_HDR}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'<Relationship Id="rId1" Type="{R}/slideLayout" Target="../slideLayouts/slideLayout1.xml"/></Relationships>')
    return _zip(parts)


def _zip(parts: dict) -> bytes:
    import io
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in parts.items():          # [Content_Types].xml comes first
            z.writestr(zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0)), text.encode("utf-8"), zipfile.ZIP_DEFLATED)
    return buf.getvalue()


# ----------------------------------------------------------------- the two steps --

def _normalise(kind: str, content):
    """Return (clean_content, summary) or (None, reason)."""
    if kind == "spreadsheet":
        if not isinstance(content, (list, tuple)) or not content:
            return None, "A spreadsheet needs rows: a list of lists of cells."
        rows = []
        for r in list(content)[:MAX_ROWS]:
            if not isinstance(r, (list, tuple)):
                return None, "Every spreadsheet row must be a list of cells."
            rows.append([_clean(c, MAX_CELL) for c in list(r)[:MAX_COLS]])
        return rows, f"{len(rows)} rows, up to {max(len(r) for r in rows)} columns, all plain text"
    if kind == "document":
        if isinstance(content, str):
            content = [{"text": t} for t in re.split(r"\n\s*\n", content) if t.strip()]
        if not isinstance(content, (list, tuple)) or not content:
            return None, "A document needs paragraphs."
        paras = []
        for item in list(content)[:MAX_PARAS]:
            if isinstance(item, str):
                item = {"text": item}
            if not isinstance(item, dict):
                return None, "Every paragraph must be text or {heading|text}."
            if item.get("heading"):
                paras.append((True, _clean(item["heading"], MAX_TEXT)))
            elif str(item.get("text") or "").strip():
                paras.append((False, _clean(item["text"], 20000)))
        if not paras:
            return None, "A document needs some text."
        return paras, f"{len(paras)} paragraphs ({sum(1 for h, _ in paras if h)} headings)"
    if kind == "slides":
        if not isinstance(content, (list, tuple)) or not content:
            return None, "A slide deck needs slides: a list of {title, bullets}."
        slides = []
        for s in list(content)[:MAX_SLIDES]:
            if not isinstance(s, dict):
                return None, "Every slide must be {title, bullets}."
            raw = s.get("bullets") or []
            if isinstance(raw, str):                 # a model may send one string
                raw = [x for x in raw.splitlines() if x.strip()]
            bullets = [_clean(b, MAX_TEXT) for b in list(raw)[:MAX_BULLETS] if str(b).strip()]
            slides.append((_clean(s.get("title"), MAX_TEXT) or "Untitled", bullets))
        return slides, f"{len(slides)} slides"
    return None, "Kind must be spreadsheet, document or slides."


PREVIEW_CHARS = 3000
#: The gate stores a card's detail as json.dumps(detail)[:4000]; a card longer
#: than that would be cut mid-text and the agent refuses it (_card_would_be_cut).
#: So the preview shrinks until the whole card fits under this, and says how
#: much it hid; the fingerprint covers all of it either way.
CARD_JSON_LIMIT = 3800


def _text_of(kind: str, clean) -> str:
    """Every word the file will hold, as plain lines - what the card shows."""
    if kind == "spreadsheet":
        return "\n".join(" | ".join(r) for r in clean)
    if kind == "document":
        return "\n".join(("# " if h else "") + t for h, t in clean)
    return "\n".join(f"[Slide {i}] {h}" + "".join(f"\n  - {b}" for b in bl) for i, (h, bl) in enumerate(clean, 1))


def _digest(kind: str, clean) -> str:
    return hashlib.sha256(json.dumps([kind, clean], ensure_ascii=False).encode("utf-8")).hexdigest()


def plan(kind: str, title: str, content, framework: Optional[dict] = None,
         folder: Optional[Path] = None) -> dict:
    """Check a request and return the preview for the card. Writes nothing."""
    if not enabled(framework):
        return {"ok": False, "message": OFF_MESSAGE}
    if kind not in KINDS:
        return {"ok": False, "message": "Kind must be spreadsheet, document or slides."}
    clean, summary = _normalise(kind, content)
    if clean is None:
        return {"ok": False, "message": summary}
    folder = Path(folder) if folder else output_folder(framework)
    why = folder_check(folder)
    if why:
        return {"ok": False, "message": why}
    path = _free_path(folder, safe_name(title, kind))
    full = _text_of(kind, clean)
    digest = _digest(kind, clean)
    head = (f"Make a new {kind} called {path.name} in {folder}: {summary}. "
            "Nothing existing is changed or overwritten.\nExactly what will be written:\n")
    keep = min(len(full), PREVIEW_CHARS)
    while True:
        shown = full[:keep] + (f"\n... and {len(full) - keep} more characters not shown here "
                               "(the fingerprint below covers all of it)" if keep < len(full) else "")
        card = f"{head}{shown}\n(content fingerprint {digest[:16]})"
        if len(json.dumps({"text": card})) < CARD_JSON_LIMIT or keep <= 200:
            break
        keep = int(keep * 0.8)
    return {"ok": True, "action": ACTION, "kind": kind, "title": _clean(title, 200) or "Atlas file",
            "path": str(path), "folder": str(folder), "summary": summary,
            "preview": shown, "sha256": digest,
            "card": card,
            "_content": clean}


def create(plan_: dict, approved: bool = False, framework: Optional[dict] = None) -> dict:
    """Write the planned file. Refuses unless an approved card says so."""
    if not enabled(framework):
        return {"ok": False, "message": OFF_MESSAGE}
    if approved is not True:
        return {"ok": False, "message": "Not written: the approval card has not been approved."}
    if not isinstance(plan_, dict) or not plan_.get("ok") or "_content" not in plan_:
        return {"ok": False, "message": "Not written: there is no valid plan."}
    kind, clean = plan_["kind"], plan_["_content"]
    if plan_.get("sha256") != _digest(kind, clean):
        return {"ok": False, "message": "Not written: the content is not what the approved card showed."}
    folder = Path(plan_["folder"])
    why = folder_check(folder)
    if why:
        return {"ok": False, "message": why}
    title = plan_.get("title") or "Atlas file"
    data = (_xlsx(title, clean) if kind == "spreadsheet"
            else _docx(title, clean) if kind == "document" else _pptx(title, clean))
    with _LOCK:
        try:
            folder.mkdir(parents=True, exist_ok=True)
            path = _free_path(folder, Path(plan_["path"]).name)
            with open(path, "xb") as f:               # "x": never overwrite
                f.write(data)
        except Exception as exc:                      # noqa: BLE001
            return {"ok": False, "message": f"Could not write the file: {type(exc).__name__}."}
    return {"ok": True, "path": str(path), "bytes": len(data), "message": f"Made {path.name} in {folder}."}


# ------------------------------------------------------------- the chat door --

def _listed_folders() -> list:
    try:
        import jarvis_documents as DOCS
        return [f for f in DOCS.folders() if f]
    except Exception:                               # noqa: BLE001
        return []


def _inside_listed(folder: str) -> bool:
    try:
        import jarvis_documents as DOCS
        return bool(DOCS.allowed_path(os.path.abspath(folder)))
    except Exception:                               # noqa: BLE001
        return False


def _tier(action: str) -> str:
    try:
        import jarvis_framework as _fw
        return str(_fw.action_tier(action))
    except Exception:                               # noqa: BLE001
        return "ask"


def prepare(args: dict, *, tier_of=None, listed=None, framework: Optional[dict] = None):
    """(state, the card's words) for one new file, or ValueError with ONE plain
    sentence. Writes nothing and raises no card: `make()` runs only after the
    ordinary approval card said yes. `args`: kind (spreadsheet, document or
    slides), title, and the content as `rows`, `text` or `slides`; `folder`
    optionally names one listed folder."""
    if not enabled(framework):
        raise ValueError(OFF_MESSAGE)
    tier = (tier_of or _tier)(ACTION)
    if tier != "ask":
        # A belt under the card (the shape jarvis_image_convert uses): a file
        # write is asked every time, whatever a hand-edited settings file says.
        raise ValueError(NOT_ASKED.format(tier=tier))
    kind = str(args.get("kind") or "").strip().lower()
    kind = {"spreadsheet": "spreadsheet", "sheet": "spreadsheet", "excel": "spreadsheet",
            "document": "document", "doc": "document", "word": "document",
            "slides": "slides", "deck": "slides", "presentation": "slides",
            "powerpoint": "slides"}.get(kind, "")
    if not kind:
        raise ValueError("Say what to make: a spreadsheet, a document or slides.")
    roots = list(listed) if listed is not None else _listed_folders()
    if not roots:
        raise ValueError(NO_FOLDER)
    want = str(args.get("folder") or "").strip()
    if want:
        folder = os.path.abspath(want)
        if not os.path.isdir(folder):
            raise ValueError("That folder is not there.")
        if listed is None and not _inside_listed(folder):
            raise ValueError("I only make files inside a folder you listed under "
                             "\"Folders Atlas may look in\".")
    else:
        folder = os.path.abspath(roots[0])
        if not os.path.isdir(folder):
            raise ValueError("The first folder you listed is not there any more.")
    content = {"spreadsheet": args.get("rows"), "document": args.get("text"),
               "slides": args.get("slides")}[kind]
    p = plan(kind, str(args.get("title") or ""), content, framework, folder=Path(folder))
    if not p.get("ok"):
        raise ValueError(p.get("message") or "That could not be planned.")
    if not os.access(folder, os.W_OK):
        raise ValueError(f"I cannot write in {folder}.")
    return p, p["card"]


def make(state: dict, framework: Optional[dict] = None) -> dict:
    """Write the file `prepare()` planned, after the card said yes."""
    out = create(state, approved=True, framework=framework)
    if not out.get("ok"):
        return {"ok": False, "error": out.get("message") or "Nothing was written."}
    return {"ok": True, "path": out["path"], "bytes": out["bytes"],
            "say": f"Made {os.path.basename(out['path'])} in {os.path.dirname(out['path'])}."}
