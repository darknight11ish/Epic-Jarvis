package com.jarvis.client.localai

/** Every sentence of the LiteRT-LM engine. Plain words, held still by `PhoneEngineTest`. */
object LiteRtWords {
    const val NO_FILE = "No model file was given to Google's engine."
    const val NO_MODEL = "Load a model first."

    fun version(backend: String): String = "LiteRT-LM (" + (if (backend == "GPU") "graphics chip" else "processor") + ")"

    fun loadFailed(failure: Throwable?): String =
        "Google's engine could not open that model on this phone's graphics chip or processor" +
            (failure?.message?.takeIf { it.isNotBlank() }?.let { ": ${it.take(160)}" } ?: ".")

    fun couldNotAnswer(failure: Throwable): String =
        "Google's engine stopped before it answered" +
            (failure.message?.takeIf { it.isNotBlank() }?.let { ": ${it.take(160)}" } ?: ".")
}
