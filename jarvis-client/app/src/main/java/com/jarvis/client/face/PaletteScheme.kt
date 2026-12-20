package com.jarvis.client.face

import androidx.compose.ui.graphics.Color

/**
 * Which palette the faces paint with: the owner's pick 5A (2026-12-13), the
 * palette redone in OKLCH, "with the ability to be changeable".
 *
 * [EVEN] is the OKLCH redo ([PaletteEven]) and the default. [CLASSIC] is the
 * palette as it was ([Palette]). Bindings, the shared appearance document,
 * the spec and every golden file keep the classic colours as the colours'
 * IDENTITY - a binding still holds `Palette.EMBER_4` - and the scheme is
 * applied only as paint, at the moment a face resolves its colours. So a pick
 * means the same slot under either scheme and on either device.
 *
 * Per device, like the face size: the desktop keeps its own copy of this
 * setting (`PALETTE_SCHEMES` in faces.html, the same two ids).
 */
enum class PaletteScheme(val id: String, val label: String, val detail: String) {
    EVEN(
        "even", "Even (OKLCH)",
        "Every family's shades step up in brightness by the same amount, so fades look smooth.",
    ),
    CLASSIC("classic", "Classic", "The colours as they were before the OKLCH redo."),
    ;

    /** The paint for palette colour [c] under this scheme; anything else as is. */
    fun paint(c: Color): Color = when (this) {
        CLASSIC -> c
        EVEN -> classicToEven[c] ?: c
    }

    /** A family's five steps, deepest first, under this scheme. */
    fun steps(family: String): List<Color> = Palette.steps(family).map(::paint)

    /**
     * [bind] with every colour it paints with - its own, and those its
     * pattern brings - in this scheme. The pattern's own params are folded in
     * first, so a pattern default (solid's ice-4, temperature's amber) is
     * repainted too, not just what the owner bound.
     */
    fun paint(bind: Binding): Binding {
        if (this == CLASSIC) return bind
        val q = bind.merged
        return bind.copy(
            color = bind.color?.let(::paint),
            params = q.copy(
                color = q.color?.let(::paint),
                from = q.from?.let(::paint),
                to = q.to?.let(::paint),
                tail = q.tail?.let(::paint),
                onColor = q.onColor?.let(::paint),
                offColor = q.offColor?.let(::paint),
                quiet = q.quiet?.let(::paint),
                loud = q.loud?.let(::paint),
                colors = q.colors?.map(::paint),
                cold = q.cold?.let(::paint),
                warm = q.warm?.let(::paint),
                hot = q.hot?.let(::paint),
            ),
        )
    }

    companion object {
        val DEFAULT = EVEN

        fun byId(id: String?): PaletteScheme = entries.firstOrNull { it.id == id } ?: DEFAULT

        private val classicToEven: Map<Color, Color> =
            Palette.byId.mapNotNull { (id, c) -> PaletteEven.byId[id]?.let { c to it } }.toMap()
    }
}

/**
 * The scheme this phone's faces paint with right now. Set by
 * `AppearanceStore` from the saved setting. Left at [PaletteScheme.CLASSIC]
 * until then, so code with no store - unit tests replaying the desktop's
 * golden samples - sees exactly the spec's classic colours.
 */
object PaletteSchemes {
    @Volatile
    var active: PaletteScheme = PaletteScheme.CLASSIC
}
