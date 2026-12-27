package com.jarvis.client.net

import java.util.Calendar
import java.util.Locale

/**
 * The note editor's formatting buttons and templates: the phone's copy of
 * jarvis-desktop/src/notes.js (`TOOLBAR`, `applyMarkdownEdit`, the built-in
 * templates and the counter). Added 2026-12-27 for phone/PC parity.
 *
 * Everything here only changes the words in the box. Nothing saves, writes,
 * creates or overwrites a note: Save is still the one write, with its one
 * approval card. No Android imports, so plain unit tests can run it, and
 * `contract/note-tools-cases.json` (made from the desktop's own code by
 * `tools/gen_note_tools_cases.mjs`) holds the two to the same answers.
 */
object NoteTools {

    data class Button(val action: String, val label: String, val name: String)

    /** The formatting buttons, in the desktop's order. [name] is what TalkBack reads. */
    val TOOLBAR: List<Button> = listOf(
        Button("bold", "B", "Bold"),
        Button("italic", "I", "Italic"),
        Button("strike", "S", "Strikethrough"),
        Button("code", "<>", "Inline code"),
        Button("quote", "❝", "Quote"),
        Button("bullet", "•", "Bullet list"),
        Button("numbered", "1.", "Numbered list"),
        Button("checklist", "☐", "Checklist"),
        Button("h2", "H2", "Heading 2"),
        Button("h3", "H3", "Heading 3"),
        Button("rule", "—", "Horizontal rule"),
        Button("wikilink", "[[", "Wikilink"),
        Button("tag", "#", "Tag"),
        Button("datetime", "Date", "Insert date and time"),
    )

    data class Template(val id: String, val label: String, val body: String)

    /** Built-in templates, word for word the desktop's. */
    val TEMPLATES: List<Template> = listOf(
        Template("workout-log", "Workout log",
            "# Workout - {date}\n\n- Exercise:\n  - Sets:\n  - Reps:\n  - Weight:\n\nNotes:\n"),
        Template("meeting-notes", "Meeting notes",
            "# Meeting notes - {date}\n\nAttendees:\n\nAgenda:\n- \n\nNotes:\n\nActions:\n- [ ] \n"),
        Template("daily-journal", "Daily journal",
            "# Daily journal - {date}\n\n## Today\n- \n\n## Notes\n- \n\n## Tomorrow\n- [ ] \n"),
        Template("project-note", "Project note",
            "# Project note - {title}\n\nStatus:\n\nGoal:\n\nNotes:\n\nTasks:\n- [ ] \n"),
    )

    const val INSERT_TEMPLATE = "Insert a template"
    const val FROM_VAULT = "From your vault's Templates folder"
    const val HELP =
        "These only change the words in the box. Save is still the one write, with one approval card."
    const val EMPTY_TEMPLATE = "That template is empty, so nothing was inserted."

    fun couldNotRead(why: String) = "Could not read that template: $why. Nothing was changed."

    /** The words in the box and where the cursor or selection now is. */
    data class Edit(val text: String, val start: Int, val end: Int)

    fun formatDateTime(now: Calendar = Calendar.getInstance()): String = String.format(
        Locale.US, "%04d-%02d-%02d %02d:%02d",
        now.get(Calendar.YEAR), now.get(Calendar.MONTH) + 1, now.get(Calendar.DAY_OF_MONTH),
        now.get(Calendar.HOUR_OF_DAY), now.get(Calendar.MINUTE),
    )

    fun wordCount(text: String): Int = text.split(Regex("[\\s\\u00A0\\u2007\\u202F\\uFEFF]+"))
        .count { it.isNotEmpty() }

    /** "12 words · 80 characters", plus the selection when there is one. */
    fun countLine(text: String, start: Int, end: Int): String {
        val a = start.coerceIn(0, text.length)
        val b = end.coerceIn(a, text.length)
        var line = "${wordCount(text)} words · ${text.length} characters"
        if (b > a) {
            line += " · ${wordCount(text.substring(a, b))} words / ${b - a} characters selected"
        }
        return line
    }

    fun fill(body: String, date: String, title: String): String =
        body.replace("{date}", date).replace("{title}", title)

    /** The note's file name without ".md": what {title} becomes. */
    fun titleOf(path: String): String =
        path.substringAfterLast('/').replace(Regex("\\.md$", RegexOption.IGNORE_CASE), "")

    /**
     * `.md` files under a folder called "Templates" (any case), from the list
     * the screen already has, as (path, label). Never opens or writes one.
     */
    fun vaultTemplates(notes: List<Pair<String, String>>): List<Pair<String, String>> =
        notes.filter { (path, _) ->
            path.endsWith(".md", ignoreCase = true) &&
                path.split('/').any { it.equals("templates", ignoreCase = true) }
        }.map { (path, title) -> path to title.ifEmpty { titleOf(path) } }
            .distinctBy { it.first }

    /** Insert over the selection; the cursor ends up after what was added. */
    fun insert(text: String, start: Int, end: Int, added: String): Edit {
        val a = start.coerceIn(0, text.length)
        val b = end.coerceIn(a, text.length)
        val caret = a + added.length
        return Edit(text.substring(0, a) + added + text.substring(b), caret, caret)
    }

    private data class Inline(val open: String, val close: String, val placeholder: String)

    private val INLINE = mapOf(
        "bold" to Inline("**", "**", "bold"),
        "italic" to Inline("_", "_", "italic"),
        "strike" to Inline("~~", "~~", "strikethrough"),
        "code" to Inline("`", "`", "code"),
        "wikilink" to Inline("[[", "]]", ""),
        "tag" to Inline("#", "", "tag"),
    )

    private val LINE_PREFIX = mapOf(
        "quote" to "> ", "bullet" to "- ", "checklist" to "- [ ] ", "h2" to "## ", "h3" to "### ",
    )

    private val NUMBER = Regex("^\\d+\\.\\s")

    private fun replace(text: String, a: Int, b: Int, added: String) =
        text.substring(0, a) + added + text.substring(b)

    private fun prefixLines(text: String, a: Int, b: Int, prefix: String?): Edit {
        val lineStart = text.lastIndexOf('\n', maxOf(0, a - 1)) + 1
        val found = text.indexOf('\n', b)
        val lineEnd = if (found == -1) text.length else found
        val lines = text.substring(lineStart, maxOf(lineStart, lineEnd)).split('\n')
        val already = if (prefix == null) {
            lines.all { NUMBER.containsMatchIn(it) }
        } else {
            lines.all { it.startsWith(prefix) }
        }
        val changed = lines.mapIndexed { i, line ->
            when {
                prefix == null -> if (already) NUMBER.replaceFirst(line, "") else "${i + 1}. $line"
                already -> line.substring(prefix.length)
                else -> prefix + line
            }
        }.joinToString("\n")
        val caret = lineStart + changed.length
        return Edit(text.substring(0, lineStart) + changed + text.substring(maxOf(lineStart, lineEnd)),
            caret, caret)
    }

    /** One button's change to the box. */
    fun apply(text: String, start: Int, end: Int, action: String, now: String = formatDateTime()): Edit {
        val a = start.coerceIn(0, text.length)
        val b = end.coerceIn(a, text.length)
        val selected = text.substring(a, b)
        INLINE[action]?.let { (open, close, placeholder) ->
            if (action == "wikilink" && selected.isEmpty()) {
                return Edit(replace(text, a, b, "[[]]"), a + 2, a + 2)
            }
            if (action == "tag" && selected.isEmpty()) {
                return Edit(replace(text, a, b, "#"), a + 1, a + 1)
            }
            val wrapped = selected.ifEmpty { placeholder }
            val at = a + open.length
            return Edit(replace(text, a, b, open + wrapped + close), at, at + wrapped.length)
        }
        if (action == "numbered") return prefixLines(text, a, b, null)
        LINE_PREFIX[action]?.let { return prefixLines(text, a, b, it) }
        if (action == "rule") {
            val added = (if (a > 0 && text[a - 1] != '\n') "\n" else "") + "---\n"
            return Edit(replace(text, a, b, added), a + added.length, a + added.length)
        }
        if (action == "datetime") return insert(text, a, b, now)
        return Edit(text, a, b)
    }
}
