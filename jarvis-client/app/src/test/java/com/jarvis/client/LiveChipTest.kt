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
    ) = LiveChip.plan(link, activity, pending, locked, sdk)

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

    @Test
    fun waiting_is_orange_and_busy_is_blue_on_android_17() {
        // Android 17's fixed-meaning colours (2026-12-12): "caution" while a
        // card waits for the owner, "info" while Atlas is busy. Never green or red.
        assertEquals(LiveChip.Tone.CAUTION, plan(pending = 1)?.tone)
        assertEquals(LiveChip.Tone.CAUTION, plan(pending = 40)?.tone)
        assertEquals(LiveChip.Tone.CAUTION, plan(activity = Activity.WORKING, pending = 2)?.tone)
        assertEquals(LiveChip.Tone.INFO, plan(activity = Activity.THINKING)?.tone)
        assertEquals(LiveChip.Tone.INFO, plan(activity = Activity.WORKING)?.tone)
        assertEquals(
            listOf("SEMANTIC_STYLE_CAUTION", "SEMANTIC_STYLE_INFO"),
            LiveChip.Tone.entries.map { it.platformField },
        )
        assertEquals(37, LiveChip.SEMANTIC_SDK)
    }

    @Test
    fun the_colour_changes_no_words_and_is_skipped_on_older_android() {
        val chip = source(client + "java/com/jarvis/client/service/LiveChip.kt")
        assertTrue(chip.contains("if (sdk < SEMANTIC_SDK) return"))
        // The line is the notification's own text, wrapped - never new words.
        assertTrue(chip.contains("android.text.SpannableStringBuilder(line)"))
        assertTrue(chip.contains("colour(builder, notification, plan.tone)"))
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
        assertTrue(service.contains("LiveChip.plan(link, activity, pending, JarvisRuntime.notificationsLockedNow())"))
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
}
