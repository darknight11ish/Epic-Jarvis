package com.jarvis.client.face

import com.jarvis.client.FaceState
import java.util.Calendar
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull

/**
 * What the face wears, where it is, its small helpers and how it shows
 * "Watch with me" (the owner, 2026-12-22) - the phone's half of what the
 * desktop's faces.html does with the same document.
 *
 * The PC decides everything that is a choice (jarvis_face_extras.py): the
 * options, what "Let Atlas choose" picked, which day is a holiday. It rides
 * in the animal options as `extras`. This reads it, and [ExtrasFeed] turns it
 * into numbers that ease from one thing to the next.
 *
 * Pure Kotlin, so FaceExtrasTest runs it on a plain JVM; the drawing is
 * SceneStage.kt's.
 */
data class FaceExtras(
    /** Every option by its id: true/false, or the chosen id. */
    val v: Map<String, Any>,
    val place: String,
    val item: String,
    val why: String,
    /** "YYYY-MM-DD" to holiday, a year ahead: this phone's own date picks. */
    val coming: Map<String, String>,
    val awayUntil: Double,
    val trickN: Long,
    val trickAt: Double,
    /** "Change the look?" - the PC is waiting for a yes or no; null: it is not. */
    val ask: String? = null,
    /** The trick asked for by name ("take a bow"), counted from 0; -1: the next in turn. */
    val trickMove: Int = -1,
    /**
     * "Follow the day and weather", by the hour alone: a part of the day
     * ([partOfDay]) to the place and the thing worn. For a phone that cannot
     * reach the PC ([ExtrasNow.alone]); empty while nothing follows.
     */
    val clock: Map<String, Pair<String, String>> = emptyMap(),
) {
    fun on(id: String): Boolean = v[id] == true
    fun pick(id: String): String = v[id] as? String ?: ""

    companion object {
        fun of(o: JsonObject?): FaceExtras? {
            val v = o?.get("v") as? JsonObject ?: return null
            val now = o["now"] as? JsonObject ?: return null
            fun JsonObject.text(k: String) = (this[k] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull ?: ""
            fun JsonObject.num(k: String) = (this[k] as? JsonPrimitive)?.doubleOrNull ?: 0.0
            val trick = o["trick"] as? JsonObject
            return FaceExtras(
                v = v.mapNotNull { (k, x) ->
                    val p = x as? JsonPrimitive ?: return@mapNotNull null
                    k to (if (p.isString) p.content else p.booleanOrNull ?: return@mapNotNull null)
                }.toMap(),
                place = now.text("place"), item = now.text("item"), why = now.text("why"),
                coming = (o["coming"] as? JsonObject)?.mapNotNull { (k, x) -> (x as? JsonPrimitive)?.contentOrNull?.let { k to it } }?.toMap()
                    ?: emptyMap(),
                awayUntil = o.num("away_until"),
                trickN = trick?.num("n")?.toLong() ?: 0L, trickAt = trick?.num("at") ?: 0.0,
                ask = (now["ask"] as? JsonObject)?.text("question")?.takeIf { it.isNotBlank() },
                trickMove = if (trick?.get("move") == null) -1 else trick.num("move").toInt(),
                clock = (o["clock"] as? JsonObject)?.mapNotNull { (k, x) ->
                    val pair = (x as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.contentOrNull }
                    if (pair?.size == 2) k to (pair[0] to pair[1]) else null
                }?.toMap() ?: emptyMap(),
            )
        }
    }
}

/** What the scene file says about itself, once it has been read. */
data class SceneFacts(
    val places: Set<String>,
    /** Animal to its own place. */
    val home: Map<String, String>,
    /** Holiday to what is worn that day, and its two colours. */
    val wear: Map<String, String>,
    val tint: Map<String, Pair<String, String>>,
    val kinds: Set<String>,
)

/** What ONE animal shows now: "" for none. */
data class Look(val place: String = "", val item: String = "", val hol: String = "")

/** The one thing only this animal or character has (critter-wear.json's `own`; FaceExtrasTest checks it). */
val OWN_ITEM = mapOf(
    "redpanda" to "leafcrown", "monkey" to "garland", "pygmyowl" to "gradcap", "seaotter" to "starfish",
    "robot" to "propeller", "cat" to "bell", "penguin" to "bowtie", "axolotl" to "lily", "dragon" to "crown",
    "steward" to "bowtie", "archivist" to "gradcap", "navigator" to "bell", "oracle" to "garland",
    "prism" to "starfish", "knight" to "crown", "breakwater" to "crown", "keystone" to "garland",
    "diver" to "lily", "whiz" to "propeller", "moonherald" to "starfish", "rainmaker" to "bell",
    "headliner" to "bowtie", "olympian" to "garland", "vanguard" to "bell",
)

/** The characters who wear a wreath where an animal gets a paper hat (the ones with quiet colours for it in critter-wear.json). */
val SERIOUS = setOf(
    "steward", "archivist", "navigator", "oracle", "prism", "knight",
    "breakwater", "keystone", "diver", "moonherald", "olympian", "vanguard",
)

/**
 * The desktop's `faceLook`: the place and the thing worn, and today's holiday -
 * which dresses the animal unless the owner picked something, and then only
 * lends it its colours.
 */
fun lookFor(x: FaceExtras?, id: String, today: String, facts: SceneFacts?, part: String = ""): Look {
    if (x == null || facts == null) return Look()
    // Out of the PC's reach, what it last said of the weather goes stale: the hour alone.
    val (nowPlace, nowItem) = x.clock[part] ?: (x.place to x.item)
    val hol = x.coming[today]?.takeIf { it in facts.wear } ?: ""
    val place = if (nowPlace == "home") facts.home[id] ?: "" else nowPlace
    var item = if (nowItem == "own") OWN_ITEM[id] ?: "" else nowItem
    if (hol.isNotEmpty() && x.pick("item").let { it == "none" || it == "atlas" }) item = facts.wear[hol] ?: ""
    if (item == "party" && x.pick("item") != "party" && id in SERIOUS) item = "leafcrown"
    return Look(place.takeIf { it in facts.places } ?: "", if (item == "none") "" else item, hol)
}

/** The part of the day at [hour], as jarvis_face_extras.HOURS has it. */
fun partOfDay(hour: Int): String = when {
    hour < 6 || hour >= 21 -> "night"
    hour < 11 -> "morning"
    hour < 17 -> "day"
    else -> "evening"
}

/** What "Watch with me" is doing, as the face is told: never what is on the screen. */
enum class FaceWatch { OFF, WATCHING, PAUSED }

/** One mini agent on the face: which small character ("fox") and how it stands ([com.jarvis.client.net.MiniAgents.WORDS]). */
data class MiniAgent(val look: String, val state: String)

/** Set by JarvisRuntime and the services; every face reads it each frame, like [AnimalNow]. */
object ExtrasNow {
    @Volatile var doc: FaceExtras? = null
        private set
    @Volatile var facts: SceneFacts? = null
    @Volatile var watch: FaceWatch = FaceWatch.OFF
    @Volatile var watchEnding: Boolean = false

    /** The PC cannot be reached: a face that follows the day goes by this phone's own clock ([partNow]). */
    @Volatile var alone: Boolean = false
    private var partMin = -1L
    private var part = ""

    /** The part of the day for [lookFor] while [alone], else "". Read each frame, worked out once a minute. */
    @Synchronized
    fun partNow(nowMs: Long = System.currentTimeMillis()): String {
        if (!alone || doc?.clock.isNullOrEmpty()) return ""
        val min = nowMs / 60_000L
        if (min != partMin) {
            partMin = min
            part = partOfDay(Calendar.getInstance().apply { timeInMillis = nowMs }.get(Calendar.HOUR_OF_DAY))
        }
        return part
    }
    /** How far the live faces are easing off to save battery ([FaceQuality.easeNow]). */
    @Volatile var ease: Ease = Ease.FULL

    @Volatile private var agents: List<MiniAgent> = emptyList()
    @Volatile private var agentsUntil: Long = 0L

    /** Mini agents at work, as the PC last said; [keepMs] later they are gone by themselves. */
    fun agents(list: List<MiniAgent>, keepMs: Long, now: Long = System.nanoTime()) {
        agentsUntil = now + keepMs * 1_000_000L
        agents = list
    }

    /** The ones to show at [now] ([System.nanoTime]); empty when none are, or none were heard of lately. */
    fun agentsAt(now: Long): List<MiniAgent> = agents.takeIf { it.isNotEmpty() && now - agentsUntil < 0L } ?: emptyList()

    /** The tap or "do a trick" being played: the n-th, and when it began ([System.nanoTime]). */
    @Volatile var trickN: Long = 0L
        private set
    @Volatile var trickAt: Long = 0L
        private set
    /** Which one, when it was asked for by name; -1: the next in turn. */
    @Volatile var trickMove: Int = -1
        private set
    private var heard: Long? = null

    /** The PC's `extras` arrived. A trick asked for in chat plays once - never an old one on opening. */
    @Synchronized
    fun apply(x: FaceExtras?, nowMs: Long = System.currentTimeMillis(), now: Long = System.nanoTime()) {
        doc = x ?: return
        if (heard != null && x.trickN != heard && abs(nowMs / 1000.0 - x.trickAt) < 20) trick(now, x.trickMove)
        heard = x.trickN
    }

    fun trick(now: Long = System.nanoTime(), move: Int = -1) {
        trickMove = move
        trickN++
        trickAt = now
    }

    /**
     * "Watch with me", on the PC or on this phone. Only that it is on, paused
     * or nearly over - the event carries nothing about what is on the screen.
     * [phoneLeftMs]: how long this phone's own has left, or null when it is off.
     */
    fun watching(pcOn: Boolean, pcPaused: Boolean, pcEnding: Boolean, phoneLeftMs: Long?) {
        watch = when {
            phoneLeftMs != null || (pcOn && !pcPaused) -> FaceWatch.WATCHING
            pcOn -> FaceWatch.PAUSED
            else -> FaceWatch.OFF
        }
        watchEnding = if (phoneLeftMs != null) phoneLeftMs < 120_000L else pcEnding
    }

    /** Watching a video with the owner, or working through a focus session beside him: not a moment to fall asleep. */
    fun keepingCompany(): Boolean = watch != FaceWatch.OFF || (AnimalNow.focusOn && AnimalNow.focusBuddy)

    /** Whether a tap on an animal does a trick. */
    fun tapTricks(): Boolean = doc?.v?.get("tricks") == true

    /**
     * Whether ONE tap on Home's face is a trick, so that opening the Brain
     * takes two: an animal, idle, with "Tricks when tapped" on. In any other
     * state - and with it off - one tap opens the Brain, as it always has.
     */
    fun tapIsTrick(character: Boolean, state: FaceState): Boolean = character && state == FaceState.IDLE && tapTricks()

    /** Off the screen for now ("go away for an hour"). */
    fun away(nowMs: Long = System.currentTimeMillis()): Boolean = (doc?.awayUntil ?: 0.0) > nowMs / 1000.0

    internal fun resetForTest() { doc = null; alone = false; partMin = -1L; ease = Ease.FULL; heard = null; trickN = 0; trickAt = 0; trickMove = -1; watch = FaceWatch.OFF; watchEnding = false; agents = emptyList(); agentsUntil = 0L }
}

/** The end of a scarf, a bell, a pompom: a soft spring behind the head (the desktop's wearSway). */
class Sway {
    private var last = 0.0
    private var p: DoubleArray? = null
    private val v = DoubleArray(3)

    /** [r1] and [neck] are the pose's own uniforms; [now] in seconds. */
    fun at(now: Double, r1: FloatArray, neck: FloatArray): FloatArray {
        val at = DoubleArray(3) { r1[it] * 0.6 + neck[it] }
        val q = p
        var dt = now - last
        last = now
        if (q == null || dt > 0.5) { p = at; v.fill(0.0); return FloatArray(3) }
        while (dt > 0) {
            val e = min(dt, 0.012)
            for (i in 0..2) { v[i] += ((at[i] - q[i]) * 120 - v[i] * 9) * e; q[i] += v[i] * e }
            dt -= 0.012
        }
        return FloatArray(3) { ((q[it] - at[it]) * 0.8).coerceIn(-0.07, 0.07).toFloat() }
    }
}

/** One frame of all this, fixed: [ExtrasFeed.snapshot]. */
data class ExtraFrame(
    val place: String = "", val placeR: Float = 0f, val placeT: Double = 0.0, val moving: Boolean = true,
    val hol: String = "", val holR: Float = 0f,
    val item: String = "", val itemR: Float = 0f, val itemHol: String = "",
    /** The lens on the orb: how much, how far open; and the little clock. */
    val lens: Float = 0f, val open: Float = 0f, val soon: Float = 0f, val back: Float = 0f, val t: Double = 0.0,
    val crew: Float = 0f, val crewN: Int = 0, val crewKind: String = "mix", val working: Boolean = false, val nap: Boolean = false,
    /** Mini agents really at work, instead of the little helpers; null for none. [agentsStill]: held still. */
    val agents: List<MiniAgent>? = null, val agentsStill: Boolean = false,
    /** The main face steps out: only its helper is on screen. */
    val hide: Float = 0f,
    val trick: Int = -1, val trickAgo: Float = CritterPose.NEVER,
    /** The spring behind the head: this face's own, moved on as it is drawn. */
    val sway: Sway? = null,
    /** The fifteen characters: how much of the orb they hold (none unless switched on), and a person's skin tone. */
    val orb: Float = 0f, val skin: String = "own",
    /** An animal's orb: all of it unless the owner put it away ([OrbAway]). */
    val animalOrb: Float = 1f,
    /** The owner's Movement: 1 for Full, [GENTLE] for Gentle, eased between the two ([CritterPose.lifeOf]). */
    val life: Float = 1f,
    /** Moving to the music the phone plays (MusicFeed.kt); null: it is not. */
    val music: Groove? = null,
) {
    /** How far the animal has turned its back (paused), in radians. */
    val turn: Float get() = (PI * back * back * (3f - 2f * back)).toFloat()
    val any: Boolean get() = placeR > 0f || holR > 0f || lens > 0f || soon > 0f || crew > 0f

    companion object {
        val NONE = ExtraFrame()
        /** How much of "Alive at rest" is left on Gentle - the desktop's LIFE_GENTLE. */
        const val GENTLE = 0.5f
        /** An older PC has no such option: Full. */
        fun lifeWant(x: FaceExtras?, ease: Ease = Ease.FULL): Float = if (ease != Ease.FULL || x?.pick("movement") == "gentle") GENTLE else 1f
    }
}

/**
 * One face's side of it: eases between what [ExtrasNow] says. The desktop's
 * `paintPlace`, `lifeStep` and `wearSway`, number for number.
 *
 * @param floating the face is out of its box: no place there, the screen
 *   shows through.
 * @param hangs it is the one that hangs out over other apps.
 * @param fixed this look whatever the PC says: the Face studio's small pictures.
 */
class ExtrasFeed(private val floating: Boolean = false, private val fixed: Look? = null, private val hangs: Boolean = floating) {
    private val now = ExtrasNow
    private var f = ExtraFrame.NONE
    private var clock = 0.0          // the place's, held still when nothing should move
    private var t = 0.0              // the helpers' and the lens's
    private var real = 0.0           // seconds this has run
    private var workAt = -1e9
    private var idleFrom = 0.0
    private var hangAt = 0.0
    private var place = ""; private var placeR = 0f
    private var item = ""; private var itemR = 0f; private var itemHol = ""
    private var hol = ""; private var holR = 0f
    private var lens = 0f; private var back = 0f; private var open = 0f; private var soon = 0f
    private var mini: List<MiniAgent>? = null
    private var crew = 0f; private var hide = 0f; private var orb = 0f; private var life = 1f; private var animalOrb = 1f
    private var fresh = true
    private val sway = Sway()
    private val music = MusicFeed()

    /** Hanging out over other apps, with the owner's yes. */
    private fun hanging(x: FaceExtras?) = hangs && x?.on("hang") == true

    /**
     * What the face shows while it rests: "When nothing happens: Naps" is
     * asleep after three quiet minutes; "Small moves" does a trick about once
     * a minute. Only while hanging out.
     */
    fun resting(state: FaceState, still: Boolean): FaceState {
        val x = now.doc
        if (state != FaceState.IDLE) idleFrom = real
        // Left alone for long, wherever it is ([Ease.DOZE]).
        if (state == FaceState.IDLE && fixed == null && now.ease == Ease.DOZE) return FaceState.STANDBY
        if (!hanging(x) || x == null) return state
        if (x.pick("hang_idle") == "small" && state == FaceState.IDLE && !still && real - hangAt > 55) {
            hangAt = real + 20 * ((now.trickN * 0.618) % 1.0)
            now.trick()
        }
        return if (state == FaceState.IDLE && x.pick("hang_idle") == "nap" && real - idleFrom > 180) FaceState.STANDBY else state
    }

    /** The finger touched it: awake again. */
    fun touched() { idleFrom = real; hangAt = real }

    fun step(dt: Float, face: String, state: FaceState, calm: Boolean, still: Boolean, serious: Boolean, today: String, trickLens: FloatArray, nowNs: Long = System.nanoTime(), petted: Boolean = false, focus: Boolean = false) {
        val d = min(0.25f, max(0f, dt))
        real += d
        val x = now.doc
        val look = fixed ?: lookFor(x, face, today, now.facts, now.partNow())
        val grave = state == FaceState.APPROVAL || state == FaceState.ERROR || serious
        val held = still || calm
        // Easing off, a place is a painting: the processor paints every picture of it.
        val ease = if (fixed == null) now.ease else Ease.FULL
        val moving = !(grave || held || ease != Ease.FULL || x?.v?.get("place_moves") == false)
        if (moving) clock += d
        if (!held) t += d
        if (fresh) {
            // Already there when the face opens; only a change fades.
            fresh = false
            clock = (nowNs / 1e9) % 1e4
            t = clock
            place = look.place; placeR = if (place.isEmpty()) 0f else 1f
            item = look.item; itemR = if (item.isEmpty()) 0f else 1f
            hol = look.hol; holR = if (hol.isEmpty() || grave) 0f else 1f
            orb = if (x?.on("orb") == true) 1f else 0f
            animalOrb = if (x?.v?.get("orb_animals") == false) 0f else 1f
            life = ExtraFrame.lifeWant(x, ease)
        }
        // One fades out before the next fades in.
        fun next(id: String, r: Float, want: String, sec: Float): Pair<String, Float> = when {
            id != want -> if (id.isNotEmpty() && r - d / sec > 0f) id to r - d / sec else want to 0f
            want.isEmpty() -> want to 0f
            else -> id to min(1f, r + d / sec)
        }
        next(place, placeR, if (floating) "" else look.place, 0.35f).let { place = it.first; placeR = it.second }
        next(item, itemR, look.item, 0.3f).let { item = it.first; itemR = it.second }
        itemHol = look.hol
        if (look.hol.isNotEmpty()) hol = look.hol
        holR = if (look.hol.isNotEmpty() && !grave) min(1f, holR + d / 0.8f) else max(0f, holR - d / 0.8f)

        fun to(v: Float, want: Float, sec: Float) = v + max(-d / sec, min(d / sec, want - v))
        orb = to(orb, if (x?.on("orb") == true) 1f else 0f, 0.35f)
        life = to(life, ExtraFrame.lifeWant(x, ease), 2f)   // (half the way in a second, as every option eases)
        val w = if (x?.v?.get("watch_face") == false) FaceWatch.OFF else now.watch
        lens = to(lens, if (w != FaceWatch.OFF && !grave) 1f else 0f, 0.5f)
        back = to(back, if (w == FaceWatch.PAUSED && !grave && !held) 1f else 0f, 0.6f)
        open = to(open, if (w == FaceWatch.PAUSED) 0f else if (w == FaceWatch.WATCHING && state == FaceState.THINKING) 0.8f else 0.42f, 0.35f)
        soon = to(soon, if (w == FaceWatch.WATCHING && now.watchEnding && !grave) 1f else 0f, 0.4f)
        if (state == FaceState.THINKING) workAt = real
        val working = real - workAt < 4
        val n = (x?.pick("helpers")?.toIntOrNull() ?: 0).coerceIn(0, 3)
        val who = x?.pick("hang_who") ?: ""
        val stay = hanging(x) && (who == "helper" || who == "both")
        val alone = hanging(x) && who == "helper"
        // The mini agents (the desktop's lifeStep): up during an approval too, held still, because the one
        // raising its hand is what the card is about. They fade out before a little helper comes back.
        val busy = now.agentsAt(nowNs).takeIf { it.isNotEmpty() && x != null && x.pick("agents") != "off" && state != FaceState.ERROR && !serious }
        val company = busy == null && mini == null && !grave && x != null && (n > 0 && working || stay)
        crew = to(crew, if (busy != null || company) 1f else 0f, 0.4f)
        if (busy != null) mini = busy else if (crew <= 0f) mini = null
        hide = to(hide, if (alone && !grave) 1f else 0f, 0.4f)

        val ago = if (now.trickAt == 0L) CritterPose.NEVER else (nowNs - now.trickAt) / 1e9f
        val nth = if (now.trickMove >= 0) now.trickMove.toLong() else (now.trickN - 1).coerceAtLeast(0)
        val k = if (trickLens.isEmpty()) -1 else (nth % trickLens.size).toInt()
        val play = k >= 0 && ago >= 0f && ago < trickLens[k] && !still && !serious
        animalOrb = to(animalOrb, if (x?.v?.get("orb_animals") == false && !(play && k == OrbAway.MOVES[face])) 0f else 1f, 0.35f)
        // (Not in the studio's small pictures.)
        if (fixed == null) {
            music.step(x, face, state, quiet = grave || held || w != FaceWatch.OFF || FaceQuality.current.saver, held = play || petted, focus = focus, nowNs = nowNs) { CritterWear.bandReady(face) }
        }
        f = ExtraFrame(
            place, placeR, clock, moving, hol, holR, item, itemR, itemHol,
            lens, open, soon, back, t,
            crew, if (stay) max(1, n) else n, x?.pick("helper_kind")?.takeIf { it in (now.facts?.kinds ?: emptySet()) } ?: "mix",
            working, !working && state == FaceState.STANDBY, mini, held || grave || x?.pick("agents") == "gentle", hide,
            if (play) k else -1, if (play) ago else CritterPose.NEVER, sway,
            orb, x?.pick("skin_$face")?.ifEmpty { null } ?: "own", animalOrb, life, music.groove,
        )
    }

    fun snapshot(): ExtraFrame = f

    /** Something here is moving that wants the full frame rate. */
    fun lively(): Boolean = f.trick >= 0 || f.music != null || (f.placeR > 0f && f.placeR < 1f) || (f.itemR > 0f && f.itemR < 1f) || (f.holR > 0f && f.holR < 1f) || (f.orb > 0f && f.orb < 1f) || (f.animalOrb > 0f && f.animalOrb < 1f) ||
        (f.back > 0f && f.back < 1f) ||
        // Mini agents can be at work for minutes: their slow moves are fine at the resting rate, so only a fade counts.
        (if (f.agents != null) f.crew > 0f && f.crew < 1f else f.crew > 0f && f.working)
}

/** The owner's own weather and hour, for a place that has a sky (the desktop's placeSky). */
fun placeSky(snow: Double, rain: Double, cloud: Double, known: Boolean, hour: Int): Map<String, String> = mapOf(
    "weather" to when { snow >= 0.2 -> "snow"; rain >= 0.2 -> "rain"; known && cloud < 0.35 -> "sun"; else -> "" },
    "hour" to when { hour >= 21 || hour < 6 -> "night"; hour >= 17 -> "evening"; else -> "daytime" },
)
