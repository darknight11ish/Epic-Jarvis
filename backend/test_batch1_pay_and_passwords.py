"""Batch 1 of the fix plan: a paying click always meets the payment card, and a
saved password only goes into a password box.

    python3 test_batch1_pay_and_passwords.py
"""
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import jarvis_agent as A
import jarvis_browser_control as B
import jarvis_ui_control as U

FAILED, PASSED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(f"{'ok   ' if cond else 'FAIL '} {name}" + (f"\n        {detail}" if detail and not cond else ""))


def page(*elements):
    return {"url": "https://shop.example.com/cart", "title": "Cart",
            "elements": [{"role": r, "name": n, "text": n, "enabled": True,
                          "password": p} for (r, n, p) in elements]}


def t_an_unmarked_pay_click_is_made_final():
    for name in ("Pay now", "Pay $42.00", "Buy now", "Complete purchase"):
        p = B.plan("buy it", "s", [{"role": "button", "name": name, "action": "click"}],
                   read=lambda s, n=name: page(("button", n, False)))
        check(f"{name!r} is final although the model did not say so",
              len(p.steps) == 1 and p.steps[0].final and p.steps[0].heavy, p.steps)


def t_an_ordinary_click_is_not_made_final():
    p = B.plan("look", "s", [{"role": "button", "name": "Continue", "action": "click"}],
               read=lambda s: page(("button", "Continue", False)))
    check("Continue stays an ordinary click", len(p.steps) == 1 and not p.steps[0].final)


def t_a_pay_click_before_another_step_is_not_done():
    p = B.plan("buy", "s", [{"role": "button", "name": "Pay now", "action": "click"},
                            {"role": "button", "name": "Help", "action": "click"}],
               read=lambda s: page(("button", "Pay now", False), ("button", "Help", False)))
    check("a pay click that is not last is left out, in words",
          [s.name for s in p.steps] == ["Help"] and p.unmatched, (p.steps, p.unmatched))


def t_a_hand_built_plan_cannot_click_pay():
    clicked = []
    p = B.Plan(goal="g", session="s", steps=[B.Step(
        session="s", url="https://shop.example.com/cart", role="button", name="Pay now",
        action="click", value=None, why="")])
    out = B.run(p, read=lambda s: page(("button", "Pay now", False)),
                act=lambda st: clicked.append(st), approved=True)
    check("run() never clicks Pay that was not on the payment card",
          not clicked and not out.get("ok"), (clicked, out))


def t_the_agent_treats_it_as_a_form_send():
    check("the turn's form rules apply to an unmarked pay click",
          A._has_final_request({"requests": [{"action": "click", "name": "Pay now"}]}))
    check("and not to an ordinary one",
          not A._has_final_request({"requests": [{"action": "click", "name": "Help"}]}))


def t_a_saved_password_only_into_a_password_box():
    read = lambda s: page(("textbox", "Search", False), ("textbox", "Password", True),
                          ("textbox", "Email", False))
    def plan(name, secret):
        return B.plan("sign in", "s", [{"role": "textbox", "name": name, "action": "type",
                                        "value": f"<secret>{secret}</secret>"}], read=read)
    p = plan("Search", "site_password")
    check("not into an ordinary box", not p.steps and p.unmatched
          and p.unmatched[0]["value"] == "(withheld)", p.unmatched)
    check("into a password box", len(plan("Password", "site_password").steps) == 1)
    check("the saved user name still goes in an ordinary box",
          len(plan("Email", "site_username").steps) == 1)


def t_a_box_that_stopped_being_a_password_box_stops_the_run():
    typed, asked = [], []
    p = B.plan("sign in", "s", [{"role": "textbox", "name": "Password", "action": "type",
                                 "value": "<secret>site_password</secret>"}],
               read=lambda s: page(("textbox", "Password", True)))
    out = B.run(p, read=lambda s: page(("textbox", "Password", False)),
                act=lambda st: typed.append(st), approved=True,
                secrets=lambda n, h: asked.append(n) or "not-a-real-value")
    check("nothing is typed and the value is never looked up",
          not typed and not asked and not out.get("ok"), (typed, asked, out))


def tree(name):
    return [{"name": name, "automation_id": "b", "control_type": "Button", "enabled": True}]


def t_no_pay_click_in_your_own_browser():
    p = U.plan("buy it", "Cart - Google Chrome",
               [{"control": "Place your order", "action": "click"}],
               read=lambda w: tree("Place your order"))
    check("control_computer leaves a pay button alone",
          not p.steps and p.unmatched and p.unmatched[0].get("code") == "pay_click",
          (p.steps, p.unmatched))
    clicked = []
    hand = U.Plan(goal="g", window="Cart - Google Chrome", steps=[U.Step(
        window="Cart - Google Chrome", control="Pay now", automation_id="b", action="click")])
    out = U.run(hand, read=lambda w: tree("Pay now"), act=lambda s: clicked.append(s),
                approved=True, audit=lambda *a: None)
    check("and run() does not press one either", not clicked and not out.get("ok"), out)


def t_what_atlas_browser_refuses_is_refused_in_yours():
    try:
        U.plan("place a market order for 10 shares", "Broker - Google Chrome",
               [{"control": "Next", "action": "click"}], read=lambda w: tree("Next"))
        refused = False
    except ValueError:
        refused = True
    check("trading is refused in your own browser", refused)
    p = U.plan("note: place a market order for 10 shares", "todo.txt - Notepad",
               [{"control": "Save", "action": "click"}], read=lambda w: tree("Save"))
    check("the same words in Notepad are just words", len(p.steps) == 1)


def t_more_paying_words_and_fewer_false_ones():
    from jarvis_web_tasks import surely_pays
    for name in ("Order now", "Buy", "Buy with 1-Click",
                 "Start free trial", "Donate $25", "Make payment", "Place bid", "PayPal",
                 "Complete purchase", "Complete checkout", "Purchase"):
        check(f"pays: {name}", surely_pays(name))
    for name in ("Checkout", "Proceed to checkout", "Check out", "Purchase history",
                 "Purchase orders", "Continue", "Subscribe", "Book now", "Confirm booking"):
        check(f"does not force the card: {name}", not surely_pays(name))
    p = U.plan("go", "Cart - Google Chrome", [{"automation_id": "btn-pay", "action": "click"}],
               read=lambda w: [{"name": "", "automation_id": "btn-pay",
                                "control_type": "Button", "enabled": True}])
    check("a nameless pay button is known by its id", not p.steps, p.unmatched)


def main():
    for name, fn in list(globals().items()):
        if name.startswith("t_") and callable(fn):
            print(f"\n{name}")
            try:
                fn()
            except Exception:
                traceback.print_exc()
                FAILED.append(name)
    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
