package com.jarvis.client.net

import com.jarvis.client.data.TileAction
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.put

/**
 * "Widgets you describe" (the owner's choice of 2026-09-28, the SAFE
 * version; docs/JARVIS-API.md section 86; backend jarvis_widgets.py).
 *
 * A widget is a small CHECKED DESCRIPTION the PC keeps - a heading, numbers,
 * short lists, a bar and up to four buttons from a fixed menu - never code.
 * The PC's AI model only turns the owner's words into it; the PC checks it
 * with plain code; the owner sees a preview and taps Add.
 *
 * This file holds the words (the desktop's widget-board.js has the same)
 * and the ONE rule for drawing a widget the PC filled in ([viewOf], [hide]),
 * held to the desktop's and the PC's by contract/widget-cases.json
 * (tools/gen_widget_cases.py; JarvisWidgetsTest). The app checks again what
 * the PC already checked: an unknown block type or button is left out, and
 * a source this app does not know is treated as private - so a PC answer
 * can never put a button on the home screen this app does not already know
 * is safe. The buttons ARE the Quick Settings tile actions ([TileAction]).
 *
 * Pure Kotlin, no Android types, so the JVM tests run every rule here.
 *
 * THE ARRANGEMENT (2026-10-30): a widget also carries one of four layouts
 * ([LAYOUTS]), and [boardOf] turns a view into what is drawn - which block is
 * drawn LARGE, in what order the rest go, and the buttons last. It is a closed
 * list because Android decides a widget's layout when the app is built: the
 * APK can only draw arrangements compiled into it.
 *
 * THE LOOK (2026-11-14): a colour, an alpha and a contrast ([Look]), also
 * closed lists because a colour and an alpha are runtime values while a layout
 * is not. The look never changes WHAT is drawn or where - [boardOf] is
 * untouched by it - only the colours and the alpha of the card and its panels
 * ([argb]; text is never transparent).
 */
object JarvisWidgets {
    const val LIST_PATH = "/api/widgets"
    const val SHOW_PATH = "/api/widgets/show"
    const val DRAFT_PATH = "/api/widgets/draft"
    const val ADD_PATH = "/api/widgets/add"
    const val DISCARD_PATH = "/api/widgets/discard"
    const val DELETE_PATH = "/api/widgets/delete"
    val POST_PATHS = setOf(DRAFT_PATH, ADD_PATH, DISCARD_PATH, DELETE_PATH)

    const val TITLE = "Widgets"
    const val DETAIL =
        "Describe a small widget and Atlas makes a preview: a heading, numbers, short lists, a bar " +
            "and up to four buttons, from a fixed menu. You see the preview first, and nothing is added " +
            "until you tap Add. Delete removes one at once."
    const val PHONE_HINT =
        "For example: \"my next 3 reminders, my to-do count and a 10-minute timer button\". You can " +
            "also say \"make me a widget showing ...\" to Atlas, or ask for an arrangement like " +
            "\"put my reminders at the top\" or \"make the count big\". Then give it a home-screen " +
            "slot below and tap \"Put it on my home screen\". If your home screen will not add a " +
            "widget by itself, touch and hold it, choose Widgets, then Atlas, then " +
            "\"Atlas widget 1\", \"2\", \"3\", \"4\", \"5\" or \"6\"."
    const val EMPTY = "No widgets yet."
    const val MISSING = "Your PC's Atlas cannot make widgets yet - run apply-patches.ps1 on the PC."
    const val PREVIEW_TITLE = "Preview - not added yet"
    // The look pickers under a preview (2026-11-14).
    const val LOOK_ACCENT = "Accent colour"
    const val LOOK_SHADE = "How see-through"
    const val LOOK_CONTRAST = "Contrast"
    const val LOOK_READING = "Reading the preview…"
    const val LOOK_FAILED = "Couldn't read this preview."
    const val MAKE_LABEL = "Make a preview"
    const val MAKING_LABEL = "Making…"
    const val ADD_LABEL = "Add"
    const val DISCARD_LABEL = "Discard"
    const val DELETE_LABEL = "Delete"
    const val HIDDEN_WORDS = "Hidden - open Jarvis to see it."
    const val NO_WORDS =
        "Say what the widget should show - for example, your next 3 reminders and a timer button."
    const val MAX_WORDS = 300
    const val SLOTS_TITLE = "On your home screen"
    const val NOTHING = "Nothing"
    const val SLOT_NOTE =
        "The home screen can be seen without unlocking Atlas: with App lock or \"Hide memory lists " +
            "and chat history\" on, a home-screen widget shows counts but not the words of your " +
            "reminders, to-do items or what is playing. With App lock on, its buttons only open " +
            "Atlas, which asks you to unlock it first - except Stop everything. Nothing but " +
            "Stop everything works while the connection is catching up."

    /**
     * "Put it on my home screen" (2026-10-30). The owner asked to build a
     * widget by chatting and add it to the home screen immediately, so the
     * phone asks the launcher itself to place the slot's widget
     * (`widget/WidgetPin.kt`, Android's request-pin API, API 26+) instead of
     * only telling the owner the touch-and-hold route.
     *
     * The three texts are what the app can honestly say, and [pinSentence] is
     * a pure function so the JVM tests run every one. The pin API answers
     * "the request was sent", NOT "the widget is on the screen" - a launcher
     * may show its own confirm, or ignore it - so the asked sentence never
     * claims it was added.
     */
    const val PIN_LABEL = "Put it on my home screen"

    /** The six board receivers, in slot order (0-based); the manifest
     *  declares each one, and `JarvisWidgetsTest` holds the three lists
     *  (this one, [SLOTS], the manifest) equal. */
    val PIN_RECEIVERS = listOf(
        ".widget.JarvisBoardWidgetOneReceiver",
        ".widget.JarvisBoardWidgetTwoReceiver",
        ".widget.JarvisBoardWidgetThreeReceiver",
        ".widget.JarvisBoardWidgetFourReceiver",
        ".widget.JarvisBoardWidgetFiveReceiver",
        ".widget.JarvisBoardWidgetSixReceiver",
    )

    fun pinSentence(requested: Boolean, alreadyThere: Boolean, slot: Int): String {
        val n = slot + 1
        return when {
            alreadyThere -> "Atlas widget $n is already on your home screen."
            requested ->
                "Your home screen was asked to add Atlas widget $n. If it asks you to confirm, say yes."
            else ->
                "Your home screen will not add a widget by itself. Touch and hold the home screen, " +
                    "choose Widgets, then Atlas, then \"Atlas widget $n\"."
        }
    }

    // The home-screen widget's own lines.
    const val W_NOT_STARTED = "Atlas could not start"
    const val W_NOT_STARTED_SUB = "Tap to open and see why"
    const val W_NOT_PAIRED = "Not paired"
    const val W_NOT_PAIRED_SUB = "Tap to open Atlas and pair"
    const val W_NONE = "No widget chosen"
    const val W_NONE_SUB = "Tap, then choose one under Brain, Widgets"
    const val W_STALE = "Not up to date"
    const val W_STALE_SUB = "Tap to open Atlas and connect"
    const val W_GONE = "This widget was deleted"
    const val W_FAILED = "Could not read this widget"

    const val MAX_BLOCKS = 8
    const val MAX_ITEMS = 5
    const val MAX_NAME = 40
    const val MAX_TEXT = 60
    const val MAX_LABEL = 40

    /**
     * How many "Atlas widget" slots the app ships: SIX (three until
     * 2026-12-11, when the owner asked for more), because Android
     * cannot add a widget type while the app runs, so a slot is a widget class
     * and a `<receiver>` declared in the manifest. This number is the slot
     * picker's list, so it must equal the receivers declared there -
     * `JarvisWidgetsTest.everySlotHasAReceiver` counts them, and it was 5
     * until 2026-10-30, which offered the owner two slots that could never
     * draw anything.
     */
    const val SLOTS = 6

    /**
     * The four arrangements a widget can be drawn in (2026-10-30): a CLOSED
     * list. Android fixes a widget's layout when the APK is built (a
     * `RemoteViews` layout is a resource, and `<appwidget-provider>` is XML),
     * so these four are the only looks that can ever be drawn - "whatever
     * layout the model invents" is not a thing Android can do. Held to the
     * PC's (`jarvis_widgets.LAYOUTS`) and the desktop's by
     * contract/widget-cases.json.
     */
    val LAYOUTS = listOf("stack", "big", "list", "compact")
    const val LAYOUT_STACK = "stack"

    /**
     * THE LOOK (2026-11-14, "the widget's own look"; docs/JARVIS-API.md
     * section 86.6): a colour, an alpha and a contrast, carried BY THE WIDGET
     * so the same described widget draws in the same colours on the desktop
     * and on the phone's home screen.
     *
     * These three lists are CLOSED, for the same reason [LAYOUTS] is: a
     * colour a model invented could be unreadable, and this app already
     * refuses to let colour alone carry meaning. The PC refuses a value off
     * its lists (400); this app FALLS BACK to the default for a word it does
     * not know, so a newer PC's word never blanks a widget. Held to the PC's
     * (`jarvis_widgets.ACCENTS`, `SHADES`, `CONTRASTS`) and the desktop's by
     * contract/widget-cases.json.
     */
    data class Accent(val id: String, val label: String, val color: String)

    /** The eight accents. Every one is legible on both contrasts; that is
     *  measured on the PC (backend/test_widgets.py), not eyeballed here. */
    val ACCENTS = listOf(
        Accent("cyan", "Cyan", "#63F7FF"),
        Accent("sky", "Sky", "#8CC9FF"),
        Accent("violet", "Violet", "#BFA6FF"),
        Accent("pink", "Pink", "#FF93C7"),
        Accent("amber", "Amber", "#FFC661"),
        Accent("lime", "Lime", "#B9E86B"),
        Accent("orange", "Orange", "#FF9E5C"),
        Accent("mono", "Mono", "#E6EEF7"),
    )

    /**
     * The transparency axis: [alpha] is applied to the widget's background and
     * [surfaceAlpha] to its panels (buttons, a bar's track) - and to nothing
     * else. Text is never given an alpha (rule 3).
     *
     * There is NO blur: `RemoteViews` has none, so these words say
     * "see-through" and never "frosted" or "glass". It is alpha over whatever
     * is behind the card.
     */
    data class Shade(val id: String, val label: String, val alpha: Int, val surfaceAlpha: Int)

    val SHADES = listOf(
        Shade("solid", "Solid", 255, 255),
        Shade("half", "Half see-through", 191, 159),
        Shade("clear", "See-through", 128, 102),
    )

    /** The two palettes. `normal` is exactly the widget's old fixed colours,
     *  so every widget saved before 2026-11-14 looks as it did. */
    data class Contrast(
        val id: String,
        val label: String,
        val bg: String,
        val surface: String,
        val textHi: String,
        val textMuted: String,
    )

    val CONTRASTS = listOf(
        Contrast("normal", "Normal", "#04070C", "#0E1822", "#E6EEF7", "#93A6BA"),
        Contrast("high", "High contrast", "#000000", "#262626", "#FFFFFF", "#E0E0E0"),
    )

    /** One widget's look, always a set of ids from the three lists above. */
    data class Look(val accent: String, val shade: String, val contrast: String)

    /** Absent means this: today's colours, opaque, for every widget made before 2026-11-14. */
    val LOOK_DEFAULT = Look(accent = "cyan", shade = "solid", contrast = "normal")

    fun accentOf(id: String?): Accent =
        ACCENTS.firstOrNull { it.id == id } ?: ACCENTS.first { it.id == LOOK_DEFAULT.accent }

    fun shadeOf(id: String?): Shade =
        SHADES.firstOrNull { it.id == id } ?: SHADES.first { it.id == LOOK_DEFAULT.shade }

    fun contrastOf(id: String?): Contrast =
        CONTRASTS.firstOrNull { it.id == id } ?: CONTRASTS.first { it.id == LOOK_DEFAULT.contrast }

    /**
     * The look a `GET /api/widgets/show` answer carries, resolved: never
     * absent, and EACH KEY independently falling back to its own default. A
     * newer PC's `"accent": "chartreuse"` draws Cyan; it loses nothing else,
     * and the widget still draws.
     */
    fun lookOf(ans: JsonObject?): Look = Look(
        accent = accentOf(str(ans?.get("accent"))).id,
        shade = shadeOf(str(ans?.get("shade"))).id,
        contrast = contrastOf(str(ans?.get("contrast"))).id,
    )

    /**
     * A "#RRGGBB" colour as a 32-bit ARGB int, with [alpha] (0..255) in the
     * top byte. Pure Kotlin, so the JVM tests hold the exact colour the widget
     * draws - and the alpha a [Shade] asks for is the alpha actually handed to
     * the launcher, not quietly rounded to opaque.
     */
    fun argb(hex: String, alpha: Int = 255): Int =
        (alpha.coerceIn(0, 255) shl 24) or
            ((hex.removePrefix("#").toLongOrNull(16) ?: 0L).toInt() and 0xFFFFFF)

    /** Sources whose words are the owner's own (or another program's). */
    val PRIVATE_SOURCES = listOf("current_task", "events", "jobs_tracked", "now_playing", "reminders", "timers", "today", "todo")
    private val KNOWN_SOURCES = PRIVATE_SOURCES + listOf(
        "approvals_count", "disk_free", "email_count", "events_count", "focus", "gpu_memory", "habits_today", "reminders_count", "todo_count", "tokens_per_second",
    )

    sealed interface Block {
        data class Title(val text: String) : Block
        data class Button(val action: TileAction) : Block {
            val label: String get() = action.tileLabel
        }
        data class Count(
            val label: String, val value: String, val note: String,
            val private: Boolean, val hidden: Boolean,
        ) : Block
        data class Items(
            val label: String, val items: List<Pair<String, String>>, val more: Int,
            val empty: String, val note: String, val private: Boolean, val hidden: Boolean,
        ) : Block
        data class Progress(
            val label: String, val fraction: Double, val value: String, val note: String,
            val private: Boolean, val hidden: Boolean,
        ) : Block
    }

    data class View(
        val name: String,
        val layout: String,
        val blocks: List<Block>,
        val accent: String = LOOK_DEFAULT.accent,
        val shade: String = LOOK_DEFAULT.shade,
        val contrast: String = LOOK_DEFAULT.contrast,
    ) {
        /** The one look this view is drawn in. */
        val look: Look get() = Look(accent, shade, contrast)
    }

    /**
     * One widget arranged for drawing: [big] is drawn large at the top (or
     * null), [blocks] in order below it, [buttons] as rows of two at the
     * bottom. The ONE arrangement rule both apps follow
     * (tools/gen_widget_cases.py `arrange()`), so "big", "list" and
     * "compact" cannot mean two different things on the phone and the PC.
     */
    data class Board(
        val big: Block.Count?,
        val blocks: List<Block>,
        val buttons: List<Block.Button>,
    )

    /**
     * The widget arranged in its own [View.layout]:
     *
     * - `stack`: every non-button block in the order given (what every widget
     *   made before 2026-10-30 has, so nothing changes for them);
     * - `big`: the FIRST number drawn large above the rest; with no number it
     *   is `stack`;
     * - `list`: heading, then lists, then numbers, then bars;
     * - `compact`: one heading (its own, else the widget's name) and ONE
     *   block, a list cut to its first item with the rest counted into `more`.
     *
     * Anything else falls back to `stack`, the same fallback [viewOf] makes:
     * a newer PC's word this app does not know must leave the widget
     * drawable.
     */
    fun boardOf(view: View): Board {
        val buttons = view.blocks.filterIsInstance<Block.Button>()
        val body = view.blocks.filterNot { it is Block.Button }
        when (view.layout) {
            "big" -> {
                val big = body.filterIsInstance<Block.Count>().firstOrNull()
                if (big != null) return Board(big, body.filterNot { it === big }, buttons)
            }
            "list" -> return Board(null, body.sortedBy { listOrder(it) }, buttons)
            "compact" -> {
                val title = body.filterIsInstance<Block.Title>().firstOrNull()
                val head = title
                    ?: view.name.takeIf { it.isNotEmpty() }?.let { Block.Title(it) }
                val rest = body.filterNot { it === title }
                val out = mutableListOf<Block>()
                if (head != null) out += head
                when (val one = rest.firstOrNull()) {
                    is Block.Items -> out += one.copy(
                        items = one.items.take(1),
                        more = one.more + maxOf(0, one.items.size - 1),
                    )
                    null -> Unit
                    else -> out += one
                }
                return Board(null, out, buttons)
            }
        }
        return Board(null, body, buttons)
    }

    /** `list`'s order: a heading, then the lists, then counts, then bars. */
    private fun listOrder(b: Block): Int = when (b) {
        is Block.Title -> 0
        is Block.Items -> 1
        is Block.Count -> 2
        else -> 3
    }

    private val WS = Regex("[ \\t\\n\\r\\u000B\\u000C]+")

    private fun str(e: JsonElement?): String? = (e as? JsonPrimitive)?.takeIf { it.isString }?.content

    /** Text as both apps draw it: control and format characters out, ASCII
     *  white space collapsed, at most [cap] characters (code points). */
    fun text(e: JsonElement?, cap: Int): String {
        val s = str(e) ?: return ""
        val sb = StringBuilder()
        var i = 0
        while (i < s.length) {
            val cp = s.codePointAt(i)
            val type = Character.getType(cp)
            val ws = cp == 0x20 || cp == 0x09 || cp == 0x0A || cp == 0x0D || cp == 0x0B || cp == 0x0C
            if (ws || (type != Character.CONTROL.toInt() && type != Character.FORMAT.toInt())) {
                sb.appendCodePoint(cp)
            }
            i += Character.charCount(cp)
        }
        val collapsed = WS.replace(sb, " ").trim(' ')
        val n = collapsed.codePointCount(0, collapsed.length)
        val cut = if (n <= cap) collapsed else collapsed.substring(0, collapsed.offsetByCodePoints(0, cap))
        return cut.trimEnd(' ')
    }

    private fun isTrue(e: JsonElement?) = (e as? JsonPrimitive)?.let { !it.isString && it.content == "true" } == true
    private fun isFalse(e: JsonElement?) = (e as? JsonPrimitive)?.let { !it.isString && it.content == "false" } == true

    private fun count(e: JsonElement?): Int {
        val p = e as? JsonPrimitive ?: return 0
        if (p.isString || !Regex("\\d+").matches(p.content)) return 0
        return p.content.toIntOrNull() ?: 0
    }

    private fun fraction(e: JsonElement?): Double {
        val p = e as? JsonPrimitive ?: return 0.0
        if (p.isString || p.content == "true" || p.content == "false") return 0.0
        val d = p.doubleOrNull ?: return 0.0
        return if (d.isNaN()) 0.0 else d.coerceIn(0.0, 1.0)
    }

    /** The blocks this app draws from one `GET /api/widgets/show` answer, or null. */
    fun viewOf(ans: JsonObject?): View? {
        if (ans == null || !isTrue(ans["ok"])) return null
        val look = lookOf(ans)
        val blocks = (ans["blocks"] as? JsonArray) ?: JsonArray(emptyList())
        val out = mutableListOf<Block>()
        for (el in blocks.take(MAX_BLOCKS)) {
            val b = el as? JsonObject ?: continue
            when (str(b["type"])) {
                "title" -> text(b["text"], MAX_TEXT).takeIf { it.isNotEmpty() }?.let { out += Block.Title(it) }
                "button" -> TileAction.fromWire(str(b["action"]))?.let { out += Block.Button(it) }
                "number", "list", "progress" -> {
                    val src = str(b["source"]) ?: ""
                    val private = !isFalse(b["private"]) || src !in KNOWN_SOURCES || src in PRIVATE_SOURCES
                    val label = text(b["label"], MAX_LABEL)
                    val note = text(b["note"], 120)
                    out += when (str(b["type"])) {
                        "number" -> Block.Count(label, text(b["value"], 20), note, private, false)
                        "list" -> {
                            val items = ((b["items"] as? JsonArray) ?: JsonArray(emptyList()))
                                .mapNotNull { it as? JsonObject }
                            Block.Items(
                                label = label,
                                items = items.take(MAX_ITEMS).map { text(it["text"], 120) to text(it["when"], 40) },
                                more = count(b["more"]) + maxOf(0, items.size - MAX_ITEMS),
                                empty = text(b["empty"], 60),
                                note = note, private = private, hidden = false,
                            )
                        }
                        else -> Block.Progress(label, fraction(b["fraction"]), text(b["value"], 60), note, private, false)
                    }
                }
                else -> Unit
            }
        }
        return View(
            name = text(ans["name"], MAX_NAME),
            // An arrangement this app does not know is drawn as "stack", the
            // same way an unknown source is drawn as private: the widget must
            // still draw. (The PC is the other direction: it REFUSES a value
            // off its list, so nothing off-menu is ever stored.)
            layout = str(ans["layout"])?.takeIf { it in LAYOUTS } ?: LAYOUT_STACK,
            blocks = out,
            // Same rule again, for each of the look's three keys: the values
            // here are always ids on the closed lists above (lookOf resolves
            // them), so everything downstream can index them safely.
            accent = look.accent,
            shade = look.shade,
            contrast = look.contrast,
        )
    }

    /** The same view while private words are hidden: a private block keeps its label only. */
    fun hide(view: View): View = view.copy(
        blocks = view.blocks.map { b ->
            when (b) {
                is Block.Count -> if (b.private) b.copy(value = "", note = HIDDEN_WORDS, hidden = true) else b
                is Block.Items -> if (b.private) {
                    b.copy(items = emptyList(), more = 0, note = HIDDEN_WORDS, hidden = true)
                } else {
                    b
                }
                is Block.Progress -> if (b.private) {
                    b.copy(fraction = 0.0, value = "", note = HIDDEN_WORDS, hidden = true)
                } else {
                    b
                }
                else -> b
            }
        },
    )

    /** One saved widget or preview, as the Brain lists it. */
    data class Row(val id: String, val name: String, val said: String, val parts: List<String>)

    data class Listing(
        val widgets: List<Row>,
        val drafts: List<Row>,
        val noCard: String,
        val hidden: Boolean,
    )

    fun readList(ans: JsonObject?): Listing? {
        if (ans == null || ans["widgets"] !is JsonArray) return null
        fun rows(e: JsonElement?) = ((e as? JsonArray) ?: JsonArray(emptyList())).mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val id = str(o["id"]) ?: return@mapNotNull null
            Row(
                id = id,
                name = text(o["name"], MAX_NAME),
                said = text(o["said"], 400),
                parts = ((o["parts"] as? JsonArray) ?: JsonArray(emptyList())).take(MAX_BLOCKS)
                    .map { text(it, 160) }.filter { it.isNotEmpty() },
            )
        }
        return Listing(rows(ans["widgets"]), rows(ans["drafts"]), text(ans["no_card"], 400), isTrue(ans["hidden"]))
    }

    /** A saved widget's id: "w" and ten hex digits. */
    fun validId(id: String?): Boolean = id != null && Regex("w[0-9a-f]{10}").matches(id)

    /** A preview's id: "d" and ten hex digits. */
    fun validDraft(id: String?): Boolean = id != null && Regex("d[0-9a-f]{10}").matches(id)

    /**
     * An id `GET /api/widgets/show` can read: a saved widget OR, since
     * 2026-11-14, a preview. The PC fills a draft from the same readers and
     * saves nothing, so the phone's preview draws REAL values instead of a
     * list of sentences - no new route, no new request type.
     */
    fun showableId(id: String?): Boolean = validId(id) || validDraft(id)

    /** The draft's body: the owner's typed words. The phone cannot tell a
     *  paste from typing in a Compose text field, so it always says typed. */
    fun draftBody(words: String): String? {
        val w = words.trim().split(Regex("\\s+")).filter { it.isNotEmpty() }.joinToString(" ")
        if (w.isEmpty() || w.codePointCount(0, w.length) > MAX_WORDS) return null
        return buildJsonObject {
            put("words", w)
            put("provenance", "typed")
        }.toString()
    }

    fun idBody(key: String, id: String): String = buildJsonObject { put(key, id) }.toString()

    /**
     * The Add body: the preview and the look the pickers are showing.
     *
     * All three look keys are ALWAYS sent. The PC validates each against its
     * own closed lists and answers 400 for a value off them, so this app must
     * only ever send from its own - [accentOf] and friends make an
     * unrecognised value the default here, which is the same fallback
     * [lookOf] makes when reading. (Omitting a key would mean "use the
     * draft's own value", which is not what the pickers are showing.)
     */
    fun addBody(draft: String, look: Look): String {
        val safe = Look(accentOf(look.accent).id, shadeOf(look.shade).id, contrastOf(look.contrast).id)
        return buildJsonObject {
            put("draft", draft)
            put("accent", safe.accent)
            put("shade", safe.shade)
            put("contrast", safe.contrast)
        }.toString()
    }

    /** A POST's answer: (changed, the sentence to show). */
    fun said(code: Int, obj: JsonObject?): Pair<Boolean, String> {
        val error = str(obj?.get("error"))
        return when {
            code in 200..299 -> true to (str(obj?.get("said")) ?: "Done.")
            error != null && obj?.get("ok")?.let { isFalse(it) } == true -> false to error
            code == 404 || code == 501 -> false to MISSING
            else -> false to "Atlas could not do that just now."
        }
    }
}
