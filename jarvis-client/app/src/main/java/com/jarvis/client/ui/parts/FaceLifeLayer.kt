package com.jarvis.client.ui.parts

import android.os.SystemClock
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.inset
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.layout.boundsInWindow
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import com.jarvis.client.FaceState
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.data.FaceLife
import com.jarvis.client.face.Face
import com.jarvis.client.face.ExtrasNow
import com.jarvis.client.face.FaceQuality
import com.jarvis.client.face.LooseFace
import com.jarvis.client.face.SceneStage
import com.jarvis.client.face.SvgDraw
import com.jarvis.client.ui.Screen
import com.jarvis.client.ui.theme.LocalAccent
import kotlinx.coroutines.delay

/** Where things are, in the window's own pixels. Written by the screens, read by [FaceLifeLayer]. */
object FaceLifeSpots {
    /** Home's face, while it is on screen as a square of its own. */
    var home by mutableStateOf<Rect?>(null)
    /** What it may sit on: Home's message box. */
    var perch by mutableStateOf<Rect?>(null)
    /** The face has left Home's spot, which is drawn empty meanwhile. */
    var out by mutableStateOf(false)
        internal set

    /** Something a screen just brought into view: how far its top is from the bottom of the list, and its height. */
    class Shown(val fromBottom: Int, val height: Int, val atMs: Long = SystemClock.uptimeMillis())
    var shown by mutableStateOf<Shown?>(null)
        private set

    /** The row [key] of [list] was just scrolled to because the owner asked for it. */
    fun point(list: LazyListState, key: String) {
        val info = list.layoutInfo
        val row = info.visibleItemsInfo.firstOrNull { it.key == key } ?: return
        shown = Shown(info.viewportSize.height - (row.offset - info.viewportStartOffset), row.size)
    }
}

/**
 * The face leaving its spot, over every screen ("Freedom to roam"):
 *  - "Brings things to you": when a screen scrolls to what the owner asked
 *    for, it walks in, sits on it for a moment, and goes;
 *  - "Roams freely": now and then it leaves its place on Home to sit on the
 *    message box.
 *
 * It goes at once for an approval, an error, a serious moment or a lost link.
 * No touch handling here at all, so a touch goes to what is under it.
 */
@Composable
fun FaceLifeLayer(
    screen: Screen,
    face: Face,
    state: FaceState,
    /** A card waits, or a serious moment. */
    serious: Boolean,
    offline: Boolean,
    still: Boolean,
    reduced: Boolean,
) {
    val shared by JarvisRuntime.appearance.animal.let { flow -> androidx.compose.runtime.produceState(flow.value, flow) { flow.collect { value = it } } }
    // Read from the same answer every face reads; `shared` is what recomposes this.
    val doc = remember(shared) { ExtrasNow.doc }
    val able = LooseFace.can(face)
    fun may(why: FaceLife.Why) = able && FaceLife.mayRoam(why, state, serious, offline, still, reduced, doc?.pick("roam") ?: "never", doc?.on("move_ui") == true)
    val points = may(FaceLife.Why.POINT)
    val strolls = may(FaceLife.Why.STROLL)

    val density = LocalDensity.current.density
    val accent = LocalAccent.current
    var layer by remember { mutableStateOf<Rect?>(null) }
    var at by remember { mutableStateOf<FaceLife.Spot?>(null) }
    var ring by remember { mutableStateOf<Rect?>(null) }
    val loose = remember { LooseFace(hangs = false) }

    suspend fun walk(to: FaceLife.Spot) {
        val from = at ?: return
        val ms = FaceLife.walkMs(FaceLife.far(from, to))
        val t0 = withFrameNanos { it }
        do {
            val k = (withFrameNanos { it } - t0) / 1e6f / ms
            at = FaceLife.between(from, to, k)
        } while (k < 1f)
    }

    // What the owner asked to be taken to.
    val shown = FaceLifeSpots.shown
    LaunchedEffect(shown, points, screen) {
        val here = layer ?: return@LaunchedEffect
        if (shown == null || !points || screen == Screen.HOME || SystemClock.uptimeMillis() - shown.atMs > 1_500) return@LaunchedEffect
        val w = here.width / density
        val h = here.height / density
        val top = h - shown.fromBottom / density
        val seat = FaceLife.seat(12f, top, w - 12f, true, w, h)
        try {
            at = seat.copy(x = w + 8)
            walk(seat)
            ring = Rect(8f, top, w - 8, top + shown.height / density)
            delay(FaceLife.POINT_MS)
            ring = null
            walk(seat.copy(x = w + 8))
        } finally {
            at = null
            ring = null
        }
    }

    // A stroll on Home.
    LaunchedEffect(strolls, screen) {
        if (!strolls || screen != Screen.HOME) return@LaunchedEffect
        var right = false
        while (true) {
            delay(FaceLife.BETWEEN_STROLLS_MS + (0..25_000L).random())
            val here = layer ?: continue
            val home = FaceLifeSpots.home ?: continue
            val perch = FaceLifeSpots.perch ?: continue
            fun dp(r: Rect) = Rect((r.left - here.left) / density, (r.top - here.top) / density, (r.right - here.left) / density, (r.bottom - here.top) / density)
            val from = dp(home).let { FaceLife.Spot(it.center.x - it.minDimension / 2, it.center.y - it.minDimension / 2, it.minDimension) }
            if (from.s < 40) continue
            right = !right
            try {
                at = from
                FaceLifeSpots.out = true
                walk(dp(perch).let { FaceLife.seat(it.left, it.top, it.right, right, here.width / density, here.height / density) })
                delay(FaceLife.SIT_MS)
                walk(from)
            } finally {
                at = null
                FaceLifeSpots.out = false
            }
        }
    }

    Box(Modifier.fillMaxSize().onGloballyPositioned { layer = it.boundsInWindow() }) {
        if (at != null) {
            var frame by remember { mutableLongStateOf(0L) }
            LaunchedEffect(Unit) {
                var last = withFrameNanos { it }
                var vsyncs = 0L
                while (true) {
                    val now = withFrameNanos { it }
                    // Home's own pace: Frame rate, Battery saver and Auto adjust
                    // (stride), and drawn only when there is something new.
                    // It used to draw on every refresh of the screen.
                    if (++vsyncs % FaceQuality.current.stride != 0L) continue
                    if (loose.step((now - last) / 1e9f)) frame = now
                    last = now
                }
            }
            Canvas(Modifier.fillMaxSize()) {
                frame
                val d = density
                ring?.let { drawRoundRect(accent, Offset(it.left * d, it.top * d), Size(it.width * d, it.height * d), CornerRadius(14 * d), Stroke(2 * d)) }
                val s = at ?: return@Canvas
                // inset, so the face is drawn as if this square were its whole canvas.
                inset(s.x * d, s.y * d, size.width - (s.x + s.s) * d, size.height - (s.y + s.s) * d) {
                    with(loose) { paint() }
                }
            }
        }
    }
}

/** Notes where Home's face is, and leaves its place empty while it is out. */
fun Modifier.faceHome(): Modifier = this
    .onGloballyPositioned { FaceLifeSpots.home = it.boundsInWindow() }
    .drawWithContent { if (!FaceLifeSpots.out) drawContent() }

/** Notes what the face may sit on. */
fun Modifier.facePerch(): Modifier = onGloballyPositioned { FaceLifeSpots.perch = it.boundsInWindow() }

/**
 * The pet round Send ("Pet round the Send button"): a small flat copy of the
 * face curled round the button while there is something to send. The scene
 * file draws it, the same picture as the desktop's. Drawn over the button's
 * edges only, about twelve times a second, and only while it is there.
 */
@Composable
fun Modifier.sendPet(face: Face, words: String, sending: Boolean, quiet: Boolean, still: Boolean): Modifier {
    val shared by JarvisRuntime.appearance.animal.let { flow -> androidx.compose.runtime.produceState(flow.value, flow) { flow.collect { value = it } } }
    val on = remember(shared) { ExtrasNow.doc?.on("send_pet") == true }
    val clock = SystemClock::uptimeMillis
    var typedAt by remember { mutableLongStateOf(clock()) }
    var sentAt by remember { mutableLongStateOf(-1_000_000L) }
    var now by remember { mutableLongStateOf(clock()) }
    LaunchedEffect(words) { typedAt = clock() }
    LaunchedEffect(sending) { if (sending) { sentAt = clock(); now = sentAt } }
    val held by rememberUpdatedState(still)
    val any = words.isNotBlank()
    val wanted = FaceLife.petWanted(on, SceneStage.knowsPet(face.id), quiet, any, now - sentAt)
    // Only while the app is on screen: a draft left in the box used to keep
    // this ticking with another app in front.
    val owner = LocalLifecycleOwner.current
    LaunchedEffect(on, any, quiet, sentAt, owner) {
        owner.lifecycle.repeatOnLifecycle(Lifecycle.State.STARTED) {
            now = clock()
            while (on && !quiet && (any || now - sentAt < 1_500)) {
                delay(83)
                now = clock()
            }
        }
    }
    if (!wanted) return this
    return this.drawWithContent {
        drawContent()
        val d = density
        val t = if (held) 0.0 else now / 1000.0
        val p = (now - sentAt) / 700.0
        val push = if (!held && p >= 0 && p < 1) kotlin.math.sin(p * Math.PI) else 0.0
        val rest = (now - typedAt) / 1000.0
        val sleep = if (held) 0.0 else ((rest - 25) / 2).coerceIn(0.0, 1.0)
        val pose = mapOf(
            "t" to t, "push" to push, "sleep" to sleep,
            "lx" to (if (rest < 3) -0.9 else 0.0), "ly" to (if (rest < 3) 0.3 else 0.0),
            "eye" to (if (sleep > 0.6) 0.0 else if (!held && t % 4.4 < 0.13) 0.1 else 1.0), "happy" to (push > 0.2),
        )
        val w = size.width / d
        val h = size.height / d
        val svg = SceneStage.pet(face.id, w.toDouble(), h.toDouble(), minOf(12f, h / 2).toDouble(), pose) ?: return@drawWithContent
        val g = drawContext.canvas.nativeCanvas
        g.save()
        g.scale(d, d)
        SvgDraw.draw(g, svg)
        g.restore()
    }
}
