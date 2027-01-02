package com.jarvis.client.offline

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.time.LocalTime

/**
 * Phone tools while the PC is off (2026-12-14): whole sentences only, honest
 * replies, and the Clock app's own limits said in words instead of a wrong ring.
 */
class PhoneToolsTest {

    private val morning = LocalTime.of(8, 0)
    private val evening = LocalTime.of(20, 0)

    private fun parse(text: String, now: LocalTime = morning) = PhoneTools.parse(text, now)

    @Test
    fun timersAreHeardInThePlainWaysPeopleSayThem() {
        val cases = mapOf(
            "set a timer for 10 minutes" to 600,
            "Set a timer for 10 minutes." to 600,
            "Hey Atlas, set a timer for 10 minutes" to 600,
            "please start a timer for 1 hour 30 minutes" to 5400,
            "timer for 90 seconds" to 90,
            "set a 5 minute timer" to 300,
            "set a 5-minute timer" to 300,
            "can you set a timer for half an hour" to 1800,
            "set a timer for an hour and a half" to 5400,
            "set a timer for ten minutes" to 600,
            "set a timer for twenty five minutes" to 1500,
            "set a timer for 1.5 hours" to 5400,
            "set a timer for 2 hours and 15 minutes please" to 8100,
        )
        for ((said, secs) in cases) {
            val a = parse(said)
            assertTrue(said, a is PhoneTools.Action.Timer)
            assertEquals(said, secs, (a as PhoneTools.Action.Timer).seconds)
        }
    }

    @Test
    fun aTimerKeepsTheOwnersLabelInTheirOwnCase() {
        val a = parse("set a timer for 12 minutes for Pasta") as PhoneTools.Action.Timer
        assertEquals(720, a.seconds)
        assertEquals("Pasta", a.label)
        val b = parse("set a 3 minute timer called tea") as PhoneTools.Action.Timer
        assertEquals("tea", b.label)
    }

    @Test
    fun aTimerOverADayIsRefusedNotTrimmed() {
        assertEquals(PhoneTools.Action.Refuse(PhoneTools.TOO_LONG), parse("set a timer for 2 days"))
        assertEquals(PhoneTools.Action.Refuse(PhoneTools.TOO_LONG), parse("remind me to water the plants in 3 days"))
    }

    @Test
    fun alarmsPickTheNextTimeAndSayWhichDay() {
        val a = parse("set an alarm for 7 am") as PhoneTools.Action.Alarm
        assertEquals(7, a.hour); assertEquals(0, a.minute); assertTrue(a.tomorrow)
        val b = parse("wake me up at 6:45", evening) as PhoneTools.Action.Alarm
        assertEquals(6, b.hour); assertEquals(45, b.minute); assertTrue(b.tomorrow)
        // No AM/PM: the next one to come. At 8 AM, "7" is 7 PM today.
        val c = parse("set an alarm for 7") as PhoneTools.Action.Alarm
        assertEquals(19, c.hour); assertFalse(c.tomorrow)
        val d = parse("set an alarm for 19:30") as PhoneTools.Action.Alarm
        assertEquals(19, d.hour); assertEquals(30, d.minute)
        val e = parse("set an alarm for noon") as PhoneTools.Action.Alarm
        assertEquals(12, e.hour)
        val f = parse("set an alarm for 6 am called gym") as PhoneTools.Action.Alarm
        assertEquals("gym", f.label)
        val g = parse("set an alarm for 12 am") as PhoneTools.Action.Alarm
        assertEquals(0, g.hour)
    }

    @Test
    fun theClockAppsTimeOfDayLimitIsSaidNotRungOnTheWrongDay() {
        // At 8 AM, "tomorrow at 9" would ring today at 9: refused.
        assertEquals(PhoneTools.Action.Refuse(PhoneTools.NOT_TOMORROW), parse("set an alarm for 9 am tomorrow"))
        // At 8 PM, "tomorrow at 7 am" is the next 7 AM: set.
        val ok = parse("set an alarm for tomorrow at 7 am", evening) as PhoneTools.Action.Alarm
        assertTrue(ok.tomorrow)
        // "today at 7 am" said at 8 AM has passed.
        assertEquals(PhoneTools.Action.Refuse(PhoneTools.PASSED_TODAY), parse("set an alarm for 7 am today"))
    }

    @Test
    fun remindersBecomeATimerOrAnAlarm() {
        val t = parse("remind me to put the pie in the oven in 10 minutes") as PhoneTools.Action.Timer
        assertEquals(600, t.seconds)
        assertEquals("put the pie in the oven", t.label)
        val t2 = parse("remind me in 20 minutes to call Mum") as PhoneTools.Action.Timer
        assertEquals(1200, t2.seconds)
        assertEquals("call Mum", t2.label)
        val a = parse("remind me to call the dentist at 5 pm") as PhoneTools.Action.Alarm
        assertEquals(17, a.hour); assertEquals("call the dentist", a.label)
        val a2 = parse("remind me at 3:30 pm to go to the shop") as PhoneTools.Action.Alarm
        assertEquals(15, a2.hour); assertEquals(30, a2.minute); assertEquals("go to the shop", a2.label)
        val a3 = parse("remind me tomorrow at 7 am to take the bins out", evening) as PhoneTools.Action.Alarm
        assertTrue(a3.tomorrow); assertEquals("take the bins out", a3.label)
        val a4 = parse("remind me to take the bins out tomorrow at 7 am", evening) as PhoneTools.Action.Alarm
        assertEquals(7, a4.hour); assertEquals("take the bins out", a4.label)
    }

    @Test
    fun notesKeepTheOwnersWords() {
        assertEquals(PhoneTools.Action.Note("Buy milk"), parse("take a note: Buy milk"))
        assertEquals(PhoneTools.Action.Note("the code is behind the clock"), parse("make a note that the code is behind the clock"))
        assertEquals(PhoneTools.Action.Note("Call Sam back"), parse("note: Call Sam back"))
        assertEquals(PhoneTools.Action.Note("oat milk"), parse("add oat milk to my notes"))
        assertEquals(PhoneTools.Action.Note("ideas for the garden"), parse("jot down ideas for the garden"))
        assertEquals(PhoneTools.Action.ListNotes, parse("show my phone notes"))
        assertEquals(PhoneTools.Action.ListNotes, parse("What notes are on this phone?"))
    }

    @Test
    fun ordinaryQuestionsAreNeverTaken() {
        for (said in listOf(
            "what's the weather",
            "how long is left on my timer",
            "cancel the timer",
            "what time is it",
            "remind me what we talked about",
            "remind me tomorrow to call mum",
            "set a timer",
            "tell me about alarm clocks",
            "why is my alarm not ringing",
            "remember that I like tea",
            "notes on the meeting please",
            "",
        )) {
            val a = parse(said)
            assertTrue("$said -> $a", a == null)
        }
        assertNull(PhoneTools.parse(null, morning))
    }

    @Test
    fun theRepliesSayTheClockAppWasAskedAndThePcDoesNotKnow() {
        val t = PhoneTools.timerSaid(600, "pasta")
        assertTrue(t.contains("Asked this phone's Clock app"))
        assertTrue(t.contains("for a 10-minute timer (\"pasta\")"))
        assertEquals("an 8-minute timer", PhoneTools.timerWords(480))
        assertEquals("a 1-hour 30-minute timer", PhoneTools.timerWords(5400))
        assertTrue(t.contains("your PC doesn't know"))
        assertEquals("7:05 AM", PhoneTools.clockWords(7, 5))
        assertEquals("12:00 PM", PhoneTools.clockWords(12, 0))
        assertEquals("12:30 AM", PhoneTools.clockWords(0, 30))
        assertEquals("1 hour 30 minutes", PhoneTools.durationWords(5400))
        assertTrue(PhoneTools.noteSaid("x", 1).contains("isn't in your PC's notes"))
        assertEquals(PhoneTools.NOTES_NONE, PhoneTools.notesListed(emptyList()))
    }

    @Test
    fun theSwitchShipsOnAndIsChangedOnlyByWholeSentences() {
        assertTrue(PhoneToolsSettings.DEFAULT_ENABLED)
        assertEquals(PhoneToolsCommand.Change.OFF, PhoneToolsCommand.command("turn off phone tools"))
        assertEquals(PhoneToolsCommand.Change.ON, PhoneToolsCommand.command("Hey Atlas, turn on phone tools please"))
        assertEquals(PhoneToolsCommand.Change.ASK, PhoneToolsCommand.command("are phone tools on?"))
        assertNull(PhoneToolsCommand.command("what phone tools do you have"))
    }

    @Test
    fun notesAreKeptInOnePrivateFileAndCapped() {
        val dir = java.nio.file.Files.createTempDirectory("phone-notes").toFile()
        try {
            val store = PhoneNotes(File(dir, PhoneNotes.FILE_NAME))
            assertEquals(1, store.add("one", 1L))
            assertEquals(2, store.add("two", 2L))
            assertEquals(listOf("one", "two"), PhoneNotes(File(dir, PhoneNotes.FILE_NAME)).all().map { it.text })
            assertEquals(1, store.remove(listOf(PhoneNotes.Note("one", 1L))))
            assertEquals(listOf("two"), store.all().map { it.text })
            repeat(PhoneNotes.MAX_NOTES - 1) { store.add("n$it", 10L + it) }
            assertNull(store.add("one too many", 999L))
            assertFalse(File(dir, PhoneNotes.FILE_NAME + ".part").exists())
        } finally {
            dir.deleteRecursively()
        }
    }

    @Test
    fun aDamagedNotesFileIsSetAsideNeverWrittenOver() {
        val dir = java.nio.file.Files.createTempDirectory("phone-notes").toFile()
        try {
            val file = File(dir, PhoneNotes.FILE_NAME)
            file.writeText("[{\"text\":\"the door")
            val store = PhoneNotes(file)
            assertEquals(1, store.add("new", 1L))
            assertEquals(listOf("new"), store.all().map { it.text })
            assertEquals("[{\"text\":\"the door", File(dir, "${PhoneNotes.FILE_NAME}.unreadable").readText())
            // A second damaged file never replaces the first.
            file.writeText("also broken")
            assertTrue(store.all().isEmpty())
            assertEquals("also broken", File(dir, "${PhoneNotes.FILE_NAME}.unreadable-2").readText())
            assertEquals("[{\"text\":\"the door", File(dir, "${PhoneNotes.FILE_NAME}.unreadable").readText())
        } finally {
            dir.deleteRecursively()
        }
    }

    @Test
    fun aGoodFileWrittenMeanwhileIsNotSetAside() {
        val dir = java.nio.file.Files.createTempDirectory("set-aside").toFile()
        try {
            val file = File(dir, "x.json").apply { writeText("good now") }
            assertTrue(SetAside.move(file, "was broken"))
            assertEquals("good now", file.readText())
        } finally {
            dir.deleteRecursively()
        }
    }

    @Test
    fun nothingInPhoneToolsCanReachTheNetwork() {
        var directory: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        val path = "jarvis-client/app/src/main/java/com/jarvis/client/offline"
        while (directory != null && !File(directory, path).isDirectory) directory = directory.parentFile
        val sources = File(requireNotNull(directory) { "$path not found" }, path)
        assertTrue(sources.listFiles().orEmpty().any { it.name == "PhoneTools.kt" })
        val forbidden = listOf("http://", "https://", "OkHttp", "TokenStore", "X-Jarvis-Client", "JarvisApi")
        for (file in sources.listFiles().orEmpty().filter { it.name.endsWith(".kt") }) {
            val text = file.readText()
            for (word in forbidden) assertFalse("${file.name} must contain no $word", text.contains(word))
        }
    }
}
