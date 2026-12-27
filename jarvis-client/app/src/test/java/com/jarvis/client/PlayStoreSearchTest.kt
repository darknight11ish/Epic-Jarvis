package com.jarvis.client

import com.jarvis.client.net.PlayStoreSearch
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class PlayStoreSearchTest {

    @Test
    fun `the words after the play store are searched`() {
        assertEquals("bird songs", PlayStoreSearch.parse("Search the play store for bird songs."))
        assertEquals("notes", PlayStoreSearch.parse("atlas, open the Play Store and search for notes"))
        assertEquals("a QR scanner", PlayStoreSearch.parse("look for a QR scanner in the play store"))
    }

    @Test
    fun `anything else is left alone`() {
        assertNull(PlayStoreSearch.parse("find me an app that records birds"))
        assertNull(PlayStoreSearch.parse("search the web for bird songs"))
        assertNull(PlayStoreSearch.parse("open Clock and set an alarm"))
    }

    @Test
    fun `the address carries the words safely`() {
        assertEquals("market://search?c=apps&q=a%20%26%20b", PlayStoreSearch.marketUri("a & b"))
    }
}
