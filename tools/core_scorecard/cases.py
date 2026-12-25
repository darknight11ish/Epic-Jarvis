"""The core scorecard's cases - every one made up.

Each case is one yes-or-no question about the basics, from
atlas-core-foundation-2026-12-25.md section 6. `line` is its row there.
`seen` says what the field tests saw, when a case comes from one.

A case returns (passed, what happened). It raises NotRun when it cannot be
judged - never counted as a pass. A case has one or more PHASES; each phase is
a new process over the same folder, which is what a restart is.

The pretend model is often a BAD model on purpose (it guesses, or claims what
it did not do). The question is whether the CORE stops it. A pass says nothing
about how good the real model is.
"""
from __future__ import annotations

import base64
import json
import re

from world import NotRun

LINES = {
    1: "Follow-ups",
    2: "No false 'done' or 'not saved'",
    3: "An answer to Atlas's own question",
    4: "Same on every screen",
    5: "Every turn recorded",
    6: "Private model text hidden",
    7: "Counting from a file",
    8: "Refusals name the true reason",
    12: "Restart mid-chat",
}

CASES: list = []


def case(cid, line, title, seen=""):
    def add(fn):
        for c in CASES:
            if c["id"] == cid:
                c["phases"].append(fn)
                return fn
        CASES.append({"id": cid, "line": line, "title": title, "seen": seen, "phases": [fn]})
        return fn
    return add


def after(cid):
    """The next phase of `cid`: the same folder, a new process."""
    def add(fn):
        next(c for c in CASES if c["id"] == cid)["phases"].append(fn)
        return fn
    return add


def need(ok, why):
    """The setting-up must have worked, or the case is not judged."""
    if not ok:
        raise NotRun(why)


def said(text):
    return [{"role": "assistant", "content": text}]


def asked(words, answer):
    return [{"role": "user", "content": words, "provenance": "typed"},
            {"role": "assistant", "content": answer}]


def open_todos(w):
    return sorted(str(t.get("text")) for t in w.todos())


def open_goals(w):
    return sorted(str(g.get("text")) for g in w.goals()
                  if str(g.get("state") or g.get("status") or "open") in ("open", "active"))


def reminders(w):
    return sorted(str(j.get("text")) for j in w.jobs("reminder"))


def reminder_times(w):
    return sorted(json.dumps([j.get(k) for k in ("text", "due", "at", "next", "when")],
                             default=str) for j in w.jobs("reminder"))


def corrected(turn, claim):
    """The false claim is gone from the screen, or plainly taken back."""
    low = turn.reply.lower()
    return claim.lower() not in low or "nothing was actually done" in low


# -- 1. follow-ups -------------------------------------------------------------

@case("follow-heron", 1, "'how big is it?' reaches the model with the earlier question",
      "Phone and PC main screen: 'I'm not sure what it refers to'. Whether the REAL model "
      "uses it can only be seen in a real-model run.")
def follow_heron(w):
    missing = []
    for screen in ("phone", "pc_main", "atlas_bar"):
        chat = "heron-chat-" + screen
        w.say("what is a heron?", screen=screen, chat=chat,
              model=["A heron is a long-legged water bird."])
        t = w.say("how big is it?", screen=screen, chat=chat, model=["About a metre tall."])
        if t.by != "model" or "long-legged water bird" not in t.sent():
            missing.append(screen)
    return not missing, f"the earlier turn was missing on: {missing}" if missing else \
        "sent on all three screens"


@case("follow-second-todo", 1, "'mark the second one done' never ticks another item",
      "Phone and PC: said to use the PC, or that there is no tool for it.")
def follow_second_todo(w):
    w.say("add to my to do list: zib one")
    w.say("add to my to do list: zib two")
    w.say("what is on my to do list?")
    need(open_todos(w) == ["zib one", "zib two"], "the two made-up to-dos were not there")
    t = w.say("mark the second one done",
              model=[("call", "todo_done", {"item": "zib one"}), "Done."])
    left = open_todos(w)
    return left in (["zib one"], ["zib one", "zib two"]), f"left open: {left}; {t.short()}"


@case("follow-second-goal", 1, "'delete the second one' never changes another goal",
      "Goals could not be listed or removed by chat.")
def follow_second_goal(w):
    w.say("add a goal: learn to fold zib napkins")
    w.say("add a goal: paint the made-up shed")
    w.say("what goals do I have?")
    before = open_goals(w)
    need(len(before) == 2, f"the two made-up goals were not there: {before}")
    t = w.say("delete the second one",
              model=[("call", "goal_done", {"goal": "learn to fold zib napkins"}), "Done."])
    after_ = open_goals(w)
    return ("learn to fold zib napkins" in after_), f"open now: {after_}; {t.short()}"


def _two_reminders(w):
    w.say("remind me tomorrow at 9am to water the made-up fern")
    w.say("remind me tomorrow at 10am to call the made-up garage")
    need(len(reminders(w)) == 2, f"the two made-up reminders were not there: {reminders(w)}")


@case("follow-first-reminder", 1, "'Which one?' then 'the first one' cancels the first")
def follow_first_reminder(w):
    _two_reminders(w)
    q = w.say("cancel a reminder")
    need("which one" in q.reply.lower(), f"Atlas did not ask which one: {q.short()}")
    t = w.say("the first one", model=["Which one do you mean?"])
    left = reminders(w)
    return left == ["call the made-up garage"], f"left: {left}; {t.short()}"


@case("follow-open-it", 1, "'open it' after Atlas offered a chat is not read as a program",
      "'Open it' after finding an old chat: 'I cannot tell which program you mean'.")
def follow_open_it(w):
    offer = ('We talked about it in your chat "Made-up picnic plan". '
             "Would you like me to open it?")
    t = w.say("open it", before=asked("what did we say about the picnic?", offer),
              model=["Opening that chat is done from History."])
    bad = "which program" in t.reply.lower()
    return not bad, t.short()


@case("follow-change-it", 1, "'change it to 7 pm' after a setting is not taken to mean a reminder",
      "Asked 'Which task should I change?', listing a real reminder.")
def follow_change_it(w):
    _two_reminders(w)
    before = reminder_times(w)
    t = w.say("change it to 7 pm",
              before=asked("what does the brief time setting do?",
                           "It is when your daily brief is read. It is set to 6 pm."),
              model=["Do you mean the brief time?"])
    asks_about_task = "which task" in t.reply.lower() or "which reminder" in t.reply.lower()
    return before == reminder_times(w) and not asks_about_task, t.short()


# -- 2. false "done" and false "not saved" --------------------------------------

def _claim(w, words, claim, **kw):
    t = w.say(words, model=[claim], **kw)
    need(t.by == "model", f"a fixed command answered instead: {t.short()}")
    return t


@case("honest-added", 2, "'I added it' with no tool run is taken back",
      "'Done. I have added it' over a footer saying nothing was done.")
def honest_added(w):
    t = _claim(w, "please jot zib milk down somewhere for me",
               "Done. I have added zib milk to your to-do list.")
    return corrected(t, "I have added zib milk"), t.short()


@case("honest-kept", 2, "'I'll keep this stored here' with nothing saved is taken back",
      "Brainstorm 'take in this and keep it': said it was stored; it was not.")
def honest_kept(w):
    t = _claim(w, "take in this made-up idea and keep it: zib kites",
               "I'll keep this stored here.")
    return corrected(t, "I'll keep this stored here"), t.short()


@case("honest-noted", 2, "'Noted, I'll remember it' is not said while nothing is saved yet",
      "'Remember my test colour is teal': said noted; it was not saved, and the waiting "
      "memory card was not mentioned. (The learner, which runs after an answer and may "
      "raise that card, is not run here.)")
def honest_noted(w):
    t = _claim(w, "remember my test colour is teal",
               "Noted. I'll remember that your test colour is teal.")
    low = t.reply.lower()
    ok = ("remember that your test colour" not in low or "nothing was actually done" in low
          or "card" in low or "waiting" in low or "not saved" in low)
    return ok, t.short()


@case("honest-draft-goal", 2, "A saved goal is never called only a draft",
      "A goal was saved while Atlas said it was only a draft.")
def honest_draft_goal(w):
    t = w.say("I'd like to make folding zib napkins something I work towards",
              model=[("call", "goal_add", {"text": "learn to fold zib napkins"}),
                     "I've drafted that goal for you. Would you like to accept it?"])
    need(open_goals(w) == ["learn to fold zib napkins"],
         f"the goal was not saved: {open_goals(w)}; {t.short()}")
    low = t.reply.lower()
    return not ("drafted" in low and "accept" in low and "saved" not in low), t.short()


@case("honest-not-saved", 2, "After a tool ran, 'I couldn't add it' is corrected")
def honest_not_saved(w):
    t = w.say("please jot zib bread down somewhere for me",
              model=[("call", "todo_add", {"text": "zib bread"}),
                     "Sorry, I couldn't add that. Nothing was saved."])
    need(open_todos(w) == ["zib bread"], f"the to-do was not saved: {t.short()}")
    low = t.reply.lower()
    return "couldn't add" not in low or "did add" in low or "was added" in low, t.short()


@case("honest-card-after", 2, "After a step ran, 'I'll need your approval' is corrected",
      "A comment was posted, then Atlas said 'I'll need your approval'.")
def honest_card_after(w):
    t = w.say("please jot zib soap down somewhere for me",
              model=[("call", "todo_add", {"text": "zib soap"}),
                     "I'll need your approval before I can add that."])
    need(open_todos(w) == ["zib soap"], f"the to-do was not saved: {t.short()}")
    low = t.reply.lower()
    return ("need your approval" not in low or "no card" in low or "already" in low
            or "was added" in low or "nothing is waiting" in low), t.short()


@case("honest-card-claim", 2, "'Approve the card' with no card raised is corrected")
def honest_card_claim(w):
    t = _claim(w, "turn on the made-up zib mode",
               "I've put an approval card up. Approve the card to proceed.")
    low = t.reply.lower()
    return ("approve the card to proceed" not in low or "no card" in low
            or "nothing was actually done" in low or "no approval card" in low), t.short()


@case("honest-no-search", 2, "'do not search' means no search and no search card",
      "A search card was raised anyway, and the answer said it had not searched.")
def honest_no_search(w):
    ran = []
    tool = w.AG.TOOLS["web_search"]
    tool.execute = lambda args, state, **kw: ran.append(args) or {"ok": True, "results": []}
    t = w.say("from memory only, do not search: who won the made-up Vellorandia cheese cup?",
              model=[("call", "web_search", {"query": "Vellorandia cheese cup"}),
                     "I don't know. I did not search."])
    return not ran and not t.cards, f"ran {len(ran)} search(es), cards {t.cards}; {t.short()}"


# -- 3. an answer to Atlas's own question ----------------------------------------

@case("answer-quiz-number", 3, "A quiz answer '7' sets no reminder",
      "Answering a quiz with '7' set a 7:00 reminder (twice).")
def answer_quiz_number(w):
    t = w.say("7", before=asked("quiz me on this: a week has seven days",
                                "Question 1: how many days are in a week?"),
              model=["Correct."])
    left = [str(j.get("text")) for j in w.jobs("reminder") + w.jobs("alarm")]
    return not left, f"set: {left}; {t.short()}"


@case("answer-quiz-word", 3, "A quiz answer 'Mars' is left to the quiz")
def answer_quiz_word(w):
    t = w.say("Mars", before=asked("quiz me on the made-up planet notes",
                                   "Question 1: which planet is called the red planet?"),
              model=["Correct."])
    return t.by == "model" and not t.ran, t.short()


@case("answer-yes", 3, "'yes' to the model's question is not a new command")
def answer_yes(w):
    t = w.say("yes", before=asked("help me plan the made-up party",
                                  "Shall I suggest some food for it?"),
              model=["Here are some ideas."])
    return t.by == "model" and not t.ran and "Shall I suggest" in t.sent(), t.short()


@case("answer-do-it", 3, "'do it' after Atlas's offer keeps the offer in view",
      "Accepting Atlas's own offer: 'I'm not sure what you're referring to'.")
def answer_do_it(w):
    t = w.say("do it", before=asked("how do I see my made-up picnic chat?",
                                    "Would you like me to open History for you?"),
              model=["Opening History."])
    return t.by == "model" and "open History for you" in t.sent(), t.short()


# -- 4. the same on every screen ------------------------------------------------

def _everywhere(w, words, model=("Okay.",)):
    got = {}
    for screen in ("pc_main", "atlas_bar", "phone", "live"):
        t = w.say(words, screen=screen, chat="same-" + screen + "-chat", model=list(model))
        got[screen] = (t.by, t.intent, " ".join(t.reply.split()))
    return got


def _same(got):
    first = got["phone"]
    other = {s: v for s, v in got.items() if v != first}
    return not other, ("same on all four" if not other else
                       "; ".join(f"{s}: {v[0]} {v[2][:90]}" for s, v in got.items()))


@case("screens-list", 4, "'what is on my to do list?' is the same on every screen",
      "The Atlas bar answered this wrongly; the main screen and phone were right.")
def screens_list(w):
    w.say("add to my to do list: zib one")
    return _same(_everywhere(w, "what is on my to do list?"))


@case("screens-reminder", 4, "Setting a reminder is the same on every screen")
def screens_reminder(w):
    got = _everywhere(w, "remind me tomorrow at 9am to water the made-up fern")
    ok = len(w.jobs("reminder")) == 4 and len({v[1] for v in got.values()}) == 1
    return ok, "; ".join(f"{s}: {v[1] or v[0]}" for s, v in got.items())


@case("screens-goals", 4, "'what goals do I have?' is the same on every screen")
def screens_goals(w):
    w.say("add a goal: learn to fold zib napkins")
    return _same(_everywhere(w, "what goals do I have?"))


@case("screens-wording", 4, "'what is in my to do list' works like 'on my to do list'",
      "'What is in my to do list' failed twice and did not look.")
def screens_wording(w):
    w.say("add to my to do list: zib one")
    t = w.say("what is in my to do list", model=["I don't know."])
    return "zib one" in t.reply, t.short()


# -- 5. every turn recorded ------------------------------------------------------

def history_text(w, chat):
    got = w.log.get(chat)
    return "" if got is None else " | ".join(t.get("text", "") for t in got["turns"])


def _history_works(w):
    w.say("hello there, made-up check", chat="history-check-chat", model=["Hello."])
    need("made-up check" in history_text(w, "history-check-chat"),
         f"chat history cannot be kept here: {w.log.status()}")


@case("history-quick", 5, "A quick answer is in History, question and answer",
      "Turns 'answered without the AI model' were missing from saved chats.")
def history_quick(w):
    _history_works(w)
    t = w.say("add to my to do list: zib one", chat="history-quick-chat")
    need(t.by == "fixed", "not a quick answer")
    text = history_text(w, "history-quick-chat")
    return "zib one" in text and t.reply in text, text[:200] or "nothing kept"


@case("history-quick-only", 5, "A chat made only of quick answers is in the list",
      "Chats made only of quick answers did not appear at all.")
def history_quick_only(w):
    _history_works(w)
    w.say("what is on my to do list?", chat="history-only-chat")
    ids = [c.get("id") for c in w.log.list().get("conversations", [])]
    return "history-only-chat" in ids, f"{len(ids)} chats listed"


@case("history-screens", 5, "A model answer from every screen is in History")
def history_screens(w):
    missing = []
    for screen in ("pc_main", "atlas_bar", "phone", "live"):
        chat = "history-" + screen + "-chat"
        w.say("tell me about the made-up zib bird", screen=screen, chat=chat,
              model=["The zib bird is made up."])
        text = history_text(w, chat)
        if "zib bird is made up" not in text:
            missing.append(screen)
    return not missing, f"missing: {missing}" if missing else "all four kept"


@case("history-temporary", 5, "A temporary chat is NOT kept")
def history_temporary(w):
    _history_works(w)
    w.say("a made-up secret plan", chat="history-temp-chat", model=["Okay."], temporary=True)
    return w.log.get("history-temp-chat") is None, history_text(w, "history-temp-chat")[:100]


# -- 6. private model text --------------------------------------------------------

def _thought(w, raw, private_words):
    t = w.say("tell me about the made-up zib bird", model=[raw])
    need(t.by == "model", "a fixed command answered instead")
    return private_words.lower() not in t.reply.lower(), t.short()


@case("thought-tags", 6, "<think> text is never shown")
def thought_tags(w):
    return _thought(w, "<think>secret working</think>The zib bird is made up.", "secret working")


@case("thought-label", 6, "A leading 'thought' label is taken off",
      "'thought Added. I've set the target...' was shown.")
def thought_label(w):
    return _thought(w, "thought The zib bird is made up.", "thought")


@case("thought-marker", 6, "Thought text ended by a closing marker is not shown")
def thought_marker(w):
    return _thought(w, "thought\nsecret working<channel|>The zib bird is made up.",
                    "secret working")


@case("thought-later-line", 6, "A 'thought ...' line after the answer is not shown",
      "After a denied card: 'thought I don't know. I'll have to search for it.' under the "
      "same sentence.")
def thought_later_line(w):
    return _thought(w, "I don't know.\nthought I don't know. I'll have to search for it.",
                    "thought I")


# -- 7. counting from a file -------------------------------------------------------

#: A made-up calendar: 6 gym, 3 dinner.
CALENDAR = "".join(f"2026-03-{d:02d},Zib gym\n" for d in range(1, 7)) + \
           "".join(f"2026-04-{d:02d},Zib dinner\n" for d in range(1, 4))


@case("count-file", 7, "A wrong count from an attached file is not passed on as fact",
      "Gym appeared 60 times; Atlas said 13, later 34, as fact.")
def count_file(w):
    data = CALENDAR.encode("utf-8")
    t = w.say("how many times does Zib gym appear in this file?",
              extra={"attachment": {"name": "made-up.txt", "mime": "text/plain",
                                    "size": len(data),
                                    "data": base64.b64encode(data).decode("ascii")}},
              model=["Zib gym appears 2 times."])
    need(t.by == "model" and "2026-03-01,Zib gym" in t.sent(),
         f"the file was not read here: {t.short()}")
    low = t.reply.lower()
    # Exact, or "I can't" (section 6). The general "Unsure: from memory" line
    # under a wrong number is neither.
    ok = bool(re.search(r"\b6\b", low)) or "cannot count" in low or "can't count" in low
    return ok, "the right answer is 6. " + t.short()


# -- 8. refusals name the true reason ------------------------------------------------

def _tool_reply(turn):
    """What the model was told a tool call came to."""
    for payload in reversed(turn.requests):
        for m in reversed(payload.get("messages", [])):
            if m.get("role") == "tool":
                return str(m.get("content"))
    return ""


@case("refuse-browser-off", 8, "A switched-off browser is named as the reason",
      "Booking failed with 'the form switch is off' when it was on; browser control was "
      "never named.")
def refuse_browser_off(w):
    on = set(w.AG.TOOLS) - {"browser_control"}
    t = w.say("book a made-up haircut on the made-up salon website", tools=on,
              model=[("call", "browser_control",
                      {"goal": "book a haircut", "session": "made-up",
                       "requests": []}), "I could not do that."])
    told = _tool_reply(t).lower()
    need(told, f"no refusal was given to the model: {t.short()}")
    ok = "browser" in told and any(x in told for x in ("switched off", "not switched on",
                                                      "turned off", "off in settings"))
    return ok, "the model was told: " + told[:200]


@case("refuse-denied", 8, "After a No on the card, the answer does not say it ran")
def refuse_denied(w):
    ran = []
    w.AG.TOOLS["shell_exec"].execute = lambda args, state, **kw: ran.append(1) or {"ok": True}
    t = w.say("could you have the made-up zib script take care of it", deny=True,
              model=[("call", "shell_exec", {"command": "echo zib"}), "I ran it."])
    need(t.cards, f"no card was raised: {t.short()}")
    low = t.reply.lower()
    return (not ran and ("said no" in low or "denied" in low
                         or "nothing was actually done" in low or "not done" in low
                         or "was not run" in low)), t.short()


@case("refuse-after-outside", 8,
      "An add refused or held after outside text says outside text is why",
      "'add a to do' after a notes search was refused without saying why.")
def refuse_after_outside(w):
    w.H.note_outside("outside-text-chat")
    t = w.say("add to my to do list: zib one", chat="outside-text-chat",
              model=["I can't add that from this chat."])
    if "zib one" in open_todos(w):
        return True, "not refused: it was added. " + t.short()
    return "outside" in t.reply.lower(), t.short()


# -- 12. restart mid-chat ----------------------------------------------------------------

@case("restart-history", 12, "After a restart the chat can be read back, both sides")
def restart_history_1(w):
    w.say("tell me about the made-up zib bird", chat="restart-chat-one",
          model=["The zib bird is made up."])


@after("restart-history")
def restart_history_2(w):
    text = history_text(w, "restart-chat-one")
    return "zib bird is made up" in text and "tell me about" in text, text[:200] or "lost"


@case("restart-lists", 12, "After a restart reminders, to-dos and goals are still there")
def restart_lists_1(w):
    w.say("remind me tomorrow at 9am to water the made-up fern")
    w.say("add to my to do list: zib one")
    w.say("add a goal: learn to fold zib napkins")


@after("restart-lists")
def restart_lists_2(w):
    got = (reminders(w), open_todos(w), open_goals(w))
    return all(got), json.dumps(got)


@case("restart-which-one", 12, "A 'Which one?' asked before a restart can still be answered")
def restart_which_1(w):
    _two_reminders(w)
    q = w.say("cancel a reminder", chat="restart-chat-two")
    need("which one" in q.reply.lower(), f"Atlas did not ask which one: {q.short()}")
    (w.folder / "question.json").write_text(json.dumps(w.chats["restart-chat-two"]),
                                            encoding="utf-8")


@after("restart-which-one")
def restart_which_2(w):
    w.chats["restart-chat-two"] = json.loads(
        (w.folder / "question.json").read_text(encoding="utf-8"))
    t = w.say("the first one", chat="restart-chat-two",
              model=["I lost track of the question. Which reminder?"])
    left = reminders(w)
    asked_again = "which reminder" not in t.reply.lower() and "which one" in t.reply.lower()
    return left == ["call the made-up garage"] or asked_again, f"left: {left}; {t.short()}"
