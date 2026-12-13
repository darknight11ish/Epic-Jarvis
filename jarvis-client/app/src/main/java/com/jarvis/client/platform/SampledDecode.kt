package com.jarvis.client.platform

import android.graphics.Bitmap
import android.graphics.BitmapFactory

/**
 * Decode a picture no bigger than the place it is drawn (battery and speed
 * check, 2026-12-12).
 *
 * The Pictures plate draws every picture at 220 dp, but used to decode each
 * one at its full size: a 1024 x 1024 picture is about 4 MB in memory, and the
 * plate loads every row at once, so a folder of thirty pictures asked for
 * about 120 MB just to draw thumbnails - slow to open, and a real chance of
 * the app being closed for running out of memory. Saving a picture is not
 * affected: that fetches the PC's original bytes again and writes them as
 * they are.
 *
 * Halves first (Android's `inSampleSize`, never below the place it fills),
 * then Android's own scaling while decoding takes it the rest of the way, so
 * the shorter side ends at the drawn size - it looks the same on screen. On a
 * typical phone a 1024 x 1024 picture drops from about 4 MB to about 1.3 MB.
 */
object SampledDecode {

    /**
     * The largest power of two that keeps both sides at or above [targetPx].
     * 1 (full size) when the picture is already small or a size is unknown.
     */
    fun sampleSize(width: Int, height: Int, targetPx: Int): Int {
        if (width <= 0 || height <= 0 || targetPx <= 0) return 1
        var sample = 1
        while (width / (sample * 2) >= targetPx && height / (sample * 2) >= targetPx) {
            sample *= 2
        }
        return sample
    }

    /**
     * The target density to scale a [sample]d decode by, so its shorter side
     * lands on [targetPx]; null when no further scaling is needed. Android
     * scales by inTargetDensity / inDensity while it decodes, so the full-size
     * picture is never held in memory.
     */
    fun scaleTo(width: Int, height: Int, sample: Int, targetPx: Int): Pair<Int, Int>? {
        if (width <= 0 || height <= 0 || targetPx <= 0 || sample <= 0) return null
        val shorter = minOf(width, height) / sample
        return if (shorter > targetPx) shorter to targetPx else null
    }

    /** [bytes] decoded at about [targetPx] on its shorter side, or null if it is not a picture. */
    fun decode(bytes: ByteArray, targetPx: Int): Bitmap? {
        val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
        BitmapFactory.decodeByteArray(bytes, 0, bytes.size, bounds)
        val sample = sampleSize(bounds.outWidth, bounds.outHeight, targetPx)
        val opts = BitmapFactory.Options().apply {
            inSampleSize = sample
            scaleTo(bounds.outWidth, bounds.outHeight, sample, targetPx)?.let { (from, to) ->
                inScaled = true
                inDensity = from
                inTargetDensity = to
            }
        }
        return BitmapFactory.decodeByteArray(bytes, 0, bytes.size, opts)
    }
}
