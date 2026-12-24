package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull

/**
 * How much disk each installed model takes, and removing one
 * (docs/JARVIS-API.md, "Model disk space"). Every word about a model is the
 * PC's own; installed models only, so nothing here is a catalogue.
 */
object ModelDisk {
    const val DISK_PATH = "/api/models/disk"
    const val REMOVE_PATH = "/api/models/remove"

    const val SCOPE =
        "Removing one raises an approval card first. It can only be got back by downloading it again."

    const val OLD_PC =
        "Update Atlas on the PC once, then model sizes show here."

    data class Model(
        val name: String,
        val size: String,
        val presets: List<String>,
        val removable: Boolean,
        val whyNot: String,
    )

    data class View(
        val total: String,
        val free: String,
        val drive: String,
        val models: List<Model>,
        val pending: List<String>,
        val lastSaid: String,
    )

    fun view(doc: JsonObject): View? {
        val rows = doc["models"] as? JsonArray ?: return null
        return View(
            total = doc.text("total_words"),
            free = doc.text("free_words"),
            drive = doc.text("drive"),
            models = rows.filterIsInstance<JsonObject>().map { row ->
                Model(
                    name = row.text("name"),
                    size = row.text("size_words"),
                    presets = row.texts("presets"),
                    removable = (row["removable"] as? JsonPrimitive)?.booleanOrNull == true,
                    whyNot = row.text("why_not"),
                )
            }.filter { it.name.isNotEmpty() },
            pending = doc.texts("pending"),
            lastSaid = (doc["last"] as? JsonObject)?.text("said").orEmpty(),
        )
    }

    fun totalLine(view: View): String {
        val free = if (view.free.isEmpty()) "" else
            " ${view.drive.ifEmpty { "The model drive" }} has ${view.free} free."
        return "Models take ${view.total}.$free"
    }

    fun usedBy(model: Model): String =
        if (model.presets.isEmpty()) "No preset uses it." else "Used by ${model.presets.joinToString(", ")}."

    /** The "are you sure?" words. The card on the PC says the same things again. */
    fun question(model: Model): String {
        val losing = if (model.presets.isEmpty()) "" else
            "\n\nThese presets will stop working until you download it again: " +
                "${model.presets.joinToString(", ")}."
        return "Are you sure you want to remove ${model.name} (${model.size})?$losing" +
            "\n\nThis cannot be undone except by downloading it again."
    }

    private fun JsonObject.text(key: String): String =
        (this[key] as? JsonPrimitive)?.contentOrNull.orEmpty()

    private fun JsonObject.texts(key: String): List<String> =
        (this[key] as? JsonArray).orEmpty().mapNotNull { (it as? JsonPrimitive)?.contentOrNull }
}
