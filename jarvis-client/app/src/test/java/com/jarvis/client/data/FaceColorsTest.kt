package com.jarvis.client.data

import com.jarvis.client.FaceState
import com.jarvis.client.face.Bindings
import com.jarvis.client.face.Palette
import org.junit.Assert.assertEquals
import org.junit.Test

class FaceColorsTest {
    private fun with(state: FaceState, colorId: String, from: Bindings = Bindings.DEFAULTS) =
        Bindings(
            from.byState +
                (state to from.byState.getValue(state).copy(color = Palette.byId.getValue(colorId))),
        )

    @Test
    fun aFaceKeepsItsOwnColorsAndANewOneStartsFromTodays() {
        val today = with(FaceState.IDLE, "verdant-3")
        val (s1, owl) = FaceColors.swap(
            FaceColors.Store(null, emptyMap()), "axolotl", "owl",
            FaceColors.Colors(today, unsent = false),
        )
        assertEquals(today, owl.bindings)
        val purple = with(FaceState.IDLE, "violet-3", owl.bindings)
        val (s2, axolotl) = FaceColors.swap(s1, "owl", "axolotl", FaceColors.Colors(purple, unsent = true))
        assertEquals(today, axolotl.bindings)
        val (s3, owlAgain) = FaceColors.swap(s2, "axolotl", "owl", axolotl)
        assertEquals(purple, owlAgain.bindings)
        // An edit the PC has not had yet is still waiting for it.
        assertEquals(true, owlAgain.unsent)
        val (_, cat) = FaceColors.swap(s3, "owl", "cat", owlAgain)
        assertEquals(today, cat.bindings)
        assertEquals(false, cat.unsent)
    }

    @Test
    fun theWaitingAndErrorColorsAreTheSameOnEveryFace() {
        val (s1, owl) = FaceColors.swap(
            FaceColors.Store(null, emptyMap()), "axolotl", "owl",
            FaceColors.Colors(Bindings.DEFAULTS, unsent = false),
        )
        val changed = with(FaceState.APPROVAL, "verdant-3", owl.bindings)
        val (_, back) = FaceColors.swap(s1, "owl", "axolotl", FaceColors.Colors(changed, unsent = false))
        assertEquals(changed.byState[FaceState.APPROVAL], back.bindings.byState[FaceState.APPROVAL])
    }
}
