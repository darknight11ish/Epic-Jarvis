package com.jarvis.client

import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.luminance
import com.jarvis.client.ui.onTheWell
import com.jarvis.client.ui.theme.Themes
import org.junit.Assert.assertTrue
import org.junit.Test

/** The small picture-in-picture window draws every word on the face's dark well. */
class PipInkTest {
    private fun ratio(a: Color, b: Color): Float {
        val x = a.luminance() + 0.05f
        val y = b.luminance() + 0.05f
        return if (x > y) x / y else y / x
    }

    @Test
    fun `every theme's words are readable on the small window's well`() {
        for (theme in listOf(Themes.REACTOR, Themes.DAYLIGHT, Themes.CONTRAST)) {
            val ink = theme.onTheWell()
            for (colour in listOf(ink.textHi, ink.textMid, ink.textLo)) {
                assertTrue("${theme.id}: $colour on the well", ratio(colour, ink.well) >= 4.5f)
            }
        }
    }
}
