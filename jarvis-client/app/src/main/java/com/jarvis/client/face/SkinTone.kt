package com.jarvis.client.face

import kotlin.math.pow
import kotlin.math.roundToInt

/**
 * A skin tone as the drawing's numbers, for the seven characters who are
 * people - the desktop's `skinUniforms` (faces.html), number for number.
 *
 * A tone is "5w": one of ten depths, each warm, neutral or cool
 * (jarvis_face_extras.py lists them). The light in the drawing brightens a
 * surface, light ones most, so the lightest is given under half of its swatch
 * and the deepest all of it. Lips follow the tone, redder and deeper; palms
 * are paler, most of all on deep skin.
 */
internal object SkinTone {
    private val DEPTHS = intArrayOf(0xf3d8c6, 0xecc6ac, 0xe2b190, 0xd39b76, 0xbd825d, 0xa26b49, 0x855439, 0x69402b, 0x4e2f21, 0x382219)
    private val UNDER = mapOf('w' to floatArrayOf(1.03f, 1f, 0.91f), 'n' to floatArrayOf(1f, 1f, 1f), 'c' to floatArrayOf(1f, 0.955f, 1.07f))
    private val LIGHT = floatArrayOf(1.04f, 0.97f, 0.88f)
    private val PALM = floatArrayOf(0.42f, 0.215f, 0.150f)

    private fun lin(v: Float) = if (v <= 0.04045f) v / 12.92f else ((v + 0.055f) / 1.055f).pow(2.4f)

    /** [tone]: "5w", or anything else ("own") for the character's own [skin] and [lip]. */
    fun uniforms(skin: FloatArray, lip: FloatArray, tone: String): Map<String, FloatArray> {
        val n = tone.dropLast(1).toIntOrNull() ?: 0
        val under = tone.lastOrNull()?.let { UNDER[it] }
        val picked = n in 1..10 && under != null
        val s = if (!picked) skin else FloatArray(3) {
            val c = DEPTHS[n - 1] shr (16 - 8 * it) and 255
            lin(minOf(255, (c * under!![it]).roundToInt()) / 255f) * (0.46f + 0.56f * (n - 1) / 9f) * (if (n < 4) LIGHT[it] else 1f)
        }
        val d = (1f - s[0] / 0.5f).coerceIn(0f, 1f)
        val l = if (!picked) lip else floatArrayOf(
            s[0] * (0.80f + 0.22f * d) + 0.035f, s[1] * (0.52f + 0.10f * d) + 0.006f, s[2] * (0.62f + 0.22f * d) + 0.010f,
        )
        return mapOf("uSkin" to s, "uLip" to l, "uPalmSkin" to FloatArray(3) { s[it] + (PALM[it] - s[it]) * (0.10f + 0.42f * d) })
    }
}
