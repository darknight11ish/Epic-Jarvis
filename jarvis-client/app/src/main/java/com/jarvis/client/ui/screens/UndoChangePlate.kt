package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.width
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.jarvis.client.net.UndoChange
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Kicker
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * The Undo button under an answer that changed something ([UndoChange];
 * docs/JARVIS-API.md section 132). It replaced the Inbox's undo shelf,
 * which nothing ever filled.
 *
 * Shown only for a change the PC says can still be undone. Pressing Undo asks
 * the PC, which raises its own approval card; this approves nothing. The row
 * then says how that card ended, in the PC's own words, and the button is
 * gone - after a yes, a no, or a refusal alike. One Undo per change. Held in
 * this composable's memory only: a new answer starts with none.
 */
@Immutable
internal data class UndoAnswer(
    /** The receipt ids THIS answer named (at most [UndoChange.MAX_IDS]). */
    val ids: List<String>,
    /** "Hide memory lists and chat history" is on: say so, read nothing. */
    val hidden: Boolean,
    /** [com.jarvis.client.JarvisRuntime.undoChangeRead]. A read. */
    val read: suspend (List<String>) -> UndoChange.Read,
    /** [com.jarvis.client.JarvisRuntime.undoChangeUndo]. Asks for the card; never answers it. */
    val undo: suspend (String) -> UndoChange.Press,
)

/** Where one change's row stands. [note] is the last sentence shown under it. */
private data class UndoRowState(
    val summary: String,
    val button: Boolean,
    val busy: Boolean = false,
    val note: String = "",
)

@Composable
internal fun UndoAnswerBlock(undo: UndoAnswer) {
    val ids = UndoChange.checkIds(undo.ids)
    if (ids.isEmpty()) return
    val chrome = LocalChrome.current
    if (undo.hidden) {
        Gap(8)
        Text(UndoChange.w("locked"), style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
        return
    }
    // Keyed on the answer's first change: a new answer's changes are new ids,
    // and a change added later to the same answer (a note filed after a yes)
    // keeps the rows already pressed.
    val rows = remember(ids.first()) { mutableStateMapOf<String, UndoRowState>() }
    var hiddenNow by remember(ids.first()) { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    LaunchedEffect(ids.joinToString(",")) {
        val read = undo.read(ids)
        hiddenNow = read.hidden
        // A failed read, or an older PC, offers nothing: a button that cannot
        // work is worse than none.
        if (!read.available || read.hidden) return@LaunchedEffect
        for (row in read.rows) {
            if (row.id !in ids || row.id in rows) continue
            if (row.undoable && !row.undone) {
                rows[row.id] = UndoRowState(row.summary.ifBlank { UndoChange.w("changed") }, button = true)
            }
        }
    }
    if (hiddenNow) {
        Gap(8)
        Text(UndoChange.w("locked"), style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
        return
    }
    val shown = ids.filter { it in rows }
    if (shown.isEmpty()) return

    fun press(id: String) {
        val now = rows[id] ?: return
        if (now.busy || !now.button) return
        rows[id] = now.copy(busy = true, note = UndoChange.w("asking"))
        scope.launch {
            val p = undo.undo(id)
            if (!p.waiting) {
                rows[id] = now.copy(busy = false, button = p.keepsButton, note = p.text)
                return@launch
            }
            rows[id] = now.copy(busy = true, button = false, note = p.text)
            val started = System.currentTimeMillis()
            while (System.currentTimeMillis() - started < UndoChange.GIVE_UP_MS) {
                delay(UndoChange.POLL_MS)
                val out = UndoChange.outcomeFor(undo.read(listOf(id)), id) ?: continue
                rows[id] = now.copy(busy = false, button = out.again, note = out.text)
                return@launch
            }
            rows[id] = now.copy(busy = false, button = false, note = UndoChange.w("lost"))
        }
    }

    Gap(8)
    Plate {
        Kicker(UndoChange.w("title"))
        shown.forEach { id ->
            val r = rows[id]
            if (r != null) key(id) {
                Gap(4)
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(
                        r.summary,
                        style = MaterialTheme.typography.bodyMedium,
                        color = chrome.textHi,
                        modifier = Modifier.weight(1f),
                    )
                    if (r.button) {
                        Spacer(Modifier.width(8.dp))
                        Quiet(UndoChange.w("undo"), enabled = !r.busy) { press(id) }
                    }
                }
                if (r.note.isNotEmpty()) {
                    Text(r.note, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                }
            }
        }
    }
}
