package com.jarvis.client

import com.jarvis.client.localai.LocalAiPrompt
import com.jarvis.client.localai.ThinkText
import org.junit.Assert.assertEquals
import org.junit.Test

class ThinkTextTest {

    private fun shown(raw: String, want: String) = assertEquals(want, ThinkText.visible(raw))

    @Test
    fun thinking_is_never_shown() {
        shown("<think>\nplan\n</think>\n\nHello.", "Hello.")
        shown("plan, with no opening tag\n</think>\nHello.", "Hello.")
        shown("<think>still going", "")
        shown("Hello.<think>more", "Hello.")
        shown("Hello.</thi", "Hello.")
        shown("A < B and <b>", "A < B and <b>")
        shown("Hello.", "Hello.")
    }

    @Test
    fun a_model_that_thinks_is_handed_a_finished_thought() {
        val template = "<|im_start|>{% if enable_thinking %}<think>{% endif %}"
        val with = LocalAiPrompt.build("qwen3.gguf", emptyList(), "hi", chatTemplate = template)
        assertEquals(true, with.endsWith("<|im_start|>assistant\n" + ThinkText.NO_THINKING))
        val without = LocalAiPrompt.build("qwen2.5.gguf", emptyList(), "hi", chatTemplate = "<|im_start|>")
        assertEquals(true, without.endsWith("<|im_start|>assistant\n"))
    }
}
