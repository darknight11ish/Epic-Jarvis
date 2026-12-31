package com.jarvis.client

import com.jarvis.client.net.AppSettingRoute
import com.jarvis.client.ui.theme.StartupStyle
import org.junit.Assert.assertEquals
import org.junit.Test

class StartupStyleTest {
    @Test
    fun `holding the sky unless another was saved`() {
        assertEquals(StartupStyle.SKY, StartupStyle.byId(null))
        assertEquals(StartupStyle.SKY, StartupStyle.byId(""))
        assertEquals(StartupStyle.OFF, StartupStyle.byId("off"))
    }

    @Test
    fun `under a second`() = assert(StartupStyle.MS < 1000)

    @Test
    fun `asking reaches every choice`() {
        assertEquals(StartupStyle.entries.map { it.id }, AppSettingRoute.PHONE_KEYS["startup_animation"])
    }
}
