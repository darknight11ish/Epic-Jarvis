package com.jarvis.client

import com.jarvis.client.data.FontPref
import com.jarvis.client.net.AppSettingRoute
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Test

/** The Font setting (2026-12-22): the PC's three words, this phone's two fonts. */
class FontChoiceTest {
    @Test
    fun thePcsWordsBecomeThisPhonesFonts() {
        assertEquals(FontPref.STANDARD, FontPref.byId("atlas"))
        assertEquals(FontPref.STANDARD, FontPref.byId("system"))
        assertEquals(FontPref.EASY, FontPref.byId("easy"))
        assertEquals(FontPref.STANDARD, FontPref.byId(null))
    }

    @Test
    fun aFontAskedForInChatIsUnderstood() {
        for (value in listOf("atlas", "system", "easy")) {
            assertNotNull(AppSettingRoute.fromRoute("""{"app_setting":{"key":"text_font","value":"$value"}}"""))
        }
    }
}
