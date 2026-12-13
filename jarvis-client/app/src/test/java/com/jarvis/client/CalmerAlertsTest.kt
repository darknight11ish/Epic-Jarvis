package com.jarvis.client

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Calmer phone alerts (2026-12-12). Three notices that were louder than the
 * code meant them to be: a finished task, the approvals summary and the
 * "Coming up soon" nudge. These read the source, because a channel's
 * importance and a builder's flags are not reachable from a JVM test.
 */
class CalmerAlertsTest {
    private val app = SourceFile.read("jarvis-client/app/src/main/java/com/jarvis/client/JarvisApp.kt")
    private val schedule = SourceFile.read(
        "jarvis-client/app/src/main/java/com/jarvis/client/service/ScheduleNotifier.kt",
    )
    private val approvals = SourceFile.read(
        "jarvis-client/app/src/main/java/com/jarvis/client/service/ApprovalNotifier.kt",
    )
    private val nudge = SourceFile.read(
        "jarvis-client/app/src/main/java/com/jarvis/client/service/UpcomingNudge.kt",
    )

    @Test
    fun `a finished task posts on its own LOW channel, not the reminders one`() {
        assertTrue(schedule.contains("NotificationCompat.Builder(context, JOB_DONE_CHANNEL_ID)"))
        val made = app.substringAfter("ScheduleNotifier.JOB_DONE_CHANNEL_ID,").substringBefore("},")
        assertTrue(made, made.contains("NotificationManager.IMPORTANCE_LOW"))
        assertTrue(made, made.contains("channel_jobs_done_desc"))
    }

    @Test
    fun `the approvals summary never buzzes on its own`() {
        val summary = approvals.substringAfter("private fun summary(").substringBefore(".build()")
        assertTrue(summary, summary.contains(".setOnlyAlertOnce(true)"))
        assertTrue(summary, summary.contains("GROUP_ALERT_CHILDREN"))
    }

    @Test
    fun `the coming-up nudge is quiet, opens the app and hides its words when locked`() {
        assertTrue(nudge.contains("NotificationManager.IMPORTANCE_LOW"))
        assertFalse(nudge.contains("IMPORTANCE_DEFAULT"))
        assertTrue(nudge.contains("deleteNotificationChannel(UpcomingNudge.OLD_CHANNEL)"))
        assertTrue(nudge.contains("channel_upcoming_desc"))
        assertTrue(nudge.contains(".setContentIntent(open)"))
        assertTrue(nudge.contains(".setAutoCancel(true)"))
        assertTrue(nudge.contains(".setPublicVersion(locked)"))
        assertFalse("the app's own icon, not Android's", nudge.contains("android.R.drawable"))
    }
}
