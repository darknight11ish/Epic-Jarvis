package com.jarvis.client

import com.jarvis.client.ui.parts.FoldRules
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class FoldRulesTest {
    private val long = "Atlas keeps this on your PC. ".repeat(10)

    @Test
    fun `a long plain explanation folds and a short one does not`() {
        assertTrue(FoldRules.shouldFold(long))
        assertFalse(FoldRules.shouldFold("Short."))
    }

    @Test
    fun `words about losing or paying are never folded`() {
        listOf(
            "This cannot be undone.",
            "Atlas deletes the files.",
            "Brave charges your card.",
            "It costs money.",
            "Warning: the link stays.",
        ).forEach { assertFalse(it, FoldRules.shouldFold(long + it)) }
    }
}
