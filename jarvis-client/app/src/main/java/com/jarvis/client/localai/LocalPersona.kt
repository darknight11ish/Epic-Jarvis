package com.jarvis.client.localai

import android.content.Context

/**
 * The owner's chosen personality, as this phone last heard it from the PC
 * (2026-12-12, the owner's "All of the above" to the personality fixes).
 *
 * The phone's own small model used to answer as plain "Atlas" whatever the
 * owner had picked on the PC, so a phone that fell back to it while the PC was
 * out of reach suddenly sounded like someone else. Now the phone remembers the
 * PC's active preset - its own title and description, words the PC wrote, never
 * this app's - and the small model is told to speak that way too.
 *
 * Only those two short strings are kept, on this phone, in this app's private
 * preferences. They are display words, not memory, and nothing here is sent
 * anywhere.
 */
data class LocalPersona(val title: String, val description: String)

/** Builds the one extra sentence the phone's model gets. Pure, for JVM tests. */
object LocalPersonaPrompt {

    /** A title longer than this is cut: a small model pays seconds per token. */
    const val MAX_TITLE = 40

    /** The same for the description. The PC's built-in ones fit comfortably. */
    const val MAX_DESCRIPTION = 160

    /**
     * The sentence, or "" when there is no personality to follow. Wording only,
     * and the model is told to drop it when the owner seems upset - the PC
     * does the same for a crisis turn, and the phone has no crisis check of
     * its own.
     */
    fun line(persona: LocalPersona?): String {
        val title = clean(persona?.title, MAX_TITLE)
        if (title.isEmpty()) return ""
        val description = clean(persona?.description, MAX_DESCRIPTION)
        val about = if (description.isEmpty()) "" else " ($description)"
        return "Speak in the owner's chosen personality, \"$title\"$about. " +
            "It changes only your wording. If the owner seems upset or unsafe, " +
            "drop it and be kind and plain."
    }

    /** [base] with the personality sentence after it, or [base] unchanged. */
    fun system(base: String, persona: LocalPersona?): String {
        val extra = line(persona)
        return if (extra.isEmpty()) base else "$base $extra"
    }

    /**
     * One line, trimmed and cut, with no angle brackets: the prompt templates
     * mark turns with `<|im_start|>` and the like, and an owner-written custom
     * personality must not be able to open a turn of its own.
     */
    private fun clean(text: String?, max: Int): String {
        val flat = text.orEmpty()
            .replace("<", "")
            .replace(">", "")
            .replace(Regex("\\s+"), " ")
            .trim()
        return if (flat.length > max) flat.take(max).trimEnd() + "..." else flat
    }
}

/** Where the last-heard personality is kept. An interface so a test can use a map. */
interface LocalPersonaStore {
    fun read(): LocalPersona?
    fun write(persona: LocalPersona?)
}

/** A store in memory, for tests and for a phone with no context yet. */
class InMemoryLocalPersona(private var value: LocalPersona? = null) : LocalPersonaStore {
    override fun read(): LocalPersona? = value
    override fun write(persona: LocalPersona?) {
        value = persona
    }
}

/** The real store: two strings in the same private preferences as the Local AI switch. */
class SharedPrefsLocalPersona(context: Context) : LocalPersonaStore {

    private val prefs = context.applicationContext
        .getSharedPreferences(LocalAiSettings.PREFS, Context.MODE_PRIVATE)

    override fun read(): LocalPersona? {
        val title = prefs.getString(KEY_TITLE, null)?.takeIf { it.isNotBlank() } ?: return null
        return LocalPersona(title, prefs.getString(KEY_DESCRIPTION, null).orEmpty())
    }

    override fun write(persona: LocalPersona?) {
        val edit = prefs.edit()
        if (persona == null || persona.title.isBlank()) {
            edit.remove(KEY_TITLE).remove(KEY_DESCRIPTION)
        } else {
            edit.putString(KEY_TITLE, persona.title).putString(KEY_DESCRIPTION, persona.description)
        }
        edit.apply()
    }

    companion object {
        const val KEY_TITLE = "persona_title"
        const val KEY_DESCRIPTION = "persona_description"
    }
}
