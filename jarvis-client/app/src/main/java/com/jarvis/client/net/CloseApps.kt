package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.put
import kotlin.math.abs

/**
 * "Close apps" (backend `jarvis_close_apps.py`, the owner's choice of
 * 2026-12-31; docs/JARVIS-API.md "Closing apps on the phone").
 *
 * The PC holds the switch and the list and asks the owner's yes. Once there is
 * one it sends a `close_apps` event with no words (`id`, `at`); this phone
 * then collects the job once and force-stops only what it names, and only what
 * [never] allows. Pure Kotlin, so `CloseAppsTest` runs it on a plain JVM.
 */
object CloseApps {
    const val EVENT = "close_apps"
    const val PATH = "/api/phone/close"
    const val FRESH_SECONDS = 120.0
    const val SHIZUKU_PACKAGE = "moe.shizuku.privileged.api"

    const val TITLE = "Close apps"
    const val DETAIL =
        "Off by default. Atlas force-stops only the apps you add below, and only after your yes " +
            "on a card (a schedule asks when you set it up). Needs the Shizuku app."
    const val WARNING =
        "A closed app sends no notifications and rings no alarms until you open it again, " +
            "and anything unsaved in it is lost."
    const val HONEST =
        "This may not save battery: Android already pauses apps you are not using, and an app " +
            "you close has to start again next time."
    const val HOW_TO =
        "To close them now, say \"close my phone apps\". To do it on a schedule, say " +
            "\"close my phone apps every night at 11\"."
    const val NOT_ADDABLE = "That one cannot be added: "
    const val REFUSED = "Atlas never closes that app."
    const val NO_HELPER = "Shizuku did not start Atlas's helper. Open Shizuku and try again."
    const val STALE = "The link to your PC was not live, so nothing was closed."
    const val SHIZUKU_LINK = "https://shizuku.rikka.app/download/"

    /** What Shizuku is doing, and what to tell the owner. [words] is null when it is ready. */
    enum class Shizuku(val words: String?) {
        READY(null),
        NOT_INSTALLED("Shizuku is not installed on this phone."),
        NOT_RUNNING(
            "Shizuku is not running. It stops when the phone restarts: open Shizuku and start " +
                "it again.",
        ),
        NOT_ALLOWED("Shizuku has not allowed Atlas yet. Open Atlas, Settings, Close apps and press Allow."),
        TOO_OLD("This Shizuku is too old. Update it."),
    }

    data class Ring(val id: String, val at: Double)

    data class App(val name: String, val packageName: String)

    data class View(val on: Boolean, val apps: List<App>, val runs: List<String>)

    private val ID = Regex("c[0-9a-f]{12}")
    private val PACKAGE = Regex("^[A-Za-z][A-Za-z0-9_]*(\\.[A-Za-z][A-Za-z0-9_]*)+$")

    fun isPackage(p: String): Boolean = PACKAGE.matches(p)

    private val NEVER_EXACT = mapOf(
        "android" to "Android itself",
        "com.android.systemui" to "Android's system screen",
        "com.android.settings" to "Android Settings",
        "com.android.phone" to "the phone",
        "com.android.server.telecom" to "the phone service",
        "com.google.android.gms" to "Google Play services",
        "com.google.android.gsf" to "Google's services",
        "com.google.android.dialer" to "the phone dialer",
        "com.google.android.apps.messaging" to "your messages app",
        "com.google.android.permissioncontroller" to "Android's permissions screen",
        "com.android.permissioncontroller" to "Android's permissions screen",
        "com.google.android.packageinstaller" to "the app installer",
        "com.android.packageinstaller" to "the app installer",
        SHIZUKU_PACKAGE to "Shizuku, which does the closing",
    )
    private val NEVER_PARTS = listOf(
        "com.jarvis." to "Atlas itself",
        "launcher" to "a home screen",
        "inputmethod" to "a keyboard",
        ".keyboard" to "a keyboard",
        "com.android.providers." to "Android's own storage",
        "tailscale" to "your private link to the PC",
        "nordvpn" to "your private link to the PC",
        "wireguard" to "a VPN",
        "openvpn" to "a VPN",
        "authenticator" to "an authenticator app",
        "deskclock" to "your clock and its alarms",
        "clockpackage" to "your clock and its alarms",
        "aegis" to "an authenticator app",
        "authy" to "an authenticator app",
    )

    /** Why Atlas never closes [pkg], or null. Banks and password managers are
     * added by the caller ([com.jarvis.client.data.AppControlStore.neverRead]). */
    fun never(pkg: String): String? {
        val p = pkg.trim().lowercase()
        return NEVER_EXACT[p] ?: NEVER_PARTS.firstOrNull { p.contains(it.first) }?.second
    }

    fun parseRing(data: JsonObject?): Ring? {
        if (data == null) return null
        val id = data.text("id") ?: return null
        val at = (data["at"] as? JsonPrimitive)?.takeIf { !it.isString }?.doubleOrNull ?: return null
        return if (ID.matches(id)) Ring(id, at) else null
    }

    fun fresh(r: Ring, nowSeconds: Double): Boolean = abs(nowSeconds - r.at) <= FRESH_SECONDS

    fun apps(body: JsonObject?): List<App> =
        (body?.get("apps") as? JsonArray).orEmpty().mapNotNull { row ->
            val o = row as? JsonObject ?: return@mapNotNull null
            val name = o.text("name") ?: return@mapNotNull null
            val pkg = o.text("package")?.takeIf(::isPackage) ?: return@mapNotNull null
            App(name, pkg)
        }

    fun view(body: JsonObject?): View? {
        if (body == null || (body["on"] as? JsonPrimitive) == null) return null
        return View(
            on = (body["on"] as? JsonPrimitive)?.contentOrNull == "true",
            apps = apps(body),
            runs = (body["runs"] as? JsonArray).orEmpty()
                .mapNotNull { (it as? JsonObject)?.text("said") }.take(5),
        )
    }

    fun action(name: String): String = buildJsonObject { put("action", name) }.toString()

    fun add(app: App): String = buildJsonObject {
        put("action", "add")
        put("name", app.name.take(40))
        put("package", app.packageName)
    }.toString()

    fun remove(app: App): String = buildJsonObject {
        put("action", "remove")
        put("package", app.packageName)
    }.toString()

    fun claim(id: String): String = buildJsonObject {
        put("action", "claim")
        put("id", id)
    }.toString()

    /** [results] pairs each app with "" (closed) or why not. */
    fun report(id: String, results: List<Pair<App, String>>): String = buildJsonObject {
        put("action", "report")
        put("id", id)
        put("closed", buildJsonArray { results.filter { it.second.isEmpty() }.forEach { add(JsonPrimitive(it.first.name)) } })
        put(
            "failed",
            buildJsonArray {
                results.filter { it.second.isNotEmpty() }.forEach { (app, why) ->
                    add(
                        buildJsonObject {
                            put("name", app.name)
                            put("why", why)
                        },
                    )
                }
            },
        )
    }.toString()

    private fun JsonObject.text(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull
}
