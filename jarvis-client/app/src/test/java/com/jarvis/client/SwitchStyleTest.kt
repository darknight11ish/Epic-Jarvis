package com.jarvis.client

import com.jarvis.client.data.SwitchStylePref
import com.jarvis.client.net.AppSettingRoute
import com.jarvis.client.ui.theme.SwitchEffect
import com.jarvis.client.ui.theme.SwitchStyle
import com.jarvis.client.ui.theme.switchEffect
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** How switches move (2026-12-20): the choice, the rule, and the chat route. */
class SwitchStyleTest {
    private fun effect(style: SwitchStyle, big: Boolean, on: Boolean, still: Boolean = false) =
        switchEffect(style, big, on, still)

    @Test
    fun byImportance_bigChargesOnlyWhenTurnedOn_everydayIsADrop() {
        assertEquals(SwitchEffect.CHARGE, effect(SwitchStyle.IMPORTANCE, big = true, on = true))
        assertEquals(SwitchEffect.PLAIN, effect(SwitchStyle.IMPORTANCE, big = true, on = false))
        assertEquals(SwitchEffect.DROP, effect(SwitchStyle.IMPORTANCE, big = false, on = true))
        assertEquals(SwitchEffect.DROP, effect(SwitchStyle.IMPORTANCE, big = false, on = false))
    }

    @Test
    fun theOtherChoicesApplyToEverySwitch() {
        for (big in listOf(true, false)) {
            assertEquals(SwitchEffect.CHARGE, effect(SwitchStyle.CHARGE, big, on = true))
            assertEquals(SwitchEffect.PLAIN, effect(SwitchStyle.CHARGE, big, on = false))
            assertEquals(SwitchEffect.DROP, effect(SwitchStyle.DROP, big, on = true))
            assertEquals(SwitchEffect.PLAIN, effect(SwitchStyle.PLAIN, big, on = true))
        }
    }

    @Test
    fun removeAnimationsBeatsEveryChoice() {
        for (style in SwitchStyle.entries) {
            assertEquals(SwitchEffect.NONE, effect(style, big = true, on = true, still = true))
        }
    }

    @Test
    fun theSavedNamesMatchTheThemesAndTheChatRoute() {
        assertEquals(SwitchStyle.entries.map { it.name }, SwitchStylePref.entries.map { it.name })
        assertEquals(SwitchStylePref.IMPORTANCE, SwitchStylePref.byId(null))
        assertEquals(SwitchStylePref.IMPORTANCE, SwitchStylePref.byId("sparkly"))
        for (pref in SwitchStylePref.entries) {
            val header = """{"app_setting":{"key":"toggle_style","value":"${pref.id}"}}"""
            assertEquals(pref.id, AppSettingRoute.fromRoute(header)?.value)
        }
        assertNull(AppSettingRoute.fromRoute("""{"app_setting":{"key":"toggle_style","value":"on"}}"""))
    }
}
