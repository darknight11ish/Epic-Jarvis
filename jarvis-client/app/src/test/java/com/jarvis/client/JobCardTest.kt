package com.jarvis.client

import com.jarvis.client.data.Look
import com.jarvis.client.net.ActivityPanel.NowItem
import com.jarvis.client.net.AppSettingRoute
import com.jarvis.client.net.JobCard
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Job cards under answers (2026-12-19): on by default since 2026-12-24, only this phone's long answer, the PC's words. */
class JobCardTest {

    private fun item(kind: String = "answer", seconds: Double? = 48.0, device: String? = "phone",
                     step: Int? = 2, of: Int? = 5) =
        NowItem(kind, "GitHub: merging", step, of, seconds, stuck = false, note = null, device = device)

    @Test
    fun offByDefaultAndReachableByChat() {
        assertTrue(Look().jobCard)
        assertEquals(listOf("on", "off"), AppSettingRoute.PHONE_KEYS.getValue("job_card"))
    }

    @Test
    fun onlyThisPhonesLongAnswer() {
        assertNull(JobCard.cardFor(listOf(item(kind = "job"))))
        assertNull(JobCard.cardFor(listOf(item(device = "desktop"))))
        assertNull(JobCard.cardFor(listOf(item(seconds = 2.0))))
        val c = JobCard.cardFor(listOf(item()))!!
        assertEquals("Step 2 of 5 · 48 s so far", c.meta)
        assertEquals(0.4f, c.fraction!!, 0.001f)
        assertEquals("Done · took 48 s", JobCard.doneLine(c))
    }
}
