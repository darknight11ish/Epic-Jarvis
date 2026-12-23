package com.jarvis.client

import com.jarvis.client.net.PlainErrors
import com.jarvis.client.net.ReachNotice
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ReachNoticeTest {
    private val gone = PlainErrors.shown("pc_unreachable").text

    @Test
    fun clearsOnlyAfterALaterFrameOnALiveLink() {
        val watch = ReachNotice.Watch()
        assertFalse(watch.answeredSince(gone, now = 1_000, lastFrameAt = 900, live = true))
        assertFalse(watch.answeredSince(gone, now = 6_000, lastFrameAt = 5_000, live = true))
        assertFalse(watch.answeredSince(gone, now = 20_000, lastFrameAt = 19_000, live = false))
        assertTrue(watch.answeredSince(gone, now = 20_000, lastFrameAt = 19_000, live = true))
    }

    @Test
    fun otherNoticesAreLeftAlone() {
        val watch = ReachNotice.Watch()
        val key = PlainErrors.shown("token_wrong").text
        assertFalse(watch.answeredSince(key, now = 1_000, lastFrameAt = 900_000, live = true))
    }
}
