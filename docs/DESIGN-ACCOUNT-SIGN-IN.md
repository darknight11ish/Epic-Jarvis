# Design: Atlas signs in for you, account by account

Written 2026-12-26. The owner's words: "I would also like Atlas to be able to
sign in for me if I want that to be a thing and to be able to competently do
that as best as it can" and "It would be on a account by account basis".

**Status.** Most of the base already existed (`backend/jarvis_web_tasks.py`,
"Logins for websites", 2026-12-20). This change adds the per-account off switch
the warning switch, "one try, then stop" and staying signed in. Both of the owner's choices are answered below. Everything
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

## Staying signed in: decided

On 2026-12-26 the owner chose "Stay signed in": per account, off until he
switches it on. Asked with that choice, he was told that other programs running
under his Windows user could use the saved sign-in.

| Question | Answer |
|---|---|
| Switching it on | "stay signed in to example.com". The first-use card asks again and says what it means. Nothing is kept before that yes and a sign-in that worked. |
| What is kept | That site's cookies, and its subdomains'. No other site's. A site that remembers you some other way will ask you to sign in again. |
| Where | `signed-in/<site>.bin` in Atlas's settings folder, scrambled with a key in Windows Credential Manager. Not in backups. The file tool never opens that folder. |
| Seeing it | The plan card says the steps run inside your account. Reading that site needs a card even if you named it. |
| Ending it | "sign out of example.com" (or "stop staying signed in to ..."), turning the account off, forgetting the login, a refused password, or 30 days unused. |

Signing out here throws away Atlas's copy. It does not press the website's own
"sign out", so the site may still count that sign-in as open until it expires.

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

## The switches in Settings

Both apps' Limits screens show two switches for each saved login: "Sign in to
example.com" and "Stay signed in to example.com". The same things can be said
in chat or to Atlas Live. Turning one on never skips the first-use card.

## "Sign me in" (one step)

Say "sign me in to example.com", typed or to Atlas Live. No model plans any of
it. You get one card naming the page Atlas will open. After your yes it opens
that page in its window on your PC, checks the address is that very site, types
your login once, presses the sign-in button and tells you what happened.

It stops, and leaves the window to you, at a captcha or a code, at a page on
another site, and when it cannot tell for sure which boxes or button to use.
Atlas tries `https://example.com/login`. If the sign-in page is somewhere else,
say "the sign-in page for example.com is" and the address. It must be on that
site.

It needs "Logins for websites" and browser control switched on. It has been
tested with made-up pages only, not on a real website or your PC.

The subscription list being built separately can read `saved_sites()` in
`jarvis_web_tasks.py`: `failed_at` is when a sign-in last did not work (0 when
fine) and `off` is whether the owner turned the account off.
