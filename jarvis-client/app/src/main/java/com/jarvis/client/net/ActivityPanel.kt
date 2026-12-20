package com.jarvis.client.net

import com.jarvis.client.Activity
import com.jarvis.client.data.ActivityPanelMode
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull

/**
 * The live activity panel (the owner's request of 2026-12-14): a small panel
 * on the phone that shows, as it happens, what Atlas is doing on the PC and on
 * the phone while it drives them - the step it is on, the last things it did,
 * what is running, and one status word.
 *
 * **No new route and no new event.** Everything here is built from what the
 * phone already receives, so the panel can never show more than the PC
 * already chose to send:
 *
 * - the `activity` event's sentence ([ActivityEvent]). While Atlas drives a
 *   window, the browser or the phone it reads "Step 2/5: a click in another
 *   program's window" (`jarvis_ui_control.py`, `jarvis_browser_control.py`,
 *   `jarvis_android_control.py`) - a step number and a word from a fixed
 *   list, never a window title, an address, a control's name or typed text
 *   (security audit L4, 2026-09-25);
 * - the `step` event ([Steps]): a tool's NAME and whether it worked, never
 *   its arguments or result;
 * - `GET /api/task`'s `now` list (the same read the preset line already
 *   makes, [PresetLoading]): the PC's own titles and seconds, never chat,
 *   note or search text;
 * - the waiting-card count the phone already keeps.
 *
 * It reads only. Stop and Pause on the panel are the phone's existing
 * buttons ([StopEverything], `POST /api/task/pause`), and a waiting card is
 * only OPENED from the panel - it is answered on the card itself, as always.
 *
 * Pure, no Android: `ActivityPanelTest`.
 */
object ActivityPanel {

    /** Entries kept in memory. The panel draws the newest [SHOWN] rows. */
    const val KEEP = 60

    /** Rows the panel draws. */
    const val SHOWN = 8

    /** How long "Done" stays on the chip after a run ends, before "Nothing running". */
    const val DONE_FOR_MS = 10 * 60 * 1000L

    const val TITLE = "Live activity"

    const val NOTE =
        "What Atlas is doing on your PC and phone, newest at the bottom. It shows step " +
            "numbers and tool names only - never what is on a screen, a window's name or " +
            "what is typed. Those stay on the approval card."

    const val EMPTY = "Nothing yet. Steps appear here while Atlas works."

    /** Where a step happens - read from the end of the PC's own sentence. */
    enum class Where(val label: String) {
        PC("PC"),
        BROWSER("PC browser"),
        PHONE("Phone"),
    }

    /** "Step 2/5: a click in another program's window", taken apart. */
    data class Progress(val step: Int, val of: Int, val action: String, val where: Where?) {
        /** "Step 2 of 5: a click". */
        fun line(): String = "Step $step of $of: $action"
    }

    private val STEP = Regex("""^Step (\d+)\s*/\s*(\d+):\s*(.*)$""")

    private val ENDINGS = listOf(
        " in another program's window" to Where.PC,
        " in the browser" to Where.BROWSER,
        " on the phone" to Where.PHONE,
    )

    /** The step a device-driving sentence names, or null for any other sentence. */
    fun progress(detail: String?): Progress? {
        val said = detail?.trim()?.removeSuffix(".")?.trim() ?: return null
        val m = STEP.find(said) ?: return null
        val of = m.groupValues[2].toIntOrNull()?.takeIf { it >= 1 } ?: return null
        val step = m.groupValues[1].toIntOrNull()?.takeIf { it >= 1 }?.coerceAtMost(of) ?: return null
        var rest = m.groupValues[3].trim()
        var where: Where? = null
        for ((ending, w) in ENDINGS) {
            if (rest.endsWith(ending)) {
                rest = rest.dropLast(ending.length).trim()
                where = w
                break
            }
        }
        return Progress(step, of, rest.ifEmpty { "a step" }, where)
    }

    /** One thing that happened, as it arrived on this phone. */
    enum class Kind { MODEL, TOOL, DEVICE, ANSWER }

    data class Entry(
        val atMs: Long,
        val kind: Kind,
        val phase: String? = null,
        val tool: String? = null,
        val ok: Boolean? = null,
        val progress: Progress? = null,
    )

    /** A `step` event, as an entry. */
    fun fromStep(data: JsonElement?, atMs: Long): Entry {
        val o = data as? JsonObject ?: JsonObject(emptyMap())
        val phase = o.str("phase")
        val tool = o.str("tool")?.takeIf { it.isNotEmpty() }
        val ok = (o["ok"] as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull
        val kind = when (phase) {
            "model" -> Kind.MODEL
            "answer" -> Kind.ANSWER
            else -> Kind.TOOL
        }
        return Entry(atMs, kind, phase, tool, ok)
    }

    /** An `activity` sentence, as an entry - only when it names a device step. */
    fun fromActivity(detail: String?, atMs: Long): Entry? =
        progress(detail)?.let { Entry(atMs, Kind.DEVICE, progress = it) }

    /**
     * [log] with [entry] added last, keeping the newest [keep]. The PC can say
     * the same step twice (a status read repeats the sentence); a device step
     * equal to the newest one is not added again.
     */
    fun append(log: List<Entry>, entry: Entry, keep: Int = KEEP): List<Entry> {
        if (entry.kind == Kind.DEVICE) {
            val last = log.lastOrNull { it.kind == Kind.DEVICE }
            if (last != null && last.progress == entry.progress && log.lastOrNull() == last) return log
        }
        return (log + entry).takeLast(keep)
    }

    /** The mark beside a row. */
    enum class Mark { RUNNING, OK, FAILED, REFUSED, PLAIN }

    data class Row(val atMs: Long, val text: String, val mark: Mark, val where: Where? = null)

    /** A tool's name, readable: "web_search" -> "web search". */
    fun toolWords(tool: String?): String = when (tool) {
        null, "" -> "a tool"
        "unknown" -> "a tool Atlas does not have"
        else -> tool.replace('_', ' ')
    }

    /**
     * The rows the panel draws, oldest first. A tool's start and finish fold
     * into one row that turns from running to a tick or a cross; a device step
     * is ticked once the next step of the same run arrives; "asking the model"
     * is left out (it is not an action on a device). While [running] is false
     * nothing is still drawn as running - the PC said the run is over, and
     * what it did not report is shown plainly rather than guessed.
     */
    fun rows(log: List<Entry>, running: Boolean): List<Row> {
        val out = mutableListOf<Row>()
        for (e in log) {
            when (e.kind) {
                Kind.MODEL -> Unit
                Kind.ANSWER -> {
                    if (out.lastOrNull()?.text != "Writing the answer") {
                        out += Row(e.atMs, "Writing the answer", Mark.RUNNING)
                    }
                }
                Kind.TOOL -> when (e.phase) {
                    "tool_started" -> out += Row(e.atMs, "Using " + toolWords(e.tool), Mark.RUNNING)
                    "tool_finished" -> {
                        val name = toolWords(e.tool)
                        val i = out.indexOfLast { it.mark == Mark.RUNNING && it.text == "Using $name" }
                        val done = Row(
                            e.atMs,
                            if (e.ok == false) "$name failed" else "Used $name",
                            if (e.ok == false) Mark.FAILED else Mark.OK,
                        )
                        if (i >= 0) out[i] = done.copy(atMs = out[i].atMs) else out += done
                    }
                    "tool_refused" -> out += Row(
                        e.atMs,
                        if (e.tool == "unknown") "Asked for a tool Atlas does not have"
                        else toolWords(e.tool) + " not allowed",
                        Mark.REFUSED,
                    )
                    else -> Unit
                }
                Kind.DEVICE -> {
                    val p = e.progress ?: continue
                    val i = out.indexOfLast { it.mark == Mark.RUNNING && it.where == p.where && it.text.startsWith("Step ") }
                    if (i >= 0) out[i] = out[i].copy(mark = Mark.OK)
                    out += Row(e.atMs, p.line(), Mark.RUNNING, p.where)
                }
            }
        }
        // "Writing the answer" is over once anything comes after it.
        for (i in 0 until out.size - 1) {
            if (out[i].text == "Writing the answer" && out[i].mark == Mark.RUNNING) {
                out[i] = out[i].copy(mark = Mark.OK)
            }
        }
        if (!running) {
            for (i in out.indices) if (out[i].mark == Mark.RUNNING) out[i] = out[i].copy(mark = Mark.PLAIN)
            // The PC sends no "answer finished" step, so a run that ended on
            // its answer kept saying "Writing the answer" for ever (field
            // test 2026-12-18, finding 5: still there 14 minutes later, read
            // as Atlas being stuck). The run is over, so is the writing.
            for (i in out.indices) {
                if (out[i].text == "Writing the answer") out[i] = out[i].copy(text = "Wrote the answer")
            }
        }
        return out
    }

    /**
     * One line that sums a run up, the way a collapsed group of steps does:
     * "Used 2 tools · 4 steps on your PC · 1 step on your phone". Null when
     * there is nothing to sum up.
     */
    fun summary(rows: List<Row>): String? {
        val parts = mutableListOf<String>()
        val tools = rows.count { it.mark == Mark.OK && it.text.startsWith("Used ") }
        val failed = rows.count { it.mark == Mark.FAILED }
        if (tools > 0) parts += "Used $tools " + if (tools == 1) "tool" else "tools"
        if (failed > 0) parts += "$failed failed"
        val steps = rows.filter { it.where != null }
        val pc = steps.count { it.where == Where.PC || it.where == Where.BROWSER }
        val phone = steps.count { it.where == Where.PHONE }
        if (pc > 0) parts += "$pc " + (if (pc == 1) "step" else "steps") + " on your PC"
        if (phone > 0) parts += "$phone " + (if (phone == 1) "step" else "steps") + " on your phone"
        return parts.takeIf { it.isNotEmpty() }?.joinToString(" · ")
    }

    /** A run: from when Atlas got busy to when it went quiet again. */
    data class Run(val startedMs: Long, val endedMs: Long? = null, val stopped: Boolean = false)

    /** Whether the PC's state word means Atlas is busy with something. */
    fun busy(activity: Activity): Boolean =
        activity == Activity.THINKING || activity == Activity.WORKING ||
            activity == Activity.SPEAKING || activity == Activity.PAUSED

    /** The run after the PC said [activity] at [nowMs]. */
    fun nextRun(prev: Run?, activity: Activity, nowMs: Long): Run? = when {
        busy(activity) && (prev == null || prev.endedMs != null) -> Run(nowMs)
        !busy(activity) && prev != null && prev.endedMs == null -> prev.copy(endedMs = nowMs)
        else -> prev
    }

    /** The status chip at the bottom of the panel. */
    enum class State { OFFLINE, WAITING, WORKING, PAUSED, DONE, STOPPED, IDLE }

    data class Chip(val state: State, val text: String)

    /** "0:42", "12:03", "1:02:03". */
    fun elapsed(ms: Long): String {
        val s = (maxOf(0L, ms) / 1000L)
        val h = s / 3600
        val m = (s % 3600) / 60
        val sec = s % 60
        return if (h > 0) "%d:%02d:%02d".format(h, m, sec) else "%d:%02d".format(m, sec)
    }

    fun chip(activity: Activity, linkUp: Boolean, waitingCards: Int, run: Run?, nowMs: Long): Chip {
        if (!linkUp) return Chip(State.OFFLINE, "Not connected to your PC - this may be out of date")
        if (waitingCards > 0) {
            return Chip(
                State.WAITING,
                if (waitingCards == 1) "Waiting for your OK" else "Waiting for your OK ($waitingCards cards)",
            )
        }
        if (activity == Activity.PAUSED) return Chip(State.PAUSED, "Paused")
        if (busy(activity)) {
            val since = run?.takeIf { it.endedMs == null }?.startedMs
            return Chip(State.WORKING, if (since != null) "Working · " + elapsed(nowMs - since) else "Working")
        }
        val ended = run?.endedMs
        if (run != null && ended != null && nowMs - ended in 0..DONE_FOR_MS) {
            return if (run.stopped) Chip(State.STOPPED, "Stopped") else Chip(State.DONE, "Done · took " + elapsed(ended - run.startedMs))
        }
        return Chip(State.IDLE, "Nothing running")
    }

    /** One item of `GET /api/task`'s `now` list, as much of it as the PC sends. */
    data class NowItem(
        val kind: String,
        val title: String,
        val step: Int?,
        val of: Int?,
        val seconds: Double?,
        val stuck: Boolean,
        val note: String?,
        /** 0..100 where the PC counts it (job cards, net/JobCard.kt). */
        val percent: Double? = null,
        /** "phone", "desktop" or "hud" on a turn's own items, else null (job cards). */
        val device: String? = null,
    )

    /** Every item in the `now` list, in the PC's order. Unreadable rows are skipped. */
    fun parseNow(obj: JsonObject?): List<NowItem> {
        val now = obj?.get("now") as? JsonArray ?: return emptyList()
        return now.mapNotNull { el ->
            val row = el as? JsonObject ?: return@mapNotNull null
            val title = row.str("title")?.trim().orEmpty()
            if (title.isEmpty()) return@mapNotNull null
            NowItem(
                kind = row.str("kind").orEmpty(),
                title = title,
                step = row.num("step")?.toInt(),
                of = row.num("of")?.toInt(),
                seconds = row.num("seconds"),
                stuck = (row["stuck"] as? JsonPrimitive)?.booleanOrNull == true,
                note = row.str("note")?.trim()?.takeIf { it.isNotEmpty() },
                percent = row.num("percent"),
                device = row.str("device")?.trim()?.takeIf { it.isNotEmpty() },
            )
        }
    }

    /** "Computer control · step 2 of 5 · 42 s so far", in the PC's own title. */
    fun nowLine(item: NowItem): String {
        val parts = mutableListOf(item.title)
        if (item.step != null && item.of != null && item.of > 0) parts += "step ${item.step} of ${item.of}"
        item.seconds?.let { parts += PresetLoading.span(it) + " so far" }
        if (item.stuck && item.note != null) parts += item.note
        return parts.joinToString(" · ")
    }

    /** How long the small pill stays after a run ends, so "Done" is seen and then gets out of the way. */
    const val PILL_AFTER_MS = 60 * 1000L

    /**
     * Whether the small status pill shows: while a run is going, and for
     * [PILL_AFTER_MS] after it ends. A card waiting with nothing running is
     * already said by the "Open the card" line, so the pill does not repeat it.
     */
    fun pillShown(run: Run?, nowMs: Long): Boolean {
        val r = run ?: return false
        val ended = r.endedMs ?: return true
        return nowMs - ended in 0..PILL_AFTER_MS
    }

    /** Whether the panel should open by itself: a device step has arrived in a run that is going. */
    fun drivingDevice(log: List<Entry>, run: Run?): Boolean {
        val r = run?.takeIf { it.endedMs == null } ?: return false
        return log.any { it.kind == Kind.DEVICE && it.atMs >= r.startedMs }
    }

    /**
     * The step Atlas is on, as one line: "Step 2 of 5: a click" from a device
     * step, otherwise the PC's own activity sentence while it is busy. Null
     * when there is nothing current to say.
     */
    fun current(activity: Activity, detail: String?): String? {
        if (!busy(activity)) return null
        progress(detail)?.let { return it.line() }
        return detail?.trim()?.takeIf { it.isNotEmpty() }
    }

    /**
     * Whether the panel opens by itself in the app: "Whenever Atlas is
     * working" opens it for every run, "When Atlas drives your PC or phone"
     * only once a device step has arrived. Once the owner closes it for a run
     * ([closedFor] is that run's start), it stays closed until the next run.
     */
    fun opensItself(mode: ActivityPanelMode, log: List<Entry>, run: Run?, closedFor: Long?): Boolean {
        val r = run?.takeIf { it.endedMs == null } ?: return false
        if (closedFor == r.startedMs) return false
        return when (mode) {
            ActivityPanelMode.OFF -> false
            ActivityPanelMode.ALWAYS -> true
            ActivityPanelMode.DEVICES -> drivingDevice(log, r)
        }
    }

    /**
     * What a tap on the floating Atlas circle does over other apps: shows the
     * panel while there is a run to show (going, or just ended), and
     * otherwise opens the app exactly as it always has.
     */
    fun tapOpensPanel(mode: ActivityPanelMode, run: Run?, nowMs: Long): Boolean =
        mode != ActivityPanelMode.OFF && pillShown(run, nowMs)

    /** Rows the small panel over other apps draws. */
    const val OVERLAY_ROWS = 5

    const val LOCKED_LINE = "App lock is on. Open Atlas to see the steps."

    /**
     * The lines the panel over other apps shows, top to bottom, under its
     * title: the status, the current step, then the newest rows with their
     * times. With App lock on it shows the status alone - the steps wait
     * behind the lock, like everything else in the app. [clock] turns a row's
     * time into words ([Steps.clock] on the phone).
     */
    fun overlayLines(
        chip: Chip,
        current: String?,
        rows: List<Row>,
        locked: Boolean,
        clock: (Long) -> String,
    ): List<String> {
        if (locked) return listOf(chip.text, LOCKED_LINE)
        val out = mutableListOf(chip.text)
        current?.let { out += it }
        rows.takeLast(OVERLAY_ROWS).forEach { row ->
            out += glyph(row.mark) + " " + row.text + (row.where?.let { " · " + it.label } ?: "") +
                " · " + clock(row.atMs)
        }
        return out
    }

    /** The glyph beside a row; the row's words always say the same thing. */
    fun glyph(mark: Mark): String = when (mark) {
        Mark.RUNNING -> "…"
        Mark.OK -> "✓"
        Mark.FAILED -> "✗"
        Mark.REFUSED -> "⊘"
        Mark.PLAIN -> "•"
    }

    private fun JsonObject.str(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull

    private fun JsonObject.num(key: String): Double? =
        (this[key] as? JsonPrimitive)?.takeIf { !it.isString }?.doubleOrNull
}
