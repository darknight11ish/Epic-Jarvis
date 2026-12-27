package com.jarvis.client.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.window.SecureFlagPolicy
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ConnectAccount
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Kicker
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.TextInput
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.ui.theme.LocalRadii
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/** How often the waiting card is looked for while the app is on screen. */
private const val POLL_MS = 4_000L

/**
 * The connect card on the phone: it opens by itself when the PC is waiting for
 * an account's details ("connect my Gmail"). Screenshots are blocked while it
 * shows, and what is typed lives only in this composable (never saved state,
 * so never on disk).
 *
 * @param save asks for the fingerprint or PIN and sends the card; returns the
 *   sentence to show, and whether the card is finished with.
 */
@Composable
fun ConnectAccountHost(
    save: suspend (ConnectAccount.Card, Map<String, String>) -> Pair<String, Boolean>,
) {
    var cards by remember { mutableStateOf(emptyList<ConnectAccount.Card>()) }
    var hidden by remember { mutableStateOf(emptySet<String>()) }
    var result by remember { mutableStateOf<String?>(null) }
    val owner = LocalLifecycleOwner.current
    val scope = rememberCoroutineScope()

    LaunchedEffect(owner) {
        owner.lifecycle.repeatOnLifecycle(Lifecycle.State.RESUMED) {
            while (true) {
                cards = JarvisRuntime.connectCards()
                delay(POLL_MS)
            }
        }
    }

    result?.let { words ->
        ConnectFrame(onDismiss = { result = null }) {
            Text(words)
            Gap()
            Primary("OK", onClick = { result = null })
        }
        return
    }

    val card = cards.firstOrNull { it.id !in hidden } ?: return
    val typed = remember(card.id) { mutableStateMapOf<String, String>() }
    var status by remember(card.id) { mutableStateOf("") }
    var busy by remember(card.id) { mutableStateOf(false) }
    // Two steps (2026-12-27): what to do first, then the boxes. Nothing private
    // is on the first, so it may be screenshotted and followed.
    var ready by remember(card.id) { mutableStateOf(card.before.isEmpty()) }
    var more by remember(card.id, ready) { mutableStateOf(false) }

    // Back or a tap outside only hides it; "Cancel" is what says no.
    ConnectFrame(
        onDismiss = { typed.clear(); hidden = hidden + card.id },
        secure = ready,
    ) {
        Kicker(card.title)
        Gap(6)
        if (!ready) {
            BeforeYouStart(card, more, onMore = { more = !more })
            Gap()
            Primary("I'm ready") { ready = true }
            Gap(6)
            Secondary("Cancel") {
                hidden = hidden + card.id
                scope.launch { JarvisRuntime.connectCancel(card) }
            }
            return@ConnectFrame
        }
        if (card.points.isEmpty()) {
            Text(card.summary)
            if (card.note.isNotBlank()) {
                Gap(6)
                Text(card.note, style = MaterialTheme.typography.bodySmall)
            }
        } else {
            card.points.forEach { Text("• $it") }
            if (more) {
                Gap(6)
                Text(card.summary, style = MaterialTheme.typography.bodySmall)
                if (card.note.isNotBlank()) {
                    Gap(6)
                    Text(card.note, style = MaterialTheme.typography.bodySmall)
                }
            }
            Gap(6)
            Secondary(if (more) "Show less" else "Show more") { more = !more }
        }
        if (card.before.isNotEmpty()) {
            Gap(6)
            Secondary("Show the steps again") { ready = false }
        }
        if (card.modelNote.isNotBlank()) {
            Gap(6)
            Text("Atlas's note (unverified): " + card.modelNote, style = MaterialTheme.typography.bodySmall)
        }
        if (card.finishOnPc) {
            Gap(6)
            Text("Google sends its answer back to your PC only, so press Sign in there.")
        }
        card.fields.forEach { field ->
            Gap()
            TextInput(
                value = typed[field.name].orEmpty(),
                onValueChange = { typed[field.name] = it },
                label = field.label,
                supportingText = field.hint.ifBlank { null },
                password = field.secret,
                keyboardOptions = KeyboardOptions(
                    capitalization = KeyboardCapitalization.None,
                    autoCorrectEnabled = false,
                    keyboardType = if (field.secret) KeyboardType.Password else KeyboardType.Ascii,
                ),
            )
        }
        if (status.isNotBlank()) {
            Gap()
            Text(status)
        }
        Gap()
        if (!card.finishOnPc) {
            Primary(card.button, busy = busy, enabled = !busy) {
                val empty = ConnectAccount.emptyBox(card, typed)
                if (empty != null) {
                    status = "Fill in $empty first."
                    return@Primary
                }
                busy = true
                scope.launch {
                    val (words, done) = save(card, typed.toMap())
                    busy = false
                    if (done) {
                        typed.clear()
                        hidden = hidden + card.id
                        result = words
                    } else {
                        status = words
                    }
                }
            }
            Gap(6)
        }
        Secondary("Cancel", enabled = !busy) {
            typed.clear()
            hidden = hidden + card.id
            scope.launch { JarvisRuntime.connectCancel(card) }
        }
    }
}

@Composable
private fun BeforeYouStart(card: ConnectAccount.Card, more: Boolean, onMore: () -> Unit) {
    val uris = LocalUriHandler.current
    Text("Before you start")
    card.before.forEachIndexed { i, step ->
        Gap(6)
        Text("${i + 1}. $step")
    }
    if (card.link.isNotBlank()) {
        Gap()
        Secondary("Open the page") { runCatching { uris.openUri(card.link) } }
    }
    if (card.beforeMore.isNotEmpty()) {
        if (more) {
            card.beforeMore.forEach {
                Gap(6)
                Text("• $it", style = MaterialTheme.typography.bodySmall)
            }
        }
        Gap(6)
        Secondary(if (more) "Show less" else "Show more", onClick = onMore)
    }
}

@Composable
private fun ConnectFrame(
    onDismiss: () -> Unit,
    secure: Boolean = true,
    content: @Composable () -> Unit,
) {
    Dialog(
        onDismissRequest = onDismiss,
        // Inherit, not "off": with the app lock or private lists on, the whole
        // window is already secure and the dialog stays so.
        properties = DialogProperties(
            securePolicy = if (secure) SecureFlagPolicy.SecureOn else SecureFlagPolicy.Inherit,
        ),
    ) {
        Column(
            Modifier
                .fillMaxWidth()
                .heightIn(max = 560.dp)
                .clip(LocalRadii.current.cardShape)
                .background(LocalChrome.current.surface1)
                .verticalScroll(rememberScrollState())
                .padding(16.dp),
        ) { content() }
    }
}
