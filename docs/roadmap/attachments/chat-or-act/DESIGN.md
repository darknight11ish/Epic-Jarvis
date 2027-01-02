# Chat only / Look only / Can act: design (2027-01-02)

Nothing is built. Pictures are beside this file: `1-two-way.png`, `2-three-levels.png`,
`3-switched-down.png`, `4-tidy-dashboard.png`, `5-setting-and-question.png`. Read from `origin/main` at `8c7fdee51`.

## Mark's choices (2027-01-02)

He answered "All of the above" to all three questions:

1. **Levels:** both switch styles are built; a setting picks which one shows. It starts on three levels.
2. **Plain commands** ("set a timer"): both behaviours exist; a setting picks. It starts on obeying the switch.
3. **Scheduled tasks:** Atlas asks each time you switch down: keep them running, or pause them.

Settled by me, to change if wrong: nothing scheduled means no question; until it is answered the tasks
keep running; "pause" includes reminders and alarms, and the question lists them; paused tasks resume on
Can act, and ones missed meanwhile are shown as missed, not run late. The two settings are changed by a
tap only, never by voice or by the AI model. On two-way, a saved Look only becomes Chat only.

## The one rule

The switch can only take abilities away. What Atlas may do is:
your tool switches, minus what the mode holds back, minus switched-off add-ons, minus this switch.
Approval cards, Lockdown, security levels and what asks first do not change.

**Can act is exactly today.** Names avoid "agentic", which means nothing to most people.

## What already exists

| Already there | What it does | Why it is not enough |
| --- | --- | --- |
| Tool switches (What asks first) | Turn single tools on or off | Many switches, not one tap |
| Modes' `tools_off` | A mode holds back groups of tools | The groups cover only 51 of 115 tools. Reminders, goals, projects, settings and more cannot be held back |
| Lockdown | Anything that leaves the PC asks first | Asks; does not stop Atlas acting |
| Temporary chat | Nothing is remembered | About memory, not acting |

Good news: model tools already pass through one place (`offered_tools` in `jarvis_agent.py`), the
same place modes use. The switch goes there too.

## Sceptic's list: where a lazy version would lie

1. **Plain commands skip the AI model.** "Set a timer", "add milk", notes and many others are done by
   `jarvis_quick.py` before any model is asked. Hiding tools does not touch them. Every one of its
   command kinds (about 660) must be marked with a level too, and an unmarked one counts as Can act.
   This is the largest part of the work.
2. **Some things arrive by other doors.** Plug-in program (MCP) tools, the two screen tools that ride on
   a turn, and the card that offers to switch a tool on for you. Each needs the same check.
3. **Things already set up keep acting** (scheduled tasks, watchers, the GitHub merge shortcut). A
   screen saying "Chat only" must say so.
4. **"Look only" is not "private".** Searching the web sends your words out (behind the same card as
   now), and reading email or a web page brings outside text into the chat.
5. **It can look broken.** Left on Chat only, Atlas seems to have forgotten how to do things. So the
   colour stays on the switch and chat box, and every refusal is written by code, not by the model.
6. **Chat only is not up to date.** No web search: answers come from what the model already knows.
7. **Each switch costs one slower reply** (the model re-reads the tool list). Not measured.

## How it behaves

| Thing | When you switch down |
| --- | --- |
| Where it lives | One setting on the PC, shown by both apps and on the Live screen |
| Going down | Instant: tap, typed or spoken |
| Going up | A tap or typed words, not voice. No card: it only returns what your switches already allow. Never by the AI model or text from a page or email |
| A card already waiting | The card stays. A yes does not run it while the level is too low; the level is checked again at the moment of running |
| A job in the middle of running | Stops before its next step that the level does not allow |
| One-job and one-hour GitHub windows, web-search approval | GitHub windows end (they do not come back). Web-search approval stays on Look only, ends on Chat only |
| Scheduled tasks, including ones approved ahead | Atlas asks: keep running (the screen says how many) or pause until Can act |
| Watchers, briefings, GitHub re-run and merge shortcuts | Same answer as scheduled tasks |
| Buttons you press yourself (Coming up, Settings) | Unchanged. The switch limits Atlas, not you |
| Stop, cancel, "no" on a card | Always work |
| Memory and learning | Unchanged; they have their own switches |
| Atlas Live, "Hey Atlas", talk button | Same level, checked at every tool call |
| Live errands already running | Keep going with only what the level allows |
| Cloud answers | Same limit whichever model answers. What may be sent to the cloud is not changed |
| Modes | The stricter wins. A mode never raises the level, and ending one never does |
| Scheduled modes | Cannot raise the level |
| Phone with the PC off / Just this phone | The phone's own timer, reminder and note follow its saved level; on reconnect the stricter one wins |
| Level file damaged | Reads as Chat only, and says so. Never set: Can act, as today |

## How Atlas knows, and says so

- One line at the end of each prompt names the level (the end, so the cached start stays the same).
- "What level are you on?" and "what can you do?" are answered by code, not the model.
- A blocked request gets a fixed sentence: "I'm on Chat only, so I didn't set that reminder." with a
  button to switch.
- The same for a mode holding a tool back, which keeps its own wording.

## The main screen redesign

Calm and Tidy dashboard (drawn by another session; picked and being built) both keep one chat box, so
the switch sits on the line directly above it in both. It adds no top-bar button. The waiting-card bar
sits above the switch. On the phone it is a centred row above the chat box. Build it after the redesign
lands, because both change `jarvis_hud.html`.

## Which level allows each tool

115 tools: 1 allowed on Chat only, 44 on Look only, all on Can act. This sorting is by each tool's description, not by running it. A new tool, or a plug-in or
MCP tool, counts as **Can act only** until someone marks it, and a test fails if a built-in tool is unmarked.

Judgement calls, all put on the stricter side: `run_data_script` and `check_records` run code;
`quiz_me` and `setup_quiz` save progress or stage a choice. A combined tool shows on Look only just
for its reading jobs.

| Tool | What it does (from its own description) | Chat only | Look only | Can act |
| --- | --- | --- | --- | --- |
| `stop_web_search_approval` | Stop this chat's web-search approval at once, with no card. | yes | yes | yes |
| `approve_web_search_for_conversation` | Ask the owner - with ONE approval card - to let web searches in this chat run without a card each time. | - | yes | yes |
| `atlas_abilities` | What Atlas is and can do on this PC now; read-only, no card. | - | yes | yes |
| `calculator` | Evaluate a plain arithmetic expression. | - | yes | yes |
| `calendar_read` | Read the owner's calendar events for the next N days. | - | yes | yes |
| `coming_up` | List the owner's timers, alarms, reminders and to-do list on this PC. | - | yes | yes |
| `conversation_find` | Find the owner's own kept conversations on this PC by words they were about or by day, or list the newest when neithe... | - | yes | yes |
| `conversation_open` | Open ONE kept conversation by the ID conversation_find gave, and read its messages so you can answer about them. | - | yes | yes |
| `email_check` | Read recent inbox messages: sender, subject, date, preview. | - | yes | yes |
| `feature_guide` | Answer questions about one of Atlas's own features from this tool's exact facts, never general knowledge. | - | yes | yes |
| `file_read` | Read a local text file. | - | yes | yes |
| `github_ci_status` | How CI went: the newest workflow run for a repository and branch, or for a pull request. | - | yes | yes |
| `github_list` | List ONE fixed thing on GitHub: your repositories ("repos"), a repository's pull requests ("pulls") or issues ("issue... | - | yes | yes |
| `github_pr_detail` | Read ONE pull request in full: its title, body, state, draft and mergeable flags, its head commit and base branch, an... | - | yes | yes |
| `github_pr_read` | Read pull requests and CI on `repo`; nothing on GitHub changes. | - | yes | yes |
| `github_pr_scan` | The pull request cockpit: list the open pull requests on one repository and say, for each one, whether it can be merg... | - | yes | yes |
| `github_read_file` | Read ONE file's text from a repository the saved GitHub token can see, at an optional branch or commit. | - | yes | yes |
| `github_search` | Check GitHub for an existing library for a coding idea, graded by maintenance and licence. | - | yes | yes |
| `goals_list` | List the owner's goals on this PC, each with its newest progress lines. | - | yes | yes |
| `home_read` | Read the state of named Home Assistant entities. | - | yes | yes |
| `memory_search` | Search the facts Atlas has learned about the owner. | - | yes | yes |
| `my_files` | Find and read the owner's own files, only in folders they listed. | - | yes | yes |
| `my_spending` | Add up or audit spending from a bank file in listed folders. | - | yes | yes |
| `notes_search` | Search the owner's own notes (Obsidian or Joplin). | - | yes | yes |
| `pack_inspect` | Scan ONE pack (a folder or a .zip on this PC) and answer what it is, what it would change, whether it is safe, and wh... | - | yes | yes |
| `pack_list` | List the skill packs this PC has: name, kind, version, where each came from, its hash, and whether it is installed, t... | - | yes | yes |
| `picture_look` | Look closer at the picture or screenshot the owner attached. | - | yes | yes |
| `plugin_list` | List Atlas's drop-in plugins: every plugin folder, whether it is on, and why it is off (switched off, failed to load,... | - | yes | yes |
| `point_on_screen` | Draw on the owner's screen: mark up to 4 named buttons or fields in the program they are using, numbered, each with a... | - | yes | yes |
| `product_check` | Check one Amazon product page's reviews for sponsored or incentive patterns. | - | yes | yes |
| `project_read` | Read one file's words - code, config or docs - from a folder you listed, or from one of your projects. | - | yes | yes |
| `read_web` | Read whole web pages. | - | yes | yes |
| `read_web_page` | Fetch ONE web page the owner named and return its readable words. | - | yes | yes |
| `read_web_pages` | Read up to THREE web pages (usually ones a web search found) to look into a question properly. | - | yes | yes |
| `refresh_abilities` | Re-read what Atlas can do and has right now, and say in one plain sentence what changed. | - | yes | yes |
| `retirement_whatif` | Retirement what-if from numbers the owner typed, in today's money; ages in years, returns in percent. | - | yes | yes |
| `review_changes` | Review a change on this PC before a push: the base and head commits, the line counts, files by area, and the risk fla... | - | yes | yes |
| `self_portrait` | Read what Atlas is made of on this PC right now: how many places (Settings cards and menus) it can open, how many set... | - | yes | yes |
| `show_visual` | Draws a card. | - | yes | yes |
| `skills_and_plugins` | Atlas's add-ons: skill packs (instructions from a folder or .zip) and plugins (code). | - | yes | yes |
| `story_look` | Look at the Story desk, where the owner records and writes family or made-up stories: its people, or one person's sto... | - | yes | yes |
| `vault_read` | Read the owner's Obsidian vault, read-only: `op` list (path, title, size), read (ONE note's text and the sha256 a wri... | - | yes | yes |
| `web_archive` | Get an OLD copy of a web page from the web archive: the owner asks what a page said before, or a page is gone and the... | - | yes | yes |
| `web_search` | Search the public web. | - | yes | yes |
| `android_app` | Build a real Android app in one of the owner's app projects, or put a built one on their phone (action "install"). | - | - | yes |
| `append_logseq_journal` | Add one entry to today's Logseq journal page. | - | - | yes |
| `append_obsidian_daily` | Add one entry to today's Obsidian daily note. | - | - | yes |
| `approval_policy` | Change what Atlas asks about, one named action at a time: whether it gets a card, needs two yeses, or needs Windows H... | - | - | yes |
| `browser_control` | Drive one browser tab by naming page elements (role and accessible name). | - | - | yes |
| `calendar_write` | Add, change or remove ONE event (Atlas or Google calendar). | - | - | yes |
| `cancel_scheduled` | Cancel ONE of the owner's timers, alarms, reminders or to-do items on this PC. | - | - | yes |
| `change_setting` | Call this tool when the owner asks you to change one of Atlas's own settings, in any words - do not ask first, just c... | - | - | yes |
| `check_records` | Check a change's records before a push and get READY or NEEDS-RECORDS: one changelog.d fragment, no CHANGELOG.md edit... | - | - | yes |
| `cloud_escalation` | Turn the standing cloud escalation switch on or off. | - | - | yes |
| `connect_account` | Raise ONE card that connects a calendar, GitHub or a mail mailbox (Gmail) to Atlas. | - | - | yes |
| `control_computer` | Click or type in another Windows program by naming its on-screen controls. | - | - | yes |
| `control_phone` | Tap, swipe, type, press a key or screenshot the owner's paired Android phone. | - | - | yes |
| `create_joplin_note` | Create one new note in Joplin. | - | - | yes |
| `draft_email` | Save one plain-text email draft to the owner's own Drafts folder. | - | - | yes |
| `edit_scheduled` | Change ONE existing timer, alarm, reminder or to-do: reschedule it, rename it, or pause/resume it - it edits the job ... | - | - | yes |
| `github_comment` | Post ONE comment on a GitHub issue or pull request, exactly as written. | - | - | yes |
| `github_create_repo` | Create ONE new, EMPTY repository on the owner's own GitHub account, with a name and optional description. | - | - | yes |
| `github_edit_pr` | Edit ONE pull request's or issue's title and/or body; the card shows the exact before and after. | - | - | yes |
| `github_fix_and_push` | Fix a failing pull request in a scratch copy on this PC, then push to its own branch. | - | - | yes |
| `github_issue_edit` | Change ONE existing issue on `repo`, on ONE card. | - | - | yes |
| `github_issue_labels` | Add and/or remove labels on ONE issue or pull request. | - | - | yes |
| `github_issue_state` | Close ONE issue on a repository, or reopen ONE closed issue - one issue per card, never in bulk and never a pull requ... | - | - | yes |
| `github_merge_pr` | Merge ONE pull request with a MERGE COMMIT, pinned to the exact 40-character head commit you pass. | - | - | yes |
| `github_mode` | Turn full GitHub mode on or off. | - | - | yes |
| `github_open_issue` | Open ONE new issue on a repository, with a title and an optional body. | - | - | yes |
| `github_open_pr` | Open ONE pull request for a new branch. | - | - | yes |
| `github_plan` | One card for a GitHub job of 2+ writes. | - | - | yes |
| `github_pr_review` | Post ONE review on a pull request: either a plain comment ("COMMENT") or a request for changes ("REQUEST_CHANGES"). | - | - | yes |
| `github_rerun_workflow` | Ask GitHub to run an existing workflow run AGAIN. | - | - | yes |
| `github_workflow` | Do ONE thing to ONE existing workflow run: "cancel" a run that is still going, or "rerun_failed" to run only the jobs... | - | - | yes |
| `goal_add` | Add one goal, in the owner's own words, on this PC. | - | - | yes |
| `goal_change` | Change the owner's goals, in their own words. | - | - | yes |
| `goal_done` | Mark one of the owner's goals as done. | - | - | yes |
| `goal_progress` | Record one progress line on one of the owner's goals. | - | - | yes |
| `home_control` | Call a Home Assistant service on one entity or up to 10 in entity_ids. | - | - | yes |
| `notes_app_add` | Add `text` to the owner's notes app; only adds, never edits or deletes. | - | - | yes |
| `pack_install` | Install ONE skill pack from a folder or a .zip on this PC. | - | - | yes |
| `pack_remove` | Remove ONE skill pack by the name pack_list shows. | - | - | yes |
| `phone_apps` | Manage which apps Atlas may open on the owner's phone. | - | - | yes |
| `plugin_switch` | Turn ONE drop-in plugin on or off by name, exactly as plugin_list shows it. | - | - | yes |
| `project_checkpoint_reflect` | Write one checkpoint or lesson about a project into its event log, in the owner's or Atlas's own words. | - | - | yes |
| `project_create` | Create ONE project on this PC, in the owner's own words: a name, coding or life, and - only when they said them - the... | - | - | yes |
| `project_decompose_plan` | Propose a plan for ONE project and save it on one approval card. | - | - | yes |
| `project_export_obsidian_hub` | Write ONE read-only Markdown copy of a project into the owner's Obsidian vault, behind its one edit_vault_note card. | - | - | yes |
| `project_plan` | The owner's projects, in their own words; never sets a date or runs anything. | - | - | yes |
| `project_seed_plan` | Import the plan the owner already has: goal steps from their goals and open items from each project's work list, as p... | - | - | yes |
| `propose_plan` | Propose a short plan (up to 8 steps) using your other tools, shown as ONE approval card. | - | - | yes |
| `protect_from_jarvis` | The owner's Protected from Atlas list: folders, files and programs Atlas may not touch. | - | - | yes |
| `quiz_me` | Quiz the owner one question at a time. | - | - | yes |
| `rea_investigate` | Reverse-engineer, debug, patch or instrument one local program, app or phone with the local REA toolkit. | - | - | yes |
| `run_data_script` | Run a small Python script for data or maths: add up a CSV, an average, a percentage, a chart. | - | - | yes |
| `send_email` | Send one plain-text email from the owner's account. | - | - | yes |
| `send_file_to_phone` | Send ONE file from the owner's own listed folders to their phone app. | - | - | yes |
| `send_message` | Send ONE message to a listed Slack channel, or hand ONE reply to a listed phone app. | - | - | yes |
| `send_text_message` | Send ONE text message from the owner's phone to one of their contacts. | - | - | yes |
| `set_reminder` | Set a reminder or alarm on this PC, once or repeating. | - | - | yes |
| `set_timer` | Start a countdown timer on this PC. | - | - | yes |
| `setup_quiz` | Explain the owner's Personalize Atlas quiz and stage a choice in it. | - | - | yes |
| `shell_exec` | Run one shell command on this machine and return its output. | - | - | yes |
| `snooze_scheduled` | Snooze ONE of the owner's timers, alarms or reminders that already went off (including one missed hours ago), by 10 m... | - | - | yes |
| `story_add` | Add a person, idea or note to the Story desk, in the owner's words only. | - | - | yes |
| `tidy_inbox` | Archive, star, mark read or trash emails in the owner's inbox. | - | - | yes |
| `todo_add` | Add one item to the owner's to-do list on this PC, or to one of their named lists ("shopping", "work"). | - | - | yes |
| `todo_done` | Mark one item on the owner's to-do list as done. | - | - | yes |
| `vault_delete` | Move notes out of the owner's Obsidian vault, under ONE approval card that names every note: delete (paths: one to tw... | - | - | yes |
| `vault_write` | Change ONE place in the owner's vault: `op` create, append, edit, tag, rename, move, copy. | - | - | yes |
| `work_item_add` | Add ONE work item to a project on this PC, in the owner's own words. | - | - | yes |
| `work_item_link_dependency` | Record ONE typed link between two work items: blocks, parent_child, related or discovered_from. | - | - | yes |
| `work_item_update_status` | Move ONE work item between backlog, ready, in_progress, done and cancelled. | - | - | yes |
| `work_items` | A project's work items, in the owner's own words; never sets a date. | - | - | yes |

## Building it later

PC: the level file and route, the check in `offered_tools` and again where a tool runs, the command
marks in `jarvis_quick.py`, the refusal lines, the self-knowledge entry, `docs/JARVIS-API.md`,
`docs/ARCHITECTURE.md`. Apps: the switch on PC chat box, widget bar and phone, and the Live screen.
Tests: every tool and command marked; each level refuses what it should; switching down mid-job stops it.
