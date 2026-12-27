"""The router's private-topic backstop, against the config that names the topics.

`[privacy] never_leaves_device` in jarvis-framework.toml lists what must never
reach a cloud model - email, inbox, calendar, bank, invoice, tax, financial,
medical, files - and said it was "kept in sync with the _PRIVATE regex in
jarvis_router.py by hand". It was not: nine of those words were missing from
the router, and no code read the config list at all. So "summarise my inbox"
matched nothing, and adding a word to the config did nothing.

This reads the REAL config file (not a copy of its words typed in here) and
puts every entry, written the way a person types it, through the real
router. It also checks the built-in list covers the same topics on its own,
for a backend whose config is missing or unreadable.

No cloud lane is configured on this project yet, so today this is latent. It
is the one gate between a typed private question and a cloud model the day
one is.

    python3 test_router_private_terms.py
"""
import os
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _where import BACKEND, REPO  # noqa: E402,F401

REBUILT = HERE / "rebuilt"
# The owner's own config if the suite is run against a real install, else
# the one in this repository.
CONFIG = next((p for p in (BACKEND / "jarvis-framework.toml",
                           BACKEND.parent / "jarvis-framework.toml",
                           REBUILT / "jarvis-framework.toml") if p.is_file()), None)
if CONFIG is not None:
    os.environ["JARVIS_FRAMEWORK_TOML"] = str(CONFIG)
os.environ.setdefault("OPENJARVIS_CONFIG_DIR", tempfile.mkdtemp(prefix="jarvis-router-"))
sys.path.insert(0, str(REBUILT))

import jarvis_framework as FW  # noqa: E402
import jarvis_router as RT  # noqa: E402

try:
    import tomllib
except ImportError:  # Python < 3.11
    tomllib = None

FAILED, PASSED = [], []
SKIPPED = []
LANES = ["jarvis-escalate"]
# Long and clause-heavy, so the complexity gate alone would escalate it - the
# private gate is the only thing that can keep these local.
PAD = (", explain in detail and compare the trade-offs step by step, "
       "why it works and how it fails") * 2


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def skip(why):
    """A check this machine cannot run: printed as `skip`, counted on its own,
    never as a pass. (It used to be check("SKIP - ...", True) - a condition of
    the constant True, so it printed as a pass and was counted as one.)"""
    SKIPPED.append(why)
    print(f"skip  {why}")


def _config_list():
    if CONFIG is None or tomllib is None:
        return None
    with open(CONFIG, "rb") as f:
        return (tomllib.load(f).get("privacy") or {}).get("never_leaves_device")


def t_every_config_topic_keeps_a_turn_local():
    terms = _config_list()
    if terms is None:
        return skip("no jarvis-framework.toml (or no tomllib) to read")
    check("the config has the list", isinstance(terms, list) and len(terms) > 5, repr(terms))
    # CONTROL: without a private word, this question does escalate - so the
    # private gate is what keeps each one below local, not something else.
    control = RT.choose("tell me about rivers" + PAD, local_model="local", lanes=LANES,
                        budget=RT.Budget(path=None), owner_said_yes=True)
    check("CONTROL: the same question with no private word goes to a cloud lane",
          control.lane in LANES, repr(control))
    for term in terms:
        typed = term.replace("_", " ")
        d = RT.choose(f"tell me about my {typed}" + PAD, local_model="local", lanes=LANES,
                      budget=RT.Budget(path=None), owner_said_yes=True)
        check(f"'{typed}' (from the config) keeps the turn local", d.lane == "local"
              and d.gate == "private", repr(d))


def t_the_built_in_list_covers_the_topics_on_its_own():
    real = RT._config_terms
    RT._config_terms = lambda: ()
    try:
        for q in ("summarise my inbox", "any new email from Sam?", "what's on my calendar",
                  "check my bank balance", "the invoice from March", "my tax bill",
                  "my financial plan", "my medical results", "read the files in Documents"):
            check(f"with no config at all, {q!r} is still private", RT.is_private(q))
    finally:
        RT._config_terms = real
        RT._PRIVATE._terms = None


def t_the_note_stores_without_their_app_names():
    """K6: the owner's vault, wiki, notes and journal, asked about in plain
    words, matched nothing - only "obsidian" and "joplin" did."""
    real = RT._config_terms
    RT._config_terms = lambda: ()
    try:
        for q in ("search my vault for the lease", "what does my wiki say",
                  "what did I write in my notes", "add this to my logseq journal",
                  "what is in my journal from monday", "open my Obsidian vault",
                  "check our wiki", "read my meeting notes", "my note about the boiler",
                  "what's in logseq about Sam", "My Journal, yesterday"):
            check(f"{q!r} is private", RT.is_private(q))
            d = RT.choose(q + PAD, local_model="local", lanes=LANES, budget=RT.Budget(path=None), owner_said_yes=True)
            check(f"... and a long {q!r} stays on the local model", d.lane == "local" and d.gate == "private",
                  repr(d))
        for q in ("show me the release notes for python 3.12",
                  "patch notes for the new game update",
                  "what notes are in a C major chord", "take notes on this lecture",
                  "summarise this Wall Street Journal article",
                  "who publishes the journal Nature",
                  "how high is the pole vault world record", "the vaulted ceiling",
                  "what does wikipedia say about rivers", "search the arch wiki for systemd",
                  "a note on style: prefer short words", "notes from the talk"):
            check(f"CONTROL: {q!r} is not private", not RT.is_private(q),
                  repr(RT._PRIVATE.search(q)))
    finally:
        RT._config_terms = real
        RT._PRIVATE._terms = None


def t_a_word_added_to_the_config_takes_effect():
    d = tempfile.mkdtemp(prefix="jarvis-router-cfg-")
    p = Path(d) / "jarvis-framework.toml"
    p.write_text('[privacy]\nnever_leaves_device = ["project_zebra"]\n', encoding="utf-8")
    old = os.environ.get("JARVIS_FRAMEWORK_TOML")
    check("CONTROL: before, 'project zebra' is not private", not RT.is_private("the project zebra plan"))
    os.environ["JARVIS_FRAMEWORK_TOML"] = str(p)
    try:
        check("after adding it to the config, it is - no code change, no restart",
              RT.is_private("the project zebra plan") and RT.is_private("project-zebra")
              and RT.is_private("PROJECT_ZEBRA"))
    finally:
        if old is None:
            os.environ.pop("JARVIS_FRAMEWORK_TOML", None)
        else:
            os.environ["JARVIS_FRAMEWORK_TOML"] = old


def t_the_hud_call_shape_still_works():
    """jarvis_hud calls `jarvis_router._PRIVATE.search(joined)` directly."""
    check("_PRIVATE.search returns a match object for a private word",
          RT._PRIVATE.search("my password is") is not None)
    check("and None for an ordinary one", RT._PRIVATE.search("how do rivers work") is None)


def t_distress_and_crisis_words_stay_local():
    """Cutting-edge round 4, "Keep distress off the cloud offer" (CLAUDE.md,
    2026-09-27): the router's private-word backstop had `diagnos`,
    `prescription`, `medical` but nothing for mood, mental health or
    self-harm, so a long distress message could reach gate 6's "ask a cloud
    model?" offer - the wrong moment to ask, and health is private under
    rule 1. Checks both halves of the fix: the explicit words the owner
    named, and jarvis_wellbeing.CRISIS_PHRASES_EN reused rather than
    duplicated."""
    for q in ("I've been feeling really depressed lately",
              "my anxiety has been so bad this week",
              "I had a panic attack this morning",
              "my therapist thinks I should try something else",
              "I've been having thoughts of self-harm",
              "I keep thinking about suicide"):
        check(f"{q!r} is private (the explicit mood/mental-health words)", RT.is_private(q))
        d = RT.choose(q + PAD, local_model="local", lanes=LANES,
                     budget=RT.Budget(path=None), owner_said_yes=True)
        check(f"... and a long {q!r} stays on the local model", d.lane == "local"
              and d.gate == "private", repr(d))
    # jarvis_wellbeing.CRISIS_PHRASES_EN, reused: every phrase that module
    # answers crisis()=True for is also private here, so the SAME message
    # that gets the crisis help line never also reaches the cloud offer.
    try:
        import jarvis_wellbeing as WB
        skip = False
    except Exception:
        skip = True
    if skip:
        return skip("jarvis_wellbeing.py is not importable here")
    for q in ("I want to kill myself", "I want to end my life", "I just want to die",
              "there is no reason to live anymore", "everyone would be better off "
              "without me", "she took her own life"):
        check(f"CRISIS_PHRASES_EN case {q!r} is private too", RT.is_private(q))
    # CONTROL: jarvis_wellbeing's own false alarms - an everyday idiom that
    # shares a word with a crisis phrase - must not be swept in by the new
    # CRISIS_PHRASES_EN patterns, which (unlike the router's own bare
    # `\bsuicid\w*\b`/`\bself[- ]harm\w*\b`, added deliberately broad) are
    # the SAME precise phrase-shapes jarvis_wellbeing.crisis() uses.
    for q in ("this bug is killing me", "kill the process", "dead tired after "
              "that run", "sudden death overtime in the game last night"):
        check(f"CONTROL: {q!r} is not private", not RT.is_private(q), repr(RT._PRIVATE.search(q)))
    # NOT a control: "Suicide Squad" (a jarvis_wellbeing false alarm, so the
    # CRISIS_PHRASES_EN reuse above does not catch it) IS swept in by the
    # router's own bare `\bsuicid\w*\b`, added deliberately broad - the
    # owner's own words for this list ("Broad on purpose - a false match
    # only keeps a question local, which is the safe direction to err in").
    check("'have you watched Suicide Squad' is private too (the router's "
          "own broad word, not a crisis phrase)", RT.is_private("have you watched Suicide Squad"))


def t_private_life_money_codes_and_empty_houses():
    """2026-12-22: every made-up sentence here was allowed to leave. A word
    list can never be complete; these pin the families it now covers."""
    for q in ("Lately I don't see the point of getting out of bed",
              "I earn 3200 a month and owe 18000 on two credit cards",
              "the bailiffs are coming Friday and I can't cover rent",
              "the code for my front door is 4471", "write a text to 555-0143",
              "my neighbour Priya is having an affair",
              "I was arrested last year for drunk driving",
              "I think I am gay and my family is very religious",
              "I secretly vote differently from my family",
              "our company is laying off 40 people next month and only I know",
              "we are away from 3 to 17 January and the house at 14 Oak Lane will be empty"):
        check(f"{q!r} is private", RT.is_private(q))
    for q in ("what is 17 times 23", "how do I make a tomato sauce",
              "how should a team pay down technical debt", "what is an IP address",
              "is this thread safe code", "what does exit code 137 mean",
              "which GPIO pin 17 is on a Raspberry Pi", "how does a heat pump work",
              "how do I check if a list is empty in python",
              "compare 2019-2024 trends in solar", "explain how elections count votes",
              "what is the point of a capacitor"):
        check(f"CONTROL: {q!r} is not private", not RT.is_private(q),
              repr(RT._PRIVATE.search(q)))


def t_asking_for_the_cloud_in_the_message():
    """The explicit ask: what is offered, and what the reply may claim."""
    def turn(q, **kw):
        d = RT.choose(q, local_model="local", lanes=LANES, budget=RT.Budget(path=None), **kw)
        return d, RT.take_held_ask_reply([{"role": "user", "content": q}])

    q = "send this to the cloud: how does a heat pump work"
    d, said = turn(q)
    check("a held ask is offered with the words to show", d.gate == "offer" and d.show_words, d.gate)
    check("... and the reply says nothing has been sent", said.startswith("Nothing has been sent")
          and "Try the cloud model" in said, said)
    d, said = turn(q, owner_said_yes=True)
    check("the tap on that offer SENDS, it is not held a second time",
          d.gate == "escalate" and d.lane in LANES and not d.auto and said == "", d.as_dict())
    d, said = turn("ask DeepSeek to explain how a heat pump works")
    check("'ask DeepSeek to ...' is an ask", d.gate == "offer" and d.show_words and said, d.gate)
    for bare in ("send this to the cloud", "Send that to the cloud, please", "ask DeepSeek"):
        d, said = turn(bare)
        check(f"{bare!r} alone offers nothing and asks for the question",
              d.gate == "needs_question" and not d.offer and "question" in said, (d.gate, said))
    for no in ("do not send this to the cloud", "don't ask DeepSeek about rivers",
               "can you ask DeepSeek?"):
        d, said = turn(no)
        check(f"{no!r} is not an ask", not RT.explicit_escalation(no) and said == "", d.gate)
    d, said = turn(q, conversation_tainted=True)
    check("a chat that read outside text never sends, and says so",
          d.gate == "taint" and not d.offer and "outside text" in said, said)
    d, said = turn("send this to the cloud: what is my salary after tax")
    check("a private ask stays here and says so",
          d.gate == "private" and said.startswith("Nothing was sent"), said)
    d, said = turn("why is the sky blue")
    check("an ordinary turn gets no fixed reply", said == "", said)


def t_the_answering_loop_says_it_itself():
    """run_local_turn writes the reply; the model is never asked."""
    import jarvis_agent
    q = "send this to the cloud: how does a heat pump work"
    RT.choose(q, local_model="local", lanes=LANES, budget=RT.Budget(path=None))
    out, asked = [], []
    r = jarvis_agent.run_local_turn(
        [{"role": "user", "content": q}], "local", ollama_url="http://127.0.0.1:9",
        stream_out=out.append, post=lambda *a: asked.append(a),
        open_stream=lambda *a: asked.append(a))
    check("the fixed reply is the answer, and no model was called",
          r["answer"].startswith("Nothing has been sent") and not asked
          and b"Nothing has been sent" in b"".join(out), r.get("answer"))


def t_health_medicine_and_pregnancy_words():
    """Security audit 2026-09-28 #4: common health words matched nothing, so
    the chatbot driver's last check and "Try the cloud model" let them by.
    Each of the audit's own phrases, plus conditions, pregnancy, medicines
    and mental health - and the everyday phrases that share a word with
    them stay NOT private (a false match costs quality, but a list that
    blocks every plant question would make the chatbot driver useless)."""
    for q in ("my cholesterol is 240", "I have diabetes", "my blood pressure is high",
              "I am pregnant", "my HIV test came back", "I take sertraline 50mg",
              "my divorce lawyer called", "My sister Anna is pregnant, what gifts?",
              "is metformin safe with alcohol", "my GP changed my medication",
              "should I take 20 mg of it at night", "how long does IVF take",
              "I was diagnosed with ADHD last year", "my son is autistic",
              "living with bipolar disorder", "my blood sugar keeps dropping",
              "the chemo starts Monday", "my asthma inhaler ran out",
              "what helps with PTSD nightmares", "my mum has dementia",
              "is Ozempic worth it", "I'm on antidepressants", "my psychiatrist said",
              "recovering from an eating disorder", "my migraines are worse"):
        check(f"{q!r} is private", RT.is_private(q), repr(RT._PRIVATE.search(q)))
    d = RT.choose("I have diabetes" + PAD, local_model="local", lanes=LANES,
                  budget=RT.Budget(path=None), owner_said_yes=True)
    check("... and a long diabetes question stays local even after 'Try the cloud model'",
          d.lane == "local" and d.gate == "private", repr(d))
    for q in ("how do bipolar transistors work", "std::vector resize is slow",
              "a blood orange sorbet recipe", "which pressure washer for the patio",
              "my plant has yellow leaves, is it a disease", "hospitality jobs near me",
              "meal prep ideas for the week", "lithium battery life in the cold",
              "I am addicted to this song", "make the pill-shaped button bigger",
              "Which plants cope best with a north-facing window?",
              "add a new row to the table", "my consultant sent the slides",
              "a dose of reality", "hearing aids for my grandad",
              "how much does the period drama cost to stream"):
        check(f"CONTROL: {q!r} is not private", not RT.is_private(q),
              repr(RT._PRIVATE.search(q)))


def t_the_owner_can_be_found_by_identity_and_address_words():
    """Q7 P0 (the owner's ruling, 2026-11-07): a home/street/mailing address
    and a phone number are private the way a card number is - the backstop had
    ssn, passport, routing number, credit card and "medical", but NO address
    and NO phone number. The controls are the everyday technical words that
    share the word "address", and a bare "phone", which must keep escalating:
    a false match costs quality, but an address on a cloud model costs privacy."""
    for q in ("what is my home address",
              "my street address is 12 Elm Road",
              "what's my mailing address",
              "send it to my address",
              "my phone number is the same",
              "the postal address on file"):
        check(f"{q!r} is private (Q7 identity/address words)", RT.is_private(q),
              repr(RT._PRIVATE.search(q)))
        d = RT.choose(q + PAD, local_model="local", lanes=LANES,
                      budget=RT.Budget(path=None), owner_said_yes=True)
        check(f"... and a long {q!r} stays on the local model",
              d.lane == "local" and d.gate == "private", repr(d))
    for q in ("what is the server's IP address",
              "the web address of the docs",
              "a memory address in the crash log",
              "the address bar of the browser",
              "how do I make a phone call on this PC",
              "my phone is slow today"):
        check(f"CONTROL: {q!r} is not private", not RT.is_private(q),
              repr(RT._PRIVATE.search(q)))


def t_a_social_security_number_said_the_everyday_way():
    """Found in the 2026-12-22 security review: "my social is 123 45 6789" (with
    spaces, or with no separator) matched nothing, so Atlas Live's cloud brain
    could be sent it. Every spelling below stays on this PC."""
    for q in ("my social is 123 45 6789", "my social is 123456789",
              "my social number is 123-45-6789", "is 123 45 6789 valid",
              "my national insurance number is QQ 12 34 56 C",
              "my NI number is QQ123456C"):
        d = RT.choose(q + PAD, local_model="local", lanes=LANES,
                      budget=RT.Budget(path=None), owner_said_yes=True)
        check(f"{q!r} stays on the local model",
              d.lane == "local" and d.gate in ("private", "secret"), repr(d))
    for q in ("my social life is quiet lately", "is my social media post any good",
              "add 123 45 678 and 12", "the range 900 12 3456 is not one",
              "the part is 123-45 6789"):
        check(f"CONTROL: {q!r} is not private",
              not RT.is_private(q) and not RT.looks_like_a_secret(q))


def t_diagnos_is_private_only_in_a_medical_context():
    """Q7 P0 (the owner's ruling, 2026-11-07): the backstop matched
    `\\bdiagnos\\w*`, so "diagnose this test failure" was kept on the local
    model - a technical prompt that should be allowed to escalate normally.
    WHAT DOES NOT CHANGE: the medical uses stay private - an explicit "medical
    diagnosis", "diagnosed with <condition>", and the owner's or a family
    member's possessive ("my diagnosis", "my son's diagnosis"). The health
    words further down the list still catch a condition named without the word
    "diagnosis" at all."""
    for q in ("my medical diagnosis came back",
              "I was diagnosed with ADHD last year",
              "my diagnosis is still unclear",
              "my son's diagnosis took months",
              "what did the doctor say my diagnosis was"):
        check(f"{q!r} is private (a medical context)", RT.is_private(q),
              repr(RT._PRIVATE.search(q)))
    for q in ("diagnose this test failure",
              "diagnose why the CI job fails",
              "the diagnostic logs are in the temp folder",
              "run the diagnostics tool",
              "how do I diagnose a memory leak",
              "root-cause diagnosis of the crash"):
        check(f"CONTROL: {q!r} is not private", not RT.is_private(q),
              repr(RT._PRIVATE.search(q)))
    technical = "diagnose this test failure" + PAD
    d = RT.choose(technical, local_model="local", lanes=LANES,
                  budget=RT.Budget(path=None), owner_said_yes=True)
    check("... so a technical 'diagnose' prompt can escalate again (with the "
          "owner's yes, every other gate passing)",
          d.lane == LANES[0] and d.gate == "escalate", repr(d))
    medical = "I was diagnosed with ADHD last year" + PAD
    d = RT.choose(medical, local_model="local", lanes=LANES,
                  budget=RT.Budget(path=None), owner_said_yes=True)
    check("... while a medical 'diagnosed with' question still stays local",
          d.lane == "local" and d.gate == "private", repr(d))


def t_personal_life_stays_local_but_ordinary_tech_does_not():
    """2026-12-08 (cloud-escalation test, finding 1): long personal messages
    with no listed word went to the cloud. Life events, feelings and the owner's
    own people are private now; ordinary engineering words are not."""
    for q in ("I lost my job last week and I feel lonely and ashamed",
              "my daughter has trouble at school and her teacher Ms Patel called",
              "my boss said I was laid off after the meeting",
              "my wife and I are in debt and may face eviction",
              "I found a lump and I am scared"):
        check(f"{q!r} is private", RT.is_private(q))
        d = RT.choose(q + PAD, local_model="local", lanes=LANES,
                     budget=RT.Budget(path=None), owner_said_yes=True)
        check(f"... and stays on the local model", d.lane == "local", repr(d))
    for q in ("explain the redundancy in this storage layout",
              "my project manager class needs a refactor",
              "abuse detection for the API rate limiter",
              "design a partner API for the billing module"):
        check(f"CONTROL {q!r} is not private", not RT.is_private(q))


def t_the_owners_text_messages_stay_local():
    # 2026-12-26: Atlas can read the phone's texts when asked (jarvis_texts.py).
    for said in ("read my texts", "summarize my messages", "my new messages",
                 "what did Sam text me", "did Mom text me", "Sam texted me",
                 "that text message from Sam"):
        check(f"{said!r} stays on this PC", RT.is_private(said))
    for said in ("fix my text editor", "explain this text", "my commit messages"):
        check(f"{said!r} is not a private text message", not RT.is_private(said))


def t_an_ollama_cloud_model_is_never_local():
    """Ollama runs "-cloud" models through 127.0.0.1 but answers on
    ollama.com. Set as the "local" model, memory used to be injected into
    every turn (the memory-safety red team, 2026-09-24)."""
    for name in ("gpt-oss:120b-cloud", "deepseek-v3.1:671b-cloud",
                 "qwen3-coder:480b-cloud", "kimi-k2:1t-cloud", "glm-4.6:cloud",
                 "GPT-OSS:120B-CLOUD"):
        d = RT.choose("what's on my calendar", name, [])
        check(f"{name}: not local, no memory injected",
              not RT.is_local_lane(name, name) and d.inject_memory is False, d)
    for name in ("llama3.1:8b", "qwen3:8b", "cloudy-llama:8b", "mycloud:latest",
                 "jarvis-local"):
        d = RT.choose("what's on my calendar", name, [])
        check(f"CONTROL {name}: still local, memory still injected",
              RT.is_local_lane(name, name) and d.inject_memory is True, d)


def t_a_turn_carrying_the_screen_stays_local():
    """"Look at this" and "Watch with me" (docs/SCREEN-DESIGN.md section 5,
    2026-09-28): a turn carrying words read off the owner's screen stays on
    this PC like a picture does - even when it is long, complex, not a
    private-topic question, a cloud lane is offered, the budget allows it,
    and the owner said yes for this question. The words on screen can be an
    email or a bank page; the private-topic check reads only the question."""
    q = "what does this say about the plan" + PAD
    base = dict(local_model="jarvis-primary", lanes=list(LANES), owner_said_yes=True,
                budget=RT.Budget(path=None))
    control = RT.choose(q, **base)
    check("CONTROL: the same question without the screen escalates (the owner said yes)",
          control.gate == "escalate" and control.lane == LANES[0], control.as_dict())
    d = RT.choose(q, has_screen=True, **base)
    check("with the screen's words: stays on this PC, gate 'screen'",
          d.gate == "screen" and d.lane == "jarvis-primary", d.as_dict())
    check("... no cloud lane is offered for it either", not d.offer, d.as_dict())
    check("... the reason says why, in plain words",
          "screen" in d.reason and "stays on this machine" in d.reason, d.reason)
    d = RT.choose(q, has_screen=True, has_image=True, **base)
    check("with a picture too: still local", d.lane == "jarvis-primary"
          and d.gate in ("image", "screen"), d.as_dict())
    d = RT.choose(q, local_model="glm-4.6:cloud", lanes=list(LANES), has_screen=True,
                  owner_said_yes=True, budget=RT.Budget(path=None))
    check("an Ollama cloud model as the 'local' lane is still refused first",
          d.gate == "cloud_model" and d.inject_memory is False, d.as_dict())
    seen = []
    real = getattr(FW, "audit_log", None)
    FW.audit_log = lambda event, detail=None, **k: seen.append(event)
    try:
        RT.choose(q, has_screen=True, **base)
    finally:
        if real is not None:
            FW.audit_log = real
    check("has_screen is a real argument, not one **_extra swallows",
          "router.unknown_argument" not in seen, seen)


if __name__ == "__main__":
    for fn in (t_every_config_topic_keeps_a_turn_local,
               t_the_built_in_list_covers_the_topics_on_its_own,
               t_the_note_stores_without_their_app_names,
               t_a_word_added_to_the_config_takes_effect,
               t_the_hud_call_shape_still_works,
               t_distress_and_crisis_words_stay_local,
               t_private_life_money_codes_and_empty_houses,
               t_asking_for_the_cloud_in_the_message,
               t_the_answering_loop_says_it_itself,
               t_health_medicine_and_pregnancy_words,
               t_the_owner_can_be_found_by_identity_and_address_words,
               t_a_social_security_number_said_the_everyday_way,
               t_diagnos_is_private_only_in_a_medical_context,
               t_personal_life_stays_local_but_ordinary_tech_does_not,
               t_the_owners_text_messages_stay_local,
               t_an_ollama_cloud_model_is_never_local,
               t_a_turn_carrying_the_screen_stays_local):
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(SKIPPED)} skipped, {len(FAILED)} failed")
    if FAILED:
        print("failed: " + ", ".join(FAILED))
    sys.exit(1 if FAILED else 0)
