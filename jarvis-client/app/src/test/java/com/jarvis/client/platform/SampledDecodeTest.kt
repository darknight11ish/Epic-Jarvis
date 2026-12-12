package com.jarvis.client.platform

import org.junit.Assert.assertEquals
import org.junit.Test

class SampledDecodeTest {

    @Test
    fun a_big_picture_is_halved_but_never_below_the_row() {
        // 220 dp on a 3x phone is 660 px: 1024 cannot be halved (512 < 660).
        assertEquals(1, SampledDecode.sampleSize(1024, 1024, 660))
        // On a 2x phone (440 px), 1024 halves once to 512.
        assertEquals(2, SampledDecode.sampleSize(1024, 1024, 440))
        // A 4096 picture on a 2x phone: 4096 / 8 = 512, still above 440.
        assertEquals(8, SampledDecode.sampleSize(4096, 4096, 440))
    }

    @Test
    fun the_shorter_side_decides() {
        // 2048 x 600: the 600 side cannot be halved and stay at 440.
        assertEquals(1, SampledDecode.sampleSize(2048, 600, 440))
    }

    @Test
    fun unknown_sizes_decode_at_full_size() {
        assertEquals(1, SampledDecode.sampleSize(-1, -1, 440))
        assertEquals(1, SampledDecode.sampleSize(1024, 1024, 0))
        assertEquals(1, SampledDecode.sampleSize(100, 100, 440))
    }

    @Test
    fun the_rest_of_the_way_is_scaled_while_decoding() {
        // 1024 on a 2.625x phone (577 px): no halving, then scaled 1024 -> 577.
        assertEquals(1024 to 577, SampledDecode.scaleTo(1024, 1024, 1, 577))
        // After halving 4096 by 4 on a 2x phone: 1024 -> 440.
        assertEquals(1024 to 440, SampledDecode.scaleTo(4096, 4096, 4, 440))
        // Already at or under the row: left alone.
        assertEquals(null, SampledDecode.scaleTo(400, 400, 1, 440))
        assertEquals(null, SampledDecode.scaleTo(-1, -1, 1, 440))
    }
}
