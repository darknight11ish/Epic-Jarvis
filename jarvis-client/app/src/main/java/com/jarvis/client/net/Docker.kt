package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull

/**
 * Docker: the containers Jarvis itself uses on this PC, and a start or stop for
 * one (backend/jarvis_docker.py; the owner's request of 2026-10-09, "add more
 * docker integration into jarvis that can be toggled with settings inside both
 * the android app and desktop program"; docs/DOCKER-INTEGRATION-DESIGN.md).
 *
 * Docker is used for exactly ONE thing in Jarvis today: SearXNG, the default
 * web-search provider (`jarvis_search.py:121-122`, `needs_docker` at `:1303`).
 * Until now it was started by hand from `docker/searxng/docker-compose.yml`.
 *
 * WHAT THE PC WILL AND WILL NOT DO, said here because the phone must not
 * suggest otherwise:
 *
 *  * it lists only the containers on ITS OWN list ([Service.ours]), never every
 *    container on the machine - a container it did not create is shown as not
 *    its own and no button touches it;
 *  * it never downloads an image. A start whose image is not already on the PC
 *    comes back refused ([Service.canStart] false, and the PC's own sentence in
 *    [Service.why]) rather than pulling one;
 *  * a start raises ONE approval card and changes nothing until it is approved;
 *    a stop only ever makes Jarvis do less, so it is instant;
 *  * a container published beyond this PC's own loopback, or running
 *    privileged, is never touched.
 *
 * THE WORDS ARE THE PC'S OWN. `GET /api/docker/containers` carries the whole
 * `WORDS` table from `backend/jarvis_docker.py` under `words`, and [View.said]
 * reads a sentence out of it - so both apps show the same thing, word for word,
 * instead of this file keeping a second copy that could drift. The constants
 * below are only fallbacks for a PC whose backend is older than this screen.
 *
 * Pure Kotlin (no Android), so a JVM test can run it against the PC's real
 * answer shape.
 */
object Docker {
    /** The list, read-only. */
    const val PATH_LIST = "/api/docker/containers"

    /** One start or stop. */
    const val PATH_SERVICE = "/api/docker/service"

    const val START = "start"
    const val STOP = "stop"
    const val AUTO_ON = "auto_on"
    const val AUTO_OFF = "auto_off"

    // --- fallbacks only: the PC sends these in `words` ---------------------
    const val TITLE = "Docker"
    const val DETAIL =
        "Jarvis can start and stop the containers it uses on this PC. They answer on this PC " +
            "only, never the home network and never the internet."
    const val UNREAD = "Could not read this from your PC."
    const val ASKING = "Asking your PC…"
    const val WAITING = "Waiting for your approval."
    const val RUNNING = "Running"
    const val STOPPED = "Stopped"
    const val NOT_HERE = "Not on this PC yet"
    const val NOT_OURS = "Not one of Jarvis's"
    const val WAITING_LINK = "Waiting for the connection to your PC."

    /** The sentence shown while a start waits for its approval card. */
    const val OPENS_A_CARD = "Starting a service asks for your approval on the PC."

    private fun JsonObject?.text(key: String): String? =
        (this?.get(key) as? JsonPrimitive)?.takeIf { it.isString }?.content?.trim()
            ?.takeIf { it.isNotEmpty() }

    /** A real JSON true only - the string "true" is not one. */
    private fun JsonObject?.flag(key: String): Boolean? =
        (this?.get(key) as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull

    /** One container on Jarvis's own list. */
    data class Service(
        val key: String,
        /** The container's name on this PC. */
        val container: String,
        /** One plain line: what breaks if this is down. */
        val provides: String,
        /** Where it answers - always this PC's own loopback. */
        val url: String,
        val published: String,
        /** The image and tag Jarvis's list expects. */
        val pinnedImage: String,
        /** True only when the live container matches that list exactly. */
        val ours: Boolean,
        val present: Boolean,
        val running: Boolean,
        val status: String,
        /** True only when the image is already on the PC (never a download). */
        val canStart: Boolean,
        val canStop: Boolean,
        /** The PC's own sentence about anything wrong here, or "". */
        val why: String,
    ) {
        /** What the row says in one word. */
        val stateWord: String
            get() = when {
                !present -> NOT_HERE
                !ours -> NOT_OURS
                running -> RUNNING
                else -> STOPPED
            }
    }

    /**
     * `GET /api/docker/containers`, as the row reads it - the reference is
     * `view()` in backend/jarvis_docker.py. [available] is false for anything
     * that is not the PC's exact shape: never a guess.
     */
    data class View(
        /** True when the Docker engine on the PC answered at all. */
        val docker: Boolean,
        val services: List<Service>,
        /** The PC's own sentences, exactly as jarvis_docker.WORDS holds them. */
        val words: Map<String, String>,
        /** The PC's plain reason when Docker is not answering, or "". */
        val why: String,
        val available: Boolean,
    ) {
        /** The title, in the PC's own words when it sent any. */
        val title: String get() = words["title"] ?: TITLE

        /** The line under the title, in the PC's own words when it sent any. */
        val detail: String get() = words["detail"] ?: DETAIL

        /** One of the PC's sentences, with `{name}` filled in. */
        fun said(key: String, name: String = ""): String =
            (words[key] ?: "").replace("{name}", name).replace("{container}", name)

        /** What the row shows when the list itself could not be read. */
        val line: String
            get() = when {
                !available -> UNREAD
                !docker -> why.ifEmpty { UNREAD }
                services.isEmpty() -> UNREAD
                else -> ""
            }
    }

    private fun service(el: JsonObject): Service? {
        val key = el.text("service") ?: return null
        return Service(
            key = key,
            container = el.text("container").orEmpty(),
            provides = el.text("provides").orEmpty(),
            url = el.text("url").orEmpty(),
            published = el.text("published").orEmpty(),
            pinnedImage = el.text("pinned_image").orEmpty(),
            ours = el.flag("ours") == true,
            present = el.flag("present") == true,
            running = el.flag("running") == true,
            status = el.text("status").orEmpty(),
            canStart = el.flag("can_start") == true,
            canStop = el.flag("can_stop") == true,
            why = el.text("why").orEmpty(),
        )
    }

    /** The `words` object the PC sends, or an empty map for an older backend. */
    private fun words(el: JsonObject?): Map<String, String> {
        val o = el ?: return emptyMap()
        val out = LinkedHashMap<String, String>()
        for ((k, v) in o) {
            (v as? JsonPrimitive)?.takeIf { it.isString }?.content?.trim()
                ?.takeIf { it.isNotEmpty() }?.let { out[k] = it }
        }
        return out
    }

    /**
     * Parses the answer. A body that is not the PC's shape reads as NOT
     * available rather than as an empty, healthy list - the difference matters,
     * because an empty list would look like "nothing to start".
     */
    fun view(status: JsonObject?): View {
        if (status == null || status["docker"] == null) {
            return View(false, emptyList(), words(status?.get("words") as? JsonObject), "", false)
        }
        val list = (status["services"] as? JsonArray)
            ?.mapNotNull { service(it as? JsonObject ?: return@mapNotNull null) }
            .orEmpty()
        return View(
            docker = status.flag("docker") == true,
            services = list,
            words = words(status["words"] as? JsonObject),
            why = status.text("why").orEmpty(),
            available = true,
        )
    }

    /** "Start web search by itself" as the PC reports it, or null on an older PC. */
    data class Auto(val on: Boolean, val waiting: Boolean, val last: String)

    fun auto(status: JsonObject?): Auto? {
        val a = status?.get("auto_start") as? JsonObject ?: return null
        return Auto(
            on = a.flag("on") == true,
            waiting = a.flag("waiting") == true,
            last = (a["last"] as? JsonObject).text("message").orEmpty(),
        )
    }

    /** The body that turns the switch on (one card) or off (at once). */
    fun autoBody(on: Boolean): String = "{\"action\":\"${if (on) AUTO_ON else AUTO_OFF}\"}"

    /** The body for one start or stop, or null when it is not one of the two. */
    fun body(service: String, action: String): String? {
        if (service.isBlank() || action !in listOf(START, STOP)) return null
        if (service.any { !(it.isLetterOrDigit() || it == '-' || it == '_' || it == '.') }) return null
        return "{\"service\":\"$service\",\"action\":\"$action\"}"
    }
}
