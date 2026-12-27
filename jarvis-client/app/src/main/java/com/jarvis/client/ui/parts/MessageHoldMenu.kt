package com.jarvis.client.ui.parts

import android.content.Context
import android.content.Intent
import android.os.Build
import android.view.WindowManager
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.composed
import androidx.compose.ui.draw.clip
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.onLongClick
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogWindowProvider
import com.jarvis.client.net.ReplyQuote
import com.jarvis.client.platform.PrivateClipboard
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.ui.theme.LocalMenuDim
import com.jarvis.client.ui.theme.LocalRadii

/** The press-and-hold menu's words (the desktop's message-menu.js says the same). */
object HoldWords {
    const val LABEL = "Message options"
    const val REPLY = "Reply"
    const val EDIT = "Edit"
    const val COPY = "Copy"
    const val COPY_ALL = "Copy message"
    const val SHARE = "Share"
    const val FLAG = "Flag as inaccurate"
    const val PICK = "Tap the part to copy"
}

/** One row of the menu. */
data class HoldItem(val label: String, val onClick: () -> Unit)

/**
 * Press and hold on a message. It listens first ([PointerEventPass.Initial]),
 * because the words inside take taps for their links and would otherwise
 * swallow the hold. A scroll or a moved finger is not a hold.
 */
fun Modifier.onHold(onHold: () -> Unit): Modifier = composed {
    val latest by rememberUpdatedState(onHold)
    this
        .semantics {
            onLongClick(HoldWords.LABEL) {
                latest()
                true
            }
        }
        .pointerInput(Unit) {
            awaitEachGesture {
                val down = awaitFirstDown(requireUnconsumed = false, pass = PointerEventPass.Initial)
                val moved = withTimeoutOrNull(viewConfiguration.longPressTimeoutMillis) {
                    while (true) {
                        val event = awaitPointerEvent(PointerEventPass.Initial)
                        val change = event.changes.firstOrNull { it.id == down.id } ?: break
                        if (!change.pressed) break
                        if ((change.position - down.position).getDistance() > viewConfiguration.touchSlop) break
                    }
                    true
                }
                if (moved == null) {
                    latest()
                    // The finger lifting must not also count as a tap.
                    do {
                        val event = awaitPointerEvent(PointerEventPass.Initial)
                        event.changes.forEach { it.consume() }
                    } while (event.changes.any { it.pressed })
                }
            }
        }
}

/**
 * The menu itself, over a blurred page. Darkening as well is the owner's own
 * switch ([LocalMenuDim], off to begin with). A phone that cannot blur (older
 * than Android 12, or battery saver) is darkened a little instead.
 */
@Composable
fun MessageHoldMenu(preview: String, items: List<HoldItem>, onDismiss: () -> Unit) {
    val chrome = LocalChrome.current
    val radii = LocalRadii.current
    val darken = LocalMenuDim.current
    Dialog(onDismissRequest = onDismiss) {
        BlurBehind(darken)
        Column(
            Modifier
                .fillMaxWidth()
                .clip(radii.cardShape)
                .background(chrome.surface1)
                .verticalScroll(rememberScrollState())
                .padding(vertical = 8.dp),
        ) {
            Text(
                preview,
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textMid,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp),
            )
            items.forEach { item ->
                Text(
                    item.label,
                    style = MaterialTheme.typography.bodyLarge,
                    color = chrome.textHi,
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(min = 48.dp)
                        .clickable(role = Role.Button, onClick = item.onClick)
                        .padding(horizontal = 16.dp, vertical = 12.dp),
                )
            }
        }
    }
}

@Composable
private fun BlurBehind(darken: Boolean) {
    val window = (LocalView.current.parent as? DialogWindowProvider)?.window ?: return
    val context = LocalContext.current
    SideEffect {
        var blurred = false
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S &&
            context.getSystemService(WindowManager::class.java)?.isCrossWindowBlurEnabled == true
        ) {
            window.addFlags(WindowManager.LayoutParams.FLAG_BLUR_BEHIND)
            window.attributes = window.attributes.apply { blurBehindRadius = 48 }
            blurred = true
        }
        window.setDimAmount(
            when {
                darken -> 0.6f
                blurred -> 0f
                else -> 0.4f
            },
        )
    }
}

/** Hand [text] to Android's share sheet. */
fun shareWords(context: Context, text: String) {
    val intent = Intent(Intent.ACTION_SEND).apply {
        type = "text/plain"
        putExtra(Intent.EXTRA_TEXT, text)
    }
    context.startActivity(Intent.createChooser(intent, null))
}

/** Pick one part of a longer message, to copy or reply to. */
@Composable
fun PickPart(title: String, parts: List<String>, onPick: (String) -> Unit, onDismiss: () -> Unit) {
    val chrome = LocalChrome.current
    val radii = LocalRadii.current
    Dialog(onDismissRequest = onDismiss) {
        Column(
            Modifier
                .fillMaxWidth()
                .clip(radii.cardShape)
                .background(chrome.surface1)
                .verticalScroll(rememberScrollState())
                .padding(16.dp),
        ) {
            Text(title, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
            parts.forEach { part ->
                Text(
                    part,
                    style = MaterialTheme.typography.bodyMedium,
                    color = chrome.textHi,
                    maxLines = 4,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier
                        .fillMaxWidth()
                        .clickable(role = Role.Button) { onPick(part) }
                        .padding(vertical = 12.dp),
                )
            }
        }
    }
}

/**
 * The menu for one message, from holding it: Reply, Edit, Copy, Copy message,
 * Share and, on an answer that can be marked, "Flag as inaccurate". Each row
 * appears only when its callback is given. [more] adds rows at the end.
 */
@Composable
fun MessageHold(
    text: String,
    onDismiss: () -> Unit,
    onReply: ((String) -> Unit)? = null,
    onEdit: ((String) -> Unit)? = null,
    onFlag: (() -> Unit)? = null,
    more: List<HoldItem> = emptyList(),
) {
    val context = LocalContext.current
    var picking by remember { mutableStateOf("") }
    val parts = remember(text) { ReplyQuote.parts(text) }
    if (picking.isNotEmpty()) {
        val copying = picking == HoldWords.COPY
        PickPart(
            title = if (copying) HoldWords.PICK else ReplyQuote.PICK,
            parts = parts,
            onPick = { part ->
                if (copying) PrivateClipboard.copy(context, part) else onReply?.invoke(part)
                onDismiss()
            },
            onDismiss = onDismiss,
        )
        return
    }
    fun done(action: () -> Unit): () -> Unit = {
        action()
        onDismiss()
    }
    val items = buildList {
        if (onReply != null) {
            add(
                HoldItem(HoldWords.REPLY) {
                    if (parts.size > 1) {
                        picking = HoldWords.REPLY
                    } else {
                        onReply(text)
                        onDismiss()
                    }
                },
            )
        }
        if (onEdit != null) add(HoldItem(HoldWords.EDIT, done { onEdit(text) }))
        // One part is the whole message, so only "Copy message" is offered.
        if (parts.size > 1) add(HoldItem(HoldWords.COPY) { picking = HoldWords.COPY })
        add(HoldItem(HoldWords.COPY_ALL, done { PrivateClipboard.copy(context, text) }))
        add(HoldItem(HoldWords.SHARE, done { shareWords(context, text) }))
        if (onFlag != null) add(HoldItem(HoldWords.FLAG, done(onFlag)))
        more.forEach { add(HoldItem(it.label, done(it.onClick))) }
    }
    MessageHoldMenu(preview = text, items = items, onDismiss = onDismiss)
}
