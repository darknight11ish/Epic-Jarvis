package com.jarvis.client.ui.approval

import android.app.Activity
import android.content.Context
import android.content.ContextWrapper
import android.util.Log
import android.view.Window
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.window.DialogWindowProvider
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import com.jarvis.client.data.CardShield

/**
 * Keeps other windows off an approval card for as long as it can be seen:
 * Android hides every overlay window (other apps' and Atlas's own floating
 * face, `setHideOverlayWindows`), and a tap that arrives through a window on
 * top is ignored (`filterTouchesWhenObscured`).
 *
 * "Can be seen" is composed AND the activity started: a card stays composed
 * behind other apps, where the face must still be able to say it is waiting.
 */
@Composable
internal fun ShieldApprovalCard() {
    val view = LocalView.current
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    DisposableEffect(view, lifecycle) {
        // A card in a dialog is in the dialog's window, not the activity's.
        val window = (view.parent as? DialogWindowProvider)?.window
            ?: view.context.activity()?.window
        var release: (() -> Unit)? = null
        fun leave() {
            release?.invoke()
            release = null
        }
        val watch = LifecycleEventObserver { _, event ->
            when (event) {
                Lifecycle.Event.ON_START ->
                    if (release == null && window != null) {
                        release = CardShield.enter(window) { shield(window) }
                    }
                Lifecycle.Event.ON_STOP -> leave()
                else -> Unit
            }
        }
        // Adding it replays ON_START for an activity that already started.
        lifecycle.addObserver(watch)
        onDispose {
            lifecycle.removeObserver(watch)
            leave()
        }
    }
}

private fun shield(window: Window): () -> Unit {
    val root = window.decorView
    val filtered = root.filterTouchesWhenObscured
    root.filterTouchesWhenObscured = true
    // Needs HIDE_OVERLAY_WINDOWS (a normal permission, in the manifest).
    runCatching { window.setHideOverlayWindows(true) }
        .onFailure { Log.w("CardShield", "could not hide overlay windows", it) }
    return {
        root.filterTouchesWhenObscured = filtered
        runCatching { window.setHideOverlayWindows(false) }
    }
}

private tailrec fun Context.activity(): Activity? = when (this) {
    is Activity -> this
    is ContextWrapper -> baseContext.activity()
    else -> null
}
