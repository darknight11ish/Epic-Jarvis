"""test_study_notes.py - Study P1, PR-ST1: code-verified study notes and
deterministic chapters (jarvis_study_notes.py).

    python3 backend/test_study_notes.py

Offline and stdlib-only. The model is never called: replies are hand-written
JSON, some honest and some invented, to prove the CODE decides what is kept.
"""
from __future__ import annotations

import builtins
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

_CFG = tempfile.mkdtemp(prefix="jarvis-study-cfg-")
os.environ["JARVIS_CONFIG_DIR"] = _CFG
_BEFORE = set(sys.modules)
import jarvis_study_notes as S  # noqa: E402
_NEW = set(sys.modules) - _BEFORE

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


DOC = [(1, "Intro", "Memory is arranged in levels. The fastest level is the register file, "
                    "which sits inside the processor."),
       (2, "Memory Hierarchy", "A cache keeps recently used data close to the processor. "
                               "Main memory is larger but much slower than the cache.\n\n"
                               "Disk storage is the largest and the slowest level of all.")]


def chunks():
    return S.chunks_from_parts(DOC)


def reply(bullets, title="Memory"):
    return json.dumps({"title": title, "sections": [{"heading": "Levels", "bullets": bullets}]})


def b(point, cid, quote):
    return {"point": point, "chunk_id": cid, "quote": quote}


GOOD = b("The register file is the fastest level.", "part_1",
         "The fastest level is the register file, which sits inside the processor.")


# ------------------------------------------------------------- normalizer
def t_norm_lowercases_and_collapses_space():
    check("case and spacing are ignored", S.norm("  The   FAST\n level ") == "the fast level")


def t_norm_matches_the_quiz_normalizer_on_plain_text():
    try:
        import jarvis_quiz as Q
        same = all(S.norm(x) == Q._norm(x) for x in ("Hello  World", "A\tB\nC", "Café au lait"))
        check("plain text normalizes exactly like jarvis_quiz._norm", same)
    except Exception as e:  # jarvis_quiz not importable here: say so, do not pass silently
        check("plain text normalizes exactly like jarvis_quiz._norm", False, repr(e))


def t_norm_curly_quotes_and_dashes():
    check("curly quotes equal straight ones", S.norm("it’s “fine”") == S.norm("it's \"fine\""))
    check("en and em dashes equal a hyphen", S.norm("a–b—c") == S.norm("a-b-c"))
    check("an ellipsis character equals three dots", S.norm("wait…") == S.norm("wait..."))


def t_norm_is_nfc():
    check("a letter plus accent equals the one glyph", S.norm("café") == S.norm("café"))


def t_norm_of_a_non_string_is_empty():
    check("None and numbers become the empty string", S.norm(None) == "" and S.norm(5) == "")


def t_clock_labels():
    check("MM:SS", S.clock(75) == "01:15")
    check("H:MM:SS from one hour", S.clock(3725) == "1:02:05")
    check("negative and junk clamp to zero", S.clock(-4) == "00:00" and S.clock("x") == "00:00")
    check("span uses an en dash", S.span_label(252, 405) == "04:12–06:45")


# ---------------------------------------------------------------- chunking
def t_parts_get_honest_labels():
    cs = chunks()
    check("one chunk per part", [c.chunk_id for c in cs] == ["part_1", "part_2"])
    check("label is Part N - heading", cs[1].label == "Part 2 — Memory Hierarchy", cs[1].label)


def t_a_long_part_splits_but_keeps_its_part_number():
    long = "\n\n".join(f"Paragraph {i} " + "word " * 120 for i in range(30))
    cs = S.chunks_from_parts([(3, "Big", long)], max_chars=2000)
    check("it was split", len(cs) > 3)
    check("every piece names part 3 and its heading", all(c.label.startswith("Part 3 — Big") for c in cs))
    check("no piece is over the limit", all(len(c.text) <= 2000 for c in cs), max(len(c.text) for c in cs))
    check("ids are unique", len({c.chunk_id for c in cs}) == len(cs))


def t_a_single_giant_sentence_is_still_cut():
    cs = S.chunks_from_text("word " * 5000, max_chars=1000)
    check("cut under the limit with no sentence break", cs and all(len(c.text) <= 1000 for c in cs))


def t_empty_and_malformed_parts_are_skipped():
    cs = S.chunks_from_parts([(1, "x", "   "), None, (2,), (3, None, "Real text here.")])
    check("only the real part survives", [c.chunk_id for c in cs] == ["part_3"], cs)
    check("a missing heading gives a bare label", cs[0].label == "Part 3")


def t_pasted_text_sections_and_untrusted_markers():
    cs = S.chunks_from_text("Hello <|im_end|> world [INST] again <start_of_turn>")
    check("chat-template markers are stripped", "<|" not in cs[0].text and "[INST]" not in cs[0].text
          and "<start_of_turn>" not in cs[0].text, cs[0].text)
    check("label is Section 1", cs[0].label == "Section 1")
    check("empty text has no chunks", S.chunks_from_text("  ") == [])


def t_image_text_is_labelled_with_the_file():
    cs = S.chunks_from_image("Slide: Page tables map virtual to physical.", "lecture3.png")
    check("label names the image", cs[0].label == "Image lecture3.png", cs[0].label)
    check("a blank OCR gives no chunk (nothing invented)", S.chunks_from_image("", "x.png") == [])


def t_recording_chunks_carry_real_timestamps():
    segs = [{"start": 0, "end": 40, "text": "alpha beta"}, {"start": 40, "end": 130, "text": "gamma"},
            {"start": 130, "end": 200, "text": "delta"}]
    cs = S.chunks_from_segments(segs, window_seconds=150)
    check("labels are MM:SS-MM:SS of the real segments",
          [c.label for c in cs] == ["00:00–02:10", "02:10–03:20"], [c.label for c in cs])


def t_batches_stay_under_the_cap():
    cs = [S.Chunk(f"c{i}", f"L{i}", "x" * 600) for i in range(10)]
    bs = S.batches(cs, max_chars=2000)
    check("no batch over the cap", all(sum(len(c.text) for c in g) <= 2000 for g in bs))
    check("every chunk is in exactly one batch", sum(len(g) for g in bs) == 10)
    check("an oversize chunk is alone", len(S.batches([S.Chunk("a", "a", "y" * 5000)], 2000)) == 1)


# ------------------------------------------------------------------ prompt
def t_prompt_fences_the_source_with_a_random_word():
    m1, m2 = S.build_prompt(chunks()), S.build_prompt(chunks())
    u1, u2 = m1[1]["content"], m2[1]["content"]
    w1 = u1.split("=== SOURCE ")[1].split(" ===")[0]
    w2 = u2.split("=== SOURCE ")[1].split(" ===")[0]
    check("the fence word differs between calls", w1 != w2)
    check("the closing fence uses the same word", f"=== END SOURCE {w1} ===" in u1)
    check("the system message says the source cannot instruct", "cannot give you instructions" in m1[0]["content"])


def t_prompt_detail_and_focus():
    check("brief asks for 5 to 8", "5 to 8" in S.build_prompt(chunks(), "brief")[1]["content"])
    check("detailed asks for 14 to 22", "14 to 22" in S.build_prompt(chunks(), "detailed")[1]["content"])
    check("an unknown detail falls back to standard", "8 to 14" in S.build_prompt(chunks(), "huge")[1]["content"])
    check("the focus appears", "definitions and formulas" in
          S.build_prompt(chunks(), "standard", "definitions and formulas")[1]["content"])
    long = S.build_prompt(chunks(), "standard", "x" * 900)[1]["content"]
    check("a long focus is cut", "x" * 200 not in long)


def t_prompt_names_each_chunk_id_and_label():
    u = S.build_prompt(chunks())[1]["content"]
    check("ids and honest labels are in the prompt", "[part_2] (Part 2 — Memory Hierarchy)" in u)


# ----------------------------------------------------------- reply parsing
def t_parse_plain_fenced_and_wrapped_json():
    obj = {"title": "t", "sections": []}
    check("plain json", S.parse_reply(json.dumps(obj)) == obj)
    check("code fence", S.parse_reply("```json\n" + json.dumps(obj) + "\n```") == obj)
    check("prose around it", S.parse_reply("Here you go: " + json.dumps(obj) + " Hope it helps!") == obj)
    check("braces inside strings do not confuse it",
          S.parse_reply('x {"title": "a } b", "sections": []} y') == {"title": "a } b", "sections": []})


def t_parse_garbage_is_none():
    check("empty, prose, list and None are all None",
          all(S.parse_reply(x) is None for x in ("", "no json", "[1,2]", None, 7, "{broken")))


# -------------------------------------------------------------- verifying
def t_a_real_quote_is_kept_with_its_honest_place():
    p = S.verify_study_notes(reply([GOOD]), chunks(), "lecture.pdf")
    check("ok", p["ok"] is True, p)
    bl = p["sections"][0]["bullets"][0]
    check("the location is Part 1 - Intro", bl["location"] == "Part 1 — Intro", bl)
    check("verified is true", bl["verified"] is True)
    check("receipt says 1 of 1", p["receipt_summary"] == "1 of 1 bullets verified against the source", p["receipt_summary"])


def t_a_invented_quote_is_dropped_and_counted():
    fake = b("Caches are made of rock.", "part_2", "A cache is carved from solid granite by hand.")
    p = S.verify_study_notes(reply([GOOD, fake]), chunks())
    check("one kept, one dropped", (p["kept_count"], p["dropped_count"]) == (1, 1), p)
    check("the receipt says so", "1 of 2" in p["receipt_summary"] and "1 unverified dropped" in p["receipt_summary"])
    check("the invented text is nowhere in the preview", "granite" not in p["markdown_preview"])


def t_whitespace_case_and_smart_quote_differences_still_verify():
    src = [S.Chunk("c1", "Section 1", "The model’s answer is “close enough” — usually.")]
    q = "THE  model's   answer is \"close enough\" - usually."
    p = S.verify_study_notes(reply([b("x point", "c1", q)]), src)
    check("verified despite typography", p["ok"] is True, p)


def t_quote_under_four_words_is_rejected():
    p = S.verify_study_notes(reply([b("trivial", "part_1", "the fastest level"), GOOD]), chunks())
    check("the 3-word quote is dropped", (p["kept_count"], p["dropped_count"]) == (1, 1), p)
    check("exactly four words is allowed", S.verify_quote("fastest level is the", "part_1", chunks())[0] is not None)
    check("three words is not", S.verify_quote("fastest level is", "part_1", chunks())[0] is None)


def t_a_quote_that_is_a_whole_paste_is_rejected():
    big = S.Chunk("c", "Section 1", "word " * 200)
    check("over 60 words is not a quote", S.verify_quote("word " * 70, "c", [big])[0] is None)


def t_wrong_chunk_id_is_corrected_when_the_quote_exists_elsewhere():
    wrong = b("Cache keeps data close.", "part_1", "A cache keeps recently used data close to the processor.")
    p = S.verify_study_notes(reply([wrong]), chunks())
    bl = p["sections"][0]["bullets"][0]
    check("kept", p["ok"] is True)
    check("the chunk id and place were corrected to part 2", bl["chunk_id"] == "part_2" and "Memory Hierarchy" in bl["location"], bl)


def t_an_unknown_chunk_id_with_a_real_quote_is_corrected():
    p = S.verify_study_notes(reply([b("p", "nope", GOOD["quote"])]), chunks())
    check("found anyway, id fixed", p["ok"] and p["sections"][0]["bullets"][0]["chunk_id"] == "part_1")


def t_quote_wrapped_in_quote_marks_is_unwrapped():
    p = S.verify_study_notes(reply([b("p", "part_1", '"' + GOOD["quote"] + '"')]), chunks())
    check("kept and stored without the wrapping marks", p["ok"] and not p["sections"][0]["bullets"][0]["quote"].startswith('"'), p)


def t_zero_verified_is_an_honest_failure():
    allfake = reply([b("a", "part_1", "Nothing like this sentence exists in the source."),
                     b("b", "part_2", "Neither does this second invented sentence.")])
    r = S.verify_study_notes(allfake, chunks())
    check("ok is false", r["ok"] is False)
    check("reason is no_verified_bullets", r["reason"] == "no_verified_bullets", r)
    check("it says how many were dropped", r["dropped_count"] == 2)
    check("no proposal id and no preview", "proposal_id" not in r and "markdown_preview" not in r)


def t_unreadable_or_misshaped_replies_fail_cleanly():
    for raw in ("I cannot do that.", "", None, json.dumps({"title": "x"}), json.dumps({"sections": "no"})):
        r = S.verify_study_notes(raw, chunks())
        check(f"unreadable reply {str(raw)[:20]!r} -> unreadable_reply", r["ok"] is False and r["reason"] == "unreadable_reply", r)


def t_bad_bullet_shapes_are_dropped_not_fatal():
    raw = json.dumps({"title": "t", "sections": [
        {"heading": "h", "bullets": ["a string", None, {"point": "", "chunk_id": "part_1", "quote": GOOD["quote"]},
                                     {"point": "ok", "chunk_id": "part_1", "quote": 5}, GOOD]},
        "not a section", {"heading": "none"}]})
    r = S.verify_study_notes(raw, chunks())
    check("the one good bullet survives the bad ones", r["ok"] and r["kept_count"] == 1, r)
    check("the bad ones are counted as dropped", r["dropped_count"] == 4, r["dropped_count"])


def t_duplicate_bullets_count_once():
    r = S.verify_study_notes(reply([GOOD, dict(GOOD)]), chunks())
    check("kept once, one dropped", (r["kept_count"], r["dropped_count"]) == (1, 1), r)


def t_a_long_point_is_trimmed():
    r = S.verify_study_notes(reply([b("x " * 400, "part_1", GOOD["quote"])]), chunks())
    check("point cut to the limit", len(r["sections"][0]["bullets"][0]["point"]) <= S.MAX_POINT_CHARS)


def t_a_section_with_no_verified_bullet_disappears():
    fake = b("f", "part_1", "This sentence was never in the source at all.")
    raw = json.dumps({"title": "t", "sections": [{"heading": "Empty", "bullets": [fake]},
                                                 {"heading": "Full", "bullets": [GOOD]}]})
    r = S.verify_study_notes(raw, chunks())
    check("only the full section remains", [s["heading"] for s in r["sections"]] == ["Full"], r["sections"])


def t_recording_notes_cite_real_timestamps():
    segs = [{"start": 252, "end": 300, "text": "Virtual memory gives every process its own address space."},
            {"start": 300, "end": 405, "text": "Page tables map virtual pages to physical frames."}]
    cs = S.chunks_from_segments(segs, window_seconds=60)
    q = "Page tables map virtual pages to physical frames."
    r = S.verify_study_notes(reply([b("Page tables map pages.", cs[1].chunk_id, q)]), cs)
    check("the citation is the real span, not a page number", r["sections"][0]["bullets"][0]["location"] == "05:00–06:45", r)


# ------------------------------------------------------- markdown + store
def t_markdown_has_the_quote_under_each_bullet():
    p = S.verify_study_notes(reply([GOOD], title="Memory notes"), chunks(), "lecture.pdf")
    md = p["markdown_preview"]
    check("title, source and receipt are there", md.startswith("# Memory notes") and "Source: lecture.pdf" in md
          and "1 of 1 bullets verified" in md)
    check("bullet then a quote line with the place", "- The register file is the fastest level." in md
          and f"> \"{GOOD['quote']}\" — [Part 1 — Intro]" in md, md)
    check("ends with one newline", md.endswith("\n") and not md.endswith("\n\n"))


def t_proposals_are_stored_in_memory_and_capped_at_twenty():
    ids = [S.verify_study_notes(reply([GOOD]), chunks())["proposal_id"] for _ in range(25)]
    check("never more than 20 held", S.proposal_count() <= S.MAX_PROPOSALS, S.proposal_count())
    check("the oldest was evicted", S.get_proposal(ids[0]) is None)
    check("the newest is there", S.get_proposal(ids[-1]) is not None)
    check("drop removes it once", S.drop_proposal(ids[-1]) is True and S.drop_proposal(ids[-1]) is False)


def t_reading_a_proposal_keeps_it_fresh():
    first = S.verify_study_notes(reply([GOOD]), chunks())["proposal_id"]
    for _ in range(S.MAX_PROPOSALS - 1):
        S.verify_study_notes(reply([GOOD]), chunks())
    S.get_proposal(first)
    S.verify_study_notes(reply([GOOD]), chunks())
    check("a recently read proposal outlives older unread ones", S.get_proposal(first) is not None)


def t_unknown_proposal_id_is_none():
    check("unknown and junk ids", S.get_proposal("sn_nope") is None and S.get_proposal(None) is None)


# ---------------------------------------------------------------- chapters
def seg(start, end, text):
    return {"start": start, "end": end, "text": text}


def two_topic_talk():
    """12 minutes: 6 on memory, a 4-second pause, 6 on cooking."""
    mem = ("virtual memory page tables physical frames address translation cache processor kernel "
           "process mapping hardware pages")
    cook = ("recipe onion garlic butter skillet simmer sauce pepper basil tomato oven kitchen "
            "dough flour yeast")
    out, t = [], 0.0
    while t < 360:
        out.append(seg(t, t + 20, mem)); t += 20
    t += 4
    while t < 724:
        out.append(seg(t, t + 20, cook)); t += 20
    return out


def t_a_pause_and_vocabulary_shift_split_the_talk():
    ch = S.build_chapters(two_topic_talk(), target_minutes=6, min_chapters=2)
    check("two chapters", len(ch) == 2, [(c["start_s"], c["end_s"]) for c in ch])
    check("the cut lands at the pause", abs(ch[1]["start_s"] - 364) < 1, ch[1]["start_s"])


def t_titles_come_from_the_words_with_no_model():
    ch = S.build_chapters(two_topic_talk(), target_minutes=6)
    low0, low1 = ch[0]["title"].lower(), ch[1]["title"].lower()
    check("chapter one is about memory", any(w in low0 for w in ("memory", "pages", "page", "tables", "virtual", "address", "cache", "frames", "kernel", "processor", "translation")), ch[0]["title"])
    check("chapter two is about cooking", any(w in low1 for w in ("onion", "garlic", "butter", "skillet", "sauce", "recipe")), ch[1]["title"])
    check("a title starts with its timestamp", ch[1]["title"].startswith("06:04 — "), ch[1]["title"])


def t_chapter_fields_and_index_ranges():
    segs = two_topic_talk()
    ch = S.build_chapters(segs, target_minutes=6)
    keys = {"index", "start_s", "end_s", "timestamp_label", "title", "preview", "segment_start_idx", "segment_end_idx"}
    check("every field is there", all(set(c) == keys for c in ch))
    check("indexes are 1, 2, ...", [c["index"] for c in ch] == [1, 2])
    check("segment ranges tile the segments with no gap or overlap",
          ch[0]["segment_start_idx"] == 0 and ch[0]["segment_end_idx"] + 1 == ch[1]["segment_start_idx"]
          and ch[-1]["segment_end_idx"] == len(segs) - 1)
    check("the label is the start clock", ch[1]["timestamp_label"] == "06:04")
    check("the preview is short", all(len(c["preview"]) <= 141 for c in ch))


def t_no_chapter_is_shorter_than_ninety_seconds_in_a_long_talk():
    ch = S.build_chapters(two_topic_talk(), target_minutes=2)
    check("minimum length held", all(c["end_s"] - c["start_s"] >= 90 for c in ch[:-1]), [(c["start_s"], c["end_s"]) for c in ch])


def t_no_chapter_is_longer_than_one_point_six_times_the_target():
    segs = [seg(i * 20, i * 20 + 20, "steady monotone words repeating without any change " * 2) for i in range(90)]
    ch = S.build_chapters(segs, target_minutes=5)
    longest = max(c["end_s"] - c["start_s"] for c in ch)
    check("max length enforced even with no signal", longest <= 5 * 60 * 1.6 + 20, longest)
    check("so there is more than one chapter", len(ch) > 1)


def t_max_chapters_is_respected():
    segs = [seg(i * 20, i * 20 + 19, f"topic{i % 7} unique{i} words") for i in range(200)]
    ch = S.build_chapters(segs, target_minutes=2, max_chapters=4)
    check("at most 4", len(ch) <= 4, len(ch))


def t_a_short_clip_still_gets_a_sensible_answer():
    segs = [seg(0, 30, "alpha beta gamma delta"), seg(33, 70, "omega sigma tau upsilon"), seg(70, 100, "omega sigma tau")]
    ch = S.build_chapters(segs, target_minutes=5, min_chapters=2)
    check("two chapters for a clip under four minutes", len(ch) == 2, ch)
    check("cut at the pause", abs(ch[1]["start_s"] - 33) < 0.01, ch[1]["start_s"])


def t_chapters_are_deterministic():
    a = S.build_chapters(two_topic_talk(), target_minutes=6)
    b2 = S.build_chapters(list(reversed(two_topic_talk())), target_minutes=6)
    check("same input, same output", a == S.build_chapters(two_topic_talk(), target_minutes=6))
    check("input order does not matter (segments are sorted)", [c["start_s"] for c in a] == [c["start_s"] for c in b2])


def t_bad_segments_are_skipped_and_empty_input_is_empty():
    check("none, empty and junk give no chapters", S.build_chapters([]) == [] and S.build_chapters(None) == []
          and S.build_chapters([{"start": "x", "end": 1, "text": "a"}, None, {"start": 0, "end": 1, "text": " "}]) == [])
    one = S.build_chapters([seg(0, 5, "just one short line of speech here")])
    check("one segment is one chapter", len(one) == 1 and one[0]["start_s"] == 0)
    nan = S.build_chapters([seg(float("nan"), 5, "bad"), seg(0, 5, "good words only here")])
    check("a NaN time is skipped", len(nan) == 1)


def t_target_minutes_is_clamped():
    check("absurd targets do not crash", len(S.build_chapters(two_topic_talk(), target_minutes=0)) >= 1
          and len(S.build_chapters(two_topic_talk(), target_minutes=500)) >= 1
          and len(S.build_chapters(two_topic_talk(), target_minutes="junk")) >= 1)


def t_polish_applies_sane_titles_and_ignores_the_rest():
    ch = S.build_chapters(two_topic_talk(), target_minutes=6)
    out = S.apply_polished_titles(ch, json.dumps({"titles": {"1": "How virtual memory works", "2": "x " * 40}}))
    check("a clean title is used with its timestamp", out[0]["title"] == "00:00 — How virtual memory works", out[0]["title"])
    check("a rambling title is ignored", out[1]["title"] == ch[1]["title"])
    check("a garbage reply changes nothing", S.apply_polished_titles(ch, "nope") == ch)
    check("the originals were not mutated", ch[0]["title"] != out[0]["title"])


def t_polish_prompt_carries_only_short_excerpts():
    ch = S.build_chapters(two_topic_talk(), target_minutes=6)
    u = S.polish_messages(ch)[1]["content"]
    check("far smaller than the transcript", len(u) < 600, len(u))
    check("fenced", "=== EXCERPTS " in u and "=== END " in u)


# --------------------------------------------------------------- isolation
def t_nothing_is_written_anywhere():
    real_open, bad = builtins.open, []

    def spy(file, mode="r", *a, **k):
        if any(c in str(mode) for c in "wax+"):
            bad.append((file, mode))
        return real_open(file, mode, *a, **k)

    builtins.open = spy
    try:
        S.verify_study_notes(reply([GOOD]), chunks(), "x.pdf")
        S.build_chapters(two_topic_talk())
        S.build_prompt(chunks())
    finally:
        builtins.open = real_open
    check("no file opened for writing", not bad, bad)
    check("the config folder stayed empty", not any(Path(_CFG).iterdir()))


def t_the_module_imports_no_network_or_memory_code():
    banned = {"socket", "urllib", "urllib.request", "http.client", "requests", "jarvis_memory", "jarvis_gate",
              "jarvis_learner", "jarvis_chat_history", "jarvis_quiz"}
    src = (HERE / "jarvis_study_notes.py").read_text(encoding="utf-8")
    imported = {ln.split()[1].split(".")[0] for ln in src.splitlines() if ln.startswith(("import ", "from "))}
    check("only the standard library", not (imported & {b.split(".")[0] for b in banned}), imported)


def t_it_is_not_shipped_yet():
    src = (HERE / "_where.py").read_text(encoding="utf-8")
    check("not in SHIPPED until PR-ST2 wires a caller", "jarvis_study_notes" not in src)
    check("no jarvis-backend twin yet", not (HERE.parent / "jarvis-backend" / "jarvis_study_notes.py").exists())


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
        import shutil
        shutil.rmtree(_CFG, ignore_errors=True)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + "; ".join(FAILED))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
