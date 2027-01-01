"""The words on an approval card, in one place: its title, its short summary,
its label, its button order, and what Atlas SAYS about a card during a spoken
question.

    import jarvis_card_words as W
    W.title_for("switch_model")   # "Atlas wants to switch to a different AI model"
    W.summary_for("switch_model") # "Atlas wants to switch to a different AI model."

THE SHORT SUMMARY AND "EXPLAIN MORE" (the owner, 2026-10-09): "for approval
cards, there should be a more simple summary, with an explain more button that
expands the approval card total word length and explains the details more. and
approval card preferences such as this should be changeable in the settings."
So every action has a SHORT row here (`SUMMARY`, read by `summary_for`), the
card shows that until the owner opens it, and the whole card - the exact line
or value being changed, why it matters, what saying no does - is what the
control reveals. Both apps word it from this one place. The preference itself
lives in `jarvis_card_summary.py`, not here: this module stays pure words.

WHY A TABLE. The notice's title (approval-notice.patch, `notice_for`) used
to be the gate's action name with its underscores taken out: "Atlas wants
to switch model", "Atlas wants to learning enable", "Atlas wants to models
create". The Atlas bar and the widget showed the bare code name
(`switch_model`), the widget under "APPROVAL REQUIRED". The creativity audit
(docs/creativity-2026-09-25/experience.md, finding 1) found the one screen
that matters most speaking three dialects. So every action the gate can ask
about has a plain phrase here, written by us, and `notice_for` reads it. The
phone and the PC both show `notice.title`, so both show these words.

SAFE ON A LOCK SCREEN, AS BEFORE. `title_for` reads the action NAME and
nothing else - never `detail`, `prompt` or `raised`. Every word it returns is
in this file. An action with no phrase here still gets a readable title
(`FALLBACK`), built from its name; backend/test_card_words.py fails when an
action the gate knows has no phrase, so the fallback is for an action added
on the owner's PC that this repository has never seen.

WHAT THE APPS SHOW, IN ONE ORDER (docs/ARCHITECTURE.md §3, "One card on
every screen"): the label (`KICKER`), the title, then the rest of the card,
with Deny on the left and Approve on the right (`BUTTONS`) - in the Atlas
bar, the widget, the HUD page and the phone's card alike.

VOICE. When a spoken question ends up waiting on a card, Atlas says so
(`VOICE["waiting"]`), and once the card is answered or runs out of time it
says what happened (`VOICE[<outcome>]`, the gate's own outcome words:
approved, denied, timed_out). Fixed sentences, never the model's words and
never anything from the card, so they are safe to say aloud in any room.
There is no approving by voice and there never will be: the voice check
cannot tell a recording from the owner (CLAUDE.md), so a "yes" said aloud
answers nothing. These lines only say where the card is.

tools/gen_card_words_cases.py writes all of this into one file both apps'
tests read, so the two cannot drift apart.

Standard library only. No I/O.
"""
from __future__ import annotations

import json

import re
from typing import Optional

#: What Atlas wants to do, finishing the sentence "Atlas wants to ...".
#: Keyed on the gate's action names: jarvis_gate._RISK, [autonomy.tiers] in
#: jarvis-framework.toml, and the actions the shipped modules ask under.
#: Plain words for someone who does not know the code. Lower case, no full
#: stop - it is the end of a sentence that starts elsewhere.
TITLES = {
    # --- email and calendar
    "send_email": "send an email",
    "draft_email": "write an email draft",
    "tidy_inbox": "tidy your inbox (archive, star, mark read or trash)",
    "email_read": "read your email",
    "read_calendar": "read your calendar",
    "calendar_read": "read your calendar",
    "edit_calendar_event": "change an event in your calendar",
    "delete_calendar_event": "delete an event from your calendar",
    # The Google Calendar sign-in's ONE write action (2026-10-28,
    # jarvis_google_calendar.ACTION_WRITE): creating, changing or deleting one
    # event, each on its own card. Added at the 2026-10-28 integration merge -
    # the module shipped without a phrase here, and test_card_words.py caught it.
    "google_calendar_write": "add, change or delete an event in your Google Calendar",
    # Google Tasks' one write action (2026-12-10, jarvis_google_tasks.ACTION_WRITE).
    "google_tasks_write": "add a task to your Google Tasks, or tick one off",
    # --- files, commands, the computer and the phone
    "read_files_readonly": "read files on this PC",
    # M7 (2026-10-18): a sandbox run that reads the files the caller listed is
    # decided under this action and raises its own card.
    "sandbox_file_run": "run a small script that reads the files you listed",
    "delete_file": "delete a file",
    "run_shell_on_host": "run a command on this PC",
    "control_computer": "use the mouse and keyboard on this PC",
    "control_phone": "tap and type on your phone",
    "run_plan": "run the safe steps of an approved plan",
    "control_browser": "work a web page for you in a browser",
    # Trust levels for the phone (2026-12-12): not gate actions - two lines of
    # [autonomy.tiers] the agent reads - but each is a row and a switch on the
    # "What asks first" page, so each needs its plain title.
    "phone_everyday": "open an app you named, or press a media key, on your phone",
    "phone_screen_read": "read the screen of a phone app you named",
    "computer_read_named": "read a window you named on this PC",
    "browser_read_named": "open and read a website you named",
    "app_notes": "remember how to use an app on your phone",
    "spend_money": "spend money",
    "post_to_external_service": "post to an outside service",
    "open_public_tunnel": "open this PC to the internet",
    # --- the web
    "web_research": "search GitHub",
    "research_authenticated": "search GitHub signed in as you",
    "search_the_web": "search the web",
    # The conversation-scoped web-search approval (jarvis_agent.py; the owner's
    # ask of 2026-11-01). The title is the ONE card that stops a card being
    # raised for every search in a chat; the stop beside it is the instant
    # revocation, which raises no card at all but still needs its words for the
    # notification a row with no card can send.
    "grant_web_search_conversation": "let web searches in this chat stop asking",
    "revoke_web_search_grant": "ask before every web search in this chat again",
    # jarvis_chatbot.py: ONE card per conversation with an AI chatbot (not routed yet)
    "chatbot_session": "hold a conversation with an AI chatbot for you",
    # jarvis_chatbot_limits.py (2026-10-06): raising a monthly API limit is a
    # loosening, so it raises ONE card plus Windows Hello; lowering one,
    # removing one, correcting a price and resetting one tighten or correct, so
    # they need no card at all. Two names for one direction of travel, because
    # the owner-check attaches Windows Hello to the action, not the direction.
    "raise_api_limit": "raise a chatbot's monthly spending limit",
    "lower_api_limit": "lower a chatbot's monthly spending limit",
    # jarvis_chatbot_terms.py (2026-12-26): only switching the warning OFF
    # asks; switching it back on never does.
    "chatbot_terms_warning_off": "stop showing the terms warning on chatbot cards",
    # jarvis_arbiter.py (2026-10-08): the interruption budget. ONE name, for the
    # raise only - turning the budget DOWN asks nothing and needs no card, so it
    # has no action for a card to be worded for. The card says how many times a
    # day Atlas may speak up, because that is the number the owner is agreeing
    # to, not "interruptions" in the abstract.
    "raise_attention_budget": "let Atlas interrupt you more often",
    # jarvis_limits.py (2026-10-08): the limits and frequencies the owner can
    # change, ONE name for every one of them - the card's own words carry which
    # limit and how far. Only the RAISE is named, because turning a number DOWN
    # asks nothing and needs no card; the card itself says the limit and both
    # numbers ("How long you can undo: change it from 24 to 168...").
    "raise_a_limit": "let Atlas do more, for longer, or more often",
    # The ONE limit whose loosening goes the OTHER way (jarvis_limits.py, the
    # owner's decision of 2026-10-08): LOWERING the voice check's bar means more
    # clips count as the owner's voice, so a lowering is the change that asks.
    # `raise_a_limit` would be a lie over that card, and this row needs its own
    # name for the same reason the chatbot limits have two ("raise_api_limit" /
    # "lower_api_limit"): the owner-check attaches Windows Hello to the action
    # NAME, not to a direction. Making the bar stricter asks nothing at all, so
    # there is no action for that direction to be worded for.
    "lower_the_voice_check_bar": "lower the bar for your voice check",
    # jarvis_support.py (2026-09-28): ONE card per support chat, and ONE per offer
    "support_chat": "chat with a company's customer support for you",
    "support_offer": "accept an offer from customer support in your name",
    # jarvis_youtube.py (2026-09-30): ONE card per YouTube link, caption text only
    "youtube_captions_read": "fetch the caption text of a YouTube video",
    # jarvis_quiz_cloud.py (2026-09-30): ONE card per "grade this better" request
    "quiz_cloud_grade": "send a quiz to a cloud AI service to be graded better",
    # jarvis_cloud_review.py (2026-12-18): ONE card per bounded cloud review of
    # a complex or risky change; the card shows every byte sent, findings only.
    "cloud_review": "send a redacted change to DeepSeek for one review",
    # jarvis_skill_import.py (2026-12-19): ONE card before this PC downloads ONE
    # named skill from ClawHub or the official Hermes skills to scan it.
    "skill_market_fetch": "download one skill from an outside market to check it",
    # jarvis_model_disk.py (2026-12-21): ONE card naming every model it deletes.
    "remove_model": "remove a model from this PC",
    "move_model": "move a model to another drive",
    # jarvis_ollama_update.py (2026-12-21): ONE card per update.
    "update_ollama": "update Ollama, the program that runs your local models",
    # jarvis_live_gemini.py (2026-12-19): ONE card before Gemini's free Live
    # voice hears a Live session; the card says what goes and to whom.
    "live_cloud_voice": "send what you say in this Live session to Google's Gemini",
    # jarvis_live_cloud_tools.py (2026-12-19): ONE card per tool result that
    # would go to Live's free cloud brain; the card shows exactly that text.
    "live_cloud_tool_result": "send one tool's result to Live's free cloud brain",
    "stop_asking_before_every_web_search": "stop asking before every web search",
    "web_search_enable": "turn web search back on",
    # --- notes
    "read_joplin_note": "read a note in Joplin",
    "create_joplin_note": "add a note in Joplin",
    "edit_joplin_note": "change a note in Joplin",
    "delete_joplin_note": "delete a note in Joplin",
    "read_logseq_page": "read a page in Logseq",
    "append_logseq_journal": "add to today's Logseq journal",
    "create_logseq_page": "make a new page in Logseq",
    "edit_logseq_page": "change a page in Logseq",
    "delete_logseq_page": "delete a page in Logseq",
    "append_obsidian_daily": "add to today's Obsidian daily note",
    "write_notes_after_outside_text": "write to your notes after reading outside text",
    "notes_search": "search your notes",
    "wiki_update": "write pages in the Atlas Wiki",
    # --- the smart home
    "home_read": "check your smart home",
    "home_control": "change something in your home",
    # --- news feeds and "tell me when this page changes" (2026-09-27)
    "news_read": "read a news feed you added",
    "page_read": "fetch a web page you're watching",
    # jarvis_readpage.py (2026-10-05): ONE card per address the owner hands
    # over, then that one page's words are read out. Its own name, not
    # "page_read" above: that one is the watch's per-look fetch.
    "read_web_page": "read a web page out loud",
    "job_page_read": "read one job page to check it",
    # jarvis_webarchive.py: ONE card per old copy looked up.
    "web_archive": "look up an old web page copy",
    "deep_research_search": "search the web for a research report",
    "deep_research_read": "read web pages for a research report",
    "overnight_research": "search the web tonight for one question",
    "bedtime_work": "work on your tasks while you are away",
    "helpers_start": "start mini agents on one long job",
    "helpers_start_web": "start mini agents and search the web",
    "helpers_read": "read web pages for your mini agents",
    "helpers_cloud_help": "ask the cloud to help one mini agent",
    "payments_enable": "allow a way to pay, or raise the cap",
    "purchase_page_read": "read a shop page to get a purchase ready",
    "purchase_approve": "approve one purchase",
    # jarvis_readpages.py (2026-12-02): ONE card for up to three pages a search
    # found, then each page's words are read.
    "read_web_pages": "read up to three web pages",
    # jarvis_product_check.py (2026-11-04): ONE card per Amazon product page,
    # then that page is read in the owner's own signed-in browser and the
    # reasons report is built. Its own name, not "read_web_page": that one
    # fetches a page out loud, this one reads a product's reviews.
    "product_check": "read a product page in your own browser",
    # --- GitHub watches in "tell me when" (2026-09-28)
    "github_read": "check GitHub for a \"tell me when\"",
    # --- your own GitHub, on demand (2026-11-03, the owner's "Read + actions").
    # A DIFFERENT action from `github_read` just above, which is the scheduled
    # look a watch makes: these are looks the model asks for, each one sending
    # the owner's token out, so each one is its own card. The three actions say
    # what they will do; none of them can merge, push, commit, delete or close.
    "github_inspect": "read your GitHub",
    "github_comment": "post a comment on GitHub",
    "github_open_issue": "open an issue on GitHub",
    "github_rerun_workflow": "run a GitHub workflow again",
    # The one CREATE (2026-11-09, the owner's "create a repository called
    # Fitness Band"): one new, empty repository on his own account. Its own
    # title, because "open a GitHub issue" is a different action.
    "github_create_repo": "create a new repository on your GitHub",
    # The two 2026-11-10 actions (the owner's "Everything at once"). Each says
    # exactly what it changes: "merge a pull request" is not "read your GitHub",
    # and "push a fix" is not "post a comment".
    "github_merge_pr": "merge a pull request with a merge commit",
    "github_fix_and_push": "push a fix to a pull request's own branch",
    # Wave 16B (2026-11-10): the fix tool's "write" stage changes ONE file inside
    # that isolated copy ON THIS PC. Its own phrase, never "push a fix": this
    # card sends nothing anywhere and nothing on GitHub changes.
    "github_fix_write": "write one file in a pull request's fix copy",
    # The 2026-11-10 22:30 ruling's Step 2 (full parity): five more carded
    # writes. Each title says exactly what that card changes, so no two of them
    # can read as the same action.
    "github_open_pr": "open a pull request for a new branch",
    "github_workflow": "cancel or re-run a workflow run",
    "github_issue_labels": "change the labels on an issue",
    "github_edit_pr": "edit a pull request's title or body",
    "github_pr_review": "post a pull request review, never an approval",
    "github_issue_state": "close or reopen one issue",
    # Full GitHub mode (2026-11-25): the ONE card that offers the twenty tools,
    # lets a GitHub-shaped question reach the cloud and removes the per-file fix
    # card in one chat. Its own title, because it is a loosening in the same
    # family as change_approval_policy, not a single tool being offered.
    "github_mode": "turn on full GitHub mode",
    "github_plan": "approve all the GitHub writes for one job",
    "github_trusted_mode": "trust Atlas with GitHub for one hour",
    "github_search_run": "search GitHub",
    "github_search_run_authenticated": "search GitHub signed in as you",
    "check_records": "check repository records before a push",
    "review_changes": "review code changes before a push",
    # --- models and graphics cards
    "browse_model_catalog": "look up AI models online",
    "download_model": "download an AI model",
    "model_compare_run": "compare your AI models on this PC",
    "model_test_run": "test one AI model: speed, a quiz and tools",
    # Locking or unlocking one of the private files on this PC (2026-12-11).
    "lock_private_file": "lock or unlock one of your private files",
    "switch_model": "switch to a different AI model",
    "rollback_model": "go back to the AI model you had before",
    "models_create": "make a tuned copy of an AI model",
    "second_card_enable": "start using the second graphics card",
    "second_card_browser_enable": "turn on browser control, which works real web pages",
    "second_card_combined_enable": "run one bigger model across both graphics cards",
    "second_card_third_assign": "move a second-card feature onto a third graphics card",
    # Which card everyday chat runs on (owner's decision, 2026-10-05): one
    # approval card to pin it, immediate to go back to leaving it to Ollama.
    "chat_card_pin": "pin everyday chat to one graphics card",
    "screen_picture_enable": "let it read pictures of your screen (slow, uses your main chip)",
    "screen_history_on": "keep a searchable history of the words on your screen",
    "usage_history_on": "keep usage history (numbers only, no words)",
    "obscura_enable": "read web pages with a browser that has no window (Obscura)",
    "browser_form_submit": "send a form you were shown on a website",
    "big_model_enable": "start the big model for background jobs",
    # --- its own settings and code
    "change_own_config": "change one of its settings",
    # One setting going ahead without asking, or (2026-09-28) Lockdown off:
    # both are this one card (jarvis_asks_first.py), so the words cover both.
    "loosen_what_asks_first": "loosen what asks first",
    "change_approval_policy": "stop asking so much about one thing",
    "enable_reading_tool": "offer a tool to the AI model",
    "check_tool_updates": "check online for tool updates",
    "modify_own_code": "change its own code",
    "desktop_update": "update Atlas itself - the backend first, then this app",
    "power_manage": "change its power mode (Active, Quiet or Standby)",
    "schedule_repeat": "set up something that repeats",
    # --- a reminder's own action (2026-10-27, reminder-actions.patch): the ONE
    # card a reminder that asks to RUN something raises, at the moment it goes
    # off. It says what it is - the reminder the owner set asked, and only a yes
    # does it.
    "schedule_action": "do what a reminder asked for",
    # `todo_add` is the cardless action the four goals tools resolve under
    # (jarvis_agent.GOAL_GATE_ACTION, 2026-11-02), the same row SUMMARY carries
    # - this table and that one cover exactly the same actions.
    "todo_add": "add to your to-do list",
    # --- memory, learning and chat history
    "learning_enable": "turn on learning",
    "learning_auto_enable": "turn on automatic learning",
    "learning_sensitive_enable": "also learn sensitive topics automatically",
    # 2026-11-02: "Save facts even when Atlas had to reword them" - the ONE
    # check it relaxes is "not in your own words", and the card says so.
    "learning_paraphrase_enable": "save facts in Atlas's own words",
    "learning_suggestions_enable": "count sent suggestions as your words",
    "history_enable": "keep your chat history",
    "memory_manage": "change what it remembers",
    # jarvis_topics.py (2026-09-30): turning a private topic back on, and the
    # other loosenings of topic controls
    "topic_loosen": "turn a private topic back on, or let it learn or be used again",
    # jarvis_referee.py (2026-09-30): "This looks done - tick it?"
    "referee_tick": "tick a goal step whose number reached its target",
    # jarvis_tag_suggest.py (2026-09-30): overnight suggested tags
    "chat_tags_suggest_on": "let it read a few of your old chats at night to suggest tags",
    # jarvis_chat_notes.py (2026-12-26): topic notes from saved chats
    "chat_notes_on": "keep topic notes from your saved chats",
    # jarvis_mail_notes.py (2026-12-26): notes about new email
    "email_notes_on": "keep short notes on your new email",
    "chat_tag_suggest": "file one chat under a tag it suggests",
    # jarvis_forget_range.py (2026-09-28): ONE card for a whole time frame
    "memory_forget_range": "forget what it learned and delete chats from the days you chose",
    # jarvis_self_portrait.py (2026-11-03): deliberately NOT a Forget-a-time-frame
    # relative - ONE kept conversation from this PC, after ONE card that names it
    # (title and message count) and says the facts it taught are kept.
    "conversation_clear": "delete one conversation from this PC",
    # jarvis_history_purge.py (2026-11-04, the owner's own request): a whole date
    # range after TWO yeses and a Windows Hello / phone fingerprint ticket. It
    # raises no card of its own; this phrase is the card's own line, and the
    # "What asks first" page uses ROW_TITLES in jarvis_asks_first.py for the
    # longer version. Kept under 80 characters, which is what title_for may
    # produce (t_each_title_is_a_phrase_somebody_wrote).
    "history_purge": "delete the chats from the days you chose",
    "user_profile_manage": "change your profile",
    # --- voices
    "custom_voice": "keep or use a custom voice",
    "better_voice_enable": "turn on the better custom voice",
    # --- notifications
    "watch_notifications_enable": "let your notifications show on a smartwatch too",
    "phone_notifications_read": "start reading notifications from apps you choose on your phone",
    # --- the captcha hand-off (jarvis_handoff_mode.py, the owner's decision of
    # 2026-10-08): keeping the live picture of one of the owner's own browser
    # windows on offer for the full 15 minutes instead of about a minute.
    "handoff_keep_offering": "keep the phone's live view on offer for 15 minutes",
    # --- what a captcha does about its browser window (jarvis_handoff_front.py,
    # the owner's decision of 2026-10-09): bringing that one stuck window to
    # the front instead of leaving it exactly where it is.
    "handoff_bring_to_front": "bring the stuck browser window to the front",
    # --- the owner's uncensored opt-ins, BOTH halves (jarvis_optin_models.py,
    # the owner's OWN decision of 2026-10-10, Decision 5): one clearly-labelled
    # choice for fiction and role-play, and the abliterated models already on
    # this PC offered as choices with no new download. Two separate switches,
    # both off by default, and turning either one ON is ONE card.
    "uncensored_models_enable": "offer the uncensored AI models already on this PC",
    "fiction_roleplay_enable": "turn on a separate lane for fiction and role-play",
    # --- Docker (jarvis_docker.py, the owner's request of 2026-10-09,
    # docs/DOCKER-INTEGRATION-DESIGN.md): the containers on Atlas's OWN list,
    # and start/stop for one. The words are the module's own: `card_text()` asks
    # "Start <name> on this PC?" / "Stop <name> on this PC?", and `WORDS["detail"]`
    # says "the containers it uses on this PC". A start gives Atlas more, so it
    # is tier "ask" and always raises ONE card; a stop gives it less and is
    # expected to be instant, but it still goes through the gate and takes tier
    # "ask" on a fresh install (unknown_action_tier), so it needs a phrase too.
    "docker_service_start": "start one of the containers it uses on this PC",
    "docker_service_stop": "stop one of the containers it uses on this PC",
    "docker_autostart_on": "start web search by itself when it is needed",
    # --- backups
    "restore_backup": "restore from a backup, replacing what it knows now",
    # --- devices (jarvis_devices.py, docs/PAIRING-DESIGN.md, 2026-09-28)
    "pair_device": "connect a new device",
    "unretire_shared_key": "let the old shared key work from other devices again",
    # phase 2 (docs/PAIRING-DESIGN.md section 11). A title is built from the
    # action's name only, never the payload, so the phone's name is on the
    # card's text instead.
    "register_approval_key": "let a phone approve risky actions with its fingerprint or PIN",
    # Cleaning up the device list (Gemini's ruling 5.6, 2026-11-21): ONE card
    # per cleanup, and the card's own text lists the rows that would go. The
    # phrase says what goes, never how many - the number is the payload.
    "devices_cleanup": "clean up duplicate or inactive devices",
    # --- the app builder (docs/APP-BUILDER-DESIGN.md)
    "app_merge_change": "add its change to one of your apps",
    # The app builder's last two steps (2026-10-30, the owner's question "can
    # jarvis build android apps? that i can sideload into my phone?"). Each is
    # ONE card, and the card's own text carries the exact command and folder.
    "app_build_android": "build its Android app with Gradle",
    "app_install_android": "put that app on your phone",
    # --- action receipts (2026-10-14): putting one recorded change back
    "undo_action": "put back a change it made",
    # --- the blind credential vault (2026-10-14): keeping ONE secret under a
    # name, in Windows Credential Manager. Without a row here the fallback
    # builds the title from the action's own name - 'Atlas wants your OK for
    # "vault put"' - on the one card whose whole job is to be understood.
    "vault_put": "keep a secret for you",
    # --- a Notion export into an Obsidian vault (2026-10-16): the import
    # writes a new tree of the owner's own files into a vault, so it asks
    # first. Without a row here the fallback builds the title from the
    # action's own name - 'Atlas wants your OK for "import notion
    # export"' - on a card whose whole job is to be understood.
    "import_notion_export": "bring your Notion export into your vault",
    # --- the Phase-2 Obsidian vault organizer (2026-10-20): ONE card for the
    # whole batch, after a plan the owner has already seen.
    "organize_obsidian_vault": "organize your Obsidian vault with tags and Maps of Content",
    # "Send a file to the phone" (2026-10-31, the owner's ask; Gemini Q7).
    "send_file_to_phone": "send a file from your PC to your phone",
    # The chat calendar tool (2026-12-26): one event, one card.
    "calendar_write": "add, change or remove an event on your Atlas calendar",
    # The Story desk from chat (2026-12-26): one addition, one card.
    "story_add": "add a person, an idea or a note to your Story desk",
    "story_look": "look at your Story desk",
    # "Protected from Atlas" (jarvis_protection.py, 2026-10-31): adding an
    # entry, and removing one (which is loosening, so it asks too).
    "protect_item": "protect a folder, file or program from Atlas",
    "unprotect_item": "stop protecting something from Atlas",
    # The Obsidian notes editor (jarvis_notes_edit.py, 2026-10-31; the owner's
    # "the whole vault, both apps"): one save replaces the WHOLE text of one
    # note in his own vault, so it asks every time.
    "edit_vault_note": "change a note in your Obsidian vault",
    # Deleting notes (jarvis_notes_edit.py, 2026-11-23; the owner's "delete
    # obsidian notes, even multiple at a time. but it will always require a card
    # with fingerprint or windows hello confirmation"). One to twenty notes
    # leave the vault for its own .trash folder, and the card names every one of
    # them; this line is what the Windows Hello prompt is titled from, so the
    # action could not be approved at all without it.
    "delete_vault_notes": "delete notes from your Obsidian vault",
    # Emptying the vault's own .trash folder (jarvis_notes_edit.py, 2026-11-25;
    # the owner's "full control ... with deletions requiring a card of
    # approval"). This is the ONE note action that really destroys bytes: the
    # files are unlinked, there is no Undo and no File Guardian copy (the trash
    # IS the copy), so the words say "for good" - a Windows Hello prompt titled
    # from this line must not read like the reversible delete above it.
    "empty_vault_trash": "empty your Obsidian vault's .trash folder for good",
    # --- picture conversion (jarvis_image_convert.py, 2026-11-18): ONE card per
    # file written - pictures into one PDF, or one picture into another format.
    "convert_images": "make a PDF from pictures, or change a picture's format",
    # --- helpers and anything else a tool asks for
    # A saved website login, the first time it is used on its site
    # (jarvis_web_tasks.py part 2, 2026-12-20). ONE card per site, ever.
    "use_site_login": "type the login you saved for a website",
    # Paying with a card the website saved (jarvis_web_tasks.py part 5,
    # 2026-12-20). ONE card per payment, showing the total.
    "browser_pay_saved_card": "pay on a website with the card it saved",
    "agent_spawn": "start a helper task",
    "agent_kill": "stop a helper task",
    "execute_pending_actions": "run actions it has lined up",
    "unclassified_tool": "use a tool it has no plain name for",
    # --- the storage self-cleanup (jarvis_storage_health.py, 2026-11-03)
    # ONE card per cleanup of Atlas's own temporary files; the card lists every
    # path, so the words say only the kind of thing being cleared. #1116 carried
    # a placeholder entry for this same action, which was a second key in this
    # dict; the merge keeps this one (the feature owner's words) and drops it.
    "storage_cleanup": "clear Atlas's temporary files",
    "file_cleanup_recycle": "move old pictures to the Recycle Bin",
    # --- recording a phone call (jarvis_call_notes.py, 2026-11-04)
    # ONE card when the owner's own keyword starts a recording: the phone
    # records through its microphone with the call on speaker, and the words
    # say only that kind of thing - never a transcript, a name or a path.
    "record_call": "record a call or a meeting",
    # --- deleting one recorded call (jarvis_call_notes.py, 2026-11-05; the
    # privacy audit's D4). ONE card, ON THE PC, for removing that recording's
    # audio, transcript and receipt; its full words say the Obsidian note stays
    # and that it cannot be undone.
    "delete_call_recording": "delete a recorded call",
    # --- hands-free mode (2026-11-04, the owner's own request; jarvis_handsfree.py)
    # A text message, read out and approved like any other card. The contact and
    # the exact message are on the card (its detail), never in these words: this
    # title is also spoken aloud and shown on a lock screen.
    "send_text_message": "send a text message from your phone",
    # A message in Slack or a phone app (2026-12-10): where it goes and the whole
    # text are on the card's detail, never in this title.
    "send_message": "send a message in Slack or a phone app",
    # The one card that turns the mode on. Its body says what changes.
    "handsfree_enable": "turn on hands-free mode",
    # --- a document sent from the owner's phone (jarvis_upload.py, 2026-11-05;
    # the plugin folder plugins/ready/upload). ONE card per file, raised before
    # a byte is written, and the card names the file, its size and the folder's
    # name - never a path and never a byte of it.
    "receive_uploaded_document": "save a document your phone sent",
    # Connecting a MAILBOX (jarvis_connect_account.py's Gmail row, DEF-096,
    # 2026-11-25): ONE card takes the address and an app password and saves them
    # in Credential Manager. The title is spoken and drawn on a lock screen, so
    # it names the account, never the provider's product name.
    "connect_mail": "connect your mail account",
    # An account connected from the phone, signed with its fingerprint.
    "connect_account": "connect an account",
    # The price and flight radar's ONE switch (2026-11-27): one card to turn it
    # on, instant to turn it off.
    "price_radar_enable": "turn on the price radar",
    # The product check's ONE switch (2026-12-03).
    "product_check_enable": "turn on the product check",
    "pr_worker_enable": "turn on the pull request worker",
    # Making a new spreadsheet, document or slide file (2026-12-09).
    "office_create_file": "make a new spreadsheet, document or slide file",
    # Turning a recording into a new transcript file beside it (2026-12-12).
    "recording_transcript_write": "turn a recording into a transcript file",
    # Putting the Python packages back to before the last tool update (2026-12-13).
    "tool_update_undo": "undo the last tool update",
    # Atlas's trash bin (2026-12-13).
    "trash_delete_for_good": "delete things in Atlas's trash for good",
    "trash_keep_shorter": "keep things in Atlas's trash for less time",
    # Naming the speakers in a transcript Atlas made (2026-12-12, step 3).
    "transcript_speaker_names": "give names to the speakers in a transcript",
    # Making a clean copy of a transcript (jarvis_transcripts.py step 4, 2026-12-12).
    "transcript_clean_write": "make a clean copy of a transcript",
    # Making a Word draft of a book from transcripts (jarvis_transcripts.py step 5, 2026-12-12).
    "family_book_write": "make a Word draft of a book from transcripts",
    # A locked view copy (jarvis_view_copy.py, 2026-12-26): a file of what was ticked.
    "make_view_copy": "make a locked view copy for someone",
    # The roadmap (2026-12-16).
    "roadmap_push": "change the roadmap and push it to GitHub",
}

#: The SHORT words on a card, keyed on the same action names as TITLES - what
#: the owner asked for on 2026-10-09: "for approval cards, there should be a
#: more simple summary, with an explain more button that expands the approval
#: card total word length and explains the details more."
#:
#: So a card shows THIS as its summary, with an "Explain more" control that
#: reveals the whole card (the notice's `full`: the exact line or value being
#: changed, "Nothing else in it changes", the Windows Hello line where it
#: applies, and "If you say no: nothing changes"). `summary_for` below is this
#: table's one reader; `approval-notice.patch` puts its words in the row both
#: apps read, and `jarvis_card_summary.py` adds the reason from the risk table,
#: so the phone and the desktop cannot word the same summary two ways.
#:
#: WHY IT IS NOT JUST THE TITLE. The title - "Atlas wants to send an email" -
#: is already shown above the summary, and on a long card the title plus the
#: card's whole body is the wall of text the owner is complaining about. A row
#: here is the one thing being agreed to, said in a breath: the same fact as
#: the title's phrase, cut to what a person needs to recognise the action.
#: Never a code name, never a full stop, never a paragraph.
#:
#: EVERY action in TITLES has a row here: `backend/test_card_short_words.py`
#: fails when one does not, which is what keeps an action added tomorrow from
#: reaching the owner's card without short words of its own.
SUMMARY = {
    # --- email and calendar
    "send_email": "send the email shown",
    "draft_email": "save an email draft",
    "tidy_inbox": "tidy your inbox",
    "email_read": "read your email",
    "read_calendar": "read your calendar",
    "calendar_read": "read your calendar",
    "edit_calendar_event": "change a calendar event",
    "delete_calendar_event": "delete a calendar event",
    # The Google Calendar sign-in's one write action (2026-10-28); added at the
    # 2026-10-28 integration merge, with the TITLES row above.
    "google_calendar_write": "add, change or delete a calendar event",
    "google_tasks_write": "add or tick off a Google task",
    # --- files, commands, the computer and the phone
    "read_files_readonly": "read files on this PC",
    "sandbox_file_run": "run a script that reads your files",
    "delete_file": "delete a file",
    "run_shell_on_host": "run a command on this PC",
    "control_computer": "use your mouse and keyboard",
    "control_phone": "tap and type on your phone",
    "run_plan": "run the safe steps of a plan",
    "control_browser": "work a web page in a browser",
    "phone_everyday": "open a named app or press a media key",
    "phone_screen_read": "read a named app's screen",
    "computer_read_named": "read a window you named",
    "browser_read_named": "read a website you named",
    "app_notes": "remember how to use an app",
    "spend_money": "pay for something with your money",
    "post_to_external_service": "post to an outside service",
    "open_public_tunnel": "open this PC to the internet",
    # --- the web
    "web_research": "search GitHub",
    "research_authenticated": "search GitHub signed in as you",
    "search_the_web": "look something up online",
    # The conversation-scoped web-search approval (2026-11-01). Nine words is
    # the cap (SUMMARY_MAX_WORDS); the first says it is for THIS chat, because
    # "stop asking about searches" alone would read as a setting that lasts.
    "grant_web_search_conversation": "search this chat without asking each time",
    "revoke_web_search_grant": "ask before searches in this chat again",
    "chatbot_session": "talk to an AI chatbot for you",
    "raise_api_limit": "raise a chatbot's monthly limit",
    "lower_api_limit": "lower a chatbot's monthly limit",
    "chatbot_terms_warning_off": "hide the chatbot terms warning",
    "raise_attention_budget": "interrupt you more often",
    "raise_a_limit": "do more, for longer, or more often",
    "lower_the_voice_check_bar": "lower the bar for your voice check",
    "support_chat": "chat with a company's support for you",
    "support_offer": "accept a support offer in your name",
    "youtube_captions_read": "read a YouTube video's captions",
    "quiz_cloud_grade": "send a quiz to a cloud service",
    "cloud_review": "review a change with DeepSeek",
    "skill_market_fetch": "download a skill to check it",
    "remove_model": "remove a model",
    "move_model": "move a model",
    "update_ollama": "update the Ollama program",
    "live_cloud_voice": "use Gemini's voice for this Live session",
    "live_cloud_tool_result": "send a tool's result to the cloud",
    "stop_asking_before_every_web_search": "stop asking before each web search",
    "web_search_enable": "turn web search back on",
    # --- notes
    "read_joplin_note": "read a Joplin note",
    "create_joplin_note": "add a Joplin note",
    "edit_joplin_note": "change a Joplin note",
    "delete_joplin_note": "delete a Joplin note",
    "read_logseq_page": "read a Logseq page",
    "append_logseq_journal": "add to today's Logseq journal",
    "create_logseq_page": "make a Logseq page",
    "edit_logseq_page": "change a Logseq page",
    "delete_logseq_page": "delete a Logseq page",
    "append_obsidian_daily": "add to today's Obsidian note",
    "write_notes_after_outside_text": "write to your notes after outside text",
    "notes_search": "search your notes",
    "wiki_update": "write pages in the Atlas Wiki",
    # --- the smart home
    "home_read": "check your smart home",
    "home_control": "change something in your home",
    # --- news feeds and "tell me when this page changes"
    "news_read": "read a news feed you added",
    "page_read": "fetch a page you're watching",
    "read_web_page": "read a web page out loud",
    "job_page_read": "read one job page to check it",
    "deep_research_search": "search the web for a research report",
    "deep_research_read": "read web pages for a research report",
    "overnight_research": "search the web tonight for one question",
    "bedtime_work": "work on your tasks while you are away",
    "helpers_start": "start mini agents on one long job",
    "helpers_start_web": "start mini agents and search the web",
    "helpers_read": "read web pages for your mini agents",
    "helpers_cloud_help": "ask the cloud to help one mini agent",
    "payments_enable": "allow a way to pay, or raise the cap",
    "purchase_page_read": "read a shop page to get a purchase ready",
    "purchase_approve": "approve one purchase",
    "read_web_pages": "read up to three web pages",
    "web_archive": "look up an old web page copy",
    # The product check (2026-11-04) - its own short summary, the same words
    # as its title: one Amazon product page, read-only, in the owner's browser.
    "product_check": "read a product page in your own browser",
    # --- GitHub watches in "tell me when"
    "github_read": "check GitHub for a \"tell me when\"",
    # The on-demand ones (2026-11-03) - the short line, before "explain more".
    "github_inspect": "read your GitHub",
    "github_comment": "post a GitHub comment",
    "github_open_issue": "open a GitHub issue",
    "github_rerun_workflow": "run a workflow again",
    "github_create_repo": "create a repository",
    "github_merge_pr": "merge a pull request (merge commit only)",
    "github_fix_and_push": "push a fix to a pull request",
    # Wave 16B: the short line for the one local card in the fix flow.
    "github_fix_write": "write one file in the fix copy",
    # The 2026-11-10 22:30 ruling's Step 2 short lines.
    "github_open_pr": "open a pull request",
    "github_workflow": "cancel or re-run a run",
    "github_issue_labels": "change labels",
    "github_edit_pr": "edit a pull request's text",
    "github_pr_review": "post a review, never an approval",
    "github_issue_state": "close or reopen an issue",
    # Full GitHub mode: the short line. It says "mode", not "enable", because
    # what the card turns on is a switch over several abilities.
    "github_mode": "turn on full GitHub mode",
    "github_plan": "approve all the GitHub writes for one job",
    "github_trusted_mode": "trust Atlas with GitHub for one hour",
    "github_search_run": "search GitHub",
    "github_search_run_authenticated": "search GitHub signed in as you",
    "check_records": "check repository records before a push",
    "review_changes": "review code changes before a push",
    # --- models and graphics cards
    "browse_model_catalog": "look up AI models online",
    "download_model": "download an AI model",
    "model_compare_run": "compare your AI models on this PC",
    "model_test_run": "test one AI model: speed, a quiz and tools",
    # Locking or unlocking one of the private files on this PC (2026-12-11).
    "lock_private_file": "lock or unlock one of your private files",
    "switch_model": "switch to a different AI model",
    "rollback_model": "go back to the model you had before",
    "models_create": "make a tuned copy of a model",
    "second_card_enable": "start using the second graphics card",
    "second_card_browser_enable": "turn on browser control",
    "second_card_combined_enable": "run one model across both graphics cards",
    "second_card_third_assign": "move a second-card feature to a third card",
    "chat_card_pin": "pin everyday chat to one graphics card",
    "screen_picture_enable": "let it read pictures of your screen",
    "screen_history_on": "keep the words on your screen, searchable",
    "usage_history_on": "keep usage history (numbers only)",
    "obscura_enable": "read web pages with a windowless browser",
    "browser_form_submit": "send a form you were shown",
    "big_model_enable": "start the big model for background jobs",
    # --- its own settings and code
    "change_own_config": "change one of its settings",
    "loosen_what_asks_first": "stop asking first for one thing",
    "change_approval_policy": "stop asking so much about one thing",
    "enable_reading_tool": "offer a tool to the model",
    "check_tool_updates": "check online for tool updates",
    "modify_own_code": "change its own code",
    "power_manage": "change its power mode",
    "schedule_repeat": "set up something that repeats",
    # The same card, cut to a breath (see TITLES above): the yes is one tap and
    # the sentence has to fit beside it.
    "schedule_action": "do what a reminder asked for",
    # `todo_add` is the cardless action the four goals tools resolve under
    # (jarvis_agent.GOAL_GATE_ACTION, 2026-11-02). They never raise a card -
    # _one_call intercepts them before the gate - but test_card_short_words.py
    # rightly asks what a card would say if one ever did, for every action a
    # tool can reach, so the row exists rather than an action with no words.
    "todo_add": "add to your to-do list",
    # --- memory, learning and chat history
    "learning_enable": "turn on learning",
    "learning_auto_enable": "turn on automatic learning",
    "learning_sensitive_enable": "learn sensitive topics automatically",
    "learning_paraphrase_enable": "save facts even in Atlas's own words",
    "learning_suggestions_enable": "count sent suggestions as your own words",
    "history_enable": "keep your chat history",
    "memory_manage": "change what it remembers",
    "topic_loosen": "turn a private topic back on",
    "referee_tick": "tick a finished goal step",
    "chat_tags_suggest_on": "read old chats at night to suggest tags",
    "chat_notes_on": "read your saved chats to keep topic notes",
    "email_notes_on": "read your new email to keep short notes",
    "chat_tag_suggest": "file one chat under a suggested tag",
    "memory_forget_range": "forget the days you chose",
    "user_profile_manage": "change your profile",
    # --- voices
    "custom_voice": "keep or use a voice you made",
    "better_voice_enable": "turn on the better custom voice",
    # --- notifications
    "watch_notifications_enable": "show notifications on your watch too",
    "phone_notifications_read": "read notifications from apps you choose",
    # --- the captcha hand-off
    "handoff_keep_offering": "keep the phone's live view for 15 minutes",
    "handoff_bring_to_front": "bring the stuck browser window to the front",
    # --- the owner's uncensored opt-ins, BOTH halves (jarvis_optin_models.py,
    # the owner's OWN decision of 2026-10-10, Decision 5). The same two actions
    # TITLES carries above, cut to a breath: the one thing each card agrees to.
    # `uncensored-optins.patch` put both rows in the gate's _RISK table, and
    # test_card_short_words.py fails when an action there has no short row here.
    "uncensored_models_enable": "offer the uncensored models on this PC",
    "fiction_roleplay_enable": "turn on the fiction and role-play lane",
    # --- Docker (jarvis_docker.py): Atlas's OWN containers, never the owner's
    "docker_service_start": "start one of its containers",
    "docker_service_stop": "stop one of its containers",
    "docker_autostart_on": "start web search by itself",
    # --- its own code (2026-10-26): one card, both halves, then a restart
    "desktop_update": "update Atlas, then restart it",
    # --- backups
    "restore_backup": "restore from a backup",
    # --- devices
    "pair_device": "connect a new device",
    "unretire_shared_key": "let the old shared key work again",
    "register_approval_key": "let a phone approve with its fingerprint",
    # Gemini's ruling 5.6 (2026-11-21): one card per device-list cleanup.
    "devices_cleanup": "clean up inactive devices",
    # --- the app builder
    "app_merge_change": "add its change to one of your apps",
    "app_build_android": "build its Android app",
    "app_install_android": "put it on your phone",
    # --- action receipts (2026-10-14): putting one recorded change back
    "undo_action": "put back the change shown",
    # --- the blind credential vault (2026-10-14)
    "vault_put": "keep a secret for you",
    # --- a Notion export into an Obsidian vault (2026-10-16)
    "import_notion_export": "bring your Notion export in",
    # --- the Phase-2 Obsidian vault organizer (2026-10-20)
    "organize_obsidian_vault": "organize your Obsidian vault",
    # "Send a file to the phone" (2026-10-31): ONE file, one card
    "send_file_to_phone": "send one file from your folders to your phone",
    # The chat calendar tool (2026-12-26): one event, one card.
    "calendar_write": "change your Atlas calendar",
    # The Story desk from chat (2026-12-26): one addition, one card.
    "story_add": "add to your Story desk",
    "story_look": "look at your Story desk",
    # "Protected from Atlas" (2026-10-31): one card each way
    "protect_item": "protect a folder, file or program from Atlas",
    "unprotect_item": "stop protecting a folder, file or program",
    # --- the Obsidian notes editor (2026-10-31): one save, one card
    "edit_vault_note": "change a note in your Obsidian vault",
    # Deleting notes (2026-11-23): one card for the whole batch. The card's own
    # line names every note; this glance stays short.
    "delete_vault_notes": "delete notes from your Obsidian vault",
    # Emptying the vault's .trash folder (2026-11-25): irreversible, so the
    # glance says "for good" in six words instead of the delete's nine.
    "empty_vault_trash": "empty your vault's trash for good",
    # Picture conversion (jarvis_image_convert.py, 2026-11-18): ONE new file,
    # one card. The title says which way in the full card; the glance stays at
    # nine words.
    "convert_images": "convert pictures to a PDF or another format",
    # jarvis_self_portrait.py (2026-11-03): ONE kept conversation from this PC,
    # after ONE card; the learned facts are kept.
    "conversation_clear": "delete one conversation",
    # jarvis_history_purge.py (2026-11-04): the same act for a whole range.
    "history_purge": "delete old chats by date",
    # --- helpers and anything else a tool asks for
    "use_site_login": "type your saved login, only on that website",
    "browser_pay_saved_card": "pay with the website's saved card",
    "agent_spawn": "start a helper task",
    "agent_kill": "stop a helper task",
    "execute_pending_actions": "run actions it has lined up",
    "unclassified_tool": "use a tool it has no plain name for",
    # --- the storage self-cleanup (jarvis_storage_health.py, 2026-11-03)
    # ONE card per cleanup of Atlas's own temporary files; the card lists every
    # path, so the words say only the kind of thing being cleared.
    "storage_cleanup": "clear Atlas's temporary files",
    "file_cleanup_recycle": "move old pictures to the Recycle Bin",
    # --- recording a phone call (jarvis_call_notes.py, 2026-11-04)
    # ONE card when the owner's own keyword starts a recording: the phone
    # records through its microphone with the call on speaker, and the words
    # say only that kind of thing - never a transcript, a name or a path.
    "record_call": "record a call or a meeting",
    # --- deleting one recorded call (jarvis_call_notes.py, 2026-11-05; the
    # privacy audit's D4). ONE card, ON THE PC, for removing that recording's
    # audio, transcript and receipt; its full words say the Obsidian note stays
    # and that it cannot be undone.
    "delete_call_recording": "delete a recorded call",
    # --- hands-free mode (2026-11-04): the same two actions as TITLES above.
    "send_text_message": "send a text message from your phone",
    "send_message": "send a message in Slack or a phone app",
    "handsfree_enable": "turn on hands-free mode",
    # A document sent from the owner's phone (jarvis_upload.py, 2026-11-05):
    # ONE card per file, before a byte is written.
    "receive_uploaded_document": "save a document from your phone",
    # The mailbox card's short words (DEF-096, 2026-11-25): what it does, in a
    # glance - the full card says the value goes to Credential Manager and that
    # the one test reads only a count.
    "connect_mail": "connect your mail account",
    # An account connected from the phone, signed with its fingerprint.
    "connect_account": "connect an account",
    # The price and flight radar's ONE switch (2026-11-27): one card to turn it
    # on, instant to turn it off.
    "price_radar_enable": "turn on the price radar",
    # The product check's ONE switch (2026-12-03).
    "product_check_enable": "turn on the product check",
    "pr_worker_enable": "turn on the pull request worker",
    # Making a new spreadsheet, document or slide file (2026-12-09).
    "office_create_file": "make a new spreadsheet, document or slide file",
    # Turning a recording into a new transcript file beside it (2026-12-12).
    "recording_transcript_write": "turn a recording into a transcript file",
    # Putting the Python packages back to before the last tool update (2026-12-13).
    "tool_update_undo": "undo the last tool update",
    # Atlas's trash bin (2026-12-13).
    "trash_delete_for_good": "delete things in Atlas's trash for good",
    "trash_keep_shorter": "keep things in Atlas's trash for less time",
    # Naming the speakers in a transcript Atlas made (2026-12-12, step 3).
    "transcript_speaker_names": "give names to the speakers in a transcript",
    # Making a clean copy of a transcript (jarvis_transcripts.py step 4, 2026-12-12).
    "transcript_clean_write": "make a clean copy of a transcript",
    # Making a Word draft of a book from transcripts (jarvis_transcripts.py step 5, 2026-12-12).
    "family_book_write": "make a Word draft of a book from transcripts",
    # A locked view copy (jarvis_view_copy.py, 2026-12-26): a file of what was ticked.
    "make_view_copy": "make a locked view copy for someone",
    # The roadmap (2026-12-16).
    "roadmap_push": "push the roadmap change to GitHub",
}

#: The most words a summary may be. Long enough for the honest ones above
#: ("keep the phone's live view on offer for 15 minutes"), short enough that
#: the summary is a glance and the full card waits behind the control. A row
#: over this is a paragraph the owner did not ask for - and a test, not a
#: reviewer's memory, is what says so.
SUMMARY_MAX_WORDS = 9

#: The three plain warning headings the two-press guard draws above a card that
#: replaces or removes data already on this PC (review ruling 8.1, 2026-10-21).
#: The wording is deliberately split by WHAT the action really does, so a card
#: never claims a deletion when a recoverable copy is kept (and never promises
#: a kept copy when there is none). ONE source of words: `jarvis_gate` sends
#: the chosen heading and note on every pending row and every surface (bar,
#: HUD page, widget redirect, HUD bootstrap, phone plate) draws what it is
#: given, so the wording cannot drift between the places a card appears.
REPLACE_HEADINGS = {
    "deletes_data": "DELETES OR REPLACES DATA",
    "overwrites_note": "OVERWRITES EXISTING NOTE",
    "replaces_code_or_state": "REPLACES LIVE CODE OR STATE",
}

#: What approving each action really does, in one honest sentence. Every
#: claim here is checked against the recovery the action really has (the
#: gate's own `_RISK` "why" says the same thing): a kept copy is promised
#: ONLY for `restore_backup` (current data is backed up first, with a fresh
#: recovery code), `app_merge_change` (the older version stays in the app's
#: git history), and `register_approval_key` (the device can be removed again
#: in Settings). The note edits say plainly that Atlas keeps no copy; the
#: deletions say there is no undo from here.
REPLACE_NOTES = {
    # --- true deletions -----------------------------------------------------
    "delete_file": "deletes the file; there is no undo from here",
    "delete_joplin_note": "deletes the note; there is no undo from here",
    "delete_logseq_page": "deletes the page; there is no undo from here",
    "memory_forget_range": ("forgets the listed facts and deletes the chats; "
                            "Undo puts them back for 10 minutes, then they are gone"),
    # --- note edits (no automatic copy is kept) -----------------------------
    "edit_joplin_note": ("replaces the note's current text; Atlas keeps no copy "
                         "of the old version"),
    "edit_logseq_page": ("replaces the page's current text; Atlas keeps no copy "
                         "of the old version"),
    # --- live code / whole state -------------------------------------------
    "restore_backup": ("puts back an older backup of your memory, chats, settings "
                       "and notes; your CURRENT data is backed up first, with a "
                       "fresh recovery code, so this can itself be undone"),
    "register_approval_key": ("adds the phone named on the card as an approver; you "
                              "can remove the device in Settings, Devices, to drop "
                              "the key again"),
    "modify_own_code": ("changes Atlas's own running code; a backup is the only "
                        "way back"),
    "app_merge_change": ("writes the change shown on the card into the app's files; "
                        "the older version stays in the app's git history, but "
                         "there is no Undo button for it yet"),
    "tool_update_undo": ("puts the Python packages Atlas runs on back to the versions "
                         "the card lists; updating them again is the way back"),
}

#: For a card that marks itself in its DETAIL (a module saying "this one
#: replaces data" without naming a new action - the voice-training clear,
#: raised as the shared `change_own_config`), the action name says nothing
#: about what it does, so the words fall back to the category, honestly.
REPLACE_GENERIC_NOTES = {
    "deletes_data": "deletes data saved on this PC; there is no undo from here",
    "overwrites_note": ("replaces existing note text; Atlas keeps no copy of "
                        "the old version"),
    "replaces_code_or_state": ("replaces live code or saved state on this PC; a "
                               "backup is the only way back unless the card says "
                               "otherwise"),
}


def replace_heading(kind: str) -> str:
    """The heading for one warning category, or "" for an unknown one."""
    return REPLACE_HEADINGS.get(str(kind or ""), "")


def replace_note(action: str) -> str:
    """The honest one-sentence consequence for one action, or ""."""
    return REPLACE_NOTES.get(str(action or ""), "")


def replace_generic_note(kind: str) -> str:
    """The consequence when only the category is known (a detail-marked card)."""
    return REPLACE_GENERIC_NOTES.get(str(kind or ""), "")

#: The start of every title with a phrase.
LEAD = "Atlas wants to "

#: The title when the row names no action at all.
NO_ACTION = "Atlas is asking for your approval"

#: The title for an action with no phrase above: its name, in words, quoted
#: as a name - so it reads as English ("Atlas wants your OK for "big model
#: enable"") rather than as a broken sentence ("Atlas wants to big model
#: enable"). `{name}` is the action with its underscores as spaces.
FALLBACK = 'Atlas wants your OK for "{name}"'

#: The plug-in programs' actions (jarvis_mcp.py): "mcp_start__<program>" and
#: "mcp__<program>__<tool>".
PLUGIN_START_PREFIX = "mcp_start__"
PLUGIN_USE_PREFIX = "mcp__"
PLUGIN_START = 'start the plug-in program "{name}"'
PLUGIN_USE = 'use a tool from the plug-in program "{name}"'

#: The small label above the title, on every screen.
KICKER = "Needs your yes"

#: The two buttons, left to right, on every screen: Deny on the left,
#: Approve on the right. Why this order (docs/ARCHITECTURE.md §3): Android's
#: own dialogs put the confirming button on the right; the phone's card
#: already approves with a swipe to the RIGHT and denies with one to the
#: left, so the buttons now sit where the gesture goes; the Atlas bar, the
#: desktop's main card, already had this order; and the first button a
#: keyboard's Tab reaches is the safe one.
BUTTONS = ("Deny", "Approve")

#: What Atlas says aloud during a SPOKEN question that waits on a card
#: (`waiting`), and afterwards (the gate's outcome: approved, denied,
#: timed_out). The last three are said only after `waiting` was.
VOICE = {
    "waiting": "I need your OK for that. There's a card on your screen.",
    "approved": "Approved. Carrying on.",
    "denied": "OK, I won't do that.",
    "timed_out": "That card timed out, so nothing was done.",
}

#: How a spoken or typed command that raises a card ends its answer
#: (jarvis_quick.py). A "yes" said aloud approves nothing - only the card
#: does - so the sentence names the card.
UNTIL_APPROVED = "Nothing is set up until you approve the card."

#: WHAT AN EXPIRED CARD SAYS, in one place (2026-10-28, the owner's ruling that
#: "the cards on android should match the cards on desktop"). The card's own
#: deadline comes from the PC (`expires_in`, approval-expiry.patch); the words
#: for the moment it passes did not. The phone said "Timed out - ask the
#: desktop to raise this again." and the desktop said "Timed out: Atlas
#: stopped waiting and refused it by itself." - the same event, two sentences,
#: on the two screens the owner compares.
#:
#: So the FACT is one sentence here and both apps draw it; TIMED_OUT_NEXT is
#: the phone's own recovery sentence, added only there because on the PC the
#: owner is already sitting in front of the window that raises cards. Both are
#: written into `jarvis-desktop/tests/fixtures/card-words-cases.json` and
#: `jarvis-client/.../contract/card-words-cases.json` by
#: tools/gen_card_words_cases.py, and each app's test holds its own constant to
#: these words - the same mechanism KICKER and BUTTONS already use.
#:
#: WHY IT MATTERS BEYOND WORDING: an expired card cannot be decided any more
#: (the gate refuses it by itself), so the desktop must stop offering its
#: buttons at the deadline just as the phone does. This sentence is what says
#: so after they are gone - one copy, so the reason and the dead control cannot
#: drift apart (the DEF-010 lesson, measured on the owner's phone 2026-10-11).
TIMED_OUT = "Timed out: Atlas stopped waiting and refused it by itself."

#: The phone's second sentence on the same card. Never shown on the PC.
TIMED_OUT_NEXT = "Ask the desktop to raise this again."

#: WHAT A CARD WITH NO READABLE DETAIL SAYS, and the button drawn where Approve
#: would be on it (2026-11-18). Measured on the owner's phone: a waiting
#: `change_own_config` card about his cloud settings drew no detail at all and
#: still drew a normal Approve - a blank cheque for a change nobody could see.
#: A card that cannot say what it would change must not be approvable, so both
#: apps say this sentence and offer Refresh in Approve's place, keeping Deny
#: (refusing needs no reading). One copy here, written into both apps' fixtures
#: by tools/gen_card_words_cases.py and held to it by each app's own test - the
#: same one-source mechanism KICKER and TIMED_OUT already use, so the phone and
#: the PC cannot word the blank cheque two different ways.
NO_DETAIL = "Atlas did not describe this change. Refresh, or deny it and ask again."

#: The action drawn in Approve's place on that card. Shared for the same reason
#: BUTTONS is: the two apps' controls must read the same words.
REFRESH = "Refresh"

#: The one sentence a hands-free read-out ends with (2026-11-04,
#: `jarvis_handsfree.read_out`): the card's own notice words, then this, so the
#: owner knows what to say. Its two lists are `jarvis_handsfree.CONFIRM` and
#: `DENY`, and `backend/test_handsfree.py` fails if these words and those lists
#: disagree - the same "one source of words" rule as KICKER and TIMED_OUT.
HANDSFREE_ASK = ('Say "yes" to approve it or "no" to refuse - one word, within '
                 "a minute of hearing this.")

_MAX_NAME = 60


def _name(action: str) -> str:
    """The action name as words: underscores to spaces, one space at most,
    nothing but letters, digits and spaces, and not too long to read."""
    words = re.sub(r"[^A-Za-z0-9 ]+", " ", action.replace("_", " "))
    words = " ".join(words.split())
    return words[:_MAX_NAME].strip()


def title_for(action) -> str:
    """The card's title for the gate action `action`. Reads the name only."""
    action = str(action or "").strip()
    if not action:
        return NO_ACTION
    phrase = TITLES.get(action)
    if phrase:
        return LEAD + phrase
    # The plug-in programs (jarvis_mcp.py): one action per program and per
    # tool, so no fixed phrase. The PROGRAM's name is the owner's own (the
    # [mcp.servers.<name>] line); a tool's name is the program's, so it is
    # left off the title - the card itself shows it, in full.
    if action.startswith(PLUGIN_START_PREFIX):
        name = _name(action[len(PLUGIN_START_PREFIX):])
        if name:
            return LEAD + PLUGIN_START.format(name=name)
    elif action.startswith(PLUGIN_USE_PREFIX):
        name = _name(action[len(PLUGIN_USE_PREFIX):].split("__", 1)[0])
        if name:
            return LEAD + PLUGIN_USE.format(name=name)
    name = _name(action)
    return FALLBACK.format(name=name) if name else NO_ACTION


def has_written_title(action) -> bool:
    """True when somebody WROTE words for this action, rather than Atlas
    quoting a name it has never been told about.

    This is not "does the title read": `title_for` always produces one, and
    for an action with no phrase it quotes the name it was given
    (`FALLBACK`). That reads fine, but it says nothing about what is being
    approved - so a Windows Hello prompt built on it asks the owner to
    confirm a blank. `jarvis_owner_check.approve_check` refuses such a card
    before the prompt is shown (2026-10-26); `title_for` itself is unchanged,
    because a card still has to show a readable title for an action this
    repository has never seen.

    ONE EXCEPTION (Gemini's ruling Q2, 2026-10-30): an action the gate has NOT
    classified is asked about anyway. The gate sends its own written warning
    line - "Unclassified action - never runs on its own, and a swipe cannot
    approve it", reworded 2026-11-17 so it no longer claims the action is
    permanent or can leave this PC - and a prompt built from that plus the
    action's quoted name says honestly what is being approved. Refusing it
    instead left a card the owner could see and press Approve on, and nothing
    could ever approve it. See `jarvis_owner_check.unclassified`.

    A plug-in program's own name counts as written: the owner wrote that name
    themself (the `[mcp.servers.<name>]` line), and `title_for` puts it in a
    written sentence. An empty action, a bare prefix, or anything else is
    not written.
    """
    action = str(action or "").strip()
    if not action:
        return False
    if action in TITLES:
        return True
    if action.startswith(PLUGIN_START_PREFIX):
        return bool(_name(action[len(PLUGIN_START_PREFIX):]))
    if action.startswith(PLUGIN_USE_PREFIX):
        return bool(_name(action[len(PLUGIN_USE_PREFIX):].split("__", 1)[0]))
    return False


def _first_sentence(text: str) -> str:
    """`text` up to and including its first full stop, question mark or
    exclamation mark - or all of it when it has none.

    THE RULE THIS KEEPS: a summary is never cut mid-word. A card's text is
    full of things that cannot survive a truncation - a command, a recipient,
    a file path - so where there is no written short phrase the sentence is
    taken whole, and the rest stays behind the "Explain more" control.
    """
    flat = " ".join(str(text or "").split())
    for i, ch in enumerate(flat):
        if ch in ".!?":
            return flat[:i + 1].strip()
    return flat.strip()


def _short_enough(words: str) -> bool:
    """Whether `words` may stand as a card's summary: a glance, not a
    paragraph. The word count is the rule; the title's own phrases for a few
    long actions ("tidy your inbox (archive, star, mark read or trash)") are
    longer than this on purpose, and fall through to the card's first sentence
    instead."""
    return len(str(words or "").split()) <= SUMMARY_MAX_WORDS


#: A model's name as Ollama writes it: no spaces, so no sentence can ride in it.
_MODEL_REF = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,99}")


#: A setting's value as the settings registry words it: "off", "on",
#: "30 minutes". Nothing longer, and no quotes or line breaks.
_SETTING_VALUE = re.compile(r"[A-Za-z0-9][A-Za-z0-9 .,:%'_-]{0,39}")


def setting_change(item) -> Optional[tuple]:
    """(setting name, value now, value asked for) for a settings card raised by
    a chat request, else None. The NAME is looked up in the settings registry
    by its key - our own table - never read off the card's words."""
    try:
        if str(item.get("action") or "") != "change_own_config":
            return None
        detail = item.get("detail")
        if isinstance(detail, str):
            detail = json.loads(detail)
        if detail.get("asked_in_chat") is not True:
            return None
        import jarvis_settings_registry as registry
        name = registry.chat_title_for_key(str(detail.get("setting") or ""))
        was, now = str(detail.get("was") or ""), str(detail.get("now") or "")
        if not (name and _SETTING_VALUE.fullmatch(was)
                and _SETTING_VALUE.fullmatch(now)):
            return None
        return name, was, now
    except Exception:                               # noqa: BLE001
        return None


#: The voice check's own `detail.what` lines (jarvis_voice_enroll.py), and the
#: words for the card's title. Looked up, never quoted: an unknown line leaves
#: the title as it was.
VOICE_CHANGES = {
    "replace the enrolled owner voice print": "replace your trained voice",
    "add to the enrolled owner voice print": "add to your trained voice",
    "clear the saved voice training (the voice prints, the \"hey Atlas\" checks "
    "and the live-adaptation notes)": "clear your voice training",
    "change how closely a voice must match the owner's":
        "change how closely a voice must match yours",
    "turn on talk-to-type on this PC": "turn on talk-to-type on this PC",
    "make the wake phrase more sensitive": "make the wake phrase more sensitive",
    "use the newer, unmeasured voice-ID model": "use the newer, unmeasured voice-ID model",
    "make the owner voice check looser": "make the voice check looser",
}


def voice_change(item) -> str:
    """The title words for a voice-check card, else ""."""
    try:
        if str(item.get("action") or "") != "change_own_config":
            return ""
        detail = item.get("detail")
        if isinstance(detail, str):
            detail = json.loads(detail)
        return VOICE_CHANGES.get(str(detail.get("what") or ""), "")
    except Exception:                               # noqa: BLE001
        return ""


#: The receipts whose summary is Atlas's own fixed words about a setting, so
#: it may be named on the card and on the lock screen. A file or note change
#: can carry the owner's own names and stays unnamed.
_NAMEABLE_UNDOS = ("change_setting", "personality")


def _undo_change(item, notice: dict) -> dict:
    """The Undo card's title with WHICH change it puts back (the field test of
    2026-12-31). The words come from the card's own prompt line."""
    try:
        if str(item.get("action") or "") != "undo_action":
            return notice
        detail = item.get("detail")
        if isinstance(detail, str):
            detail = json.loads(detail)
        if str(detail.get("tool_name") or "") not in _NAMEABLE_UNDOS:
            return notice
        m = re.search(r"(?m)^Atlas: (.+)$", str(item.get("prompt") or ""))
        what = m.group(1).strip()[:90] if m else ""
        if not what:
            return notice
        return dict(notice, title='Atlas wants to put back: "%s"' % what,
                    summary="Atlas wants to put back: %s." % what.rstrip("."))
    except Exception:                               # noqa: BLE001
        return notice


def closing_apps(item) -> bool:
    """A card that closes apps (jarvis_close_apps.py): "tap and type on your
    phone", the usual words for that action, would be wrong for it."""
    try:
        if str(item.get("action") or "") != "control_phone":
            return False
        detail = item.get("detail")
        if isinstance(detail, str):
            detail = json.loads(detail)
        return detail.get("what") == "close apps"
    except Exception:                               # noqa: BLE001
        return False


def name_the_model(item, notice: dict) -> dict:
    """`notice` with what the card is about in the title and the short line:
    the new model on the switch card (the owner's choice, 2026-12-22: it also
    shows on the lock screen), and the setting and its change on a settings
    card asked for in chat (field test 2026-12-31). Anything that is not one of
    our own plain names leaves it unchanged."""
    undo = _undo_change(item, notice)
    if undo is not notice:
        return undo
    try:
        if closing_apps(item):
            return dict(notice, title=LEAD + "close apps on your phone",
                        summary=LEAD + "close apps on your phone.")
        change = setting_change(item)
        if change:
            name, was, now = change
            # The gate's own line under the title is about config files
            # ("revertible by editing back, if you know what it was"); the
            # home-screen widget shows it, so it is replaced too.
            body = ("Now: %s. Asked for: %s. You can change it back in "
                    "Settings. " % (was, now))
            if item.get("raised"):
                body += ("Something in the text Atlas read tried to hurry you. ")
            return dict(notice,
                        body=body + "Nothing has happened yet.",
                        title='%schange "%s": %s to %s' % (LEAD, name, was, now),
                        summary='%schange "%s" from %s to %s.' % (LEAD, name, was, now))
        words = voice_change(item)
        if words:
            body = "Nothing has happened yet."
            if words.startswith(("replace ", "clear ")):
                body = "What is saved now is deleted. " + body
            if item.get("raised"):
                body = "Something in the text Atlas read tried to hurry you. " + body
            return dict(notice, title=LEAD + words, summary=LEAD + words + ".",
                        body=body)
        if str(item.get("action") or "") != "switch_model":
            return notice
        detail = item.get("detail")
        if isinstance(detail, str):
            detail = json.loads(detail)
        to = str(detail.get("to") or "")
        if not _MODEL_REF.fullmatch(to):
            return notice
        return dict(notice, title='Atlas wants to switch to the AI model "%s"' % to,
                    summary="Atlas wants to switch to the AI model %s." % to)
    except Exception:                               # noqa: BLE001
        return notice


def summary_for(action, full: str = "") -> str:
    """The SHORT words on a card for the gate action `action` - the summary the
    owner reads before deciding whether to open the whole card.

    Reads the action NAME and this module's own tables. `full` is read only as
    a fallback, so this stays as safe to compute for a lock-screen notice as
    `title_for` is.

    In order, the three things it will answer with (the owner's rule, task
    "cards read short", 2026-10-09):

      1. SUMMARY[action] - the written short phrase ("Atlas wants to send the
         email shown."), the same fact as the title's, cut to a glance.
      2. The first WHOLE sentence of the card's own full text, when the action
         has no row AND the title's phrase is too long to be a summary - a
         plugin program's card, or an action added on the owner's PC that this
         repository has never seen. Whole: never cut mid-word.
      3. The title itself, when there is nothing else - and `title_for` already
         guarantees that is readable words rather than the raw action id.

    The "why this matters" - the risk table's own reason, and the raised
    warning, and "nothing has happened yet" - is the whole card, not the
    summary: it is what the "Explain more" control opens.

    NEVER empty, NEVER a truncated word, and never the raw action id: the
    owner's own words were "a card he cannot read at a glance is the problem".
    `backend/test_card_short_words.py` pins all three, and fails when an action
    the gate knows has no row above.
    """
    action = str(action or "").strip()
    phrase = SUMMARY.get(action)
    if not phrase:
        # The plugin programs (jarvis_mcp.py): one action per program and per
        # tool, so no fixed row. The program's own name is on the title.
        if action.startswith(PLUGIN_START_PREFIX):
            phrase = "start a plug-in program on this PC"
        elif action.startswith(PLUGIN_USE_PREFIX):
            phrase = "use one of its plug-in programs"
        phrase = phrase or str(TITLES.get(action) or "")
    if phrase and _short_enough(phrase):
        return LEAD + phrase + "."
    # No short words of its own: the card's own first sentence, whole.
    line = _first_sentence(full) or title_for(action)
    return line if line.endswith((".", "!", "?")) else line + "."


def voice_lines(words) -> list:
    """What a spoken question says as the chat stream's status words arrive,
    in order - the reference both apps follow (desktop card-words.js
    `createCardVoice`, phone voice/CardVoice.kt). "approval" says the waiting
    line once per card; an outcome word says what happened, and only after
    the waiting line was said; every other word says nothing."""
    out, waiting = [], False
    for word in words:
        if word == "approval":
            if not waiting:
                waiting = True
                out.append(VOICE["waiting"])
        elif word in ("approved", "denied", "timed_out"):
            if waiting:
                waiting = False
                out.append(VOICE[word])
    return out


# ==========================================================================
#   The 1-3-1 contract for a decision brief (Upgrade 3B, 2026-10-15)
# ==========================================================================
#
# WHAT A DECISION BRIEF IS. A choice put to the owner: ONE problem sentence,
# THREE options each carrying its own pros and cons, ONE clear recommendation,
# and a plan that executes the option recommended. It is the shape the owner
# asked for ("give me multiple choice"): a decision, not a document with radio
# buttons. Nothing here writes a brief - it only says whether one holds, in
# plain words, so a card, a skill or a chat answer cannot quietly ship a brief
# with two problems, four options, no recommendation, or a plan for a
# different option than the one it recommends.
#
# THE 1024-CHARACTER ALLOWANCE IS THE SKILL SPEC'S, NOT THIS MODULE'S.
# `jarvis_skills.py` refuses a skill description longer than 1024 characters
# (`jarvis-backend/jarvis_skills.py:218`, "1024 the spec allows") and truncates
# to it at :789. A brief that carries a `skill_description` must therefore be
# measured against THAT allowance and no smaller one of this module's own -
# `backend/test_card_words.py` pins the two numbers together, so this file
# cannot drift away from the spec it defers to.
#
# PURE, LIKE THE REST OF THIS FILE: standard library only, no I/O, no clock,
# no model. `brief_problems()` is a function of the brief it is handed.
#
# THE SHAPE IT READS
#     {"problem": "one sentence",
#      "options": [{"what": "...", "pros": ["..."], "cons": ["..."]}, ...],
#      "recommendation": 1 | "<one option's what>",
#      "plan_for": 1 | "<one option's what>",     # which option the plan runs
#      "plan": ["step", ...] | "text",
#      "skill_description": "..."}                # optional, <= 1024 chars
# A brief may carry other keys; nothing here reads them.

#: 1-3-1, spelled out: one problem sentence, three options, one recommendation.
PROBLEM_SENTENCES = 1
OPTION_COUNT = 3
RECOMMENDATIONS = 1

#: The skill spec's own description allowance, cited above. Kept here so a
#: brief's `skill_description` is measured against the spec and not against
#: something smaller invented in this module.
SKILL_DESCRIPTION_MAX = 1024

#: The three keys every option must carry, each with something in it.
OPTION_KEYS = ("what", "pros", "cons")


def sentences(text) -> list:
    """The sentence-ish pieces of plain text, in order.

    Deliberately simple, and deliberately ONLY a splitter: a boundary is a
    `.`, `!` or `?` followed by whitespace and then something that looks like
    a new sentence (a capital letter, a digit, or an opening quote/bracket).
    That keeps "Use the e.g. sample." one sentence while "First. Second."
    is two, which is the whole job: tell one problem sentence from two.
    """
    flat = " ".join(str(text or "").split())
    if not flat:
        return []
    return [p.strip() for p in re.split(r'(?<=[.!?])\s+(?=[A-Z0-9"\'(])', flat) if p.strip()]


def _text(value) -> str:
    """One thing said in words: a string, or one item of a list, flattened."""
    if isinstance(value, (list, tuple)):
        return " ".join(str(v) for v in value if str(v or "").strip()).strip()
    return " ".join(str(value or "").split())


def _has_something(value) -> bool:
    """Whether a pros/cons/what slot carries anything at all - a list with at
    least one real item, or text with at least one real word."""
    if isinstance(value, (list, tuple)):
        return any(str(v or "").strip() for v in value)
    return bool(str(value or "").strip())


def _option_index(choice, options) -> "int | None":
    """Which option `choice` picks: its 0-based index, or the option's own
    `what` words (case and spacing ignored). None when it picks nothing - so
    "recommends option 1" and "recommends <its words>" resolve to the SAME
    option and can be compared with each other."""
    if isinstance(choice, bool):
        return None
    if isinstance(choice, int):
        return choice if 0 <= choice < len(options) else None
    said = _text(choice).lower()
    if not said:
        return None
    for i, option in enumerate(options):
        if isinstance(option, dict) and said == _text(option.get("what")).lower():
            return i
    return None


def _names_option(choice, options) -> bool:
    """Whether `choice` picks one of `options`."""
    return _option_index(choice, options) is not None


def brief_problems(brief) -> list:
    """Every way `brief` breaks the 1-3-1 contract, in order, in plain words.

    An empty list means the brief holds. This NEVER raises and never guesses:
    a brief that is not a mapping, an option that is not a mapping and a slot
    with nothing in it are each one named problem, so a caller can show them.
    """
    problems = []
    if not isinstance(brief, dict):
        return ["a decision brief must be a set of named parts, not %s" % type(brief).__name__]

    # ONE problem sentence.
    problem = _text(brief.get("problem"))
    parts = sentences(problem)
    if not problem:
        problems.append("the brief has no problem sentence")
    elif len(parts) != PROBLEM_SENTENCES:
        problems.append("the brief's problem must be one sentence; this one reads as %d"
                        % len(parts))

    # THREE options, each with pros and cons of its own.
    options = brief.get("options")
    if not isinstance(options, (list, tuple)) or isinstance(options, str):
        problems.append("the brief has no options list")
        options = []
    else:
        options = list(options)
        if len(options) != OPTION_COUNT:
            problems.append("a decision brief offers exactly %d options; this one offers %d"
                            % (OPTION_COUNT, len(options)))
    for i, option in enumerate(options):
        where = "option %d" % (i + 1)
        if not isinstance(option, dict):
            problems.append("%s is not a set of parts" % where)
            continue
        if not _has_something(option.get("what")):
            problems.append("%s says nothing about what it is" % where)
        for key in ("pros", "cons"):
            if not _has_something(option.get(key)):
                problems.append("%s has no %s" % (where, key))

    # ONE clear recommendation, and it must be one of the three options.
    recommendation = brief.get("recommendation")
    if not _has_something(recommendation) and not isinstance(recommendation, int):
        problems.append("the brief makes no recommendation")
    elif options and not _names_option(recommendation, options):
        problems.append("the recommendation does not name one of the brief's options")

    # A plan, and it must execute the option being recommended.
    plan = brief.get("plan")
    if not _has_something(plan):
        problems.append("the brief has no plan")
    plan_for = brief.get("plan_for")
    if plan_for is None and isinstance(plan, dict):
        plan_for = plan.get("option")
    recommended = _option_index(recommendation, options) if options else None
    carried_out = _option_index(plan_for, options) if options else None
    if plan_for is None:
        problems.append("the plan does not say which option it carries out")
    elif options and carried_out is None:
        problems.append("the plan names something that is not one of the brief's options")
    elif recommended is not None and carried_out != recommended:
        problems.append("the plan carries out a different option than the one recommended")

    # The skill spec's allowance, not one of this module's own.
    description = brief.get("skill_description")
    if description is not None and len(_text(description)) > SKILL_DESCRIPTION_MAX:
        problems.append("the skill description is %d characters; the spec allows %d"
                        % (len(_text(description)), SKILL_DESCRIPTION_MAX))
    return problems


def holds_one_three_one(brief) -> bool:
    """Whether `brief` holds the 1-3-1 contract. The yes/no form of
    `brief_problems()`, which is where the reasons live."""
    return not brief_problems(brief)
