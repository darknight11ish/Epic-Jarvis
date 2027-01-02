package com.jarvis.client.localai

/**
 * Builds the text a GGUF model is asked with, including the conversation so
 * far.
 *
 * ## Where this comes from
 *
 * A Kotlin re-expression of PrivateLM's prompt builders in
 * `lib/services/inference_android.dart` (`_buildChatML`, `_buildGemma`,
 * `_buildLlama3`; `orailnoor/cross-platform-llm-client`, MIT, © 2025
 * dragneel2074). The shapes, the 300-character turn cap and the "last few
 * turns" window are carried across; the Flutter layer is not.
 *
 * ## Why the app needs it at all
 *
 * The JNI contract takes ONE prompt string. A model has no memory of the last
 * call, so without this a "chat" would be a series of unrelated questions.
 * The phone therefore sends the recent turns in the format the model was
 * trained on:
 *
 * - Gemma models: `<start_of_turn>user … <end_of_turn>` with an opening
 *   "Understood." turn;
 * - Llama 3 models: the `<|start_header_id|>` headers;
 * - everything else (Qwen2.5, the model this slice expects): ChatML's
 *   `<|im_start|>role … <|im_end|>`.
 *
 * The template is chosen from the model's own file name, the same
 * auto-detection PrivateLM uses. A wrong guess produces a worse answer, never
 * a crash, and the chat keeps working; the model's header could carry a
 * template name, but that is a later refinement, not something to invent here.
 *
 * Pure Kotlin, so `LocalAiPromptTest` can hold every byte of every format on a
 * JVM.
 */
object LocalAiPrompt {

    /** Who said a turn. */
    enum class Role { USER, ASSISTANT }

    /** One previous turn, with the words exactly as they were shown. */
    data class Turn(val role: Role, val text: String)

    /** The template a model expects. */
    enum class Template { CHATML, GEMMA, LLAMA3 }

    /**
     * The system sentence every template starts with. Short on purpose: a
     * small model on a phone spends real seconds on every token of prompt, and
     * this is not a place to restate the app.
     */
    const val SYSTEM =
        "You are Atlas, a small assistant running on the owner's phone. " +
            "Answer briefly, in plain words. You cannot open apps or websites, press anything or " +
            "change settings, and you never say you can. Nothing you say leaves this phone."

    /** How many previous turns are sent at most. */
    const val MAX_HISTORY_TURNS = 8

    /** A previous turn longer than this is cut, with "..." - the Dart rule. */
    const val MAX_TURN_CHARS = 300

    /**
     * Which template the model expects. The model's own header comes first:
     * a GGUF file usually carries its chat template as text
     * (`tokenizer.chat_template`, passed in as [chatTemplate]), and the marker
     * words in it say which of the three shapes it is - the same markers
     * llama.cpp itself looks for. Only when the header carries no template, or
     * one with none of these markers, is the file name used, as before
     * (2026-12-19: a renamed file, or a model like LFM2.5 whose name says
     * nothing, no longer gets a guessed shape).
     */
    fun templateFor(modelName: String?, chatTemplate: String? = null): Template {
        fromHeader(chatTemplate)?.let { return it }
        val name = modelName.orEmpty().lowercase()
        return when {
            name.contains("gemma") -> Template.GEMMA
            name.contains("llama-3") || name.contains("llama3") -> Template.LLAMA3
            else -> Template.CHATML
        }
    }

    /** The template named by the header's own text, or null when it names none of the three. */
    fun fromHeader(chatTemplate: String?): Template? {
        val text = chatTemplate ?: return null
        return when {
            text.contains("<|im_start|>") -> Template.CHATML
            text.contains("<start_of_turn>") -> Template.GEMMA
            text.contains("<|start_header_id|>") -> Template.LLAMA3
            else -> null
        }
    }

    /**
     * The whole prompt for [message]: the system sentence, the last
     * [MAX_HISTORY_TURNS] turns, then the new question and the assistant's
     * opening marker.
     */
    fun build(
        modelName: String?,
        history: List<Turn>,
        message: String,
        systemPrompt: String = SYSTEM,
        chatTemplate: String? = null,
    ): String {
        val recent = history.takeLast(MAX_HISTORY_TURNS).map { Turn(it.role, truncate(it.text)) }
        return when (templateFor(modelName, chatTemplate)) {
            Template.GEMMA -> gemma(message, recent, systemPrompt)
            Template.LLAMA3 -> llama3(message, recent, systemPrompt)
            Template.CHATML -> chatMl(message, recent, systemPrompt) +
                // A model whose own template knows "<think>" is told, its own
                // way, that the thinking is already done (ThinkText).
                if (chatTemplate?.contains("<think>") == true) ThinkText.NO_THINKING else ""
        }
    }

    /**
     * A rough count of characters per token, used only to decide what to
     * leave out before asking. Three is on the safe side for English text in
     * the small models this slice runs (they average closer to four), so the
     * estimate errs towards cutting a little early, never late.
     */
    const val CHARS_PER_TOKEN = 3

    /** Added where the new message was cut to fit. */
    const val CUT_MARK = " ... (shortened)"

    /** The shortest a new message is ever cut to, so a question survives. */
    const val MIN_MESSAGE_CHARS = 200

    /**
     * What [fit] produced: the prompt to send, how many older turns it left
     * out, and whether the new message had to be cut. [anythingCut] is what
     * decides whether the owner is shown a notice.
     */
    data class Fitted(
        val prompt: String,
        val droppedTurns: Int,
        val messageShortened: Boolean,
        /** The new message as it went into [prompt], cut at a word when it alone was too long. */
        val message: String = "",
    ) {
        val anythingCut: Boolean get() = droppedTurns > 0 || messageShortened
    }

    /**
     * Like [build], but sized to the model's window before it is sent.
     *
     * The native side keeps the start and the end of a prompt that is too long
     * and silently drops the middle, which can cut a turn in half and leaves
     * the owner unaware. This does the cutting first, in whole turns, the way
     * a person would expect:
     *
     * 1. the reply's share is set aside, mirroring the native rule
     *    (`min(max(replyTokens, 64), contextTokens / 2)`);
     * 2. the new message is cut, at a word, only if it alone would not fit;
     * 3. the newest whole turns that still fit are kept and the oldest are
     *    left out; for Gemma, whose opening ends on the model's own turn, a
     *    trimmed window never starts with a reply, so turns still alternate.
     *
     * When everything fits the prompt is exactly [build]'s. The native trim
     * stays as a last safety net, because this counts characters, not tokens.
     */
    fun fit(
        modelName: String?,
        history: List<Turn>,
        message: String,
        contextTokens: Int,
        replyTokens: Int,
        systemPrompt: String = SYSTEM,
        chatTemplate: String? = null,
    ): Fitted {
        val ctx = contextTokens.coerceAtLeast(2)
        val reserve = minOf(maxOf(replyTokens, 64), ctx / 2)
        val budgetChars = maxOf(2, ctx - reserve) * CHARS_PER_TOKEN

        val overhead = build(modelName, emptyList(), "", systemPrompt, chatTemplate).length
        val messageRoom = maxOf(MIN_MESSAGE_CHARS, budgetChars - overhead)
        val shortened = message.length > messageRoom
        val asked = if (shortened) cutAtWord(message, messageRoom - CUT_MARK.length) + CUT_MARK else message

        val recent = history.takeLast(MAX_HISTORY_TURNS)
        var keep = recent.size
        while (keep > 0 && build(modelName, recent.takeLast(keep), asked, systemPrompt, chatTemplate).length > budgetChars) {
            keep--
        }
        // Gemma's opening is a user turn and the model's "Understood.", so a
        // window that starts with a reply would put two model turns in a row.
        if (templateFor(modelName, chatTemplate) == Template.GEMMA &&
            keep in 1 until recent.size &&
            recent[recent.size - keep].role == Role.ASSISTANT
        ) {
            keep--
        }
        val kept = recent.takeLast(keep)
        return Fitted(
            prompt = build(modelName, kept, asked, systemPrompt, chatTemplate),
            droppedTurns = recent.size - keep,
            messageShortened = shortened,
            message = asked,
        )
    }

    /** [text] cut to at most [max] characters, at the last space if one is near. */
    private fun cutAtWord(text: String, max: Int): String {
        val room = max.coerceAtLeast(1)
        if (text.length <= room) return text
        val head = text.take(room)
        val space = head.lastIndexOf(' ')
        return if (space >= room - 40 && space > 0) head.take(space) else head
    }

    private fun chatMl(message: String, history: List<Turn>, systemPrompt: String): String {
        val out = StringBuilder()
        out.append("<|im_start|>system\n").append(systemPrompt).append("<|im_end|>\n")
        for (turn in history) {
            out.append("<|im_start|>")
                .append(if (turn.role == Role.ASSISTANT) "assistant" else "user")
                .append("\n")
                .append(turn.text)
                .append("<|im_end|>\n")
        }
        out.append("<|im_start|>user\n").append(message).append("<|im_end|>\n")
        out.append("<|im_start|>assistant\n")
        return out.toString()
    }

    private fun gemma(message: String, history: List<Turn>, systemPrompt: String): String {
        val out = StringBuilder()
        out.append("<start_of_turn>user\n")
            .append(systemPrompt)
            .append("<end_of_turn>\n<start_of_turn>model\nUnderstood.<end_of_turn>\n")
        for (turn in history) {
            val role = if (turn.role == Role.ASSISTANT) "model" else "user"
            out.append("<start_of_turn>").append(role).append("\n")
                .append(turn.text)
                .append("<end_of_turn>\n")
        }
        out.append("<start_of_turn>user\n").append(message).append("<end_of_turn>\n")
        out.append("<start_of_turn>model\n")
        return out.toString()
    }

    private fun llama3(message: String, history: List<Turn>, systemPrompt: String): String {
        val out = StringBuilder()
        out.append("<|begin_of_text|><|start_header_id|>system<|end_header_id|>\n\n")
            .append(systemPrompt)
            .append("<|eot_id|>")
        for (turn in history) {
            val role = if (turn.role == Role.ASSISTANT) "assistant" else "user"
            out.append("<|start_header_id|>").append(role).append("<|end_header_id|>\n\n")
                .append(turn.text)
                .append("<|eot_id|>")
        }
        out.append("<|start_header_id|>user<|end_header_id|>\n\n")
            .append(message)
            .append("<|eot_id|><|start_header_id|>assistant<|end_header_id|>\n\n")
        return out.toString()
    }

    internal fun truncate(text: String): String =
        if (text.length > MAX_TURN_CHARS) text.take(MAX_TURN_CHARS) + "..." else text
}
