package com.jarvis.client.offline

import com.jarvis.client.localai.LocalAiFlagStore
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The phone's Offline switch (offline/PhoneOffline.kt). */
class PhoneOfflineTest {

    private class Memory : LocalAiFlagStore {
        val values = mutableMapOf<String, Boolean>()
        override fun readBoolean(key: String, fallback: Boolean) = values[key] ?: fallback
        override fun writeBoolean(key: String, value: Boolean) { values[key] = value }
    }

    @Test
    fun offIsTheStartingPositionAndItIsStoredOnThePhone() {
        val store = Memory()
        val settings = PhoneOffline.Settings(store)
        assertFalse("a phone with a PC changes nothing until the owner turns it on", settings.on)
        settings.setOn(true)
        assertTrue(settings.on)
        assertEquals(true, store.values[PhoneOffline.Settings.KEY])
    }

    @Test
    fun withOfflineOnOnlyTheOwnersYesForThatSameJobGoes() {
        for (use in PhoneOffline.Use.entries) {
            assertTrue("off: everything goes", PhoneOffline.allows(false, use, null))
            assertFalse("on: nothing goes without a yes", PhoneOffline.allows(true, use, null))
        }
        val download = PhoneOffline.Pass(PhoneOffline.Use.MODEL_DOWNLOAD)
        assertTrue(PhoneOffline.allows(true, PhoneOffline.Use.MODEL_DOWNLOAD, download))
        assertFalse("a download's yes is not an update's", PhoneOffline.allows(true, PhoneOffline.Use.UPDATE, download))
        assertFalse(
            "the cloud is never allowed once",
            PhoneOffline.allows(true, PhoneOffline.Use.CLOUD, PhoneOffline.Pass(PhoneOffline.Use.CLOUD)),
        )
        assertFalse(PhoneOffline.Use.CLOUD.mayAllowOnce)
    }

    @Test
    fun aRefusedRequestSaysWhyInPlainWords() {
        val refused = PhoneOffline.Refused(PhoneOffline.Use.MODEL_DOWNLOAD)
        assertTrue(refused is java.io.IOException)
        assertEquals("Offline is on, so Atlas did not use the internet for this one download.", refused.message)
        assertTrue(PhoneOfflineWords.ask(PhoneOffline.Use.UPDATE).startsWith("Offline is on. Allow "))
    }

    @Test
    fun theChatCommandAlwaysNamesThePhone() {
        assertEquals(PhoneOfflineCommand.Change.ON, PhoneOfflineCommand.command("Turn on phone offline."))
        assertEquals(PhoneOfflineCommand.Change.ON, PhoneOfflineCommand.command("go offline on this phone"))
        assertEquals(PhoneOfflineCommand.Change.OFF, PhoneOfflineCommand.command("turn off offline on my phone"))
        assertEquals(PhoneOfflineCommand.Change.ASK, PhoneOfflineCommand.command("Is phone offline on?"))
        assertEquals(PhoneOfflineCommand.Change.ON, PhoneOfflineCommand.command("turn on the phone\u2019s offline switch"))
        // The PC has its own offline mode: these are the owner's words for THAT one.
        assertNull(PhoneOfflineCommand.command("turn on offline mode"))
        assertNull(PhoneOfflineCommand.command("go offline"))
        assertNull(PhoneOfflineCommand.command(""))
        assertNull(PhoneOfflineCommand.command(null))
    }

    private val main = File("src/main/java/com/jarvis/client")

    private fun sources(): Sequence<File> = main.walkTopDown().filter { it.isFile && it.extension == "kt" }

    /** The guard on every internet client: a new one that skips it fails here. */
    @Test
    fun everyInternetClientCarriesTheGuard() {
        val builders = mutableListOf<String>()
        for (file in sources()) {
            val text = file.readText()
            var at = text.indexOf("OkHttpClient.Builder()")
            while (at >= 0) {
                val chain = text.substring(at, text.indexOf(".build()", at).also { assertTrue(it > 0) })
                val name = file.relativeTo(main).path
                builders += name
                // The PC link goes straight between the owner's own devices.
                if (name != "net/JarvisApi.kt".replace('/', File.separatorChar)) {
                    assertTrue(
                        "$name builds an internet client without the Offline guard",
                        chain.contains(".addNetworkInterceptor(PhoneOfflineAndroid.guard(PhoneOffline.Use."),
                    )
                    // A network interceptor runs only after DNS and the connection,
                    // so the same guard also runs before them.
                    assertTrue(
                        "$name must also refuse before connecting",
                        chain.contains(".addInterceptor(PhoneOfflineAndroid.guard(PhoneOffline.Use."),
                    )
                }
                at = text.indexOf("OkHttpClient.Builder()", at + 1)
            }
            for (other in listOf("HttpURLConnection", ".openConnection(", ".openStream(", "HttpsURLConnection")) {
                assertFalse("${file.name} opens a connection the guard cannot see: $other", text.contains(other))
            }
        }
        assertEquals("the five clients this was written for", 5, builders.size)
    }

    @Test
    fun eachJobCarriesItsOwnYesAndTheCloudIsNeverOffered() {
        val dl = File(main, "modeldl/ModelDownloadAndroid.kt").readText()
        assertEquals("the check, the download, a dropped download's resume and the speech model's file", 4, Regex("(?<!Builder)\\.offlinePass\\(").findAll(dl).count())
        assertTrue(dl.contains("PhoneOfflineAndroid.takeNext(PhoneOffline.Use.MODEL_DOWNLOAD)"))

        val up = File(main, "platform/UpdateChecker.kt").readText()
        assertEquals("the check, its notes and the manifest", 3, Regex("(?<!Builder)\\.offlinePass\\(\\)").findAll(up).count())
        assertTrue("and the file itself", up.contains("offlinePass = pass,"))
        assertTrue(File(main, "update/ResumingDownload.kt").readText().contains(".tag(com.jarvis.client.offline.PhoneOffline.Pass::class.java, offlinePass)"))

        val rt = File(main, "JarvisRuntime.kt").readText()
        val offer = rt.substringAfter("private fun cloudMayOffer(").substringBefore("PhoneCloudPolicy.offer(")
        assertTrue(offer.contains("PhoneOfflineAndroid.isOn(app)) return null"))
        assertTrue("the switch is known before any client connects", rt.contains("PhoneOfflineAndroid.remember(app)"))
        assertTrue("and it can be changed in chat", rt.contains("PhoneOfflineCommand.command(text)?.let { return phoneOfflineCommand(it) }"))

        val settings = File(main, "ui/screens/SettingsScreen.kt").readText()
        assertTrue("the switch is in Settings", settings.contains("com.jarvis.client.offline.PhoneOfflineSection()"))
    }
}
