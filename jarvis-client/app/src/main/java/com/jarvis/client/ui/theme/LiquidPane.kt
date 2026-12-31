package com.jarvis.client.ui.theme

import android.graphics.RenderEffect
import android.graphics.RuntimeShader
import android.graphics.Shader
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.border
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.shadow
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asComposeRenderEffect
import androidx.compose.ui.graphics.drawscope.translate
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.layout.positionInRoot
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch

/**
 * The bend (AGSL, Android's shader language): inside a rounded pane, the
 * curved edge looks inward, red and blue by slightly different amounts, so a
 * thin coloured fringe is left there. The middle is flat. The same shape of
 * lens as the PC's (liquid.js, displacementMap).
 */
internal const val LIQUID_LENS_AGSL = """
uniform shader content;
uniform float2 size;
uniform float radius;
uniform float bezel;
uniform float shift;
uniform float split;

half4 main(float2 p) {
    float2 d = p - size * 0.5;
    float2 q = abs(d) - (size * 0.5 - float2(radius, radius));
    float dist;
    float2 n;
    if (q.x > 0.0 && q.y > 0.0) {
        float len = max(length(q), 0.001);
        dist = radius - len;
        n = q / len;
    } else if (q.x > q.y) {
        dist = radius - q.x;
        n = float2(1.0, 0.0);
    } else {
        dist = radius - q.y;
        n = float2(0.0, 1.0);
    }
    float m = 0.0;
    if (dist >= 0.0 && dist < bezel) {
        float t = 1.0 - dist / bezel;
        m = 1.0 - sqrt(max(0.0, 1.0 - t * t));
    }
    float2 off = -sign(d) * n * m * shift;
    half4 r = content.eval(p + off * (1.0 + split));
    half4 g = content.eval(p + off);
    half4 b = content.eval(p + off * (1.0 - split));
    return half4(r.r, g.g, b.b, g.a);
}
"""

private const val BEZEL_DP = 28f
private const val SHIFT_DP = 24f
private const val SPLIT = 0.06f
private val PANE_SHAPE = RoundedCornerShape(30.dp)

/**
 * A floating pane of Liquid Glass with [content] on it.
 *
 * Three layers, back to front: its own copy of the screen's colour ground,
 * blurred and bent; the glass's tint, light and edges; then the content, which
 * is never blurred or bent. If this phone cannot build the shader, the pane is
 * the same without the bend. A press lights this pane from under the finger,
 * and only this pane.
 */
@Composable
fun LiquidPane(modifier: Modifier = Modifier, content: @Composable BoxScope.() -> Unit) {
    val glass = LocalLiquid.current
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    val view = LocalView.current
    val lens = remember { runCatching { RuntimeShader(LIQUID_LENS_AGSL) }.getOrNull() }
    var origin by remember { mutableStateOf(Offset.Zero) }
    var touch by remember { mutableStateOf(Offset.Zero) }
    val light = remember { Animatable(1f) }
    val scope = rememberCoroutineScope()
    val millis = LiquidGlass.millis(LiquidGlass.TOUCH_MS, glass)
    Box(
        modifier
            .fillMaxWidth()
            .padding(horizontal = 8.dp, vertical = 6.dp)
            .shadow(10.dp, PANE_SHAPE)
            .clip(PANE_SHAPE)
            .onGloballyPositioned { origin = it.positionInRoot() }
            .pointerInput(millis) {
                awaitEachGesture {
                    // Watched only: the button under the finger still gets it.
                    val down = awaitFirstDown(requireUnconsumed = false)
                    if (millis > 0) {
                        touch = down.position
                        scope.launch {
                            light.snapTo(0f)
                            light.animateTo(1f, tween(millis, easing = FastOutSlowInEasing))
                        }
                    }
                }
            },
    ) {
        Canvas(
            Modifier
                .matchParentSize()
                .graphicsLayer {
                    val frost = LiquidGlass.frostDp(glass.clear).dp.toPx()
                    val blur = RenderEffect.createBlurEffect(frost, frost, Shader.TileMode.CLAMP)
                    val effect = lens?.let { shader ->
                        runCatching {
                            shader.setFloatUniform("size", size.width, size.height)
                            shader.setFloatUniform("radius", minOf(30.dp.toPx(), size.height / 2f))
                            shader.setFloatUniform("bezel", minOf(BEZEL_DP.dp.toPx(), size.height * 0.34f))
                            shader.setFloatUniform("shift", minOf(SHIFT_DP.dp.toPx(), size.height * 0.34f))
                            shader.setFloatUniform("split", SPLIT)
                            RenderEffect.createChainEffect(
                                RenderEffect.createRuntimeShaderEffect(shader, "content"),
                                blur,
                            )
                        }.getOrNull()
                    } ?: blur
                    renderEffect = effect.asComposeRenderEffect()
                    clip = true
                },
        ) {
            drawRect(chrome.surface0)
            val screen = Size(view.width.toFloat(), view.height.toFloat())
            translate(-origin.x, -origin.y) {
                glassGround(glass, accent, chrome.cloudInk, screen)
            }
        }
        val lit = if (chrome.dark) chrome.textHi else chrome.surface1
        Box(
            Modifier
                .matchParentSize()
                .drawBehind {
                    drawRect(paneTint(chrome.surface1, accent, glass.clear))
                    val t = light.value
                    if (t < 1f) {
                        val radius = size.height * (0.4f + 2.2f * t)
                        val alpha = 0.22f * (if (t < 0.3f) t / 0.3f else (1f - t) / 0.7f)
                        drawCircle(
                            brush = Brush.radialGradient(
                                0f to lit.copy(alpha = alpha),
                                1f to lit.copy(alpha = 0f),
                                center = touch,
                                radius = radius,
                            ),
                            radius = radius,
                            center = touch,
                        )
                    }
                }
                .border(1.dp, Color.Black.copy(alpha = if (chrome.dark) 0.55f else 0.18f), PANE_SHAPE)
                .padding(1.dp)
                .border(
                    1.dp,
                    Brush.verticalGradient(
                        0f to lit.copy(alpha = if (chrome.dark) 0.6f else 1f),
                        0.4f to lit.copy(alpha = 0.08f),
                        1f to lit.copy(alpha = if (chrome.dark) 0.35f else 0.8f),
                    ),
                    PANE_SHAPE,
                ),
        )
        content()
    }
}

/** The colour laid over the bent ground: the panel colour, with a little accent. */
fun paneTint(panel: Color, accent: Color, clear: Int): Color {
    val t = LiquidGlass.tint(clear)
    return Color(
        red = accent.red * t + panel.red * (1f - t),
        green = accent.green * t + panel.green * (1f - t),
        blue = accent.blue * t + panel.blue * (1f - t),
        alpha = LiquidGlass.paneKeep(clear),
    )
}
