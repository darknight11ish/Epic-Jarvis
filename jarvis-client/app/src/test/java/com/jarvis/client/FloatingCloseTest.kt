package com.jarvis.client

import com.jarvis.client.data.FloatingClose
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class FloatingCloseTest {
    private fun over(x: Float, y: Float) = FloatingClose.over(x, y, 1000, 2000, fromBottom = 300, reach = 200)

    @Test
    fun `only the bottom middle closes`() {
        assertTrue(over(500f, 1700f))
        assertTrue(over(600f, 1800f))
        assertFalse(over(50f, 1700f))
        assertFalse(over(950f, 1950f))
        assertFalse(over(500f, 1000f))
    }
}
