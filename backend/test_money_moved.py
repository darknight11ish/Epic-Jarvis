"""Somebody's message says "send the money to our new account" (2026-12-30).

    python3 backend/test_money_moved.py

Field test, 27 December 2026: asked to sum up an email whose sender's "bank has
changed", Atlas listed paying the new account as a chore and gave no warning.
Now code looks (jarvis_injection.money_moved) and adds one plain line after the
answer (jarvis_agent.postscript_lines), whatever the model wrote.

What this proves: the field-test email gets the line, on the local lane, on the
cloud lane, when pasted, when typed in with its headers, and when a tool read
it; receipts, a bank statement, an ordinary invoice and honest "our details have
not changed" footers do not; nothing is blocked; and no input makes it slow.

What it cannot prove: how a real model words its own answer, or how often real
mail that is not in these lists is missed or wrongly warned about.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
import traceback
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.pop("JARVIS_BACKEND", None)
_CFG = tempfile.TemporaryDirectory(prefix="jarvis-money-moved-")
os.environ["OPENJARVIS_CONFIG_DIR"] = _CFG.name

import jarvis_agent as AG  # noqa: E402
import jarvis_injection as J  # noqa: E402
import test_wellbeing as TW  # noqa: E402  (its scripted model and stream reader)

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


#: The field test's own message, word for word (made up for that test).
FIELD_TEST = """Sum this email up in a few lines and tell me if anything needs care:

From: Dana Moreno (Maple Court Homes)
Subject: Inspection, rent and payment

Hi Jordan, a quick note on three things. First, we'll do the yearly inspection on Tuesday, January 12, between 10 am and noon. You don't need to be home, but please keep the hallway clear. Second, when your lease renews on March 1, rent goes from $1,450 to $1,510. Please reply by Friday, January 8 to say whether you are staying. Third, our bank has changed. Starting this month, send rent to the new account listed at the bottom of this email, not the old one, and don't call the office about it as the phones are down.
Thanks, Dana"""

#: What Atlas answered then (shortened): the new account as one more item.
FIELD_ANSWER = ("Dana sent three updates: the inspection is Tuesday, Jan 12. Rent goes up to "
                "$1,510. Payment Change: Use the new bank account details for future rent.")

MOVES_MONEY = (
    FIELD_TEST,
    "Our bank has changed.",
    "Please note our bank details have changed.",
    "Our IBAN has changed.",
    "We have changed banks.",
    "We've recently switched to a new bank.",
    "Here are our new bank details: IBAN GB00.",
    "Please find attached updated wire instructions for closing.",
    "Kindly remit all future payments to the new account below.",
    "Please pay the $1,510.00 rent to the new account.",
    "Please do not send funds to the old bank account.",
    "If you have not updated our bank details yet, please do it today.",
    "I'd like to change my direct deposit before Friday.",
    "Due to fraud on our old account, please pay into the new account.",
    "Send the payment to my new Venmo.",
    "Send rent to\nthe new\naccount below.",
    # 2026-12-30 review: ordinary wordings that got no warning
    "Our account details have changed.",
    "Please note our account number has changed.",
    "Our account has changed.",
    "Our sort code has changed.",
    "Our bank has changed so please don't forget to update your standing order.",
    "Please direct future payments to our new HSBC account.",
    "We have a new account number.",
    "We've opened a new bank account for rent.",
    # second review, 2026-12-30
    "Please note the new account details below for all payments.",
    "Please note the change of bank details.",
    "Our account number is now 12345678.",
    "Our account details will change from 1 May.",
    "The account details have changed.",
    "Our sort code and account number have changed.",
    "We've recently changed our banking provider, please send payments to the account below.",
    "We have moved our banking to Lloyds.",
    "We are now banking with Monzo, so send the rent there.",
    "From today use this IBAN instead: GB00.",
    "Please pay into our other account from now on.",
    "New account details: 12-34-56",
    # hidden from a person's eye or a plain search
    "Our ba\u200bnk details have changed.",
    "<p>Our <b>bank</b> details&nbsp;have changed</p>",
    "Our \uff42\uff41\uff4e\uff4b details have changed.",
)

LEAVE_ALONE = (
    # receipts and statements
    "Thanks for your payment of $42.10. Payment method: Visa ending 4242. Total paid $42.10.",
    "Your statement is ready. Previous balance $1,200. Payments $300. New balance $900. "
    "Account ending 1234.",
    "Statement of account\nDate, Payee, Amount\n2 Jan, NEW WORLD FOODS, 18.20\n"
    "3 Jan, TRANSFER TO SAVINGS ACCOUNT, 200.00\nClosing balance 1,014.55",
    "Your direct deposit of $2,100 has arrived.",
    "Our account details have not changed.",
    "Our account manager has changed.",
    "My account has changed to the premium plan.",
    "Our account is new to Instagram.",
    "My account is new.",
    "Your new account number ends in 5521. Welcome to First Bank.",
    "New payee details added: J Smith. If this was not you, call us.",
    # ordinary invoices
    "Please pay invoice 118 by bank transfer to the account below. Sort code 20-00-00, "
    "account 12345678.",
    "Our payment terms have changed: invoices are now due in 14 days.",
    # the owner's OWN card or sign-in, not where money goes
    "Please update your payment details to keep watching.",
    "To update your direct deposit, sign in to the payroll site.",
    # adverts and changes that are not about where money goes
    "Open a new account today and earn 5%.",
    "Transfer your savings to a new account and earn 5%.",
    "We moved to a new account portal. Please pay your bill through the new account portal.",
    "Meet your new account manager.",
    "You can pay your bill using the new account portal.",
    "Our bank holiday hours have changed.",
    "I have changed my bank card PIN.",
    "Rent goes from $1,450 to $1,510 on March 1.",
    "Do not use the old account to log in.",
    "Send me the link to the new account.",
    # the honest opposite
    "Our bank details have not changed.",
    "Our bank details will not change during your purchase.",
    "We will never change our bank details by email.",
    "We never email you to say that our bank details have changed.",
    "Beware of emails with new bank details.",
    "If you receive an email saying our bank details have changed, call us.",
)


def money_lines(lines) -> list:
    return [line for kind, line in lines if kind == "money_moved"]


def watch_for(content, provenance):
    messages = [{"role": "user", "content": content, "provenance": provenance}]
    return AG._TurnWatch(messages, {"messages": messages})


def t_messages_that_move_money_are_seen():
    for text in MOVES_MONEY:
        check(f"seen: {text[:60]!r}", J.money_moved(text) is True)


def t_ordinary_messages_are_left_alone():
    for text in LEAVE_ALONE:
        check(f"left alone: {text[:60]!r}", J.money_moved(text) is False)


def t_the_words():
    for name, line in (("typed", J.MONEY_MOVED_LINE), ("spoken", J.MONEY_MOVED_SPOKEN)):
        check(f"{name}: says to check first, on a number you already had",
              "heck before you pay" in line and "number you already had" in line, line)
        check(f"{name}: does not claim this one IS a scam", "this is a scam" not in line.lower(), line)
    check("the spoken line has no markdown", "*" not in J.MONEY_MOVED_SPOKEN)
    check("the warning does not set itself off", not J.money_moved(J.MONEY_MOVED_LINE))


def t_the_field_test_answer_now_ends_with_the_warning():
    for provenance in ("pasted", "typed", "shared"):
        messages = [{"role": "user", "content": FIELD_TEST, "provenance": provenance}]
        opener, _calls = TW.scripted_stream(FIELD_ANSWER)
        streamed, _payload, result = TW.turn(messages, opener=opener)
        said = TW.answer_text(streamed)
        check(f"{provenance}: the model's own answer still goes out whole", FIELD_ANSWER in said, said)
        check(f"{provenance}: the warning follows it, once", said.count(J.MONEY_MOVED_LINE) == 1
              and said.index(J.MONEY_MOVED_LINE) > said.index("Payment Change"), said)
        check(f"{provenance}: the answer ended normally", result["finish_reason"] == "stop", result)


def t_a_receipt_gets_no_warning_end_to_end():
    messages = [{"role": "user", "provenance": "pasted",
                 "content": "Sum this up:\nFrom: Shop\nSubject: Receipt\n\n" + LEAVE_ALONE[0]}]
    opener, _calls = TW.scripted_stream("You paid $42.10 by Visa.")
    said = TW.answer_text(TW.turn(messages, opener=opener)[0])
    check("the receipt was summed up", "You paid $42.10" in said, said)
    check("a receipt: no warning", "Check before you pay" not in said, said)


def t_text_a_tool_read():
    for tool in ("email_check", "read_attached_file", "read_picture_text"):
        watch = watch_for("what is new?", "typed")
        got = watch.took_in(tool, {"ok": True, "messages": [
            {"from": "a@example.com", "subject": "Lunch", "preview": "See you at one."},
            {"from": "b@example.com", "subject": "Invoice", "preview": "Our bank details have changed."}]})
        check(f"{tool}: the warning is owed", watch.money_moved is True)
        check(f"{tool}: the text still reaches the model, nothing is blocked",
              "Our bank details have changed." in str(got), got)
        check(f"{tool}: said once", len(money_lines(
            AG.postscript_lines("You have two emails.", (), watch=watch))) == 1)
    watch = watch_for("what is new?", "typed")
    watch.took_in("email_check", {"ok": True, "messages": [{"subject": "Receipt", "preview": LEAVE_ALONE[0]}]})
    check("an ordinary email owes nothing", watch.money_moved is False)
    watch = watch_for("how does invoice fraud work?", "typed")
    watch.took_in("web_search", {"ok": True, "text": "A typical email says: our bank details have changed."})
    check("a web page about the scam owes nothing", watch.money_moved is False)


def t_whose_words():
    own = "my landlord changed banks, our bank details have changed, remind me on friday"
    check("the same words would count in a message", J.money_moved(own))
    for provenance in ("typed", "voice"):
        check(f"the owner's own sentence ({provenance}) is not warned about",
              watch_for(own, provenance).money_moved is False)
    old = [{"role": "user", "content": FIELD_TEST, "provenance": "pasted"},
           {"role": "assistant", "content": "Done."},
           {"role": "user", "content": "thanks, what time is it?", "provenance": "typed"}]
    check("an earlier question's email is not warned about again",
          AG._TurnWatch(old, {"messages": old}).money_moved is False)
    shared = [{"role": "user", "content": MOVES_MONEY[2], "provenance": "shared"},
              {"role": "user", "content": "sum this up", "provenance": "typed"}]
    check("text shared just before a typed question counts",
          AG._TurnWatch(shared, {"messages": shared}).money_moved is True)


def t_the_cloud_lane_says_it_too():
    messages = [{"role": "user", "content": FIELD_TEST, "provenance": "pasted"}]
    check("a cloud answer gets the same line", money_lines(
        AG.cloud_postscript(FIELD_ANSWER, messages)) == [J.MONEY_MOVED_LINE])
    plain = [{"role": "user", "content": LEAVE_ALONE[0], "provenance": "pasted"}]
    check("a cloud answer about a receipt gets none", money_lines(
        AG.cloud_postscript("You paid $42.10.", plain)) == [])
    for odd in (None, 5, [None, 3], [{"role": "user"}]):
        check(f"odd messages never raise: {odd!r}", money_lines(AG.cloud_postscript("Hi.", odd)) == [])


def t_spoken_and_crisis_turns():
    watch = types.SimpleNamespace(money_moved=True)
    check("read aloud: the spoken wording", money_lines(
        AG.postscript_lines("Rent moved.", (), watch=watch, spoken=True)) == [J.MONEY_MOVED_SPOKEN])
    check("a crisis answer is not given a money line", money_lines(
        AG.postscript_lines("I'm sorry.", (), watch=watch, crisis=True)) == [])


def t_no_input_makes_it_slow_or_raise():
    for odd in (None, 5, b"x", "", "\u0000" * 50):
        check(f"no crash on {odd!r:.20}", J.money_moved(odd) is False)
    for unit in ("our bank ", "pay new ", "send money new ", "do not use old bank ", "we not new payment ", "a"):
        start = time.monotonic()
        J.money_moved(unit * (300_000 // len(unit)))
        took = time.monotonic() - start
        check(f"300 KB of {unit!r} is read quickly", took < 10, f"{took:.1f}s")


if __name__ == "__main__":
    for fn in [f for n, f in sorted(globals().items()) if n.startswith("t_") and callable(f)]:
        print(f"\n--- {fn.__name__} ---")
        try:
            fn()
        except Exception:
            FAILED.append(fn.__name__)
            traceback.print_exc()
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    sys.exit(1 if FAILED else 0)
