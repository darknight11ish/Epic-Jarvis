package com.jarvis.client.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.WhatsNew
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Kicker
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.ui.theme.LocalRadii
import kotlinx.coroutines.delay

/** While the PC cannot be reached: how often to ask again, and how long for. */
private const val RETRY_MS = 20_000L
private const val TRIES = 30

/**
 * The pop-up after an update (the owner, 2026-12-27): new features first, bug
 * fixes below, "Show more" under each. It asks the PC each time the app comes
 * to the front and shows only what this phone has not shown before, so it
 * appears once after an update and never otherwise. Reading only.
 *
 * @param wait true while something more urgent is on screen (a waiting card).
 */
@Composable
fun WhatsNewPopupHost(wait: Boolean) {
    var fresh by remember { mutableStateOf(emptyList<WhatsNew.Entry>()) }
    var days by remember { mutableStateOf(emptyList<WhatsNew.Day>()) }
    val owner = LocalLifecycleOwner.current

    LaunchedEffect(owner) {
        owner.lifecycle.repeatOnLifecycle(Lifecycle.State.RESUMED) {
            for (i in 0 until TRIES) {
                if (JarvisRuntime.isPaired()) {
                    val shown = JarvisRuntime.whatsNew()
                    if (shown.days.isNotEmpty()) {
                        val news = WhatsNew.unseen(shown.days, JarvisRuntime.settings.whatsNewSeen)
                        // Only ever set, never cleared here: coming back to the
                        // app must not take down a pop-up still being read.
                        if (news.isNotEmpty()) {
                            days = shown.days
                            fresh = news
                        }
                        break
                    }
                    // A PC that answered without the dated log is an older one.
                    if (shown.bullets.isNotEmpty()) break
                }
                delay(RETRY_MS)
            }
        }
    }

    if (wait || fresh.isEmpty()) return

    // Remembered once it is on screen, so closing it any way is enough.
    LaunchedEffect(fresh) {
        JarvisRuntime.settings.whatsNewSeen =
            WhatsNew.remember(days, JarvisRuntime.settings.whatsNewSeen)
    }

    Dialog(onDismissRequest = { fresh = emptyList() }) {
        Column(
            Modifier
                .fillMaxWidth()
                .heightIn(max = 560.dp)
                .clip(LocalRadii.current.cardShape)
                .background(LocalChrome.current.surface1)
                .verticalScroll(rememberScrollState())
                .padding(16.dp),
        ) {
            Kicker(WhatsNew.HEADING, Modifier.semantics { heading() })
            WhatsNew.lists(fresh).forEach { (title, entries) ->
                Gap()
                Text(title, Modifier.semantics { heading() }, style = MaterialTheme.typography.titleSmall)
                entries.take(WhatsNew.PER_LIST).forEach { entry -> Change(entry) }
                if (entries.size > WhatsNew.PER_LIST) {
                    Gap(6)
                    Text("And ${entries.size - WhatsNew.PER_LIST} more.", style = MaterialTheme.typography.bodySmall)
                }
            }
            Gap()
            Text(WhatsNew.POPUP_NOTE, style = MaterialTheme.typography.bodySmall)
            Gap()
            Primary(WhatsNew.GOT_IT) { fresh = emptyList() }
        }
    }
}

@Composable
private fun Change(entry: WhatsNew.Entry) {
    var open by rememberSaveable(entry.title) { mutableStateOf(false) }
    Gap(6)
    Text(entry.title, style = MaterialTheme.typography.bodyMedium)
    if (entry.detail.isNotEmpty()) {
        if (open) Text(entry.detail, style = MaterialTheme.typography.bodySmall)
        Quiet(if (open) WhatsNew.SHOW_LESS else WhatsNew.SHOW_MORE) { open = !open }
    }
}
