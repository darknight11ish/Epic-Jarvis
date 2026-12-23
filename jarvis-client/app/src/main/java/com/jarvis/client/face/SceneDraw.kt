package com.jarvis.client.face

import android.graphics.BlurMaskFilter
import android.graphics.Canvas
import android.graphics.DashPathEffect
import android.graphics.LinearGradient
import android.graphics.Matrix
import android.graphics.Paint
import android.graphics.Path
import android.graphics.PorterDuff
import android.graphics.PorterDuffXfermode
import android.graphics.RadialGradient
import android.graphics.RectF
import android.graphics.Shader
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.ceil
import kotlin.math.cos
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sin
import kotlin.math.sqrt
import kotlin.math.tan

/** `#rgb`, `#rrggbb`, `#rrggbbaa` and `rgba(r,g,b,a)`, as an Android colour. */
internal object SceneColour {
    private val seen = object : LinkedHashMap<String, Int>(256, 0.75f, true) {
        override fun removeEldestEntry(eldest: MutableMap.MutableEntry<String, Int>?) = size > 512
    }

    @Synchronized
    fun of(s: String): Int = seen.getOrPut(s) { read(s) }

    private fun read(s: String): Int {
        if (s.startsWith("#")) {
            val h = if (s.length <= 5) s.drop(1).map { "$it$it" }.joinToString("") else s.drop(1)
            val v = h.toLongOrNull(16) ?: return 0
            return if (h.length == 8) (((v and 0xff) shl 24) or (v ushr 8)).toInt() else (0xff000000 or v).toInt()
        }
        val p = s.substringAfter('(', "").substringBefore(')').split(',').map { it.trim().toDoubleOrNull() ?: 0.0 }
        if (p.size < 3) return 0
        fun ch(v: Double) = Math.round(v).toInt().coerceIn(0, 255)
        return (ch((p.getOrNull(3) ?: 1.0) * 255) shl 24) or (ch(p[0]) shl 16) or (ch(p[1]) shl 8) or ch(p[2])
    }
}

/**
 * [SceneCanvas] on a real Android canvas: the browser canvas calls the scene
 * uses, with the browser's rules (a path keeps its place when the canvas is
 * moved, `save` keeps the pens as well as the position).
 *
 * Drawn on a bitmap's own canvas for the places - blur and glow need the
 * software one - and straight on the screen's for the lens and the clock,
 * which use neither.
 */
internal class CanvasScene(private val g: Canvas) : SceneCanvas {
    private class Pens {
        var fill: Any = "#000000"
        var stroke: Any = "#000000"
        var alpha = 1.0
        var line = 1.0
        var cap = Paint.Cap.BUTT
        var add: PorterDuff.Mode? = null
        var blur = 0.0
        var shadow = "#00000000"
        var shadowR = 0.0
        val at = Matrix()

        fun copy() = Pens().also {
            it.fill = fill; it.stroke = stroke; it.alpha = alpha; it.line = line; it.cap = cap
            it.add = add; it.blur = blur; it.shadow = shadow; it.shadowR = shadowR; it.at.set(at)
        }
    }

    private var pens = Pens()
    private val kept = ArrayDeque<Pens>()

    // The path, in the units of [pathAt] - which is brought up to date when
    // the canvas has moved since ([sync]).
    private val path = Path()
    private val pathAt = Matrix()
    private var started = false
    private val inverse = Matrix()
    private val paint = Paint(Paint.ANTI_ALIAS_FLAG or Paint.DITHER_FLAG)
    private val box = RectF()

    private fun sync() {
        if (pathAt == pens.at) return
        if (!path.isEmpty && pens.at.invert(inverse)) {
            inverse.preConcat(pathAt)
            path.transform(inverse)
        }
        pathAt.set(pens.at)
    }

    override fun get(name: String): Any? = when (name) {
        "globalAlpha" -> pens.alpha
        else -> null
    }

    override fun set(name: String, value: Any?) {
        when (name) {
            "fillStyle" -> pens.fill = value ?: return
            "strokeStyle" -> pens.stroke = value ?: return
            "globalAlpha" -> toNum(value).let { if (it in 0.0..1.0) pens.alpha = it }
            "lineWidth" -> toNum(value).let { if (it > 0) pens.line = it }
            "lineCap" -> pens.cap = if (value == "round") Paint.Cap.ROUND else Paint.Cap.BUTT
            "globalCompositeOperation" -> pens.add = when (value) {
                "screen" -> PorterDuff.Mode.SCREEN
                "lighter" -> PorterDuff.Mode.ADD
                "multiply" -> PorterDuff.Mode.MULTIPLY
                else -> null
            }
            "filter" -> pens.blur = value.toString().substringAfter("blur(", "0").substringBefore("px").toDoubleOrNull() ?: 0.0
            "shadowColor" -> pens.shadow = value.toString()
            "shadowBlur" -> pens.shadowR = toNum(value)
        }
    }

    private fun shader(s: SceneGradient): Shader? {
        val n = s.stops.size
        if (n == 0) return null
        val at = s.at
        fun f(i: Int) = at[i].toFloat()
        val colours = IntArray(max(2, n)) { SceneColour.of(s.stops[min(it, n - 1)].second) }
        val stops = FloatArray(max(2, n)) { if (n == 1) it.toFloat() else s.stops[it].first.toFloat() }
        return if (at.size == 4) {
            LinearGradient(f(0), f(1), f(2), f(3), colours, stops, Shader.TileMode.CLAMP)
        } else {
            RadialGradient(f(3), f(4), max(0.01f, f(5)), colours, stops, Shader.TileMode.CLAMP)
        }
    }

    private fun pen(style: Any, stroke: Boolean): Paint {
        paint.reset()
        paint.isAntiAlias = true
        paint.isDither = true
        paint.style = if (stroke) Paint.Style.STROKE else Paint.Style.FILL
        if (stroke) {
            paint.strokeWidth = pens.line.toFloat()
            paint.strokeCap = pens.cap
            paint.strokeMiter = 10f
        }
        if (style is SceneGradient) paint.shader = shader(style) else paint.color = SceneColour.of(style as String)
        // The colour's own see-throughness, times the canvas's.
        paint.alpha = Math.round((if (style is SceneGradient) 255 else paint.alpha) * pens.alpha).toInt()
        pens.add?.let { paint.xfermode = PorterDuffXfermode(it) }
        if (pens.blur > 0) paint.maskFilter = BlurMaskFilter(sigma(pens.blur), BlurMaskFilter.Blur.NORMAL)
        if (pens.shadowR > 0) paint.setShadowLayer(sigma(pens.shadowR / 2), 0f, 0f, SceneColour.of(pens.shadow))
        return paint
    }

    /** Android's blur radius for the browser's: r * 0.57735 + 0.5 is its spread. */
    private fun sigma(s: Double) = max(0.1, (s - 0.5) / 0.57735).toFloat()

    override fun call(name: String, a: DoubleArray, n: Int) {
        fun f(i: Int) = a[i].toFloat()
        when (name) {
            "save" -> { g.save(); kept.addLast(pens); pens = pens.copy() }
            "restore" -> if (kept.isNotEmpty()) { g.restore(); pens = kept.removeLast() }
            "translate" -> { g.translate(f(0), f(1)); pens.at.preTranslate(f(0), f(1)) }
            "scale" -> { g.scale(f(0), f(1)); pens.at.preScale(f(0), f(1)) }
            "rotate" -> Math.toDegrees(a[0]).toFloat().let { g.rotate(it); pens.at.preRotate(it) }
            "beginPath" -> { path.rewind(); pathAt.set(pens.at); started = false }
            "closePath" -> path.close()
            "moveTo" -> { sync(); path.moveTo(f(0), f(1)); started = true }
            "lineTo" -> { sync(); if (started) path.lineTo(f(0), f(1)) else path.moveTo(f(0), f(1)); started = true }
            "quadraticCurveTo" -> { sync(); begin(f(0), f(1)); path.quadTo(f(0), f(1), f(2), f(3)) }
            "bezierCurveTo" -> { sync(); begin(f(0), f(1)); path.cubicTo(f(0), f(1), f(2), f(3), f(4), f(5)) }
            "rect" -> { sync(); path.addRect(f(0), f(1), f(0) + f(2), f(1) + f(3), Path.Direction.CW); started = true }
            "roundRect" -> {
                sync()
                val r = min(a[4], min(abs(a[2]), abs(a[3])) / 2).toFloat()
                path.addRoundRect(f(0), f(1), f(0) + f(2), f(1) + f(3), r, r, Path.Direction.CW)
                started = true
            }
            "arc" -> arc(a[0], a[1], a[2], a[2], 0.0, a[3], a[4], n > 5 && a[5] != 0.0)
            "ellipse" -> arc(a[0], a[1], a[2], a[3], a[4], a[5], a[6], n > 7 && a[7] != 0.0)
            "clip" -> { sync(); g.clipPath(path) }
            "fill" -> { sync(); g.drawPath(path, pen(pens.fill, false)) }
            "stroke" -> { sync(); g.drawPath(path, pen(pens.stroke, true)) }
            "fillRect" -> g.drawRect(min(f(0), f(0) + f(2)), min(f(1), f(1) + f(3)), max(f(0), f(0) + f(2)), max(f(1), f(1) + f(3)), pen(pens.fill, false))
            "strokeRect" -> g.drawRect(f(0), f(1), f(0) + f(2), f(1) + f(3), pen(pens.stroke, true))
            else -> throw SceneError("the canvas cannot $name")
        }
    }

    private fun begin(x: Float, y: Float) { if (!started) { path.moveTo(x, y); started = true } }

    /** Part of an ellipse, joined to what came before with a line, as a browser does. */
    private fun arc(x: Double, y: Double, rx: Double, ry: Double, turn: Double, from: Double, to: Double, back: Boolean) {
        sync()
        var sweep = to - from
        val full = 2 * PI
        if (!back) { sweep = if (sweep >= full) full else ((sweep % full) + full) % full } else { sweep = if (sweep <= -full) -full else -(((-sweep % full) + full) % full) }
        if (rx <= 0.0 || ry <= 0.0) return
        val whole = abs(sweep) >= full - 1e-6
        val p = if (turn == 0.0) path else Path()
        box.set((x - rx).toFloat(), (y - ry).toFloat(), (x + rx).toFloat(), (y + ry).toFloat())
        val deg = Math.toDegrees(from).toFloat()
        if (whole) {
            // arcTo of a full turn draws nothing: two halves.
            val half = if (sweep > 0) 180f else -180f
            p.arcTo(box, deg, half, !started || turn != 0.0)
            p.arcTo(box, deg + half, half, false)
        } else {
            p.arcTo(box, deg, Math.toDegrees(sweep).toFloat(), !started || turn != 0.0)
        }
        if (turn != 0.0) {
            val m = Matrix()
            m.setRotate(Math.toDegrees(turn).toFloat(), x.toFloat(), y.toFloat())
            p.transform(m)
            path.addPath(p)
        }
        started = true
    }
}

/**
 * The scene's little pictures that are written as SVG text - the helpers and
 * the pet round Send ([SceneScript.call] "crew", "hug") - drawn on an Android
 * canvas. It reads exactly what face-scene.js writes: groups with a move, a
 * turn and a size, paths, circles, ellipses and rectangles, with a fill, a
 * line and how see-through they are. Nothing else, and nothing from outside:
 * the text only ever comes from the app's own asset.
 */
internal object SvgDraw {
    private val TAG = Regex("<(/?)([a-z]+)([^>]*?)(/?)>")
    private val ATTR = Regex("([a-z-]+)=\"([^\"]*)\"")
    private val STEP = Regex("(translate|rotate|scale)\\(([^)]*)\\)")
    private val NUMBER = Regex("-?(?:\\d+\\.?\\d*|\\.\\d+)(?:e-?\\d+)?")

    private val paint = Paint(Paint.ANTI_ALIAS_FLAG)

    fun draw(g: Canvas, text: String, alpha: Float = 1f) {
        val stack = ArrayDeque<Pen>()
        var pen = Pen(alpha = alpha)
        for (m in TAG.findAll(text)) {
            if (m.groupValues[1] == "/") {
                if (m.groupValues[2] == "g") { g.restore(); pen = stack.removeLast() }
                continue
            }
            val at = ATTR.findAll(m.groupValues[3]).associate { it.groupValues[1] to it.groupValues[2] }
            val next = pen.with(at)
            if (m.groupValues[2] == "g") {
                g.save()
                move(g, at["transform"])
                stack.addLast(pen)
                pen = next
                if (m.groupValues[4] == "/") { g.restore(); pen = stack.removeLast() }
                continue
            }
            val path = outline(m.groupValues[2], at) ?: continue
            g.save()
            move(g, at["transform"])
            next.fill?.let {
                paint.reset(); paint.isAntiAlias = true
                paint.color = it; paint.alpha = Math.round(paint.alpha * next.alpha)
                g.drawPath(path, paint)
            }
            next.stroke?.let {
                paint.reset(); paint.isAntiAlias = true
                paint.style = Paint.Style.STROKE
                paint.color = it; paint.alpha = Math.round(paint.alpha * next.alpha)
                paint.strokeWidth = next.width; paint.strokeCap = next.cap; paint.strokeJoin = next.join
                next.dash?.let { d -> paint.pathEffect = DashPathEffect(d, 0f) }
                g.drawPath(path, paint)
            }
            g.restore()
        }
    }

    private data class Pen(
        val fill: Int? = 0xff000000.toInt(), val stroke: Int? = null, val width: Float = 1f,
        val cap: Paint.Cap = Paint.Cap.BUTT, val join: Paint.Join = Paint.Join.MITER,
        val dash: FloatArray? = null, val alpha: Float = 1f,
    ) {
        private fun colour(v: String?, was: Int?) = when (v) { null -> was; "none" -> null; else -> SceneColour.of(v) }
        fun with(a: Map<String, String>) = copy(
            fill = colour(a["fill"], fill), stroke = colour(a["stroke"], stroke),
            width = a["stroke-width"]?.toFloatOrNull() ?: width,
            cap = when (a["stroke-linecap"]) { null -> cap; "round" -> Paint.Cap.ROUND; else -> Paint.Cap.BUTT },
            join = when (a["stroke-linejoin"]) { null -> join; "round" -> Paint.Join.ROUND; else -> Paint.Join.MITER },
            dash = a["stroke-dasharray"]?.let { numbers(it).toFloatArray() } ?: dash,
            alpha = alpha * (a["opacity"]?.toFloatOrNull() ?: 1f),
        )
    }

    private fun numbers(s: String) = NUMBER.findAll(s).map { it.value.toFloat() }.toList()

    private fun move(g: Canvas, t: String?) {
        for (m in STEP.findAll(t ?: return)) {
            val n = numbers(m.groupValues[2])
            when (m.groupValues[1]) {
                "translate" -> g.translate(n[0], n.getOrElse(1) { 0f })
                "rotate" -> g.rotate(n[0])
                else -> g.scale(n[0], n.getOrElse(1) { n[0] })
            }
        }
    }

    private fun outline(kind: String, a: Map<String, String>): Path? {
        fun n(k: String) = a[k]?.toFloatOrNull() ?: 0f
        return when (kind) {
            "path" -> SvgPath.read(a["d"] ?: return null)
            "circle" -> Path().apply { addCircle(n("cx"), n("cy"), n("r"), Path.Direction.CW) }
            "ellipse" -> Path().apply { addOval(n("cx") - n("rx"), n("cy") - n("ry"), n("cx") + n("rx"), n("cy") + n("ry"), Path.Direction.CW) }
            "rect" -> Path().apply {
                val rx = a["rx"]?.toFloatOrNull() ?: 0f
                addRoundRect(n("x"), n("y"), n("x") + n("width"), n("y") + n("height"), rx, a["ry"]?.toFloatOrNull() ?: rx, Path.Direction.CW)
            }
            else -> null
        }
    }
}

/** An SVG `d`, as an Android path. */
internal object SvgPath {
    private val PART = Regex("[A-Za-z]|-?(?:\\d+\\.?\\d*|\\.\\d+)(?:e-?\\d+)?")

    fun read(d: String): Path {
        val p = Path()
        val t = PART.findAll(d).map { it.value }.toList()
        var i = 0
        var op = 'M'
        var x = 0f
        var y = 0f
        var sx = 0f
        var sy = 0f
        fun n() = t[i++].toFloat()
        while (i < t.size) {
            if (t[i][0].isLetter()) op = t[i++][0]
            val ox = if (op.isLowerCase()) x else 0f
            val oy = if (op.isLowerCase()) y else 0f
            when (op.uppercaseChar()) {
                'M' -> { x = ox + n(); y = oy + n(); p.moveTo(x, y); sx = x; sy = y; op = if (op == 'm') 'l' else 'L' }
                'L' -> { x = ox + n(); y = oy + n(); p.lineTo(x, y) }
                'H' -> { x = ox + n(); p.lineTo(x, y) }
                'V' -> { y = oy + n(); p.lineTo(x, y) }
                'Q' -> { val a = ox + n(); val b = oy + n(); x = ox + n(); y = oy + n(); p.quadTo(a, b, x, y) }
                'C' -> { val a = ox + n(); val b = oy + n(); val c = ox + n(); val e = oy + n(); x = ox + n(); y = oy + n(); p.cubicTo(a, b, c, e, x, y) }
                'A' -> {
                    val rx = n(); val ry = n(); val turn = n(); val large = n() != 0f; val sweep = n() != 0f
                    val nx = ox + n(); val ny = oy + n()
                    arc(p, x.toDouble(), y.toDouble(), rx.toDouble(), ry.toDouble(), turn.toDouble(), large, sweep, nx.toDouble(), ny.toDouble())
                    x = nx; y = ny
                }
                'Z' -> { p.close(); x = sx; y = sy }
                else -> throw SceneError("a path cannot $op")
            }
        }
        return p
    }

    /** An SVG arc as curves (the SVG standard's own sums, F.6.5). */
    private fun arc(p: Path, x0: Double, y0: Double, r1: Double, r2: Double, deg: Double, large: Boolean, sweep: Boolean, x: Double, y: Double) {
        if (r1 == 0.0 || r2 == 0.0) { p.lineTo(x.toFloat(), y.toFloat()); return }
        val f = Math.toRadians(deg); val cf = cos(f); val sf = sin(f)
        val dx = (x0 - x) / 2; val dy = (y0 - y) / 2
        val a = cf * dx + sf * dy; val b = -sf * dx + cf * dy
        var rx = abs(r1); var ry = abs(r2)
        val l = a * a / (rx * rx) + b * b / (ry * ry)
        if (l > 1) { rx *= sqrt(l); ry *= sqrt(l) }
        val q = rx * rx * b * b + ry * ry * a * a
        val c = (if (large == sweep) -1 else 1) * sqrt(max(0.0, (rx * rx * ry * ry - q) / q))
        val ca = c * rx * b / ry; val cb = -c * ry * a / rx
        val mx = cf * ca - sf * cb + (x0 + x) / 2; val my = sf * ca + cf * cb + (y0 + y) / 2
        val from = atan2((b - cb) / ry, (a - ca) / rx)
        var turn = atan2((-b - cb) / ry, (-a - ca) / rx) - from
        if (sweep && turn < 0) turn += 2 * PI
        if (!sweep && turn > 0) turn -= 2 * PI
        val parts = max(1, ceil(abs(turn) / (PI / 2) - 1e-9).toInt())
        val step = turn / parts
        val k = 4.0 / 3 * tan(step / 4)
        fun at(u: Double, v: Double, put: (Float, Float) -> Unit) =
            put((mx + cf * rx * u - sf * ry * v).toFloat(), (my + sf * rx * u + cf * ry * v).toFloat())
        for (i in 0 until parts) {
            val s = from + i * step; val e = s + step
            var c1x = 0f; var c1y = 0f; var c2x = 0f; var c2y = 0f
            at(cos(s) - k * sin(s), sin(s) + k * cos(s)) { u, v -> c1x = u; c1y = v }
            at(cos(e) + k * sin(e), sin(e) - k * cos(e)) { u, v -> c2x = u; c2y = v }
            at(cos(e), sin(e)) { u, v -> p.cubicTo(c1x, c1y, c2x, c2y, u, v) }
        }
    }
}
