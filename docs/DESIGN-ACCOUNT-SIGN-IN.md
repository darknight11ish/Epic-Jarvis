# Design: Atlas signs in for you, account by account

Written 2026-12-26. The owner's words: "I would also like Atlas to be able to
sign in for me if I want that to be a thing and to be able to competently do
that as best as it can" and "It would be on a account by account basis".

**Status.** Most of the base already existed (`backend/jarvis_web_tasks.py`,
"Logins for websites", 2026-12-20). This change adds the per-account off switch
the warning switch and "one try, then stop". One choice below is still the owner's. Everything
here is tested on made-up pages with a made-up password. It has not been tried
on the owner's PC or on a real website.

## How it works

| Question | Answer |
|---|---|
| Where is the password? | In Windows Credential Manager (the locked list Windows keeps for your user), one entry per website. You type it on a card, never in chat. |
| Does the AI model see it? | No. The model writes a stand-in (`<secret>site_password</secret>`) and the browser code puts the real value in while typing. It is blanked from results, cards and logs. |
| Is it off by default? | Yes. "Logins for websites" is off, and a saved account types nothing until you approve its own first-use card. |
| Turning one account off | "stop signing in to example.com". The login stays saved. "let Atlas sign in to example.com" turns it back on and the card asks again. |
| Windows Hello or fingerprint | Every browser plan raises a card listing each step. As the code reads, that card needs Windows Hello on the PC or the phone's lock (the card has no risk rating, which counts as risky). Not tried on the PC. |
| Which window? | The visible one only. The windowless browser refuses saved passwords. |
| Real address check | Typed only on the exact website it was saved for, over https, checked at the moment of typing. A subdomain or look-alike is a different site. |
| CAPTCHA or two-step code | Atlas stops and hands the page to you. It never solves a CAPTCHA and never fetches a code. |
| Wrong password | One try. If a password box is still there on the sign-in page after the click, that account is paused. Also paused after three passwords typed with no sign-in seen to work. |
| Banks, webmail, password managers | Atlas refuses to drive these sites at all. That is an older rule and this design keeps it. |

"Did it work?" is a best guess from the page, not proof.

## Sites whose rules forbid automated sign-in: decided

On 2026-12-26 the owner chose to allow them, with a warning, and asked to be
able to tell Atlas to turn the warning off. The card that saves a login and the
first-use card carry the warning. "turn off the sign-in warning" asks one card;
"turn on the sign-in warning" is at once. Atlas keeps no list of such sites, so
the warning shows for every account.

## One choice is still the owner's

**Should Atlas stay signed in?** Today every job starts with an empty browser,
so it signs in again each time.

1. Stay signed in, per account, off until switched on (recommended). Fewer
   sign-ins means fewer codes, CAPTCHAs and lockouts. The saved sign-in sits on
   the PC, and a program running as you could use it, as with a normal browser.
2. Sign in fresh every time. Nothing is left behind, with more interruptions.

## What the rules of real websites say (checked 2026-12-26)

- **Amazon v. Perplexity:** on 4 August 2026 the US appeals court (9th Circuit)
  lifted the order against Perplexity's shopping agent, treating an agent on
  the user's own computer as the user's tool under computer-crime law. Amazon's
  own terms can still apply ([report](https://ppc.land/amazon-loses-injunction-blocking-perplexitys-ai-shopping-agent/)).
  The case is not over ([report](https://sellthrough.co/insights/amazon-perplexity-comet-ruling-november-2026)).
- **Google** may block sign-in from browsers "controlled through software
  automation" ([Google's help page](https://support.google.com/accounts/answer/7675428)).
  Atlas already stops at Google's sign-in page.
- **Meta (Facebook)** forbids automated access without written permission
  ([Meta's developer terms](https://developers.facebook.com/docs/development/terms-and-policies/automated-data-collection/)).

## Honest limits

- Any program running under your Windows account can read Credential Manager
  ([Microsoft's Raymond Chen](https://devblogs.microsoft.com/oldnewthing/20230206-00/?p=107797)).
  Atlas cannot change that.
- One saved login per website.
- Sign-in pages at `/auth/`, `/sso/`, or another company's service (Google,
  Microsoft, Okta) still stop and wait for you.

## Still to build

1. A "Sign-ins" list in Settings on the PC and the phone, with a switch per
   account. Until then it is chat only.
2. One "sign me in" step run by fixed code with one card, in place of the model
   planning each click and raising several cards.
3. A way to say where a site's sign-in page is, for sites that keep it on a
   different address.
4. Whatever the stay-signed-in choice picks.

The subscription list being built separately can read `saved_sites()` in
`jarvis_web_tasks.py`: `failed_at` is when a sign-in last did not work (0 when
fine) and `off` is whether the owner turned the account off.
