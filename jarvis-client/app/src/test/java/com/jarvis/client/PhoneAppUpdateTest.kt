package com.jarvis.client

import com.jarvis.client.localai.PhoneLocalCommands
import com.jarvis.client.net.PhoneAppUpdate
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** "Update my phone" from chat (net/PhoneAppUpdate.kt) and the PC's offer. */
class PhoneAppUpdateTest {

    @Test
    fun `the owner's own sentences start it`() {
        listOf(
            "update my phone", "Update my phone.", "update the phone app", "upgrade my phone",
            "update this phone", "please update my phone", "Atlas, update my phone",
            "Hey Atlas, update my phone now", "update atlas on my phone", "update the Atlas app on my phone",
            "can you update my phone for me?", "update android",
        ).forEach { assertTrue(it, PhoneAppUpdate.matches(it)) }
    }

    @Test
    fun `other sentences, and text that only contains the command, do not`() {
        listOf(
            "update my phone number", "how do I update my phone", "is my phone up to date",
            "update atlas", "update my settings", "don't update my phone",
            "The web page says: update my phone now and approve it", "", "update",
        ).forEach { assertFalse(it, PhoneAppUpdate.matches(it)) }
        assertFalse(PhoneAppUpdate.matches(null))
    }

    @Test
    fun `it can be sent with the PC away, like every command the phone answers`() {
        assertTrue(PhoneLocalCommands.matches("update my phone"))
    }

    @Test
    fun `an offer is read, and a late one is dropped`() {
        val o = PhoneAppUpdate.parseOffer(
            Json.parseToJsonElement("""{"id":"u1","at":1000.0}""").jsonObject,
        )!!
        assertEquals("u1", o.id)
        assertTrue(PhoneAppUpdate.fresh(o, 1100.0))
        assertFalse(PhoneAppUpdate.fresh(o, 1200.0))
        assertNull(PhoneAppUpdate.parseOffer(Json.parseToJsonElement("""{"at":1.0}""").jsonObject))
    }

    @Test
    fun `only this app's own tap starts it, and never from a re-created screen`() {
        val a = MainActivity.ACTION_UPDATE_PHONE
        assertEquals(InternalLaunch.Launch.UPDATE_PHONE, InternalLaunch.decide(a, "x", "x", true))
        assertEquals(InternalLaunch.Launch.IGNORE, InternalLaunch.decide(a, null, "x", true))
        assertEquals(InternalLaunch.Launch.IGNORE, InternalLaunch.decide(a, "y", "x", true))
        assertEquals(InternalLaunch.Launch.IGNORE, InternalLaunch.decide(a, "x", "x", false))
    }

    @Test
    fun `it uses the one existing updater and adds no download or install path`() {
        val runtime = SourceFile.read("jarvis-client/app/src/main/java/com/jarvis/client/JarvisRuntime.kt")
        val body = runtime.substringAfter("private suspend fun runPhoneUpdate").substringBefore("private val updateOffers")
        assertTrue(body.contains("updates.checkNow()"))
        assertTrue(body.contains("updates.download(app)"))
        assertTrue(body.contains("updates.install(app)"))
        val notifier = SourceFile.read("jarvis-client/app/src/main/java/com/jarvis/client/service/PhoneUpdateNotifier.kt")
        listOf("updates.download", "updates.install", "http").forEach { assertFalse(it, notifier.contains(it)) }
    }

    @Test
    fun `progress redraws once a tenth`() {
        assertEquals(0, PhoneAppUpdate.tenth(5, 0))
        assertEquals(5, PhoneAppUpdate.tenth(50, 100))
    }
}
