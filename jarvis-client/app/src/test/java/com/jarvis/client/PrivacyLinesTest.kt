package com.jarvis.client

import com.jarvis.client.cloud.CloudWords
import com.jarvis.client.cloud.PhoneOnlyCloud
import com.jarvis.client.offline.PhoneCan
import java.io.File
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Three privacy sentences that promised more than the phone does (audit of
 * 2026-12-31, corrected in batch 2): typed notes do go to the PC, "Cloud first"
 * sends with no card, and a pasted question can be offered to the cloud.
 * Pure JVM.
 */
class PrivacyLinesTest {

    @Test
    fun notesDoNotSayOnlyThisPhone() {
        val notes = PhoneCan.ALL.first { it.name == "Notes" }.note
        assertFalse(notes, notes.contains("only", ignoreCase = true))
        assertTrue(notes, notes.contains("your PC"))
    }

    @Test
    fun theCloudHelpDoesNotSayTypedOnly() {
        assertFalse(CloudWords.HELP.contains("just the question you typed"))
        assertTrue(CloudWords.HELP.contains("pasted"))
        assertTrue(CloudWords.HELP.contains("two hours"))
        assertFalse(CloudWords.SWITCH_ON.contains("Each question"))
    }

    @Test
    fun cloudFirstIsNeverAnsweredWithAPromiseOfACard() {
        assertTrue(PhoneOnlyCloud.ALREADY_FIRST.contains("no card"))
        val main = "jarvis-client/app/src/main/java/com/jarvis/client/JarvisRuntime.kt"
        var dir: File? = File("").absoluteFile
        while (dir != null && !File(dir, main).exists()) dir = dir.parentFile
        val runtime = File(dir, main).readText()
        val command = runtime.substring(runtime.indexOf("fun cloudBackupCommand("))
        assertTrue(command.substring(0, 2000).contains("ALREADY_FIRST"))
    }
}
