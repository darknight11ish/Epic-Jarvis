package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/**
 * Picture cards in chat on the phone (docs/JARVIS-API.md section 269;
 * backend/jarvis_visuals.py). The stream says `: jarvis-visual <32 hex>` when
 * the answer has a card; the phone fetches it, draws it
 * ([com.jarvis.client.ui.parts.VisualCard], which checks it again) and offers
 * to share it or save it in the formats the PC names. The PC writes the words
 * of the file from the card the phone sends back.
 *
 * Plain functions of text and JSON, so a test can drive them.
 */
object VisualChat {

    const val PATH = "/api/chat/visual"
    const val EXPORT_PATH = "/api/chat/visual/export"

    /** The PC's own words (`jarvis_visuals.GONE`). */
    const val GONE = "This picture is no longer kept on the PC. Ask Atlas to make it again."
    const val UNREADABLE = "The card for this answer could not be shown."
    const val NOT_SAVED = "The card could not be saved. Try again."
    const val HIDDEN = "Saving is hidden while memory lists and chat history are hidden."

    /** The four formats, in the order they are offered, with their words. */
    val FORMAT_WORDS: Map<String, String> = linkedMapOf(
        "page" to "Web page",
        "picture" to "Picture (SVG)",
        "table" to "Spreadsheet (CSV)",
        "text" to "Plain text",
    )

    private val FILE_TYPES: Map<String, Pair<String, String>> = mapOf(
        "page" to (".html" to "text/html"),
        "picture" to (".svg" to "image/svg+xml"),
        "table" to (".csv" to "text/csv"),
        "text" to (".txt" to "text/plain"),
    )

    private val MARK = Regex("^:\\s*jarvis-visual\\s+([0-9a-f]{32})\\s*$")
    private val ID = Regex("^[0-9a-f]{32}$")

    fun idFromLine(line: String): String? = MARK.find(line.trim())?.groupValues?.get(1)

    fun isId(id: String?): Boolean = id != null && ID.matches(id)

    /** `/api/chat/visual?id=<id>`, or null for an id of the wrong shape. */
    fun cardPath(id: String?): String? = if (isId(id)) "$PATH?id=$id" else null

    /** One card as the PC sent it, and what it can be saved as. */
    data class Card(val visual: JsonObject, val formats: List<String>)

    sealed interface Read {
        data class Shown(val card: Card) : Read
        data class Gone(val message: String) : Read
        data class Failed(val why: String) : Read
    }

    /** `GET /api/chat/visual` -> the card, or null when it is not one this app can draw. */
    fun parseCard(obj: JsonObject): Card? {
        val visual = obj["visual"] as? JsonObject ?: return null
        if (VisualCards.check(visual) == null) return null
        val offered = (obj["formats"] as? JsonArray)
            ?.mapNotNull { (it as? JsonPrimitive)?.takeIf { p -> p.isString }?.content }
            .orEmpty()
        return Card(visual, FORMAT_WORDS.keys.filter { it in offered })
    }

    fun exportBody(visual: JsonObject, format: String): String =
        buildJsonObject {
            put("visual", visual)
            put("format", format)
        }.toString()

    /** A file the PC wrote from a card: its name, type and words. */
    data class Exported(val name: String, val mime: String, val text: String)

    /**
     * The export answer for [format], or null. The name is the PC's only when
     * it is a plain file name with the right ending; the type is this app's
     * own for the format, never the answer's.
     */
    fun parseExport(obj: JsonObject, format: String): Exported? {
        val (ext, mime) = FILE_TYPES[format] ?: return null
        val text = (obj["text"] as? JsonPrimitive)?.takeIf { it.isString }?.content ?: return null
        val said = (obj["filename"] as? JsonPrimitive)?.takeIf { it.isString }?.content.orEmpty()
        return Exported(fileName(said, ext), mime, text)
    }

    fun fileName(said: String, ext: String): String {
        val plain = said.length <= 60 && said.endsWith(ext) && !said.startsWith(".") &&
            said.all { it.isLetterOrDigit() || it == ' ' || it == '-' || it == '_' || it == '.' }
        return if (plain) said else "Atlas picture$ext"
    }
}
