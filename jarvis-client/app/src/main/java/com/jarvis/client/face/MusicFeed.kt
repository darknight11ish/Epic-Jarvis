package com.jarvis.client.face

import com.jarvis.client.FaceState

/**
 * What every face on this phone knows of the music it plays: set by
 * platform/MusicEar.kt, read each frame. A speed and the time of a beat, never
 * sound and never a title.
 */
object MusicNow {
    /** The newest beat, on [System.nanoTime]'s clock in seconds; null: no music. */
    @Volatile var heard: MusicMoves.Heard? = null
    /** Android lets Atlas hear the phone's own sound (the microphone permission it already has for voice). Null: not looked yet. */
    @Volatile var allowed: Boolean? = null
    /** Seconds the sound reaches the ear after the phone made it: wireless headphones. */
    @Volatile var late: Float = 0f
    /** A video being watched together: then the face watches that. */
    @Volatile var video: Boolean = false

    /** Wakes the ear; set by it. */
    @Volatile internal var wake: (() -> Unit)? = null
    @Volatile private var wantedAt = 0L
    private var wokeAt = 0L

    /** A face that could move to music is on screen now. With no word for [WORD_NS] the ear shuts by itself. */
    fun want(nowNs: Long) {
        wantedAt = nowNs
        if (wokeAt == 0L || nowNs - wokeAt > WAKE_NS) { wokeAt = nowNs; wake?.invoke() }
    }
    fun wanted(nowNs: Long): Boolean = wantedAt != 0L && nowNs - wantedAt < WORD_NS

    const val WORD_NS = 5_000_000_000L
    private const val WAKE_NS = 2_000_000_000L

    internal fun resetForTest() { heard = null; allowed = null; late = 0f; video = false; wake = null; wantedAt = 0L; wokeAt = 0L }
}

/** One frame of moving to music, for the pose: its shares, where in the song, and how big the steps are. */
class Groove(val moves: MusicMoves.Moves, val beat: MusicMoves.Beat, val size: Float) {
    /** How far the instrument has come into its hands, 0..1 (the desktop's gpu()). */
    val shown: Float get() { val k = ((moves.play - 0.35f) / 0.4f).coerceIn(0f, 1f); return k * k * (3f - 2f * k) }
}

/**
 * One face's side of it: the desktop's musicMay() and musicStep() in
 * faces.html, rule for rule. It rests - and asks for nothing, so the ear shuts -
 * while the switch is off, kept still, under calm motion, in a serious moment,
 * for an approval or an error, asleep, while a video or the screen is watched
 * together, and on battery saver ([step]'s `quiet`). While Atlas is busy, or you are in a focus
 * session, only a foot keeps time.
 */
internal class MusicFeed(private val now: MusicNow = MusicNow) {
    private var clock = MusicMoves.Clock()
    private var moves = MusicMoves.Moves()
    private var face = ""
    private var last = 0L
    var groove: Groove? = null
        private set

    fun step(
        x: FaceExtras?, id: String, state: FaceState, quiet: Boolean, held: Boolean, focus: Boolean, nowNs: Long,
        ready: () -> Boolean,
    ) {
        val how = MusicMoves.HOW[id]
        if (how == null || x == null) { groove = null; moves = MusicMoves.Moves(); return }
        val gap = (nowNs - last) / 1e9f
        val dt = gap.coerceIn(0f, 0.25f)
        if (gap > 1f || id != face) moves = MusicMoves.Moves()
        last = nowNs; face = id
        val may = x.on("music_phone") && !quiet && !now.video && now.allowed != false &&
            (state == FaceState.IDLE || state in BUSY)
        if (may) now.want(nowNs)
        val wait = when (x.pick("music_late")) { "little" -> 0.12f; "more" -> 0.24f; else -> 0f } + now.late
        val t = nowNs / 1e9
        val e = now.heard
        clock = MusicMoves.clockStep(clock, e?.copy(at = e.at + wait), t, dt, moves.still)
        val m = MusicMoves.beat(clock.b, clock.bpm, clock.e)
        val gentle = x.pick("movement") == "gentle"
        var want = ""
        if (may && clock.on && !held) {
            val pick = x.pick("music_do")
            want = if (pick == MusicMoves.TAP || pick == MusicMoves.PLAY || pick == MusicMoves.DANCE) pick else
                MusicMoves.choose(id, clock.b, if (gentle) minOf(clock.e, 0.3f) else clock.e)
            if (state != FaceState.IDLE || focus) want = MusicMoves.TAP
            // An instrument is only taken up once it can be drawn (ready also has it built).
            if (how.inst != null && want == MusicMoves.PLAY && !ready()) want = MusicMoves.TAP
        }
        moves = MusicMoves.movesStep(moves, id, m, dt, want, if (may) 0.6f else 0.35f)
        groove = if (moves.still && moves.turn == 0f) null else Groove(moves, m, if (gentle) 0.6f else 1f)
    }

    private companion object {
        val BUSY = setOf(FaceState.LISTENING, FaceState.THINKING, FaceState.SPEAKING)
    }
}
