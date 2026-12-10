"""jarvis_job_check.py - "does this job post look real?", from the words pasted.

THE OWNER'S ASK (2026-12-06): Atlas should research jobs and "make sure they are
real and trusted job postings". This is the SAFE CORE of that: a checker that
reads ONLY what the owner pastes (a link, the words of a post, a recruiter's
message) and says, in plain words, what looks wrong and what to check by hand.

WHAT IT IS NOT
    It does not open the link, search the web, look up a company or call a
    model. Nothing is fetched, nothing is stored, nothing is sent, and nothing
    is applied to. A fetch would be `read_web_page`'s job and would raise that
    tool's own approval card; this module is the part that needs none.
    Because it cannot look anything up, it NEVER says a job is "verified" or
    "real". Its best answer is "no warning signs in what you pasted", and it
    says in the same breath that this proves nothing.

WHY EACH SIGN IS HERE
    The signs are the ones consumer-protection and job-site guidance agree on
    (the FTC and the Identity Theft Resource Center: pay-to-start, pressure,
    an address slightly off; Indeed's and LinkedIn's own scam advice; a link
    whose real owner is its rightmost part). Each one carries its reason in
    plain words, so the answer explains itself. A sign is HARD when it is how
    these scams are run (money up front, a check to deposit, gift cards, ID or
    bank details for an application, a link that hides its real address); it is
    SOFT when honest posts sometimes do it too (a chat-app interview, "apply
    now", a free-mail recruiter). Soft signs never say "scam"; they say "be
    careful, check this".

THE RULES IT KEEPS
    * Pure: stdlib only, no I/O, no clock, no random. Same words in, same words out.
    * Never raises: bad input is "nothing to check", never a crash.
    * Reads at most MAX_CHARS characters, with bounded patterns only.
    * Never repeats the owner's pasted text back (a job post can hold an email
      address or phone number); it names a link's host and a recruiter's email
      DOMAIN only.
"""
from __future__ import annotations

import ipaddress
import re
from urllib.parse import urlsplit

#: Read at most this much of what was pasted.
MAX_CHARS = 20000

#: How many reasons the answer lists.
MAX_REASONS = 6

NOTHING_PASTED = (
    "Paste the job link, or the words of the post or the recruiter's message, and I will "
    "check it for warning signs. I can only read what you paste: I will not open the "
    "link or look anything up."
)

NOT_LOOKED_UP = (
    "I did not open the link or look anything up. I only read the words you pasted."
)

# --------------------------------------------------------------------- links --

_URL = re.compile(r"(?:https?://|www\.)[^\s<>\"'\)\]]+", re.I)

#: Short-link services: they hide where a link really goes.
SHORTENERS = frozenset({
    "bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd", "cutt.ly",
    "rb.gy", "shorturl.at", "tiny.cc", "buff.ly", "rebrand.ly", "t.ly", "v.gd",
})

#: Hiring systems companies run their own job pages on. A real company can be on
#: one of these; so can anyone who signs up, so this is a hint, not a verdict.
HIRING_SYSTEMS = (
    "greenhouse.io", "lever.co", "ashbyhq.com", "workable.com", "smartrecruiters.com",
    "myworkdayjobs.com", "icims.com", "recruitee.com", "bamboohr.com", "jobvite.com",
    "breezy.hr", "teamtailor.com", "personio.com", "taleo.net",
)

#: Big job boards: listings there are copies or ads, so the job still has to be
#: found on the employer's own careers page.
JOB_BOARDS = (
    "linkedin.com", "indeed.com", "glassdoor.com", "ziprecruiter.com", "monster.com",
    "careerbuilder.com", "simplyhired.com", "snagajob.com", "dice.com", "wellfound.com",
)

#: Endings scams lean on far more than honest employers do. Weak, so SOFT.
ODD_ENDINGS = frozenset({
    "xyz", "top", "click", "site", "online", "shop", "icu", "buzz", "rest", "cfd",
    "sbs", "monster", "live", "life", "fun", "quest", "cyou",
})

#: Two-part endings, so "x.co.uk" is read as owned by "x", not by "co.uk".
_TWO_PART = frozenset({
    "co.uk", "org.uk", "ac.uk", "com.au", "net.au", "org.au", "co.nz", "co.in",
    "co.za", "co.jp", "com.br", "com.mx", "com.sg", "com.hk", "com.tr", "com.ar",
    "co.il", "co.kr", "com.my", "com.ph", "com.ng", "com.pk", "com.eg",
})

_FREE_MAIL = frozenset({
    "gmail.com", "googlemail.com", "yahoo.com", "ymail.com", "outlook.com",
    "hotmail.com", "live.com", "msn.com", "aol.com", "icloud.com", "me.com",
    "proton.me", "protonmail.com", "mail.com", "gmx.com", "gmx.net", "zoho.com",
    "yandex.com", "qq.com", "163.com",
})

_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]{1,64}@([A-Za-z0-9.\-]{1,100}\.[A-Za-z]{2,24})")


def _registrable(host: str) -> str:
    """The part of a host that is 'owned': its last two labels, or three for a
    two-part ending. No public-suffix list is shipped, so this is a close guess
    for common endings, which is all a plain-words warning needs."""
    labels = [x for x in host.split(".") if x]
    if len(labels) <= 2:
        return ".".join(labels)
    if ".".join(labels[-2:]) in _TWO_PART:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def _under(host: str, suffixes) -> bool:
    return any(host == s or host.endswith("." + s) for s in suffixes)


def link_facts(raw: str) -> dict:
    """What can be said about ONE link from its words alone. Never raises.

    Keys: host, owner (the part that counts), kind ("hiring_system", "job_board",
    "shortener", "other" or "unreadable"), hard (list of reasons), soft (list)."""
    out = {"host": "", "owner": "", "kind": "unreadable", "hard": [], "soft": []}
    try:
        text = str(raw or "").strip().rstrip(".,;:!?")
        if text.lower().startswith("www."):
            text = "http://" + text
        parts = urlsplit(text)
        netloc = parts.netloc
        host = (parts.hostname or "").lower().strip(".")
    except Exception:                                     # noqa: BLE001
        out["soft"].append("The link is not readable as an address.")
        return out
    if not host:
        out["soft"].append("The link is not readable as an address.")
        return out
    out["host"] = host
    out["owner"] = _registrable(host)
    out["kind"] = "other"

    if "@" in netloc:
        out["hard"].append(
            "The link has an @ in it, which can make it look like it goes to one "
            "website while it really goes to another.")
    try:
        ipaddress.ip_address(host)
        out["hard"].append(
            "The link is a string of numbers, not a company's website name.")
    except ValueError:
        pass
    if any(ord(c) > 127 for c in host) or any(l.startswith("xn--") for l in host.split(".")):
        out["hard"].append(
            "The website name uses look-alike characters, a trick to copy a real company's name.")
    labels = host.split(".")
    if len(labels) >= 4 and any(l in ("com", "net", "org", "co") for l in labels[:-2]):
        out["hard"].append(
            f"The part of the link that counts is {out['owner']}, not the company name "
            "written in front of it.")

    if host in SHORTENERS:
        out["kind"] = "shortener"
        out["soft"].append(
            "It is a short link, so you cannot see where it really goes. Ask for the "
            "full address, or find the job on the company's own website.")
    elif _under(host, HIRING_SYSTEMS):
        out["kind"] = "hiring_system"
    elif _under(host, JOB_BOARDS):
        out["kind"] = "job_board"
    else:
        end = host.rsplit(".", 1)[-1]
        if end in ODD_ENDINGS:
            out["soft"].append(
                f"The link ends in .{end}, which scams use a lot and honest companies rarely do.")
        if out["owner"].split(".")[0].count("-") >= 3:
            out["soft"].append("The website name is long and full of dashes, which is common in fake sites.")
    return out


# -------------------------------------------------------------------- words --
# (id, pattern, reason). Every pattern is bounded: no nested or open-ended quantifiers.

_HARD_WORDS = (
    ("pay_to_start",
     re.compile(r"\b(?:registration|training|application|processing|starter|onboarding|"
                r"background[- ]check|security|equipment|software|uniform)\s+(?:fee|fees|deposit|kit)\b|"
                r"\b(?:pay|send|wire|transfer)\b[^.\n]{0,40}\b(?:a\s+)?(?:fee|deposit)\b|"
                r"\b(?:buy|purchase)\b[^.\n]{0,30}\b(?:your\s+own\s+)?(?:equipment|laptop|supplies|software)\b", re.I),
     "It asks you to pay for something up front (a fee, a deposit or equipment). A real job pays you; it does not charge you to start."),
    ("check_to_deposit",
     re.compile(r"\b(?:we\s+(?:will\s+)?(?:send|mail)|send\s+you|mail\s+you)\b[^.\n]{0,30}\b(?:check|cheque)\b|"
                r"\bdeposit\b[^.\n]{0,20}\b(?:the\s+|this\s+|a\s+)?(?:check|cheque)\b|"
                r"\bcashier'?s\s+(?:check|cheque)\b", re.I),
     "It talks about sending you a check to deposit. That is a well-known trick: the check later bounces and the money you sent out is yours to lose."),
    ("gift_cards",
     re.compile(r"\b(?:gift\s*cards?|itunes\s+cards?|google\s+play\s+cards?|steam\s+cards?|prepaid\s+cards?)\b", re.I),
     "It mentions gift or prepaid cards. No real employer takes payment or does business in gift cards."),
    ("pay_in_crypto",
     re.compile(r"\b(?:pay|send|deposit|transfer|wire)\w*\b[^.\n]{0,40}\b(?:bitcoin|btc|usdt|ethereum|crypto(?:currency)?)\b", re.I),
     "It asks you to pay or move money in crypto."),
    ("id_or_bank_up_front",
     re.compile(r"\b(?:send|provide|submit|upload|share|give|email|text)\b[^.\n]{0,40}\b(?:social\s+security|ssn|"
                r"bank\s+(?:account|details|login|statement)|routing\s+number|passport|driver'?s\s+licen[cs]e|"
                r"id\s+(?:card|photo)|photo\s+id)\b", re.I),
     "It asks for ID or bank details as part of applying. Those usually come only after a written offer, through the company's own system."),
)

_SOFT_WORDS = (
    ("chat_app",
     re.compile(r"\b(?:interview|chat|contact|message|reach|text)\b[^.\n]{0,40}\b(?:telegram|whatsapp|signal|wechat|hangouts)\b|"
                r"\binterview\w*\s+(?:via|by|through|over)\s+(?:text|chat|messag\w+|instant)\b", re.I),
     "It moves you to a chat app or a text interview. Some real recruiters do, but scams do it a lot."),
    ("pressure",
     re.compile(r"\b(?:apply|respond|reply|act|contact\s+us)\s+(?:immediately|right\s+now|today|asap)\b|"
                r"\blimited\s+(?:spots|positions|openings)\b|\burgent(?:ly)?\s+hiring\b|"
                r"\bhiring\s+immediately\b|\bstart\s+(?:immediately|today|tomorrow)\b", re.I),
     "It pushes you to act fast. Pressure is a common sign of a scam."),
    ("odd_work",
     re.compile(r"\b(?:re-?shipping|package\s+forwarding|payment\s+processor|process(?:ing)?\s+payments|"
                r"mystery\s+shopper|money\s+transfer\s+agent|reship)\b", re.I),
     "It describes work that scams often use (reshipping packages, processing payments, mystery shopping)."),
    ("evergreen",
     re.compile(r"\b(?:talent\s+(?:pool|community|network)|future\s+(?:opportunities|openings|roles)|always\s+hiring|"
                r"continuous(?:ly)?\s+(?:hiring|accepting|recruiting)|evergreen\s+(?:role|position|requisition)|"
                r"pipeline\s+(?:role|position|of\s+candidates))\b", re.I),
     "It reads like a standing 'talent pool' ad, not a real open job. These often have no actual opening, so check the company's own careers page for the exact role."),
    ("crypto_mention",
     re.compile(r"\b(?:bitcoin|btc|usdt|crypto(?:currency)?)\b", re.I),
     "It mentions crypto. That can be an honest crypto company, so check the company itself."),
)

_NO_EXPERIENCE = re.compile(r"\bno\s+(?:prior\s+)?experience\s+(?:needed|required|necessary)\b|\bno\s+experience\b", re.I)
_BIG_PAY = re.compile(
    r"\$\s?(\d{2,3}(?:,\d{3})?)\s*(?:/|per|an?)\s*(hr|hour|day|week)\b", re.I)


def _big_pay(text: str) -> bool:
    for m in _BIG_PAY.finditer(text):
        try:
            n = int(m.group(1).replace(",", ""))
        except ValueError:
            continue
        unit = m.group(2).lower()
        if (unit in ("hr", "hour") and n >= 60) or (unit == "day" and n >= 400) or (unit == "week" and n >= 2000):
            return True
    return False


# ----------------------------------------------------------------- the check --

def check(pasted) -> dict:
    """Read the pasted words and say what looks wrong. Never raises.

    Returns {"label": "nothing"|"danger"|"caution"|"no_signs",
             "hard": [...], "soft": [...], "links": [link_facts...],
             "emails": [domain...]}.
    "nothing" means there was too little to check."""
    try:
        text = str(pasted or "")[:MAX_CHARS]
    except Exception:                                     # noqa: BLE001
        text = ""
    links = []
    seen = set()
    for m in _URL.finditer(text):
        f = link_facts(m.group(0))
        key = f["host"] or m.group(0)
        if key in seen:
            continue
        seen.add(key)
        links.append(f)
        if len(links) >= 5:
            break
    emails = []
    for m in _EMAIL.finditer(text):
        d = m.group(1).lower().strip(".")
        if d not in emails:
            emails.append(d)
        if len(emails) >= 5:
            break

    hard, soft = [], []

    def add(bucket, reason):
        if reason not in bucket:
            bucket.append(reason)

    for f in links:
        for r in f["hard"]:
            add(hard, r)
        for r in f["soft"]:
            add(soft, r)
    for _id, pat, reason in _HARD_WORDS:
        if pat.search(text):
            add(hard, reason)
    for _id, pat, reason in _SOFT_WORDS:
        # "pays in crypto" is already a hard reason; do not also say "mentions crypto".
        if _id == "crypto_mention" and any("crypto" in h for h in hard):
            continue
        if pat.search(text):
            add(soft, reason)
    if _NO_EXPERIENCE.search(text) and _big_pay(text):
        add(soft, "It promises high pay for no experience. If the pay sounds too good for the work, it usually is.")
    # Hidden text or instructions aimed at an AI (2026-12-10): the same pure scan the
    # resume tailoring uses. Soft, because a copied page can carry stray markup.
    try:
        import jarvis_job_hunt as _JH
        if not _JH.scan_posting(text)["clean"]:
            add(soft, "The text has hidden characters or instructions aimed at an AI rather than at you. "
                      "Do not paste it into an AI tool unchecked, and read the real page yourself.")
    except Exception:                                     # noqa: BLE001 - the check stands without it
        pass
    free = [d for d in emails if d in _FREE_MAIL]
    if free:
        add(soft, f"The recruiter writes from a free email address ({free[0]}). Real recruiters usually "
                  "write from the company's own address (agencies can differ).")

    if len(text.strip()) < 25 and not links:
        label = "nothing"
    elif hard:
        label = "danger"
    elif soft:
        label = "caution"
    else:
        label = "no_signs"
    return {"label": label, "hard": hard, "soft": soft, "links": links, "emails": emails}


# ------------------------------------------------------------------- answers --

_HEADLINE = {
    "danger": "This looks like a scam. Do not apply, pay anyone, or send any details.",
    "caution": "I see some warning signs, so be careful before you go on.",
    "no_signs": "I found no warning signs in what you pasted. That does not prove the job is real.",
}


def _link_line(f: dict) -> str:
    host = f.get("host") or "that link"
    kind = f.get("kind")
    if kind == "hiring_system":
        return (f"{host} is a hiring system many companies use. Anyone can post there, so "
                "still find the job on the company's own website.")
    if kind == "job_board":
        return (f"{host} is a big job board. A listing there can be a copy or an ad, so find "
                "the same job on the company's own website.")
    if kind == "shortener":
        return f"{host} is a short link, so I cannot tell where it goes."
    if kind == "other":
        return f"The link belongs to {f.get('owner') or host}. Make sure that is really the company."
    return "I could not read that link as a website address."


def format_answer(result: dict) -> str:
    """The plain-words answer. Never raises; always ends with what was NOT done."""
    try:
        label = result.get("label")
        if label == "nothing":
            return NOTHING_PASTED
        lines = [_HEADLINE.get(label, _HEADLINE["no_signs"])]
        reasons = list(result.get("hard") or []) + list(result.get("soft") or [])
        if reasons:
            lines.append("")
            lines.append("What I noticed:")
            lines.extend(f"- {r}" for r in reasons[:MAX_REASONS])
            if len(reasons) > MAX_REASONS:
                lines.append(f"- ...and {len(reasons) - MAX_REASONS} more.")
        links = result.get("links") or []
        if links:
            lines.append("")
            lines.append("About the link:" if len(links) == 1 else "About the links:")
            lines.extend(f"- {_link_line(f)}" for f in links[:3])
        lines.append("")
        lines.append("Check it yourself:")
        lines.append("1. Open the company's own website by typing its name yourself (not the link you were "
                     "sent) and find this same job on its Careers page.")
        emails = result.get("emails") or []
        if emails:
            lines.append(f"2. Check the recruiter's email ends in the company's own address. This one ends in {emails[0]}.")
        else:
            lines.append("2. Check the recruiter's email ends in the company's own address.")
        lines.append("3. Never pay anyone, buy equipment, or send ID or bank details before you have a written offer.")
        lines.append("")
        lines.append(NOT_LOOKED_UP)
        return "\n".join(lines)
    except Exception:                                     # noqa: BLE001
        return NOTHING_PASTED


def answer(pasted) -> str:
    """check() then format_answer(): the one call chat makes."""
    return format_answer(check(pasted))
