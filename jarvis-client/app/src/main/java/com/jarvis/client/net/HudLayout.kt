package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.put

/**
 * The phone's editable Home HUD: the one layout model (the Android `A1`-`A4`
 * slice of the editable-HUD design, 2026-10-22). No Android in this file, so
 * every rule runs on a plain JVM in `HudLayoutTest` - exactly the desktop's
 * `hud-layout.js` idea (docs/ARCHITECTURE.md section 8, H1/H2), adapted to
 * this screen's own geometry and card ids.
 *
 * WHAT IT IS, IN PLAIN WORDS. The app's cards are arranged in four ordered
 * sections. Home is ONE BOX since 2026-11-30 (the owner's choice 1A): right
 * above the chat box it keeps only the safety controls ([homeStrip]), and the
 * cards of the hero, the body and the bottom composer open from its "Cards"
 * button ([homeCards]). The fourth section, the top strip, is SPLIT since
 * 2026-11-10 (the owner's ask: the strip sat on top of Home and took the room
 * the conversation needed): its safety cards are in that Home row, and its
 * ordinary cards open from the app's More menu ([moreStrip]). Every HOME CARD
 * lives in one section in a chosen order. This
 * module says which cards exist, which arrangement each of the five built-in
 * presets is, and how an untrusted document (a hand-edited one, one pasted from
 * a computer, an old one) becomes a safe layout.
 *
 * THE CARD IDS ARE THE GENERATED CATALOGUE'S. Every ordinary card is one
 * `MenuCatalog` id this phone actually has (`Menu.phone == true`), so a card
 * can never name a menu this app does not have, and the hide/fold rules the
 * rest of the app already uses keep working. The four safety surfaces
 * (approvals, Live/Stop, the connection, the emergency stop) are fixed ids
 * here, not catalogue menus, because the catalogue is about tidying settings;
 * they are PROTECTED: no preset and no import may remove them (ruling 25's
 * phone equivalent), and a missing one is put back in its default section by
 * [normalize].
 *
 * INDICATORS ARE NOT CARDS. App lock, the rush latch and a stale event stream
 * are drawn whenever they apply and are never editable, never hidden, never
 * moved (ruling: a safety warning cannot be dismissed by a layout).
 *
 * NO FREE (x, y) GRID. On a phone the sections ARE the layout: the body takes
 * one column below [TWO_COLUMN_DP] dp and two above it, and the browser - here
 * Compose's own rows - does the reflow. `x`/`y` are therefore never stored; a
 * document that carries them is accepted and they are dropped.
 *
 * NO NEW DEPENDENCY. kotlinx.serialization is already this app's JSON layer
 * (`JarvisJson`), and the layout is built with it rather than a hand parser.
 */
object HudLayout {

    /** The version of the document shape this build reads and writes. */
    const val VERSION = 1

    /**
     * The top strip's section id. Its safety cards are on Home, drawn
     * COMPACT ([homeStrip]); the rest open from the **More menu** ([moreStrip]).
     * The id is still `top_strip` and is never renamed: a layout the owner saved
     * keeps its cards where he put them. The words the owner reads for it are
     * still "Top strip" (`ui/screens/EditHudScreen.kt`'s `HUD_SECTION_WORDS`).
     */
    const val TOP_STRIP = "top_strip"
    const val HERO = "hero"
    const val BODY = "body"
    const val COMPOSER = "composer"

    /**
     * Every section, in the order the editor lists them: the three full-card
     * Home sections first, in the order the Cards list draws them, then the top
     * strip (the safety row on Home and the More menu's cards).
     */
    val SECTIONS = listOf(HERO, BODY, COMPOSER, TOP_STRIP)

    /**
     * The sections Home's "Cards" button draws as FULL-WIDTH CARDS, in order
     * ([homeCards]). It does not include [TOP_STRIP]: since 2026-11-10 that
     * section is split - its safety cards are drawn by [homeStrip] as one
     * compact row (they must stay on Home: a safety control is never hidden
     * behind a menu), and its ordinary cards open from the More menu
     * ([moreStrip]).
     */
    val HOME_SECTIONS = listOf(HERO, BODY, COMPOSER)

    /** The narrowest width (dp) at which the body draws two columns. */
    const val TWO_COLUMN_DP = 600

    // ---- the safety surfaces (fixed ids; never hideable, never imported out)
    const val APPROVALS = "approvals"
    const val LIVE = "live"
    const val EMERGENCY_STOP = "emergency_stop"

    /**
     * Every card the Home HUD can draw. `menu` is the generated catalogue id
     * backing it (null for the fixed safety surfaces); a [safety] card may never
     * be hidden and is forced present by [normalize] - and when it sits in
     * [TOP_STRIP] it is drawn on Home as a compact row ([homeStrip]), never
     * offered from the More menu alone.
     */
    data class Card(
        val id: String,
        val title: String,
        val about: String,
        val section: String,
        val menu: String? = null,
        val safety: Boolean = false,
        val indicator: Boolean = false,
    )

    /** The always-drawn warnings: derived state, never a card, never editable. */
    val INDICATORS = listOf(
        Card("indicator.app-lock", "App lock is on", "Safety: it must never vanish from the screen.", TOP_STRIP, indicator = true),
        Card("indicator.rush-latch", "Text tried to rush you", "Safety: it must never vanish from the screen.", TOP_STRIP, indicator = true),
        Card("indicator.stale-stream", "The event stream is stale", "Safety: it must never vanish from the screen.", TOP_STRIP, indicator = true),
    )

    /**
     * The home cards, in their default section. The menu-backed ones are REAL
     * catalogue ids (the phone's own), so the same hiding and the same words
     * apply here as everywhere else.
     *
     * THE TOP STRIP IS SPLIT (2026-11-10). Its two SAFETY cards - the approvals
     * queue and the emergency stop - stay on Home, drawn as one compact row
     * ([homeStrip]): the owner asked for the strip's height back, not for the
     * safety controls to hide behind a menu. Its three informational cards -
     * Right now, Attention budget and What Jarvis is doing - open from the More
     * menu ([moreStrip]), because they are things to check, not things to act
     * on in a hurry. The split is decided by `safety`, not by an edit, so no
     * preset, edit or pasted document can move the safety pair off Home (the
     * approvals and emergency stop can be moved between sections like any other
     * card, but they are forced present wherever they are).
     */
    val CARDS: List<Card> = listOf(
        // The three safety surfaces. Never hidden, never imported out.
        Card(APPROVALS, "Waiting for your yes", "The approvals queue: one card per tap.", TOP_STRIP, safety = true),
        Card(LIVE, "Live and Stop", "Talk back and forth, and the Stop button.", HERO, safety = true),
        Card(EMERGENCY_STOP, "Emergency stop", "Stops everything, at once. Never hidden.", TOP_STRIP, safety = true),
        // Ordinary cards: every one is a phone menu that already exists.
        //
        // Appearance is deliberately NOT a card here (removed 2026-11-02). The
        // owner asked for Appearance to be reachable only in Settings, and this
        // model's cards are Home surfaces: a Home HUD that could put an
        // Appearance card back would undo that with a layout. Its Settings row
        // keeps the feature, and `settings.appearance-card` is still the menu
        // that hides it there.
        Card("entry.voice-check", "Voice check", "Say one line and hear how it sounds.", HERO, menu = "entry.voice-check"),
        // The three "Now" cards: the top strip's informational half. They open
        // from the More menu beside the chat's own controls (2026-11-10).
        Card("brain.now.right-now", "Right now", "What Atlas is doing at this moment.", TOP_STRIP, menu = "brain.now.right-now"),
        Card("brain.now.budget", "Attention budget", "How much Jarvis may interrupt you today.", TOP_STRIP, menu = "brain.now.budget"),
        Card("brain.now.trace", "What Jarvis is doing", "The steps behind the last answer.", TOP_STRIP, menu = "brain.now.trace"),
        Card("brain.work.today", "Today", "Today's plan and what is left of it.", BODY, menu = "brain.work.today"),
        Card("brain.work.coming-up", "Coming up", "Timers, alarms, reminders and the to-do list.", BODY, menu = "brain.work.coming-up"),
        Card("brain.work.jobs", "Background jobs", "Work that outlives the conversation.", BODY, menu = "brain.work.jobs"),
        Card("brain.work.undo", "Undo shelf", "What can still be undone, in one tap.", BODY, menu = "brain.work.undo"),
        Card("brain.work.focus", "Focus session", "One job at a time, until the bell.", BODY, menu = "brain.work.focus"),
        Card("brain.work.quiz", "Quiz me on a text", "Questions made from your own words.", BODY, menu = "brain.work.quiz"),
        Card("brain.work.decks", "My study decks", "The fading-card decks and the radar.", BODY, menu = "brain.work.decks"),
        Card("brain.work.briefing", "Morning briefing", "The three lines worth reading first.", BODY, menu = "brain.work.briefing"),
        Card("brain.work.retirement", "Retirement what-if", "What the numbers look like later.", BODY, menu = "brain.work.retirement"),
        Card("brain.memory.learning", "Learning", "How much Jarvis remembers and whether it learns.", BODY, menu = "brain.memory.learning"),
        Card("brain.memory.topics", "Topics", "A mode for each topic of what Jarvis learns.", BODY, menu = "brain.memory.topics"),
        Card("brain.memory.profile", "Always keep in mind", "Facts pinned to every answer.", BODY, menu = "brain.memory.profile"),
        Card("brain.memory.wiki", "Wiki", "The wiki Jarvis builds from your notes.", BODY, menu = "brain.memory.wiki"),
        Card("brain.model.models", "Models", "Which model answers, and where it runs.", BODY, menu = "brain.model.models"),
        Card("brain.model.compute", "Compute", "What the cards are doing.", BODY, menu = "brain.model.compute"),
        Card("brain.model.skills", "Skills", "What Jarvis has been taught to do.", BODY, menu = "brain.model.skills"),
        Card("brain.trust.ledger", "Audit chain", "The record of what was approved and when.", BODY, menu = "brain.trust.ledger"),
        Card("brain.watch.watchlist", "GitHub watchlist", "Repos Jarvis watches for you.", BODY, menu = "brain.watch.watchlist"),
        Card("brain.projects.progress", "Progress", "How the projects are moving.", BODY, menu = "brain.projects.progress"),
        Card("settings.spending", "Spending", "Spending summaries from a bank file.", BODY, menu = "settings.spending"),
        Card("settings.hardware", "Hardware and models", "Your graphics cards and the three setups.", BODY, menu = "settings.hardware"),
        Card("settings.voice", "Voice", "Talk, read aloud, hands-free and sounds.", COMPOSER, menu = "settings.voice"),
        Card("settings.security", "Security", "App lock and unlocking with your fingerprint, face or PIN.", COMPOSER, menu = "settings.security"),
    )

    private val byId: Map<String, Card> = CARDS.associateBy { it.id }
    private val indicators: Set<String> = INDICATORS.map { it.id }.toSet()

    fun card(id: String): Card? = byId[id]

    fun isProtected(id: String): Boolean = byId[id]?.safety == true

    /** The cards a section holds by default, in order. */
    fun defaultSection(section: String): List<String> =
        CARDS.filter { it.section == section }.map { it.id }

    /** The default layout: every card in its own home section. */
    fun defaults(): Layout = Layout(
        version = VERSION,
        sections = SECTIONS.associateWith { defaultSection(it) },
    )

    /** A layout: one ordered list of card ids per section. */
    data class Layout(
        val version: Int = VERSION,
        val sections: Map<String, List<String>> = emptyMap(),
    ) {
        fun items(section: String): List<String> = sections[section].orEmpty()
        fun sectionOf(id: String): String? =
            HudLayout.SECTIONS.firstOrNull { id in items(it) }
        fun contains(id: String): Boolean = sectionOf(id) != null
        fun visibleCards(): List<String> = HudLayout.SECTIONS.flatMap { items(it) }
    }

    // ------------------------------------------------------------------ presets

    /**
     * A named arrangement. The five built-ins are READ-ONLY data; the owner
     * gets a copy with [duplicateToCustom] and then edits that copy (A3).
     */
    data class Preset(
        val id: String,
        val title: String,
        val about: String,
        val builtIn: Boolean,
        val layout: Layout,
    )

    fun preset(id: String): Preset? = BUILT_IN_PRESETS.firstOrNull { it.id == id }

    /** Merge one arrangement's sections over an otherwise empty layout. */
    private fun arrangement(vararg parts: Pair<String, List<String>>): Layout {
        val map = SECTIONS.associateWith { mutableListOf<String>() }.toMutableMap()
        for ((section, ids) in parts) {
            if (section !in SECTIONS) continue
            map.getValue(section).addAll(ids)
        }
        return normalize(Layout(VERSION, map))
    }

    /**
     * The five built-in presets, in the order the picker draws them. They are
     * arrangements of the SAME cards declared above; [normalize] still forces
     * the protected ones in, so no preset can remove a safety surface. A preset
     * that puts an ordinary card in [TOP_STRIP] is putting it in the More menu's
     * strip (the safety cards there stay on Home, drawn compact).
     */
    val BUILT_IN_PRESETS: List<Preset> by lazy {
        listOf(
            Preset("default", "Default", "Everything in its usual place.", true,
                arrangement(
                    TOP_STRIP to listOf("brain.now.right-now", "brain.now.budget"),
                    HERO to listOf(LIVE, "brain.now.trace"),
                    BODY to listOf("brain.work.today", "brain.work.coming-up",
                        "brain.work.jobs", "brain.work.undo", "brain.model.models",
                        "brain.memory.learning"),
                    COMPOSER to listOf("settings.voice", "settings.security"),
                )),
            Preset("live", "Live & Voice", "Talk back and forth; everything else waits.", true,
                arrangement(
                    TOP_STRIP to listOf("brain.now.right-now"),
                    HERO to listOf(LIVE, "entry.voice-check", "brain.now.trace"),
                    BODY to listOf("brain.now.budget", "brain.work.focus"),
                    COMPOSER to listOf("settings.voice", "settings.security"),
                )),
            Preset("brain", "Brain & Learning", "Memory, models and study at the front.", true,
                arrangement(
                    TOP_STRIP to listOf("brain.memory.learning", "brain.model.models"),
                    HERO to listOf("brain.model.compute"),
                    BODY to listOf("brain.memory.topics", "brain.memory.profile",
                        "brain.memory.wiki", "brain.work.quiz", "brain.work.decks",
                        "brain.model.skills", "brain.trust.ledger"),
                    COMPOSER to listOf("settings.voice"),
                )),
            Preset("ops", "Everyday Ops", "Today, reminders, jobs and money, together.", true,
                arrangement(
                    TOP_STRIP to listOf("brain.work.today", "brain.work.coming-up"),
                    HERO to listOf("brain.work.undo", "brain.work.jobs"),
                    BODY to listOf("brain.work.briefing", "settings.spending",
                        "brain.watch.watchlist", "brain.work.retirement",
                        "brain.projects.progress"),
                    COMPOSER to listOf("settings.security"),
                )),
            Preset("calm", "Calm", "Only what is happening now.", true,
                arrangement(
                    TOP_STRIP to listOf("brain.now.right-now"),
                    HERO to listOf(LIVE),
                    BODY to listOf("brain.work.today", "brain.work.coming-up"),
                    COMPOSER to listOf("settings.security"),
                )),
        )
    }

    // ------------------------------------------------------- before any save

    /**
     * What a new install of the app shows on Home: the built-in "Default"
     * arrangement, 14 cards (the owner's choice 4A, 2026-11-30). Every other
     * card is still offered by the editor's "Add".
     */
    fun newInstall(): Layout = preset("default")?.layout ?: defaults()

    /**
     * The Home layout before the owner has saved one. A phone that has never
     * had an update of this app gets [newInstall]; one that had the app before
     * keeps every card ([defaults]), so an update never takes cards off a
     * screen it was already showing. Menus hidden before layouts existed stay
     * off (a personal choice is not silently undone).
     */
    fun firstLayout(isNewInstall: Boolean, hidden: MenuState): Layout {
        val base = if (isNewInstall) newInstall() else defaults()
        return normalize(
            base.copy(sections = base.sections.mapValues { (_, ids) ->
                ids.filter { id ->
                    val menu = card(id)?.menu ?: return@filter true
                    !MenuLogic.isHidden(hidden, menu)
                }
            }),
        )
    }

    /** The cards in a layout that are not in this layout's own section order. */
    fun missingFrom(layout: Layout): List<String> {
        val have = layout.visibleCards().toSet()
        return CARDS.filter { !it.indicator && it.id !in have }.map { it.id }
    }

    // ----------------------------------------------------------------- reducer

    /** One edit to the layout - the SAME actions come from drag, buttons and TalkBack. */
    sealed interface Action {
        /** Put [id] in [section] at [index] (drag drop, or "move to" in the menu). */
        data class Move(val id: String, val section: String, val index: Int) : Action

        /** Move it one place earlier in its own section. */
        data class Earlier(val id: String) : Action

        /** Move it one place later in its own section. */
        data class Later(val id: String) : Action

        /** Put it first in a section (the target section when given). */
        data class First(val id: String, val section: String? = null) : Action

        /** Put it last in a section (the target section when given). */
        data class Last(val id: String, val section: String? = null) : Action

        /**
         * Put a card that the layout does not hold anywhere into [section]
         * (the editor's "Add" - A3). It is an ACTION rather than a second
         * writer so that a card can only ever arrive through the same reducer
         * a move does, with the same normalisation behind it. Refused for an
         * unknown id, an indicator, a card already in the layout, or a section
         * that does not exist.
         */
        data class Add(val id: String, val section: String, val index: Int? = null) : Action

        /** The whole layout goes back to one built-in preset / the default. */
        data class ApplyPreset(val presetId: String) : Action

        /** Back to the default arrangement. */
        data object Reset : Action
    }

    /**
     * The one reducer every input calls. Refuses - and answers the SAME layout
     * back - when the edit would touch a protected card's presence or a
     * section that does not exist, so a drag, a button and a TalkBack action
     * cannot disagree (the desktop's ruling 23-27, mirrored).
     */
    fun apply(layout: Layout, action: Action): Layout = when (action) {
        is Action.Reset -> defaults()
        is Action.ApplyPreset ->
            BUILT_IN_PRESETS.firstOrNull { it.id == action.presetId }?.layout
                ?: normalize(layout)
        is Action.Move -> move(layout, action.id, action.section, action.index) ?: layout
        is Action.Add -> add(layout, action.id, action.section, action.index) ?: layout
        is Action.Earlier -> shift(layout, action.id, -1) ?: layout
        is Action.Later -> shift(layout, action.id, 1) ?: layout
        is Action.First -> place(layout, action.id, action.section) { 0 } ?: layout
        is Action.Last -> place(layout, action.id, action.section) { ids -> ids.size } ?: layout
    }

    /** Move one card; null when the edit is not allowed (unknown id, bad section). */
    fun move(layout: Layout, id: String, section: String, index: Int): Layout? {
        if (section !in SECTIONS) return null
        if (id !in byId || id in indicators) return null
        val from = layout.sectionOf(id) ?: return null
        val target = layout.items(section).toMutableList()
        val at = index.coerceIn(0, target.size)
        if (from == section) {
            // A no-op drop is not an edit.
            val current = target.indexOf(id)
            if (current < 0) return null
            if (at == current) return normalize(layout)
            target.removeAt(current)
            target.add(if (at > current) at - 1 else at, id)
        } else {
            target.add(at, id)
            val source = layout.items(from).toMutableList()
            source.remove(id)
            val map = layout.sections.toMutableMap()
            map[from] = source
            map[section] = target
            return normalize(Layout(layout.version, map))
        }
        return normalize(Layout(layout.version, layout.sections.toMutableMap().also { it[section] = target }))
    }

    /**
     * A card the layout does not hold arrives in [section] - the editor's
     * "Add". Null when the card is unknown, is an indicator (never a stored
     * card), is already somewhere in the layout, or names no section. The
     * result is normalised, so the protected cards are still forced present.
     */
    fun add(layout: Layout, id: String, section: String, index: Int? = null): Layout? {
        if (section !in SECTIONS) return null
        val card = byId[id] ?: return null
        if (card.indicator) return null
        if (layout.contains(id)) return null
        val ids = layout.items(section).toMutableList()
        ids.add((index ?: ids.size).coerceIn(0, ids.size), id)
        return normalize(Layout(layout.version, layout.sections.toMutableMap().also { it[section] = ids }))
    }

    /** One place earlier (-1) or later (+1); null when it cannot move. */
    private fun shift(layout: Layout, id: String, delta: Int): Layout? {
        val section = layout.sectionOf(id) ?: return null
        val ids = layout.items(section).toMutableList()
        val at = ids.indexOf(id)
        val to = at + delta
        if (at < 0 || to < 0 || to >= ids.size) return null
        ids.removeAt(at)
        ids.add(to, id)
        return normalize(Layout(layout.version, layout.sections.toMutableMap().also { it[section] = ids }))
    }

    /** "Move to the start/end of a section"; a null section means its own. */
    private fun place(
        layout: Layout,
        id: String,
        targetSection: String?,
        index: (List<String>) -> Int,
    ): Layout? {
        val section = targetSection ?: layout.sectionOf(id) ?: return null
        if (section !in SECTIONS) return null
        val ids = layout.items(section).toMutableList()
        if (section == layout.sectionOf(id) && ids.isNotEmpty()) {
            ids.remove(id)
            ids.add(index(ids), id)
            return normalize(Layout(layout.version, layout.sections.toMutableMap().also { it[section] = ids }))
        }
        return move(layout, id, section, index(ids))
    }

    // ----------------------------------------------------------- normalisation

    /**
     * An untrusted layout becomes a safe one. Closed world: a card id this
     * build does not have is dropped; a menu-backed card is dropped when the
     * generated catalogue says this app does not have that menu; an id
     * appearing twice keeps its first place; sections are put back in draw
     * order; a PROTECTED card is forced present and visible in its default
     * section; the always-drawn indicators can never be added to the document.
     * Old or missing versions read as the default (the version is what makes a
     * stored layout safe to trust at all).
     */
    fun normalize(layout: Layout): Layout {
        if (layout.version != VERSION) return defaults()
        val seen = mutableSetOf<String>()
        val map = LinkedHashMap<String, List<String>>()
        for (section in SECTIONS) {
            val ids = mutableListOf<String>()
            for (raw in layout.items(section)) {
                val card = byId[raw] ?: continue
                if (card.indicator) continue
                if (card.menu != null) {
                    val menu = MenuLogic.menu(card.menu)
                    if (menu == null || !menu.phone) continue
                }
                if (!seen.add(raw)) continue
                ids.add(raw)
            }
            map[section] = ids
        }
        // A protected card is never absent: put it back in its own section,
        // in the order it is declared in CARDS.
        for (card in CARDS.filter { it.safety }) {
            if (card.id in seen) continue
            map.getValue(card.section).toMutableList().let { list ->
                list.add(card.id)
                map[card.section] = list
            }
            seen.add(card.id)
        }
        return Layout(VERSION, SECTIONS.associateWith { map.getValue(it) })
    }

    /**
     * The hide rules the rest of the app already has, applied ON TOP of the
     * layout - so hiding a menu (by voice, or in Settings) still empties its
     * home card, and a protected card ignores hiding altogether.
     */
    fun visible(layout: Layout, view: MenuView,
                forcedVisible: Set<String> = emptySet()): Map<String, List<String>> =
        SECTIONS.associateWith { section ->
            layout.items(section).filter { id ->
                if (isProtected(id)) return@filter true
                val card = byId[id] ?: return@filter false
                val menu = card.menu ?: return@filter true
                view.shows(menu) || menu in forcedVisible
            }
        }

    /** How many columns the body uses at this width. */
    fun columnsAt(widthDp: Int): Int = if (widthDp >= TWO_COLUMN_DP) 2 else 1

    // ------------------------------------------------- Home's own row and list

    /**
     * The two controls Home keeps in view whatever section the owner's layout
     * puts them in: the approvals queue and the emergency stop.
     */
    val PINNED = listOf(APPROVALS, EMERGENCY_STOP)

    /**
     * The safety cards in the row above Home's chat box: [PINNED] wherever they
     * are, and any other safety card the owner put in [TOP_STRIP] (2026-11-10:
     * the strip's safety cards stay on Home, drawn compact). They keep the
     * layout's order - the editor still moves them - and [visible]'s rule that a
     * safety card cannot be hidden applies, so the row is never empty. Since
     * Home became one box (2026-11-30) everything else is behind a button, so
     * moving one of [PINNED] into another section must not put it there too.
     */
    fun homeStrip(layout: Layout, view: MenuView): List<String> {
        val shown = visible(layout, view)
        return SECTIONS.flatMap { section ->
            shown.getValue(section).filter { id ->
                id in PINNED || (section == TOP_STRIP && isProtected(id))
            }
        }
    }

    /**
     * What Home's "Cards" button opens: every other card of [HOME_SECTIONS],
     * section by section, in the owner's order. A card is drawn here or in
     * [homeStrip], never both.
     */
    fun homeCards(layout: Layout, view: MenuView): Map<String, List<String>> {
        val shown = visible(layout, view)
        val strip = homeStrip(layout, view).toSet()
        return HOME_SECTIONS.associateWith { section ->
            shown.getValue(section).filterNot { it in strip }
        }
    }

    /**
     * The top strip's ordinary cards: the ones the More menu offers (2026-11-10).
     * They used to sit on Home as full cards, which is the room the owner asked
     * for back. The hide rules still apply through [visible], so a menu hidden
     * by voice or in Settings leaves null here too.
     */
    fun moreStrip(layout: Layout, view: MenuView): List<String> =
        visible(layout, view).getValue(TOP_STRIP).filterNot { isProtected(it) }

    /**
     * The two strip cards the More menu no longer draws (2026-12-02): "Attention budget" and
     * "What Atlas is doing" already live in Brain's Now tab, and the same two rows in More were
     * the review's "same thing in several places". [moreStrip] and the Home editor still know
     * them (a card can still be placed on Home); only the menu's own rows skip them.
     */
    val BRAIN_ONLY = setOf("brain.now.budget", "brain.now.trace")

    /** The strip rows the More menu actually draws: [moreStrip] without [BRAIN_ONLY]. */
    fun moreRows(layout: Layout, view: MenuView): List<String> =
        moreStrip(layout, view).filterNot { it in BRAIN_ONLY }

    // ------------------------------------------------------- JSON (portability)

    /** The document another copy of the app may read. Sections only; never x/y. */
    fun toJson(layout: Layout): String = buildJsonObject {
        put("version", VERSION)
        put("sections", buildJsonObject {
            for (section in SECTIONS) {
                put(section, buildJsonArray {
                    for (id in layout.items(section)) add(JsonPrimitive(id))
                })
            }
        })
    }.toString()

    /**
     * A pasted or stored document, or null when it is not even an object.
     * Never throws; [normalize] does the safety, including the version check.
     */
    fun fromJson(json: String?): Layout? {
        if (json.isNullOrBlank()) return null
        val root = runCatching { JarvisJson.parseToJsonElement(json) as? JsonObject }.getOrNull()
            ?: return null
        val version = (root["version"] as? JsonPrimitive)?.takeIf { !it.isString }
            ?.intOrNull ?: return null
        val sections = root["sections"] as? JsonObject ?: return null
        val map = LinkedHashMap<String, List<String>>()
        for (section in SECTIONS) {
            val arr = sections[section] as? JsonArray ?: continue
            map[section] = arr.mapNotNull { el ->
                (el as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull
            }
        }
        return normalize(Layout(version, map))
    }

    /**
     * A custom preset duplicated from any layout, with a plain title - the
     * owner's own copy that later edits go into (the built-ins never change).
     */
    fun copyAs(title: String, layout: Layout): Preset {
        val clean = title.trim().replace(Regex("\\s+"), " ").take(40)
        val slug = clean.lowercase().replace(Regex("[^a-z0-9]+"), "-").trim('-')
        // A title that cannot be an id still gets a safe id - and a readable
        // name, so a copy of the layout is never called "!!!".
        return Preset("custom." + slug.ifBlank { "preset" },
            if (slug.isBlank()) "My layout" else clean,
            "Your own copy.", false, normalize(layout))
    }
}
