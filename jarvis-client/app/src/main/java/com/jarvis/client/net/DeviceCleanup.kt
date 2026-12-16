package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull

/**
 * "Clean up duplicate/inactive devices" on the phone (2026-12-12, the
 * phone-parity work; Gemini ruling 5.6 of 2026-11-21 set the shape).
 *
 * `POST /api/devices/cleanup` is ONE route with two doors
 * (backend/jarvis_devices.py `cleanup`):
 *  - `{"dry_run": true}` answers 200 with the plan and changes nothing - no
 *    card, no write. The phone shows it before anything can be approved;
 *  - `{"dry_run": false}` raises the PC's ONE `devices_cleanup` card and
 *    answers 202 while it waits. Nothing is removed before the yes.
 *
 * The PC keeps its three promises whichever app asks: a device used in the
 * last 30 days is kept, the last active device is kept, and the device making
 * the request is kept - so pressing it on this phone can never remove this
 * phone. The words are the desktop's (jarvis-desktop/src/devices.js).
 */
object DeviceCleanup {
    const val PATH = "/api/devices/cleanup"
    const val DRY_BODY = "{\"dry_run\":true}"
    const val RUN_BODY = "{\"dry_run\":false}"

    const val BUTTON = "Clean up duplicate/inactive devices"
    const val ASKING = "Asking your PC what it would remove…"
    const val CANCEL = "Cancel"
    const val WAITING = "Waiting for your approval on the card. Nothing has been removed yet."
    const val NO_COUNT = "The cleanup finished, but the PC did not say how many devices were removed."
    const val NO_REASON = "Nothing was removed, and the PC did not say why."
    const val OLD_PC = "This PC's Atlas cannot clean up devices yet. Update the backend, then try again."

    data class Row(val name: String, val days: Int?)
    data class Plan(val total: Int, val keep: Int, val rows: List<Row>)

    private fun JsonObject.num(key: String): Double? = (this[key] as? JsonPrimitive)?.doubleOrNull
    private fun JsonObject.text(key: String): String? = (this[key] as? JsonPrimitive)?.contentOrNull

    /** The dry run's plan; null when the answer is not one (a refusal). */
    fun plan(obj: JsonObject?): Plan? {
        obj ?: return null
        if (obj.text("ok") == "false") return null
        val rows = (obj["would_remove"] as? JsonArray).orEmpty().mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val name = o.text("name")?.takeIf { it.isNotBlank() } ?: o.text("id") ?: "a device"
            Row(name, o.num("last_seen_days")?.toInt())
        }
        val total = obj.num("total")?.toInt() ?: rows.size
        val keep = obj.num("keep_active_30d")?.toInt() ?: 0
        return Plan(total, keep, rows)
    }

    private fun plural(n: Int, word: String) = "$n $word${if (n == 1) "" else "s"}"

    fun rowWords(row: Row): String = when {
        row.days == null -> "${row.name} - never seen"
        row.days <= 0 -> "${row.name} - last seen today"
        else -> "${row.name} - last seen ${plural(row.days, "day")} ago"
    }

    fun planWords(plan: Plan): String = if (plan.rows.isNotEmpty()) {
        "${plural(plan.total, "device")} paired. ${plan.keep} active in the last " +
            "30 day${if (plan.keep == 1) "" else "s"} ${if (plan.keep == 1) "is" else "are"} kept. " +
            "${plan.rows.size} would be removed after you confirm - and the removal asks on a card first:"
    } else {
        "Nothing to clean up: ${plural(plan.total, "device")} paired, and every one has been " +
            "active in the last 30 days."
    }

    fun applyButton(plan: Plan): String = "Remove ${plural(plan.rows.size, "device")}…"

    fun asking(plan: Plan): String =
        "Asking your PC to remove ${plural(plan.rows.size, "device")}. " +
            "It will ask on a card first; nothing is removed until you answer."

    /** What the confirm said, from the PC's own answer. Never a made-up count. */
    fun applied(code: Int, obj: JsonObject?): String {
        if (code == 404 || code == 501) return OLD_PC
        if (obj?.text("ok") == "false" || code !in 200..299) {
            val why = obj?.text("error")?.trim().orEmpty()
            if (why.isEmpty()) return NO_REASON
            if (Regex("nothing (was|has been) removed", RegexOption.IGNORE_CASE).containsMatchIn(why)) return why
            return "Nothing was removed. $why"
        }
        if (code == 202 || obj?.text("waiting") == "true") return WAITING
        val removed = obj?.num("removed")?.toInt() ?: return NO_COUNT
        val kept = obj?.num("kept")?.toInt()
        return "Removed ${plural(removed, "device")}" + (kept?.let { "; kept $it" } ?: "") + "."
    }
}
