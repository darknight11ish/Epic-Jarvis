package com.jarvis.client.face

import android.content.Context
import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.Paint
import android.graphics.Path
import android.graphics.PorterDuff
import android.graphics.RectF
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.nativeCanvas
import java.util.Calendar
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

/**
 * The places, holidays, helpers, lens and pet on this phone's screen: the
 * desktop's own drawing (SceneScript.kt), kept off the frame.
 *
 * A place is a painting made once and a little that moves over it. Both are
 * drawn on a background thread into a picture [FPS] times a second at most,
 * and a frame only shows the newest one - so however slow the drawing, the
 * animal in front never waits for it.
 */
object SceneStage {
    @Volatile internal var scene: SceneScript? = null
        private set
    private var asked = false

    /** Reads the scene and the clothes, once, in the background. Until then the face is as it always was. */
    @Synchronized
    fun load(context: Context) {
        if (asked) return
        asked = true
        val assets = context.applicationContext.assets
        fun text(name: String) = assets.open(name).bufferedReader().use { it.readText() }
        Made.read = { text("critter-made.json") }
        FaceWork.post("The face's places") {
            val s = SceneScript.read(text("face-scene.json"))
            CritterWear.load(text("critter-wear.json"))
            ExtrasNow.facts = factsOf(s)
            scene = s
        }
    }

    internal fun factsOf(s: SceneScript): SceneFacts {
        fun map(name: String) = s.value(name) as Map<*, *>
        val h = map("H")
        fun of(id: Any?, k: String) = (h[id] as Map<*, *>)[k] as String
        return SceneFacts(
            places = map("P").keys.map { it as String }.toSet(),
            home = map("HOME").entries.associate { it.key as String to it.value as String },
            wear = h.keys.associate { it as String to of(it, "wear") },
            tint = h.keys.associate { it as String to (of(it, "a") to of(it, "b")) },
            kinds = map("KINDS").keys.map { it as String }.toSet(),
        )
    }

    internal const val FPS = 12
    /** The scene's own square. */
    internal const val S = 560

    // The paintings, the last few: about 2.8 MB each.
    private val painted = object : LinkedHashMap<String, Bitmap>(4, 0.75f, true) {
        override fun removeEldestEntry(eldest: MutableMap.MutableEntry<String, Bitmap>?) = size > 3
    }

    /** A place with nothing moving, [px] a side. Slow the first time: never on the main thread. */
    internal fun painting(s: SceneScript, id: String, px: Int): Bitmap = synchronized(painted) {
        painted["$id $px"]?.let { return it }
        val b = Bitmap.createBitmap(px, px, Bitmap.Config.ARGB_8888)
        val g = Canvas(b)
        g.scale(px / S.toFloat(), px / S.toFloat())
        s.run(((s.value("P") as Map<*, *>)[id] as Map<*, *>)["far"], CanvasScene(g), S)
        painted["$id $px"] = b
        b
    }

    /** The scene has been read. */
    val ready: Boolean get() = scene != null

    /** Whether there is a flat copy of this face to curl round Send. */
    fun knowsPet(face: String): Boolean = (scene?.value("FUR") as? Map<*, *>)?.let { fur ->
        // (The owner's own character: whatever it looks like now.)
        if (face == "made") Made.now?.let { @Suppress("UNCHECKED_CAST") (fur as MutableMap<String, Any?>).put("made", LinkedHashMap<String, Any?>(it.flat)) }
        fur.containsKey(face)
    } == true

    /** That pet, as the scene's own small picture (SvgDraw draws it). Sizes in dp. */
    fun pet(face: String, w: Double, h: Double, corner: Double, pose: Map<String, Any>): String? =
        runCatching { scene?.call("hug", face, w, h, corner, pose) as? String }.getOrNull()

    /** One place, still, for the Face studio. Slow: never on the main thread. */
    fun placePicture(place: String, px: Int): Bitmap? = scene?.takeIf { ExtrasNow.facts?.places?.contains(place) == true }?.let { small(it, place, "", false, px) }

    /** One place or holiday drawn still, for the Face studio's small pictures. Off the main thread. */
    internal fun small(s: SceneScript, place: String, hol: String, front: Boolean, px: Int): Bitmap {
        val b = Bitmap.createBitmap(px, px, Bitmap.Config.ARGB_8888)
        val g = Canvas(b)
        g.scale(px / S.toFloat(), px / S.toFloat())
        val c = CanvasScene(g)
        fun part(of: String, id: String, k: String) = ((s.value(of) as Map<*, *>)[id] as Map<*, *>)[k]
        if (place.isNotEmpty() && !front) {
            s.run(part("P", place, "far"), c, S)
            s.run(part("P", place, "live"), c, S, 4)
        }
        if (hol.isNotEmpty()) s.run(part("H", hol, if (front) "front" else "back"), c, S, 4)
        return b
    }
}

/**
 * One face's scenery: what is behind it and in front of it. Asks the
 * background thread for the next picture as the old one ages, and shows the
 * newest there is.
 */
class Scenery {
    /** One thing drawn over and over, on two pictures in turn. */
    private class Reel {
        private var pictures = arrayOfNulls<Bitmap>(2)
        private var turn = 0
        @Volatile var shown: Bitmap? = null
            private set
        /** What [shown] is a picture of. */
        @Volatile var of: String = ""
            private set
        @Volatile private var busy = false
        private var at = 0.0
        private var drawnAt = 0L

        /** Draw it again if it is another thing, or time has moved on. [t]: the scene's clock. */
        fun want(id: String, t: Double, px: Int, nowNs: Long, draw: (Canvas) -> Unit) {
            if (busy || px < 8) return
            val old = nowNs - drawnAt > 1_000_000_000L / SceneStage.FPS
            if (of == id && shown?.width == px && (!old || t == at)) return
            busy = true
            FaceWork.post("A place") {
                try {
                    val i = 1 - turn
                    val b = pictures[i]?.takeIf { it.width == px } ?: Bitmap.createBitmap(px, px, Bitmap.Config.ARGB_8888)
                    pictures[i] = b
                    val g = Canvas(b)
                    g.drawColor(0, PorterDuff.Mode.CLEAR)
                    g.scale(px / SceneStage.S.toFloat(), px / SceneStage.S.toFloat())
                    draw(g)
                    b.prepareToDraw()
                    turn = i
                    at = t
                    drawnAt = System.nanoTime()
                    of = id
                    shown = b
                } finally {
                    busy = false
                }
            }
        }
    }

    private val place = Reel()
    private val behind = Reel()
    private val front = Reel()
    private val paint = Paint(Paint.FILTER_BITMAP_FLAG)
    private val box = RectF()
    private val round = Path()

    private fun part(s: SceneScript, of: String, id: String, k: String): Any? = ((s.value(of) as? Map<*, *>)?.get(id) as? Map<*, *>)?.get(k)

    private fun show(g: Canvas, b: Bitmap, side: Float, w: Float, h: Float, alpha: Float) {
        paint.alpha = (alpha * 255).roundToInt().coerceIn(0, 255)
        box.set((w - side) / 2, (h - side) / 2, (w + side) / 2, (h + side) / 2)
        g.drawBitmap(b, null, box, paint)
    }

    private fun px(side: Float) = min(840, max(16, (side / 16).roundToInt() * 16))

    private fun sky(nowMs: Long): Map<String, String>? {
        val w = SkyNow.stored.live(nowMs) ?: return null
        val x = w.weather
        return placeSky(x?.snow ?: 0.0, x?.rain ?: 0.0, x?.cloud ?: 1.0, x != null, Calendar.getInstance().get(Calendar.HOUR_OF_DAY))
    }

    /** Whether a place covers what is behind the face, so the plain sky is not drawn as well. */
    fun covers(x: ExtraFrame): Boolean = x.placeR > 0.99f && place.of == x.place && place.shown != null

    /** Behind the animal: its place, then the holiday's garland. */
    fun DrawScope.drawBehind(x: ExtraFrame, dim: Float, ground: Color) {
        val s = SceneStage.scene ?: return
        val w = size.width
        val h = size.height
        val now = System.nanoTime()
        val g = drawContext.canvas.nativeCanvas
        val big = max(w, h)
        if (x.place.isNotEmpty() && x.placeR > 0f) {
            val sky = sky(System.currentTimeMillis())
            place.want(x.place, x.placeT, px(big), now) { c ->
                val far = SceneStage.painting(s, x.place, px(big))
                box(c, far)
                val scene = CanvasScene(c)
                s.run(part(s, "P", x.place, "live"), scene, SceneStage.S, x.placeT)
                if (sky != null) s.call("sky", scene, x.place, sky, SceneStage.S, x.placeT)
            }
            place.shown?.takeIf { place.of == x.place }?.let { b ->
                // A picture with soft corners, not a hard square.
                g.save()
                round.rewind()
                val r = min(w, h) * 0.08f
                round.addRoundRect(0f, 0f, w, h, r, r, Path.Direction.CW)
                g.clipPath(round)
                show(g, b, big, w, h, x.placeR)
                g.restore()
            }
        }
        if (x.hol.isNotEmpty() && x.holR > 0f) {
            behind.want(x.hol, x.placeT, px(min(w, h)), now) { c -> s.run(part(s, "H", x.hol, "back"), CanvasScene(c), SceneStage.S, x.placeT) }
            behind.shown?.takeIf { behind.of == x.hol }?.let { show(g, it, min(w, h), w, h, x.holR) }
        }
        if (dim < 1f && (x.placeR > 0f || x.holR > 0f)) drawRect(ground.copy(alpha = (1f - dim).coerceIn(0f, 1f)))
    }

    private fun box(c: Canvas, far: Bitmap) {
        // (Its own paint: this runs on the background thread.)
        c.drawBitmap(far, null, RectF(0f, 0f, SceneStage.S.toFloat(), SceneStage.S.toFloat()), Paint(Paint.FILTER_BITMAP_FLAG))
    }

    /**
     * In front of it: what flies off a trick, what a holiday stands in the
     * corners, then the watching lens, the small clock and the helpers.
     */
    fun DrawScope.drawFront(face: CritterFace, f: FaceFrame, dim: Float, hot: String) {
        val x = f.extra
        val s = SceneStage.scene ?: return
        val w = size.width
        val h = size.height
        val k = min(w, h)
        if (k < 1f) return
        val near = face.framing(k / density)
        val g = drawContext.canvas.nativeCanvas
        g.save()
        g.translate((w - k) / 2, (h - k) / 2)
        val quiet = f.calm || f.stillW > 0.5f || f.seriousW > 0.5f || f.state == com.jarvis.client.FaceState.APPROVAL || f.state == com.jarvis.client.FaceState.ERROR
        if (!quiet && x.hide < 0.5f && face.tellsHead(f)) {
            val trick = if (x.trick < 0) null else listOf(x.trick, x.trickAgo)
            runCatching { s.call("over", CanvasScene(g), face.id, trick, mapOf("head" to face.headIn(f, near), "hot" to hot), k, x.t) }
        }
        if (x.hol.isNotEmpty() && x.holR > 0f) {
            front.want(x.hol, x.placeT, px(k), System.nanoTime()) { c -> s.run(part(s, "H", x.hol, "front"), CanvasScene(c), SceneStage.S, x.placeT) }
            front.shown?.takeIf { front.of == x.hol }?.let {
                paint.alpha = (x.holR * dim * 255).roundToInt().coerceIn(0, 255)
                box.set(0f, 0f, k, k)
                g.drawBitmap(it, null, box, paint)
            }
        }
        val seen = x.lens * (1f - 2f * x.back)
        if (seen > 0.02f) face.orbAt(f, s, near)?.let { s.call("lens", CanvasScene(g), it[0] * k, it[1] * k, k * 0.06, seen, x.open, x.t) }
        if (x.soon > 0f) s.call("minutes", CanvasScene(g), k, x.soon, x.t)
        if (x.crew > 0.01f) drawCrew(g, s, x, k)
        g.restore()
    }

    private fun drawCrew(g: Canvas, s: SceneScript, x: ExtraFrame, k: Float) {
        val day = Math.floorMod(System.currentTimeMillis() / 86_400_000L, 6L).toInt()
        val text = s.call("crew", x.t, x.crewN, x.crewKind, x.working, day, x.nap) as? String ?: return
        g.save()
        g.scale(k / 400f, k / 400f)
        // One helper out by itself is drawn twice as big: there is nothing else to see.
        if (x.hide > 0.5f && x.crewN == 1) { g.scale(2f, 2f); g.translate(-25f, -200f) }
        SvgDraw.draw(g, text, x.crew)
        g.restore()
    }
}
