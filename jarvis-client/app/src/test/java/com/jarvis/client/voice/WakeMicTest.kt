package com.jarvis.client.voice

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** The wording for which microphone the wake word hears you on. */
class WakeMicTest {
    @Test
    fun namesTheCommonRoutes() {
        assertEquals("Hearing you on this phone's own microphone.", WakeMic.sentence(LiveAudioRoute.TYPE_BUILTIN_MIC))
        assertEquals("Hearing you on a Bluetooth headset's microphone.", WakeMic.sentence(LiveAudioRoute.TYPE_BLUETOOTH_SCO))
        assertEquals("Hearing you on a Bluetooth headset's microphone.", WakeMic.sentence(LiveAudioRoute.TYPE_BLE_HEADSET))
        assertEquals("Hearing you on the headset plugged into the phone.", WakeMic.sentence(LiveAudioRoute.TYPE_USB_HEADSET))
    }

    @Test
    fun saysNothingUntilAndroidHasChosen() {
        assertNull(WakeMic.sentence(null))
    }

    @Test
    fun anUnknownTypeIsShownNotHidden() {
        assertEquals("Hearing you on a microphone Android did not name (type 99).", WakeMic.sentence(99))
    }
}
