package com.jarvis.client.data

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * Which windows are showing an approval card right now, so that nothing sits
 * over one (stage 0 of the floating animations design, 2026-12-24).
 *
 * Counted per window: the first card in a window shields it, the last one to
 * leave undoes that. [onScreen] is what `AvatarOverlayService` watches to hide
 * Atlas's own floating face. Called on the main thread only.
 */
object CardShield {
    private class Shielded(val undo: () -> Unit, var cards: Int = 0)

    private val windows = mutableMapOf<Any, Shielded>()
    private val up = MutableStateFlow(false)

    /** At least one approval card can be seen. */
    val onScreen: StateFlow<Boolean> = up.asStateFlow()

    /**
     * A card can now be seen in [window]. [shield] runs only for that window's
     * first card and returns how to undo itself. The returned call says this
     * card is gone; calling it again does nothing.
     */
    fun enter(window: Any, shield: () -> (() -> Unit)): () -> Unit {
        val entry = windows.getOrPut(window) { Shielded(shield()) }
        entry.cards++
        up.value = true
        var gone = false
        return {
            if (!gone) {
                gone = true
                if (--entry.cards == 0) {
                    windows.remove(window)
                    entry.undo()
                    up.value = windows.isNotEmpty()
                }
            }
        }
    }
}
