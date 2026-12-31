package com.jarvis.client.ui.theme

/**
 * The one "Glass" setting (2026-12-30: four overlapping controls became one
 * choice and one slider, with the same names on the PC and the phone). On the
 * phone, "Frosted" is Atlas's home screen widgets (widget/WidgetGlass.kt);
 * "Aurora" and "Liquid" (ui/theme/Liquid.kt) change the app's screens too.
 * Approval cards are always solid.
 */
object GlassWords {
    const val TITLE = "Glass"
    const val CAPTION = "Frosted: see-through home screen widgets. Aurora: also see-through " +
        "cards over soft colour. Liquid: also clear glass on the tabs row, which bends what " +
        "scrolls under it. Approval cards stay solid."
    const val LEVEL_TITLE = "How see-through"
    const val LEVEL_CAPTION = "Left is almost solid, right is the clearest. Small text is " +
        "drawn stronger as the glass gets clearer. Home screen widgets have three strengths."
    const val CONTRAST_NOTE =
        "High Contrast keeps everything solid, so the glass waits until you pick another theme."
}

/** What the one "Glass" row offers. */
enum class GlassChoice(val id: String, val label: String) {
    OFF("off", "Off"),
    FROSTED("frosted", "Frosted"),
    AURORA("aurora", "Aurora"),
    LIQUID("liquid", "Liquid"),
}

