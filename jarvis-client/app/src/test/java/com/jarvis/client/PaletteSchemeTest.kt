package com.jarvis.client

import androidx.compose.ui.graphics.Color
import com.jarvis.client.face.Binding
import com.jarvis.client.face.Palette
import com.jarvis.client.face.PaletteEven
import com.jarvis.client.face.PaletteScheme
import com.jarvis.client.face.PaletteSchemes
import com.jarvis.client.face.Params
import com.jarvis.client.face.Pattern
import org.junit.Assert.assertEquals
import org.junit.Assert.assertSame
import org.junit.Test

/**
 * [PaletteScheme]: the palette redone in OKLCH, kept changeable (owner's pick
 * 5A, 2026-12-13). The values themselves are held to the recipe and to the
 * desktop by `jarvis-desktop/tests/oklch-palette.mjs`; this holds how the
 * phone applies them.
 */
class PaletteSchemeTest {

    @Test
    fun `Even is the default, and an unknown id falls back to it`() {
        assertEquals(PaletteScheme.EVEN, PaletteScheme.DEFAULT)
        assertEquals(PaletteScheme.EVEN, PaletteScheme.byId(null))
        assertEquals(PaletteScheme.EVEN, PaletteScheme.byId("something else"))
        assertEquals(PaletteScheme.CLASSIC, PaletteScheme.byId("classic"))
    }

    @Test
    fun `with no saved setting read yet, faces paint the spec's classic colours`() {
        // So the golden tests, which have no AppearanceStore, replay the
        // desktop's classic samples exactly.
        assertEquals(PaletteScheme.CLASSIC, PaletteSchemes.active)
    }

    @Test
    fun `Even repaints every palette colour, slot for slot`() {
        assertEquals(50, PaletteEven.byId.size)
        Palette.byId.forEach { (id, c) ->
            assertEquals(id, PaletteEven.byId.getValue(id), PaletteScheme.EVEN.paint(c))
            assertEquals(id, c, PaletteScheme.CLASSIC.paint(c))
        }
        assertEquals(PaletteEven.byId.getValue("ember-2"), PaletteScheme.EVEN.steps("ember")[1])
    }

    @Test
    fun `a colour from outside the palette is left alone`() {
        val odd = Color(0xFF123456)
        assertEquals(odd, PaletteScheme.EVEN.paint(odd))
    }

    @Test
    fun `painting a binding repaints its pattern's own colours too`() {
        // Solid's own colour is ice-4; nothing is bound.
        val painted = PaletteScheme.EVEN.paint(Binding(Pattern.SOLID))
        assertEquals(PaletteEven.byId.getValue("ice-4"), painted.tint)
        val reactive = PaletteScheme.EVEN.paint(
            Binding(Pattern.REACTIVE, Palette.ICE_4, Params(loud = Palette.ICE_5, gain = 1.4f)),
        )
        assertEquals(PaletteEven.byId.getValue("ice-4"), reactive.color)
        assertEquals(PaletteEven.byId.getValue("ice-5"), reactive.merged.loud)
        assertEquals(1.4f, reactive.merged.gain)
    }

    @Test
    fun `Classic paints a binding as it is`() {
        val b = Binding(Pattern.PULSE, Palette.AMBER_4)
        assertSame(b, PaletteScheme.CLASSIC.paint(b))
    }
}
