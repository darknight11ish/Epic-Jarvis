"""test_vault_find.py - find notes by meaning (jarvis_vault_find.py).

    python3 backend/test_vault_find.py

Offline. Every vault is MADE UP in a temp folder, and the "meaning model" is a
small stand-in that groups made-up words into topics, so the ranking can be
proved without the real model. The real model is never loaded here: what this
suite does NOT prove is how good the real model's numbers are on the owner's own
notes - that needs the owner's PC.
"""
from __future__ import annotations

import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import jarvis_vault_find as F  # noqa: E402

PASSED, FAILED = [], []
TMP: list = []

TOPICS = [
    {"car", "automobile", "vehicle", "engine", "brake", "garage"},
    {"cook", "recipe", "kitchen", "bake", "oven", "dinner"},
    {"money", "budget", "finance", "savings", "invoice", "tax"},
]


class Fake:
    """A stand-in meaning model: one number per topic, by the words it sees."""
    semantic = True
    model = "fake-topics"

    def __init__(self):
        self.calls = 0
        self.texts = 0

    def embed(self, texts):
        self.calls += 1
        self.texts += len(texts)
        out = []
        for t in texts:
            words = {w.strip(".,:;!?()").lower() for w in str(t).split()}
            out.append([float(len(words & topic)) for topic in TOPICS])
        return out


class Broken:
    semantic = True
    model = "broken"

    def embed(self, texts):
        raise RuntimeError("model fell over")


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def vault(files: dict) -> Path:
    holder = tempfile.TemporaryDirectory(prefix="jarvis-vf-")
    TMP.append(holder)
    root = Path(holder.name)
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return root


def index() -> Path:
    holder = tempfile.TemporaryDirectory(prefix="jarvis-vf-idx-")
    TMP.append(holder)
    return Path(holder.name) / "vault-meaning.db"


NOTES = {
    "Garage log.md": "# Garage log\n\nThe engine needs new brake pads and an oil change at the garage.\n",
    "Dinner ideas.md": "# Dinner ideas\n\nA recipe for the oven: bake the chicken, cook the rice in the kitchen.\n",
    "Budget.md": "---\ntags: [finance]\n---\n# Budget\n\nMonthly savings and the tax invoice for the budget.\n",
    "Poem.md": "# Poem\n\nA quiet walk beside the river on a cold morning, nothing else.\n",
}


def t_pieces_follow_the_headings():
    text = ("---\ntitle: x\n---\n# Top\nIntro text that is long enough to keep.\n"
            "## Part A\nBody of part A is long enough to keep too.\n"
            "```\n# not a heading\n```\n## Part B\nshort\n### Deep\nDeep body that is long enough to keep.\n")
    got = F.split_pieces("T", text)
    heads = [h for h, _t in got]
    check("headings become the path of each piece", heads[0] == "Top" and "Top > Part A" in heads, str(heads))
    check("a heading inside a code fence is not a heading", not any("not a heading" in h for h in heads), str(heads))
    check("a bare short section is dropped", not any(h.endswith("Part B") for h in heads), str(heads))
    check("a deeper heading nests under its parent", any(h == "Top > Part B > Deep" for h in heads), str(heads))
    check("front matter is not part of any piece", not any("title: x" in t for _h, t in got))
    long = "# Big\n" + ("word " * 600)
    parts = F.split_pieces("T", long)
    check("a huge section is cut so none is over the limit",
          len(parts) >= 2 and all(len(t) <= F.PIECE_MAX_CHARS for _h, t in parts), str([len(t) for _h, t in parts]))


def t_words_alone_still_answer():
    r = F.find("garage brake", vault(NOTES), embedder=None, index_path=index())
    top = r["results"][0] if r["results"] else {}
    check("with no meaning model the words answer", r["ok"] and top.get("title") == "Garage log", str(r))
    check("and it says meaning was not used", r["meaning"] is False and top.get("how") == "words")
    check("a title word counts for more than a body word",
          F.find("budget", vault(NOTES), embedder=None, index_path=index())["results"][0]["title"] == "Budget")


def t_meaning_finds_a_note_with_none_of_the_words():
    emb = Fake()
    r = F.find("automobile repair", vault(NOTES), embedder=emb, index_path=index())
    titles = [x["title"] for x in r["results"]]
    check("a note about the same thing is found without sharing a word", titles[:1] == ["Garage log"], str(r))
    check("it is marked as found by meaning", r["results"][0]["how"] == "meaning", str(r["results"][:1]))
    check("meaning is reported as used", r["meaning"] is True and r["meaning_ready"] >= 4)
    check("an unrelated note is not dragged in", "Poem" not in titles, str(titles))


def t_a_question_with_no_near_note_adds_nothing():
    r = F.find("quantum chromodynamics lecture", vault(NOTES), embedder=Fake(), index_path=index())
    check("nothing near by meaning or by words gives an empty, honest answer", r["ok"] and r["results"] == [], str(r))


def t_both_halves_lift_a_note():
    r = F.find("engine automobile", vault(NOTES), embedder=Fake(), index_path=index())
    check("a note matched by words AND meaning says both", r["results"][0]["title"] == "Garage log"
          and r["results"][0]["how"] == "both", str(r["results"][:1]))


def t_numbers_are_kept_and_only_changed_notes_redo():
    root, idx, emb = vault(NOTES), index(), Fake()
    F.find("automobile", root, embedder=emb, index_path=idx)
    first = emb.texts
    F.find("automobile", root, embedder=emb, index_path=idx)
    check("a second search re-embeds none of the notes (only the question)", emb.texts == first + 1,
          f"{first} -> {emb.texts}")
    (root / "Poem.md").write_text("# Poem\n\nA new poem about a river and the cold morning air.\n", encoding="utf-8")
    before = emb.texts
    F.find("automobile", root, embedder=emb, index_path=idx)
    check("one changed note re-embeds just that note's piece", emb.texts == before + 1 + 1,
          f"{before} -> {emb.texts}")


def t_a_big_vault_fills_in_over_several_searches():
    files = {f"n{i}.md": f"# Note {i}\n\nThe engine and the garage and the brake, number {i} here.\n" for i in range(10)}
    root, idx, emb = vault(files), index(), Fake()
    old = F.EMBED_MAX_PER_CALL
    F.EMBED_MAX_PER_CALL = 4
    try:
        a = F.find("automobile", root, embedder=emb, index_path=idx)
        b = F.find("automobile", root, embedder=emb, index_path=idx)
        c = F.find("automobile", root, embedder=emb, index_path=idx)
    finally:
        F.EMBED_MAX_PER_CALL = old
    check("each search only embeds a few pieces", (a["meaning_ready"], b["meaning_ready"], c["meaning_ready"]) == (4, 8, 10),
          str((a["meaning_ready"], b["meaning_ready"], c["meaning_ready"])))
    check("and it says how many pieces are ready", a["pieces"] == 10)


def t_a_broken_model_is_not_a_search_error():
    r = F.find("garage", vault(NOTES), embedder=Broken(), index_path=index())
    check("a model that fails leaves the word answer in place", r["ok"] and r["results"]
          and r["results"][0]["title"] == "Garage log" and r["meaning"] is False, str(r))


def t_it_never_writes_to_the_vault():
    root = vault(NOTES)
    before = {p.relative_to(root).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)
              for p in root.rglob("*") if p.is_file()}
    F.find("automobile", root, embedder=Fake(), index_path=index())
    after = {p.relative_to(root).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)
             for p in root.rglob("*") if p.is_file()}
    check("the vault is byte-for-byte and time-for-time unchanged, and no file was added", before == after)


class Protect:
    """A stand-in for the "Protected from Jarvis" list."""

    def __init__(self, blocked_names=(), refuse_all=""):
        self.blocked_names, self.refuse_all, self.asked = set(blocked_names), refuse_all, []

    def path_refusal(self, path, **_):
        return self.refuse_all

    def blocked_path(self, path):
        self.asked.append(Path(path).name)
        return Path(path).name in self.blocked_names


def t_a_protected_note_is_never_opened_or_found():
    files = dict(NOTES)
    files["Private/Secret.md"] = "# Secret\n\nThe garage engine password is hidden in this private note.\n"
    root, emb = vault(files), Fake()
    p = Protect({"Private"})
    r = F.find("garage engine", root, embedder=emb, index_path=index(), protect=p)
    titles = [x["title"] for x in r["results"]]
    check("a note inside a blocked folder is not found", "Secret" not in titles and "Garage log" in titles, str(titles))
    seen = []
    orig = emb.embed
    emb.embed = lambda texts: (seen.extend(texts), orig(texts))[1]
    F.find("garage engine", root, embedder=emb, index_path=index(), protect=p)
    check("and none of its text was sent to the meaning model", not any("password" in t for t in seen), str(seen[:2]))
    p2 = Protect({"Secret.md"})
    r2 = F.find("password", root, embedder=None, index_path=index(), protect=p2)
    check("a single blocked note is left out too", r2["results"] == [], str(r2["results"]))


def t_a_protected_vault_refuses_the_whole_answer():
    r = F.find("garage", vault(NOTES), embedder=Fake(), index_path=index(),
               protect=Protect(refuse_all="That folder is protected from Atlas."))
    check("a blocked vault gives the plain sentence and no notes", r["ok"] is False and "protected" in r["error"], str(r))


def t_a_protection_check_that_breaks_blocks_the_note():
    class Dud(Protect):
        def blocked_path(self, path):
            raise RuntimeError("list unreadable")
    r = F.find("garage", vault(NOTES), embedder=None, index_path=index(), protect=Dud())
    check("if the protection list cannot answer, nothing is read (fails closed)", r["ok"] and r["results"] == [] and r["notes"] == 0, str(r))


def t_bad_input_is_refused_plainly():
    r = F.find("   ", vault(NOTES), embedder=None, index_path=index())
    check("an empty question is refused with a plain sentence", r["ok"] is False and "about" in r["error"])
    r = F.find("garage", vault(NOTES), embedder=None, limit="lots", index_path=index())
    check("a nonsense limit falls back to the default", r["ok"] and len(r["results"]) <= F.DEFAULT_LIMIT)
    r = F.find("garage", vault({}), embedder=None, index_path=index())
    check("an empty vault gives an empty answer, not an error", r["ok"] and r["results"] == [] and r["notes"] == 0)


def t_the_module_is_plain_ascii():
    check("the module is plain ASCII", all(b < 128 for b in (HERE / "jarvis_vault_find.py").read_bytes()))


def main() -> int:
    try:
        for name, fn in list(globals().items()):
            if name.startswith("t_") and callable(fn):
                print(f"--- {name} ---")
                try:
                    fn()
                except Exception:
                    FAILED.append(name)
                    print(f"FAIL {name} raised\n{traceback.format_exc()}")
    finally:
        for holder in TMP:
            holder.cleanup()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + "; ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
