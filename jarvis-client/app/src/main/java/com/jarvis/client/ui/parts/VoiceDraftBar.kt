package com.jarvis.client.ui.parts

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.voice.Dictated
import com.jarvis.client.voice.VoiceDraft
import kotlinx.coroutines.launch

/**
 * Record a message in pieces, listen back, drop the bad ones, then write the
 * whole thing down in one go ([VoiceDraft]). The words land in the chat box via
 * [onWords]; nothing is sent to Atlas. Not shown when the PC cannot write
 * speech down.
 */
@Composable
fun VoiceDraftBar(
    onWords: (String) -> Unit,
    modifier: Modifier = Modifier,
    onHeard: (Dictated.Words) -> Unit = {},
    /** The whole draft was an edit command ("shorter", "undo"), for a [TidyBar]. */
    onCommand: (String) -> Unit = {},
    /** Picked from More: show the recorder, not a second button to open it. */
    startOpen: Boolean = false,
) {
    val voice = JarvisRuntime.voice
    val status by voice.status.collectAsState()
    if (!status.dictateUsable) return
    val draft = JarvisRuntime.voiceDraft
    val state by draft.state.collectAsState()
    val scope = rememberCoroutineScope()
    val chrome = LocalChrome.current
    var open by remember { mutableStateOf(startOpen) }
    var phase by remember { mutableStateOf(DraftPhase.IDLE) }
    var playing by remember { mutableStateOf<Long?>(null) }
    var said by remember { mutableStateOf<String?>(null) }
    val stop = remember { java.util.concurrent.atomic.AtomicBoolean(false) }

    if (!open && state.pieces.isEmpty()) {
        Quiet(VoiceDraft.TITLE, modifier = modifier, onClick = { open = true })
        return
    }
    Column(modifier.fillMaxWidth()) {
        Text(
            "${VoiceDraft.TITLE}: ${VoiceDraft.seconds(state.totalSeconds)} of " +
                VoiceDraft.seconds(VoiceDraft.MAX_TOTAL_SECONDS),
            style = MaterialTheme.typography.labelMedium,
            color = chrome.textMid,
        )
        state.pieces.forEachIndexed { i, piece ->
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(
                    "Piece ${i + 1} · ${VoiceDraft.seconds(piece.seconds)}",
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textHi,
                    modifier = Modifier.weight(1f),
                )
                Quiet(
                    if (playing == piece.id) "Stop" else "Play",
                    enabled = phase == DraftPhase.IDLE || playing == piece.id,
                    modifier = Modifier.semantics { contentDescription = "Play back piece ${i + 1}" },
                    onClick = {
                        if (playing == piece.id) {
                            voice.stopDraftPlayback()
                        } else {
                            playing = piece.id
                            scope.launch {
                                voice.playDraftPiece(piece.wav)
                                playing = null
                            }
                        }
                    },
                )
                Quiet(
                    "Remove",
                    color = chrome.textLo,
                    enabled = phase == DraftPhase.IDLE,
                    modifier = Modifier.semantics { contentDescription = "Remove piece ${i + 1}" },
                    onClick = {
                        if (playing == piece.id) voice.stopDraftPlayback()
                        draft.remove(piece.id)
                    },
                )
            }
        }
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Quiet(
                when (phase) {
                    DraftPhase.RECORDING -> "Done with this piece"
                    else -> if (state.pieces.isEmpty()) "Record" else "Record another piece"
                },
                enabled = phase != DraftPhase.WRITING &&
                    (phase == DraftPhase.RECORDING || state.secondsLeft >= VoiceDraft.MIN_PIECE_SECONDS),
                onClick = {
                    if (phase == DraftPhase.RECORDING) {
                        stop.set(true)
                        return@Quiet
                    }
                    voice.stopDraftPlayback()
                    stop.set(false)
                    said = null
                    phase = DraftPhase.RECORDING
                    scope.launch {
                        val got = voice.recordDraftPiece(
                            maxSeconds = state.secondsLeft,
                            onLevel = {},
                            stopWhen = { stop.get() },
                        )
                        phase = DraftPhase.IDLE
                        when (got) {
                            is VoiceDraft.Recorded.No -> said = got.why
                            is VoiceDraft.Recorded.Got -> when (draft.add(got.wav, got.seconds)) {
                                VoiceDraft.Add.ADDED -> Unit
                                VoiceDraft.Add.FULL -> said = VoiceDraft.FULL
                                VoiceDraft.Add.NO_ROOM -> said = VoiceDraft.NO_ROOM
                            }
                        }
                    }
                },
            )
            if (state.pieces.isNotEmpty()) {
                Quiet(
                    if (phase == DraftPhase.WRITING) "Writing it down…" else "Write it down",
                    enabled = phase == DraftPhase.IDLE,
                    onClick = {
                        val wav = draft.combined() ?: return@Quiet
                        voice.stopDraftPlayback()
                        said = null
                        phase = DraftPhase.WRITING
                        scope.launch {
                            val got = voice.dictateDraft(wav)
                            phase = DraftPhase.IDLE
                            when (got) {
                                // The pieces go only after the words arrived: a failed
                                // send keeps the draft so nothing has to be re-recorded.
                                is Dictated.Words -> {
                                    onWords(got.text)
                                    onHeard(got)
                                    draft.clear()
                                    open = false
                                }
                                is Dictated.Command -> {
                                    onCommand(got.how)
                                    draft.clear()
                                    open = false
                                }
                                is Dictated.Nothing -> said = got.why
                            }
                        }
                    },
                )
            }
            Quiet(
                if (state.pieces.isEmpty()) "Close" else "Throw away",
                color = chrome.textLo,
                enabled = phase == DraftPhase.IDLE,
                onClick = {
                    voice.stopDraftPlayback()
                    draft.clear()
                    open = false
                },
            )
        }
        said?.let {
            Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.warnInk)
        }
        Text(VoiceDraft.NOT_SENT, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
    }
}

private enum class DraftPhase { IDLE, RECORDING, WRITING }
