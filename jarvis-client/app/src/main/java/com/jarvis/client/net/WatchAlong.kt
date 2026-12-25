package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.put
import kotlin.math.abs

/**
 * "Watch a video together" (docs/WATCH-TOGETHER-DESIGN.md, docs/JARVIS-API.md
 * section 265; backend `jarvis_watch_along.py`; the desktop's src/watch-along.js).
 *
 * The owner gives a YouTube link, the PC raises the caption reader's ONE approval
 * card, and Atlas follows the captions as the video plays - on the PC, or on this
 * phone. For a video on this phone the phone tells the PC WHERE the video is
 * ([Player]): the time, whether it plays, its speed and its length. Never the
 * title, never another app's name, never a word or picture from the screen.
 *
 * THIS PHONE KEEPS NOTHING: the link goes out once, in the request body. The PC
 * sends no caption; the study notes the owner asked for are shown and let go.
 * The words about what happened are the PC's own.
 *
 * Everything here is pure (no Android, no network), so WatchAlongTest.kt can run it.
 */
object WatchAlong {
    const val PATH = "/api/watch-along"
    const val EVENT = "watch_along"

    const val TITLE = "Watch a video together"
    const val PLACEHOLDER = "Paste a YouTube video link"
    const val START_HERE = "It plays on this phone"
    const val START_PC = "It plays on my PC"
    const val STOP = "Stop watching"
    const val MARK = "Save this moment"
    const val SAVE_NOTES = "Save the study notes"
    const val AT_PLACEHOLDER = "The video is at (like 3:20)"
    const val AT = "Follow from here"
    const val AUTO = "Find it on this phone"
    const val SIGN = "Atlas is following a video with you"
    const val WORKING = "Working on it\u2026"
    const val UNREADABLE = "Your PC sent something this phone could not read."
    const val MISSING = "Your PC's Atlas cannot watch videos with you yet - run apply-patches.ps1 on the PC."
    const val NEEDS_ACCESS =
        "To see where the video is, Atlas needs Android's \"Notification access\". That access covers " +
            "every notification on this phone, but here Atlas only uses it to read the player's time. " +
            "Turn it on in Android's Settings (Special app access), or type the time below."
    const val LOOKS_PC = "This works for a video that plays on your PC."

    /** What the owner can learn from: the PC's word for the part, and this phone's label. */
    val SPANS: List<Pair<String, String>> = listOf(
        "far" to "The video so far", "last" to "The last 5 minutes",
        "marks" to "My saved moments", "all" to "The whole video",
    )
    val LEARN: List<Pair<String, String>> =
        listOf("quiz" to "Quiz me", "notes" to "Make study notes", "lesson" to "Teach me")

    data class Option(val key: String, val title: String, val detail: String, val on: Boolean)

    data class View(
        val available: Boolean,
        val state: String,
        val on: Boolean,
        val message: String,
        val where: String,
        /** The one being read is not surely the video: "Find it" is offered again. */
        val find: Boolean,
        val at: String,
        val marks: List<String>,
        val notesReady: Boolean,
        val warning: String,
        val intro: String,
        val terms: String,
        val outside: String,
        val enabled: Boolean,
        val looksWaiting: Boolean,
        val options: List<Option>,
        /** A one-sentence request left this phone something to do (open the video, show the icon). */
        val phoneSteps: Boolean = false,
    ) {
        /** Something is being followed, or about to be: the sign shows. */
        val busy: Boolean get() = available && state != "idle"

        /** This phone should say where its video is. */
        val wantsClock: Boolean get() = on && where == "phone"
        val line: String get() = if (at.isEmpty()) message else "$message $at"
    }

    val NONE = View(
        false, "idle", false, "", "", false, "", emptyList(), false, "", "", "", "", true, false, emptyList(),
    )

    private fun JsonObject.str(k: String): String =
        (this[k] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull.orEmpty()

    private fun JsonObject.yes(k: String): Boolean = (this[k] as? JsonPrimitive)?.booleanOrNull == true

    /** The PC's status, or null when it is not in the PC's shape. */
    fun view(o: JsonObject?): View? {
        if (o == null || o.str("state").isEmpty() || (o["message"] as? JsonPrimitive)?.isString != true) return null
        val s = o["settings"] as? JsonObject
        return View(
            available = true, state = o.str("state"), on = o.yes("on"), message = o.str("message"),
            where = o.str("where"), find = o.yes("find"), at = o.str("at"),
            marks = (o["marks"] as? JsonArray).orEmpty().mapNotNull { (it as? JsonPrimitive)?.contentOrNull },
            notesReady = o.yes("notes_ready"), warning = o.str("warning"), intro = o.str("intro"),
            terms = o.str("terms"), outside = o.str("outside"),
            enabled = (s?.get("enabled") as? JsonPrimitive)?.booleanOrNull != false,
            looksWaiting = o.yes("looks_waiting"),
            options = (o["options"] as? JsonArray).orEmpty().mapNotNull { e ->
                val x = e as? JsonObject ?: return@mapNotNull null
                val key = x.str("key").ifEmpty { return@mapNotNull null }
                Option(key, x.str("title"), x.str("detail"), s?.yes(key) == true)
            },
            phoneSteps = o.yes("phone_steps"),
        )
    }

    /** `GET`'s reading: null when nothing can be said, [NONE] for a PC without the feature. */
    fun read(reply: Quiz.Reply): View? = when (reply.code) {
        in 200..299 -> view(reply.body)
        404, 501, 503 -> NONE
        else -> null
    }

    data class Answer(
        val ok: Boolean,
        val said: String,
        val view: View?,
        val quiz: Quiz.Session? = null,
        val preview: String = "",
    )

    /** One POST's reading. The PC's sentence is shown as it came. */
    fun answer(reply: Quiz.Reply): Answer {
        val o = reply.body
        val said = o?.str("said").orEmpty()
        if (o == null || said.isEmpty()) {
            return Answer(false, if (reply.code == 404 || reply.code == 501) MISSING else UNREADABLE, null)
        }
        return Answer(
            ok = reply.code in 200..299 && o.yes("ok"), said = said, view = view(o["status"] as? JsonObject),
            quiz = (o["quiz"] as? JsonObject)?.let(Quiz::session), preview = o.str("preview"),
        )
    }

    // ------------------------------------------------------------- bodies ----

    private fun body(verb: String, more: kotlinx.serialization.json.JsonObjectBuilder.() -> Unit = {}): String =
        buildJsonObject {
            put("do", verb)
            more()
        }.toString()

    fun startBody(link: String, here: Boolean): String =
        body("start") {
            put("url", link.trim())
            put("where", if (here) "phone" else "pc")
        }

    /** `from`: said on this phone, so the PC never looks at its own screen for this video. */
    fun atBody(time: String): String =
        body("at") {
            put("at", time.trim())
            put("from", "phone")
        }
    fun autoBody(): String = body("at") { put("where", "phone") }
    fun markBody(): String = body("mark")
    fun stopBody(): String = body("stop")
    fun saveBody(): String = body("save_notes")
    fun settingBody(key: String, on: Boolean): String =
        body("settings") {
            put("key", key)
            put("value", on)
        }

    fun learnBody(what: String, span: String): String =
        body("learn") {
            put("what", what)
            put("span", span)
            if (span == "last") put("minutes", 5)
        }

    // ------------------------------------- one sentence, several steps ----

    /** What the PC asks this phone to do, after the owner's yes on the card. [videoId] "" = open nothing. */
    data class Steps(val videoId: String, val icon: Boolean)

    private val VIDEO_ID = Regex("[A-Za-z0-9_-]{11}")

    fun takeStepsBody(): String = body("take_steps")

    /** The PC's answer to `take_steps`, or null. Only a YouTube video id is ever accepted. */
    fun steps(o: JsonObject?): Steps? {
        val s = o?.get("steps") as? JsonObject ?: return null
        val id = s.str("video_id").takeIf { VIDEO_ID.matches(it) }.orEmpty()
        return Steps(id, s.yes("icon")).takeIf { it.videoId.isNotEmpty() || it.icon }
    }

    /** The one address this phone builds. It never opens an address the PC sent. */
    fun videoAddress(videoId: String): String? =
        if (VIDEO_ID.matches(videoId)) "https://www.youtube.com/watch?v=$videoId" else null

    /** What really happened: [open] "opened", "tap" or "failed"; [icon] "shown", "permission" or "failed". */
    fun didBody(open: String?, icon: String?): String =
        body("did") {
            if (open != null) put("open", open)
            if (icon != null) put("icon", icon)
        }

    /** How the video may be opened now. Android blocks an app in the background from opening another. */
    fun howToOpen(locked: Boolean, inFront: Boolean, drawOverApps: Boolean): String =
        if (!locked && (inFront || drawOverApps)) "open" else "tap"

    /** The `watch_along` event that says the video ended and its questions are ready. */
    fun finished(data: JsonObject?): Boolean = data != null && data.str("state") == "finished"

    // ------------------------------------------------ this phone's player ----

    /** One player on this phone, as Android's media controls describe it. */
    data class Player(
        val app: String,
        val positionS: Double,
        val playing: Boolean,
        val rate: Double,
        val durationS: Double,
    )

    private val VIDEO_APPS = listOf("com.google.android.youtube", "app.revanced.android.youtube")

    private val BROWSERS = listOf(
        "com.android.chrome", "com.chrome.", "org.mozilla.", "com.brave.", "com.microsoft.emmx",
        "com.sec.android.app.sbrowser", "com.opera.", "com.vivaldi.", "com.duckduckgo.",
    )

    /**
     * The player that is the video: YouTube's own app while it plays, else a browser
     * that is playing (the app can be left open, paused, on something else), else
     * YouTube's app paused, else whatever plays, else the only one there is. A song
     * app is picked only when there is no YouTube app, and then the PC sees that its
     * length does not fit the captions and waits.
     */
    fun pick(all: List<Player>): Player? =
        all.firstOrNull { it.app in VIDEO_APPS && it.playing }
            ?: all.firstOrNull { p -> p.playing && BROWSERS.any { p.app.startsWith(it) } }
            ?: all.firstOrNull { it.app in VIDEO_APPS }
            ?: all.firstOrNull { it.playing }
            ?: all.singleOrNull()

    /** Where a player is now, from Android's last report ([elapsedMs] ago). */
    fun positionNow(lastMs: Long, elapsedMs: Long, playing: Boolean, rate: Double): Double =
        ((lastMs + if (playing) elapsedMs.coerceAtLeast(0) * rate else 0.0) / 1000.0).coerceAtLeast(0.0)

    /** Only the time, playing, speed and length: never [Player.app]. */
    fun clockBody(p: Player): String =
        body("clock") {
            put("position_s", Math.round(p.positionS * 10) / 10.0)
            put("playing", p.playing)
            put("rate", p.rate)
            if (p.durationS > 0) put("duration_s", p.durationS)
        }

    const val READ_EVERY_MS = 1000L
    const val SAY_AGAIN_MS = 15_000L
    private const val JUMP_S = 2.5

    /**
     * Whether the PC needs to hear about [now]: the first reading, a pause or play, a
     * speed change, a skip, or nothing said for [SAY_AGAIN_MS].
     */
    fun worthSaying(sent: Player?, sentAgoMs: Long, now: Player): Boolean {
        if (sent == null || sentAgoMs >= SAY_AGAIN_MS) return true
        if (sent.playing != now.playing || sent.rate != now.rate || sent.durationS != now.durationS) return true
        val expected = sent.positionS + if (sent.playing) sentAgoMs / 1000.0 * sent.rate else 0.0
        return abs(expected - now.positionS) > JUMP_S
    }

    // --------------------------------------------------------- the moments ----

    /** What the face should do for a `watch_along` event ("fact", "glow", "cheer"), or null. */
    fun reaction(data: JsonObject?): String? {
        if (data == null || data.str("state") != "moment") return null
        return data.str("react").takeIf { it == "fact" || it == "glow" || it == "cheer" }
    }

    /** Which kind of moment it is and how strong (1 to 3, or 0: keep it small), for a character with a reaction of its own. */
    fun kindAndLevel(data: JsonObject?): Pair<String?, Int> =
        data?.str("kind") to ((data?.get("level") as? JsonPrimitive)?.intOrNull?.takeIf { it in 0..3 } ?: 1)
}
