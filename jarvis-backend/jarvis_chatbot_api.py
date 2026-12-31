"""jarvis_chatbot_api.py - the chatbot driver's API adapters: Atlas talks to
ChatGPT, DeepSeek, Mistral, Grok, OpenRouter or Groq through each company's
official API, with a key the owner saved on this PC.

NEW MODULE, shipped whole (like jarvis_chatbot.py, which it plugs into, and
jarvis_chatbot_gemini.py beside it). Reachable from both apps through
/api/chatbot/* (jarvis_chatbot_routes.py, docs/JARVIS-API.md section 87)
once that service's key is saved on the PC. NOT yet tried against any
real service.

THE OWNER'S DECISION (CLAUDE.md, "The chatbot driver becomes versatile",
2026-09-28): "an API adapter - one adapter speaking the common OpenAI-style
API, so a key reaches ChatGPT, DeepSeek, Mistral, Grok, OpenRouter and
similar (keys under rule 3; each host a named way out)".

ONE ADAPTER FAMILY, SIX PRESETS
Every preset speaks the same "Chat Completions" shape: POST
<base>/chat/completions with {"model", "messages"}, one answer back (not
streamed). Each preset registers as ITS OWN chatbot id (openai_api,
deepseek_api, ...), so the one approval card names the exact service, its
host and its model. Where each address comes from (checked 2026-09-28; the
providers' documentation sites were blocked from the container this was
written in, so each was read from the provider's OWN code on GitHub where
that was possible):

    openai_api      https://api.openai.com/v1         VERIFIED: openai/openai-python
                                                      (_client.py; /chat/completions)
    deepseek_api    https://api.deepseek.com          VERIFIED 2026-10-06: DeepSeek's own
                                                      "Models & Pricing" page
                                                      (api-docs.deepseek.com/quick_start/
                                                      pricing/) names this as the Base URL
                                                      (OpenAI format). It also names the
                                                      current models - deepseek-flash
                                                      (DeepSeek-V4.1-Flash) and
                                                      deepseek-v4-pro - and says the legacy
                                                      names deepseek-v4-flash and
                                                      deepseek-v4-flash-vision-exp are still
                                                      accepted. It does NOT name
                                                      deepseek-chat, which this preset used
                                                      to default to: see Preset.model below
    mistral_api     https://api.mistral.ai/v1         VERIFIED: mistralai/client-python
                                                      (README "global" server;
                                                      chat.py path /v1/chat/completions)
    xai_api         https://api.x.ai/v1               HOST VERIFIED (xai-org/xai-sdk-python:
                                                      "The API is hosted on api.x.ai");
                                                      the /v1/chat/completions path is
                                                      not in that SDK (it speaks gRPC);
                                                      seen 2026-09-28 in xAI's own
                                                      client, xai-org/grok-build (base
                                                      https://api.x.ai/v1, then
                                                      "chat/completions"), not in the
                                                      API reference (blocked)
    openrouter_api  https://openrouter.ai/api/v1      VERIFIED: OpenRouterTeam/typescript-sdk
                                                      (lib/config.ts; chatSend.ts
                                                      /chat/completions)
    groq_api        https://api.groq.com/openai/v1    VERIFIED: groq/groq-python
                                                      (_client.py base; completions.py
                                                      /openai/v1/chat/completions)

The default models are a cheap first choice, NOT checked against any price
list (the price pages were blocked too); the owner changes one with a line
under [chatbot] in jarvis-framework.toml (MODEL_KEY below), read once when
Atlas starts.

THE KEYS (rule 3: never logged, sent only to the one service they
authenticate against, never in plain text on disk)
  * Kept in Windows Credential Manager - the SAME store and the SAME code as
    the web-search keys (jarvis_token_store.default_store, which tests swap
    through its _STORE_FACTORY), one entry per service (KEY_TARGETS). No
    environment variable, no file, no new store.
  * Added on the PC only, like the web-search keys: one line in PowerShell
    in Atlas's folder, `py -3 jarvis_chatbot_api.py key openai` (the key is
    pasted at a hidden prompt). The phone never sends one.
  * A preset with no key is `ready=False` with that one line as its note,
    BEFORE any card (jarvis_chatbot.plan() asks ready()).
  * The key is read when a conversation opens, handed to jarvis_scrub (so a
    log line holding it is hidden by value), attached ONLY to a request
    whose host is that preset's own pinned host, over https, and dropped
    when the conversation closes. A redirect is REFUSED, never followed
    (urllib would copy the Authorization header onto it). Nothing here logs;
    the audit gets counts only. An error never quotes the provider's own
    error text (some echo part of the key).

WHAT IS SENT, AND WHEN
Exactly the messages the driver hands to send() - each already passed
jarvis_chatbot.last_check() - plus this conversation's earlier messages and
replies (the API has no memory of its own; that IS the conversation). No
system message, no Atlas instructions, nothing else. The history lives in
this adapter, in memory, for this one conversation, and is dropped at close.

MONEY: A MONTHLY LIMIT PER SERVICE (the owner's decision, CLAUDE.md,
2026-09-28, "A money limit comes before API chatbots are used for real")
"A monthly amount per service, set on the PC; Atlas stops that service when
it is reached, and the approval card shows how much is left. Prices change,
so the amount is an estimate from a price list the owner can see and
correct, and the card says 'about'."
  * The price list: DEFAULT_PRICES below, dollars per million word-pieces
    (tokens) in and out, per service AND model. EVERY DEFAULT EXCEPT DeepSeek's
    is UNVERIFIED - written from memory on PRICES_WRITTEN with no price page
    reachable - and every place that shows one says so. DeepSeek's two were
    read from its own price page on 2026-10-06 and are deliberately its
    PEAK, cache-MISS numbers: the worst case, so a wrong guess stops the
    month EARLY rather than letting it run past the limit (a too-low price is
    the unsafe direction for a spending limit). Off-peak is exactly half.
    The owner corrects one on the PC:
    `py -3 jarvis_chatbot_api.py price openai 0.25 2.00`. A model with no
    price (a model line the list does not know) cannot be used until the
    owner sets one: without a price there is no way to keep to the limit.
  * The limit: `py -3 jarvis_chatbot_api.py limit openai 5` ($5 a calendar
    month). NO LIMIT, NO CONVERSATION: a service with a key but no limit is
    not ready, and says so. Setting, raising and lowering a limit, and
    correcting a price, are done on the PC's command line only - the same
    place a key is added - because raising a limit is a loosening. There is
    no route for any of it; both apps only read it.
  * What is counted: every answer's `usage` (tokens in and out) times the
    price, per calendar month (this PC's local time), kept in a small file
    on the PC (money_path(): numbers only - never the key, never a word of a
    message). OpenRouter can report a real cost (`usage.cost`, in dollars);
    when it does, that is counted instead of the estimate. An answer with no
    `usage` is estimated from its length. `py -3 jarvis_chatbot_api.py spent`
    shows the month, the limits and the price list.
  * When it stops: ready_for() refuses a conversation once the month's
    estimate has reached the limit (so the card is never shown); and before
    EVERY message (before_send, which jarvis_chatbot.run() asks, and send()
    again) that message must fit in what is left, or the conversation ends
    there with plain words. In a comparison that chatbot drops out and the
    others carry on (jarvis_chatbot_compare's own rule).

A HARD STOP: EACH ANSWER'S LENGTH IS CAPPED (the owner's decision, CLAUDE.md,
2026-09-28: "Atlas also asks each service to cap how long an answer can be,
so one long answer cannot carry a month past the limit. Each service names
that setting differently, so each one's own documentation is checked before
it is used.")
  * Every request to a service whose field is confirmed carries a cap on
    the answer's length (Preset.cap_field). The cap is the SMALLER of
    MOST_REPLY_TOKENS (8,000 word-pieces, a sensible most for one message)
    and what is left of the month's limit, less the worst case of what the
    message sends, turned into answer word-pieces at that model's price
    (reply_cap). So the service itself will not write - and bill - an answer
    past the limit, as far as its own counting goes. When what is left
    cannot pay for even LEAST_REPLY_TOKENS (256), the message is refused
    with the same plain words as before.
  * An answer cut short by the cap (finish_reason "length") is kept and
    shown with CUT_OFF under it in both apps (the transcript's `cut_off`).
  * Where each field was confirmed (2026-09-28; every provider's
    documentation site was blocked from the container this was written in,
    so each was read in the provider's OWN code on GitHub):
      openai_api      max_completion_tokens  openai/openai-python, types/chat/
                      completion_create_params.py: "An upper bound for the
                      number of tokens that can be generated for a completion,
                      including visible output tokens and reasoning tokens"
                      (max_tokens there: "deprecated in favor of
                      max_completion_tokens", "not compatible with o-series")
      groq_api        max_completion_tokens  groq/groq-python, the same file
                      name (max_tokens: "Deprecated in favor of
                      max_completion_tokens")
      mistral_api     max_tokens             mistralai/client-python, client/
                      models/chatcompletionrequest.py: "The maximum number of
                      tokens to generate in the completion"
      openrouter_api  max_completion_tokens  OpenRouterTeam/typescript-sdk,
                      models/chatrequest.ts: "Maximum tokens in completion"
                      (max_tokens: "deprecated, use max_completion_tokens")
      xai_api         max_tokens             xAI's own code, not its API
                      reference: xai-org/grok-build sends `max_tokens` in its
                      Chat Completions request to <base>/chat/completions, base
                      https://api.x.ai/v1; xai-org/xai-sdk-python's chat.py
                      names the same (gRPC)
      deepseek_api    max_tokens             DeepSeek's own API reference, "Create Chat
                      Completion" (api-docs.deepseek.com/api/
                      create-chat-completion, checked 2026-10-06):
                      "max_tokens ... The maximum number of tokens
                      that can be generated in the chat completion.
                      The total length of input tokens and generated
                      tokens is limited by the model's context length.
                      The value must be between 1 and 384K (393216)."
                      Hidden reasoning: kept "not_stated" on purpose.
                      DeepSeek's thinking mode is ON BY DEFAULT ("The
                      default effort is high") and its docs do not say in
                      so many words whether what it thinks is billed
                      inside that cap, so the check keeps REASONING_ROOM
                      on top of it - the same cautious reading the other
                      "not_stated" services get, and never an
                      under-estimate.
  * Hidden reasoning ("thinking"): OpenAI's own words put reasoning INSIDE
    max_completion_tokens, so for openai_api the cap bounds the whole bill
    (Preset.reasoning "inside"). For every other service its own code does
    not say whether the cap also covers hidden reasoning ("not_stated"), so
    the check keeps REASONING_ROOM word-pieces of room for it on top of the
    cap: the cap bounds the visible answer, and the room is a guess for the
    rest.
  * A service with no confirmed field keeps the old worst-case check only:
    everything resent plus MOST_REPLY_TOKENS of answer plus REASONING_ROOM
    must fit in what is left. (Since 2026-10-06 no *shipped* preset is in
    that state: DeepSeek's field was confirmed from its API reference, so
    all six now send a cap.)
  * Honest limits: it is still an ESTIMATE. A price may be wrong until the
    owner corrects it, and prices change - DeepSeek's own page says so and
    recommends checking it regularly; for every "not_stated" service hidden
    reasoning longer than REASONING_ROOM can carry a month a little over the
    limit.

ERRORS, IN PLAIN WORDS (raised from read_reply as ApiUnavailable, whose
`owner_words` jarvis_chatbot.run() shows): the key refused (401/403), no
credit (402), an unknown model (404), too many requests (429), a problem on
the service's side (5xx), no answer in time, no connection, a redirect.
NEVER A RETRY STORM: a 429 is retried AT MOST ONCE, and only when its
Retry-After is at most RETRY_CAP seconds (else it ends at once, saying how
long the service asked to wait). Nothing else is ever retried.

    python3 test_chatbot_api.py

Standard library only. No I/O at import.
"""
from __future__ import annotations

import hashlib
import io
import json
import math
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable, Optional

import jarvis_chatbot as CB

KIND = "api"


@dataclass(frozen=True)
class Preset:
    id: str            # the chatbot id: "<short>_api"
    short: str         # what the owner types: py -3 jarvis_chatbot_api.py key <short>
    name: str          # the card's and the apps' name
    company: str       # whose account the key belongs to
    base_url: str      # <base>/chat/completions
    model: str         # the default model; [chatbot] <id>_model changes it
    key_where: str     # where the owner makes a key
    verified: str      # where the base URL was checked, or "unverified"
    note: str = ""     # anything the card must say about this one
    #: Where the owner checks the price (UNVERIFIED addresses, from memory).
    price_page: str = ""
    #: The request field that caps how long an answer can be, as this
    #: service's own code names it; "" when it could not be confirmed - then
    #: no cap is sent and the worst-case check is the only guard.
    cap_field: str = ""
    #: Where cap_field was confirmed, or why it is unverified.
    cap_source: str = ""
    #: Whether hidden reasoning counts inside the cap: "inside" (the
    #: service's own words say so) or "not_stated".
    reasoning: str = "not_stated"
    #: Whether THIS PC MEASURED the service's hidden reasoning to be billed
    #: inside `max_tokens` (2026-11-03). Not the service's own words - a fact
    #: from this project's field tests - so it is its own field and cannot
    #: change how `reasoning_room()` prices a request. DeepSeek is the one
    #: service measured: 2026-10-14 and again 2026-11-03, `max_tokens: 2048`
    #: returned `reasoning_tokens: 2048` and `content: ""`. The relay therefore
    #: sends the lane's cap PLUS REASONING_ROOM to that service, which is
    #: exactly the worst case `reply_cap()` already priced for it.
    thinking_inside: bool = False
    #: What the company's OWN published terms say happens to what you send
    #: (2026-12-12): stored where, used for training or not, and how to opt
    #: out - in plain words, with the date it was read. "" when this project
    #: has not read them, so nothing is claimed that was not checked.
    privacy: str = ""
    #: True when every request asks the service to use ONLY providers that
    #: keep nothing (OpenRouter's per-request `provider.zdr`). It can only
    #: narrow where a message goes, never widen it.
    zero_retention: bool = False
    #: How the service is spoken to. "chat" is the Chat Completions shape every
    #: service above shares (<base>/chat/completions, `Authorization: Bearer`).
    #: "messages" is Anthropic's own Messages API (<base>/messages, its own
    #: `x-api-key` and `anthropic-version` headers, `system` outside the
    #: messages, `content` as a list of blocks), spoken to directly and never
    #: through a compatibility shim (2026-12-26, the owner's "Yes, as an
    #: option"). Only ApiChatbot speaks "messages": a cloud LANE, which relays
    #: the Chat Completions stream as it is, refuses such a service
    #: (`lane_service`), so the chat's quick cloud answers stay on this PC
    #: while it is chosen, and say so.
    protocol: str = "chat"

    @property
    def host(self) -> str:
        return (urllib.parse.urlsplit(self.base_url).hostname or "").lower()

    @property
    def port(self) -> int:
        return _port_of(self.base_url)


PRESETS: dict = {p.id: p for p in (
    Preset("openai_api", "openai", "ChatGPT (OpenAI API)", "OpenAI",
           "https://api.openai.com/v1", "gpt-5-mini",
           "https://platform.openai.com/api-keys",
           "openai/openai-python _client.py",
           price_page="https://openai.com/api/pricing",
           cap_field="max_completion_tokens",
           cap_source=("openai/openai-python src/openai/types/chat/"
                       "completion_create_params.py (checked 2026-09-28)"),
           reasoning="inside"),
    Preset("deepseek_api", "deepseek", "DeepSeek (API)", "DeepSeek",
           "https://api.deepseek.com", "deepseek-flash",
           "https://platform.deepseek.com/api_keys",
           "api-docs.deepseek.com/quick_start/pricing (checked 2026-10-06)",
           note=("DeepSeek's own price page names its current models deepseek-flash and "
                 "deepseek-v4-pro, and says the legacy names deepseek-v4-flash and "
                 "deepseek-v4-flash-vision-exp are still accepted - but it no longer names "
                 "deepseek-chat, which this preset used to default to. The default was "
                 "changed to deepseek-flash on 2026-10-06 for that reason. Thinking mode is "
                 "on by default, so an answer can be slower and cost more than its words "
                 "alone suggest."),
           price_page="https://api-docs.deepseek.com/quick_start/pricing",
           cap_field="max_tokens",
           cap_source=("DeepSeek's own API reference, \"Create Chat Completion\" "
                       "(api-docs.deepseek.com/api/create-chat-completion, checked "
                       "2026-10-06): max_tokens, 1 to 384K"),
           #: Measured on this PC, twice: thinking is on by default and is
           #: billed INSIDE max_tokens (docs/FIELD-TEST-CLOUD-ESCALATION-2026-10-14.md
           #: and the 2026-11-03 re-test). See the field's own comment.
           thinking_inside=True,
           privacy=("DeepSeek's privacy policy (read 2026-12-12) says it stores what you send "
                    "in China, may use it to train its models, and keeps it while you have an "
                    "account. You can ask it to stop training on your data by email.")),
    Preset("mistral_api", "mistral", "Mistral (API)", "Mistral AI",
           "https://api.mistral.ai/v1", "mistral-small-latest",
           "https://console.mistral.ai/api-keys",
           "mistralai/client-python README and chat.py",
           price_page="https://mistral.ai/pricing",
           cap_field="max_tokens",
           cap_source=("mistralai/client-python src/mistralai/client/models/"
                       "chatcompletionrequest.py (checked 2026-09-28)"),
           privacy=("Mistral's help pages (read 2026-12-12) say your account's admin panel has a "
                    "switch that stops what you send through the API being used to train its "
                    "models. Atlas cannot set it for you.")),
    Preset("xai_api", "xai", "Grok (xAI API)", "xAI",
           "https://api.x.ai/v1", "grok-4.6",
           "https://console.x.ai",
           ("host from xai-org/xai-sdk-python; the /v1/chat/completions path from xAI's own "
            "client xai-org/grok-build, not its API reference"),
           price_page="https://docs.x.ai/docs/models",
           cap_field="max_tokens",
           cap_source=("xAI's own client code, xai-org/grok-build (xai-grok-sampling-types "
                       "types.rs and xai-grok-sampler client.rs), not xAI's API reference, "
                       "which could not be opened (checked 2026-09-28)")),
    Preset("openrouter_api", "openrouter", "OpenRouter (API)", "OpenRouter",
           "https://openrouter.ai/api/v1", "openai/gpt-5-mini",
           "https://openrouter.ai/keys",
           "OpenRouterTeam/typescript-sdk lib/config.ts",
           note=("OpenRouter passes each message on to the company that runs the model "
                 "you chose (for the default, OpenAI), under that company's terms too."),
           price_page="https://openrouter.ai/models",
           cap_field="max_completion_tokens",
           cap_source=("OpenRouterTeam/typescript-sdk src/models/chatrequest.ts "
                       "(checked 2026-09-28)"),
           privacy=("Atlas asks OpenRouter to use only providers that keep nothing (its "
                    "zero-data-retention setting, read 2026-12-12), so some models may not be "
                    "available through it."),
           zero_retention=True),
    Preset("groq_api", "groq", "Groq (API)", "Groq",
           "https://api.groq.com/openai/v1", "openai/gpt-oss-20b",
           "https://console.groq.com/keys",
           "groq/groq-python _client.py and completions.py",
           price_page="https://groq.com/pricing",
           cap_field="max_completion_tokens",
           cap_source=("groq/groq-python src/groq/types/chat/completion_create_params.py "
                       "(checked 2026-09-28)")),
    # Claude's own API (2026-12-26, the owner's "Yes, as an option": cloud help
    # may go straight to Claude's API, off until he adds his own key, with the
    # same card and privacy checks, paid to Anthropic for what he uses). The
    # address, headers and body are Anthropic's own Messages API docs (raw
    # HTTP, platform.claude.com/docs, read 2026-12-26); the price is its
    # pricing page (read 2026-12-26): Claude Opus 5.6, $4 in / $20 out per 1M.
    Preset("anthropic_api", "claude", "Claude (Anthropic API)", "Anthropic",
           "https://api.anthropic.com/v1", "claude-opus-5-6",
           "https://platform.claude.com/keys/api-keys",
           ("platform.claude.com/docs Messages API, raw HTTP: POST /v1/messages "
            "(checked 2026-12-26)"),
           note=("Claude's API answers cloud help, second opinions and chatbot "
                 "conversations. While it is the chosen service, the chat's quick cloud "
                 "answers stay on this PC: they need one of the other services."),
           price_page="https://platform.claude.com/docs/en/about-claude/pricing",
           cap_field="max_tokens",
           cap_source=("platform.claude.com/docs \"Extended thinking\" (checked 2026-12-26): "
                       "\"only max_tokens is a hard limit\" - thinking counts inside it"),
           reasoning="inside",
           privacy=("Anthropic's privacy pages (read 2026-12-26) say what you send through "
                    "its API is not used to train its models unless you send it feedback or "
                    "choose to allow it, and is deleted within 30 days."),
           protocol="messages"),
    Preset("gemini_api", "gemini", "Gemini (Google API)", "Google",
           "https://generativelanguage.googleapis.com/v1beta/openai", "gemini-3.8-flash",
           "https://aistudio.google.com/apikey",
           "ai.google.dev/gemini-api/docs/openai (checked 2026-12-26): base URL "
           "generativelanguage.googleapis.com/v1beta/openai/, /chat/completions, Bearer",
           price_page="https://ai.google.dev/gemini-api/docs/pricing",
           cap_field="max_tokens",
           cap_source=("discuss.ai.google.dev, a forum answer on the OpenAI-compatible "
                       "address (read 2026-12-26): max_tokens caps thinking plus the answer; "
                       "Google's own page names no field, so room for thinking is kept"),
           privacy=("Google's price page (read 2026-12-26) says what you send on the FREE "
                    "tier is used to improve Google's products; on the paid tier it is "
                    "not.")),
    Preset("poe_api", "poe", "Poe (API)", "Poe",
           "https://api.poe.com/v1", "Claude-Sonnet-4.6",
           "https://poe.com/api/keys",
           "creator.poe.com/docs/api (checked 2026-12-26): base URL https://api.poe.com/v1, "
           "Bearer",
           note=("Poe passes each message to the company that runs the bot you picked, under "
                 "that company's terms too. Poe charges in points, not dollars, so the money "
                 "limit is only as good as the price you set for the bot."),
           price_page="https://poe.com/api/keys",
           cap_field="max_completion_tokens",
           cap_source=("creator.poe.com/docs/external-applications/openai-compatible-api "
                       "(checked 2026-12-26): max_completion_tokens \"Fully supported\"")),
)}

#: ONE more service at an address the owner names himself (2026-12-26), for any
#: company that speaks the same Chat Completions shape. Three lines under
#: [chatbot] in jarvis-framework.toml, read once when Atlas starts.
CUSTOM_ID = "custom_api"
CUSTOM_URL_KEY = "custom_api_url"
CUSTOM_NAME_KEY = "custom_api_name"


def custom_preset(cfg: dict) -> Optional[Preset]:
    """The preset for the owner's own address, or None when there is none or it
    is not a plain https address. No route sets this: it is the PC's file only."""
    url = str((cfg or {}).get(CUSTOM_URL_KEY) or "").strip().rstrip("/")
    if not url:
        return None
    try:
        parts = urllib.parse.urlsplit(url)
        host = (parts.hostname or "").lower()
        parts.port                       # raises on a port that is not a number
    except ValueError:
        return None
    if parts.scheme != "https" or not host or parts.username or parts.password \
            or parts.query or parts.fragment:
        return None
    if any(host == p.host for p in PRESETS.values()):
        return None             # a known service: use its own entry
    name = " ".join(str(cfg.get(CUSTOM_NAME_KEY) or "").split())[:40] or host
    # The HOST is part of the name the key is kept under (company), so a key
    # saved for one address is never sent to another.
    return Preset(CUSTOM_ID, "custom", f"{name} (your own address)", f"Custom {host}",
                  url, "", f"the site that runs {host}",
                  "typed by the owner; not checked by Atlas",
                  note=(f"{host} is an address you added yourself; Atlas has not checked who "
                        "runs it or what its terms say."))

#: The Messages API version every "messages" request names (Anthropic's own
#: raw HTTP examples, read 2026-12-26). On it, `temperature`, `top_p` and
#: `top_k` are refused, so none is ever sent.
ANTHROPIC_VERSION = "2026-10-21"

def _add_custom() -> None:
    try:
        found = custom_preset(CB._cfg())
    except Exception:
        return
    if found is not None:
        PRESETS[CUSTOM_ID] = found


_add_custom()

BY_SHORT = {p.short: p.id for p in PRESETS.values()}

#: The Credential Manager entry each key is kept under - one per service,
#: named like jarvis_search.KEY_TARGETS ("Jarvis Backend/<name> key").
KEY_TARGETS = {pid: f"Jarvis Backend/{PRESETS[pid].company} API key" for pid in PRESETS}

#: The line under [chatbot] in jarvis-framework.toml that changes a model.
def MODEL_KEY(pid: str) -> str:
    return f"{pid}_model"


KEY_LINE = "py -3 jarvis_chatbot_api.py key {short}"
KEY_ENTRY = ("Keys are added on the PC only, like the web-search keys: the phone never "
             "sends one, because sending a key to the PC would send it somewhere other "
             "than its own service.")

#: One request's longest wait. Two of them plus the longest 429 wait stay
#: inside the driver's own reply timeout (jarvis_chatbot.REPLY_TIMEOUT).
HTTP_TIMEOUT = 75.0
#: A 429 is retried once, and only when it asks for at most this many seconds.
RETRY_CAP = 20.0
#: A 429 with no Retry-After waits this long before its one retry.
RETRY_DEFAULT = 5.0
#: The most bytes read from one answer.
MAX_BODY = 2_000_000
#: The most earlier messages kept and resent (the driver's own caps keep
#: a conversation far below this; it is a backstop).
MAX_HISTORY = 60

_MODEL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,99}$")
_KEY_RE = re.compile(r"^[\x21-\x7e]{8,300}$")

#: Tests only: allow plain http:// to 127.0.0.1 (a fake provider on this
#: PC). Always False on the owner's PC - every preset is https.
_TEST_LOOPBACK_OK = False


class ApiUnavailable(RuntimeError):
    """The conversation cannot go on. `owner_words` is the plain-words reason;
    jarvis_chatbot.run() shows it. Never holds the key or the provider's
    own error text."""

    def __init__(self, owner_words: str, code: str = ""):
        super().__init__(owner_words)
        self.owner_words = owner_words
        self.code = code


# ============================================================================
#   The keys - Windows Credential Manager, through jarvis_token_store
# ============================================================================

def _store(pid: str):
    """The store for one key, or a StoreError instance when there is none."""
    import jarvis_token_store as T
    return T.default_store(KEY_TARGETS[pid])


def key_problem(value) -> str:
    """"" for something that can be a key, else why not. Never quotes it."""
    if not isinstance(value, str):
        return "the key must be text"
    v = value.strip()
    if not v:
        return "the key is empty"
    if not _KEY_RE.match(v):
        return ("the key must be 8 to 300 plain characters with no spaces - check that the "
                "whole key was copied, and nothing else")
    return ""


def _read_key(pid: str) -> Optional[str]:
    """The saved key, "" when none is saved, None when the store cannot be
    asked. Never logged, never returned to an app."""
    st = _store(pid)
    if isinstance(st, Exception):
        return None
    try:
        value = (st.read() or "").strip()
    except Exception:
        return None
    return "" if key_problem(value) else value


def key_saved(pid: str) -> Optional[bool]:
    """True / False, or None when Credential Manager cannot be asked."""
    if pid not in PRESETS:
        return None
    got = _read_key(pid)
    return None if got is None else bool(got)


def save_key(pid: str, value: str) -> dict:
    """Save a key in Credential Manager. For the owner's own command line;
    there is NO route for it."""
    if pid not in PRESETS:
        return {"ok": False, "error": "there is no such chatbot"}
    why = key_problem(value)
    if why:
        return {"ok": False, "error": why}
    st = _store(pid)
    if isinstance(st, Exception):
        return {"ok": False, "error": "Windows Credential Manager cannot be opened here"}
    try:
        st.write(value.strip())
        back = (st.read() or "").strip()
    except Exception as exc:
        # The exception's name only: some carry the value they were given.
        return {"ok": False, "error": f"Credential Manager refused ({type(exc).__name__})"}
    if back != value.strip():
        return {"ok": False, "error": "the key read back from Credential Manager did not match"}
    return {"ok": True, "said": f"Saved your {PRESETS[pid].company} key in Windows Credential "
                                f"Manager, as \"{KEY_TARGETS[pid]}\". It is sent only to "
                                f"{PRESETS[pid].host}."}


def forget_key(pid: str) -> dict:
    if pid not in PRESETS:
        return {"ok": False, "error": "there is no such chatbot"}
    st = _store(pid)
    if isinstance(st, Exception):
        return {"ok": False, "error": "Windows Credential Manager cannot be opened here"}
    try:
        st.delete()
    except Exception as exc:
        return {"ok": False, "error": f"Credential Manager refused ({type(exc).__name__})"}
    return {"ok": True, "said": f"Removed your {PRESETS[pid].company} key from this PC."}


# ============================================================================
#   The model, read once
# ============================================================================

_MODELS: dict = {}
_MODELS_LOCK = threading.Lock()


def model_for(pid: str) -> tuple:
    """(model, problem). The [chatbot] <id>_model line when there is one,
    else the preset's default. Read ONCE per process, so the card and the
    conversation it approved always name the same model: a change takes
    effect when Atlas restarts."""
    with _MODELS_LOCK:
        if pid not in _MODELS:
            raw = CB._cfg().get(MODEL_KEY(pid))
            if raw is None:
                _MODELS[pid] = (PRESETS[pid].model, "")
            elif not isinstance(raw, str) or not _MODEL_RE.match(raw.strip()):
                _MODELS[pid] = ("", f"the {MODEL_KEY(pid)} line under [chatbot] in "
                                    f"jarvis-framework.toml is not a model name")
            else:
                _MODELS[pid] = (raw.strip(), "")
            _register(pid)
        return _MODELS[pid]


def _reset_models_for_tests() -> None:
    with _MODELS_LOCK:
        _MODELS.clear()
    for pid in PRESETS:
        _register(pid)


# ============================================================================
#   Pinning: the one host a preset's key may go to
# ============================================================================

_LOOPBACK = ("127.0.0.1", "localhost", "::1")


def _port_of(url: str) -> int:
    parts = urllib.parse.urlsplit(str(url or ""))
    return parts.port or (443 if parts.scheme == "https" else 80)


def endpoint_problem(url: str, preset: Preset) -> str:
    """"" when `url` is this preset's own https endpoint, else why not."""
    try:
        parts = urllib.parse.urlsplit(str(url or ""))
        host = (parts.hostname or "").lower()
    except ValueError:
        return "the address is not a web address"
    try:
        port = _port_of(url)
    except ValueError:
        return "the address has a bad port"
    if host != preset.host or port != preset.port:
        return f"the address is not {preset.host}"
    if parts.username or parts.password:
        return "the address carries a user name"
    if parts.scheme == "https":
        return ""
    if parts.scheme == "http" and _TEST_LOOPBACK_OK and host in _LOOPBACK:
        return ""
    return "the address is not https"


def request_url(preset: Preset) -> str:
    """The one address a preset's chat request goes to.

    ONE PLACE, so the egress gate is asked about the same URL the socket will
    open: the chatbot conversation and the quiz's cloud send both build their
    request through this (2026-11-16).
    """
    base = str(preset.base_url).rstrip("/")
    if preset.protocol == "messages":
        return base + "/messages"
    return base + "/chat/completions"


class _RefuseRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect is refused, never followed: urllib copies every header -
    the key included - onto the redirect target, cross-host too."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise _Redirected(code)


class _Redirected(Exception):
    def __init__(self, code):
        super().__init__(f"redirect {code}")
        self.code = code


def _opener(url: str):
    import jarvis_local_http as LH
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    if host in _LOOPBACK:
        return LH.opener(_RefuseRedirect)            # this PC: never through a proxy
    return LH.opener_for(url, _RefuseRedirect)       # https: a proxy sees only scrambled bytes


#: Tests may replace this: (Request, timeout) -> (status, headers, body).
_HTTP = None


def _http(req: urllib.request.Request, timeout: float) -> tuple:
    if _HTTP is not None:
        return _HTTP(req, timeout)
    try:
        with _opener(req.full_url).open(req, timeout=timeout) as r:
            body = r.read(MAX_BODY + 1)
            return r.status, dict(r.headers.items()), body
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read(4096) if exc.fp is not None else b""
        except Exception:
            body = b""
        return exc.code, dict(exc.headers.items()) if exc.headers else {}, body


def _retry_after(headers: dict) -> Optional[float]:
    for k, v in (headers or {}).items():
        if str(k).lower() == "retry-after":
            try:
                return max(0.0, float(str(v).strip()))
            except ValueError:
                return None           # an HTTP date: not worth parsing to wait on
    return None


# ============================================================================
#   The money limit: a monthly amount per service, an estimate
# ============================================================================

#: The day the default prices below were written. NOT checked against any
#: price page (none could be reached from where this was written) - EXCEPT
#: DeepSeek's two, which the owner read off DeepSeek's own page on
#: DEEPSEEK_PRICES_READ and which say so in their own comment.
PRICES_WRITTEN = "2026-09-28"

#: The day DeepSeek's two prices below were read off DeepSeek's own price
#: page. Prices change; that page says so itself and asks to be checked
#: regularly, so this date is part of the number.
DEEPSEEK_PRICES_READ = "2026-10-06"

#: (service id, model) -> (dollars per million word-pieces IN, per million
#: OUT). EVERY ONE EXCEPT DeepSeek's is UNVERIFIED: written from memory on
#: PRICES_WRITTEN, with no price page reachable. Check each against the
#: company's price page (Preset.price_page) and correct it on the PC:
#:     py -3 jarvis_chatbot_api.py price openai <in> <out>
#: A model this list does not know has NO price: it cannot be used until
#: the owner sets one (without a price there is no way to keep to a limit).
#:
#: DEEPSEEK'S TWO ARE PRICED AT THE WORST CASE, ON PURPOSE (2026-10-06).
#: DeepSeek's "Models & Pricing" page (api-docs.deepseek.com/quick_start/
#: pricing/, read DEEPSEEK_PRICES_READ) gives, per 1M tokens:
#:     deepseek-flash    cache-miss in $0.30 peak / $0.15 off-peak,
#:                       out $1.20 peak / $0.60 off-peak
#:     deepseek-v4-pro   cache-miss in $1.32 peak / $0.66 off-peak,
#:                       out $3.96 peak / $1.98 off-peak
#:     cache HIT input is far cheaper ($0.006 peak for flash)
#:     peak = 01:00-04:00 and 06:00-10:00 UTC, Monday to Friday,
#:     excluding Chinese public holidays; everything else (weekends and
#:     those holidays in full) is off-peak, and off-peak is EXACTLY HALF.
#: These are the PEAK, CACHE-MISS numbers - the most a token can cost.
#: That direction is deliberate: a price that is too LOW is the unsafe one
#: for a spending limit, because the month runs past the cap before Atlas
#: stops. A worst-case price stops it early instead. So the real bill is
#: usually LESS than Atlas counts, by up to about half off-peak - and this
#: line said exactly that before 2026-10-06, when it held $0.28/$0.42,
#: which UNDER-estimated output ($0.42 against a real $0.60-$1.20).
#: "Exact" is not achievable: the page states plainly that prices may change.
DEFAULT_PRICES = {
    ("openai_api", "gpt-5-mini"): (0.25, 2.00),             # UNVERIFIED
    # DeepSeek, worst case (peak, cache MISS). Read 2026-10-06:
    # https://api-docs.deepseek.com/quick_start/pricing/ - off-peak is half.
    ("deepseek_api", "deepseek-flash"): (0.30, 1.20),
    ("deepseek_api", "deepseek-v4-pro"): (1.32, 3.96),
    # The legacy name DeepSeek's page does not list any more. Kept priced
    # because a jarvis-framework.toml model line may still name it: the page
    # says requests for the retired models are served by DeepSeek-V4.1-Flash
    # and billed at the Flash price, so that is what it is priced at. A
    # NEW name nobody here knows has no price at all, on purpose.
    ("deepseek_api", "deepseek-chat"): (0.30, 1.20),
    ("mistral_api", "mistral-small-latest"): (0.10, 0.30),  # UNVERIFIED
    # No price is remembered for this model name at all: Grok 4's (the
    # highest here) is used as a cautious guess. UNVERIFIED.
    ("xai_api", "grok-4.6"): (3.00, 15.00),
    ("openrouter_api", "openai/gpt-5-mini"): (0.25, 2.00),  # UNVERIFIED
    ("groq_api", "openai/gpt-oss-20b"): (0.10, 0.50),       # UNVERIFIED
    # Anthropic's pricing page, read 2026-12-26 (platform.claude.com/docs/en/
    # about-claude/pricing): base input and output, per 1M tokens. Hidden
    # thinking is billed as output, inside max_tokens.
    ("anthropic_api", "claude-opus-5-6"): (4.00, 20.00),
    ("anthropic_api", "claude-sonnet-5-6"): (2.00, 10.00),
    ("anthropic_api", "claude-haiku-5-5"): (0.10, 0.50),
    # Google's price page, read 2026-12-26: paid tier, per 1M tokens, the price
    # that starts 2027-01-01 (half that until then), so the month stops early.
    ("gemini_api", "gemini-3.8-flash"): (1.50, 7.50),
    # Poe charges in points: no dollar price is guessed; the owner sets one.
}

#: The most one answer may be, in word-pieces: the cap sent with every
#: message (smaller when less of the month is left - reply_cap), and the
#: worst case assumed for a service whose cap field is unverified.
MOST_REPLY_TOKENS = 8000
#: The old name, kept for anything that still reads it.
WORST_REPLY_TOKENS = MOST_REPLY_TOKENS
#: Below this, an answer is too short to be worth asking for: the message is
#: refused instead (the month's limit is as good as reached).
LEAST_REPLY_TOKENS = 256
#: Room kept for hidden reasoning where the service does not say its cap
#: covers it (Preset.reasoning "not_stated"), and for DeepSeek (no cap). A
#: guess: a longer hidden reasoning can still carry a month a little over.
REASONING_ROOM = 8000
#: For the worst case of what is sent: fewer characters per word-piece than
#: the usual four, so the guess errs high; plus a few per message.
WORST_CHARS_PER_TOKEN = 3
WORST_TOKENS_PER_MESSAGE = 20
#: For an answer that came back with no `usage`: the usual four characters
#: per word-piece.
CHARS_PER_TOKEN = 4
#: The most a limit, or a price, may be set to.
MOST_LIMIT = 10_000.0
MOST_PRICE = 1_000.0
#: How many months of spending the file keeps.
KEEP_MONTHS = 13
MONEY_FILE = "api-money.json"

LIMIT_LINE = "py -3 jarvis_chatbot_api.py limit {short} {amount}"
PRICE_LINE = "py -3 jarvis_chatbot_api.py price {short} <in> <out>"

#: Tests may replace this (the month is this PC's local time).
_now = time.time
_MONEY_LOCK = threading.RLock()

MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December")

#: The sentence both apps and both cards show (jarvis_chatbot_routes.WORDS
#: "money_left" is this, word for word).
MONEY_LEFT = ("About {left} of {limit} left this month for {company} (prices are estimates "
              "you can correct on the PC).")
#: Added on the card when what is left may not cover one more message.
MONEY_THIN = (" That may not be enough for one more message; if so, Atlas stops before "
              "sending it.")
#: Shown under an answer the cap cut short (jarvis_chatbot_routes.WORDS
#: "cut_off" is this, word for word; both apps show it).
CUT_OFF = ("Atlas asked for a short answer so it stays within your limit; the rest was "
           "cut off.")
#: An answer the cap cut short before any of it was written (a "thinking"
#: model can spend the whole cap on hidden reasoning).
CUT_OFF_EMPTY = ("{name} used up the answer length Atlas asked for, to stay within your "
                 "money limit, before writing any answer. Nothing more was sent.")

# ============================================================================
#   A reply whose only text is the model's working-out
# ============================================================================
#
# MEASURED ON THE OWNER'S PC, 2026-10-14, on four escalated turns driven
# through the live `/api/chat` (docs/FIELD-TEST-CLOUD-ESCALATION-2026-10-14.md):
# DeepSeek's thinking mode is ON BY DEFAULT, `max_tokens` defaults to 2048, and
# DeepSeek bills the hidden reasoning INSIDE that cap. Every one of the four
# came back `finish_reason: "length"`, `content: ""`, and 2048 of 2048
# completion tokens spent on `reasoning_tokens` - so pressing "Try the cloud
# model" on the hardest question the router will ever offer bought a blank
# screen, $0.0099 for the four. The field was never read anywhere: on that
# day's `main`, `git grep -n reasoning_content` matched nothing at all, so the
# working-out was thrown away and the empty `content` was everything the apps,
# and this file, ever saw.
#
# THE OWNER'S DECISION (2026-10-14): when the visible answer is empty and the
# reply carries the model's reasoning, SHOW THE REASONING - rather than turn
# his thinking off or change what he is billed for. So this is a FALLBACK and
# never a replacement: a reply with any visible text is untouched, byte for
# byte, and the only replies this can ever change are the ones that would
# otherwise be a blank card. Nothing about the request changes with it - not
# the cap, not `reasoning_effort`, not the money - and the tokens recorded are
# the service's own `usage` figures exactly as they were.
#
# WHY IT IS MARKED, AND WHY IN THE TEXT. A reasoning-only reply is NOT an
# answer and the owner must not read one as the other, so the working-out is
# shown under one line that says what it is. A flag in the reply's headers was
# the other candidate and was turned down: on a STREAMED reply the headers are
# on the wire before the first byte of the body, so the flag could not be
# known at the moment it would have to be written, and a flag that is there
# only sometimes is worse than one honest line. A line of text reaches every
# client - the HUD page, the desktop's main window, the phone - with no change
# to any of them.
REASONING_NOT_ANSWER = ("The cloud model ran out of room before it wrote an answer. "
                        "Here is its working-out instead:")
#: Said when there is neither an answer nor any working-out to show, so a turn
#: that produced nothing is never left as an empty card.
NO_ANSWER_AT_ALL = "The cloud model did not send an answer this time."

# ============================================================================
#   A cloud answer nobody asked for (2026-10-27)
# ============================================================================
#
# THE PROBLEM THIS SOLVES, and it is the one above with the owner removed from
# it. The fallback above is the owner's decision of 2026-10-14 and it is right
# for the turn it was decided about: he pressed "Try the cloud model" on a hard
# question, so showing him the working-out with a line saying what it is beats
# a blank card. From 2026-10-27 the PC can escalate WITH NO CLICK AT ALL - the
# standing switch in the Presets menu, or "send this to the cloud" typed in the
# message - and the measured behaviour of that same service on that same kind
# of question is `finish_reason: "length"` with an empty `content` (four of
# four, docs/FIELD-TEST-CLOUD-ESCALATION-2026-10-14.md). Showing an
# unrequested turn a page of the model's private working-out, under a sentence
# about running out of room, reads as a broken answer to a question the owner
# never asked to send anywhere.
#
# SO AN AUTOMATIC TURN IS DIFFERENT. When the reply has no usable answer:
#   * the working-out is NOT shown as the answer;
#   * the PC answers it instead - `fallback()`, the caller's own local turn,
#     because that is what "answer it here" means in this program;
#   * one line says both, so the owner is never shown a local answer dressed as
#     a cloud one, and never a blank card either.
# If the local turn fails too, the line says the cloud did not answer and
# nothing is invented. A turn the owner CLICKED for is untouched, byte for
# byte, exactly as 2026-10-14 decided.
CLOUD_ANSWERED_HERE = ("The cloud did not answer this one, so this PC answered it "
                       "instead:")
#: 2026-11-03, the owner's decision on the blank cloud answer. The measured
#: failure (2026-10-14, reproduced 2026-11-03) is `finish_reason: "length"` with
#: `content: ""` and every token of the cap spent on `reasoning_tokens`. The
#: decision replaces the 2026-10-14 "show the working-out" rule: a reply with no
#: usable answer is answered on THIS PC under this one line, and the model's
#: private working-out is never shown - on a clicked turn or an automatic one.
CLOUD_USED_BUDGET = ("The cloud model used its whole answer budget thinking and sent "
                     "nothing back; here is the local answer:")
NO_CLOUD_ANSWER_HERE = ("The cloud did not answer this one, and this PC could not answer "
                        "it either. Nothing was shown, because the cloud sent only its "
                        "working-out and that is not an answer.")


class MoneyFileError(RuntimeError):
    """The money file is there but cannot be read: nothing is used until
    it is fixed (failing closed - an unreadable file must not read as
    "nothing spent")."""


def money_path() -> Path:
    """<Atlas's settings folder>/chatbot/api-money.json - numbers only."""
    try:
        import jarvis_framework as fw
        base = Path(fw.CONFIG_DIR)
    except Exception:
        env = os.environ.get("OPENJARVIS_CONFIG_DIR") or os.environ.get("JARVIS_CONFIG_DIR")
        base = Path(os.path.expanduser(env)) if env else (
            Path(os.path.expanduser("~")) / ".openjarvis")
    return base / "chatbot" / MONEY_FILE


def _refuse_live_write(path) -> None:
    """Refuse a spending-file write while this process is a suite or a probe.

    The live folder and the plain refusal sentence are `jarvis_framework`'s ONE
    guard (2026-11-18, the review's ruling): a lane probing the product briefly
    wrote the owner's live config - it lowered his monthly money cap to $5 and
    turned the escalation switch off, then restored both - so the card showed
    "$5.00 of $5.00" while the money file said $10.00. Imported lazily, the same
    way money_path() above resolves the folder, because this module must import
    with no framework module at all. A suite that fakes `jarvis_framework`
    (a stand-in module carrying only what its own code reads) has no guard in
    it, and is left as it was: there is no real live folder for it to name.
    """
    try:
        import jarvis_framework as fw
    except Exception:
        return
    guard = getattr(fw, "refuse_live_config_write", None)
    if guard is not None:
        guard(path)


def _empty() -> dict:
    return {"version": 1, "limits": {}, "prices": {}, "months": {}}


def _load() -> dict:
    p = money_path()
    try:
        raw = p.read_text(encoding="utf-8")
    except FileNotFoundError:
        return _empty()
    except OSError as exc:
        raise MoneyFileError(f"it could not be opened ({type(exc).__name__})") from None
    try:
        got = json.loads(raw)
    except ValueError:
        raise MoneyFileError("it is not readable JSON") from None
    if not isinstance(got, dict):
        raise MoneyFileError("it is not in the expected shape")
    out = _empty()
    for k in ("limits", "prices", "months"):
        v = got.get(k, {})
        if not isinstance(v, dict):
            raise MoneyFileError("it is not in the expected shape")
        out[k] = v
    # A MISSING "months" KEY IS AN UPGRADE; a month that is not an object is a
    # refusal (2026-11-19, the month-rollover review). `got.get("months", {})`
    # above already upgrades a file written before the key existed, and that is
    # right - nothing is lost by starting the record at this month. But the
    # month VALUES were never checked, and `spent_of`/`record_spend` then read
    # a string as a service table: measured on this tree, a ledger holding
    # {"months": {"2026-09": "oops"}} made `money_check` raise AttributeError
    # instead of refusing, which is a crash where this module's whole contract
    # is fail-closed ("an unreadable file must not read as nothing spent").
    for row in out["months"].values():
        if not isinstance(row, dict):
            raise MoneyFileError("it is not in the expected shape")
    return out


def _save(data: dict) -> None:
    p = money_path()
    _refuse_live_write(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    for old in sorted(data.get("months", {}))[:-KEEP_MONTHS]:
        data["months"].pop(old, None)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(data, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(tmp, p)


def _num(v) -> Optional[float]:
    """A finite number at or above nothing, else None."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    f = float(v)
    return f if math.isfinite(f) and f >= 0 else None


def month_key(t: Optional[float] = None) -> str:
    lt = time.localtime(_now() if t is None else t)
    return f"{lt.tm_year:04d}-{lt.tm_mon:02d}"


def next_month_words(t: Optional[float] = None) -> str:
    """"October 1": the day the month's count starts again."""
    lt = time.localtime(_now() if t is None else t)
    return f"{MONTHS[lt.tm_mon % 12]} 1"


def dollars(x) -> str:
    """"$0.03". An amount above nothing but under a cent shows as "$0.01":
    an estimate is never shown as free."""
    x = max(0.0, float(x or 0.0))
    if 0 < x < 0.01:
        x = 0.01
    return f"${x:,.2f}"


def limit_of(pid: str, data: Optional[dict] = None) -> Optional[float]:
    d = data if data is not None else _load()
    return _num((d.get("limits") or {}).get(pid))


def price_of(pid: str, model: str, data: Optional[dict] = None) -> Optional[tuple]:
    """(in, out, where): the owner's correction for this service and model
    when there is one, else the default, else None. `where` is "yours" or
    "default"."""
    d = data if data is not None else _load()
    mine = (d.get("prices") or {}).get(pid)
    got = mine.get(model) if isinstance(mine, dict) else None
    if isinstance(got, dict):
        pin, pout = _num(got.get("in")), _num(got.get("out"))
        if pin is not None and pout is not None:
            return pin, pout, "yours"
    dflt = DEFAULT_PRICES.get((pid, model))
    return (dflt[0], dflt[1], "default") if dflt else None


def spent_of(pid: str, data: Optional[dict] = None, month: Optional[str] = None) -> float:
    """This month's count for one service, in dollars (an estimate)."""
    d = data if data is not None else _load()
    row = ((d.get("months") or {}).get(month or month_key()) or {}).get(pid)
    if not isinstance(row, dict):
        return 0.0
    return _num(row.get("dollars")) or 0.0


def cost_of(pid: str, model: str, prompt_tokens: int, completion_tokens: int,
            data: Optional[dict] = None) -> Optional[float]:
    """The estimate for these counts, in dollars, or None with no price."""
    pr = price_of(pid, model, data)
    if pr is None:
        return None
    return (max(0, prompt_tokens) * pr[0] + max(0, completion_tokens) * pr[1]) / 1_000_000


def worst_tokens(chars: int, messages: int) -> int:
    """The most word-pieces `chars` characters in `messages` messages could
    be (errs high)."""
    return int(math.ceil(max(0, chars) / WORST_CHARS_PER_TOKEN)) + (
        WORST_TOKENS_PER_MESSAGE * max(1, messages))


def record_spend(pid: str, model: str, prompt_tokens: int, completion_tokens: int, *,
                 real_dollars: Optional[float] = None, guessed: bool = False) -> float:
    """Add one answer to this month's count; returns the dollars counted.
    `real_dollars`: what the service itself reported (OpenRouter), counted
    in place of the estimate. Numbers only: never the key, never a word."""
    with _MONEY_LOCK:
        data = _load()
        est = cost_of(pid, model, prompt_tokens, completion_tokens, data)
        used = real_dollars if real_dollars is not None else (est or 0.0)
        row = data["months"].setdefault(month_key(), {}).setdefault(pid, {})
        row["dollars"] = round((_num(row.get("dollars")) or 0.0) + used, 8)
        for k, v in (("prompt_tokens", prompt_tokens), ("completion_tokens", completion_tokens),
                     ("requests", 1),
                     ("reported_by_service", 1 if real_dollars is not None else 0),
                     ("guessed_from_length", 1 if guessed else 0),
                     ("unpriced", 1 if est is None and real_dollars is None else 0)):
            if v or k in ("prompt_tokens", "completion_tokens", "requests"):
                row[k] = int((_num(row.get(k)) or 0) + v)
        _save(data)
        return used


def note_answer_spend(row: dict) -> Optional[float]:
    """Write down what one answer cost, when that answer was a PAID cloud lane.

    WHY THIS EXISTS. `docs/audit-2026-10-07/E-open-pull-requests.md`, finding
    E3: the cloud-lane transport never recorded what it spent, so the monthly
    limit `money_check()` enforces could never advance. `jarvis_hud.py`'s own
    cloud send is a second transport - it resolves the service, the model and
    the key through `lane_state()` and posts to that service directly - and
    nothing on that path called `record_spend`. So the cap both apps advertise
    was checked against a total that could only ever begin at zero. (The
    chatbot-routes client is NOT affected: `ApiChatbot._count_money` has
    recorded its own answers all along.)

    WHY IT IS CALLED FROM jarvis_speed AND NOT FROM THE HUD. Every line the
    answer streams through in `jarvis_hud.py` sits inside a hunk of the patch
    stack - `chat-stream.patch` and four neighbours - so a line added there
    makes those patches unappliable. That is measured, not assumed: with the
    recording in the streaming loop, the 143-patch rehearsal failed on 29
    patches. `jarvis_speed.Meter.finish()` is the hook `jarvis_speed.py`
    already documents as existing so that file can be measured WITHOUT being
    edited; it runs once per turn, on the request thread, and it has just
    measured the answer. So the measurement is taken there and the money is
    accounted here, where the money already lives.

    `row` is `Meter.row()`'s own dictionary. `token_source` says where the
    completion count came from: "usage" or "ollama" is the SERVICE's own figure
    and is recorded as exact; "deltas" is this PC counting content pieces, and
    an answer with no prompt count is a floor rather than a full account. Both
    of those are recorded as an estimate (`guessed=True`), the same flag
    `_count_money` sets for the chatbot-routes path.

    Returns the dollars counted, or None when this was not a paid cloud lane.
    Never raises: a money record must not be the reason an answered turn
    reports an error.
    """
    try:
        state = last_lane_state()
        pid, model = state.get("pid") or "", state.get("model") or ""
        if not pid or not state.get("url"):
            return None                 # local, or a lane this PC cannot pay for
        ct, pt = row.get("tokens"), row.get("prompt_tokens")
        if ct is None and pt is None:
            return None                 # nothing was measured, so nothing to write
        exact = row.get("token_source") in ("usage", "ollama") and pt is not None
        return record_spend(pid, model, int(pt or 0), int(ct or 0), guessed=not exact)
    except Exception:
        return None


def _file_words(why: str) -> str:
    """Said in both apps too, so the folder is named, not the full path
    (which holds the Windows user name); `spent` on the PC prints the path."""
    return (f"Atlas's record of API spending (chatbot\\{MONEY_FILE} in Atlas's settings "
            f"folder) cannot be read: {why}. No API chatbot is used until it is fixed; "
            f"deleting the file forgets this month's spending and every limit")


def set_limit(pid: str, amount: Optional[float]) -> dict:
    """The owner's command line only (there is NO route): `amount` dollars a
    month, or None to remove the limit (the service then cannot be used)."""
    if pid not in PRESETS:
        return {"ok": False, "error": "there is no such chatbot"}
    if amount is not None:
        a = _num(amount)
        if a is None or a > MOST_LIMIT:
            return {"ok": False, "error": f"the limit must be a number of dollars from 0 to "
                                          f"{MOST_LIMIT:,.0f}"}
    p = PRESETS[pid]
    with _MONEY_LOCK:
        try:
            data = _load()
        except MoneyFileError as exc:
            return {"ok": False, "error": _file_words(str(exc))}
        old = limit_of(pid, data)
        if amount is None:
            data["limits"].pop(pid, None)
        else:
            data["limits"][pid] = round(float(amount), 2)
        _save(data)
        spent = spent_of(pid, data)
    if amount is None:
        return {"ok": True, "said": f"Removed the monthly money limit for {p.company}. Atlas "
                                    f"will not use {p.name} until a limit is set again."}
    was = f" (it was {dollars(old)})" if old is not None else ""
    return {"ok": True, "said": f"{p.company}: at most {dollars(amount)} a month{was}. About "
                                f"{dollars(spent)} is used so far this month (an estimate)."}


def set_price(pid: str, model: str, pin, pout) -> dict:
    """Correct one price, for this service and model. The command line only."""
    if pid not in PRESETS:
        return {"ok": False, "error": "there is no such chatbot"}
    a, b = _num(pin), _num(pout)
    if a is None or b is None or a > MOST_PRICE or b > MOST_PRICE:
        return {"ok": False, "error": f"each price must be dollars per million word-pieces, "
                                      f"from 0 to {MOST_PRICE:,.0f}"}
    with _MONEY_LOCK:
        try:
            data = _load()
        except MoneyFileError as exc:
            return {"ok": False, "error": _file_words(str(exc))}
        data["prices"].setdefault(pid, {})[model] = {
            "in": a, "out": b, "set": time.strftime("%Y-%m-%d", time.localtime(_now()))}
        _save(data)
    # A price of zero is allowed - a service can genuinely cost nothing - but it
    # is the one price that makes the monthly money limit unenforceable: every
    # answer is counted as free, so `money_check` can never reach the limit and
    # never refuses the lane. Said out loud here rather than left for the owner
    # to discover, because the command line is the only way in and the silence
    # is what made this a finding (`E5` in the 2026-10-07 cloud-lane audit).
    free = (a == 0 and b == 0)
    return {"ok": True, "said": f"{PRESETS[pid].company}, model {model}: ${a:g} per million "
                                f"word-pieces in, ${b:g} out. Atlas uses this price from the "
                                f"next answer; what is already counted stays as it was."
                                + ("" if not free else
                                   " Both prices are zero, so every answer counts as free and the "
                                   "monthly money limit cannot be reached for this model: it is "
                                   "recorded, not enforced. Set a real price if you want it to "
                                   "hold.")}


def reset_price(pid: str, model: str) -> dict:
    """Forget the owner's correction: back to the (unverified) default."""
    if pid not in PRESETS:
        return {"ok": False, "error": "there is no such chatbot"}
    with _MONEY_LOCK:
        try:
            data = _load()
        except MoneyFileError as exc:
            return {"ok": False, "error": _file_words(str(exc))}
        mine = data["prices"].get(pid)
        if isinstance(mine, dict):
            mine.pop(model, None)
            if not mine:
                data["prices"].pop(pid, None)
        _save(data)
        back = price_of(pid, model, data)
    return {"ok": True, "said": f"{PRESETS[pid].company}, model {model}: back to "
                                + (f"the default price (${back[0]:g} in, ${back[1]:g} out, "
                                   + (verified_price(pid, model) or "UNVERIFIED")
                                   + ")." if back else
                                   "no price, so it cannot be used until you set one.")}


def no_limit_words(p: Preset) -> str:
    return (f"No monthly money limit is set for {p.company}, so Atlas will not use {p.name} "
            f"yet. Set one on the PC, in PowerShell in Atlas's folder - for example $5 a "
            f"month: " + LIMIT_LINE.format(short=p.short, amount=5))


def no_price_words(p: Preset, model: str) -> str:
    return (f"Atlas has no price for the model \"{model}\" on {p.company}, so it cannot keep "
            f"to your money limit. Look up the price at {p.price_page or 'its price page'} and "
            f"set it on the PC (dollars per million word-pieces in, then out): "
            + PRICE_LINE.format(short=p.short))


def reached_words(p: Preset, limit: float, spent: float) -> str:
    return (f"You set {dollars(limit)} a month for {p.company}; about {dollars(spent)} is used "
            f"this month. Raise the limit on the PC or wait until {next_month_words()}.")


def would_pass_words(p: Preset, limit: float, spent: float, worst: float) -> str:
    return (f"The next message to {p.name} could cost up to about {dollars(worst)}, which "
            f"would pass the {dollars(limit)} a month you set for {p.company} (about "
            f"{dollars(spent)} is used this month). Nothing more was sent. Raise the limit on "
            f"the PC or wait until {next_month_words()}.")


def reasoning_room(p: Preset) -> int:
    """The word-pieces kept for hidden reasoning on top of the cap: none
    where the service's own words put reasoning inside its cap."""
    return 0 if (p.cap_field and p.reasoning == "inside") else REASONING_ROOM


def cloud_request_cap(state: dict, asked: int) -> int:
    """The `max_tokens` to send for ONE resolved cloud lane (added 2026-11-03).

    A service whose hidden reasoning is billed INSIDE the cap must be given
    room for the reasoning AND the answer. Measured on this PC twice - the
    2026-10-14 field test and again on 2026-11-03 - `max_tokens: 2048` was spent
    entirely on `reasoning_tokens` and the visible answer came back empty:
    `finish_reason: "length"`, `content: ""`. The relay's 2048 default was never
    the lane's own number; `lane_state()`'s `cap` is, and it is the answer cap
    `money_check()` priced. Measured-inside services get that cap PLUS
    `REASONING_ROOM` for the thinking - exactly the worst case `reply_cap()`
    already assumed for a "not_stated" service, so it cannot pass the month's
    limit:
      * `Preset.thinking_inside` and cap > 0 -> `cap + REASONING_ROOM`
      * every other service, or no cap      -> the caller's `asked`, untouched.
    Since 2026-11-19 a request composer (`cloud_request_body`, external review
    ruling 6.5) may have recorded `state["max_tokens_ceiling"]` already; that
    number can only LOWER the result. A state without the key - every caller
    that existed before that change - gets exactly the answer described above.
    `state` is `lane_state()`'s answer; never raises."""
    try:
        p = PRESETS.get(str((state or {}).get("pid") or ""))
        cap = int((state or {}).get("cap") or 0)
        asked = int(asked or 0)
    except (TypeError, ValueError):
        return 0
    if p is not None and getattr(p, "thinking_inside", False) and cap > 0:
        got = cap + REASONING_ROOM
    else:
        got = asked
    # A bound the request composer already chose (2026-11-19, the external
    # review's ruling 6.5) can only LOWER this request: the ceiling is a lid,
    # never a raise. States built before that change carry no key at all, so
    # every existing caller's answer is byte for byte what it was.
    try:
        ceiling = int((state or {}).get("max_tokens_ceiling") or 0)
    except (TypeError, ValueError):
        ceiling = 0
    return min(got, ceiling) if ceiling > 0 else got


# ============================================================================
#   A cloud answer is BOUNDED, not truncated (2026-11-19, external review 6.5)
# ============================================================================
#
# THE MEASUREMENT THIS ANSWERS. One escalated turn on the owner's PC cost
# between $0.002747 and $0.0039, and it was almost entirely OUTPUT: 2,152
# completion tokens against 84 prompt tokens, about 99% of the bill. A cost per
# turn is therefore a LENGTH control - and the review's point is that cutting a
# hard answer short costs MORE than the tokens it saves, because the answer is
# not usable and the owner pays a second time to ask again.
#
# SO THE BOUND IS A CEILING, NOT A SQUEEZE. A standard escalation may ask for at
# most CLOUD_ANSWER_CEILING (4,096) word-pieces, and a coding or deep-analysis
# one at most CLOUD_ANSWER_CEILING_DEEP (8,192) - generous next to the 2,152 the
# measured turn actually wrote, so a hard answer is not cut off by them. The
# text that asks for the short answer goes with EVERY cloud request, and it asks
# for the shortest answer that FULLY answers the question rather than a shorter
# one.
#
# WHERE IT IS SENT. `cloud_request_body()` is the ONE place a cloud request's
# messages and `max_tokens` are composed, and the HUD relay calls it on every
# hop of the degrade loop (`ollama-direct.patch`), so every escalation gets the
# same instruction and the same ceiling - not one caller, not one lane.
CLOUD_CONCISE_INSTRUCTION = (
    "Answer the owner's question directly and concisely. Lead with the answer, "
    "keep only the detail that makes it correct and useful, and stop when it is "
    "answered. Do not restate the question, do not pad, and do not write an "
    "essay unless the question asks for one. A hard question still gets a "
    "complete answer - work through what it needs - but say it in as few words "
    "as the answer allows."
)

#: The fixed sentence jarvis_hud.py's relay puts first on a cloud question
#: (`cloud-turn-identity.patch`), word for word. The one system message this
#: module carries over: any other is not Atlas's fixed text and is dropped.
CLOUD_IDENTITY = (
    "You are Atlas, answering an escalated complex question via "
    "the user's configured cloud provider with no local tools or "
    "private files.")

#: The most word-pieces one cloud answer may ask for. A SAFETY CEILING, not a
#: target: the measured escalated turn wrote 2,152 and was not cut short by
#: either number. The deep ceiling is for coding and deep-analysis turns, whose
#: answers are working-out as much as prose.
CLOUD_ANSWER_CEILING = 4096
CLOUD_ANSWER_CEILING_DEEP = 8192

#: The router's own 0-1 complexity score at which a turn counts as deep. That
#: score's 0.40 threshold is the shipped `[routing] complexity_threshold`; 0.70
#: is half way from there to the top of the scale (the same span
#: `jarvis_router.tokens_for_turn` already grows an answer across), and it is
#: the band of long, clause-heavy questions that explicitly ask for reasoning
#: ("prove", "explain", "step by step") - the shape of the field battery's
#: hardest questions.
CLOUD_DEEP_COMPLEXITY = 0.70


def cloud_answer_ceiling(*, deep: bool = False) -> int:
    """The `max_tokens` ceiling for one cloud answer: 4,096, or 8,192 deep."""
    return int(CLOUD_ANSWER_CEILING_DEEP if deep else CLOUD_ANSWER_CEILING)


def cloud_deep_turn(text: str, *, complexity: float = 0.0) -> bool:
    """Is this a coding or deep-analysis turn - the second `max_tokens` tier?

    TWO EXISTING SIGNALS, no new classifier:
      * the router's own complexity score (`jarvis_router.complexity()`, whose
        0.40 threshold already decides whether a turn may escalate at all),
        passed in as `complexity` when the caller already has it; and
      * the Coding preset's own trigger words and applied state, which
        `jarvis_presets` already owns (`/api/work/recommend` matches those
        words) - read through `jarvis_router.is_coding_turn()`, so this and the
        2-strike fallback share ONE coding definition.
    An unreadable signal reads as "standard": a smaller ceiling is the
    conservative direction for the month's limit, and the ceiling is a bound
    either way, never the answer's length.
    """
    try:
        c = float(complexity or 0.0)
    except (TypeError, ValueError):
        c = 0.0
    if c >= CLOUD_DEEP_COMPLEXITY:
        return True
    try:
        import jarvis_router as _router
        return bool(_router.is_coding_turn(text))
    except Exception:
        return False


def cloud_answer_bound(state: dict, *, deep: bool = False, asked: int = 0) -> int:
    """The `max_tokens` ONE cloud lane may be sent: the tier ceiling, lowered to
    what the month's money check already priced for this lane.

    `asked` is what the caller would have sent (the relay's own default), and it
    is passed through `cloud_request_cap()` - the existing rule - so the answer
    here can only ever be SMALLER than the request the money check priced, never
    larger and never past the owner's monthly limit. A service that bills hidden
    reasoning inside `max_tokens` (DeepSeek) is bounded on the whole reply;
    every other service keeps the caller's own cap and the ceiling can only
    lower it.
    """
    ceiling = cloud_answer_ceiling(deep=deep)
    try:
        priced = int(cloud_request_cap(state, int(asked or 0)) or 0)
    except (TypeError, ValueError):
        priced = 0
    if priced > 0:
        ceiling = min(ceiling, priced)
    return max(1, int(ceiling))


def keeps_nothing(pid: str) -> bool:
    """Whether every request to this service asks for zero data retention
    (OpenRouter's per-request `provider.zdr`)."""
    p = PRESETS.get(str(pid or ""))
    return bool(p is not None and (p.zero_retention or p.id == ZDR_PRESET))


#: Put on EVERY OpenRouter request this PC makes: chatbot conversations
#: (ApiChatbot._request), a chat question (cloud_request_body) and Atlas Live's
#: tool rounds (jarvis_live_cloud_tools.Relay). OpenRouter then uses only
#: companies that keep nothing, and refuses when there is none.
ZDR_PROVIDER = {"zdr": True}


def with_zero_retention(body: dict, pid: str) -> dict:
    """`body`, with OpenRouter's keep-nothing request on it. The whole
    `provider` field is replaced, so nothing an app sent can loosen it."""
    if keeps_nothing(pid):
        body["provider"] = dict(ZDR_PROVIDER)
    return body


#: The answers OpenRouter gives when no company that keeps nothing runs the
#: model: 404 (none exists) and 503 (none meets the request just now).
ZDR_REFUSED_CODES = (404, 503)


def zero_retention_refusal(status: int, pid: str, model: str, *, live: bool = False) -> str:
    """The plain sentence for a keep-nothing service's refusal, or "" when this
    answer is not one. Nothing is sent again another way, so it says so."""
    if status not in ZDR_REFUSED_CODES or not keeps_nothing(pid):
        return ""
    p = PRESETS[pid]
    out = (f"{p.company} did not answer: it has no company running the model \"{model}\" "
           f"right now that promises to keep nothing you send, or it does not know that "
           f"model. Atlas only uses companies that keep nothing there, so your question was "
           f"not sent another way.")
    if live:
        return out
    return (out + f" Ask again on this PC, or pick another model with the {MODEL_KEY(p.id)} "
                  f"line under [chatbot] in jarvis-framework.toml and restart Atlas.")


def refusal_in_words(exc):
    """`exc`, the HTTP error a chat question's cloud service answered with, or
    the same error holding a plain sentence when the reason is that OpenRouter
    has nobody who keeps nothing (jarvis_hud.py's relay shows the error's text
    as it is). Never raises; every other error is returned untouched."""
    try:
        state = last_lane_state()
        host = (urllib.parse.urlsplit(str(exc.geturl() or "")).hostname or "").lower()
        if not host or host != str(state.get("host") or "").lower():
            return exc
        words = zero_retention_refusal(int(exc.code), state.get("pid") or "",
                                       state.get("model") or "",
                                       live=state.get("lane") == LIVE_LANE)
        if not words:
            return exc
        plain = urllib.error.HTTPError(exc.geturl(), exc.code, "no company keeps nothing",
                                       exc.headers, io.BytesIO(words.encode("utf-8")))
        exc.close()
        return plain
    except Exception:                       # noqa: BLE001 - the service's own words then
        return exc


def cloud_request_body(body: dict, state: Optional[dict] = None, *,
                       complexity: float = 0.0) -> dict:
    """The ONE place a cloud lane's request body is composed. Never raises.

    KEEPING NOTHING (2026-12-30). A request to OpenRouter always asks for zero
    data retention (`with_zero_retention`), as a chatbot conversation does.

    THE BOUND AND THE INSTRUCTION (2026-11-19, the external review's ruling
    6.5). The request is sent with `max_tokens` = `cloud_answer_bound(...)` - the
    4,096 / 8,192 ceiling, lowered by what the money check priced - and with
    `CLOUD_CONCISE_INSTRUCTION` as its ONE system message, so a hard answer is
    bounded without being truncated and the model is told to say it briefly.

    THE MESSAGES. The cloud lane already carries the owner's newest turn and
    nothing else (`cloud-one-turn.patch`); this puts the instruction directly in
    front of it. Only `role == "user"` messages are ever carried, so the privacy
    promise is unchanged - the instruction is Atlas's own words, never the
    owner's data, and the question travels word for word.

    `state` is `lane_state()`'s answer (service, model, url, key, cap), or None
    to read this thread's own resolved lane. When it names no usable cloud lane
    the body is returned UNCHANGED, so a local lane, and a lane that cannot be
    sent, are exactly what they were.

    The chosen number is recorded on `state` as `max_tokens_ceiling`, so the
    relay's own `cloud_request_cap()` call a moment later (same request, same
    dict) can only lower it again - it can never re-inflate the request past
    the bound.
    """
    out = dict(body or {})
    _asked.question = ""
    try:
        lane = dict(state if state is not None else last_lane_state() or {})
    except Exception:
        lane = {}
    if not (lane.get("url") and lane.get("key")):
        return out
    messages = out.get("messages")
    users = ([m for m in messages
              if isinstance(m, dict) and m.get("role") == "user"]
             if isinstance(messages, list) else [])
    text = str(users[-1].get("content") or "") if users else ""
    if users and isinstance(users[-1].get("content"), str):
        _asked.question = text
    # First of all the changes, so nothing below can leave a request without it.
    with_zero_retention(out, lane.get("pid") or "")
    deep = cloud_deep_turn(text, complexity=complexity)
    try:
        asked = int(out.get("max_tokens") or 0)
    except (TypeError, ValueError):
        asked = 0
    bound = cloud_answer_bound(lane, deep=deep, asked=asked)
    out["max_tokens"] = bound
    if users:
        # The instruction is the request's one system message; the owner's
        # newest question follows it, byte for byte.
        said = CLOUD_CONCISE_INSTRUCTION
        if {"role": "system", "content": CLOUD_IDENTITY} in messages:
            said = CLOUD_IDENTITY + " " + said
        out["messages"] = [{"role": "system", "content": said}] + users[-1:]
    try:
        lane["max_tokens_ceiling"] = bound
        if state is not None:
            state["max_tokens_ceiling"] = bound
    except Exception:
        pass
    return out


def reply_cap(pid: str, model: str, left: float, next_chars: int, next_messages: int,
              data: Optional[dict] = None) -> tuple:
    """(cap, worst, fits) for the next message, with `left` dollars left
    this month.
      cap    the answer-length cap to send (0: none - the service's field is
             unverified, or the message does not fit)
      worst  the most that message can cost, in dollars, as far as the
             service's own counting goes (with the smallest cap, when it
             does not fit)
      fits   whether it may be sent
    The cap is the SMALLER of MOST_REPLY_TOKENS and what is left after the
    worst case of what is sent, turned into answer word-pieces at this
    model's price, less the room kept for hidden reasoning; below
    LEAST_REPLY_TOKENS the message does not fit."""
    p = PRESETS[pid]
    pr = price_of(pid, model, data)
    if pr is None:
        return 0, 0.0, False
    pin, pout = pr[0], pr[1]
    tin = worst_tokens(next_chars, next_messages)
    room = reasoning_room(p)
    if not p.cap_field:
        worst = (tin * pin + (MOST_REPLY_TOKENS + room) * pout) / 1_000_000
        return 0, worst, worst <= left
    spare = left - tin * pin / 1_000_000
    if pout <= 0:
        cap = MOST_REPLY_TOKENS if spare >= 0 else 0
    else:
        cap = min(MOST_REPLY_TOKENS, int(math.floor(spare * 1_000_000 / pout)) - room)
    if cap < LEAST_REPLY_TOKENS:
        return 0, (tin * pin + (LEAST_REPLY_TOKENS + room) * pout) / 1_000_000, False
    return cap, (tin * pin + (cap + room) * pout) / 1_000_000, True


def money_check(pid: str, model: str, *, next_chars: int = 0,
                next_messages: int = 0) -> tuple:
    """("", cap) when the limit allows; else (why not, in plain words, 0).
    With `next_messages` (the next request: everything it resends), that
    request must fit in what is left too, and `cap` is the answer-length
    cap to send with it (0 for none: reply_cap)."""
    p = PRESETS[pid]
    try:
        data = _load()
    except MoneyFileError as exc:
        return _file_words(str(exc)) + ".", 0
    limit = limit_of(pid, data)
    if limit is None:
        return no_limit_words(p), 0
    if price_of(pid, model, data) is None:
        return no_price_words(p, model), 0
    spent = spent_of(pid, data)
    if spent >= limit:
        return reached_words(p, limit, spent), 0
    if not next_messages:
        return "", 0
    cap, worst, fits = reply_cap(pid, model, limit - spent, next_chars, next_messages, data)
    if not fits:
        return would_pass_words(p, limit, spent, worst), 0
    return "", cap


def money_problem(pid: str, model: str, *, next_chars: int = 0, next_messages: int = 0) -> str:
    """"" when the limit allows; else why not, in plain words (money_check)."""
    return money_check(pid, model, next_chars=next_chars, next_messages=next_messages)[0]


def money_view(pid: str) -> Optional[dict]:
    """What both apps and the card show for one service - the amounts as
    the PC writes them ("$4.02") - or None when there is no limit to show."""
    p = PRESETS.get(pid)
    if p is None:
        return None
    try:
        data = _load()
    except MoneyFileError:
        return None
    limit = limit_of(pid, data)
    if limit is None:
        return None
    model = model_for(pid)[0]
    spent = spent_of(pid, data)
    left = max(0.0, limit - spent)
    pr = price_of(pid, model, data) if model else None
    left_words = dollars(left) if left >= 0.005 else "$0.00"
    line = MONEY_LEFT.format(left=left_words, limit=dollars(limit), company=p.company)
    if pr is not None and left > 0:
        # The longest goal, as the first message: can it be sent at all
        # (with the smallest cap, for a service that caps)?
        if not reply_cap(pid, model, left, CB.MAX_GOAL_CHARS, 1, data)[2]:
            line += MONEY_THIN
    return {"company": p.company, "limit": dollars(limit), "left": left_words,
            "spent": dollars(spent), "until": next_month_words(), "reached": spent >= limit,
            "line": line}


def _card_money(pid: str) -> str:
    """The card's line (jarvis_chatbot.describe and the comparison's card)."""
    got = money_view(pid)
    return got["line"] if got else ""


def _in_private_turn() -> bool:
    """Is the current turn a private or Incognito chat, whose words must not
    go to an AI service? Unreadable reads as private."""
    try:
        import jarvis_private_chat as pc
    except ImportError:
        return False
    except Exception:
        return True
    try:
        return bool(pc.in_private_turn() or pc.in_incognito_turn())
    except Exception:
        return True


def _egress_refusal(url: str, payload, surface: str, local_only=None) -> str:
    """The egress gate's sentence when this request must not leave, else "".

    THE ONE QUESTION BEFORE THE SOCKET OPENS (2026-11-16): may these words
    leave this PC? `jarvis_egress_gate.check_egress` answers with a Decision;
    a refusal's plain words are returned so the conversation can end with them
    instead of pretending an answer. A gate that cannot even be loaded is
    itself a refusal - nothing is sent when the check cannot run.

    `local_only=True` is the turn's own "this stays on this PC" (DEF-090, the
    private chat's fence); left None, the gate reads the private-turn flag
    itself.
    """
    try:
        import jarvis_egress_gate as gate
        decision = gate.check_egress("jarvis_chatbot_api", url, payload, surface,
                                     local_only=local_only)
    except Exception:
        return ("Nothing was sent: Atlas could not check whether this may leave this "
                "PC, so it kept it on this PC.")
    return "" if decision.allowed else decision.words


# ============================================================================
#   The adapter
# ============================================================================

class ApiChatbot(CB.Adapter):
    """One conversation with one preset's API. send() starts the request on
    a thread of its own; read_reply() waits for it in the driver's short
    slices, so Stop lands while a slow answer is on its way."""

    def __init__(self, preset: Preset, model: str, *, http_timeout: float = HTTP_TIMEOUT,
                 sleep=None):
        self.preset = preset
        self.id, self.name, self.host = preset.id, preset.name, preset.host
        self.model = model
        self.http_timeout = float(http_timeout)
        self._key: Optional[str] = None
        self._history: list = []
        self._lock = threading.Lock()
        self._done = threading.Event()
        self._cancel = threading.Event()
        self._busy = False
        self._reply: Optional[str] = None
        self._error: Optional[ApiUnavailable] = None
        self._opened = False
        self._closed = False
        self._sleep = sleep
        self._usage = {"model": model, "requests": 0, "prompt_tokens": 0,
                       "completion_tokens": 0, "total_tokens": 0, "retries": 0,
                       "dollars": 0.0, "cost": dollars(0)}
        #: Set when an answer's cost could not be written down: the next
        #: message is refused (a count that is not kept must not read as
        #: nothing spent).
        self._money_broken = ""
        #: The answer-length cap sent with the request on its way (0: none).
        self._cap = 0
        #: Whether the last answer was cut short by that cap.
        self._cut_off = False
        #: Was this conversation opened inside a private chat (DEF-090)? The
        #: request is made on a thread of its own, which does not inherit the
        #: turn, so the fact is read here and again at send(), and never
        #: cleared: once private, always private.
        self._private = _in_private_turn()

    # ---- the interface ----------------------------------------------------

    def open(self) -> None:
        why = endpoint_problem(self._url(), self.preset)
        if why:
            raise ApiUnavailable(f"Atlas will not send your {self.preset.company} key "
                                 f"there: {why}.", "pinned")
        key = _read_key(self.preset.id)
        if key is None:
            raise ApiUnavailable(CANNOT_READ.format(name=self.preset.company), "store")
        if not key:
            raise ApiUnavailable(no_key_words(self.preset), "no_key")
        try:
            import jarvis_scrub
            jarvis_scrub.register_secret(key)
        except Exception:
            pass
        self._key = key
        self._opened = True

    def send(self, text: str) -> None:
        with self._lock:
            if self._closed or not self._opened:
                raise ApiUnavailable(f"The conversation with {self.name} is closed.", "closed")
            if self._busy:
                raise ApiUnavailable(f"{self.name} is still answering the last message.",
                                     "busy")
        # The money check again, right here, because it also gives the cap
        # this very request carries (the driver asked before_send already;
        # anything else that calls send() gets the same check).
        why, cap = self._money(text)
        if why:
            raise ApiUnavailable(why, "money_limit")
        self._private = self._private or _in_private_turn()
        with self._lock:
            self._history.append({"role": "user", "content": str(text)})
            self._history = self._history[-MAX_HISTORY:]
            messages = [dict(m) for m in self._history]
            self._busy, self._reply, self._error = True, None, None
            self._cap, self._cut_off = cap, False
            self._done.clear()
        threading.Thread(target=self._work, args=(messages,), name="jarvis-chatbot-api",
                         daemon=True).start()

    def read_reply(self, timeout: float) -> Optional[str]:
        if not self._done.wait(max(0.0, float(timeout))):
            return None
        with self._lock:
            if not self._busy:
                return None
            self._busy = False
            err, reply = self._error, self._reply
            if err is None and reply is not None:
                self._history.append({"role": "assistant", "content": reply})
        if err is not None:
            raise err
        return reply

    def status(self) -> CB.Status:
        return CB.Status("gone", "closed") if self._closed else CB.OK

    def close(self) -> None:
        with self._lock:
            self._closed = True
            self._key = None
            self._history = []
        self._cancel.set()

    def usage(self) -> dict:
        """What the service reported, for the session view. Counts only;
        `cost` is this conversation's estimate as the apps show it."""
        with self._lock:
            return dict(self._usage)

    def before_send(self, text: str) -> str:
        """jarvis_chatbot.run() asks this right before every message: "" to
        send it, else why not (the conversation then ends with these words).
        This request must fit in this month's limit: with a cap on the
        answer, at least LEAST_REPLY_TOKENS of it; with none (DeepSeek), its
        worst case (reply_cap)."""
        return self._money(text)[0]

    def cut_off(self) -> bool:
        """Whether the last answer was cut short by the cap Atlas sent
        (jarvis_chatbot marks it `cut_off` in the transcript)."""
        with self._lock:
            return self._cut_off

    def _money(self, text: str) -> tuple:
        """(why not, "" to send; the cap to send with it)."""
        if self._money_broken:
            return self._money_broken, 0
        with self._lock:
            texts = [str(m.get("content") or "") for m in self._history]
        texts = (texts + [str(text)])[-MAX_HISTORY:]
        return money_check(self.preset.id, self.model,
                           next_chars=sum(len(t) for t in texts), next_messages=len(texts))

    # ---- the request ------------------------------------------------------

    def _url(self) -> str:
        return request_url(self.preset)

    def _request(self, messages: list) -> urllib.request.Request:
        url = self._url()
        why = endpoint_problem(url, self.preset)
        if why or not self._key:
            # Checked again on every request: the key is attached to the
            # pinned host or to nothing.
            raise ApiUnavailable(f"Atlas will not send your {self.preset.company} key "
                                 f"there: {why or 'no key'}.", "pinned")
        if self.preset.protocol == "messages":
            return _messages_request(url, self.model, messages, self._cap, self._key)
        payload = {"model": self.model, "messages": messages, "stream": False}
        if self.preset.cap_field and self._cap > 0:
            # The hard stop: the service itself will not write past this.
            payload[self.preset.cap_field] = int(self._cap)
        if keeps_nothing(self.preset.id):
            # ZERO DATA RETENTION, on every OpenRouter request (2026-12-19, the
            # owner's code route "OpenRouter, keeping nothing"). OpenRouter's
            # own docs (openrouter.ai/docs/features/zdr): with `zdr: true` the
            # request "will only be routed to ZDR endpoints", and a model with
            # no such endpoint is refused rather than sent somewhere that keeps
            # it. Asked on every request, not only for code, because privacy is
            # the owner's first rule and it costs nothing.
            with_zero_retention(payload, self.preset.id)
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        return urllib.request.Request(url, data=body, method="POST", headers={
            "Content-Type": "application/json", "Accept": "application/json",
            "Authorization": "Bearer " + self._key})

    def _wait(self, seconds: float) -> bool:
        """False when the conversation was closed while waiting."""
        if self._sleep is not None:
            self._sleep(seconds)
            return not self._cancel.is_set()
        return not self._cancel.wait(seconds)

    def _work(self, messages: list) -> None:
        reply, err = None, None
        try:
            reply = self._post(messages)
        except ApiUnavailable as exc:
            err = exc
        except Exception as exc:  # pragma: no cover - a bug here must not hang the driver
            err = ApiUnavailable(f"Talking to {self.name} failed ({type(exc).__name__}).",
                                 "failed")
        with self._lock:
            self._reply, self._error = reply, err
        self._done.set()

    def _post(self, messages: list) -> str:
        retried = False
        while True:
            if self._cancel.is_set():
                raise ApiUnavailable(f"The conversation with {self.name} was closed.", "closed")
            req = self._request(messages)
            why = _egress_refusal(req.full_url, req.data or b"", "chatbot",
                                  local_only=True if self._private else None)
            if why:
                raise ApiUnavailable(why, "egress_blocked")
            try:
                status, headers, body = _http(req, self.http_timeout)
            except _Redirected as exc:
                raise ApiUnavailable(REDIRECT.format(name=self.name, code=exc.code,
                                                     host=self.host), "redirect") from None
            except urllib.error.URLError as exc:
                if isinstance(getattr(exc, "reason", None), TimeoutError):
                    raise ApiUnavailable(TIMEOUT.format(name=self.name,
                                                        seconds=int(self.http_timeout)),
                                         "timeout") from None
                raise ApiUnavailable(NO_CONNECTION.format(host=self.host, error=type(
                    getattr(exc, "reason", exc)).__name__), "connection") from None
            except TimeoutError:
                raise ApiUnavailable(TIMEOUT.format(name=self.name,
                                                    seconds=int(self.http_timeout)),
                                     "timeout") from None
            except OSError as exc:
                raise ApiUnavailable(NO_CONNECTION.format(host=self.host,
                                                          error=type(exc).__name__),
                                     "connection") from None
            with self._lock:
                self._usage["requests"] += 1
            if status == 429 and not retried:
                wait = _retry_after(headers)
                wait = RETRY_DEFAULT if wait is None else wait
                if wait <= RETRY_CAP:
                    retried = True
                    with self._lock:
                        self._usage["retries"] += 1
                    if not self._wait(wait):
                        raise ApiUnavailable(f"The conversation with {self.name} was closed.",
                                             "closed")
                    continue
                raise ApiUnavailable(RATE_LIMITED_LONG.format(name=self.name,
                                                              seconds=int(wait)),
                                     "rate_limited")
            if status != 200:
                raise ApiUnavailable(status_words(status, self.preset, self.model),
                                     f"http_{status}")
            return self._parse(body, messages)

    def _parse(self, body: bytes, messages: Optional[list] = None) -> str:
        if len(body) > MAX_BODY:
            raise ApiUnavailable(f"{self.name}'s answer was larger than Atlas reads "
                                 f"({MAX_BODY // 1_000_000} MB), so it was not used.", "too_big")
        try:
            got = json.loads(body.decode("utf-8", "replace"))
        except ValueError:
            got = None
        if not isinstance(got, dict):
            raise ApiUnavailable(UNREADABLE.format(name=self.name), "unreadable")
        if self.preset.protocol == "messages":
            got = messages_as_chat(got)
        use = got.get("usage")
        counts = {}
        if isinstance(use, dict):
            with self._lock:
                for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
                    v = use.get(k)
                    if isinstance(v, int) and not isinstance(v, bool) and v >= 0:
                        self._usage[k] += v
                        counts[k] = v
        text = _content(got)
        self._count_money(use, counts, messages or [], text)
        if _finish_reason(got) == "refusal":
            # Claude's own safety check declined it (HTTP 200, stop_reason
            # "refusal"). Counted above, because it is billed; never shown as
            # an answer, and never sent again to another model.
            raise ApiUnavailable(REFUSED.format(name=self.name), "refused")
        # Cut short by the cap Atlas sent: "length" is the finish reason
        # OpenAI's, Groq's, Mistral's and OpenRouter's own code name for it
        # (xAI's grok-build has a Length reason too). Without a cap sent, a
        # "length" is not Atlas's doing and gets no note.
        cut = bool(self.preset.cap_field and self._cap > 0
                   and _finish_reason(got) == "length")
        with self._lock:
            self._cut_off = cut
        # reasoning-fallback (the owner's decision, 2026-10-14; the block at
        # the top of this file has the measurement): an empty answer with the
        # model's working-out under it is shown, marked, rather than read as
        # "answered nothing". The money above was counted from the service's
        # own figures and the ORIGINAL text, so what this turn costs cannot
        # move because of it - and a reply with any visible text never
        # reaches this line at all.
        if (text is None or not text.strip()) and not tool_calls(got):
            shown, from_reasoning = reasoning_answer(got)
            if from_reasoning:
                text = shown
        if cut and (text is None or not text.strip()):
            raise ApiUnavailable(CUT_OFF_EMPTY.format(name=self.name), "cut_off")
        if text is None:
            raise ApiUnavailable(UNREADABLE.format(name=self.name), "unreadable")
        if not text.strip():
            raise ApiUnavailable(f"{self.name} sent back an empty answer.", "empty")
        return text


    def _count_money(self, use, counts: dict, messages: list, text: Optional[str]) -> None:
        """Add this answer to the month's count (record_spend) and to this
        conversation's `cost`. Counted even when the answer turns out
        unreadable or empty: the service charges for it all the same."""
        guessed = "prompt_tokens" not in counts or "completion_tokens" not in counts
        pt = counts.get("prompt_tokens")
        if pt is None:
            pt = int(math.ceil(sum(len(str(m.get("content") or "")) for m in messages
                                   if isinstance(m, dict)) / CHARS_PER_TOKEN))
        ct = counts.get("completion_tokens")
        if ct is None:
            ct = int(math.ceil(len(text or "") / CHARS_PER_TOKEN))
        real = None
        if self.preset.id == "openrouter_api" and isinstance(use, dict):
            # OpenRouter's own figure for this answer, in dollars, when it
            # sends one (its "usage accounting"); else the estimate.
            real = _num(use.get("cost"))
        try:
            got = record_spend(self.preset.id, self.model, pt, ct, real_dollars=real,
                               guessed=guessed)
        except Exception as exc:
            try:
                got = cost_of(self.preset.id, self.model, pt, ct) if real is None else real
            except Exception:       # the file cannot be read either
                got = None
            self._money_broken = (f"Atlas could not write down what {self.name}'s last answer "
                                  f"cost ({type(exc).__name__}), so it cannot keep to your "
                                  f"money limit. Nothing more was sent.")
        with self._lock:
            self._usage["dollars"] = round(self._usage["dollars"] + float(got or 0.0), 8)
            self._usage["cost"] = dollars(self._usage["dollars"])


REFUSED = ("{name} declined to answer this one (its own safety check). Nothing more was "
           "sent.")


def _messages_request(url: str, model: str, messages: list, cap: int,
                      key: str) -> urllib.request.Request:
    """One Messages API request (protocol "messages"): Anthropic's own shape.

    A "system" message goes in the top-level `system` field (the Messages API
    has no system role inside `messages`); every other message keeps its role
    and its text. `max_tokens` is REQUIRED there, so the cap Atlas worked out
    is always sent, and MOST_REPLY_TOKENS when none was. Nothing else is sent:
    no temperature (refused on this API version), no tools, no stream, no
    fallback to another model (the money limit prices one known model)."""
    system, rest = [], []
    for m in messages or []:
        if not isinstance(m, dict):
            continue
        role, text = m.get("role"), _text_of(m.get("content"))
        if role == "system":
            if text.strip():
                system.append(text)
        elif role in ("user", "assistant"):
            rest.append({"role": role, "content": text})
    payload = {"model": model, "max_tokens": int(cap) if cap and cap > 0 else MOST_REPLY_TOKENS,
               "messages": rest}
    if system:
        payload["system"] = "\n\n".join(system)
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    return urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "application/json", "Accept": "application/json",
        "x-api-key": key, "anthropic-version": ANTHROPIC_VERSION})


#: Messages API stop_reason -> the Chat Completions finish reason the rest of
#: this module reads ("length" is the one that marks a cap cut).
_STOP_AS_FINISH = {"end_turn": "stop", "stop_sequence": "stop", "max_tokens": "length",
                   "tool_use": "tool_calls", "refusal": "refusal", "pause_turn": "stop"}


def messages_as_chat(got: dict) -> dict:
    """A Messages API reply in the Chat Completions shape the rest of this
    module already reads, so the money count, the cut-off note and the empty
    checks stay ONE code path. Only `text` blocks become the answer; thinking
    blocks are never shown. Usage: every input token Anthropic bills (plain,
    cache writes and cache reads, counted at the full input price - the
    cautious direction for a limit) and its output tokens, thinking included."""
    if not isinstance(got, dict) or got.get("type") == "error":
        return {}
    blocks = got.get("content")
    text = None
    if isinstance(blocks, list):
        parts = [b.get("text") for b in blocks
                 if isinstance(b, dict) and b.get("type") == "text"
                 and isinstance(b.get("text"), str)]
        text = "".join(parts)
    out = {"choices": [{"index": 0, "message": {"role": "assistant", "content": text},
                        "finish_reason": _STOP_AS_FINISH.get(str(got.get("stop_reason") or ""),
                                                             "stop")}]}
    use = got.get("usage")
    if isinstance(use, dict):
        def n(k):
            v = use.get(k)
            return v if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None
        ins = [n(k) for k in ("input_tokens", "cache_creation_input_tokens",
                              "cache_read_input_tokens")]
        conv = {}
        if ins[0] is not None:
            conv["prompt_tokens"] = sum(v for v in ins if v is not None)
        if n("output_tokens") is not None:
            conv["completion_tokens"] = n("output_tokens")
        if len(conv) == 2:
            conv["total_tokens"] = conv["prompt_tokens"] + conv["completion_tokens"]
        out["usage"] = conv
    return out


def _finish_reason(got: dict) -> str:
    """choices[0].finish_reason, or ""."""
    choices = got.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        return ""
    fr = choices[0].get("finish_reason")
    return fr if isinstance(fr, str) else ""


def _content(got: dict) -> Optional[str]:
    """choices[0].message.content: a string, or a list of text parts."""
    choices = got.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        return None
    msg = choices[0].get("message")
    if not isinstance(msg, dict):
        return None
    c = msg.get("content")
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        parts = [str(p.get("text") or "") for p in c
                 if isinstance(p, dict) and p.get("type") in ("text", "output_text")]
        return "".join(parts) if parts else None
    return None


def _text_of(value) -> str:
    """One `content` field as a string: a string, or a list of text parts.

    The list shape is OpenAI's own ("content": [{"type": "text", "text": ...}]),
    which some services answer with; anything else is not text and reads ""."""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "".join(str(p.get("text") or "") for p in value
                       if isinstance(p, dict) and p.get("type") in ("text", "output_text"))
    return ""


def visible_and_reasoning(got: dict) -> tuple:
    """(the answer text, the model's hidden working-out) of one reply or chunk.

    Both are strings, and "" means the field was not there. `message` is read
    before `delta`, so a whole reply and a streamed chunk are the same call.
    The reasoning is DeepSeek's own `reasoning_content` - measured 2026-10-14,
    this is the only place in this program that reads it, and it is read only
    to be shown when there is nothing else (see `REASONING_NOT_ANSWER`)."""
    if not isinstance(got, dict):
        return "", ""
    choices = got.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        return "", ""
    text = reasoning = ""
    for key in ("message", "delta"):        # a whole reply, then a streamed chunk
        part = choices[0].get(key)
        if not isinstance(part, dict):
            continue
        text = text or _text_of(part.get("content"))
        reasoning = reasoning or _text_of(part.get("reasoning_content"))
    return text, reasoning


def reasoning_answer(got: dict) -> tuple:
    """(what to show, whether that is the working-out) for a WHOLE reply.

    The owner's rule of 2026-10-14, in one place: a reply with visible text is
    returned as it is and never touched; a reply with none but with the model's
    reasoning is returned marked; a reply with neither is ("", False), which
    leaves the caller's own "answered nothing" words to do their job."""
    text, reasoning = visible_and_reasoning(got)
    if text.strip():
        return text, False
    said = reasoning.strip()
    if said:
        return REASONING_NOT_ANSWER + "\n\n" + said, True
    return "", False


def _is_reply(got) -> bool:
    """Whether a body has the one shape this file may rewrite: a `choices`
    list whose first entry carries a `message` or a `delta`."""
    if not isinstance(got, dict):
        return False
    choices = got.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        return False
    return (isinstance(choices[0].get("message"), dict)
            or isinstance(choices[0].get("delta"), dict))


def tool_calls(got) -> bool:
    """Whether a reply or chunk carries the model asking for a tool.

    A tool call IS the model's answer - `content` is empty by design - so a
    reply carrying one is never rewritten and never counted as blank: the
    fallback is for a reply that said NOTHING, and a model that asked for a
    tool said something. No cloud lane offers tools today (jarvis_hud builds
    every request from model, messages, stream, temperature and max_tokens
    alone), so this cannot fire in practice; it is here because "only when
    there is no answer at all" has to hold for a shape this file does not
    build itself."""
    if not isinstance(got, dict):
        return False
    choices = got.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        return False
    for key in ("message", "delta"):
        part = choices[0].get(key)
        if isinstance(part, dict) and part.get("tool_calls"):
            return True
    return False


def _next_event(raw: bytes) -> tuple:
    """(one whole SSE event, what is left) - or (b"", raw) when no event is whole.

    An event ends at a blank line, and SSE allows either `\\n\\n` or
    `\\r\\n\\r\\n`. Both are handled here rather than one of them, because a
    reader that knew only `\\n\\n` would quietly hold the whole stream and add
    nothing to it: no corruption, but the fallback would not fire on a service
    that used the other ending. The event is returned with its own blank line,
    so an untouched stream stays byte for byte what came in."""
    unix = raw.find(b"\n\n")
    dos = raw.find(b"\r\n\r\n")
    if dos >= 0 and (unix < 0 or dos < unix):
        return raw[:dos + 4], raw[dos + 4:]
    if unix >= 0:
        return raw[:unix + 2], raw[unix + 2:]
    return b"", raw


def _added_chunk(text: str) -> bytes:
    """One SSE chunk carrying `text`, in the shape every reader here parses.

    The shape is the service's own: `choices[0].delta.content`, with no
    `finish_reason`, so a reader treats it as more of the answer rather than as
    the end of it. Nothing about the model, the usage or the cap is invented:
    this chunk is not part of what the service sent or charged for."""
    payload = {"choices": [{"index": 0, "delta": {"content": text}, "finish_reason": None}]}
    return b"data: " + json.dumps(payload, ensure_ascii=False).encode("utf-8") + b"\n\n"


# ============================================================================
#   The cloud's own words, in a chat's history
# ============================================================================
#
# The owner's decision, 2026-11-30: the PC's history privacy check
# (`jarvis_hud._history_tainted`) does not read the words a CLOUD lane wrote.
# They came from outside this PC and are never sent back (a cloud request
# carries the owner's turn only), yet one ordinary word in them - "Financial"
# was measured - kept every follow-up question on this PC.
#
# WHICH ANSWERS THOSE ARE IS DECIDED HERE, never by a client: `CloudAnswer`
# notes a fingerprint (SHA-256) of each answer it relayed from a cloud lane,
# and only a history message whose text matches one is passed over. Everything
# else is still read: the owner's messages, answers written on this PC, tool
# output, an answer a client changed in any way, and - because the notes are
# kept in memory only - every answer from before the last restart. No answer
# text is kept.

#: How many fingerprints are kept; the oldest go first.
CLOUD_ANSWERS_KEPT = 2000
_cloud_answer_marks: "OrderedDict[str, None]" = OrderedDict()
_cloud_answer_lock = threading.Lock()


def _answer_mark(text: str) -> str:
    """The fingerprint of an answer, blind to spacing only. "" for no text."""
    plain = " ".join(str(text or "").split())
    if not plain:
        return ""
    return hashlib.sha256(plain.encode("utf-8", "surrogatepass")).hexdigest()


def remember_cloud_answer(text: str) -> None:
    """Note that a cloud lane wrote `text`. Only the cloud relay calls this."""
    mark = _answer_mark(text)
    if not mark:
        return
    with _cloud_answer_lock:
        _cloud_answer_marks[mark] = None
        _cloud_answer_marks.move_to_end(mark)
        while len(_cloud_answer_marks) > CLOUD_ANSWERS_KEPT:
            _cloud_answer_marks.popitem(last=False)


def history_without_cloud_answers(messages):
    """`messages` for the history privacy check ONLY: each answer a cloud lane
    wrote is blanked, in a COPY. The list passed in is never changed and the
    result is never what is sent anywhere. Only an `assistant` message whose
    content is plain text that matches a noted fingerprint is blanked; its
    other fields, and every other message, come back as they were.
    """
    if not isinstance(messages, list):
        return messages
    out = []
    for m in messages:
        if (isinstance(m, dict) and m.get("role") == "assistant"
                and isinstance(m.get("content"), str)):
            mark = _answer_mark(m["content"])
            with _cloud_answer_lock:
                theirs = bool(mark) and mark in _cloud_answer_marks
            if theirs:
                m = dict(m, content="")
        out.append(m)
    return out


def _only_reasoning(event: bytes) -> bool:
    """Does this SSE event carry the model's working-out and nothing else?

    True only when EVERY `data:` line in it has an empty `content` and some
    `reasoning_content`, and it asks for no tool. An event that carries an
    answer, a tool call, a finish_reason or anything this file cannot read is
    NOT one of these - which is the safe direction: the caller writes it as it
    always did rather than swallowing it.
    """
    saw_reasoning = False
    saw_data = False
    for line in event.split(b"\n"):
        line = line.strip()
        if not line.startswith(b"data:"):
            continue
        body = line[5:].strip()
        if body == b"[DONE]":
            return False
        try:
            got = json.loads(body.decode("utf-8", "replace"))
        except ValueError:
            return False
        if not isinstance(got, dict):
            return False
        saw_data = True
        text, reasoning = visible_and_reasoning(got)
        if text.strip() or tool_calls(got):
            return False
        if (_finish_reason(got) or got.get("done") is True
                or got.get("finished") is True):
            return False
        if reasoning.strip():
            saw_reasoning = True
    return bool(saw_data and saw_reasoning)


#: What is written while the working-out is withheld (2026-11-30). A thinking
#: model sends nothing else for a long time, and withholding it left the stream
#: silent: the app could show no progress, and the phone gives up on a stream
#: that is silent for 120 seconds. Both are SSE comments, which every reader
#: skips or, for the status word, shows as its own "Thinking..." line - the
#: same two lines a local turn sends (jarvis_agent.py). Never the words.
CLOUD_THINKING_STATUS = b": jarvis-status thinking\n\n"
CLOUD_KEEPALIVE = b": keepalive\n\n"
#: At most one keepalive in this many seconds, however fast the chunks arrive.
CLOUD_KEEPALIVE_SECONDS = 10.0


#: The question this thread's cloud request is carrying, so the answer that
#: comes back can be saved with it (jarvis_cloud_lessons, 2026-12-27). One
#: request per thread: set when the request is composed, taken by the reader.
_asked = threading.local()


def _take_question() -> str:
    q, _asked.question = getattr(_asked, "question", ""), ""
    return q


class CloudAnswer:
    """Reads a cloud service's reply and makes sure a blank one is not what
    the owner sees when the model wrote its working-out instead.

    Feed it every chunk as it arrives and write what it returns; call `close()`
    when the service has finished and write that too. What it does:

      * a reply with visible text is passed through UNCHANGED, byte for byte,
        with nothing held back - an ordinary answer keeps the bytes and the
        latency it had before this existed;
      * a reply whose only text is the working-out is NEVER shown as the
        answer (2026-11-03): the PC answers instead under `CLOUD_USED_BUDGET`,
        and the working-out is withheld. While it is being withheld the
        client is told "thinking" once, then sent a keepalive now and then
        (2026-11-30), so a long wait never looks like a dead connection;
      * a reply with neither is given `NO_ANSWER_AT_ALL` (or
        `NO_CLOUD_ANSWER_HERE` when it carried working-out), because an empty
        card is not a report;
      * anything it cannot read is passed through untouched. A filter that lost
        an answer would be far worse than the blank it exists to fix.

    `streamed=True` for a `text/event-stream` body, `False` for one whole JSON
    reply. In the streamed case the events that END the stream (a
    `finish_reason`, `data: [DONE]`) are held back until `close()`, so the
    added text lands BEFORE the client is told the answer is over: every reader
    this program has finalizes on that event and would drop anything written
    after it. `used_reasoning` says whether the working-out is what was shown.

    `answer_text()` and `close(tail=...)` were added 2026-10-28 for the cloud
    lane's honesty corrections (the AI-safety audit's finding H1): the caller
    needs the answer as the owner saw it, in order to ask
    `jarvis_agent.postscript_lines` what the answer cannot back, and somewhere
    to put the lines it gets back - after the model's words and before the
    events that end the stream. Holding the ending events for EVERY streamed
    reply (not only a blank one) is what makes that possible; the bytes a
    client receives are the same, in the same order.

    `auto=True` marks a turn the PC escalated WITH NO CLICK (the standing
    switch or a phrase in the message). Since 2026-11-03 a reply with no usable
    answer is handled the same way for a clicked turn AND an automatic one:
    the LOCAL answer from `fallback()` is shown under one honest line, and the
    working-out is never shown to either. `answered_here` says the local turn's
    answer was used; `used_reasoning` is kept for callers that read it and is
    never set True any more. See CLOUD_USED_BUDGET above.
    """

    def __init__(self, streamed: bool, *, auto: bool = False,
                 fallback: Optional[Callable[[], str]] = None) -> None:
        self.streamed = bool(streamed)
        #: What was asked, and why the service stopped ("length" = cut off).
        self.question = _take_question()
        self._finish = ""
        #: True once the working-out has been shown as the answer. Read by
        #: whoever wants to say so somewhere else too; never set otherwise.
        self.used_reasoning = False
        #: Whether this turn was escalated with no click (see `auto=` above).
        self.auto = bool(auto)
        #: The caller's own local turn, used only for `auto` turns whose cloud
        #: reply has no usable answer. Called at most once, at `close()`.
        self.fallback = fallback
        #: True once the local answer was used in place of the cloud's.
        self.answered_here = False
        #: The plain sentence that was added, "" when nothing was.
        self.said = ""
        self._raw = b""          # read, not yet written
        self._held: list = []    # whole events that would end the stream
        self._hidden: list = []  # the working-out, in the order it arrived
        self._withheld: list = []  # events that carry ONLY the working-out
        self._visible = False    # has anything that counts as an answer been seen?
        self._ended = False      # has the stream said it is finished?
        self._shown: list = []   # the answer text, in the order it arrived
        self._progress_at = None  # when a status or keepalive was last written
        self.clock = time.monotonic

    # ---- the wire --------------------------------------------------------
    def feed(self, chunk: bytes) -> bytes:
        """What to write for one chunk read from the service. `b""` means
        "nothing yet": what is withheld is written by `close()`."""
        if not chunk:
            return b""
        self._raw += chunk
        if not self.streamed:
            return b""                      # one JSON body: decided at the end
        out = []
        while True:
            event, rest = _next_event(self._raw)
            if not event:
                break
            self._raw = rest
            self._read_event(event)
            if _only_reasoning(event):
                # 2026-11-03: the working-out is never shown as the answer, on
                # a clicked turn or an automatic one (see CLOUD_USED_BUDGET).
                # The events that carry ONLY it are withheld rather than
                # written; what this drops is exactly the text the added line
                # would otherwise print. Everything else - the answer, the
                # finish_reason, the usage - is untouched.
                self._withheld.append(event)
                progress = self._progress()
                if progress:
                    out.append(progress)
            elif self._ended:
                # 2026-10-28: held for EVERY reply, not only a blank one, so
                # `close(tail=...)` can put the caller's own lines after the
                # answer and before the client is told it is over (see the
                # class docstring). `close()` writes them, in this order.
                self._held.append(event)
            else:
                out.append(event)
        return b"".join(out)

    def _progress(self) -> bytes:
        """The line that stands for a withheld event: "thinking" the first
        time, a keepalive when one is due, otherwise nothing. Nothing once an
        answer has started - its own words are the progress."""
        if self._visible or self._ended:
            return b""
        now = self.clock()
        if self._progress_at is None:
            self._progress_at = now
            return CLOUD_THINKING_STATUS
        if now - self._progress_at >= CLOUD_KEEPALIVE_SECONDS:
            self._progress_at = now
            return CLOUD_KEEPALIVE
        return b""

    def answer_text(self) -> str:
        """The answer as the owner will see it, so the caller can check what it
        says before the stream ends (2026-10-28: the cloud lane's honesty
        corrections, `jarvis_agent.postscript_lines`).

        Read after `feed()` has consumed the reply and before `close()`: for a
        streamed reply that is the visible text in the order it arrived (never
        the withheld working-out), and for a whole JSON reply it is read out of
        the body, because nothing is parsed until `close()`.
        """
        if not self.streamed:
            try:
                got = json.loads(self._raw.decode("utf-8", "replace"))
            except ValueError:
                return ""
            if not _is_reply(got):
                return ""
            text, reasoning = visible_and_reasoning(got)
            if text.strip():
                return text
            # 2026-11-03: the working-out is never the answer (CLOUD_USED_BUDGET).
            return ""
        shown = "".join(self._shown)
        if not shown.strip() and self.said:
            return self.said          # the working-out fallback IS the answer
        return shown

    def close(self, tail=()) -> bytes:
        """Whatever is still to be written once the service has finished.

        `tail` is extra plain lines the CALLER wants written after the answer
        and before the events that end the stream - the honesty corrections
        (`jarvis_agent.postscript_lines`; 2026-10-28, audit finding H1). Each
        line is preceded by a blank line, the same shape a local answer's own
        corrections have, and they come BEFORE the `finish_reason`/`[DONE]`
        events a reader finalizes on. Empty (the default) means the output is
        byte for byte what it was before this parameter existed.
        """
        raw, self._raw = self._raw, b""
        lines = [str(t).strip() for t in (tail or ()) if str(t).strip()]
        if not self.streamed:
            return self._whole_body(raw, lines)
        out = []
        if not raw and not self._visible and self._ended:
            # The reply ended, said so, and carried no answer: the one case
            # this exists for. `raw` empty means it ended on an event
            # boundary; a stream that stopped mid-event is a fragment, and the
            # client's own "interrupted" handling is the honest answer for it.
            out.append(self._added())
        out.extend(self._tail_chunk(lines))
        if self._visible and not self.answered_here:
            self._note_cloud_words("".join(self._shown), lines)
        out.extend(self._held)
        self._held = []
        if raw:
            out.append(raw)                  # never drop a byte
        return b"".join(out)

    def _note_cloud_words(self, text: str, lines) -> None:
        """Remember what the CLOUD wrote, with and without the added lines, so
        either form an app sends back is recognised. A stand-in answer written
        on this PC never comes through here."""
        if not text.strip():
            return
        self._keep_lesson(text, lines)
        remember_cloud_answer(text)
        if lines:
            remember_cloud_answer(text + "".join("\n\n" + line for line in lines))

    def _keep_lesson(self, text: str, lines) -> None:
        """Hand a finished cloud answer to jarvis_cloud_lessons, which keeps it
        only while its own switch is on and only when every rule allows it. An
        answer that was cut off, or needed a correction line, is not kept."""
        if not self.question or lines or self._finish == "length":
            return
        if self.streamed and not self._ended:
            return
        try:
            import jarvis_cloud_lessons
            jarvis_cloud_lessons.record(self.question, text)
        except Exception:
            pass

    def _tail_chunk(self, lines) -> list:
        """The caller's own lines as ONE chunk in the service's own shape."""
        if not lines:
            return []
        return [_added_chunk("".join("\n\n" + line for line in lines))]

    # ---- reading it ------------------------------------------------------
    def _read_event(self, event: bytes) -> None:
        """Read one whole SSE event: what it says, and whether it ends the
        stream. A `data:` line that is not JSON is text - every reader in this
        program renders one as a raw token, so it counts as a visible answer."""
        for line in event.split(b"\n"):
            line = line.strip()
            if not line.startswith(b"data:"):
                continue
            body = line[5:].strip()
            if body == b"[DONE]":
                self._ended = True
                continue
            try:
                got = json.loads(body.decode("utf-8", "replace"))
            except ValueError:
                self._visible = True
                self._shown.append(body.decode("utf-8", "replace"))
                continue
            if not isinstance(got, dict):
                continue
            text, reasoning = visible_and_reasoning(got)
            if text:
                self._shown.append(text)
            if text.strip() or tool_calls(got):
                # A tool call is an answer of its own kind: nothing is added
                # to a reply that already said something.
                self._visible = True
            if reasoning:
                self._hidden.append(reasoning)
            if (_finish_reason(got) or got.get("done") is True
                    or got.get("finished") is True):
                self._ended = True
                self._finish = str(_finish_reason(got) or self._finish)

    def _added(self) -> bytes:
        """The chunk that stands in for an answer that was never written."""
        return _added_chunk(self._stand_in())

    def _stand_in(self) -> str:
        """What to say when the model wrote no usable answer, in plain words.

        ONE place for both framings (a streamed reply and a whole body), so the
        two can never drift apart. The 2026-11-03 rule (see
        `CLOUD_USED_BUDGET`): no usable answer means the PC answers instead,
        under ONE line naming what happened - and the model's private
        working-out is never shown, whether or not the owner clicked for the
        turn. The line names the budget failure when the reply really did carry
        working-out, and the older "did not answer" wording when it carried
        neither. If the local turn produced nothing either, one sentence says
        so and nothing is invented.
        """
        said = "".join(self._hidden).strip()
        answer = ""
        if self.fallback is not None:
            try:
                answer = str(self.fallback() or "").strip()
            except Exception:
                answer = ""
        if answer:
            self.answered_here = True
            self.said = CLOUD_USED_BUDGET if said else CLOUD_ANSWERED_HERE
            return self.said + "\n\n" + answer
        if said:
            self.said = NO_CLOUD_ANSWER_HERE
            return NO_CLOUD_ANSWER_HERE
        self.said = NO_ANSWER_AT_ALL
        return NO_ANSWER_AT_ALL

    def _whole_body(self, raw: bytes, lines=()) -> bytes:
        """One whole JSON reply, rewritten only when it has no answer in it -
        or when the caller has `lines` of its own to add (2026-10-28).

        A reply with any visible text is returned as the very bytes that came
        in - not re-serialised, not re-ordered - UNLESS the caller has
        corrections to append, in which case its `content` is extended and the
        body is written back. A body that is an error, an unfamiliar shape or
        not JSON at all is returned the same way (and never gets the lines:
        there is no answer text in it to be honest about).
        """
        if not raw:
            return raw
        try:
            got = json.loads(raw.decode("utf-8", "replace"))
        except ValueError:
            return raw
        if not _is_reply(got):
            return raw
        text, reasoning = visible_and_reasoning(got)
        self._finish = str(_finish_reason(got) or self._finish)
        extra = "".join("\n\n" + line for line in (lines or ()))
        if text.strip() or tool_calls(got):
            if not tool_calls(got):
                self._note_cloud_words(text, lines)
            if not extra or tool_calls(got):
                return raw
            # The answer stands, word for word, and the correction follows it.
            try:
                choice = got["choices"][0]
                part = choice.get("message")
                if not isinstance(part, dict):
                    part = choice["delta"]
                part["content"] = text + extra
                return json.dumps(got, ensure_ascii=False).encode("utf-8")
            except Exception:                # pragma: no cover - never lose a body
                return raw
        # `_read_event` has not run for a whole body, so the working-out is
        # put where `_stand_in` reads it - otherwise a one-shot reply with
        # only reasoning in it would lose the reasoning fallback entirely.
        self._hidden = [reasoning] if reasoning.strip() else []
        shown = self._stand_in()
        try:
            choice = got["choices"][0]
            part = choice.get("message")
            if not isinstance(part, dict):
                part = choice["delta"]
            part["content"] = shown + extra
            return json.dumps(got, ensure_ascii=False).encode("utf-8")
        except Exception:                    # pragma: no cover - never lose a body
            return raw


# ============================================================================
#   Plain words
# ============================================================================

CANNOT_READ = ("Atlas cannot read Windows Credential Manager on this computer, where the "
               "{name} key is kept.")
REDIRECT = ("{name} answered with a redirect (error {code}) to somewhere else. Atlas never "
            "follows one, so your key stays with {host} only. Nothing more was sent.")
TIMEOUT = "{name} did not answer within {seconds} seconds. Nothing more was sent."
NO_CONNECTION = ("Atlas could not reach {host} ({error}). Check this PC's internet "
                 "connection. Nothing more was sent.")
UNREADABLE = "{name} answered, but not in a shape Atlas can read."
RATE_LIMITED = ("{name} says Atlas is asking too often, or the account's limit is used up "
                "(error 429), even after waiting once. Nothing more was sent; try again later.")
RATE_LIMITED_LONG = ("{name} says Atlas is asking too often (error 429) and asked it to "
                     "wait {seconds} seconds, which is longer than Atlas waits. Nothing more "
                     "was sent; try again later.")


def no_key_words(p: Preset) -> str:
    return (f"No {p.company} API key is saved on this PC. To add one, run this one line in "
            f"PowerShell in Atlas's folder, then paste the key (it will not show): "
            + KEY_LINE.format(short=p.short) + f" - keys are made at {p.key_where}. Then set "
            f"a monthly money limit, for example $5: "
            + LIMIT_LINE.format(short=p.short, amount=5))


def status_words(status: int, p: Preset, model: str) -> str:
    name = p.name
    if status in (401, 403):
        return (f"{name} did not accept the key saved on this PC (error {status}). Check it "
                f"at {p.key_where} and save it again: " + KEY_LINE.format(short=p.short))
    if status == 402:
        return f"{name} says the account has no credit left (error 402). Nothing more was sent."
    if status == 404:
        if p.zero_retention:
            return (f"{name} has no provider for the model \"{model}\" that keeps nothing, or "
                    f"does not know it (error 404). Atlas only uses providers that keep "
                    f"nothing here. Pick another model with the {MODEL_KEY(p.id)} line under "
                    f"[chatbot] in jarvis-framework.toml, then restart Atlas.")
        return (f"{name} does not know the model \"{model}\" (error 404). Change it with the "
                f"{MODEL_KEY(p.id)} line under [chatbot] in jarvis-framework.toml, then "
                f"restart Atlas.")
    if status == 429:
        return RATE_LIMITED.format(name=name)
    if 500 <= status <= 599:
        return (f"{name} had a problem on its side (error {status}). Nothing more was sent; "
                f"try again later.")
    return f"{name} refused the message (error {status}). Nothing more was sent."


# ============================================================================
#   The registry
# ============================================================================

def ready_for(pid: str) -> str:
    """"" when a conversation can start; else why not, in plain words, with
    the one line that fixes it. Opens no socket."""
    p = PRESETS[pid]
    model, problem = model_for(pid)
    if problem:
        return f"{p.name} cannot be used: {problem}."
    if not model:
        return (f"{p.name} needs a model: add a {MODEL_KEY(pid)} line under [chatbot] in "
                f"jarvis-framework.toml, then restart Atlas.")
    saved = key_saved(pid)
    if saved is None:
        return CANNOT_READ.format(name=p.company)
    if not saved:
        return no_key_words(p)
    # No limit, no price, or this month's limit reached: not before a card.
    return money_problem(pid, model)


def _how(p: Preset, model: str) -> str:
    return (f"through its official API, model {model or '(not set)'}, with the "
            f"{p.company} key saved on this PC")


def _card_note(p: Preset) -> str:
    out = (f"Each message goes to {p.host} only, with your {p.company} key; the key is never "
           f"sent anywhere else, and a redirect is refused. Each message costs a little on "
           f"your {p.company} account: Atlas estimates the cost from the word-pieces "
           f"(tokens) {p.company} reports and its price list, and stops before a message "
           f"that could pass the monthly money limit you set on the PC. "
           + (f"It also asks {p.company} to keep each answer short enough to stay within "
              f"that limit. " if p.cap_field else
              f"Atlas cannot yet ask {p.company} to keep answers short (that setting could "
              f"not be checked), so it stops earlier instead. ")
           + f"What you send is kept under {p.company}'s own API terms.")
    if p.privacy:
        out += " " + p.privacy
    if p.note:
        out += " " + p.note
    return out


def _factory_for(pid: str):
    def make() -> CB.Adapter:
        model, problem = model_for(pid)
        if problem:
            raise ApiUnavailable(f"{PRESETS[pid].name} cannot be used: {problem}.", "model")
        return ApiChatbot(PRESETS[pid], model)
    return make


def _register(pid: str) -> None:
    p = PRESETS[pid]
    model = (_MODELS.get(pid) or ("", ""))[0] or p.model
    CB.register_adapter(CB.AdapterInfo(
        p.id, p.name, p.host, _factory_for(pid), built=True, kind=KIND,
        how=_how(p, model), card_note=_card_note(p),
        ready=lambda pid=pid: ready_for(pid), money=lambda pid=pid: money_view(pid)))


for _pid in PRESETS:
    _register(_pid)


def point_at(pid: str, base_url: str) -> Preset:
    """Tests only: the same preset, pointed at a fake provider."""
    PRESETS[pid] = replace(PRESETS[pid], base_url=base_url)
    _register(pid)
    return PRESETS[pid]


# ============================================================================
#   The cloud escalation lanes - the transport this code ALREADY has
# ============================================================================
#
# WHAT THIS ANSWERS (owner's decision, docs/ACCOUNT-KEYS-DESIGN.md section 5
# and part C, 2026-10-06). `/api/chat` on the PC answers a hard question
# locally by default and only offers the cloud when the owner says yes to
# that one question (`jarvis_router.choose()`). The lanes it offers were
# names read out of `litellm-proxy.yaml` - the config of a LiteLLM proxy
# that is not installed and never was - and the request for one of those
# lanes went to `JARVIS_URL` (OpenJarvis's own port), so the offer was
# literally unimplemented. `ollama-direct.patch` called that one place "the
# one place that needs a real answer".
#
# THE ANSWER: those lanes now go through the adapter family above - HTTPS to
# the service's own pinned host, the key from Windows Credential Manager
# only, the same monthly money limit, the same answer-length cap, the same
# redirect refusal. Nothing new was invented for it; the lane just names a
# service this module already has.
#
# THE MAPPING IS DECLARED, NOT INVENTED. A lane name is a label in
# jarvis-framework.toml's `degrade_chain`, so it has to keep meaning
# whatever the owner's file says. ONE is named here, and since 2026-10-27 that
# is the whole list: the owner's `litellm-proxy.yaml` used to offer three
# (`jarvis-escalate`, `jarvis-critic`, `jarvis-bulk`) and all three mapped to
# this one service, so the two extra names were a label and a model name and
# never a route. They are gone (`docs/DECISIONS.md`, 2026-10-27), and
# `jarvis_router.cloud_lanes()` refuses any other name, so an older config that
# still lists them cannot bring a second lane back.
#
# THE SERVICE IS THE OWNER'S CHOICE (2026-11-07). The table below is what a lane
# means when NO cloud provider has been chosen in the Presets menu - the owner's
# decision of 2026-10-06, DeepSeek. When one HAS been chosen (the file
# `cloud-choice.json`, read by `jarvis_presets.cloud_chosen()`), `lane_service()`
# sends to that service and its own model instead. That is the fix the
# options-understanding audit called B1: before it, picking Mistral in the
# Presets menu still sent the words to api.deepseek.com, while the Presets row,
# the approval card and `/api/reach` all named Mistral.
#
# IT FAILS CLOSED (2026-11-18, the owner's ruling). ONLY a name in CLOUD_LANES
# names a cloud service. The empty name is the local signal, and every other
# name this table does not know - an old `degrade_chain` entry, a local model's
# name, anything else a caller puts in the lane field - gets NO service and NO
# model from `lane_service()`. Until this ruling an unknown name fell to
# DEFAULT_LANE (or the chosen provider), so a lane field holding a local model's
# name could have sent a private turn to a cloud service. A name this module
# cannot place is answered on this PC; it is never treated as a cloud lane.
CLOUD_LANES = {
    # The fallback when no provider is chosen: DeepSeek, the owner's decision of
    # 2026-10-06. The model is this project's choice, not DeepSeek's: the
    # cheapest and fastest current one. `lane_service()` replaces both with the
    # chosen provider's own service and model as soon as one is recorded.
    "jarvis-escalate": ("deepseek_api", "deepseek-flash"),
}

#: (service, model) the PC's cloud default, for the empty lane name and for a
#: real lane while no provider is chosen: the chosen provider overrides it,
#: exactly as it does for the table. It is what `lane_status()` reports as its
#: fallback - NOT what an unknown lane name falls to (that gets no service at
#: all; `lane_service` fails closed, 2026-11-18). DeepSeek's cheap, current
#: model, the owner's 2026-10-06 choice.
DEFAULT_LANE = ("deepseek_api", "deepseek-flash")

#: Atlas Live's free cloud lane (jarvis_live_cloud.LIVE_LANE, 2026-12-19). Not
#: in CLOUD_LANES on purpose: it names no fixed service, `lane_service()`
#: resolves it to the next ready free service, and it is never DeepSeek.
LIVE_LANE = "jarvis-live-free"
#: The one service whose every request asks for zero data retention
#: (`provider.zdr`; chatbot conversations since 2026-12-19, chat questions and
#: Atlas Live's tool rounds since 2026-12-30 - see `with_zero_retention`).
ZDR_PRESET = "openrouter_api"

#: The most characters of one message the check assumes when a lane is asked
#: whether it can be used at all, before any message exists. Deliberately
#: larger than a usual question (jarvis_chatbot.MAX_GOAL_CHARS, the longest
#: goal either app can send): the point is to refuse a lane whose month is
#: nearly spent BEFORE a request is built around it, and to err toward
#: "cannot" rather than toward spending past the limit.
LANE_ASSUMED_CHARS = 20_000


def _chosen_service() -> tuple:
    """(service id, model) for the provider chosen in the Presets menu, or ().

    The id in `cloud-choice.json` IS one of this module's own `PRESETS` ids:
    `jarvis_presets.apply_cloud()` writes a key of this table, and
    `cloud_chosen()` refuses any name this module does not know. A short name
    ("mistral") is accepted as well, so a hand-edited file can never name a
    service this module does not have. The returned model is that preset's
    default; `lane_service()` lets the owner's own `[chatbot] <id>_model` line
    overrule it, exactly as it does for the fallback.

    The import is LAZY and inside the call: `jarvis_presets` reads this module
    back (its `_provider_ids()`), and this module stays importable in suites
    that carry no presets module at all. The file is read on EVERY call and
    never cached, so a new choice takes effect at once rather than at a restart.
    Opens no socket and touches no key - only that one small JSON file.
    """
    try:
        import jarvis_presets as P
        pid = str(P.cloud_chosen() or "")
    except Exception:                       # noqa: BLE001 - no presets module, no choice
        return ()
    if pid not in PRESETS:
        pid = BY_SHORT.get(pid, "")
    if not pid:
        return ()
    return pid, PRESETS[pid].model


def _owner_model_set(pid: str) -> bool:
    """Whether the owner's own `[chatbot] <id>_model` line is set. This is
    what decides whether a cloud lane keeps the model its lane means
    (jarvis-critic: the stronger one) or uses the model the owner typed for
    that whole service: an explicit choice always wins, and a lane's own
    model is a default, not a second opinion."""
    try:
        return CB._cfg().get(MODEL_KEY(pid)) is not None
    except Exception:
        return False


def _owner_model(pid: str, model: str) -> tuple:
    """(pid, model), with the owner's own `[chatbot] <id>_model` line winning
    over the lane's default. An explicit choice always wins; an unreadable line
    leaves the default in place rather than guessing."""
    if _owner_model_set(pid):
        try:
            chosen, problem = model_for(pid)
        except Exception:
            chosen, problem = "", "the model line could not be read"
        if chosen and not problem:
            return pid, chosen
    return pid, model


def _default_service() -> tuple:
    """(pid, model) the PC's cloud default: the provider chosen in the Presets
    menu, else DEFAULT_LANE, with the owner's own model line on top.

    This is what `lane_status()` reports as its fallback. It is NOT the answer
    for an unknown lane name - that gets no service at all, because
    `lane_service()` fails closed (2026-11-18)."""
    pid, model = _chosen_service() or DEFAULT_LANE
    return _owner_model(pid, model)


def lane_service(lane: str) -> tuple:
    """(service id, model) for a cloud lane name. Never raises.

    THE SERVICE IS THE OWNER'S CHOICE (2026-11-07). The Cloud row in the Presets
    menu writes `cloud-choice.json`; this reads it on every call, so a hard
    question goes to the provider the owner picked rather than to the one that
    happened to be written into the table. Without a recorded choice the table
    above is what a lane means, and the model is that preset's own default
    unless the owner's `[chatbot] <id>_model` line is set - an explicit choice
    always wins.

    FAIL CLOSED (2026-11-18, the owner's ruling). Only a name in CLOUD_LANES
    names a service. The empty name is the local signal, and a name the table
    does not know is not a cloud lane either: both answer ("", "") - no
    service, no model - so the caller answers on this PC. Until this ruling an
    unknown name fell back to DEFAULT_LANE (or the chosen provider), which
    meant a lane field holding a local model's name could have sent a private
    turn to a cloud service.

    Reads only that one small choice file; opens no socket and touches no key."""
    name = str(lane or "")
    # Atlas Live's free cloud brain (2026-12-19): its lane is resolved by
    # jarvis_live_cloud to the next ready FREE service and model, and never to
    # the provider chosen in Presets or an owner model line - the owner chose a
    # free brain for Live and said he will not pay per hour of talk.
    if name == LIVE_LANE:
        try:
            import jarvis_live_cloud as _lc
            pid, model = _lc.live_lane_service()
        except Exception:
            return "", ""
        return (pid, model) if pid in PRESETS and model else ("", "")
    if name not in CLOUD_LANES:
        return "", ""
    pid, model = CLOUD_LANES[name]
    chosen = _chosen_service()
    if chosen:
        pid, model = chosen
    return _owner_model(pid, model)


def cloud_lane(lane: str, *, chars: int = LANE_ASSUMED_CHARS, messages: int = 1) -> Optional[dict]:
    """How to send ONE cloud lane, or None when it cannot be sent.

    None means: no key is saved for the service behind it, or the model has
    no price, or this month's money limit is reached, or a message of `chars`
    characters could not be paid for. In every one of those cases the CALLER
    must not send anything to a cloud service - the lane is simply not
    available, and the caller answers locally instead (or says so). The
    reasons are the same plain sentences the rest of this module uses
    (`ready_for`, `money_check`), so nothing new has to be explained.

    The returned dict: pid, model, host, url (that service's own completions
    address - https, its own pinned host), cap (the answer-length cap to
    send, 0 for none) and why ("" when it can be used). Opens no socket and
    reads no message: only the chosen-provider file (which service the lane
    means), Credential Manager (whether a key is SAVED) and the money file.

    A lane name this module does not know is not a cloud lane at all, so it is
    None as well (fail closed, 2026-11-18): the caller answers on this PC
    rather than sending to any service."""
    pid, model = lane_service(lane)
    if not pid:
        return None                 # not a cloud lane: nothing may be sent
    p = PRESETS[pid]
    if not lane_speaks_chat(pid):
        return None                 # see LANE_NOT_CHAT: answered on this PC
    chars, messages = max(0, int(chars)), max(1, int(messages))
    why = ready_for(pid)
    cap = 0
    if not why and str(lane or "") != LIVE_LANE:
        # Live's free lane spends nothing (a free tier, or OpenRouter's free
        # models), so it has no price to check; every other lane is paid for.
        why, cap = money_check(pid, model, next_chars=chars, next_messages=messages)
    if why:
        return None
    return {"pid": pid, "model": model, "host": p.host,
            "url": p.base_url.rstrip("/") + "/chat/completions", "cap": int(cap), "why": ""}


def lane_key(lane: str) -> Optional[str]:
    """The key for the service behind a cloud lane, or None. Read ONLY when a
    request is actually being built, straight from Windows Credential
    Manager (rule 3: never logged, never written to disk in plain text,
    never sent anywhere but that service's own host)."""
    pid, _ = lane_service(lane)
    if not pid:
        return None                 # no cloud lane, so nothing to read a key for
    return _read_key(pid)


#: ONE request's resolved cloud lane, per THREAD. `jarvis_hud.py`'s Handler
#: object is made per request, but two different calls need the same answer:
#: the one that decides the address `_open` sends to, and the one that builds
#: that request's Authorization header a moment later. So `lane_state()` stores
#: what it resolved HERE, on the thread that asked, and `last_lane_state()`
#: reads it back. Never a module-wide name: two requests at once must never be
#: able to pick up each other's key (rule 3). A thread that never asked gets
#: `NO_LANE_STATE` - which is exactly what a local request must see.
_LANE_STATE = threading.local()

#: The answer for "no cloud lane here": no service, no model, no address, no
#: key, nothing to report. `lane_state("")` stores a copy of this, which is how
#: a caller says "this hop is the local one" - so a hop back down the degrade
#: chain can never leave an earlier cloud lane's key where the next request's
#: `_auth_headers` would find it and send it to Ollama.
NO_LANE_STATE = {"lane": "", "pid": "", "model": "", "host": "", "url": "",
                 "key": "", "cap": 0, "problem": ""}

#: Said when `cloud_lane` refuses a lane that `ready_for` did not refuse - the
#: one case left, a message large enough that this month's limit could not pay
#: for it. `ready_for`'s own sentences cover every other refusal.
LANE_NOT_PAID = ("The cloud lane cannot be paid for on this PC: the message could pass this "
                 "month's money limit for the service behind it. Raise the limit on the PC, "
                 "or ask something shorter.")

#: Said for a lane name this module does not know (fail closed, 2026-11-18). It
#: names no service, so the turn is answered on this PC and nothing is sent.
LANE_UNKNOWN = ('The lane "{lane}" is not one this PC knows, so nothing is sent to a cloud '
                'service; this answer stays on this PC.')

#: Said while the chosen service is spoken to another way than Chat
#: Completions (Claude's Messages API, 2026-12-26). A lane relays the Chat
#: Completions stream as it is, so it cannot go there: the turn is answered on
#: this PC, and cloud help, second opinions and chatbot conversations still go
#: to that service through ApiChatbot.
LANE_NOT_CHAT = ("{name} answers cloud help, second opinions and chatbot conversations, "
                 "but not the chat's quick cloud answers, so this answer stays on this PC. "
                 "Choosing one of the other cloud services in the Presets menu would send "
                 "it.")


def lane_speaks_chat(pid: str) -> bool:
    """Whether a cloud lane can be sent to this service: only a "chat"
    (Chat Completions) service can carry the relayed stream. Never raises."""
    p = PRESETS.get(str(pid or ""))
    return bool(p is not None and p.protocol == "chat")


def _lane_egress_refusal(lane: str, url: str) -> str:
    """The egress gate's sentence when the main chat may not send to this lane,
    else "". The only place the main chat's cloud address is handed out asks
    here first: Offline mode, a private chat, Lockdown, the router's own
    decision for this turn, and the month's money limit. A gate that cannot be
    loaded or asked is a refusal."""
    try:
        import jarvis_egress_gate as gate
        d = gate.check_egress("jarvis_chatbot_api", url, "", "chat_relay", chat_lane=lane)
    except Exception:
        return ("Nothing was sent: Atlas could not check whether this may leave this "
                "PC, so it kept it on this PC.")
    return "" if d.allowed else d.words


def lane_state(lane: str) -> dict:
    """Everything `jarvis_hud.py` needs to send ONE lane, resolved here.

    The answer, always a fresh dict: `lane` (as asked), `pid` (the service),
    `model` (the model the SERVICE is asked for, which is not the lane's name),
    `host` and `url` (that service's own pinned https address), `key` (that
    service's own key, or ""), `cap` (the answer-length cap to send, 0 for
    none) and `problem` - this module's own plain sentence for why the lane
    cannot be used right now, "" when it can.

    THE ONE CHECK (2026-12-25): an address and a key come back only when the
    egress gate (`jarvis_egress_gate.check_egress`) allows this lane right now.

    `url` is "" and `problem` is set whenever the lane must NOT be sent to a
    cloud service at all: no key is saved for the service behind it, the model
    has no price, this month's money limit is reached, or a message of the
    assumed size could not be paid for. The caller then answers on this PC.

    A lane name this module does not know is not a cloud lane: `url`, `key` and
    `model` stay empty, `problem` says so in plain words, and the caller answers
    on this PC (fail closed, 2026-11-18).

    An empty `lane` (the local one - this module never sees the local model's
    name) resolves to `NO_LANE_STATE`. It is stored, not just returned, so it
    CLEARS whatever this thread resolved for the request before it.

    The answer is remembered for this thread and read back by
    `last_lane_state()`, so the address and the key can never disagree, and no
    caller has to pass the key around. Opens no socket: the chosen-provider
    file (which service the lane means), Windows Credential Manager (whether a
    key is SAVED, then the key itself) and the money file only."""
    state = dict(NO_LANE_STATE)
    state["lane"] = str(lane or "")
    if state["lane"]:
        pid, model = lane_service(state["lane"])
        state["pid"], state["model"] = pid, model
        if not pid:
            # Fail closed (2026-11-18): a lane name this module does not know
            # names no service, so there is no address, no key and no model -
            # the caller answers on this PC.
            state["problem"] = LANE_UNKNOWN.format(lane=state["lane"])
        elif not lane_speaks_chat(pid):
            state["problem"] = LANE_NOT_CHAT.format(name=PRESETS[pid].name)
        else:
            how = cloud_lane(state["lane"])
            no = _lane_egress_refusal(state["lane"], how["url"]) if how else ""
            if no:
                # THE ONE CHECK (2026-12-25): no address and no key, so nothing
                # can be sent for this lane.
                state["problem"] = no
            elif how:
                state.update(model=how["model"], host=how["host"], url=how["url"],
                             cap=int(how.get("cap") or 0), key=lane_key(state["lane"]) or "")
            else:
                state["problem"] = ready_for(pid) or LANE_NOT_PAID
    _LANE_STATE.state = dict(state)
    return dict(state)


def last_lane_state() -> dict:
    """What `lane_state()` resolved for THIS thread, or `NO_LANE_STATE` when it
    was never asked (a local request, or a request that has not reached the
    chat turn). Always a fresh dict, so a caller cannot write into the stored
    copy; never raises and reads nothing."""
    return dict(getattr(_LANE_STATE, "state", NO_LANE_STATE))


def lane_status() -> dict:
    """What the PC can say about the cloud lanes without sending anything:
    the lane names, the service and model each one means, and whether each
    can be used right now. It also reports `default_pid`/`fallback_model`, the
    PC's cloud default (the chosen provider, else DEFAULT_LANE) - not what an
    unknown lane name resolves to, because an unknown name has no service at
    all (`lane_service` fails closed, 2026-11-18). Counts and names only -
    never a key, never a message. This is what "What Atlas can reach", the
    health light and the apps' own status read; it opens no socket."""
    lanes = []
    for lane in list(CLOUD_LANES) + [""]:
        if not lane:
            continue
        pid, model = lane_service(lane)
        why = ready_for(pid) or ("" if lane_speaks_chat(pid)
                                 else LANE_NOT_CHAT.format(name=PRESETS[pid].name))
        info = CB.ADAPTERS.get(pid)
        lanes.append({
            "lane": lane, "pid": pid, "model": model,
            "company": PRESETS[pid].company, "host": PRESETS[pid].host,
            "name": info.name if info is not None else PRESETS[pid].name,
            "ready": not why, "why": why,
            "money": money_view(pid),
        })
    # The fallback names the PC's cloud default - the chosen provider, else
    # DEFAULT_LANE - for the callers that show "which service would answer".
    # It is NOT what an unknown lane name resolves to: such a name gets no
    # service at all (`lane_service`, fail closed 2026-11-18).
    fallback_pid, fallback_model = _default_service()
    return {"available": True, "lanes": lanes,
            "ready": [r["lane"] for r in lanes if r["ready"]],
            "fallback_model": fallback_model,
            "default_pid": fallback_pid}


# ============================================================================
#   The owner's command line
# ============================================================================

USAGE = ("Atlas's chatbot API keys and money limits. Run in Atlas's folder, in "
         "PowerShell:\n"
         "  py -3 jarvis_chatbot_api.py key <service>          save a key (pasted at a "
         "hidden prompt)\n"
         "  py -3 jarvis_chatbot_api.py forget-key <service>   remove it\n"
         "  py -3 jarvis_chatbot_api.py status                 which keys and limits are set\n"
         "  py -3 jarvis_chatbot_api.py limit <service> <dollars>   at most this much a month "
         "(\"none\" removes it, and the service is then not used)\n"
         "  py -3 jarvis_chatbot_api.py price <service> <in> <out>  correct a price: dollars "
         "per million word-pieces (tokens) in, then out (\"default\" goes back)\n"
         "  py -3 jarvis_chatbot_api.py spent                  this month's spending, the "
         "limits and the price list\n"
         "Services: " + ", ".join(sorted(BY_SHORT)))


def _amount(raw: str) -> Optional[float]:
    """"5", "5.50" or "$5" as dollars; None when it is not a number."""
    t = str(raw or "").strip().lstrip("$").replace(",", "")
    try:
        v = float(t)
    except ValueError:
        return None
    return v if math.isfinite(v) else None


def verified_price(pid: str, model: str) -> str:
    """Where the DEFAULT price for this service and model came from, or ""
    when it was never checked. DeepSeek's two (and the legacy name billed at
    the Flash price) were read off DeepSeek's own price page; every other
    default is still the from-memory guess."""
    if pid == "deepseek_api" and model in ("deepseek-flash", "deepseek-v4-pro",
                                           "deepseek-chat"):
        return (f"checked against DeepSeek's own price page on "
                f"{DEEPSEEK_PRICES_READ}, worst case (peak, cache miss; off-peak is about "
                f"half): {PRESETS[pid].price_page}")
    if pid == "gemini_api" and model == "gemini-3.8-flash":
        return ("checked against Google's own price page on 2026-12-26, the higher price "
                f"from 2027-01-01: {PRESETS[pid].price_page}")
    return ""


def spent_lines() -> list:
    """What `spent` prints: per service, this month's estimate, the limit,
    and the price in use - each default price marked UNVERIFIED."""
    try:
        data = _load()
    except MoneyFileError as exc:
        return [_file_words(str(exc)) + ".", f"The file: {money_path()}"]
    lt = time.localtime(_now())
    out = [f"API spending in {MONTHS[lt.tm_mon - 1]} {lt.tm_year} (an estimate; the count "
           f"starts again on {next_month_words()}). Kept in {money_path()}."]
    for pid, p in PRESETS.items():
        model, problem = model_for(pid)
        limit = limit_of(pid, data)
        spent = spent_of(pid, data)
        pr = price_of(pid, model, data) if model else None
        if limit is None:
            lim = f"about {dollars(spent)} used, no limit set - so it is not used"
        else:
            lim = (f"about {dollars(spent)} of {dollars(limit)} used, about "
                   f"{dollars(max(0.0, limit - spent))} left")
        if pr is None:
            price = "none - set one before it can be used"
        elif pr[2] == "yours":
            price = f"${pr[0]:g} in, ${pr[1]:g} out per million word-pieces (your price)"
        else:
            checked = verified_price(pid, model)
            price = (f"${pr[0]:g} in, ${pr[1]:g} out per million word-pieces (default, "
                     + (checked if checked else
                        f"written {PRICES_WRITTEN}, UNVERIFIED - check {p.price_page}")
                     + ")")
        out.append(f"{p.short}: {p.name}, model {model or problem}: {lim}. Price: {price}. "
                   f"{cap_words(p)}")
    out.append("Prices change: check each against the company's price page and correct it "
               "with: " + PRICE_LINE.format(short="<service>"))
    return out


def cap_words(p: Preset) -> str:
    """How the limit is kept for one service, for `spent`: the answer-length
    cap and where its name was checked, and what hidden reasoning does."""
    if not p.cap_field:
        return (f"Answer length: NO CAP IS SENT - the name of that setting could not be "
                f"checked in {p.company}'s own documentation ({p.cap_source}). The only guard "
                f"is the check before each message, which assumes the longest answer "
                f"({MOST_REPLY_TOKENS:,} word-pieces) plus {REASONING_ROOM:,} for hidden "
                f"reasoning; a longer answer can still carry a month a little over.")
    out = (f"Answer length: capped with {p.cap_field} (at most {MOST_REPLY_TOKENS:,} "
           f"word-pieces, fewer as the month's limit nears; the name checked in "
           f"{p.cap_source}). ")
    if p.reasoning == "inside":
        return out + (f"{p.company}'s own words count hidden reasoning inside that cap, so the "
                      f"cap bounds the whole answer.")
    return out + (f"{p.company}'s own code does not say whether hidden reasoning counts inside "
                  f"that cap, so the check also keeps room for {REASONING_ROOM:,} word-pieces "
                  f"of it; longer hidden reasoning can still carry a month a little over.")


def _main(argv, *, ask_secret=None, out=print) -> int:
    if not argv:
        out(USAGE)
        return 2
    cmd = argv[0]
    if cmd in ("key", "forget-key"):
        if len(argv) != 2 or argv[1] not in BY_SHORT:
            out("Say which: " + ", ".join(sorted(BY_SHORT)) + ".")
            return 2
        pid = BY_SHORT[argv[1]]
        if cmd == "forget-key":
            r = forget_key(pid)
        else:
            if ask_secret is None:
                import getpass
                ask_secret = getpass.getpass
            value = ask_secret(f"Paste your {PRESETS[pid].company} API key (it will not "
                               f"show), then press Enter: ")
            r = save_key(pid, value or "")
        out(r.get("said") or f"Not saved: {r.get('error')}.")
        return 0 if r.get("ok") else 1
    if cmd == "status":
        for pid, p in PRESETS.items():
            k = key_saved(pid)
            model, problem = model_for(pid)
            try:
                limit = limit_of(pid)
            except MoneyFileError:
                limit = None
            out(f"{p.name} ({p.host}, model {model or problem}): "
                + ("key saved" if k else "no key" if k is False else "cannot be checked here")
                + (f", at most {dollars(limit)} a month" if limit is not None
                   else ", no money limit set"))
        return 0
    if cmd == "limit":
        if len(argv) != 3 or argv[1] not in BY_SHORT:
            out("Say which service and how many dollars a month, for example: "
                + LIMIT_LINE.format(short="openai", amount=5))
            return 2
        pid = BY_SHORT[argv[1]]
        if argv[2].strip().lower() == "none":
            r = set_limit(pid, None)
        else:
            amount = _amount(argv[2])
            if amount is None:
                out("Not set: the limit must be a number of dollars, for example 5 or 2.50.")
                return 1
            r = set_limit(pid, amount)
        out(r.get("said") or f"Not set: {r.get('error')}.")
        return 0 if r.get("ok") else 1
    if cmd == "price":
        if len(argv) not in (3, 4) or argv[1] not in BY_SHORT:
            out("Say which service and the two prices, for example: "
                "py -3 jarvis_chatbot_api.py price openai 0.25 2.00")
            return 2
        pid = BY_SHORT[argv[1]]
        model, problem = model_for(pid)
        if problem:
            out(f"Not set: {problem}.")
            return 1
        if len(argv) == 3 and argv[2].strip().lower() == "default":
            r = reset_price(pid, model)
        elif len(argv) == 4:
            pin, pout = _amount(argv[2]), _amount(argv[3])
            if pin is None or pout is None:
                out("Not set: each price must be a number of dollars per million "
                    "word-pieces, for example 0.25 and 2.00.")
                return 1
            r = set_price(pid, model, pin, pout)
        else:
            out("Say both prices (in, then out), or \"default\".")
            return 2
        out(r.get("said") or f"Not set: {r.get('error')}.")
        return 0 if r.get("ok") else 1
    if cmd == "spent":
        for line in spent_lines():
            out(line)
        return 0
    out(USAGE)
    return 2


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))
