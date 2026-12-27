package com.jarvis.client.ui.screens

import android.content.Context
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableDoubleStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import com.jarvis.client.net.StoryDesk
import com.jarvis.client.platform.PowerWatch
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.ui.theme.LocalMotion
import kotlinx.coroutines.delay
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.floor
import kotlin.math.hypot
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * The story tree: a seed that grows into a tree as a person's story does. The picture is made of
 * their own story (roots, a limb for each recording, leaves for words, blossom for pages read to
 * them, fruit for agreed pages) and is the same for the same tree and seed every time. The stage says
 * which parts the tree has; its fullness (from how long the story is) says how big they are. Its
 * kind is the tree the person chose; "atlas" or nothing is a tree of its own from the seed.
 *
 * It is the recipe of the desktop's story-tree.js, line for line - change both. A new stage grows
 * into place once, then the crown sways a little. With Android's "Remove animations", the Motion
 * setting holding cards still, or Battery Saver on, it is simply shown still.
 *
 * @param animate false shows it still.
 * @param small the cheap thumbnail: fewer leaves, no stars, no sway, no growing. Anything drawn
 *   narrower than 96 dp is one, whatever is passed.
 * @param who the person's name, for what a screen reader says.
 */
@Composable
fun StoryTree(
    tree: StoryDesk.Tree,
    modifier: Modifier = Modifier,
    animate: Boolean = true,
    small: Boolean = false,
    who: String = "",
) {
    val context = LocalContext.current
    val dark = LocalChrome.current.dark
    val motion = LocalMotion.current
    var saver by remember { mutableStateOf(false) }
    DisposableEffect(context) {
        val stop = PowerWatch.watch(context) { on, _ -> saver = on }
        onDispose { stop() }
    }
    val density = LocalDensity.current
    var narrow by remember { mutableStateOf<Boolean?>(null) }
    val thumb = small || narrow == true
    val mayMove = animate && !thumb && !motion.reduced && !motion.cardsStill && !saver
    val moving = mayMove && narrow != null
    val stage = tree.stage.coerceIn(0, 7)

    // Where to grow from: the stage this phone last showed for this tree.
    // (not looked at until the size is known, so a thumbnail never uses up the growing).
    val from = remember(tree.seed, stage, narrow != null) {
        val prefs = context.getSharedPreferences("story_tree", Context.MODE_PRIVATE)
        val key = tree.seed.toString()
        val before = if (prefs.contains(key)) prefs.getInt(key, stage) else stage
        if (animate && narrow != null && !thumb) prefs.edit().putInt(key, stage).apply()
        before
    }
    var g by remember(tree.seed, stage, mayMove) {
        mutableDoubleStateOf(if (mayMove && from < stage) from.toDouble() else stage.toDouble())
    }
    LaunchedEffect(tree.seed, stage, mayMove, moving) {
        if (!mayMove || g >= stage) {
            g = stage.toDouble()
            return@LaunchedEffect
        }
        if (!moving) return@LaunchedEffect
        val start = g
        val begun = withFrameNanos { it }
        var p = 0.0
        while (p < 1.0) {
            val now = withFrameNanos { it }
            p = ((now - begun) / 1_000_000.0 / StoryTreeShape.GROW_MS).coerceIn(0.0, 1.0)
            val next = start + (stage - start) * StoryTreeShape.smooth(p)
            // a new drawing every few hundredths of a stage is smooth enough, and cheaper
            if (p >= 1.0 || next - g > 0.03) g = next
        }
    }

    val drawing = remember(tree, g, dark, thumb) { painted(StoryTreeShape.build(tree, g, thumb, dark)) }

    // A slow clock for the sway, running only while the app is on screen.
    var time by remember { mutableDoubleStateOf(0.0) }
    val owner = LocalLifecycleOwner.current
    LaunchedEffect(moving, owner) {
        if (!moving) {
            time = 0.0
            return@LaunchedEffect
        }
        owner.lifecycle.repeatOnLifecycle(Lifecycle.State.RESUMED) {
            while (true) {
                delay(SWAY_STEP_MS)
                time += SWAY_STEP_MS / 1000.0
            }
        }
    }

    val words = StoryTreeShape.label(tree, who)
    Canvas(
        modifier
            .aspectRatio(1f)
            .onSizeChanged { narrow = with(density) { it.width.toDp() } < 96.dp }
            .semantics { contentDescription = words },
    ) {
        val unit = min(size.width, size.height) / 400f
        translate((size.width - unit * 400f) / 2f, size.height - unit * 400f) {
            scale(unit, unit, Offset.Zero) {
                for (group in drawing) {
                    val pivot = group.pivot
                    if (moving && group.turn >= 0 && pivot != null) {
                        rotate(StoryTreeShape.sway(group.turn, time), pivot) {
                            for (s in group.shapes) drawPath(s.path, s.color, style = s.style)
                        }
                    } else {
                        for (s in group.shapes) drawPath(s.path, s.color, style = s.style)
                    }
                }
            }
        }
    }
}

private const val SWAY_STEP_MS = 50L

private class Stroked(val path: Path, val color: Color, val style: androidx.compose.ui.graphics.drawscope.DrawStyle)
private class Layer(val pivot: Offset?, val turn: Int, val shapes: List<Stroked>)

/** The recipe's numbers as Compose paths, made once for a drawing and not once a frame. */
private fun painted(scene: StoryTreeShape.Scene): List<Layer> = scene.groups.map { group ->
    Layer(
        pivot = group.pivot?.let { Offset(it.x.toFloat(), it.y.toFloat()) },
        turn = group.turn,
        shapes = group.shapes.map { s ->
            val path = Path()
            for (c in s.d) {
                val v = c.v
                when (c.op) {
                    'M' -> path.moveTo(v[0].toFloat(), v[1].toFloat())
                    'L' -> path.lineTo(v[0].toFloat(), v[1].toFloat())
                    'Q' -> path.quadraticTo(v[0].toFloat(), v[1].toFloat(), v[2].toFloat(), v[3].toFloat())
                    'C' -> path.cubicTo(
                        v[0].toFloat(), v[1].toFloat(), v[2].toFloat(), v[3].toFloat(), v[4].toFloat(), v[5].toFloat(),
                    )
                    else -> path.close()
                }
            }
            val argb = s.stroke ?: s.fill ?: 0L
            Stroked(
                path = path,
                color = Color(argb or 0xFF000000L).copy(alpha = s.op.toFloat().coerceIn(0f, 1f)),
                style = if (s.stroke != null) {
                    Stroke(width = s.w.toFloat(), cap = StrokeCap.Round)
                } else {
                    androidx.compose.ui.graphics.drawscope.Fill
                },
            )
        },
    )
}

/**
 * The geometry, on a 400 x 400 field, back to front. Pure: no Android and no Compose, so
 * StoryTreeShapeTest.kt runs it. Colours are 0xRRGGBB.
 */
object StoryTreeShape {
    const val GROW_MS = 2600.0
    private const val GROUND = 318.0
    private const val MID = 200.0

    data class Pt(val x: Double, val y: Double)
    data class Cmd(val op: Char, val v: List<Double>)
    data class Shape(val d: List<Cmd>, val fill: Long?, val op: Double, val stroke: Long?, val w: Double)
    data class Group(val name: String, val pivot: Pt?, val turn: Int, val shapes: MutableList<Shape>)
    data class Scene(val groups: List<Group>, val stage: Int)

    // numbers that change with the stage (0 to 7), blended in between
    private val HEIGHT = doubleArrayOf(0.0, 40.0, 66.0, 112.0, 148.0, 170.0, 180.0, 192.0)
    private val WIDTH = doubleArrayOf(0.0, 4.0, 6.0, 10.0, 17.0, 24.0, 28.0, 33.0)
    private val LEAVES = doubleArrayOf(0.0, 0.0, 0.0, 80.0, 150.0, 260.0, 270.0, 300.0)
    private val CLUMP = doubleArrayOf(0.0, 0.0, 8.0, 23.0, 28.0, 32.0, 34.0, 36.0)
    private val ROOTS = doubleArrayOf(6.0, 16.0, 34.0, 46.0, 56.0, 64.0, 68.0, 74.0)
    private val HILL = doubleArrayOf(0.0, 0.0, 0.1, 0.35, 0.6, 0.85, 0.95, 1.0)

    /** How much of the growth past stage 2 the shortest story gets. */
    private const val LEAST = 0.3

    private class Palette(
        val sky: Long, val orb: Long, val orbHalo: Long, val star: Long, val far: Long, val grass: Long,
        val grassD: Long, val grassL: Long, val soil: Long, val soilD: Long, val soilL: Long, val pebble: Long,
        val root: Long, val rootD: Long, val seed: Long, val seedL: Long, val seedD: Long, val wood: Long,
        val woodD: Long, val woodL: Long, val sprout: Long, val sproutL: Long, val shade: Long,
    )

    private val LIGHT = Palette(
        sky = 0xffe9b8, orb = 0xffd66b, orbHalo = 0xffe7a3, star = 0xd9a94a, far = 0xc9ddb4, grass = 0x93bd6b,
        grassD = 0x6f9f55, grassL = 0xb5d488, soil = 0xa87750, soilD = 0x8a5d3e, soilL = 0xc59a70,
        pebble = 0xe0c9a6, root = 0xf1dfbd, rootD = 0xc9a97e, seed = 0xa8692f, seedL = 0xe1a95f, seedD = 0x70431d,
        wood = 0x8a5f3d, woodD = 0x65422a, woodL = 0xb58a60, sprout = 0x6fa847, sproutL = 0xa9d566, shade = 0x3d6f42,
    )
    private val DARK = Palette(
        sky = 0x3a4a78, orb = 0xf3efd2, orbHalo = 0x8c93c4, star = 0xdfe3ff, far = 0x23403a, grass = 0x3f7652,
        grassD = 0x2c5a41, grassL = 0x62996a, soil = 0x55392c, soilD = 0x3d2a23, soilL = 0x77533d,
        pebble = 0x8a6e57, root = 0xcfb590, rootD = 0x8f7558, seed = 0xb97a3c, seedL = 0xefb96d, seedD = 0x7a4a22,
        wood = 0x8d6547, woodD = 0x664531, woodL = 0xbb9068, sprout = 0x72b85a, sproutL = 0xb4e07a, shade = 0x1f4a3c,
    )

    // each person gets one of these families of leaf colour: back, mid, mid-light, light
    private val FOLIAGE_LIGHT = listOf(
        longArrayOf(0x3f7a43, 0x5b9a4a, 0x80b552, 0xb4d367),
        longArrayOf(0x2f7560, 0x48957a, 0x6fb394, 0xa5d5ac),
        longArrayOf(0x587b2d, 0x7c9c34, 0xa6b93f, 0xd3d566),
        longArrayOf(0x2f7a4f, 0x45a05b, 0x6fc06a, 0xaadd7f),
    )
    private val FOLIAGE_DARK = listOf(
        longArrayOf(0x2c6446, 0x43895a, 0x66ac66, 0x9ccf7a),
        longArrayOf(0x24605a, 0x38847a, 0x58a793, 0x92cdb0),
        longArrayOf(0x4b6430, 0x708c3c, 0x98ac4a, 0xc4c86a),
        longArrayOf(0x22684a, 0x349058, 0x59b56a, 0x96d884),
    )
    private val BLOSSOMS = listOf(
        longArrayOf(0xf6a9c4, 0xfbd2df, 0xe9779f), // pink
        longArrayOf(0xfdf3ec, 0xffffff, 0xf1b9a4), // white
        longArrayOf(0xf9b79a, 0xfdd9c6, 0xea8a69), // peach
        longArrayOf(0xc9b0ee, 0xe4d7f8, 0x9d7bd0), // lilac
    )

    private class Fruit(val body: Long, val light: Long, val dark: Long, val shape: String)
    private val FRUIT = listOf(
        Fruit(0xd8433b, 0xff8a6d, 0x9d2a2e, "apple"),
        Fruit(0xf0922b, 0xffc466, 0xc0641a, "round"),
        Fruit(0x8d4a9e, 0xc184d0, 0x5e2b70, "plum"),
        Fruit(0xc22a4a, 0xf36b7f, 0x861632, "cherry"),
        Fruit(0xe0b12e, 0xffe27a, 0xa8781a, "pear"),
    )

    /* The trees a person can choose. Each keeps a little of the person's own habit from the seed.
     * One that [bears] is a fruit tree: it shows a little ripe fruit once in leaf, and more for every
     * page agreed. [squat] is how tall it grows next to the others. */
    private class Kind(
        val leaf: Int, val wide: Double, val climb: Double, val girth: Double, val bloom: LongArray,
        val thick: Double, val fruit: Fruit, val light: LongArray, val dark: LongArray, val hangs: Boolean = false,
        val bears: Boolean = false, val squat: Double = 1.0,
    )
    private val KINDS = mapOf(
        "orange" to Kind( // a round, dark glossy crown
            0, 1.08, 0.02, 1.0, BLOSSOMS[1], 0.86, Fruit(0xf28c1b, 0xffc25c, 0xb85c0c, "round"),
            longArrayOf(0x2c5c2e, 0x3b7a37, 0x549744, 0x7db65a), longArrayOf(0x21492c, 0x2f6338, 0x468049, 0x6ea262),
            bears = true,
        ),
        "avocado" to Kind( // tall, with big light leaves and dark fruit
            4, 0.96, 0.14, 1.05, longArrayOf(0xe9ee9a, 0xf6f8c8, 0xc3cc5a), 0.82,
            Fruit(0x34461f, 0x86a04c, 0x1b260f, "avocado"),
            longArrayOf(0x5d8f3e, 0x7aac49, 0x9cc658, 0xc2dd78), longArrayOf(0x47703a, 0x5f8d45, 0x7fa955, 0xa6c573),
            bears = true,
        ),
        "coffee" to Kind( // a low, bushy shrub with clusters of red coffee cherries
            0, 1.18, 0.06, 0.8, BLOSSOMS[1], 0.84, Fruit(0xc62f2a, 0xff7d68, 0x7d1a1c, "beans"),
            longArrayOf(0x1f4d33, 0x2b6a3f, 0x3f8a4c, 0x66a85d), longArrayOf(0x193f2d, 0x245839, 0x377447, 0x5c9459),
            bears = true, squat = 0.76,
        ),
        "oak" to Kind( // broad and sturdy: lobed leaves, acorns
            5, 1.08, -0.12, 1.65, BLOSSOMS[1], 0.98, Fruit(0xb9833f, 0xe4b877, 0x6f4a22, "acorn"),
            longArrayOf(0x2f5e33, 0x44793a, 0x66963f, 0x93b653), longArrayOf(0x23503a, 0x356d43, 0x52914f, 0x83b566),
        ),
        "willow" to Kind( // long hanging strands of narrow leaves, catkins
            2, 1.04, 0.16, 1.05, longArrayOf(0xf2df6b, 0xfbf0b0, 0xcfae38), 0.62,
            Fruit(0xd9cf5a, 0xf7f0a8, 0x9a8f2e, "catkin"),
            longArrayOf(0x6c8a3c, 0x8cab47, 0xb0c95e, 0xd6e48c), longArrayOf(0x4a6436, 0x678841, 0x8aa957, 0xb5cc7c),
            hangs = true,
        ),
        "maple" to Kind( // pointed leaves in autumn colours, winged seeds
            6, 1.06, 0.04, 1.05, BLOSSOMS[1], 0.92, Fruit(0xc08a4a, 0xecc68a, 0x7f5427, "key"),
            longArrayOf(0x9d3522, 0xc75224, 0xe47f2a, 0xf4ae44), longArrayOf(0x7c2c20, 0xa54424, 0xcb6a2b, 0xe59743),
        ),
        "blossom" to Kind( // a pink flowering cherry
            1, 1.14, -0.03, 0.9, BLOSSOMS[1], 0.86, Fruit(0xc22a4a, 0xf36b7f, 0x861632, "cherry"),
            longArrayOf(0xc4668a, 0xe288a7, 0xf4b0c8, 0xfcd9e4), longArrayOf(0x8d4766, 0xb16389, 0xd587a8, 0xeeb2c8),
            bears = true,
        ),
    )

    private class Rand(seed: Int) {
        private var a = if (seed == 0) 1 else seed
        fun next(): Double {
            a += 0x6d2b79f5
            var t = a
            t = (t xor (t ushr 15)) * (t or 1)
            t = t xor (t + (t xor (t ushr 7)) * (t or 61))
            return (t xor (t ushr 14)).toUInt().toDouble() / 4294967296.0
        }
    }

    private fun clamp(v: Double, lo: Double, hi: Double) = max(lo, min(hi, v))
    fun smooth(v: Double): Double {
        val t = clamp(v, 0.0, 1.0)
        return t * t * (3 - 2 * t)
    }

    private fun lerp(a: Double, b: Double, t: Double) = a + (b - a) * t
    private fun at(table: DoubleArray, g: Double): Double {
        val i = floor(clamp(g, 0.0, 7.0)).toInt()
        return if (i >= 7) table[7] else lerp(table[i], table[i + 1], g - i)
    }

    /** How high the trunk stands at growth [g]. */
    fun height(g: Double, fullness: Double = 1.0): Double = grown(HEIGHT, g, share(fullness))

    private fun share(fullness: Double) =
        LEAST + (1 - LEAST) * (if (fullness.isFinite()) clamp(fullness, 0.0, 1.0) else 1.0)

    /* A table's number at growth [g], with everything past stage 2 cut down to [k] of itself. */
    private fun grown(table: DoubleArray, g: Double, k: Double) =
        if (g <= 2) at(table, g) else table[2] + (at(table, g) - table[2]) * k

    /** Degrees a crown group leans at [time] seconds. */
    fun sway(turn: Int, time: Double): Float {
        val reach = 0.55 + (turn % 3) * 0.2
        val period = 6 + (turn % 4) * 0.9
        return (reach * sin(2 * PI * (time + turn * 1.3) / period)).toFloat()
    }

    /** "Nana's story tree: a sapling". */
    fun label(tree: StoryDesk.Tree, who: String = ""): String {
        val stage = tree.name.ifBlank { "A seed" }
        val name = who.trim()
        val lead = if (name.isEmpty()) "Story tree: " else "$name's story tree: "
        return lead + stage.replaceFirstChar { it.lowercase() }
    }

    /* A cubic curve as four points. */
    private fun bez(c: List<Pt>, t: Double): Pt {
        val u = 1 - t
        val a = u * u * u
        val b = 3 * u * u * t
        val d = 3 * u * t * t
        val e = t * t * t
        return Pt(
            a * c[0].x + b * c[1].x + d * c[2].x + e * c[3].x,
            a * c[0].y + b * c[1].y + d * c[2].y + e * c[3].y,
        )
    }

    private fun normal(c: List<Pt>, t: Double): Pt {
        val p = bez(c, max(0.0, t - 0.01))
        val q = bez(c, min(1.0, t + 0.01))
        val dx = q.x - p.x
        val dy = q.y - p.y
        val l = hypot(dx, dy).let { if (it == 0.0) 1.0 else it }
        return Pt(-dy / l, dx / l)
    }

    private fun m(x: Double, y: Double) = Cmd('M', listOf(x, y))
    private fun m(p: Pt) = m(p.x, p.y)
    private fun q(a: Double, b: Double, x: Double, y: Double) = Cmd('Q', listOf(a, b, x, y))
    private fun c(a: Double, b: Double, d: Double, e: Double, x: Double, y: Double) = Cmd('C', listOf(a, b, d, e, x, y))
    private val Z = Cmd('Z', emptyList())

    /* A smooth path through points (Catmull-Rom as cubics). */
    private fun through(pts: List<Pt>): MutableList<Cmd> {
        val n = pts.size
        fun get(i: Int) = pts[i.coerceIn(0, n - 1)]
        val cmds = mutableListOf(m(pts[0]))
        for (i in 0 until n - 1) {
            val a = get(i - 1)
            val b = get(i)
            val cc = get(i + 1)
            val d = get(i + 2)
            cmds += c(
                b.x + (cc.x - a.x) / 6, b.y + (cc.y - a.y) / 6,
                cc.x - (d.x - b.x) / 6, cc.y - (d.y - b.y) / 6, cc.x, cc.y,
            )
        }
        return cmds
    }

    /* A tapering limb along curve [cv]: width w0 at the start, w1 at the tip, round at the tip. */
    private fun limb(cv: List<Pt>, w0: Double, w1: Double, flare: Double, steps: Int): List<Cmd> {
        val left = ArrayList<Pt>()
        val right = ArrayList<Pt>()
        for (i in 0..steps) {
            val t = i.toDouble() / steps
            val p = bez(cv, t)
            val nm = normal(cv, t)
            val w = lerp(w0, w1, t.pow(0.75)) / 2 + flare * (1 - t).pow(7)
            left += Pt(p.x + nm.x * w, p.y + nm.y * w)
            right += Pt(p.x - nm.x * w, p.y - nm.y * w)
        }
        val cmds = through(left)
        val tip = bez(cv, 1.0)
        val before = bez(cv, 0.96)
        val l = hypot(tip.x - before.x, tip.y - before.y).let { if (it == 0.0) 1.0 else it }
        val fx = tip.x + ((tip.x - before.x) / l) * w1
        val fy = tip.y + ((tip.y - before.y) / l) * w1
        val end = right.last()
        cmds += q(fx, fy, end.x, end.y)
        right.reverse()
        cmds += through(right).drop(1)
        cmds += Z
        return cmds
    }

    /* One leaf from its stalk (x, y) pointing along [a]. Seven shapes. */
    private fun leaf(x: Double, y: Double, a: Double, len: Double, kind: Int): List<Cmd> {
        val wide = doubleArrayOf(0.62, 0.86, 0.36, 0.72, 0.56, 0.68, 1.0)[kind]
        val ux = cos(a)
        val uy = sin(a)
        fun p(u: Double, v: Double) = Pt(x + ux * u * len - uy * v * len, y + uy * u * len + ux * v * len)
        val h = wide / 2
        if (kind == 5) { // oak, three lobes a side
            fun lobe(a1: Pt, b1: Pt) = q(a1.x, a1.y, b1.x, b1.y)
            return listOf(
                m(x, y),
                lobe(p(0.08, h * 1.4), p(0.3, h * 0.55)),
                lobe(p(0.42, h * 2.1), p(0.62, h * 0.8)),
                lobe(p(1.02, h * 1.9), p(1.04, 0.0)),
                lobe(p(1.02, -h * 1.9), p(0.62, -h * 0.8)),
                lobe(p(0.42, -h * 2.1), p(0.3, -h * 0.55)),
                lobe(p(0.08, -h * 1.4), Pt(x, y)),
                Z,
            )
        }
        if (kind == 6) { // maple, five points
            val half = listOf(0.3 to 0.55, 0.4 to 0.22, 0.7 to 0.48, 0.68 to 0.17, 1.08 to 0.0)
            val all = half + half.take(4).reversed().map { it.first to -it.second }
            val points = all.map { p(it.first, it.second * h * 2) }
            return listOf(m(x, y)) + points.map { Cmd('L', listOf(it.x, it.y)) } + Z
        }
        var tip = p(1.0, 0.0)
        val left: Pair<Pt, Pt>
        val right: Pair<Pt, Pt>
        when (kind) {
            1 -> { // round
                left = p(0.05, h * 1.25) to p(0.85, h * 1.2)
                right = p(0.85, -h * 1.2) to p(0.05, -h * 1.25)
            }
            2 -> { // willow, a little curled
                tip = p(1.15, 0.14)
                left = p(0.25, h * 1.3) to p(0.7, h * 1.3)
                right = p(0.75, -h * 0.5) to p(0.25, -h)
            }
            3 -> { // heart
                left = p(-0.2, h * 1.7) to p(0.6, h * 1.25)
                right = p(0.6, -h * 1.25) to p(-0.2, -h * 1.7)
            }
            4 -> { // teardrop, heavy at the far end
                left = p(0.35, h * 0.55) to p(0.85, h * 1.9)
                right = p(0.85, -h * 1.9) to p(0.35, -h * 0.55)
            }
            else -> { // almond
                left = p(0.2, h * 1.35) to p(0.7, h * 1.05)
                right = p(0.7, -h * 1.05) to p(0.2, -h * 1.35)
            }
        }
        return listOf(
            m(x, y),
            c(left.first.x, left.first.y, left.second.x, left.second.y, tip.x, tip.y),
            c(right.first.x, right.first.y, right.second.x, right.second.y, x, y),
            Z,
        )
    }

    /* A soft mass of foliage with a scalloped, leafy edge. */
    private fun blob(x: Double, y: Double, r: Double, wobble: DoubleArray, turn: Double): List<Cmd> {
        val n = wobble.size
        fun p(i: Double, k: Double): Pt {
            val a = turn + (i / n) * PI * 2
            return Pt(x + cos(a) * r * k, y + sin(a) * r * k * 0.84)
        }
        val cmds = mutableListOf(m(p(0.0, wobble[0])))
        for (i in 0 until n) {
            val mid = p(i + 0.5, (wobble[i] + wobble[(i + 1) % n]) * 0.5 * 1.24)
            val end = p(i + 1.0, wobble[(i + 1) % n])
            cmds += q(mid.x, mid.y, end.x, end.y)
        }
        cmds += Z
        return cmds
    }

    private class Clump(var x: Double, var y: Double, val r: Double, val g: Int, val s: Double)
    private class Limb(
        val c: List<Pt>, val w: Double, val side: Int, val len: Double, val s: Double, val extra: DoubleArray,
        val i: Int,
    )
    private class Leaf(
        val g: Int, val tone: Int, val x: Double, val y: Double, val a: Double, val size: Double, val kind: Int,
        val vein: Boolean,
    )
    private class Flower(val g: Int, val x: Double, val y: Double, val s: Double, val turn: Double, val tone: Int)
    private class Hung(val g: Int, val x: Double, val y: Double)

    /** Everything to paint at growth [growth] (0 to 7, fractions while growing). */
    fun build(tree: StoryDesk.Tree, growth: Double, small: Boolean = false, dark: Boolean = false): Scene {
        val pal = if (dark) DARK else LIGHT
        val g = clamp(if (growth.isFinite()) growth else 0.0, 0.0, 7.0)
        val seed = tree.seed.toInt().let { if (it == 0) 1 else it }
        fun stream(salt: Int) = Rand(seed xor (salt * 0x9E3779B1.toInt()))
        val look = stream(1)
        var greens = (if (dark) FOLIAGE_DARK else FOLIAGE_LIGHT)[(look.next() * 4).toInt()]
        var bloom = BLOSSOMS[(look.next() * 4).toInt()]
        var fruit = FRUIT[(look.next() * 5).toInt()]
        var mainLeaf = (look.next() * 5).toInt()
        val lean = (look.next() - 0.5) * 30
        val sway = if (look.next() < 0.5) -1 else 1
        // the tree's habit: how wide it spreads, how steeply its limbs climb, how much its trunk turns
        var wideK = 0.8 + look.next() * 0.42
        var climb = (look.next() - 0.4) * 0.46
        val crook = if (look.next() < 0.5) -1 else 1
        // a chosen tree takes its own shape and colours; "atlas" keeps what the seed gave
        val chosen = KINDS[tree.kind]
        if (chosen != null) {
            greens = if (dark) chosen.dark else chosen.light
            bloom = chosen.bloom
            fruit = chosen.fruit
            mainLeaf = chosen.leaf
            wideK = chosen.wide + (wideK - 1.01) * 0.3
            climb = chosen.climb + (climb - 0.046) * 0.3
        }

        val groups = ArrayList<Group>()
        var shapes: MutableList<Shape> = ArrayList()
        fun group(name: String, pivot: Pt? = null, turn: Int = -1) {
            shapes = ArrayList()
            groups += Group(name, pivot, turn, shapes)
        }
        fun fill(cmds: List<Cmd>, color: Long, op: Double = 1.0) {
            shapes.add(Shape(cmds, color, op, null, 0.0))
        }
        fun line(cmds: List<Cmd>, color: Long, width: Double, op: Double = 1.0) {
            shapes.add(Shape(cmds, null, op, color, width))
        }
        fun oval(cx: Double, cy: Double, rx: Double, ry: Double, color: Long, op: Double, turn: Double = 0.0) {
            if (rx <= 0.05 || op <= 0.005) return
            val k = 0.5523
            val co = cos(turn)
            val si = sin(turn)
            val pt = listOf(
                rx to 0.0, rx to ry * k, rx * k to ry, 0.0 to ry, -rx * k to ry, -rx to ry * k, -rx to 0.0,
                -rx to -ry * k, -rx * k to -ry, 0.0 to -ry, rx * k to -ry, rx to -ry * k,
            ).map { (x, y) -> Pt(cx + x * co - y * si, cy + x * si + y * co) }
            val cmds = mutableListOf(m(pt[0]))
            for (i in 0 until 4) {
                val a = pt[i * 3 + 1]
                val b = pt[i * 3 + 2]
                val e = pt[(i * 3 + 3) % 12]
                cmds += c(a.x, a.y, b.x, b.y, e.x, e.y)
            }
            cmds += Z
            fill(cmds, color, op)
        }

        // sky: a soft glow, and a sun or a moon
        group("sky")
        val skyR = lerp(92.0, 164.0, smooth(g / 7))
        val skyY = lerp(262.0, 160.0, smooth(g / 6))
        for (k in doubleArrayOf(1.0, 0.88, 0.76, 0.64, 0.52, 0.4)) {
            oval(MID, skyY, skyR * k, min(skyR * k * 0.96, 156 * k), pal.sky, if (dark) 0.07 else 0.11)
        }
        val orbX = if (sway > 0) 56.0 else 344.0
        oval(orbX, 58.0, 24.0, 24.0, pal.orbHalo, 0.28)
        if (dark) {
            fill(
                listOf(
                    m(orbX - 2, 45.0), c(orbX + 17, 45.0, orbX + 17, 72.0, orbX - 2, 72.0),
                    c(orbX + 7, 65.0, orbX + 7, 52.0, orbX - 2, 45.0), Z,
                ),
                pal.orb, 0.95,
            )
        } else {
            oval(orbX, 58.0, 13.0, 13.0, pal.orb, 0.95)
        }
        val stars = stream(2)
        for (i in 0 until if (small) 0 else 12) {
            val x = 30 + stars.next() * 340
            val y = 24 + stars.next() * 130
            val r = 0.8 + stars.next() * 1.2
            if (dark && abs(x - orbX) > 28) {
                fill(
                    listOf(
                        m(x, y - r * 2), q(x, y, x + r * 2, y), q(x, y, x, y + r * 2), q(x, y, x - r * 2, y),
                        q(x, y, x, y - r * 2), Z,
                    ),
                    pal.star, 0.55,
                )
            }
        }

        // ground: far hill, soil cut away, grass on top
        group("ground")
        val hill = at(HILL, g)
        fill(
            listOf(
                m(30.0, GROUND + 4), c(70.0, GROUND - 34 - hill * 6, 120.0, GROUND - 30, 164.0, GROUND - 10),
                c(222.0, GROUND - 40 - hill * 8, 320.0, GROUND - 36, 372.0, GROUND + 4), Z,
            ),
            pal.far, 0.75,
        )
        val top = listOf(
            m(22.0, GROUND + 8), c(70.0, GROUND - 8, 140.0, GROUND - 6, MID, GROUND - 7),
            c(262.0, GROUND - 6, 330.0, GROUND - 6, 378.0, GROUND + 8),
        )
        fill(
            top + listOf(
                c(384.0, 356.0, 344.0, 388.0, 276.0, 390.0), c(228.0, 396.0, 150.0, 394.0, 106.0, 389.0),
                c(46.0, 384.0, 16.0, 352.0, 22.0, GROUND + 8), Z,
            ),
            pal.soil,
        )
        fill(
            listOf(
                m(30.0, 352.0), c(92.0, 340.0, 150.0, 364.0, 214.0, 356.0),
                c(280.0, 348.0, 330.0, 364.0, 372.0, 346.0), c(364.0, 374.0, 334.0, 388.0, 276.0, 390.0),
                c(228.0, 396.0, 150.0, 394.0, 106.0, 389.0), c(68.0, 386.0, 40.0, 374.0, 30.0, 352.0), Z,
            ),
            pal.soilD, 0.8,
        )
        val bits = stream(3)
        for (i in 0 until if (small) 5 else 26) {
            val x = 46 + bits.next() * 308
            val y = 332 + bits.next() * 50
            val r = 1 + bits.next() * 3
            val stone = i % 3 == 0
            oval(x, y, r * 1.35, r, if (stone) pal.pebble else pal.soilL, if (stone) 0.55 else 0.8, bits.next() - 0.5)
        }

        // roots: one for each thing known, more spread as it grows
        group("roots")
        val rr = stream(4)
        val known = tree.roots.coerceIn(0, 40)
        val nRoots = (3 + (known + 1) / 2).coerceIn(3, 9)
        val part = share(tree.fullness)
        val reach = grown(ROOTS, g, part)
        val baseW = grown(WIDTH, g, part) * (if (chosen != null) lerp(1.0, chosen.girth, smooth((g - 2) / 2)) else 1.0)
        val start = lerp(345.0, GROUND - 3, smooth(g))
        for (i in 0 until nRoots) {
            val side = if (i % 2 == 0) -1 else 1
            val spread = ((i / 2) + 0.35 + rr.next() * 0.5) / ((nRoots + 1) / 2)
            val wig = rr.next() - 0.5
            val deep = rr.next()
            val born = if (i < 3) (if (i == 0) 0.0 else 0.5) else 0.8 + (i - 3) * 0.35
            val s = smooth((g - born + 0.5) / 1.2)
            if (s <= 0) continue
            val len = reach * (0.75 + deep * 0.5) * s
            val ex = MID + side * len * (0.25 + spread * 1.45)
            val ey = min(384.0, start + len * (0.95 - spread * 0.62) + 6)
            val x0 = MID + side * baseW * 0.22 * spread
            val cv = listOf(
                Pt(x0, start), Pt(x0 + side * len * 0.45 * spread, start + 8 + wig * 8),
                Pt(lerp(x0, ex, 0.65) + wig * 24, lerp(start, ey, 0.55) + 10), Pt(ex, ey),
            )
            val w = clamp(baseW * 0.3, 1.2, 8.0) * (1 - spread * 0.35)
            fill(limb(cv, w, 0.6, 0.0, if (small) 6 else 10), pal.root, 0.92)
            if (!small && g > 1.4) {
                for (k in 0 until 2) {
                    val p = bez(cv, 0.45 + k * 0.25)
                    val dir = if (k == 0) side else -side
                    val l = len * 0.24
                    line(
                        listOf(m(p), q(p.x + dir * l * 0.7, p.y + l * 0.2, p.x + dir * l, min(386.0, p.y + l * 0.8))),
                        pal.rootD, 1.1, 0.85,
                    )
                }
            }
        }

        // the grass lies over the top of the roots
        group("turf")
        fill(
            top + listOf(
                c(352.0, GROUND + 22, 292.0, GROUND + 6, 246.0, GROUND + 10),
                c(206.0, GROUND + 14, 170.0, GROUND + 6, 130.0, GROUND + 11),
                c(90.0, GROUND + 16, 50.0, GROUND + 8, 22.0, GROUND + 8), Z,
            ),
            pal.grass,
        )
        line(top, pal.grassL, 2.4, 0.9)
        val gr = stream(5)
        for (i in 0 until if (small) 6 else 24) {
            val x = 34 + gr.next() * 332
            val h = 4 + gr.next() * 8
            val tilt = (gr.next() - 0.5) * 7
            val dy = gr.next() * 7
            val k = abs(x - MID) / 178
            val y = GROUND - 5 + k * k * 12 + dy
            if (g < 1 && abs(x - MID) < 26) continue
            fill(
                listOf(
                    m(x - 3.2, y + 1), q(x - 2, y - h * 0.5, x - 3 + tilt * 0.5, y - h * 0.8),
                    q(x - 0.5, y - h * 0.5, x + tilt, y - h), q(x + 1, y - h * 0.4, x + 3.4, y + 1), Z,
                ),
                if (i % 3 == 0) pal.grassL else pal.grassD, 0.95,
            )
        }
        for (i in 0 until if (small) 0 else 7) {
            val x = 46 + gr.next() * 308
            val y = GROUND + 1 + gr.next() * 7
            val born = 1 + gr.next() * 5
            val s = smooth(g - born)
            if (abs(x - MID) < 34 || s <= 0) continue
            for (k in 0 until 5) {
                val a = (k / 5.0) * PI * 2 + i
                oval(x + cos(a) * 2.3 * s, y + sin(a) * 1.8 * s, 1.9 * s, 1.5 * s, bloom[i % 2], 0.95)
            }
            oval(x, y, 1.3 * s, 1.1 * s, 0xf6c94a, 1.0)
        }

        // the seed: whole at first, then an empty husk that fades away
        group("seed")
        val husk = 1 - smooth((g - 1.6) / 1.2)
        if (husk > 0) {
            val sy = 345.0
            val turn = -0.5 * sway
            val k = lerp(1.25, 0.8, smooth(g))
            oval(MID, sy + 2, 30.0, 24.0, pal.soilD, 0.6 * husk)
            oval(MID, sy, 22.0, 20.0, pal.seedL, 0.16 * husk)
            oval(MID, sy, 13.5 * k, 18 * k * 0.86, pal.seedD, husk, turn)
            oval(MID - 0.8, sy - 1, 11.8 * k, 14 * k, pal.seed, husk, turn)
            oval(MID - 4.5 * k, sy - 5 * k, 3.4 * k, 6.5 * k, pal.seedL, 0.9 * husk, turn + 0.25)
            line(
                listOf(m(MID + 2 * sway, sy - 15 * k), q(MID + 8 * sway, sy - 2, MID + 3 * sway, sy + 13 * k)),
                pal.seedD, 1.3, 0.8 * husk,
            )
            if (g < 1) {
                line(
                    listOf(m(MID, sy - 14 * k), q(MID - 7 * sway, sy - 24, MID - 1, sy - 29 - g * 6)),
                    pal.sproutL, 4.2,
                )
                oval(MID - 1, sy - 30 - g * 6, 3.4, 4.2, pal.sproutL, 1.0)
                fill(
                    listOf(
                        m(162.0, GROUND - 3), c(176.0, GROUND - 6, 180.0, GROUND - 17, MID, GROUND - 17),
                        c(221.0, GROUND - 17, 225.0, GROUND - 6, 240.0, GROUND - 3),
                        q(MID, GROUND + 4, 162.0, GROUND - 3), Z,
                    ),
                    pal.soil, 1 - g,
                )
                fill(
                    listOf(
                        m(178.0, GROUND - 9), q(186.0, GROUND - 16, 198.0, GROUND - 15),
                        q(188.0, GROUND - 11, 178.0, GROUND - 9), Z,
                    ),
                    pal.soilL, 1 - g,
                )
                for ((x, n) in listOf(170.0 to 0, 232.0 to 1, 216.0 to 2)) {
                    oval(x, GROUND - 4, 3.6 - n * 0.6, 2.6, pal.soilD, 1 - g)
                }
            }
        }

        // the trunk
        group("wood")
        val tall = grown(HEIGHT, g, part) * lerp(1.0, chosen?.squat ?: 1.0, smooth((g - 2) / 2))
        val wide = baseW
        val green = 1 - smooth((g - 2) / 1.1) // a soft stem turns to bark
        val tw = stream(6)
        val bend1 = crook * (14 + tw.next() * 24)
        val bend2 = -crook * (8 + tw.next() * 26)
        val kk = smooth(g / 5)
        val trunk = listOf(
            Pt(MID, GROUND + 1),
            Pt(MID + bend1 * kk - lean * 0.2 * kk, GROUND - tall * 0.36),
            Pt(MID + bend2 * kk + lean * 0.6 * kk, GROUND - tall * 0.68),
            Pt(MID + lean * kk, GROUND - tall),
        )
        if (g > 0.3) {
            val young = smooth((g - 0.3) / 0.7)
            val cv = if (g >= 1) trunk else listOf(
                trunk[0], bez(trunk, young * 0.33), bez(trunk, young * 0.66), bez(trunk, young),
            )
            val tip = max(2.2, wide * 0.16)
            val flare = wide * 0.36 * smooth((g - 2.5) / 2)
            if (green < 1) {
                fill(limb(cv, wide, tip, flare, if (small) 10 else 18), pal.wood)
                // shade down one side, light down the other
                fun shift(dx: Double) = cv.mapIndexed { i, p -> Pt(p.x + dx * (1 - i * 0.22), p.y) }
                val steps = if (small) 8 else 14
                fill(limb(shift(wide * 0.2 * sway), wide * 0.42, tip * 0.2, flare * 0.55, steps), pal.woodD, 0.75)
                fill(limb(shift(-wide * 0.24 * sway), wide * 0.16, 0.3, 0.0, steps), pal.woodL, 0.8)
            }
            if (green > 0) fill(limb(cv, wide, tip, 0.0, if (small) 8 else 14), pal.sprout, green)
            if (!small && g > 3.4) {
                val bark = stream(7)
                val op = smooth(g - 3.4) * 0.7
                for (i in 0 until 9) {
                    val t = 0.06 + bark.next() * 0.5
                    val off = (bark.next() - 0.5) * 0.55
                    val p = bez(trunk, t)
                    val e = bez(trunk, t + 0.07 + bark.next() * 0.07)
                    val nm = normal(trunk, t)
                    val d = off * lerp(wide, wide * 0.3, t)
                    line(
                        listOf(
                            m(p.x + nm.x * d, p.y + nm.y * d),
                            q((p.x + e.x) / 2 + nm.x * d * 1.35, (p.y + e.y) / 2, e.x + nm.x * d, e.y + nm.y * d),
                        ),
                        pal.woodD, 1.2, op,
                    )
                }
            }
        }

        // grass in front of the foot of the trunk, so it stands in the ground and not on it
        if (g > 1.5) {
            val foot = wide / 2 + wide * 0.36 * smooth((g - 2.5) / 2)
            val s = smooth(g - 1.5)
            doubleArrayOf(-1.15, -0.55, 0.2, 0.7, 1.2).forEachIndexed { i, o ->
                val x = MID + o * foot
                val y = GROUND + 1.5 + (i % 2) * 2
                val h = (6 + (i % 3) * 3) * s
                fill(
                    listOf(
                        m(x - 5, y + 1), q(x - 3, y - h * 0.5, x - 5, y - h * 0.8), q(x - 1, y - h * 0.5, x + 1, y - h),
                        q(x + 1.5, y - h * 0.4, x + 5, y - h * 0.7), q(x + 3, y - h * 0.3, x + 5, y + 1),
                        q(x, y + 3, x - 5, y + 1), Z,
                    ),
                    if (i % 2 == 1) pal.grass else pal.grassD,
                )
            }
        }

        // the limbs: one main branch for each recording
        val br = stream(8)
        val recs = tree.branches.coerceIn(0, 9)
        val nMain = if (recs == 0) 2 else recs // two small ones before the first recording
        val clumps = ArrayList<Clump>()
        val limbs = ArrayList<Limb>()
        val first = if (br.next() < 0.5) -1 else 1
        for (i in 0 until nMain) {
            val f = if (nMain == 1) 0.5 else i.toDouble() / (nMain - 1)
            val side = if (i % 2 == 0) first else -first
            val t = 0.4 + 0.46 * f + (br.next() - 0.5) * 0.06
            val rise = lerp(0.3, 0.96, f) + climb + (br.next() - 0.5) * 0.28 // radians above flat
            val lenK = lerp(0.62, 0.42, f) + br.next() * 0.12
            val bow = 0.3 + br.next() * 0.5
            val extra = doubleArrayOf(br.next(), br.next(), br.next())
            val born = 1.9 + (i.toDouble() / nMain) * 1.5
            val s = smooth((g - born) / 1.5)
            val root = bez(trunk, t)
            val len = tall * lenK * (if (recs == 0) 0.7 else 1.0) * s
            val ex = root.x + side * cos(rise) * len * 1.18 * wideK
            val ey = root.y - sin(rise) * len
            val cv = listOf(
                root,
                Pt(root.x + side * len * 0.34 * wideK, root.y - len * 0.08 * bow),
                Pt(lerp(root.x, ex, 0.72) + side * len * 0.06, lerp(root.y, ey, 0.5) + len * 0.08 * (extra[0] - 0.5)),
                Pt(ex, ey),
            )
            if (s > 0) {
                val w = max(1.4, wide * lerp(0.52, 0.36, f) * (0.35 + 0.65 * s))
                limbs += Limb(cv, w, side, len, s, extra, i)
                clumps += Clump(ex, ey, 1.0, i, s)
                val mid = bez(cv, 0.62)
                clumps += Clump(mid.x + side * 3, mid.y - len * 0.2, 0.82, i, s)
            }
        }
        for (l in limbs) {
            fill(limb(l.c, l.w, 1.2, 0.0, if (small) 6 else 10), pal.wood)
            if (!small && l.w > 4) {
                val above = l.c.mapIndexed { j, p -> Pt(p.x, p.y - l.w * 0.2 * (1 - j * 0.25)) }
                fill(limb(above, l.w * 0.2, 0.2, 0.0, 8), pal.woodL, 0.65)
            }
            // two twigs off each limb
            for (j in 0 until 2) {
                val p = bez(l.c, if (j == 0) 0.42 else 0.68)
                val up = if (j == 0) 1.0 else -0.35
                val tl = l.len * (0.28 + l.extra[j + 1] * 0.16)
                val e = Pt(
                    p.x + l.side * tl * (if (j == 0) 0.25 else 0.85),
                    p.y - tl * (if (up > 0) 0.95 else -0.12),
                )
                val cv = listOf(
                    p, Pt(p.x + l.side * tl * 0.2, p.y - tl * 0.3 * up),
                    Pt(lerp(p.x, e.x, 0.7), lerp(p.y, e.y, 0.75)), e,
                )
                fill(limb(cv, max(1.1, l.w * 0.42), 0.7, 0.0, if (small) 4 else 7), pal.wood)
                if (l.len > 24) clumps += Clump(e.x, e.y, 0.7, l.i, l.s)
            }
        }
        // the crown over the top of the trunk
        if (g > 1.9) {
            val s = smooth((g - 1.9) / 1.4)
            val tip = bez(trunk, 1.0)
            val spread = tall * 0.2 * wideK
            clumps += Clump(tip.x, tip.y - 2, 1.08, nMain, s)
            val round = listOf(
                Triple(-1.0, 0.62, 0.9), Triple(1.0, 0.55, 0.9), Triple(-0.45, -0.18, 0.82), Triple(0.5, -0.12, 0.8),
            )
            round.forEachIndexed { j, o ->
                val born = smooth((g - 3.2 - j * 0.2) / 1.3)
                if (born > 0) {
                    val x = tip.x + o.first * spread * born
                    val y = tip.y + o.second * spread
                    line(listOf(m(bez(trunk, 0.86)), q(tip.x, y + 8, x, y)), pal.wood, 2.2, born)
                    clumps += Clump(x, y, o.third, nMain, born)
                }
            }
        }

        // however wide the habit, the crown stays inside the picture
        for (cl in clumps) {
            cl.x = clamp(cl.x, 60.0, 340.0)
            cl.y = max(cl.y, 56.0)
        }

        // the youngest leaves, on the stem of a seedling and a sprout
        val baby = 1 - smooth((g - 3.1) / 0.8)
        if (g > 0.35 && baby > 0) {
            group("baby", Pt(MID, GROUND), 0)
            val grow = smooth((g - 0.35) / 0.65)
            val tip = bez(trunk, if (g >= 1) 1.0 else smooth((g - 0.3) / 0.7))
            val size = lerp(25.0, 29.0, smooth(g - 1)) * grow * lerp(0.6, 1.0, baby)
            fun pair(x: Double, y: Double, len: Double, a: Double, kind: Int, color: Long, light: Long) {
                for (side in intArrayOf(-1, 1)) {
                    val ang = if (side < 0) PI + a else -a
                    fill(leaf(x, y, ang, len, kind), color, baby)
                    line(
                        listOf(
                            m(x, y),
                            q(
                                x + cos(ang) * len * 0.45, y + sin(ang) * len * 0.45 - 1,
                                x + cos(ang) * len * 0.8, y + sin(ang) * len * 0.8,
                            ),
                        ),
                        light, 1.1, baby * 0.9,
                    )
                }
            }
            pair(tip.x, tip.y + 1, size, 0.42, 1, pal.sprout, pal.sproutL)
            val two = smooth((g - 1.25) / 0.75)
            if (two > 0) {
                val mid = bez(trunk, 0.58)
                pair(mid.x, mid.y, 24 * two, 0.2, mainLeaf, greens[2], greens[3])
                fill(leaf(tip.x, tip.y, -1.75, 17 * two, mainLeaf), pal.sproutL, baby)
                fill(leaf(tip.x, tip.y, -1.2, 13 * two, mainLeaf), pal.sprout, baby)
            }
        }

        // the canopy: soft masses behind, then every leaf, blossom and fruit
        val radius = grown(CLUMP, g, part)
        val written = tree.leaves.coerceIn(0, 400)
        val total = floor((at(LEAVES, g) + written * 0.3 * smooth((g - 2.5) / 2.5)) * part *
            (if (chosen == null) 1.0 else chosen.thick * (if (small) 0.85 else 1.0)) + 0.5)
        val owners = nMain + 1
        val thin = if (small) 0.34 else 1.0
        val nLeaf = floor(total * thin + 0.5).toInt()
        val soft = smooth((g - 2.6) / 1.8)
        val spots = stream(9)
        val wob = ArrayList<DoubleArray>()
        val turns = DoubleArray(48)
        for (i in 0 until 48) {
            wob += DoubleArray(10) { 0.86 + spots.next() * 0.28 }
            turns[i] = spots.next() * PI * 2
        }
        // the back of the crown, behind everything that sways
        group("back")
        if (soft > 0) {
            clumps.forEachIndexed { i, cl ->
                fill(
                    blob(cl.x, cl.y + radius * 0.2, radius * cl.r * 0.98 * cl.s, wob[i % 48], turns[i % 48]),
                    pal.shade, 0.26 * soft,
                )
            }
        }
        val lf = stream(10)
        val made = ArrayList<Leaf>()
        for (i in 0 until nLeaf) {
            val u = lf.next()
            val v = lf.next()
            val w = lf.next()
            val z = lf.next()
            val qq = lf.next()
            if (clumps.isEmpty()) continue
            val cl = clumps[i % clumps.size]
            val a = u * PI * 2
            val d = sqrt(v) * radius * cl.r * 1.08 * cl.s
            val x = cl.x + cos(a) * d
            val y = cl.y + sin(a) * d * 0.84
            val out = atan2(y - cl.y + 6, x - cl.x) + (w - 0.5) * 1.5
            val by = if (radius == 0.0) 1.0 else radius
            val high = (y - cl.y) / by + (x - cl.x) * sway * 0.35 / by
            var tone = if (high < -0.45) 3 else if (high < 0) 2 else if (high < 0.55) 1 else 0
            if (z > 0.86) tone = min(3, tone + 1) else if (z < 0.14) tone = max(0, tone - 1)
            val kind = if (chosen != null || qq < 0.72) mainLeaf else (mainLeaf + 1 + floor(qq * 50).toInt() % 2) % 5
            val leafBase = (7.5 + w * 5) * (if (small) 1.75 else 1.0) * (if (kind >= 5) 1.25 else 1.0)
            val size = leafBase * lerp(0.75, 1.0, smooth((g - 3) / 2)) *
                smooth((total * thin - i) / 14 + 0.35) * clamp(cl.s * 1.6, 0.0, 1.0)
            made += Leaf(cl.g, tone, x, y, out, size, kind, !small && i % 6 == 0 && tone > 1)
        }

        val nBloom = tree.blossoms.coerceIn(0, 24)
        val bloomS = smooth(g - 4.4)
        // in blossom the whole crown is dusted too; a grown tree keeps only a little
        val full = smooth((g - 5.1) / 0.9)
        val fading = smooth(g - 6.1)
        val dust = floor((if (small) 45 else 84) * full * (1 - 0.72 * fading) * part + 0.5).toInt()
        val flowers = ArrayList<Flower>()
        // a cluster of four for every page read to them
        if (clumps.isNotEmpty() && bloomS > 0) {
            for (page in 0 until nBloom) {
                val heart = stream(1000 + page)
                val cl = clumps[(page * 5 + 1) % clumps.size]
                val a = heart.next() * PI * 2
                val d = sqrt(heart.next()) * radius * cl.r * 0.8 * cl.s
                for (j in 0 until if (small) 1 else 4) {
                    val u = heart.next()
                    val v = heart.next()
                    val w = heart.next()
                    flowers += Flower(
                        cl.g, cl.x + cos(a) * d + (u - 0.5) * 14, cl.y + sin(a) * d * 0.8 + (v - 0.5) * 12,
                        (3.3 + w * 1.5) * bloomS * (if (small) 2 else 1), u * 6, if (w > 0.62) 1 else 0,
                    )
                }
            }
        }
        val bl = stream(11)
        if (clumps.isNotEmpty()) {
            for (i in 0 until dust) {
                val u = bl.next()
                val v = bl.next()
                val w = bl.next()
                val cl = clumps[(i * 3) % clumps.size]
                val a = u * PI * 2
                val d = (0.25 + 0.8 * sqrt(v)) * radius * cl.r * cl.s
                flowers += Flower(
                    cl.g, cl.x + cos(a) * d, cl.y + sin(a) * d * 0.8,
                    (2.6 + w * 1.7) * full * (if (small) 1.8 else 1.0), w * 6, if (w > 0.55) 1 else 0,
                )
            }
        }

        val bears = chosen?.bears == true
        val agreed = tree.fruit.coerceIn(0, 400)
        val nFruit = (if (bears && g > 3) agreed + 3 else agreed).coerceIn(0, 24)
        val ripe = smooth(g - 6)
        var fruitS = if (nFruit > 0) 0.45 * smooth(g - 5.1) + 0.55 * ripe else 0.0
        if (bears) fruitS = max(fruitS, 0.72 * smooth(g - 3))
        val fr = stream(12)
        val fruits = ArrayList<Hung>()
        if (clumps.isNotEmpty()) {
            for (i in 0 until nFruit) {
                val u = fr.next()
                val v = fr.next()
                val cl = clumps[(i * 3 + 2) % clumps.size]
                // spread round each clump by the golden angle, so two fruit never sit on each other
                val a = i * 2.39996 + u * 0.6
                val d = (0.35 + v * 0.5) * radius * cl.r * cl.s
                fruits += Hung(cl.g, cl.x + cos(a) * d, cl.y + abs(sin(a)) * d * 0.7 + 3)
            }
        }

        val pivots = arrayOfNulls<Pt>(owners)
        for (o in 0 until owners) {
            val mine = clumps.indices.filter { clumps[it].g == o }
            if (mine.isEmpty()) continue
            val pivot = if (o < nMain) (limbs.find { it.i == o } ?: limbs[0]).c[0] else bez(trunk, 0.8)
            pivots[o] = pivot
            group("crown$o", pivot, o)
            if (soft > 0) {
                for (i in mine) {
                    val cl = clumps[i]
                    val r = radius * cl.r * cl.s
                    fill(blob(cl.x, cl.y, r * 0.86, wob[(i + 7) % 48], turns[i % 48] + 1), greens[0], 0.82 * soft)
                    fill(
                        blob(cl.x - r * 0.16 * sway, cl.y - r * 0.2, r * 0.6, wob[(i + 13) % 48], turns[i % 48] + 2),
                        greens[1], 0.66 * soft,
                    )
                    fill(
                        blob(cl.x - r * 0.28 * sway, cl.y - r * 0.38, r * 0.3, wob[(i + 19) % 48], turns[i % 48] + 3),
                        greens[2], 0.5 * soft,
                    )
                }
            }
            val pink = full * (1 - fading)
            if (pink > 0.02) {
                for (i in mine) {
                    val cl = clumps[i]
                    val r = radius * cl.r * cl.s
                    fill(
                        blob(cl.x - r * 0.12 * sway, cl.y - r * 0.24, r * 0.66, wob[(i + 23) % 48], turns[i % 48] + 4),
                        bloom[0], 0.82 * pink,
                    )
                    fill(
                        blob(cl.x - r * 0.24 * sway, cl.y - r * 0.4, r * 0.38, wob[(i + 29) % 48], turns[i % 48] + 5),
                        bloom[1], 0.85 * pink,
                    )
                }
            }
            for (l in made.filter { it.g == o }.sortedBy { it.tone }) {
                if (l.size < 0.8) continue
                val x = l.x - cos(l.a) * l.size * 0.5
                val y = l.y - sin(l.a) * l.size * 0.5
                fill(leaf(x, y, l.a, l.size, l.kind), greens[l.tone])
                if (l.vein) {
                    line(
                        listOf(m(x, y), Cmd('L', listOf(x + cos(l.a) * l.size * 0.72, y + sin(l.a) * l.size * 0.72))),
                        greens[l.tone - 2], 0.7, 0.75,
                    )
                }
            }
            // a willow: strands that hang from its bigger masses, narrow leaves down each
            if (chosen?.hangs == true && soft > 0) {
                // about the same number of strands however many masses there are
                val masses = clumps.count { it.r >= 0.8 }.coerceAtLeast(1)
                val each = floor((if (small) 8.0 else 24.0) / masses + 0.5).toInt().coerceIn(1, 4)
                for (i in mine) {
                    val cl = clumps[i]
                    if (cl.r < 0.8) continue
                    val hang = stream(2000 + i)
                    val r = radius * cl.r * cl.s
                    for (k in 0 until each) {
                        val x = cl.x + (k - (each - 1) / 2.0) * r * 0.55 + (hang.next() - 0.5) * 5
                        val y = cl.y + r * (0.1 + hang.next() * 0.3)
                        val endX = clamp(x + (if (x < MID) -1 else 1) * (2 + hang.next() * 8), 30.0, 370.0)
                        val endY = min(GROUND - 6, y + r * (2 + hang.next() * 1.8) * soft)
                        val cv = listOf(
                            Pt(x, y), Pt(x + (endX - x) * 0.7, y + (endY - y) * 0.15),
                            Pt(endX, y + (endY - y) * 0.55), Pt(endX, endY),
                        )
                        line(
                            listOf(m(cv[0]), c(cv[1].x, cv[1].y, cv[2].x, cv[2].y, cv[3].x, cv[3].y)),
                            greens[1], 1.1, 0.9 * soft,
                        )
                        val n = if (small) 2 else 5
                        for (j in 1..n) {
                            val p = bez(cv, j.toDouble() / n)
                            fill(
                                leaf(p.x, p.y, PI / 2 + (if (j % 2 == 1) 0.45 else -0.45), (if (small) 14 else 11) * soft, 2),
                                greens[1 + ((j + k) % 3)],
                            )
                        }
                    }
                }
            }
            for (f in flowers.filter { it.g == o }) {
                if (small) {
                    oval(f.x, f.y, f.s, f.s, bloom[f.tone], 1.0)
                    continue
                }
                val cmds = ArrayList<Cmd>()
                for (p in 0 until 5) {
                    val a = f.turn + (p / 5.0) * PI * 2
                    val b = a - 0.62
                    val e = a + 0.62
                    val reachOut = f.s * 1.75
                    cmds += m(f.x, f.y)
                    cmds += c(
                        f.x + cos(b) * reachOut, f.y + sin(b) * reachOut,
                        f.x + cos(e) * reachOut, f.y + sin(e) * reachOut, f.x, f.y,
                    )
                    cmds += Z
                }
                fill(cmds, bloom[f.tone])
                oval(f.x, f.y, f.s * 0.36, f.s * 0.36, if (f.tone == 1) bloom[2] else 0xf5c542, 1.0)
            }
        }

        // fruit last, so no leaf of a neighbouring limb hides one; it swings with its own limb
        for (o in 0 until owners) {
            val pivot = pivots[o] ?: continue
            if (fruits.none { it.g == o }) continue
            group("fruit$o", pivot, o)
            for (f in fruits.filter { it.g == o }) {
                val r = (if (small) 10.0 else 8.2) * fruitS
                if (r < 0.5) continue
                val x = f.x
                val y = f.y
                val own = bears || ripe > 0.5
                val skin = if (own) fruit.body else greens[3]
                val glint = if (own) fruit.light else 0xe4efa6
                val rim = if (own) fruit.dark else greens[1]
                fun ball(cx: Double, cy: Double, rad: Double) {
                    oval(cx, cy, rad * 1.12, rad * 1.12, rim, 1.0)
                    oval(cx - rad * 0.1, cy - rad * 0.1, rad * 0.93, rad * 0.93, skin, 1.0)
                    oval(cx - rad * 0.36, cy - rad * 0.4, rad * 0.26, rad * 0.34, glint, 0.95, 0.6)
                }
                line(listOf(m(x, y - r * 0.7), q(x + 1, y - r * 1.5, x + 3 * fruitS, y - r * 1.8)), pal.woodD, 1.3)
                when (fruit.shape) {
                    "cherry" -> {
                        val fork = m(x + 3 * fruitS, y - r * 1.8)
                        line(listOf(fork, q(x - r, y - r * 0.8, x - r * 0.7, y)), pal.woodD, 1.0)
                        line(listOf(fork, q(x + r, y - r * 0.6, x + r * 0.75, y + r * 0.4)), pal.woodD, 1.0)
                        ball(x - r * 0.7, y + r * 0.1, r * 0.66)
                        ball(x + r * 0.75, y + r * 0.45, r * 0.66)
                    }
                    "avocado" -> {
                        oval(x, y + r * 0.35, r * 0.98, r * 1.04, rim, 1.0)
                        oval(x, y - r * 0.45, r * 0.62, r * 0.82, rim, 1.0)
                        oval(x - r * 0.08, y + r * 0.28, r * 0.8, r * 0.88, skin, 1.0)
                        oval(x - r * 0.06, y - r * 0.42, r * 0.46, r * 0.66, skin, 1.0)
                        oval(x - r * 0.34, y + r * 0.02, r * 0.18, r * 0.36, glint, 0.9, 0.5)
                    }
                    "beans" -> {
                        for ((dx, dy) in listOf(-0.55 to -0.15, 0.4 to 0.0, -0.2 to 0.6, 0.55 to 0.78)) {
                            oval(x + dx * r, y + dy * r, r * 0.5, r * 0.56, rim, 1.0)
                            oval(x + dx * r - r * 0.06, y + dy * r - r * 0.08, r * 0.36, r * 0.42, skin, 1.0)
                        }
                    }
                    "acorn" -> {
                        oval(x, y + r * 0.2, r * 0.74, r * 0.98, rim, 1.0)
                        oval(x - r * 0.06, y + r * 0.16, r * 0.6, r * 0.84, skin, 1.0)
                        oval(x, y - r * 0.5, r * 0.86, r * 0.46, rim, 1.0)
                        oval(x - r * 0.3, y + r * 0.1, r * 0.16, r * 0.34, glint, 0.9, 0.3)
                    }
                    "catkin" -> {
                        for ((dx, dy, turn) in listOf(Triple(-0.55, 0.25, 0.3), Triple(0.45, 0.55, -0.2))) {
                            val cx = x + dx * r
                            val cy = y + dy * r
                            oval(cx, cy, r * 0.42, r * 1.2, rim, 1.0, turn)
                            oval(cx - r * 0.06, cy - r * 0.06, r * 0.3, r * 1.04, skin, 1.0, turn)
                            oval(cx - r * 0.12, cy - r * 0.45, r * 0.12, r * 0.3, glint, 0.95, turn)
                        }
                    }
                    "key" -> {
                        for (side in intArrayOf(-1, 1)) {
                            fill(leaf(x, y - r * 0.5, PI / 2 - side * 0.7, r * 2.1, 4), rim)
                            fill(leaf(x, y - r * 0.5, PI / 2 - side * 0.7, r * 1.85, 4), skin)
                            oval(x + side * r * 0.2, y - r * 0.32, r * 0.3, r * 0.3, rim, 1.0)
                        }
                    }
                    "pear" -> {
                        oval(x, y - r * 0.28, r * 0.68, r * 0.86, rim, 1.0)
                        ball(x, y + r * 0.22, r)
                        oval(x - r * 0.08, y - r * 0.34, r * 0.54, r * 0.7, skin, 1.0)
                    }
                    "plum" -> {
                        oval(x, y, r * 0.98, r * 1.2, rim, 1.0, 0.25)
                        oval(x - r * 0.08, y - r * 0.08, r * 0.82, r * 1.04, skin, 1.0, 0.25)
                        oval(x - r * 0.36, y - r * 0.45, r * 0.22, r * 0.4, glint, 0.9, 0.6)
                    }
                    else -> {
                        ball(x, y, r)
                        if (fruit.shape == "apple") oval(x, y - r * 0.92, r * 0.34, r * 0.2, rim, 1.0)
                    }
                }
                if (!small) fill(leaf(x + 1, y - r * 1.35, -0.45, r * 1.15, 0), greens[2])
            }
        }

        // a grown tree: a few petals on the grass
        if (g > 5.4 && !small) {
            group("fallen")
            val fall = stream(13)
            val n = floor(14 * smooth(g - 5.4) + 0.5).toInt()
            for (i in 0 until n) {
                val x = 62 + fall.next() * 276
                val y = GROUND - 1 + fall.next() * 9
                oval(x, y, 3.2, 1.5, bloom[i % 2], 0.9, fall.next() * 3)
            }
        }
        return Scene(groups, floor(g + 1e-6).toInt())
    }
}
