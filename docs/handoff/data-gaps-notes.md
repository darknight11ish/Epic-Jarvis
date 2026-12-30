# E. The skeptic's check of audits A, B, C and D

Read of `origin/main` = f9457cd4, 30 Dec 2026, plus the diffs of open pull requests 2688-2701. Nothing in the repo was changed, no real service was contacted, no phone or Windows PC was used.
**Ran** = I ran the function here with the network blocked. **Read** = I followed the code from the button or sentence to the send. **Not checked** = said so.
Paths are in `backend/` unless named. `quick` = `jarvis_quick.py`.

## 0. Verdict in short

- The audits are mostly right. The five most serious claims all hold up, but several Lockdown gaps are **already fixed in open PR 2698**, and a few claims were too strong.
- No path was found that sends saved memory, email, files or passwords to a cloud AI company without a card. I did not find a counter-example to that claim either.
- New problems the four audits missed: the phone's cloud card shows only the **first 160 characters** of a question while up to 2,000 are sent; there is a **second copy** of the false "stays on this PC" sentence; GitHub can be read by a plain sentence even with every GitHub tool switched off.

## 1. Priority claims

| # | Claim | Verdict | Evidence |
|---|---|---|---|
| 1 | "Anything not on this list stays on this PC" is false | **CONFIRMED, and wider** | `jarvis_reach.py:83`; `KINDS` (l.1751-1783) has 31 rows and none for parking, news, AI news, watches, Google Calendar sign-in, Google Tasks, Slack, flight prices, privacy removal, model and tool-update checks, app updates, Wi-Fi test, extra backups, Live's cloud brain. **Missed:** the chat answer to "what are you connected to" has its own copy of the sentence at `quick:46611`. Both apps have copies (`reach.js:32`, `Reach.kt:42`). Fix all four. No open PR touches it. |
| 2 | OpenRouter "keeping nothing" is not asked for on main chat or Live | **CONFIRMED** | Ran `cloud_request_body` for OpenRouter: the body holds messages and a length limit, no `provider.zdr`. The caller (`ollama-direct.patch`) adds only model and length. Live's tool request (`jarvis_live_cloud_tools.py:314-345`) adds none. Only `ApiChatbot._request` does (`jarvis_chatbot_api.py:1807`). The label "OpenRouter, keeping nothing (zero data retention)" (`jarvis_cloud_kinds.py:157`) is shown as the route for debugging and planning, which are chat questions, so it is a false promise there. For **code review through its own card** it is not the main-chat path, so the label is not shown false there. |
| 3 | "Find me an app" ignores Lockdown and never asks | **CONFIRMED** | Ran it with Lockdown on and a health-related request: three searches went to the search provider, no card. Whole chain read: `quick:58111` -> `jarvis_app_finder.answer` -> `jarvis_search.run(approved=True)`; `run()` checks offline and the web-search switch, not Lockdown. No patch guards the caller. **PR 2698 does not fix it, and its new test would not notice** (it lists modules that open a connection themselves; the app finder borrows `jarvis_search`). It does respect: private chat, "ask before every search", web search off, offline. |
| 4 | "What left this PC" stops if the answer-style plug-in is switched off | **CONFIRMED, slightly overstated** | The only start is `jarvis_answer_style.py:552-560`, loaded from `plugins/ready/answer-style`, whose description never mentions the record. Two softenings: it takes effect at the next start, and the page's own address goes too, so the page shows a "not available" state, not an empty "nothing left" list. The recording gap is real. |
| 5 | The phone cloud card understates who may get the question | **CONFIRMED** | `PhoneCloud.kt:438`: "Groq sees these words and nothing else". `PhoneCloudBackup.answer` (l.325-342) tries the next service on "too busy", a refused key **or any other failure**, on the same yes. The answer line names only the last one. A service that refused the key still received the words. |
| 6 | "No cloud model ever sees them" (screenshots) fails on "Just this phone" | **CONFIRMED in code** | `ScreenshotStore.carries` has exactly one caller, the paired path (`JarvisRuntime.kt:14996`). `cloudAloneMay` (2223) and `CloudPermit.check` do not call it, so there is no later safety net. Also reachable by typing "ask the cloud". Needs the owner to retype the words and have the cloud on. |

## 2. Other claims in A (AI and search)

| Claim | Verdict | Note |
|---|---|---|
| G2 default searches missing from "What left this PC" | **CONFIRMED** | The record drops this PC's own address, and SearXNG lives there. DuckDuckGo missing: **not proven** (library not inspected). |
| G3 chatbot website windows missing | **CONFIRMED** | Separate browser program. The list under the page does not name it. |
| G4 chat cloud card does not name the company | **CONFIRMED** | `index.html:1378`, `jarvis_hud.html:8850`, `CloudCheck.kt:33`. Fair point: "What Atlas can reach" does name the host. |
| G6 filed under the wrong feature name | **NOT PROVEN** | Plausible from the code; the real label needs a look on the PC. Keep it off the page. |
| G7 Exa, Tavily, Brave always refuse | **CONFIRMED** | `jarvis_search._egress_refusal` makes no claim for an exception, and the gate refuses hosts it has no money settings for. |
| G8 screenshot promise does not cover default searches | **CONFIRMED** | `_send(local=True)` skips the gate. The module's own text says "every ... web search". |
| G9 Gemini voice | **CONFIRMED, not live** | Leave out of the page until connected. |
| G10 "Yes, every question" is wrong | **OVERSTATED** | The label is wrong for "yes for this session". The sentence under it does mention the standing switch. The exact words are shown before each send except inside a session yes. |
| G10 deep research not re-checked for Lockdown | **CONFIRMED but small** | Each stage has its own card, so nothing leaves unasked. |
| Offline mode "blocks every Python connection" | **CONFIRMED** | With one nuance: searches pass through this PC's own address, so it is the explicit check in `run()` that stops them, and it is there. |

## 3. Claims in B (tools)

**Lockdown gaps: what survives**

| Path | Now | After PR 2698 |
|---|---|---|
| Find me an app | gap | **still a gap** |
| Google Calendar reads ("am I free", "what's on", the calendar page) | gap (`list_events` has no check; `quick:2109, 23507`) | **still a gap**; the PR's test marks it covered by `calendar_read`, which is only true for the other calendar reader. Wrong in the test. |
| Google Tasks reads | gap (`quick:63134`) | **still a gap**, and absent from the test's list |
| Checking if an account works | gap, but only when he asks "is my ... connected?" | still a gap |
| "Check for new models" button | gap | still a gap |
| "Is there an update?" in chat | gap (nothing of his is sent) | still a gap; the PR writes it down as known |
| First-time memory-search and voice-check model downloads | gap | still a gap |
| Backups to extra places | gap (a file copy; its own yes came first) | still a gap |
| Web-search test (choosing a provider; sends the word "wikipedia") | gap, harmless | still a gap |
| GitHub library search, repository/topic watch, PR check watch, PR worker's reads, flight prices, privacy-removal list and mailbox check, the open email watch connection | gap | **fixed by 2698** |

So "One tap stops anything leaving your PC without asking" and "Everything that would leave this PC asks you first" (`jarvis_asks_first.py:4745, 4760`) are false today and **stay false after 2698** unless the first rows above are fixed too. PR 2693 (screen-read titles) and the other open PRs change no outbound path.

| Other claim | Verdict | Note |
|---|---|---|
| "Accounts page live checks" contact the service again | **OVERSTATED** | The Accounts page uses `probe=False`: no contact. Contact happens when he asks in chat. |
| Offline mode misses indirect commands | **CONFIRMED** (ran) | `powershell -c "iwr"`, `cmd /c curl`, `python -c`, `ssh`, `docker run` pass; also `gradlew`. The command still needs its own card. |
| Ledger never written; card text stored but not shown | Not re-checked in full; nothing contradicted it | |
| Parking sends a typed place with no card | **CONFIRMED** | Lockdown and offline do stop it. |
| Weekly model check has no caller; steering probe has no caller | The probe is installed as a "source" when flight prices are on (`jarvis_price_sources.py:918`), but I found nothing that runs the sources. **CONFIRMED as not run.** | |
| Slack, email, forms, shell always card | **CONFIRMED** by the tier file and `approved=True` call sites I read | |
| Shipped tool list | None of email, calendar, GitHub, browser, shell is on as shipped. **CONFIRMED** from `[tools] enabled`. |

## 4. Claims in C (desktop)

| Claim | Verdict | Note |
|---|---|---|
| Only GitHub is contacted by the app itself | **CONFIRMED** | Every other Rust client points to the backend or Ollama. Its helper programs also reach PyPI in an old-style update. |
| Update check on by default, no question | **CONFIRMED** | |
| Installing ignores offline mode | **CONFIRMED** | `offline_mode` is used in one place only, the check (`update.rs:524`). |
| Automatic backend finish can fetch from GitHub | **CONFIRMED** | Only after an update he pressed, once per mismatch. |
| Labelled links hide their address | **CONFIRMED** | `markdown.js:97-104`; one click needed. |
| Backup codes copied the ordinary way | **CONFIRMED** | `backup-settings.js:903, 922`. Leaves the PC only if Windows clipboard sync is on. |
| "Nothing private leaves your PC" in the installer | **CONFIRMED false as an absolute** | `tauri.conf.json:87`. |
| Name look-up leak from a link merely shown | **UNPROVEN** | Audit C says so. Not a fact for the page. |

## 5. Claims in D (phone)

| Claim | Verdict | Note |
|---|---|---|
| Three kinds of internet place only | **CONFIRMED** for the app's own code | No other client, socket or web view found. Two closed libraries not inspected. |
| Phone keeps no list of its own sends | **CONFIRMED** | The chat answer names the service. |
| Pasted words not held back when paired | **CONFIRMED** | `cloudMayOffer` never looks at how the words arrived; the lone-phone path does. |
| Lockdown on the phone is a memory | **CONFIRMED** | `notePcLockdown` |
| No Lockdown check for updates and downloads | **CONFIRMED** | Phone Offline covers them. |

## 6. Paths and faults all four missed

1. **The phone cloud card shows only the first 160 characters** (`question.trim().take(160)`, `PhoneCloud.kt:439`, `PhoneOnlyCloud.kt:77`; drawn at `HomeScreen.kt:7625`), with no "..." and no count, but up to 2,000 are sent. He cannot see all he approves. The PC's card shows it all. **Worth fixing first on the phone.**
2. **GitHub by plain sentence.** "What pull requests are open?" and "is main green?" go straight to GitHub with his token, no card, even though every GitHub tool ships off (`quick:30977-31059`). Needs a saved token. Lockdown stops it (it checks the tier first), offline stops it.
3. **Building an Android app** runs Gradle, which downloads from services.gradle.org, dl.google.com and repo.maven.apache.org and runs other people's build code. Card each time, and the card says so. Not in "What left this PC"; offline mode does not recognise `gradlew`.
4. **Mini agents' web work.** Search words on card one, page addresses on card two. Refused under Lockdown. Audit A covered only their cloud help.
5. **PC play queue** opens Spotify, YouTube or Tidal with his search words, without a card; later items open by themselves (`jarvis_play_queue.py:494`). B mentioned only opening links in general.
6. **Product price tracking can also run a web search** of the product name each look, through SearXNG even if another provider is chosen (`jarvis_price_watch.py:442`). His card says so. Lockdown and offline stop it.
7. **Choosing or testing a search provider** sends the word "wikipedia". No card.
8. **PR 2698's new safety test has blind spots**: it cannot see a feature that borrows another module's connection (find me an app), and it lists Google Calendar as covered when its main reader is not.

## 7. What the page must not say

- Not "nothing leaves", "everything asks" or "anything not listed stays". Suggested: "These are the ways out we know of. Programs Atlas starts, and web pages you open, make their own connections."
- Not that Lockdown or Offline "stops everything". Show what each stops, row by row.
- Not "zero data retention" for chat or Live until it is really requested.
- Say plainly that no list today records the exact words sent, apart from chatbot transcripts in History.

---

# Corrected facts for the page

How to read it. **Asks first**: does a card or question come before it leaves. **Offline** = the PC's offline mode. **Lockdown** = the PC's Lockdown, on today's `main`; "(2698)" means fixed once that pull request is merged and installed. **Logged**: "place only" = "What left this PC" shows time, feature, website and size, never the words. "Off" = off or not set up as shipped.

## A. On as shipped (can happen without setting anything up)

| What | Goes to | What is sent | Why | Asks first | Offline | Lockdown | Logged |
|---|---|---|---|---|---|---|---|
| Web search in chat | SearXNG on this PC, which passes the words to search engines (needs SearXNG running); or the provider he chose | Search words the PC's own model wrote; his town for "near me" | To answer with current facts | No for an ordinary question. Yes if private things could slip in, or "ask every time" is on | Stops it | Asks | **No** with the default provider |
| Opening the top 2 results | Those websites | The page address | Better answers | No | Stops it | Stops it | Place only |
| Find me an app | Same search provider | What he said the app should do (3 searches) | To find apps | **No** | Stops it | **Not stopped** | No with the default provider |
| Parking prices | OpenStreetMap's two services, Seattle's map service | The place he typed, then a map point | To answer the question | **No** | Stops it | Stops it | Place only |
| Wi-Fi test | Microsoft's connection-test page | Nothing but a connection | To notice and repair broken Wi-Fi | No | Stops it | Stops it | Place only |
| "Is there an update?" in chat | GitHub | Nothing of his | To answer | No | Stops it | Not stopped | Place only |
| New-model check button | Hugging Face, Ollama, GitHub | Fixed public questions | To suggest models | His press | Stops it | Not stopped | Place only |
| Missing memory-search or voice-check model | Hugging Face | The model's name | A one-time download | **No** | Stops it | Not stopped | Place only |
| Desktop app update check | GitHub | Nothing of his | New versions | No; has a switch | Stops it | Not stopped | No (desktop log at most) |
| Phone app update check | GitHub | Nothing of his | New versions | No; has a switch | PC offline (as last heard) and Phone Offline stop it | Not stopped | No |

Every website also sees this PC's or phone's internet address.

## B. Cloud AI (all off as shipped)

| What | Goes to | What is sent | Asks first | Offline | Lockdown | Logged |
|---|---|---|---|---|---|---|
| One chat question to a cloud model | The company he chose | The newest question and a fixed instruction. No history, memory, files or pictures | Yes, showing the whole question, but the card does not name the company. "Yes for this session" lasts 2 hours without showing each one | Stops it | Stops it | Place only; question in chat history |
| Chatbot conversation by API, or with his ChatGPT plan | That company | The goal, follow-ups Atlas writes, that conversation so far | One card for the whole conversation; follow-ups do not ask | Stops it | Stops it | **Full transcript** in History; place |
| Chatbot conversation on its website | That website | Same, typed into the page | One card | Stops it | Stops it | Transcript in History; **not** in "What left this PC" |
| Atlas Live, free cloud brain | Groq or OpenRouter's free models | His spoken question as text, not sound | Each time, once per session, or never: his setting | Stops it | Stops it | Place only; chat history |
| ...when the cloud asks for tools | Same | Also results of web, sums, timers and reminders. Email and file results only if he turns that on | Ordinary results: no. Email or file results: a card with the exact text every time | Stops it | Stops it | Place only |
| Grade this better; cloud code review; mini agents' cloud help | The named company | The quiz answers; the cleaned-up code change; the piece of the job | Card every time with the words | Stops it | Stops it | Place only |

OpenRouter is asked to keep nothing for chatbot conversations, but **not** for chat questions or Live.
Voice, wake word, reading pictures and making pictures stay on the PC. No path was found that sends them to a cloud AI.

## C. His accounts (off until set up)

| What | Goes to | What is sent | Asks first | Offline | Lockdown | Logged |
|---|---|---|---|---|---|---|
| Read email, briefing's mail count, "tell me when X emails" | His mail server | Sign-in and search | No for reading; one card per watch | Stops it | Asks or stops (an open watch connection closes at once with 2698) | Place only |
| Send, draft or tidy email | His mail server | The message; or which mails to move | Card every time | Stops it | Asks | Place; count |
| Calendar by private link or CalDAV | His calendar server | Sign-in or secret link, dates | No | Stops it | Asks, through the tool or briefing | Place only |
| Google Calendar and Google Tasks, reading | Google | Access key, dates | **No** | Stops it | **Not stopped** | Place only |
| Google Calendar and Tasks, changing | Google | Title, time, place, notes | Card every time | Stops it | Asks | Place only |
| "Is my ... connected?" | That service | That account's own key | No, he asked | Stops it | Not stopped | Place only |
| GitHub, reading (a plain question works even with the GitHub tools off) | GitHub | His GitHub key, project name | No | Stops it | Asks | Place only |
| GitHub library search | GitHub | A few words about the idea, and his key if saved | No | Stops it | Not stopped (2698 fixes it) | Place only |
| GitHub, changing anything | GitHub | The text or code, in his name | Card every time, apart from three shortcuts he can turn on | Stops it | Asks; shortcuts stop | Place only; a code push is **not** listed |
| GitHub watches and the pull request worker | GitHub | His key, project, topic words | One card, then by themselves | Stops it | Merging stops; reading does not (2698 fixes it) | Place only; checks run through the `gh` program are not listed |
| Slack message | Slack | The message | Card every time | Stops it | Asks | Place only |
| Privacy removal | Data brokers, through Gmail | **Name, home address, phone, email** | One card per batch | Stops it | Asks. Reading replies and the broker list: not stopped (2698 fixes it) | Place; count |
| Smart home | His own Home Assistant | Device and command | Reading no; control yes | Allowed, home network | Asks | Place only |
| Phone "doorbell" for cards | A server he chooses | A fixed line, never the content | No, once set up | Stops it unless the server is private | Stops it | Place only |

## D. Web, watches and downloads (off or only when asked)

| What | Goes to | What is sent | Asks first | Offline | Lockdown | Logged |
|---|---|---|---|---|---|---|
| Read a web page, old page, job page, YouTube captions | That site, archive.org or YouTube | The address | Card each | Stops it | Asks | Place only |
| Deep research; mini agents' web work | Search provider, then pages | Words, then page addresses | Two cards | Pauses or stops | Refuses to start | Pages only |
| Overnight, bedtime research | Search provider | The words on the card | One card, then unattended | Stops it | Stops it | No with the default provider |
| News, AI news | Sites he added or approved | The address | One card per source, then none | Stops it | Stops it | Place only |
| "Tell me when" and price watches | That site; the search provider for searches | Address or product words, repeatedly | One card per watch | Stops it | Stops it | Place only; searches no |
| Flight prices | Google Flights | Route, dates, cabin. **Looks like an ordinary Chrome browser** | One card to switch on | Stops it | Not stopped (2698 fixes it) | Place only |
| Weather behind the face | Open-Meteo | Location rounded to about 11 km | One card | Stops it | Stops it | Place only |
| Tool and Ollama update checks | PyPI, crates.io, GitHub, Ollama | Names of the parts and models installed | Once, then not again | Stops it | Asks or stops | Place only; `pip` no |
| Download a model, skill or tool update | Ollama, Hugging Face, ClawHub, GitHub, PyPI | The name | Card each | Pauses or stops | Asks | Models and `pip`: no |
| Building an Android app | Gradle, Google and Maven | Nothing of his is meant to go, but it runs other people's build code | Card each | **Not recognised** | Its usual card | No |
| Installing an Atlas update | GitHub, sometimes PyPI | Nothing of his | His press | **Not stopped once an update was found** | Not stopped | Update log only |

## E. Programs Atlas can drive (off as shipped; anything could leave)

| What | What can leave | Asks first | Offline | Lockdown | Logged |
|---|---|---|---|---|---|
| Atlas's own browser, product check, support chats | What is typed into the site | Card with the steps; a second one before a form or an offer is accepted | Stops it | Asks | Not listed; card kept |
| A command on this PC | Anything the command does | Card every time, showing it | **Only simple ones** (git, curl, pip...) | Asks | Not listed; card kept |
| Plug-in programs | Whatever the program decides | Card to add or change one, and per use | Uses refused; a running one may carry on | Asks | Not listed |
| Extra backup places | One encrypted file, to a cloud folder, USB stick or second PC | One card per place, then daily | Not stopped | Not stopped | Not listed |
| Opening links or music in his own browser or player | The address or search words | His tap or sentence; queued music opens by itself | Not stopped | Not stopped | Not listed |

## F. The phone

| What | Goes to | What is sent | Asks first | What stops it | Logged |
|---|---|---|---|---|---|
| Everything in normal use | His own PC, over Tailscale, Meshnet or his home network | Chat, voice clips, photos, files he sends | - | Not an internet send | - |
| Free cloud when the PC is off (off as shipped) | Groq, then Cerebras, then OpenRouter: **up to three on one yes** | His question, up to 2,000 characters | Card per question, naming only the first and showing **only the first 160 characters**; or a 2-hour yes | Phone Offline; Lockdown as last heard | No; the answer names who replied |
| Free cloud on "Just this phone" (off as shipped) | Same | His question; with "Cloud first" also up to 6 earlier cloud messages | "Ask each time": card. "Cloud first": **no card** | Phone Offline | Same |
| Model downloads | Hugging Face, or a link he pastes | The address | His tap | Phone Offline | No |
| App update download | GitHub | Nothing of his | His press | Phone Offline | No |
| Text messages | His mobile network | The words and number | Card on the PC | Not stopped by Phone Offline | A receipt on the PC, without the words |
| Share, links, play queue, calendar and other apps | The app he picks | What he shares or searches | His tap or sentence; queued items open by themselves | Not stopped | No |

## Not known, so do not claim it either way
What Windows, WebView2, Ollama, Docker, SearXNG, Android, the keyboard and Google's own parts send by themselves; what each cloud company keeps; whether DuckDuckGo searches show in the list; whether a link merely shown on the PC triggers a name look-up; what his own changed settings are.
