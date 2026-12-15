package com.jarvis.client

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** [AtlasTriggers]: what an NFC tag or an automation app can make Atlas do (2026-12-12). */
class AtlasTriggersTest {
    @Test
    fun `the names and action strings are a promise to the owner's automations`() {
        // Renaming any of these breaks a tag or a Tasker task the owner set up.
        // Change this list only together with docs/PHONE-NFC-AND-AUTOMATION.md.
        assertEquals(
            mapOf(
                "talk" to "com.jarvis.client.action.START_VOICE",
                "live" to "com.jarvis.client.action.OPEN_LIVE",
                "note" to "com.jarvis.client.action.QUICK_NOTE",
                "brief" to "com.jarvis.client.action.ASK_BRIEF_ME",
                "missed" to "com.jarvis.client.action.ASK_WHAT_DID_I_MISS",
                "calendar" to "com.jarvis.client.action.OPEN_CALENDAR",
                "work" to "com.jarvis.client.action.OPEN_WORK",
            ),
            AtlasTriggers.ACTIONS,
        )
        assertEquals(AtlasTriggers.ACTIONS.keys, AtlasTriggers.WORDS.keys)
    }

    @Test
    fun `a tag's address maps to exactly one known action`() {
        assertEquals(MainActivity.ACTION_OPEN_LIVE, AtlasTriggers.actionFor("atlas://do/live"))
        assertEquals(MainActivity.ACTION_OPEN_LIVE, AtlasTriggers.actionFor(" ATLAS://DO/LIVE/ "))
        assertEquals(AppShortcuts.ACTION_ASK_BRIEF, AtlasTriggers.actionFor("atlas://do/brief"))
        for (name in AtlasTriggers.ACTIONS.keys) {
            assertEquals(name, AtlasTriggers.nameOf(AtlasTriggers.addressOf(name)))
        }
    }

    @Test
    fun `anything else does nothing`() {
        for (bad in listOf(
            null, "", "atlas://do/", "atlas://do/approve", "atlas://do/live?go=1",
            "atlas://do/live/extra", "atlas://elsewhere/live", "https://do/live",
            "atlas://do/talk#x", "atlas://do/" + "a".repeat(30), "atlas://do/../live",
        )) {
            assertNull("accepted: $bad", AtlasTriggers.actionFor(bad))
        }
    }

    @Test
    fun `no trigger approves, sends or starts Live`() {
        for (action in AtlasTriggers.ACTIONS.values) {
            assertFalse(action, action.contains("APPROVE"))
            assertFalse(action, action.contains("SEND"))
            assertFalse(action, action == InternalLaunch.OLD_APPROVE_ACTION)
        }
        assertFalse(AtlasTriggers.UNKNOWN.contains("Jarvis"))
        assertTrue(AtlasTriggers.WORDS.values.none { it.contains("Jarvis") })
    }

    @Test
    fun `a tag reaches the app through NFC only, never a web link`() {
        val manifest = SourceFile.read("jarvis-client/app/src/main/AndroidManifest.xml")
        assertTrue(manifest.contains("<action android:name=\"android.nfc.action.NDEF_DISCOVERED\" />"))
        assertTrue(manifest.contains("<data android:scheme=\"atlas\" android:host=\"do\" />"))
        assertFalse("a web page could fire it", Regex("VIEW[\\s\\S]{0,200}android:scheme=\"atlas\"").containsMatchIn(manifest))
        assertFalse("receiving a tag needs no NFC permission", manifest.contains("android.permission.NFC\""))
        val main = SourceFile.read("jarvis-client/app/src/main/java/com/jarvis/client/MainActivity.kt")
        assertTrue(main.contains("intent?.let { setIntent(fromNfcTag(it, announce = savedInstanceState == null)) }"))
        assertTrue(main.contains("val incoming = fromNfcTag(intent)"))
        assertTrue(main.contains("val action = AtlasTriggers.actionFor(intent.dataString)"))
        assertFalse("a tag must never carry this app's proof", main.substringAfter("private fun fromNfcTag").substringBefore("\n    }\n").contains("EXTRA_PROOF"))
    }
}
