package com.jarvis.client.ui.parts

import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import com.jarvis.client.platform.DisplayRate

/**
 * Put beside an animation that can start or run with nobody touching the
 * screen: while [moving], "Screen's full rate" keeps asking for it
 * (DisplayRate.setMoving). Never used for the face.
 */
@Composable
fun HoldFastScreen(moving: Boolean) {
    if (!moving) return
    DisposableEffect(Unit) {
        DisplayRate.motionStarted()
        onDispose { DisplayRate.motionEnded() }
    }
}
