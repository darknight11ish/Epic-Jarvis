package com.jarvis.client.net

import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive

/**
 * "Turn off the app lock", "switch to the light theme", "turn on picture in
 * picture" by chat or Live (2026-12-12, the owner asked that every setting can
 * be changed by asking, on the phone as well as the PC). These settings are
 * kept by THIS phone, so the PC changes nothing: it names the change in the
 * answer's `X-Jarvis-Route` as `app_setting: {"key": ..., "value": ...}`
 * (backend/jarvis_settings_registry.py `APP_SETTINGS`, docs/JARVIS-API.md) and
 * the phone applies it through the same paths as its own Settings screen -
 * so a Security change that loosens (App lock off, Hide memory lists off,
 * swipe to decide on) still asks for the fingerprint or PIN first
 * (`MainActivity.changeSecurity`).
 *
 * Only a fixed list of keys and values is read. A key this phone does not keep
 * (the PC's floating face, the PC's progress box) is ignored, and anything else
 * in the header can do no more than ask the owner a question they can cancel.
 *
 * Pure, no Android: `AppSettingRouteTest`.
 */
object AppSettingRoute {
    data class Change(val key: String, val value: String)

    private val ON_OFF = listOf("on", "off")

    /** This phone's own keys, and what each may be set to. */
    val PHONE_KEYS: Map<String, List<String>> = mapOf(
        "follow_system" to ON_OFF,
        "heard_sound" to ON_OFF,
        "keep_reading" to ON_OFF,
        "tidy_speech" to ON_OFF,
        "theme" to listOf("reactor", "daylight", "contrast"),
        // The one "Glass" choice (Look.glassChoice); low/medium/high/more/less
        // move its "How see-through" slider and turn it on.
        "glass" to listOf(
            "off", "on", "frosted", "aurora", "liquid", "low", "medium", "high", "more", "less",
        ),
        // The Aurora Glass theme (2026-12-30): Look.liquid; more/less move
        // Look.liquidClear a step and turn it on.
        "aurora_glass" to listOf("off", "on", "more", "less"),
        "liquid_glass" to listOf("off", "on", "more", "less"),
        // The one Motion setting (2026-12-21): Look.motionChoice.
        "motion" to listOf("still", "calm", "standard", "lively", "liquid", "scifi", "custom"),
        "animation_speed" to listOf("half", "three_quarters", "full", "faster", "slower"),
        "animation_rate" to listOf("screen", "60"),
        "animation_theme_colours" to ON_OFF,
        "startup_animation" to listOf("ribbon", "sky", "map", "pleiades", "off"),
        "startup_colour" to listOf("theme", "change"),
        "startup_speed" to listOf(
            "x025", "x030", "x050", "x075", "x100", "x125", "x150", "x175", "x200",
            "faster", "slower", "default",
        ),
        "motion_faces" to ON_OFF,
        "motion_switches" to ON_OFF,
        "motion_pages" to ON_OFF,
        "motion_cards" to ON_OFF,
        "motion_hourglass" to ON_OFF,
        "motion_checkmark" to ON_OFF,
        "motion_plane" to ON_OFF,
        "motion_fill" to ON_OFF,
        "motion_padlock" to ON_OFF,
        "motion_moon" to ON_OFF,
        // How switches move (2026-12-20): Look.toggleStyle, by its id.
        "toggle_style" to listOf("importance", "charge", "drop", "plain"),
        // The floating "Atlas needs you" card (2026-12-19): Look.needsYouCard.
        "needs_you_card" to ON_OFF,
        // Text size, and this phone's media volume (2026-12-22).
        "text_size" to listOf("90", "100", "120", "130", "150", "bigger", "smaller"),
        "text_font" to listOf("atlas", "system", "easy"),
        "phone_volume" to listOf(
            "up", "down", "mute", "unmute",
            "0", "10", "20", "30", "40", "50", "60", "70", "80", "90", "100",
        ),
        // Dots on the tabs row, and thumbs under every answer (2026-12-19).
        "tab_dots" to ON_OFF,
        // Simple Home (2026-12-26): Look.simpleHome.
        "simple_home" to ON_OFF,
        // Where Home's tabs sit (Look.tabsAtBottom).
        "tabs_position" to listOf("top", "bottom"),
        "answer_thumbs" to ON_OFF,
        "answer_steps" to ON_OFF,
        "answer_usage" to ON_OFF,
        "task_board" to ON_OFF,
        "job_card" to ON_OFF,
        // The glass look, dots on tabs and job cards together (2026-12-24).
        "visual_extras" to ON_OFF,
        "floating_bubble" to ON_OFF,
        // The Overlay's small floating icon, and its size (2026-12-16).
        "floating_icon" to ON_OFF,
        "floating_size" to listOf("small", "medium", "large", "huge", "bigger", "smaller"),
        "pip" to listOf("off", "face", "thread", "live"),
        "app_lock" to ON_OFF,
        "private_lists" to ON_OFF,
        "swipe_to_decide" to ON_OFF,
        // Atlas's lock (2026-12-26). The phone asks for the current one first.
        "unlock_method" to listOf("phone", "fingerprint", "atlas_pin", "atlas_pattern"),
        // "When I call the assistant (power button)" (voice/WaysIn.kt).
        "assistant_call" to listOf("listen", "live_background", "live_screen", "chat"),
        // The phone's own voice, look and update settings, by asking
        // (2026-12-20, the settings review; the owner's "7b").
        "interrupt" to listOf("voice", "tap", "off"),
        "live_talk_over" to listOf("pause", "lower"),
        "idle_ping" to listOf("off", "45s", "60s", "2m"),
        // Battery saving (2026-12-26): none of these touches security.
        "battery_notice" to ON_OFF,
        "battery_update_check" to ON_OFF,
        "battery_mode" to listOf("off", "saver", "low"),
        "battery_pause_wake" to ON_OFF,
        "offline_retry" to listOf("30s", "2m", "5m"),
        "free_ai_memory" to ON_OFF,
        "download_resume" to ON_OFF,
        "haptics" to listOf("off", "light", "normal", "strong"),
        "activity_panel" to listOf("off", "devices", "always"),
        "idle_new" to listOf("30m", "10m", "1h", "4h", "never"),
        "wake_away" to ON_OFF,
        "quick_stop" to ON_OFF,
        "update_checks" to ON_OFF,
        "live_look" to listOf("full", "classic"),
        // The three Quick Settings tiles (2026-12-24). Every job is one tap in
        // the app already, so nothing here asks for a fingerprint.
        "quick_tile_1" to listOf("none", "focus", "timer", "brief_me", "stop_everything", "pc_play_pause"),
        "quick_tile_2" to listOf("none", "focus", "timer", "brief_me", "stop_everything", "pc_play_pause"),
        "quick_tile_3" to listOf("none", "focus", "timer", "brief_me", "stop_everything", "pc_play_pause"),
    )

    /** The Text size buttons on the Appearance screen, smallest first. */
    val TEXT_SCALES = listOf(0.90f, 1f, 1.10f, 1.20f, 1.30f)

    /**
     * The text size after [value] ("bigger", "smaller" or a percent), given
     * the size [now], or null when nothing would change.
     */
    fun nextTextScale(value: String, now: Float): Float? = when (value) {
        "bigger" -> TEXT_SCALES.firstOrNull { it > now + 0.001f }
        "smaller" -> TEXT_SCALES.lastOrNull { it < now - 0.001f }
        else -> value.toFloatOrNull()?.div(100f)
            ?.let { want -> TEXT_SCALES.minByOrNull { kotlin.math.abs(it - want) } }
            ?.takeIf { kotlin.math.abs(it - now) > 0.001f }
    }

    /** The theme from before the last asked-for change, for "undo that". */
    data class ThemeBefore(val themeId: String, val follow: Boolean, val toId: String)

    /** Kept while the app runs, which is as long as an undo is offered. */
    var themeBefore: ThemeBefore? = null

    const val NO_THEME_BEFORE =
        "This phone does not know which theme you had before, so nothing changed."
    const val THEME_MOVED_ON = "The theme has been changed since, so it was left as it is."

    /** Why "previous" cannot be applied now, or null when it can. */
    fun themeUndoRefusal(before: ThemeBefore?, nowId: String, following: Boolean): String? = when {
        before == null -> NO_THEME_BEFORE
        nowId != before.toId || following -> THEME_MOVED_ON
        else -> null
    }

    /** Shown when Android refuses a volume change. */
    const val VOLUME_REFUSED = "This phone would not let Atlas change the volume. Nothing changed."

    /** The lock "set the Atlas lock to …" names, or null. */
    fun unlockMethod(value: String): com.jarvis.client.data.CheckMethod? = when (value) {
        "phone" -> com.jarvis.client.data.CheckMethod.FINGERPRINT_OR_PIN
        "fingerprint" -> com.jarvis.client.data.CheckMethod.FINGERPRINT_ONLY
        "atlas_pin" -> com.jarvis.client.data.CheckMethod.ATLAS_PIN
        "atlas_pattern" -> com.jarvis.client.data.CheckMethod.ATLAS_PATTERN
        else -> null
    }

    /** The change the header names, or null. */
    fun fromRoute(header: String?): Change? {
        if (header.isNullOrBlank()) return null
        val root = runCatching { JarvisJson.parseToJsonElement(header.trim()) as? JsonObject }
            .getOrNull() ?: return null
        val body = root["app_setting"] as? JsonObject ?: return null
        val key = (body["key"] as? JsonPrimitive)?.takeIf { it.isString }?.content ?: return null
        val value = (body["value"] as? JsonPrimitive)?.takeIf { it.isString }?.content ?: return null
        // "Undo that" after a theme was asked for (2026-12-29): not a theme
        // name, so not in the list; this phone puts back the one it had.
        if (key == "theme" && value == "previous") return Change(key, value)
        val allowed = PHONE_KEYS[key] ?: return null
        return if (value in allowed) Change(key, value) else null
    }

    /**
     * Shown after "turn on the small floating icon" when Android has not yet
     * let Atlas draw over other apps: the setting is saved, and the icon
     * appears once that is allowed. Android only lets the owner allow it
     * from its own screen, so this says where.
     */
    const val FLOATING_ICON_NEEDS_OVERLAY =
        "The small floating icon is on, but Android has to let Atlas draw over other apps " +
            "first. Open Settings, go to Floating Atlas, and tap Allow \"draw over other apps\"."

    /** Shown when the icon's size changed while Floating Atlas is not the small icon. */
    const val FLOATING_SIZE_SAVED_ONLY =
        "Saved. You'll see the new size when Floating Atlas is set to the small icon " +
            "(Overlay)."

    /** Every [alreadyLine]: news that nothing changed, not a fault. */
    private val ALREADY_LINES: Set<String> by lazy {
        listOf("theme", "text_size", "text_font", "glass", "aurora_glass", "liquid_glass", "toggle_style", "motion", "pip", "floating_size", "haptics", "quick_tile_1", "unlock_method", "assistant_call", "other")
            .flatMap { key -> listOf("on", "off", "bigger", "smaller").map { alreadyLine(Change(key, it)) } }
            .toSet()
    }

    /** Whether a notice is only saying a setting was already that way. */
    fun isAlreadyLine(text: String): Boolean = text in ALREADY_LINES

    /** The line shown when the setting was already that way, so nothing changed. */
    fun alreadyLine(change: Change): String = when (change.key) {
        "theme" -> "That theme is already on."
        "text_size" -> "The text is already that size. Nothing changed."
        "text_font" -> "That font is already on. Nothing changed."
        "glass" -> "Glass is already set that way."
        "aurora_glass" -> "Aurora Glass is already set that way."
        "liquid_glass" -> "Liquid Glass is already set that way."
        "toggle_style" -> "Switches already move that way."
        "motion" -> "Motion is already set that way."
        "pip" -> "Picture in picture is already set that way."
        "floating_size" -> when (change.value) {
            "bigger" -> "The small floating icon is already as big as it goes. Nothing changed."
            "smaller" -> "The small floating icon is already as small as it goes. Nothing changed."
            else -> "The small floating icon is already that size."
        }
        "quick_tile_1", "quick_tile_2", "quick_tile_3" -> "That tile already does that. Nothing changed."
        "unlock_method" -> "Atlas's lock is already set that way. Nothing changed."
        "assistant_call" -> "The power button already does that. Nothing changed."
        "interrupt", "live_talk_over", "haptics", "activity_panel", "idle_new", "live_look",
        "idle_ping", "battery_mode", "offline_retry" ->
            "That setting is already set that way."
        else -> if (change.value == "on") "That setting is already on." else "That setting is already off."
    }
}
