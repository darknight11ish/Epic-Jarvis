package com.jarvis.client.ui.theme

import androidx.compose.runtime.ProvidableCompositionLocal
import androidx.compose.runtime.staticCompositionLocalOf

/**
 * How switches move (2026-12-20, the owner: "All, by importance", changeable in
 * Settings and by chat).
 *
 * - [IMPORTANCE]: big switches charge up when turned on (the knob
 *   winds up, snaps over, a ring and sparks, a sweep of colour across the row);
 *   everyday switches are a liquid drop (the knob stretches and squishes).
 * - [CHARGE]: every switch charges up when turned on.
 * - [DROP]: every switch is a liquid drop.
 * - [PLAIN] (the default since 2026-12-28): a calm slide.
 *
 * Turning a switch off is quiet: no ring, sparks or sweep.
 *
 * WHICH ARE BIG on the phone - the switches that let Atlas hear, see or do
 * something new: hands-free mode, "Let Atlas control this phone", "Let Atlas
 * read this phone's screen", reading this phone's notifications, the browser it
 * may drive, the scripts it may run, picture mode, and Atlas Live starting.
 * Each passes `big = true`. The PC's own list is in switch-style.js.
 */
enum class SwitchStyle { IMPORTANCE, CHARGE, DROP, PLAIN }

/** What one switch does when it changes. */
enum class SwitchEffect { NONE, PLAIN, CHARGE, DROP }

/**
 * The one place that decides. [still] is "nothing should move": Android's
 * "Remove animations" today, and where a single Motion setting would join.
 */
fun switchEffect(style: SwitchStyle, big: Boolean, on: Boolean, still: Boolean): SwitchEffect = when {
    still -> SwitchEffect.NONE
    style == SwitchStyle.PLAIN -> SwitchEffect.PLAIN
    style == SwitchStyle.CHARGE || (style == SwitchStyle.IMPORTANCE && big) ->
        if (on) SwitchEffect.CHARGE else SwitchEffect.PLAIN
    else -> SwitchEffect.DROP
}

val LocalSwitchStyle: ProvidableCompositionLocal<SwitchStyle> =
    staticCompositionLocalOf { SwitchStyle.PLAIN }

/** The Settings row's words. The labels match the desktop's (switch-style.js). */
object SwitchStyleWords {
    const val TITLE = "Switch animation"
    const val CAPTION = "By importance: big switches charge up when you turn them on, everyday ones " +
        "move like a liquid drop. Android's \"Remove animations\" makes every switch move at once."
}
