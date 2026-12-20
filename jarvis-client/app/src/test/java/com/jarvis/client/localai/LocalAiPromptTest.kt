package com.jarvis.client.localai

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The prompt formats, byte for byte where it matters: the system sentence, the
 * turns, the assistant's opening marker, the 8-turn window and the 300-character
 * cut.
 *
 * The shapes are PrivateLM's (`inference_android.dart`, MIT); a change here
 * would change what every model on every phone is asked, so the exact markers
 * are pinned.
 */
class LocalAiPromptTest {

    private val twoTurns = listOf(
        LocalAiPrompt.Turn(LocalAiPrompt.Role.USER, "What is this?"),
        LocalAiPrompt.Turn(LocalAiPrompt.Role.ASSISTANT, "A small local chat."),
    )

    @Test
    fun anUnknownModelGetsChatMl() {
        assertEquals(LocalAiPrompt.Template.CHATML, LocalAiPrompt.templateFor(null))
        assertEquals(LocalAiPrompt.Template.CHATML, LocalAiPrompt.templateFor("qwen2.5-0.5b.gguf"))
        val prompt = LocalAiPrompt.build("qwen2.5-0.5b.gguf", twoTurns, "And now?")
        assertTrue(prompt.startsWith("<|im_start|>system\n"))
        assertTrue(prompt.contains(LocalAiPrompt.SYSTEM))
        assertTrue(prompt.contains("<|im_start|>user\nWhat is this?<|im_end|>"))
        assertTrue(prompt.contains("<|im_start|>assistant\nA small local chat.<|im_end|>"))
        assertTrue(prompt.endsWith("<|im_start|>user\nAnd now?<|im_end|>\n<|im_start|>assistant\n"))
    }

    @Test
    fun aGemmaModelGetsGemmaTurns() {
        assertEquals(LocalAiPrompt.Template.GEMMA, LocalAiPrompt.templateFor("gemma-3-1b-it.gguf"))
        val prompt = LocalAiPrompt.build("gemma-3-1b-it.gguf", twoTurns, "Go on")
        assertTrue(prompt.startsWith("<start_of_turn>user\n" + LocalAiPrompt.SYSTEM))
        assertTrue(prompt.contains("<start_of_turn>model\nUnderstood.<end_of_turn>"))
        assertTrue(prompt.contains("<start_of_turn>user\nWhat is this?<end_of_turn>"))
        assertTrue(prompt.contains("<start_of_turn>model\nA small local chat.<end_of_turn>"))
        assertTrue(prompt.endsWith("<start_of_turn>user\nGo on<end_of_turn>\n<start_of_turn>model\n"))
    }

    @Test
    fun aLlamaThreeModelGetsTheHeaderTokens() {
        assertEquals(LocalAiPrompt.Template.LLAMA3, LocalAiPrompt.templateFor("Llama-3.2-1B-Instruct.gguf"))
        val prompt = LocalAiPrompt.build("Llama-3.2-1B-Instruct.gguf", twoTurns, "Go on")
        assertTrue(prompt.startsWith("<|begin_of_text|><|start_header_id|>system<|end_header_id|>"))
        assertTrue(prompt.contains("<|start_header_id|>user<|end_header_id|>\n\nWhat is this?<|eot_id|>"))
        assertTrue(prompt.contains("<|start_header_id|>assistant<|end_header_id|>\n\nA small local chat.<|eot_id|>"))
        assertTrue(prompt.endsWith("<|start_header_id|>assistant<|end_header_id|>\n\n"))
    }

    @Test
    fun onlyTheMostRecentEightTurnsAreSent() {
        val many = (1..20).map {
            LocalAiPrompt.Turn(LocalAiPrompt.Role.USER, "question-$it")
        }
        val prompt = LocalAiPrompt.build("qwen.gguf", many, "last")
        for (old in 1..12) {
            assertFalse("turn $old must be dropped", prompt.contains("question-$old<|im_end|>"))
        }
        for (kept in 13..20) {
            assertTrue("turn $kept must be kept", prompt.contains("question-$kept<|im_end|>"))
        }
    }

    @Test
    fun aLongEarlierTurnIsCutToThreeHundredCharacters() {
        val long = "x".repeat(1_000)
        val prompt = LocalAiPrompt.build(
            "qwen.gguf",
            listOf(LocalAiPrompt.Turn(LocalAiPrompt.Role.USER, long)),
            "now",
        )
        assertTrue(prompt.contains("x".repeat(LocalAiPrompt.MAX_TURN_CHARS) + "..."))
        assertFalse(prompt.contains("x".repeat(LocalAiPrompt.MAX_TURN_CHARS + 1)))
    }

    @Test
    fun aShortTurnIsNotTouched() {
        val prompt = LocalAiPrompt.build(
            "qwen.gguf",
            listOf(LocalAiPrompt.Turn(LocalAiPrompt.Role.USER, "short")),
            "now",
        )
        assertTrue(prompt.contains("short<|im_end|>"))
        assertFalse(prompt.contains("short..."))
    }

    @Test
    fun theSameMessageIsAlwaysInThePromptEvenWithNoHistory() {
        val prompt = LocalAiPrompt.build("qwen.gguf", emptyList(), "only this")
        assertTrue(prompt.contains("<|im_start|>user\nonly this<|im_end|>"))
        assertEquals(1, Regex(Regex.escape("<|im_start|>user")).findAll(prompt).count())
    }

    private fun chat(turns: Int, chars: Int): List<LocalAiPrompt.Turn> = (0 until turns).map { i ->
        LocalAiPrompt.Turn(
            if (i % 2 == 0) LocalAiPrompt.Role.USER else LocalAiPrompt.Role.ASSISTANT,
            "turn$i " + "x".repeat(chars),
        )
    }

    @Test
    fun aPromptThatFitsIsExactlyWhatBuildMakes() {
        val history = chat(6, 100)
        val fitted = LocalAiPrompt.fit("qwen.gguf", history, "next", contextTokens = 4096, replyTokens = 1024)
        assertEquals(LocalAiPrompt.build("qwen.gguf", history, "next"), fitted.prompt)
        assertEquals(0, fitted.droppedTurns)
        assertFalse(fitted.messageShortened)
        assertFalse(fitted.anythingCut)
        assertEquals(null, LocalAiWords.trimmed(fitted.droppedTurns, fitted.messageShortened))
    }

    @Test
    fun theOldestWholeTurnsAreLeftOutAndNoTurnIsCutInHalf() {
        // 512 tokens, 256 kept for the reply: about 768 characters of prompt.
        val history = chat(8, 150)
        val fitted = LocalAiPrompt.fit("qwen.gguf", history, "next", contextTokens = 512, replyTokens = 256)
        assertTrue(fitted.droppedTurns in 1..7)
        assertTrue(fitted.prompt.length <= (512 - 256) * LocalAiPrompt.CHARS_PER_TOKEN)
        val kept = history.takeLast(history.size - fitted.droppedTurns)
        assertEquals(LocalAiPrompt.build("qwen.gguf", kept, "next"), fitted.prompt)
        // The newest turn survives, the oldest does not, and every kept turn is whole.
        assertTrue(fitted.prompt.contains("turn7 "))
        assertFalse(fitted.prompt.contains("turn0 "))
        kept.forEach { assertTrue(fitted.prompt.contains(it.text)) }
        assertFalse(fitted.messageShortened)
    }

    @Test
    fun aTrimmedGemmaWindowNeverOpensWithAReply() {
        // Three whole turns would fit, but the third-newest is a reply.
        val history = chat(8, 100)
        val fitted = LocalAiPrompt.fit("gemma-2b.gguf", history, "next", contextTokens = 512, replyTokens = 256)
        assertTrue(fitted.droppedTurns in 1..7)
        val kept = history.takeLast(history.size - fitted.droppedTurns)
        assertEquals(LocalAiPrompt.Role.USER, kept.first().role)
        assertEquals(LocalAiPrompt.build("gemma-2b.gguf", kept, "next"), fitted.prompt)
    }

    @Test
    fun aLongNewMessageIsCutAtAWordAndMarked() {
        val long = (1..800).joinToString(" ") { "word$it" }
        val fitted = LocalAiPrompt.fit("qwen.gguf", chat(4, 50), long, contextTokens = 512, replyTokens = 256)
        assertTrue(fitted.messageShortened)
        assertTrue(fitted.prompt.contains(LocalAiPrompt.CUT_MARK + "<|im_end|>"))
        assertTrue("no word is cut in half", Regex("word\\d+ \\.\\.\\. \\(shortened\\)").containsMatchIn(fitted.prompt))
        assertTrue(fitted.prompt.contains("word1 word2"))
        assertFalse(fitted.prompt.contains("word800"))
        assertEquals(4, fitted.droppedTurns)
    }

    @Test
    fun theNoticeSaysWhatWasLeftOut() {
        assertEquals(
            "To fit what this phone's model can read at once, Atlas left out the oldest message of this chat.",
            LocalAiWords.trimmed(1, false),
        )
        assertEquals(
            "To fit what this phone's model can read at once, Atlas left out the 3 oldest messages " +
                "of this chat and used only the start of your message.",
            LocalAiWords.trimmed(3, true),
        )
        assertEquals(
            "To fit what this phone's model can read at once, Atlas used only the start of your message.",
            LocalAiWords.trimmed(0, true),
        )
    }

    @Test
    fun theReplyShareMirrorsTheNativeRule() {
        // A tiny window keeps half for the reply, as the JNI trim does, so a huge
        // reply budget cannot leave the prompt no room at all.
        val fitted = LocalAiPrompt.fit("qwen.gguf", chat(2, 20), "hi", contextTokens = 400, replyTokens = 10_000)
        assertTrue(fitted.prompt.length <= 200 * LocalAiPrompt.CHARS_PER_TOKEN)
        assertTrue(fitted.prompt.contains("user\nhi<|im_end|>"))
    }

    // 2026-12-19: the template comes from the model's own header first.

    @Test
    fun theHeadersOwnTemplateBeatsTheFileName() {
        val gemmaText = "{% for m in messages %}<start_of_turn>{{ m.role }}{% endfor %}"
        assertEquals(LocalAiPrompt.Template.GEMMA, LocalAiPrompt.templateFor("renamed-model.gguf", gemmaText))
        val chatMl = "{{'<|im_start|>' + message['role'] }}"
        assertEquals(LocalAiPrompt.Template.CHATML, LocalAiPrompt.templateFor("gemma-but-not-really.gguf", chatMl))
        val llama = "<|start_header_id|>{{ role }}<|end_header_id|>"
        assertEquals(LocalAiPrompt.Template.LLAMA3, LocalAiPrompt.templateFor("model.gguf", llama))
    }

    @Test
    fun aHeaderWithNoKnownMarkerFallsBackToTheFileName() {
        assertNull(LocalAiPrompt.fromHeader("{{ messages }}"))
        assertNull(LocalAiPrompt.fromHeader(null))
        assertEquals(LocalAiPrompt.Template.GEMMA, LocalAiPrompt.templateFor("gemma-2b.gguf", "{{ messages }}"))
        assertEquals(LocalAiPrompt.Template.CHATML, LocalAiPrompt.templateFor("lfm2.5-2.6b.gguf", null))
    }

    @Test
    fun theRecommendedLfmModelIsAskedInChatMl() {
        // LFM2.5's own template is ChatML; its file name names no template at all.
        val lfm = "{{- bos_token -}}{%- for message in messages -%}{{- '<|im_start|>' + message['role'] + '\\n' -}}"
        val prompt = LocalAiPrompt.build("LFM2.5-2.6B-Q4_K_M.gguf", emptyList(), "hi", chatTemplate = lfm)
        assertTrue(prompt.endsWith("<|im_start|>user\nhi<|im_end|>\n<|im_start|>assistant\n"))
    }

    @Test
    fun fittingUsesTheSameTemplateAsBuilding() {
        val gemmaText = "<start_of_turn>"
        val fitted = LocalAiPrompt.fit("plain.gguf", emptyList(), "hi", contextTokens = 2048, replyTokens = 64, chatTemplate = gemmaText)
        assertEquals(LocalAiPrompt.build("plain.gguf", emptyList(), "hi", chatTemplate = gemmaText), fitted.prompt)
        assertTrue(fitted.prompt.contains("<start_of_turn>user"))
    }
}
