package com.jarvis.client.net

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull

/**
 * A mode's own look (the PC's jarvis_modes.py, 2026-12-23): "start school mode"
 * asks for calm movement, "start evening mode" for calm and dark. The PC cannot
 * set this phone's Motion or theme, so it names them in `X-Jarvis-Route` as
 * `mode_look` (`{"apply": {...}}` or `{"undo": true}`) and the phone applies them.
 *
 * Two promises: still movement and the high contrast theme, once chosen, are
 * never replaced; and undoing puts back only what the mode set and is still set,
 * so a change the owner made while the mode was on stays. The same rules as the
 * PC app's `mode-look.js`.
 */
object ModeLookRoute {

    private val MOTIONS = setOf("still", "calm", "standard", "lively", "liquid", "scifi")
    private val THEMES = setOf("reactor", "daylight", "contrast")

    /** What the route asks for. Both null with [undo] false means "a mode with no look". */
    data class Change(val undo: Boolean, val motion: String?, val theme: String?)

    /** What the last mode changed, so it can be put back. */
    data class Kept(
        val motionBefore: String? = null,
        val motionSet: String? = null,
        val themeBefore: String? = null,
        val themeSet: String? = null,
        val followBefore: Boolean = false,
    ) {
        fun encode(): String =
            listOf(motionBefore, motionSet, themeBefore, themeSet, followBefore.toString())
                .joinToString("|") { it ?: "" }

        companion object {
            fun decode(text: String?): Kept? {
                val p = text?.split("|") ?: return null
                if (p.size != 5) return null
                fun part(i: Int) = p[i].ifEmpty { null }
                return Kept(part(0), part(1), part(2), part(3), p[4] == "true")
            }
        }
    }

    /** The settings to have after this change (null: leave it), and what to remember. */
    data class Plan(val motion: String?, val theme: String?, val follow: Boolean?, val kept: Kept?)

    fun fromRoute(header: String?): Change? {
        if (header.isNullOrBlank()) return null
        val root = runCatching { JarvisJson.parseToJsonElement(header.trim()) as? JsonObject }
            .getOrNull() ?: return null
        val body = root["mode_look"] as? JsonObject ?: return null
        if ((body["undo"] as? JsonPrimitive)?.booleanOrNull == true) return Change(true, null, null)
        val want = body["apply"] as? JsonObject ?: return null
        fun read(key: String, allowed: Set<String>): String? =
            (want[key] as? JsonPrimitive)?.takeIf { it.isString }?.content?.takeIf { it in allowed }
        return Change(false, read("motion", MOTIONS), read("theme", THEMES))
    }

    fun plan(change: Change, nowMotion: String, nowTheme: String, nowFollow: Boolean, kept: Kept?): Plan {
        var motion = nowMotion
        var theme = nowTheme
        var follow = nowFollow
        // First put the last mode's look back, where it is still in place.
        if (kept != null) {
            if (kept.motionSet == nowMotion && kept.motionBefore != null) motion = kept.motionBefore
            if (kept.themeSet == nowTheme && !nowFollow && kept.themeBefore != null) {
                theme = kept.themeBefore
                follow = kept.followBefore
            }
        }
        var next = Kept()
        if (!change.undo) {
            val wantMotion = change.motion
            if (wantMotion != null && motion != "still" && motion != wantMotion) {
                next = next.copy(motionBefore = motion, motionSet = wantMotion)
                motion = wantMotion
            }
            val wantTheme = change.theme
            if (wantTheme != null && theme != "contrast" && (theme != wantTheme || follow)) {
                next = next.copy(themeBefore = theme, themeSet = wantTheme, followBefore = follow)
                theme = wantTheme
                follow = false
            }
        }
        return Plan(
            motion = motion.takeIf { it != nowMotion },
            theme = theme.takeIf { it != nowTheme },
            follow = follow.takeIf { it != nowFollow },
            kept = next.takeIf { it.motionSet != null || it.themeSet != null },
        )
    }
}
