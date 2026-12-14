package com.jarvis.client.net

import com.jarvis.client.SourceFile
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** [NotificationReply]: replying to Atlas from a finished job's notice (2026-12-12). */
class NotificationReplyTest {
    @Test
    fun `blank replies send nothing and long ones are capped`() {
        assertNull(NotificationReply.clean(null))
        assertNull(NotificationReply.clean("   \n "))
        assertEquals("email it to me", NotificationReply.clean("  email it to me \n"))
        val long = "a".repeat(NotificationReply.MAX_CHARS + 50)
        assertEquals(NotificationReply.MAX_CHARS, NotificationReply.clean(long)!!.length)
    }

    @Test
    fun `a short reply is typed and a long one counts as pasted, the careful direction`() {
        assertEquals(Provenance.TYPED, NotificationReply.provenance("thanks, send it"))
        assertEquals(Provenance.TYPED, NotificationReply.provenance("a".repeat(Provenance.PASTE_CHARS)))
        assertEquals(Provenance.PASTED, NotificationReply.provenance("a".repeat(Provenance.PASTE_CHARS + 1)))
    }

    @Test
    fun `the context names the notice's title only, and is absent without one`() {
        val c = NotificationReply.context("Read the repo: done")!!
        assertTrue(c.contains("Read the repo: done"))
        assertNull(NotificationReply.context(null))
        assertNull(NotificationReply.context("  "))
        assertTrue(NotificationReply.context("x".repeat(500))!!.length < 200)
    }

    @Test
    fun `it is never offered on a hidden notice, and never sent while anything is locked`() {
        assertTrue(NotificationReply.offered(notificationsHidden = false))
        assertFalse(NotificationReply.offered(notificationsHidden = true))
        assertTrue(NotificationReply.sendable(phoneLocked = false, appLocked = false, notificationsHidden = false))
        assertFalse(NotificationReply.sendable(phoneLocked = true, appLocked = false, notificationsHidden = false))
        assertFalse(NotificationReply.sendable(phoneLocked = false, appLocked = true, notificationsHidden = false))
        assertFalse(NotificationReply.sendable(phoneLocked = false, appLocked = false, notificationsHidden = true))
    }

    @Test
    fun `the words say Atlas and never promise the answer on the notice`() {
        for (line in listOf(
            NotificationReply.SENT, NotificationReply.QUEUED, NotificationReply.OFFLINE,
            NotificationReply.FAILED, NotificationReply.LOCKED, NotificationReply.EMPTY,
            NotificationReply.HINT,
        )) {
            assertFalse("says Jarvis: $line", line.contains("Jarvis"))
        }
        assertTrue(NotificationReply.SENT.contains("in the app"))
    }

    @Test
    fun `the Reply button is wired end to end and needs the phone unlocked`() {
        val notifier = SourceFile.read(
            "jarvis-client/app/src/main/java/com/jarvis/client/service/ScheduleNotifier.kt",
        )
        assertTrue(notifier.contains("if (JarvisRuntime.notificationReplyOffered()) addAction(replyAction(context, tag, title))"))
        assertTrue("the button runs before an unlock", notifier.contains(".setAuthenticationRequired(true)"))
        assertTrue(notifier.contains(".setAllowGeneratedReplies(false)"))
        assertTrue(notifier.contains("Intent(context, EventService::class.java)\n            .setAction(EventService.ACTION_REPLY)"))
        val service = SourceFile.read(
            "jarvis-client/app/src/main/java/com/jarvis/client/service/EventService.kt",
        )
        assertTrue(service.contains("if (intent?.action == ACTION_REPLY) {"))
        assertTrue(service.contains("JarvisRuntime.replyFromNotification(text, title, live)"))
        assertTrue("the notice is not updated after a reply", service.contains("ScheduleNotifier.postReplyOutcome("))
        val runtime = SourceFile.read("jarvis-client/app/src/main/java/com/jarvis/client/JarvisRuntime.kt")
        assertTrue(runtime.contains("if (!reply.sendable(screenLocked(), appLocked, notificationsLockedNow())) return reply.LOCKED"))
        assertTrue("a reply would cut off an answer", runtime.contains("if (chat.streaming.value) {"))
        assertTrue(runtime.contains("sendTypedChat(words, provenance = provenance, shared = reply.context(title))"))
    }
}
