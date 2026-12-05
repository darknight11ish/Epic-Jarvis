"""test_tool_results_kept.py - the next turn can see what the tools found (2026-12-04)."""
import jarvis_agent as AG
import test_agent as TA

PASSED, FAILED = [], []
CID = "conv-kept-0001"


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f"\n        {detail}"))


def main() -> int:
    AG.forget_seen()
    turn = [{"role": "assistant", "content": "", "tool_calls": [
                {"id": "a1", "function": {"name": "vault_read", "arguments": "{}"}}]},
            {"role": "tool", "tool_call_id": "a1", "content": "1. Zebra.md 2. Zebra copy.md"}]
    AG.keep_seen(CID, turn, tainted=True)
    chat = [{"role": "user", "content": "find duplicates"},
            {"role": "assistant", "content": "I found two."},
            {"role": "user", "content": "delete the second one"}]
    out, tainted, note = AG.with_seen_note(list(chat), CID)
    check("the follow-up sees the tool's list", "Zebra copy.md" in note and "vault_read" in note, note)
    check("the note sits just before the newest question",
          out[-1] == chat[-1] and out[-2]["role"] == "system" and len(out) == 4, out)
    check("the outside-text mark travels with it", tainted is True)
    check("another conversation sees nothing", AG.with_seen_note(list(chat), "conv-other-0002")[2] == "")
    check("a first question gets nothing", AG.with_seen_note([chat[0]], CID)[2] == "")
    AG.keep_seen(CID, [{"role": "assistant", "content": "just talk"}], tainted=False)
    check("a turn with no tool keeps the earlier results", AG.with_seen_note(list(chat), CID)[2] == note)
    # The real turn: what the model is actually sent.
    sent = []
    reply = [{"choices": [{"message": {"role": "assistant", "content": "The second is Zebra copy."}}]}]
    opener, _calls = TA.scripted_stream(reply)

    def spy(url, body, *a, **k):
        sent.append(body)
        return opener(url, body, *a, **k)

    with TA.NoRealIO():
        AG.run_local_turn([dict(m) for m in chat], "qwen3:8b", ollama_url="http://127.0.0.1:11434",
                          stream_out=lambda b: None, gate_check=TA.allow, open_stream=spy,
                          request={"messages": chat, "conversation_id": CID}, enabled_tools=set())
    check("the local model is sent the earlier results",
          bool(sent) and "Zebra copy.md" in str(sent[0].get("messages")), sent[:1])
    AG.forget_seen()
    check("forgetting clears it", AG.with_seen_note(list(chat), CID)[2] == "")
    # Deleting the chat (or "Forget a time frame") drops them too (2026-12-05).
    import jarvis_chat_log as CL
    AG.keep_seen(CID, turn, tainted=False)
    AG.keep_seen("conv-other-0002", turn, tainted=False)
    CL._forget_tool_results([CID])
    check("a deleted chat's results are gone", AG.with_seen_note(list(chat), CID)[2] == "")
    check("another chat keeps its own",
          AG.with_seen_note(list(chat), "conv-other-0002")[2] != "")
    AG.forget_seen()
    src = open(CL.__file__, encoding="utf-8").read()
    check("delete and take_out both call it",
          "_forget_tool_results([cid])" in src and "_forget_tool_results(list(held))" in src)

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
