package com.jarvis.client

import com.jarvis.client.service.LiveChip
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The live chip (2026-12-06): WHEN Atlas asks Android to show its link
 * notification as a status-bar chip, and that nothing private can be in it.
 *
 * Pure Kotlin on purpose, like ApprovalNotificationPolicyTest: the rules must
 * not depend on a phone, a notification shade or an Android 16 emulator.
 * What this file does NOT prove - that Android really promotes the
 * notification, and how it looks on the owner's Pixel 11 - needs the phone, and
 * the record says so (docs/ARCHITECTURE.md section 8).
 */
class LiveChipTest {

    private val android16 = LiveChip.MIN_SDK

    private fun plan(
        link: LinkState = LinkState.CONNECTED,
        activity: Activity = Activity.IDLE,
        pending: Int = 0,
        locked: Boolean = false,
        sdk: Int = android16,
        jobs: LiveChip.JobsNow? = null,
    ) = LiveChip.plan(link, activity, pending, locked, sdk, jobs)

    private fun job(id: String, state: String, progress: Float? = null, label: String = "Tax return 2026.pdf") =
        com.jarvis.client.net.JobRecord(id = id, label = label, state = state, progress = progress)

    @Test
    fun an_idle_connected_phone_gets_no_chip() {
        assertNull(plan())
    }

    @Test
    fun a_waiting_card_asks_for_a_chip_with_the_count() {
        assertEquals("1 waiting", plan(pending = 1)?.chipText)
        assertEquals("4 waiting", plan(pending = 4)?.chipText)
    }

    @Test
    fun a_big_count_stays_inside_the_narrow_chip() {
        val text = plan(pending = 57)?.chipText
        assertEquals("9+ waiting", text)
        assertTrue(text!!.length <= LiveChip.MAX_CHIP_CHARS)
    }

    @Test
    fun thinking_and_working_ask_for_a_chip() {
        assertEquals("Thinking", plan(activity = Activity.THINKING)?.chipText)
        assertEquals("Working", plan(activity = Activity.WORKING)?.chipText)
    }

    @Test
    fun a_waiting_card_wins_over_what_atlas_is_doing() {
        assertEquals("2 waiting", plan(activity = Activity.WORKING, pending = 2)?.chipText)
    }

    @Test
    fun the_owners_own_turns_and_standstills_get_no_chip() {
        for (a in listOf(Activity.IDLE, Activity.LISTENING, Activity.SPEAKING, Activity.PAUSED, Activity.ERROR)) {
            assertNull("$a must not ask for a chip", plan(activity = a))
        }
    }

    @Test
    fun a_broken_link_gets_no_chip_even_with_cards_waiting() {
        for (l in listOf(LinkState.OFFLINE, LinkState.RECONNECTING)) {
            assertNull(plan(link = l, pending = 3, activity = Activity.WORKING))
        }
    }

    @Test
    fun a_redacted_phone_never_gets_a_chip() {
        // App lock, hidden memory/history, or a phone with no secure lock
        // screen: the same floor every other notifier has.
        assertNull(plan(locked = true, pending = 3))
        assertNull(plan(locked = true, activity = Activity.WORKING))
    }

    @Test
    fun a_phone_older_than_android_16_never_gets_a_chip() {
        assertNull(plan(sdk = android16 - 1, pending = 3))
        assertNotNull(plan(sdk = android16, pending = 3))
        assertNotNull(plan(sdk = android16 + 1, pending = 3))
    }

    @Test
    fun the_chip_words_are_a_small_fixed_set_and_carry_no_card_text() {
        val allowed = Regex("^(\\d waiting|9\\+ waiting|Thinking|Working)$")
        val all = buildList {
            for (p in 0..30) for (a in Activity.values()) {
                plan(activity = a, pending = p)?.let { add(it.chipText) }
            }
        }
        assertTrue(all.isNotEmpty())
        for (text in all) {
            assertTrue("unexpected chip text: $text", allowed.matches(text))
            assertTrue(text.length <= LiveChip.MAX_CHIP_CHARS)
        }
    }

    // ---- source pins: the parts a pure test cannot reach ----------------------

    private fun source(path: String): String =
        generateSequence(File("").absoluteFile) { it.parentFile }
            .map { File(it, path) }
            .first { it.isFile }
            .readText()

    private val client = "jarvis-client/app/src/main/"

    @Test
    fun the_link_service_asks_the_chip_rules_with_the_phones_redaction_answer() {
        val service = source(client + "java/com/jarvis/client/service/EventService.kt")
        assertTrue(service.contains("LiveChip.plan(link, activity, pending, JarvisRuntime.notificationsLockedNow(), jobs = jobs)"))
        // The chip upgrades the one notification the service already starts in the
        // foreground; it is applied once, to that notification.
        assertEquals(1, Regex("LiveChip\\.apply\\(").findAll(service).count())
    }

    @Test
    fun a_missing_android_method_or_a_failure_leaves_the_plain_notification() {
        val chip = source(client + "java/com/jarvis/client/service/LiveChip.kt")
        assertTrue(chip.contains("catch (e: Throwable)"))
        assertTrue(chip.contains("\n            notification\n"))
    }

    @Test
    fun the_chip_file_posts_nothing_and_adds_no_action() {
        val chip = source(client + "java/com/jarvis/client/service/LiveChip.kt")
        val code = chip.lines().filterNot { it.trimStart().startsWith("*") || it.trimStart().startsWith("//") || it.trimStart().startsWith("/*") }
            .joinToString("\n")
        assertFalse(code.contains(".notify("))
        assertFalse(code.contains("addAction"))
        assertFalse(code.contains("PendingIntent"))
        assertFalse(code.contains("setColorized"))
        assertFalse(code.contains("setCustomContentView"))
    }

    @Test
    fun the_manifest_asks_for_the_non_runtime_promoted_notifications_permission() {
        val manifest = source(client + "AndroidManifest.xml")
        assertTrue(manifest.contains("android.permission.POST_PROMOTED_NOTIFICATIONS"))
    }

    // ---- live job progress (2026-12-12) ---------------------------------------

    @Test
    fun only_running_jobs_count_and_queued_or_ended_ones_do_not() {
        assertNull(LiveChip.jobsNow(emptyList()))
        assertNull(LiveChip.jobsNow(listOf(job("a", "queued"), job("b", "done"), job("c", "failed"))))
        assertEquals(LiveChip.JobsNow(2, null), LiveChip.jobsNow(listOf(job("a", "running", 0.4f), job("b", "running", 0.9f), job("c", "queued"))))
    }

    @Test
    fun one_running_job_shows_its_percent_when_the_pc_sends_one() {
        assertEquals(LiveChip.JobsNow(1, 40), LiveChip.jobsNow(listOf(job("a", "running", 0.4f))))
        assertEquals(LiveChip.JobsNow(1, null), LiveChip.jobsNow(listOf(job("a", "running"))))
        // Out of range or nonsense from the PC stays inside 0..100, or is dropped.
        assertEquals(100, LiveChip.jobsNow(listOf(job("a", "running", 3f)))?.percent)
        assertEquals(0, LiveChip.jobsNow(listOf(job("a", "running", -1f)))?.percent)
        assertNull(LiveChip.jobsNow(listOf(job("a", "running", Float.NaN)))?.percent)
    }

    @Test
    fun the_line_and_the_chip_say_a_count_and_a_percent_only() {
        assertEquals("1 job running, 40% done", LiveChip.jobsLine(LiveChip.JobsNow(1, 40)))
        assertEquals("1 job running", LiveChip.jobsLine(LiveChip.JobsNow(1, null)))
        assertEquals("3 jobs running", LiveChip.jobsLine(LiveChip.JobsNow(3, null)))
        assertEquals("Job 40%", LiveChip.jobsChip(LiveChip.JobsNow(1, 40)))
        assertEquals("1 job", LiveChip.jobsChip(LiveChip.JobsNow(1, null)))
        assertEquals("3 jobs", LiveChip.jobsChip(LiveChip.JobsNow(3, null)))
        assertEquals("9+ jobs", LiveChip.jobsChip(LiveChip.JobsNow(40, null)))
        for (n in 1..60) for (p in listOf(null, 0, 7, 100)) {
            val now = LiveChip.JobsNow(n, if (n == 1) p else null)
            val chip = LiveChip.jobsChip(now)
            assertTrue("chip too long: $chip", chip.length <= LiveChip.MAX_CHIP_CHARS)
            assertFalse(chip.contains("Tax") || LiveChip.jobsLine(now).contains("Tax"))
        }
    }

    @Test
    fun a_job_comes_after_a_waiting_card_and_before_thinking_or_working() {
        val one = LiveChip.JobsNow(1, 40)
        assertEquals("2 waiting", plan(pending = 2, jobs = one)?.chipText)
        assertEquals("Job 40%", plan(activity = Activity.WORKING, jobs = one)?.chipText)
        assertEquals("Job 40%", plan(jobs = one)?.chipText)
    }

    @Test
    fun a_job_gets_no_chip_on_a_redacted_phone_an_old_phone_or_a_broken_link() {
        val one = LiveChip.JobsNow(1, 40)
        assertNull(plan(locked = true, jobs = one))
        assertNull(plan(sdk = android16 - 1, jobs = one))
        assertNull(plan(link = LinkState.RECONNECTING, jobs = one))
    }

    @Test
    fun the_link_service_follows_the_job_list_and_posts_only_on_a_change() {
        val service = source(client + "java/com/jarvis/client/service/EventService.kt")
        assertTrue(service.contains("JarvisRuntime.jobs,"))
        assertTrue(service.contains("LiveChip.jobsNow(jobs)"))
        assertTrue(service.contains(".distinctUntilChanged()"))
        assertTrue(service.contains("LiveChip.jobsLine(jobsShown)"))
        assertTrue(service.contains("setProgress(100, jobsShown.percent ?: 0, jobsShown.percent == null)"))
        // Never the job's own words.
        assertFalse(service.contains(".label"))
    }

    @Test
    fun a_running_job_the_phone_has_not_listed_rereads_the_list_and_makes_no_row() {
        val runtime = source(client + "java/com/jarvis/client/JarvisRuntime.kt")
        val start = runtime.indexOf("private fun onJobEvent(")
        val body = runtime.substring(start, runtime.indexOf("\n    }\n", start))
        assertTrue(body.contains("rereadJobsOnce()"))
        assertTrue(runtime.contains("jobsRereading.compareAndSet(false, true)"))
        assertTrue(runtime.contains("api.jobs().onOk { _jobs.value = it }"))
    }
}
