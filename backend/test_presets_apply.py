"""POST /api/work/apply: one ask card, on-demand lane, rollback, refusals."""
import json
import os
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
#: `jarvis_models.py` is one of the owner's own files; the published base carries
#: it, and the modules under test ask it for the one Ollama address (2026-11-18).
import _base  # noqa: E402
_base.put_on_path(_base.folder("jarvis_models.py"))
import jarvis_presets as P  # noqa: E402

FAILED, PASSED = [], []
TMP = tempfile.mkdtemp(prefix="presets-apply-")
os.environ["OPENJARVIS_CONFIG_DIR"] = TMP
#: The lane these checks are about is the owner's everyday one. `OLLAMA_URL` is
#: a user variable on his PC and unset on a runner, and `jarvis_presets` now
#: resolves the chat lane through the one resolver (2026-11-18) - so the suite
#: names the lane it expects instead of inheriting whatever the machine says.
os.environ.setdefault("OLLAMA_URL", "http://127.0.0.1:11436")


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok   " if cond else "FAIL ") + name + (f"\n        {detail}" if detail and not cond else ""))


class Deps:
    def __init__(self, start_ok=True, switch_ok=True, set_ok=True, *,
                 set_fail_first_only=False, set_raises_after_first=False,
                 choice_ok=True, rollback_ok=True, pooled_running=False):
        self.calls = []
        self.start_ok, self.switch_ok, self.set_ok = start_ok, switch_ok, set_ok
        # The rollback's own stubs (silent-failure audit 2026-10-27, row 2):
        # a restore that fails, raises, or reports not-ok must never be
        # reported as done.
        self.set_fail_first_only = set_fail_first_only
        self.set_raises_after_first = set_raises_after_first
        self.choice_ok = choice_ok
        self.rollback_ok = rollback_ok
        self.pooled_running = pooled_running
        self.set_calls = 0
        self.lane = "http://127.0.0.1:11436"
        self.choice = None

    def start(self, key, mode=""):
        self.calls.append(("start", key) if not mode else ("start", key, mode))
        return (200, {"ok": True}) if self.start_ok else (503, {"ok": False, "reason": "task missing"})

    def switch(self, ref):
        self.calls.append(("switch", ref))
        return ({"ok": True, "ref": ref} if self.switch_ok
                else {"ok": False, "reason": "no such model"})

    def get_url(self):
        return self.lane

    def set_url(self, url):
        self.calls.append(("set_url", url))
        self.set_calls += 1
        if self.set_raises_after_first and self.set_calls > 1:
            raise OSError("the settings folder refuses the write")
        if self.set_fail_first_only and self.set_calls == 1:
            return False
        if self.set_ok:
            self.lane = url
        return self.set_ok

    def read_choice(self):
        return self.choice

    def write_choice(self, preset):
        self.calls.append(("choice", preset))
        if not self.choice_ok:
            return False
        self.choice = preset
        return True

    def rollback_model(self):
        self.calls.append(("rollback",))
        return {"ok": True} if self.rollback_ok else {"ok": False, "reason": "no previous model"}

    def stop_pooled(self):
        # Recorded only when the pooled lane was really running, which is the
        # contract `_default_stop_pooled` keeps: "ran" is the evidence.
        if self.pooled_running:
            self.calls.append(("stop_pooled",))
        return {"ok": True, "ran": self.pooled_running, "reason": ""}


def apply(body, d):
    return P.apply_from_body(body) if d is None else P.apply_preset(
        body.get("preset"), start_lane=d.start, switch_model=d.switch,
        active_url=d.get_url, set_active_url=d.set_url,
        read_choice=d.read_choice, write_choice=d.write_choice,
        rollback_model=d.rollback_model, stop_pooled=d.stop_pooled)


def t_default_unchanged_without_a_call():
    d = Deps()
    check("no preset applied: no files, no calls", d.calls == [] and not (Path(TMP) / "presets-choice.json").exists())


def t_general_success_one_card_and_order():
    d = Deps()
    code, out = apply({"preset": "general"}, d)
    check("general applies through one pooled-lane start, one switch, one lane "
          "write, one choice",
          code == 200 and out["changed"] is True
          and [c[0] for c in d.calls] == ["start", "switch", "set_url", "choice"], d.calls)
    check("the start is the POOLED lane in General's own measured mode - the "
          "everyday lane's one card cannot hold the 26B",
          d.calls[0] == ("start", "pooled", "gemma4-26b-a4b"), d.calls)
    check("the one switch is the preset's model, and chat moves to :11450",
          d.calls[1] == ("switch", P.by_id("general").model)
          and d.calls[2] == ("set_url", "http://127.0.0.1:11450"), d.calls)
    check("the chosen preset is persisted", d.choice == "general")


def t_medical_starts_the_pooled_lane_in_its_own_mode():
    d = Deps()
    code, out = apply({"preset": "medical"}, d)
    check("Medical applies in its OWN pooled mode, never Coding's 49,152 lane",
          code == 200 and d.calls == [("start", "pooled", "medical"),
                                      ("switch", "medgemma2:26b"),
                                      ("set_url", "http://127.0.0.1:11450"),
                                      ("choice", "medical")], (code, d.calls))
    check("... and the answer is the heavy Medical preset",
          out.get("preset", {}).get("heavy_mode") is True
          and out.get("preset", {}).get("id") == "medical", out.get("preset"))


def t_pooled_num_ctx_follows_the_applied_preset():
    import jarvis_model_lanes as L
    choice_file = Path(TMP) / "presets-choice.json"
    old_choice = P.choice
    try:
        P._write_choice("medical")
        check("pooled_num_ctx follows the applied Medical preset (32,768)",
              P.pooled_num_ctx() == 32768, P.pooled_num_ctx())
        P._write_choice("coding")
        check("... and returns to Coding's 32,768",
              P.pooled_num_ctx() == 32768, P.pooled_num_ctx())
        P.choice = lambda: "medical"
        check("... reading presets-choice.json, not a second table",
              P.pooled_num_ctx() == 32768, P.pooled_num_ctx())
    finally:
        P.choice = old_choice
        try:
            choice_file.unlink()
        except FileNotFoundError:
            pass
    real_now = L.pooled_mode_now
    L.pooled_mode_now = lambda: None
    try:
        check("... with no choice file and nothing loaded, the coding default",
              P.pooled_num_ctx() == 49152, P.pooled_num_ctx())
    finally:
        L.pooled_mode_now = real_now


def t_fast_starts_the_everyday_lane_on_demand():
    d = Deps()
    code, out = apply({"preset": "fast"}, d)
    check("Fast asks for the everyday lane only - there is no second lane to ask",
          code == 200 and d.calls[0] == ("start", "main")
          and sum(1 for c in d.calls if c[0] == "start") == 1, d.calls)
    check("... and the chat lane is pointed at :11436",
          d.calls[2] == ("set_url", "http://127.0.0.1:11436"), d.calls)


def t_refusals_change_nothing():
    d = Deps()
    code, out = apply({"preset": "nope"}, d)
    check("an unknown preset is refused, no calls", code == 400 and d.calls == [])
    pending = replace(P.by_id("general"), pending=True)
    old = dict(P._BY_ID); P._BY_ID["fake_pending"] = pending
    try:
        code, out = apply({"preset": "fake_pending"}, d)
    finally:
        P._BY_ID.clear(); P._BY_ID.update(old)
    check("a pending preset refuses in plain words, no calls",
          code == 409 and "waiting for the model" in out["error"] and d.calls == [], out)
    code, out = apply({"preset": "coding"}, d)
    check("Coding no longer refuses before trying: its pooled lane is asked, and "
          "this fake one starts it",
          code == 200 and d.calls[0] == ("start", "pooled", "coding-gemma4")
          and d.calls[-1] == ("choice", "coding"), (code, d.calls, out))

    # A card the owner DENIES on the pooled lane: the lane start answers a 200
    # refusal (nothing was touched, because the card comes before the first
    # unload), and the apply turns that into a 409 that says nothing changed.
    class Denied(Deps):
        def start(self, key, mode=None):
            self.calls.append(("start", key))
            return 200, {"ok": False, "changed": False, "outcome": "denied",
                         "message": "Not started - nothing was paused and nothing was loaded."}

    dd = Denied()
    dd.choice = "general"
    code, out = apply({"preset": "coding"}, dd)
    check("a denied card on Coding refuses (409), says nothing changed, and writes "
          "nothing",
          code == 409 and out["changed"] is False and out["outcome"] == "denied"
          and "nothing was changed" in out["error"]
          and [c[0] for c in dd.calls] == ["start"] and dd.choice == "general",
          (code, out, dd.calls))


def t_lane_start_failure_stops_before_the_switch():
    d = Deps(start_ok=False)
    code, out = apply({"preset": "fast"}, d)
    check("a lane that will not start refuses before the switch card exists",
          code == 503 and not any(c[0] == "switch" for c in d.calls)
          and d.lane == "http://127.0.0.1:11436" and d.choice is None, d.calls)


def t_switch_failure_rolls_back_lane_and_choice():
    d = Deps(switch_ok=False)
    d.choice = "general"
    d.lane = "http://127.0.0.1:11436"
    code, out = apply({"preset": "fast"}, d)
    check("a failed switch rolls the chat lane back to where it was",
          code == 409 and d.lane == "http://127.0.0.1:11436", (code, out, d.calls))
    check("... and the chosen preset is unchanged", d.choice == "general")
    check("... and the sentence names the TWO restores it made, never the model - "
          "nothing was switched, so nothing rolled a model back",
          out["error"].endswith("the chat lane and the chosen preset were rolled back"),
          out)
    check("... with the machine facts beside the sentence",
          out["restored"] == ["the chat lane", "the chosen preset"]
          and out["not_restored"] == [], out)


def t_nothing_to_restore_is_not_a_restore():
    # The choice file was never written, so the restore is its REMOVAL. A file
    # that is already gone is the state we asked for: success, and the secret
    # is that `_choice_path().unlink()` raising FileNotFoundError used to be
    # swallowed by the same `except Exception: pass` that hid real failures.
    d = Deps(switch_ok=False)
    code, out = apply({"preset": "fast"}, d)
    check("no remembered preset: its removal is the restore, and it counts",
          code == 409 and out["restored"] == ["the chat lane", "the chosen preset"]
          and out["not_restored"] == [], (code, out))


def t_a_later_failure_rolls_the_model_back_too():
    # The lane write fails ONCE (a transient refusal), so the restore after it
    # can succeed - the realistic shape of "a later step failed".
    d = Deps(set_fail_first_only=True)
    d.choice = "general"
    code, out = P.apply_preset("fast", start_lane=d.start, switch_model=d.switch,
                               active_url=d.get_url, set_active_url=d.set_url,
                               read_choice=d.read_choice, write_choice=d.write_choice,
                               rollback_model=d.rollback_model,
                               stop_pooled=d.stop_pooled)
    check("a failure AFTER the switch rolls the switched model back (auto tier)",
          code == 409 and ("rollback",) in d.calls, (code, d.calls, out))
    check("... and all three restores are named, because all three were seen",
          out["restored"] == ["the model", "the chat lane", "the chosen preset"]
          and out["not_restored"] == []
          and "the model, the chat lane and the chosen preset were rolled back" in out["error"],
          out)
    check("... and the lane pointer and the choice are back where they were",
          d.lane == "http://127.0.0.1:11436" and d.choice == "general", (d.lane, d.choice))


def t_a_rollback_never_claims_what_it_could_not_restore():
    """The defect this suite was written for (silent-failure audit, row 2).

    `set_active_url` raised on the restore and `write_choice` answered False,
    and the old code said "chat lane, chosen preset and model were rolled
    back" anyway. The sentence must name only the model, which is the one
    restore that was observed, and list the other two as not restored.
    """
    d = Deps(choice_ok=False, set_raises_after_first=True)
    d.choice = "general"
    code, out = apply({"preset": "fast"}, d)
    check("a restore that raises is NOT reported as done: no blanket 'were rolled back'",
          code == 409 and "were rolled back" not in out["error"], out)
    check("... the sentence says exactly what could not be restored",
          "could not be restored" in out["error"]
          and "the chat lane" in out["error"] and "the chosen preset" in out["error"], out)
    check("... and the machine facts agree with the sentence",
          out["restored"] == ["the model"]
          and out["not_restored"] == ["the chat lane", "the chosen preset"], out)
    check("... and it tells the owner to check the PC rather than trust it",
          "Check that on the PC" in out["error"], out)

    # The same shape with the choice write RAISING instead of returning False.
    class Raising(Deps):
        def write_choice(self, preset):
            raise OSError("the settings folder refuses the write")

    r = Raising(set_raises_after_first=True)
    r.choice = "general"
    code, out = apply({"preset": "fast"}, r)
    check("a choice write that raises is a third failed restore, said as one",
          code == 409 and out["not_restored"] == ["the chat lane", "the chosen preset"]
          and "were rolled back" not in out["error"], out)

    # The choice file's own REMOVAL failing (previous_preset is None).
    real_path = P._choice_path

    class NoUnlink:
        def unlink(self):
            raise OSError("the file is locked")

    P._choice_path = lambda: NoUnlink()
    try:
        d = Deps(switch_ok=False)
        code, out = apply({"preset": "fast"}, d)
    finally:
        P._choice_path = real_path
    check("a choice file that could not be removed is named, not skipped",
          code == 409 and out["not_restored"] == ["the chosen preset"]
          and "the chosen preset could not be restored" in out["error"], out)

    # A model rollback that reports ok:false, with the other two fine.
    d = Deps(rollback_ok=False, set_fail_first_only=True)
    code, out = P.apply_preset("fast", start_lane=d.start, switch_model=d.switch,
                               active_url=d.get_url, set_active_url=d.set_url,
                               read_choice=d.read_choice, write_choice=d.write_choice,
                               rollback_model=d.rollback_model,
                               stop_pooled=d.stop_pooled)
    check("a model rollback that says ok:false is 'could not be restored', not a claim",
          code == 409 and out["not_restored"] == ["the model"]
          and "the model could not be restored" in out["error"], out)


def t_install_wires_only_the_apply_route():
    seen = []

    class H:
        def do_POST(self):
            return "original"

        def _send(self, code, body):
            seen.append((code, body))
            return code

    # The route must answer through the REAL apply, so its two external steps
    # are faked here: the pooled lane's start (no graphics card in a test) and
    # the model record. Nothing else is stubbed - the body parsing, the apply
    # itself and the answer are the shipped code. The pooled start is faked on
    # the LANE MODULE, because a Coding click reaches it through
    # `_start_lane_for_the_owner` (the owner's press is the approval since
    # 2026-11-16) and never through `_default_start_lane`; leaving it real would
    # ask this machine's port 11450 (and, with the lane down, really load the
    # 30B - measured 2026-11-16, CI caught it as a 503).
    import jarvis_model_lanes as L
    real_start, real_adopt = P._default_start_lane, P._default_adopt
    real_pooled = L.start_pooled_lane
    P._default_start_lane = lambda key: (200, {"ok": True, "changed": True})
    P._default_adopt = lambda ref: {"ok": True, "ref": ref}
    L.start_pooled_lane = lambda **kw: (200, {"ok": True, "changed": True})
    try:
        P.install(H, origin_ok=lambda h: True, token_ok=lambda h: True,
                  read_body=lambda h: json.dumps({"preset": "coding"}).encode())
        h = H(); h.path = "/api/work/apply"
        got = h.do_POST()
    finally:
        P._default_start_lane, P._default_adopt = real_start, real_adopt
        L.start_pooled_lane = real_pooled
    check("the install wraps POST /api/work/apply, through the real apply",
          got == 200 and seen and seen[-1][1].get("changed") is True
          and seen[-1][1].get("preset", {}).get("id") == "coding", (got, seen))
    h2 = H(); h2.path = "/api/other"
    check("... and leaves every other POST alone", h2.do_POST() == "original")



def t_get_work_serves_the_new_contract():
    seen = []

    class H:
        def do_GET(self):
            return "old-do_get"

        def _send(self, code, body):
            seen.append((code, body))
            return code

    # The lane file a real apply persists. Written here explicitly so this check
    # does not depend on an earlier test's leftovers: with an applied lane
    # recorded, GET /api/work must report THAT lane (the pooled one here) - the
    # phone bug fixed 2026-11-21, where the contract kept reporting the default
    # 11436 while the applied preset's lane was 11450.
    (Path(TMP) / P.LANE_FILE_NAME).write_text(
        json.dumps({"base_url": "http://127.0.0.1:11450"}), encoding="utf-8")
    P.install(H, origin_ok=lambda h: True, token_ok=lambda h: True,
              read_body=lambda h: b"{}")
    h = H(); h.path = "/api/work"
    code = h.do_GET()
    check("GET /api/work is the new contract, not the old work setups",
          code == 200 and "presets" in seen[-1][1]
          and "setup_ids" not in seen[-1][1], seen[-1][1] if seen else None)
    body = seen[-1][1]
    check("... it carries ten presets with the apply contract",
          [p["id"] for p in body["presets"]] == list(P.PRESET_IDS)
          and body["presets"][0]["apply"]["apply_route"] == "/api/work/apply")
    check("... and the hardware/questionnaire/recommendations blocks",
          body["hardware"]["detected"]["source"] == "jarvis_hardware.detect()"
          and body["hardware"]["questionnaire"]["focus_choices"] == list(P.PRESET_IDS)
          and sorted(body["recommendations"]["by_gpu_count"]) == ["1", "2", "3"]
          and "questionnaire" not in body, body.keys())
    check("... and a top-level lane/lane_status beside active_lane, naming the "
          "APPLIED preset's lane",
          "lane" in body and "lane_status" in body and "active_lane" in body
          and body["active_lane"] == {"key": "pooled",
                                      "base_url": "http://127.0.0.1:11450"}
          and body["lane"]["key"] == "pooled"
          and body["lane"]["card"] == "all three cards"
          and body["lane"]["ready"] is True
          and "one model across all three cards" in body["lane"]["label"])
    (Path(TMP) / P.LANE_FILE_NAME).unlink(missing_ok=True)
    check("... the hardware shape is the fixture's nested shape",
          sorted(body["hardware"]) == ["detected", "questionnaire"]
          and sorted(body["hardware"]["detected"]) == ["cards", "count", "source"],
          body["hardware"])
    check("... and chosen/active-lane fields, never a token",
          "chosen" in body and "chosen_preset" in body and "active_lane" in body
          and "X-Jarvis-Token" not in json.dumps(body))

    seen.clear()
    h = H(); h.path = "/api/presets"
    check("GET /api/presets is the same contract (alias)", h.do_GET() == 200)
    seen.clear()
    h = H(); h.path = "/api/other"
    check("... and every other GET is left alone", h.do_GET() == "old-do_get")

    seen.clear()
    P.install(H, origin_ok=lambda h: False, token_ok=lambda h: True,
              read_body=lambda h: b"{}")
    h = H(); h.path = "/api/work"
    check("GET /api/work enforces the origin check", h.do_GET() == 403, seen)
    seen.clear()
    P.install(H, origin_ok=lambda h: True, token_ok=lambda h: False,
              read_body=lambda h: b"{}")
    h = H(); h.path = "/api/work"
    check("... and the token check", h.do_GET() == 401, seen)


def main() -> int:
    for fn in (t_default_unchanged_without_a_call, t_general_success_one_card_and_order,
               t_medical_starts_the_pooled_lane_in_its_own_mode,
               t_pooled_num_ctx_follows_the_applied_preset,
               t_fast_starts_the_everyday_lane_on_demand, t_refusals_change_nothing,
               t_lane_start_failure_stops_before_the_switch,
               t_switch_failure_rolls_back_lane_and_choice, t_install_wires_only_the_apply_route,
               t_nothing_to_restore_is_not_a_restore,
               t_a_later_failure_rolls_the_model_back_too,
               t_a_rollback_never_claims_what_it_could_not_restore,
               t_get_work_serves_the_new_contract):
        fn()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED)); return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
