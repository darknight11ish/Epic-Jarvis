package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull

/**
 * "What asks first" (the owner's decisions of 2026-09-26, after the approvals
 * audit; docs/JARVIS-API.md section 32; backend `jarvis_asks_first.py`,
 * `asks-first.patch`) - the desktop's Settings -> What asks first, in the
 * same words (`asks-first.js`; both are checked against
 * `contract/asks-first-cases.json`, made by the real backend).
 *
 * Every action Jarvis can take and whether it asks first, grouped, in the
 * PC's own words. On the phone:
 *  - "Ask me first" ON (stricter) on the short safe list: at once, never held
 *    on a stale link - it only makes Jarvis ask more;
 *  - "Ask me first" OFF (looser) is NOT offered: it is the PC's alone - one
 *    approval card that needs Windows Hello there - and the PC refuses it
 *    from the phone anyway (ARCHITECTURE section 8, "One-sided on purpose").
 *    The row says where to do it ([PHONE_LOOSEN]);
 *  - the loosening card itself is approved here with the fingerprint signature,
 *    like every always-checked card (2026-12-05). [APPROVE_ON_PC] is only for a
 *    PC not yet updated, which still refuses;
 *  - "Lights, plugs and fans without a card": ON is one approval card on the
 *    PC, held on a stale link; OFF is at once.
 *  - Lockdown (2026-09-28): one tap makes every way out of the PC ask first,
 *    or stop. The phone can turn it ON - at once, never held on a stale
 *    link, the same route as "Ask me first" ([lockdownBody]) - and never
 *    OFF: that is the PC's alone, one card plus Windows Hello, like
 *    loosening. Home says "Lockdown is on" from the handshake and the
 *    `lockdown` event ([lockdownFrom]).
 *  - FULL GITHUB MODE (2026-11-25): read-only here except OFF. The row shows
 *    on/off and the PC's own `effect` and `where`; the phone can turn it OFF
 *    in one tap ([githubModeOffBody], the same route the desktop's tool
 *    switches use) and NEVER ON - that is one card plus Windows Hello on the
 *    PC, refused from here. A PC older than it draws no row.
 *
 * Pure Kotlin, no Android types, so `AsksFirstTest` runs it on a plain JVM.
 */
object AsksFirst {
    const val PATH = "/api/asks_first"
    const val TIER_PATH = "/api/asks_first/tier"
    const val LIGHTS_PATH = "/api/asks_first/lights"

    /** The desktop's own tool-switch route; the mode's OFF rides it (2026-11-25). */
    const val TOOLS_PATH = "/api/asks_first/tools"

    /** The approval card that loosens one action: approved on the PC only. */
    const val LOOSEN_ACTION = "loosen_what_asks_first"

    const val TITLE = "What asks first"
    const val DETAIL =
        "Everything Atlas can do that might need your OK, and whether it asks you first. " +
            "The PC writes this list from its own settings - the AI model does not write it. " +
            "\"Ask me first\" makes one ask every time, at once, from either app. Letting one " +
            "go ahead without asking is only for the short list below, only on the PC, and " +
            "takes an approval card and Windows Hello."
    const val MISSING =
        "Your PC's Jarvis cannot show what asks first yet - run apply-patches.ps1 on the PC."
    const val SWITCH_LABEL = "Ask me first"
    const val WAITING =
        "Waiting for your yes on the approval card, and Windows Hello, on your PC."
    const val PHONE_LOOSEN =
        "To let this go ahead without asking, use the PC: Settings, What asks first. " +
            "It takes an approval card and Windows Hello."
    const val LIGHTS_LABEL = "Lights, plugs and fans without a card"
    const val LIGHTS_DETAIL =
        "When you name a light, plug or fan yourself - \"turn off the kitchen light\" - Jarvis " +
            "switches it without an approval card. Locks, doors, alarms, covers and garage doors " +
            "always ask, each with a card of its own, and so does everything after Atlas has " +
            "read outside text in the chat. Turning this on shows you an approval card first; " +
            "turning it off happens at once."
    const val LIGHTS_WAITING = "Waiting for your yes on the approval card, on your PC or phone."

    /** Lockdown (2026-09-28) - the PC's words, `jarvis_asks_first.LOCKDOWN_*`. */
    const val LOCKDOWN_ACTION = "lockdown"
    const val LOCKDOWN_LABEL = "Lockdown"
    const val LOCKDOWN_DETAIL =
        "One tap stops anything leaving your PC without asking: web, email, calendar, " +
        "smart home, news, cloud AI, chatbots, online weather and the rest. Turning it off needs an approval " +
        "card and Windows Hello on the PC."
    const val LOCKDOWN_ON_SAYS =
        "Lockdown is on: everything that would leave this PC asks you first, and anything that " +
            "runs by itself (\"tell me when\", news, the briefing's calendar and email, chatbot " +
            "conversations, the online weather) has stopped."
    const val LOCKDOWN_OFF_SAYS = "Lockdown is off: everything asks first as your settings say."
    const val LOCKDOWN_ON_LABEL = "Turn on Lockdown"
    const val LOCKDOWN_PC_ONLY =
        "Lockdown can only be turned off on the PC (Settings, What asks first), with an approval " +
            "card and Windows Hello."
    const val LOCKDOWN_WAITING =
        "Waiting for your yes on the approval card, and Windows Hello, on your PC."

    /** Home's line while Lockdown is on - the desktop bar's strip, in the phone's place. */
    const val LOCKDOWN_BAR_LABEL = "Lockdown is on"
    const val LOCKDOWN_HOME_LINE =
        "Everything that would leave the PC asks you first, and anything that runs by itself " +
            "has stopped. It can be turned off only on the PC: Settings, What asks first."

    /** Said when a PC not yet updated refuses an approval from the phone. */
    const val APPROVE_ON_PC =
        "Approve this one on the PC - it needs Windows Hello there. Deny still works here."

    /**
     * FULL GITHUB MODE (2026-11-25) - the owner's ask for "a full github mode ...
     * full parity with less restrictions and less cards". ONE PC setting, shown
     * on the phone as a read-only row in the tools card: it says whether the
     * mode is on, the PC's own `effect` and `where`, and offers OFF when it is
     * on. ON is NEVER offered here - that is ONE card plus Windows Hello on the
     * PC, which refuses it `403 pc_only` from anywhere else, so
     * [githubModeOffBody] is the only body this app sends. A PC older than this
     * sends no `github_mode` object, and then no row is drawn at all.
     */
    const val GITHUB_MODE = "github_mode"
    const val GITHUB_MODE_TITLE = "GitHub mode"
    const val GITHUB_MODE_EFFECT =
        "Offers all twenty GitHub tools, and lets a GitHub question go to the cloud " +
            "without asking again. Asked in chat, turning it on also makes the fix loop ask " +
            "once for that chat, not once per file. Merge, push, open PR, comment, re-run, " +
            "create a repo, labels, edit and review each keep their own card."
    const val GITHUB_MODE_WHERE =
        "Settings, What asks first, on this PC - turning it on needs Windows Hello. Either " +
            "app can turn it off."
    /** The row's state, in the same words the tools rows use ("On: ..." / "Off: ..."). */
    const val GITHUB_MODE_ON =
        "On: all twenty GitHub tools are offered, and the fix loop asks once for this conversation."
    const val GITHUB_MODE_OFF =
        "Off: the fix loop asks once per file, and the tools are offered only as the group " +
            "switch says."
    /** The one control the phone offers for the mode: turn it OFF. */
    const val GITHUB_MODE_OFF_LABEL = "Turn off GitHub mode"

    /** The actions the apps may switch - `jarvis_asks_first.SWITCHABLE`. */
    val SWITCHABLE = listOf(
        "calendar_read", "email_read", "notes_search", "home_read",
        "append_obsidian_daily", "append_logseq_journal", "create_joplin_note",
        // 2026-10-08: the five rows the audit found running without asking and
        // switchable nowhere. browse_model_catalog (leaves this PC) and
        // rollback_model (the undo for a switch must never wait) stay off.
        "read_files_readonly", "read_joplin_note", "read_logseq_page",
        "create_logseq_page", "power_manage",
        // 2026-11-10 23:00 PT, the owner's "make GitHub reads card-free": the
        // one action the four GitHub read tools share. The phone shows the row
        // read-only like every other loosening switch; turning it ON (stricter)
        // is the only direction it sends. READS ONLY - nothing on GitHub changes.
        "github_inspect",
        // 2026-12-12, the owner's phone trust levels: opening an app they named
        // or pressing a media key, and reading the screen of an app they named.
        "phone_everyday", "phone_screen_read",
        // Reading a window you named on the PC (ships asking).
        "computer_read_named",
    )

    /**
     * "Reading a website you named" (2026-12-12, the owner's trust levels;
     * `jarvis_asks_first.BROWSER_ACTION`): its own box with three choices, each
     * with its pros and cons. "Always ask" is at once, never held. The other
     * two raise ONE always-checked card, approved here with the phone's own
     * fingerprint or PIN (the owner's pick, 2026-12-20), and are shut while
     * Lockdown is on ([Browser.canLoosen] false).
     */
    const val BROWSER_ACTION = "browser_read_named"
    val BROWSER_MODES = listOf("ask", "app", "file")
    const val BROWSER_CARD =
        "The other two choices take one approval card: approve it on your phone with your " +
            "fingerprint or PIN, or on the PC with Windows Hello. \"Always ask\" works at once, from " +
            "either app."
    const val BROWSER_LOCKED =
        "Lockdown is on, so Atlas can only ask before reading a website. Turn Lockdown off " +
            "first to choose one of the other two."

    data class BrowserChoice(val id: String, val label: String, val pros: String, val cons: String)

    data class Browser(
        val mode: String,
        val on: Boolean,
        val label: String,
        val detail: String,
        val why: String,
        val choices: List<BrowserChoice>,
        val fileHelp: String,
        val waiting: String,
        val last: String,
        val canLoosen: Boolean = false,
    )

    /**
     * The box on the phone: its lines, and the choices it offers as buttons -
     * every choice but the current one, the looser two only while
     * [Browser.canLoosen] and no card is already waiting.
     */
    data class BrowserView(val show: Boolean, val lines: List<String>, val offers: List<BrowserChoice>) {
        val canAsk: Boolean get() = offers.any { it.id == "ask" }
    }

    fun browserView(b: Browser?): BrowserView {
        if (b == null) return BrowserView(false, emptyList(), emptyList())
        val lines = buildList {
            if (b.why.isNotEmpty()) add(b.why.replaceFirstChar { it.uppercase() } + ".")
            if (b.waiting.isNotEmpty()) add(b.waiting) else if (b.last.isNotEmpty()) add(b.last)
            if (b.mode == "file") {
                add(if (b.on) "Your settings file has the line, so it is on."
                    else "It is off until you add the line yourself. ${b.fileHelp}")
            }
            add(if (b.canLoosen) BROWSER_CARD else BROWSER_LOCKED)
        }
        val offers = b.choices.filter { c ->
            if (c.id == "ask") b.mode != "ask" || b.waiting.isNotEmpty()
            else b.canLoosen && b.waiting.isEmpty() && c.id != b.mode
        }
        return BrowserView(true, lines, offers)
    }

    /** "Always ask": at once, never held. */
    fun browserAskBody(): String = "{\"action\":\"$BROWSER_ACTION\",\"mode\":\"ask\"}"

    /** Any of the three browser choices; null for anything else. */
    fun browserModeBody(mode: String): String? =
        if (mode in BROWSER_MODES) "{\"action\":\"$BROWSER_ACTION\",\"mode\":\"$mode\"}" else null

    /**
     * "Notes Atlas keeps about your apps" (2026-12-13;
     * `jarvis_asks_first.APP_NOTES_ACTION`): three choices with their pros and
     * cons, and the saved notes, each with a Forget. "offer", "off" and Forget
     * ([appNotesForgetBody]) are at once, never held. "auto" raises ONE
     * always-checked card, approved here with the phone's own fingerprint or
     * PIN (the owner's pick, 2026-12-20), and is shut while Lockdown is on.
     */
    const val APP_NOTES_ACTION = "app_notes"
    val APP_NOTES_MODES = listOf("offer", "auto", "off")
    const val APP_NOTES_CARD =
        "Saving automatically takes one approval card: approve it on your phone with your " +
            "fingerprint or PIN, or on the PC with Windows Hello. The other two choices work at " +
            "once, from either app."
    const val APP_NOTES_LOCKED =
        "Lockdown is on, so Atlas cannot save app notes by itself. Turn Lockdown off first to " +
            "choose that."
    const val APP_NOTES_NONE = "No app notes are saved yet."

    fun appNotesForgetAsk(app: String): String =
        "Forget this note about ${app.ifEmpty { "this app" }}? This cannot be undone."

    private val NOTE_ID = Regex("^[A-Za-z0-9_-]{1,64}$")

    data class AppNote(val id: String, val app: String, val text: String, val how: String)

    data class AppNotes(
        val mode: String,
        val label: String,
        val detail: String,
        val why: String,
        val choices: List<BrowserChoice>,
        val notes: List<AppNote>,
        val waiting: String,
        val last: String,
        val canLoosen: Boolean = false,
    )

    /**
     * The box on the phone: its lines, and the choices it offers as buttons -
     * every choice but the current one, "auto" only while [AppNotes.canLoosen]
     * and no card is already waiting.
     */
    data class AppNotesView(val show: Boolean, val lines: List<String>, val offers: List<BrowserChoice>)

    fun appNotesView(n: AppNotes?): AppNotesView {
        if (n == null) return AppNotesView(false, emptyList(), emptyList())
        val lines = buildList {
            if (n.why.isNotEmpty()) add(n.why.replaceFirstChar { it.uppercase() } + ".")
            if (n.waiting.isNotEmpty()) add(n.waiting) else if (n.last.isNotEmpty()) add(n.last)
            add(if (n.canLoosen) APP_NOTES_CARD else APP_NOTES_LOCKED)
            if (n.notes.isEmpty()) add(APP_NOTES_NONE)
        }
        val offers = n.choices.filter { c ->
            if (c.id == "auto") n.canLoosen && n.waiting.isEmpty() && n.mode != "auto"
            else c.id != n.mode || n.waiting.isNotEmpty()
        }
        return AppNotesView(true, lines, offers)
    }

    /** An app-notes choice body: "offer", "auto" or "off"; null for anything else. */
    fun appNotesModeBody(mode: String): String? =
        if (mode in APP_NOTES_MODES) "{\"action\":\"$APP_NOTES_ACTION\",\"mode\":\"$mode\"}" else null

    /** Forget one note. Null for an id the PC would not have given. */
    fun appNotesForgetBody(id: String): String? =
        if (NOTE_ID.matches(id)) "{\"action\":\"$APP_NOTES_ACTION\",\"forget\":\"$id\"}" else null

    data class Switch(val asks: Boolean, val canLoosen: Boolean)

    data class Row(
        val id: String,
        val action: String,
        val title: String,
        val says: String,
        val note: String,
        val fixed: Boolean,
        val lights: Boolean,
        val switch: Switch?,
    )

    data class Group(val title: String, val rows: List<Row>)

    data class Waiting(val action: String, val title: String, val said: String)

    data class Last(val outcome: String, val action: String, val message: String)

    data class Lights(
        val on: Boolean,
        val waiting: Boolean,
        val last: String,
        val lastOutcome: String,
        val why: String,
    )

    // --- The switchable tools (2026-10-31; unlocked 2026-11-04) --------------
    //
    // The PC offers a one-tool switch for EVERY tool the AI model can be
    // offered - 49 at 2026-11-05 (48 at 2026-11-04, the owner's decision that
    // day; raw Tier C set and everyday helpers included), up from 21 - in seven
    // groups, plus the
    // vault organizer's own switch and the three tools that have no switch of
    // their own because their own switch decides them (the data and maths
    // sandbox and the two web-search conversation tools). The PHONE IS
    // READ-ONLY here (`can_enable` is false for a request that did not come
    // from the PC): it shows every switch and its state in the PC's own labels
    // and says, plainly, that the PC is where they are changed. No new route,
    // no approval, no write.

    /** The PC's own sentence for a switch page opened away from the PC. */
    const val TOOLS_PC_ONLY =
        "Offering a tool to the AI model can only be turned on from the PC (Settings, What asks " +
            "first). It takes one approval card - approve it on the PC with Windows Hello, or " +
            "on your phone with its own fingerprint or PIN."

    /** The read-only state lines the phone draws for one tool. */
    const val TOOLS_ON = "On: the AI model is offered this."
    const val TOOLS_OFF = "Off: the AI model is not offered this."
    const val TOOLS_NOT_SWITCHABLE_TITLE = "Not a switch on this page"

    /** The vault organizer's own state lines (it is not a tool switch). */
    const val TOOLS_VAULT_ON = "On: it can plan a tidy-up; the PC writes nothing until its one card."
    const val TOOLS_VAULT_OFF = "Off: nothing is planned or changed."

    data class ToolSwitch(
        val id: String,
        val title: String,
        val group: String,
        val on: Boolean,
        val waiting: Boolean,
        val last: String,
    )

    data class ToolGroup(val title: String, val rows: List<ToolSwitch>)

    /** The vault organizer's own switch, shown beside the tool switches. */
    data class VaultSwitch(
        val title: String,
        val what: String,
        val on: Boolean,
        val waiting: Boolean,
    )

    /** The tools that have no switch of their own (their own switch decides them). */
    data class ToolsNotSwitchable(val labels: List<Pair<String, String>>, val why: String)

    /**
     * The tools this build offers that the owner's own `[tools].enabled` does
     * not name yet (2026-11-06, the owner's ruling Q7). One subtle
     * "New — currently off" pill at the top of the tools card; the phone can
     * only read it, because turning one on is a PC-only card.
     */
    data class NewOff(val label: String, val why: String, val titles: List<String>)

    data class Tools(
        val label: String,
        val detail: String,
        val canEnable: Boolean,
        val groups: List<ToolGroup>,
        val vault: VaultSwitch?,
        val notSwitchable: ToolsNotSwitchable?,
        val newOff: NewOff? = null,
        /** FULL GITHUB MODE (2026-11-25); null from a PC older than it. */
        val githubMode: GithubMode? = null,
    )

    /**
     * FULL GITHUB MODE as the PC sends it: `on`, `can_enable`, `effect` and
     * `where` - those four keys and nothing else. The words fall back to this
     * file's own copy of the contract only if a half-updated PC omits them.
     */
    data class GithubMode(
        val on: Boolean,
        val canEnable: Boolean,
        val effect: String,
        val where: String,
    )

    /** The mode's row: what to draw, and whether OFF may be offered. */
    data class GithubModeView(
        val show: Boolean,
        val on: Boolean,
        val state: String,
        val lines: List<String>,
        val canTurnOff: Boolean,
    )

    /**
     * The mode's row on the phone: read-only except OFF. The phone never offers
     * ON (that is one card plus Windows Hello on the PC, refused from here), and
     * OFF is one tap and is never held - it only takes something away.
     */
    fun githubModeView(m: GithubMode?): GithubModeView {
        if (m == null) return GithubModeView(false, false, "", emptyList(), false)
        return GithubModeView(
            show = true,
            on = m.on,
            state = if (m.on) GITHUB_MODE_ON else GITHUB_MODE_OFF,
            lines = listOf(m.effect, m.where),
            canTurnOff = m.on,
        )
    }

    /** The one body the phone sends for the mode: OFF. Never ON. */
    fun githubModeOffBody(): String = "{\"tool\":\"$GITHUB_MODE\",\"enabled\":false}"

    /** One tool's state in words - the phone shows it, never changes it. */
    fun toolState(r: ToolSwitch): String = when {
        r.waiting -> WAITING
        r.on -> TOOLS_ON
        else -> TOOLS_OFF
    }

    /** The vault organizer's state, in the same shape. */
    fun vaultState(v: VaultSwitch): String = when {
        v.waiting -> WAITING
        v.on -> TOOLS_VAULT_ON
        else -> TOOLS_VAULT_OFF
    }

    /** Offline mode (2026-12-22, `jarvis_offline.py`); null from an older PC. */
    data class Offline(
        val on: Boolean,
        val waiting: Boolean,
        val label: String,
        val detail: String,
        val says: String,
        val last: String,
    )

    fun offline(o: JsonObject): Offline? {
        val on = o.flag("on") ?: return null
        return Offline(
            on = on,
            waiting = o.flag("waiting") == true,
            label = o.text("label") ?: "Offline mode",
            detail = o.text("detail") ?: "",
            says = o.text("says") ?: if (on) "Offline mode is on." else "Offline mode is off.",
            last = o.text("last") ?: "",
        )
    }

    /** On at once; off raises one approval card on the PC. */
    fun offlineBody(on: Boolean): String = "{\"action\":\"offline\",\"ask\":$on}"

    /** Lockdown's state, as the PC says it; null from a PC without it. */
    data class Lockdown(
        val on: Boolean,
        val waiting: Boolean,
        val last: String,
        val lastOutcome: String,
        val why: String,
        val says: String,
    )

    data class View(
        val title: String,
        val detail: String,
        val groups: List<Group>,
        val canLoosen: Boolean,
        val waiting: Waiting?,
        val last: Last?,
        val lights: Lights?,
        val lockdown: Lockdown? = null,
        val offline: Offline? = null,
        val tools: Tools? = null,
        val browser: Browser? = null,
        val appNotes: AppNotes? = null,
        val level: Level? = null,
    )

    /** The security level's action name (2026-12-26, `jarvis_security_level.NAME`). */
    const val SECURITY_LEVEL_ACTION = "security_level"
    val SECURITY_LEVELS = listOf("minimal", "moderate", "maximum")

    /** One level as the PC describes it. [lower] is true when picking it needs a card. */
    data class LevelChoice(val id: String, val label: String, val says: String, val lower: Boolean)

    /** `view.level`, as the PC says it; null from a PC without security levels. */
    data class Level(
        val level: String,
        val title: String,
        val detail: String,
        val flexible: String,
        val why: String,
        val waiting: String,
        val last: String,
        val choices: List<LevelChoice>,
    )

    private fun level(o: JsonObject): Level? {
        val now = o.text("level")?.takeIf { it in SECURITY_LEVELS } ?: return null
        val choices = (o["choices"] as? JsonArray)?.mapNotNull { el ->
            val c = el as? JsonObject ?: return@mapNotNull null
            val id = c.text("id")?.takeIf { it in SECURITY_LEVELS } ?: return@mapNotNull null
            LevelChoice(id, c.text("label") ?: id, c.text("says") ?: "", c.flag("lower") == true)
        } ?: return null
        return Level(
            level = now,
            title = o.text("title") ?: "Security level",
            detail = o.text("detail") ?: "",
            flexible = o.text("flexible") ?: "",
            why = o.text("why") ?: "",
            waiting = (o["waiting"] as? JsonObject)?.text("said") ?: "",
            last = (o["last"] as? JsonObject)?.text("message") ?: "",
            choices = choices,
        )
    }

    /** The lines under the three choices: why, then the waiting card or what happened last. */
    fun levelLines(l: Level): List<String> = buildList {
        if (l.why.isNotEmpty()) add(l.why)
        if (l.waiting.isNotEmpty()) add(l.waiting) else if (l.last.isNotEmpty()) add(l.last)
    }

    /**
     * Whether [c] can be pressed: never the level in force. A higher level is
     * never held (it only makes Atlas ask more); a lower one raises a card, so
     * it needs a live link and no card already waiting.
     */
    fun levelCanPick(l: Level, c: LevelChoice, live: Boolean): Boolean =
        c.id != l.level && (!c.lower || (live && l.waiting.isEmpty()))

    /** The body of one level change, or null for a word that is not a level. */
    fun levelBody(level: String): String? =
        if (level in SECURITY_LEVELS) "{\"action\":\"$SECURITY_LEVEL_ACTION\",\"level\":\"$level\"}" else null

    /** `GET /api/asks_first`, read - or null when it is not one (an older PC). */
    fun parse(body: JsonObject): View? {
        if (body.flag("available") == false) return null
        val groups = (body["groups"] as? JsonArray)?.mapNotNull { el ->
            val g = el as? JsonObject ?: return@mapNotNull null
            val rows = (g["rows"] as? JsonArray)?.mapNotNull { r ->
                (r as? JsonObject)?.let(::row)
            } ?: return@mapNotNull null
            Group(g.text("title") ?: "", rows)
        } ?: return null
        if (groups.isEmpty()) return null
        val w = body["waiting"] as? JsonObject
        val l = body["last"] as? JsonObject
        return View(
            title = body.text("title") ?: TITLE,
            detail = body.text("detail") ?: DETAIL,
            groups = groups,
            canLoosen = body.flag("can_loosen") == true,
            waiting = w?.let { Waiting(it.text("action") ?: "", it.text("title") ?: "", it.text("said") ?: WAITING) },
            last = l?.let { Last(it.text("outcome") ?: "", it.text("action") ?: "", it.text("message") ?: "") },
            lights = (body["lights"] as? JsonObject)?.let(::lights),
            level = (body["level"] as? JsonObject)?.let(::level),
            lockdown = (body["lockdown"] as? JsonObject)?.let(::lockdown),
            offline = (body["offline"] as? JsonObject)?.let(::offline),
            tools = (body["tools"] as? JsonObject)?.let(::tools),
            browser = (body["browser"] as? JsonObject)?.let(::browser),
            appNotes = (body["app_notes"] as? JsonObject)?.let(::appNotes),
        )
    }

    private fun browser(o: JsonObject): Browser? {
        val mode = o.text("mode")?.takeIf { it in BROWSER_MODES } ?: return null
        val choices = (o["choices"] as? JsonArray)?.mapNotNull { el ->
            val c = el as? JsonObject ?: return@mapNotNull null
            val id = c.text("id")?.takeIf { it in BROWSER_MODES } ?: return@mapNotNull null
            BrowserChoice(id, c.text("label") ?: "", c.text("pros") ?: "", c.text("cons") ?: "")
        } ?: return null
        return Browser(
            mode = mode,
            on = o.flag("on") == true,
            label = o.text("label") ?: "",
            detail = o.text("detail") ?: "",
            why = o.text("why") ?: "",
            choices = choices,
            fileHelp = o.text("file_help") ?: "",
            waiting = (o["waiting"] as? JsonObject)?.text("said") ?: "",
            last = (o["last"] as? JsonObject)?.text("message") ?: "",
            canLoosen = o.flag("can_loosen") == true,
        )
    }

    private fun appNotes(o: JsonObject): AppNotes? {
        val mode = o.text("mode")?.takeIf { it in APP_NOTES_MODES } ?: return null
        val choices = (o["choices"] as? JsonArray)?.mapNotNull { el ->
            val c = el as? JsonObject ?: return@mapNotNull null
            val id = c.text("id")?.takeIf { it in APP_NOTES_MODES } ?: return@mapNotNull null
            BrowserChoice(id, c.text("label") ?: "", c.text("pros") ?: "", c.text("cons") ?: "")
        } ?: return null
        val notes = (o["notes"] as? JsonArray)?.mapNotNull { el ->
            val x = el as? JsonObject ?: return@mapNotNull null
            val id = x.text("id")?.takeIf { NOTE_ID.matches(it) } ?: return@mapNotNull null
            AppNote(id, x.text("app") ?: "", x.text("text") ?: "", x.text("how") ?: "")
        } ?: emptyList()
        return AppNotes(
            mode = mode,
            label = o.text("label") ?: "",
            detail = o.text("detail") ?: "",
            why = o.text("why") ?: "",
            choices = choices,
            notes = notes,
            waiting = (o["waiting"] as? JsonObject)?.text("said") ?: "",
            last = (o["last"] as? JsonObject)?.text("message") ?: "",
            canLoosen = o.flag("can_loosen") == true,
        )
    }

    private fun lockdown(o: JsonObject): Lockdown? {
        val on = o.flag("on") ?: return null
        val last = o["last"] as? JsonObject
        return Lockdown(
            on = on,
            waiting = o.flag("waiting") == true,
            last = last?.text("message") ?: "",
            lastOutcome = last?.text("outcome") ?: "",
            why = o.text("why") ?: "",
            says = o.text("says") ?: if (on) LOCKDOWN_ON_SAYS else LOCKDOWN_OFF_SAYS,
        )
    }

    /**
     * Lockdown's box on the phone: its lines, and whether "Turn on Lockdown"
     * is offered - only while it is off. Never held on a stale link: it only
     * makes Jarvis ask more. Once on, the phone cannot turn it off; the
     * lines say where to.
     */
    data class LockdownView(val show: Boolean, val on: Boolean, val lines: List<String>, val canTurnOn: Boolean)

    fun lockdownView(k: Lockdown?): LockdownView {
        if (k == null) return LockdownView(false, false, emptyList(), false)
        val lines = buildList {
            add(k.says)
            if (k.why.isNotEmpty()) add(k.why.replaceFirstChar { it.uppercase() } + ".")
            if (k.waiting) add(LOCKDOWN_WAITING)
            else if (k.last.isNotEmpty() && k.lastOutcome != "off") add(k.last)
            if (k.on) add(LOCKDOWN_PC_ONLY)
        }
        return LockdownView(true, k.on, lines, canTurnOn = !k.on)
    }

    /** The one Lockdown body the phone sends: ON. Never OFF. */
    fun lockdownBody(): String = "{\"action\":\"$LOCKDOWN_ACTION\",\"ask\":true}"

    /**
     * Whether Lockdown is on, from `/api/version`'s `capabilities.lockdown`
     * or the `lockdown` event's data (`{"on": bool}`) - null for anything
     * else (an older PC).
     */
    fun lockdownFrom(o: JsonObject?): Boolean? = o?.flag("on")

    /**
     * Whether the PC's security level is Maximum, from `/api/version`'s
     * `capabilities.security_level` or the `security_level` event's data
     * (`{"level": str}`) - null for anything else (an older PC). A level this
     * phone does not know is treated as Maximum, so it asks more, not less.
     */
    fun maximumFrom(o: JsonObject?): Boolean? {
        val level = (o?.get("level") as? JsonPrimitive)?.takeIf { it.isString }?.content ?: return null
        return level != "moderate" && level != "minimal"
    }

    /** What Home says about trusted mode: the PC's own words. [open] is false
     *  for the summary of a window that has ended. */
    data class Trusted(val text: String, val open: Boolean)

    /**
     * The `trusted` event's data, or `trusted` in `/api/asks_first`
     * (jarvis_trusted.py, 2026-12-23). Null when there is nothing to say:
     * an older PC, or no window since it started.
     */
    fun trustedFrom(o: JsonObject?): Trusted? {
        if (o == null) return null
        val open = o.flag("on") == true
        val text = o.text(if (open) "line" else "ended")
        return if (text.isNullOrBlank()) null else Trusted(text, open)
    }

    private fun tools(o: JsonObject): Tools? {
        val label = o.text("label") ?: return null
        val items = (o["items"] as? JsonArray)?.mapNotNull { el ->
            val it = el as? JsonObject ?: return@mapNotNull null
            val id = it.text("id") ?: return@mapNotNull null
            val last = (it["last"] as? JsonObject)?.text("message") ?: ""
            ToolSwitch(
                id = id,
                title = it.text("title") ?: id,
                group = it.text("group") ?: "",
                on = it.flag("on") == true,
                waiting = it.flag("waiting") == true,
                last = last,
            )
        } ?: emptyList()
        val byId = items.associateBy { it.id }
        val groups = (o["groups"] as? JsonArray)?.mapNotNull { el ->
            val g = el as? JsonObject ?: return@mapNotNull null
            val title = g.text("title") ?: ""
            val ids = (g["ids"] as? JsonArray)?.mapNotNull { id -> (id as? JsonPrimitive)?.contentOrNull } ?: emptyList()
            ToolGroup(title, ids.mapNotNull(byId::get))
        } ?: emptyList()
        val vaultObj = o["vault"] as? JsonObject
        val vault = vaultObj?.let {
            val title = it.text("title") ?: return@let null
            VaultSwitch(
                title = title,
                what = it.text("what") ?: "",
                on = it.flag("on") == true,
                waiting = it.flag("waiting") == true,
            )
        }
        val no = o["not_switchable"] as? JsonObject
        val notSwitchable = no?.let {
            val labelsObj = it["labels"] as? JsonObject
            val labels = labelsObj?.entries?.mapNotNull { e ->
                val title = (e.value as? JsonPrimitive)?.takeIf { p -> p.isString }?.contentOrNull
                if (title.isNullOrEmpty()) null else e.key to title
            } ?: emptyList()
            ToolsNotSwitchable(labels = labels, why = it.text("why") ?: "")
        }
        // "New — currently off" (2026-11-06, Q7). Absent from an older PC, and
        // then the card simply draws no pill.
        val newOff = (o["new_off"] as? JsonObject)?.let { n ->
            val titles = (n["items"] as? JsonArray)?.mapNotNull { el ->
                val item = el as? JsonObject ?: return@mapNotNull null
                item.text("title") ?: item.text("id")
            } ?: emptyList()
            NewOff(
                label = n.text("label") ?: "New — currently off",
                why = n.text("why") ?: "",
                titles = titles,
            )
        }
        // FULL GITHUB MODE (2026-11-25): a separate object beside `vault`, never
        // an item. A PC older than it sends none, so the plate draws no row and
        // nothing is invented.
        val githubMode = (o["github_mode"] as? JsonObject)?.let { m ->
            val on = m.flag("on") ?: return@let null
            GithubMode(
                on = on,
                canEnable = m.flag("can_enable") == true,
                effect = m.text("effect") ?: GITHUB_MODE_EFFECT,
                where = m.text("where") ?: GITHUB_MODE_WHERE,
            )
        }
        return Tools(
            label = label,
            detail = o.text("detail") ?: "",
            canEnable = o.flag("can_enable") == true,
            groups = groups.ifEmpty { listOf(ToolGroup("", items)) },
            vault = vault,
            notSwitchable = notSwitchable,
            newOff = newOff,
            githubMode = githubMode,
        )
    }

    private fun row(o: JsonObject): Row? {
        val id = o.text("id") ?: return null
        val action = o.text("action") ?: ""
        val sw = (o["switch"] as? JsonObject)?.let { s ->
            s.flag("asks")?.let { Switch(it, s.flag("can_loosen") == true) }
        }
        return Row(
            id = id,
            action = action,
            title = o.text("title") ?: id,
            says = o.text("says") ?: "",
            note = o.text("note") ?: "",
            fixed = o.flag("fixed") == true,
            lights = o.flag("lights") == true,
            // A switch on an action off the list is dropped: the PC refuses it anyway.
            switch = if (action in SWITCHABLE) sw else null,
        )
    }

    private fun lights(o: JsonObject): Lights? {
        val on = o.flag("on") ?: return null
        val last = o["last"] as? JsonObject
        return Lights(
            on = on,
            waiting = o.flag("waiting") == true,
            last = last?.text("message") ?: "",
            lastOutcome = last?.text("outcome") ?: "",
            why = o.text("why") ?: "",
        )
    }

    /** A read that failed because this PC does not have the page. */
    fun missing(error: ApiError): Boolean =
        error == ApiError.NotFound || error == ApiError.NotAvailable ||
            (error is ApiError.Server && error.code == 501)

    /** A row's first line: "Read your calendar - Does it without asking". */
    fun heading(r: Row): String = "${r.title} - ${r.says}"

    /**
     * One "Ask me first" switch on the phone: [SwitchView.enabled] only to
     * turn it ON (stricter) - never held on a stale link. Once it asks, the
     * phone cannot turn it off; the line says where to.
     */
    data class SwitchView(val checked: Boolean, val enabled: Boolean, val lines: List<String>)

    fun switchView(r: Row, v: View): SwitchView? {
        val s = r.switch ?: return null
        val waitingHere = v.waiting?.action == r.action && r.action.isNotEmpty()
        val checked = s.asks || waitingHere
        // Where to loosen it is in the row's own note (the PC adds
        // PHONE_LOOSEN to it for a request that is not from the PC).
        val lines = buildList {
            if (waitingHere) add(v.waiting?.said ?: WAITING)
            val last = v.last
            if (last != null && last.action == r.action && last.message.isNotEmpty() &&
                last.outcome != "loosened" && !waitingHere
            ) add(last.message)
        }
        return SwitchView(checked = checked, enabled = !checked, lines = lines)
    }

    /** The body of a stricter switch: the only kind the phone sends. */
    fun stricterBody(action: String): String? =
        if (action in SWITCHABLE) "{\"action\":\"$action\",\"ask\":true}" else null

    /**
     * The lights switch: checked while on or while an ON card waits; ON is
     * held on a stale link (rule 4), OFF never - the desktop's `lightsView`.
     */
    data class LightsView(val show: Boolean, val checked: Boolean, val canChange: Boolean, val lines: List<String>)

    fun lightsView(l: Lights?, live: Boolean): LightsView {
        if (l == null) return LightsView(false, false, false, emptyList())
        val lines = buildList {
            if (l.waiting) add(LIGHTS_WAITING)
            else if (l.last.isNotEmpty() && l.lastOutcome != "enabled") add(l.last)
            if (l.why.isNotEmpty()) add(l.why.replaceFirstChar { it.uppercase() } + ".")
        }
        val checked = l.on || l.waiting
        return LightsView(true, checked, checked || live, lines)
    }

    fun lightsBody(on: Boolean): String = "{\"enabled\":$on}"

    /** The sentence to show after a change, from the PC's own answer. */
    fun said(outcome: DesktopWrite.Outcome): String = when (outcome) {
        is DesktopWrite.Outcome.Done -> outcome.said ?: "Done."
        is DesktopWrite.Outcome.Waiting -> outcome.said ?: LIGHTS_WAITING
        is DesktopWrite.Outcome.Refused -> "Not changed. " + outcome.why
    }

    private fun JsonObject.text(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }

    private fun JsonObject.flag(key: String): Boolean? =
        (this[key] as? JsonPrimitive)?.takeIf { it !is JsonNull && !it.isString }?.booleanOrNull
}
