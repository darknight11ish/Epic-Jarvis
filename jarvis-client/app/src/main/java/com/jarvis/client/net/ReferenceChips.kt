package com.jarvis.client.net

import java.util.Locale

/**
 * Reference chips (2026-12-12, the owner's UI idea 7): the files, remembered
 * names and reminders the last few chat messages mentioned, shown as small
 * buttons above the message box. A tap adds the chip's words to what is being
 * typed; nothing is sent.
 *
 * The same rule as the desktop's (jarvis_hud.html `refChips`, between the
 * REF-CHIPS markers). `contract/reference-chips-cases.json` holds the cases
 * both apps must agree on, and ReferenceChipsTest reads them.
 *
 * [names] and [reminders] are what the caller passes: names Atlas remembers
 * and the words of timers, alarms and reminders still to come. The caller
 * passes none while the private lists are hidden. A chip only repeats words
 * that are already in the chat on screen, so it shows nothing new.
 */
object ReferenceChips {
    const val LOOK_BACK = 4
    const val MAX_CHIPS = 6
    const val LABEL_MAX = 28

    data class Chip(val kind: String, val label: String, val insert: String)

    private const val EXT = "pdf|docx|doc|xlsx|xls|pptx|ppt|txt|md|csv|png|jpg|jpeg|zip|json|py|js"
    private val FILE = Regex(
        """[A-Za-z]:\\(?:[^\\/:*?"<>|\r\n]+\\)*[^\\/:*?"<>|\r\n]*?\.(?:$EXT)(?![A-Za-z0-9_])""" +
            """|[A-Za-z]:\\[^\s"'<>|*?]+""" +
            """|[A-Za-z0-9_-][A-Za-z0-9_.-]{0,80}\.(?:$EXT)(?![A-Za-z0-9_])""",
        RegexOption.IGNORE_CASE,
    )
    private val TRAILING = Regex("""[.,;:!?)\]]+$""")
    private val HAS_EXT = Regex("""\.[A-Za-z0-9]{1,5}$""")
    private val SLASH = Regex("""[\\/]""")

    fun label(s: String): String =
        if (s.length > LABEL_MAX) s.substring(0, LABEL_MAX - 1).trimEnd() + "…" else s

    fun chips(texts: List<String>, names: List<String>, reminders: List<String>): List<Chip> {
        val text = texts.takeLast(LOOK_BACK).joinToString("\n")
        val lower = text.lowercase(Locale.ROOT)
        val out = mutableListOf<Chip>()
        val seen = HashSet<String>()
        fun add(kind: String, key: String, label: String, insert: String) {
            val k = kind + ":" + key.lowercase(Locale.ROOT)
            if (k in seen || out.size >= MAX_CHIPS) return
            seen += k
            out += Chip(kind, label(label), insert)
        }

        for (m in FILE.findAll(text)) {
            val path = m.value.replace(TRAILING, "")
            if (path.isEmpty()) continue
            val base = path.split(SLASH).last().ifEmpty { path }
            val what = if (HAS_EXT.containsMatchIn(base)) "the file" else "the folder"
            add("file", path, base, "$what \"$path\"")
        }

        data class Hit(val at: Int, val i: Int, val words: String)

        val found = mutableListOf<Hit>()
        names.forEachIndexed { i, n ->
            val name = n.trim()
            if (name.length < 2) return@forEachIndexed
            val hit = Regex("(?<![A-Za-z0-9_])" + Regex.escape(name) + "(?![A-Za-z0-9_])", RegexOption.IGNORE_CASE)
                .find(text)
            if (hit != null) found += Hit(hit.range.first, i, name)
        }
        found.sortedWith(compareBy({ it.at }, { it.i })).forEach { add("name", it.words, it.words, it.words) }

        val rem = mutableListOf<Hit>()
        reminders.forEachIndexed { i, r ->
            val words = r.trim()
            if (words.length < 3) return@forEachIndexed
            val at = lower.indexOf(words.lowercase(Locale.ROOT))
            if (at >= 0) rem += Hit(at, i, words)
        }
        rem.sortedWith(compareBy({ it.at }, { it.i }))
            .forEach { add("reminder", it.words, "Reminder: " + it.words, "my reminder \"" + it.words + "\"") }

        return out
    }

    /** The box's new text once a chip is tapped: the chip's words, after a space. */
    fun insertInto(draft: String, words: String): String =
        if (draft.isNotEmpty() && !draft.last().isWhitespace()) "$draft $words" else draft + words
}
