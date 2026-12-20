package com.jarvis.client

import java.io.File
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * No regular expression in the app may use a feature Android's pattern
 * engine refuses.
 *
 * Android does not run the JVM's own regex engine; it runs ICU's. ICU
 * rejects a few things the JVM accepts, and the failure only shows on a
 * phone: these JVM unit tests compile the pattern happily. Version 0.2.7058
 * crashed at start on the owner's Pixel because `MessagePins` held
 * `Regex("(?U)\\s+")` - ICU threw a PatternSyntaxException while the class
 * loaded (PR #2173 added it, PR #2231 removed it). This test reads the source
 * so the same mistake cannot come back anywhere in the app.
 *
 * Refused here:
 * - the inline `U` flag, `(?U)` (also `(?iU)`, `(?U:...)`): ICU has no such
 *   flag. ICU's `\s`, `\w` and `\d` already match Unicode, so it is not needed.
 * - `UNICODE_CHARACTER_CLASS`, the same flag spelled as a constant.
 * - `CANON_EQ`, which Android's `Pattern` does not support either.
 *
 * Comment lines are skipped, so a note explaining the rule can name it.
 */
class AndroidRegexSafetyTest {

    private val inlineU = Regex("""\(\?[a-zA-Z-]*U[a-zA-Z-]*[):]""")
    private val flags = Regex("""\b(UNICODE_CHARACTER_CLASS|CANON_EQ)\b""")

    @Test
    fun `no pattern uses a regex feature Android rejects`() {
        val root = File("src/main")
        assertTrue("run from the app module: ${root.absolutePath}", root.isDirectory)
        val sources = root.walkTopDown()
            .filter { it.isFile && (it.extension == "kt" || it.extension == "java") }
            .toList()
        assertTrue("found no source to check", sources.size > 50)

        val found = sources.flatMap { file ->
            file.readLines().mapIndexedNotNull { i, line ->
                val code = line.trim()
                val comment = code.startsWith("//") || code.startsWith("*") || code.startsWith("/*")
                if (!comment && (inlineU.containsMatchIn(line) || flags.containsMatchIn(line))) {
                    "${file.path}:${i + 1}: $code"
                } else {
                    null
                }
            }
        }
        assertTrue(
            "Android's regex engine (ICU) rejects these and the app would crash on a phone. " +
                "Use a plain class instead, e.g. [\\s\\u00A0\\u2000-\\u200A...]:\n" +
                found.joinToString("\n"),
            found.isEmpty(),
        )
    }

    @Test
    fun `the check itself catches the pattern that crashed 0_2_7058`() {
        assertTrue(inlineU.containsMatchIn("""private val SPACE = Regex("(?U)\\s+")"""))
        assertTrue(inlineU.containsMatchIn("""Regex("(?iU)abc")"""))
        assertTrue(inlineU.containsMatchIn("""Regex("(?U:\\w)")"""))
        assertTrue(flags.containsMatchIn("Pattern.compile(p, Pattern.UNICODE_CHARACTER_CLASS)"))
        assertTrue(flags.containsMatchIn("Regex(p, RegexOption.CANON_EQ)"))
        // A plain group, a non-capturing group and other inline flags pass.
        assertTrue(!inlineU.containsMatchIn("""Regex("(?i)(?:ab)(?<name>c)")"""))
    }
}
