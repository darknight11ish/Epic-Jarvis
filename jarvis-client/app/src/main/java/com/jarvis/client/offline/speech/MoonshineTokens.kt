package com.jarvis.client.offline.speech

import java.io.ByteArrayOutputStream
import java.nio.ByteBuffer
import java.nio.charset.CodingErrorAction

/**
 * Turns Moonshine's token ids back into words, the way Moonshine's own
 * `transcribe()` does with `tokenizer.decode(skip_special_tokens=True)`.
 *
 * The phone only ever decodes, so it carries just each id's piece, in id order
 * (`assets/speech/moonshine-tiny/tokens.txt`, written by
 * `tools/gen_moonshine_tokens.py` from Moonshine's tokenizer.json). An empty
 * line is a special id (`<unk>`, `<s>`, `</s>`, the `<<ST_n>>` markers), which
 * is skipped.
 *
 * The tokenizer's decoder is four steps, done here in the same order:
 * "▁" becomes a space, `<0xNN>` pieces become the raw bytes they name (UTF-8),
 * everything is joined, and one leading space is removed.
 *
 * Pure: no Android, so a JVM test runs it against the real token list.
 */
class MoonshineTokens(private val pieces: List<String>) {

    val size: Int get() = pieces.size

    fun decode(ids: List<Int>): String {
        val out = StringBuilder()
        val bytes = ByteArrayOutputStream()
        fun flush() {
            if (bytes.size() > 0) {
                out.append(utf8(bytes.toByteArray()))
                bytes.reset()
            }
        }
        for (id in ids) {
            val piece = pieces.getOrNull(id) ?: continue
            if (piece.isEmpty()) continue
            val b = byteOf(piece)
            if (b != null) {
                bytes.write(b)
            } else {
                flush()
                out.append(piece.replace(SPACE_MARK, ' '))
            }
        }
        flush()
        return if (out.startsWith(" ")) out.substring(1) else out.toString()
    }

    companion object {
        const val SPACE_MARK = '▁'
        private val BYTE = Regex("<0x([0-9A-Fa-f]{2})>")

        /** Reads `tokens.txt`: one piece per line, `\\`, `\r` and `\n` escaped. */
        fun parse(text: String): MoonshineTokens {
            val lines = text.split('\n')
            // The file ends with a line break; that last empty string is not an id.
            val body = if (lines.isNotEmpty() && lines.last().isEmpty()) lines.dropLast(1) else lines
            return MoonshineTokens(body.map(::unescape))
        }

        internal fun unescape(line: String): String {
            if ('\\' !in line) return line
            val sb = StringBuilder(line.length)
            var i = 0
            while (i < line.length) {
                val c = line[i]
                if (c == '\\' && i + 1 < line.length) {
                    when (line[i + 1]) {
                        'n' -> { sb.append('\n'); i += 2; continue }
                        'r' -> { sb.append('\r'); i += 2; continue }
                        '\\' -> { sb.append('\\'); i += 2; continue }
                    }
                }
                sb.append(c)
                i++
            }
            return sb.toString()
        }

        private fun byteOf(piece: String): Int? =
            BYTE.matchEntire(piece)?.groupValues?.get(1)?.toInt(16)

        private fun utf8(b: ByteArray): String =
            Charsets.UTF_8.newDecoder()
                .onMalformedInput(CodingErrorAction.REPLACE)
                .onUnmappableCharacter(CodingErrorAction.REPLACE)
                .decode(ByteBuffer.wrap(b))
                .toString()
    }
}
