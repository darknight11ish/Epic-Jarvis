package com.jarvis.client.ui.screens

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontFamily
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.FileHistory
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Rule
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * "File history" on the phone (the owner's ruling of 2026-12-12; shapes and
 * words are [FileHistory], the routes docs/JARVIS-API.md section 140). The
 * same three things as the desktop's Brain -> Projects -> File history drawer:
 * the copies, the difference, and "Put this version back" - which raises the
 * usual approval card and waits for it, so pressing it approves nothing.
 *
 * Never drawn while App lock or the hidden lists are on: BrainScreen's plate
 * rule drops every plate whose name does not end "-hidden", and this one is
 * "file-history". [hidden] still goes to the PC as the two flags, so a read
 * that races a lock comes back withheld.
 */
@Composable
internal fun FileHistorySection(canAct: Boolean, hidden: Boolean) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var page by remember { mutableStateOf<FileHistory.Page?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var reads by remember { mutableIntStateOf(0) }
    var openSha by remember { mutableStateOf<String?>(null) }
    var diff by remember { mutableStateOf<FileHistory.Diff?>(null) }
    var busySha by remember { mutableStateOf<String?>(null) }
    val said = remember { mutableStateMapOf<String, String>() }

    LaunchedEffect(reads, hidden) {
        val reply = JarvisRuntime.fileHistoryRead(FileHistory.SNAPSHOTS_PATH, FileHistory.snapshotsQuery(hidden))
        val problem = FileHistory.problem(reply)
        val body = reply.body
        if (problem != null || body == null) {
            error = problem ?: FileHistory.WORDS.NOT_NOW
        } else {
            page = FileHistory.page(body)
            error = null
        }
    }

    Section(FileHistory.WORDS.TITLE, trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Plate {
            Text(FileHistory.WORDS.UNDER, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Gap(8)
            error?.let {
                Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk, modifier = Modifier.liveStatus())
                Gap(8)
            }
            val p = page
            if (p == null) {
                if (error == null) {
                    Text("Asking your PC…", style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                }
            } else if (p.rows.isEmpty()) {
                Text(p.words ?: FileHistory.WORDS.EMPTY, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            } else {
                Column {
                    p.rows.forEachIndexed { i, row ->
                        if (i > 0) Rule()
                        Gap(6)
                        Text(row.label, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                        val meta = listOf(row.whenWords, FileHistory.sizeWords(row.size), row.reason)
                            .filter { it.isNotBlank() }.joinToString(" · ")
                        if (meta.isNotEmpty()) {
                            Text(meta, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                        }
                        Gap(4)
                        val open = openSha == row.sha256
                        Quiet(if (open) FileHistory.WORDS.CLOSE_DIFF else FileHistory.WORDS.SHOW_DIFF, onClick = {
                            if (open) {
                                openSha = null
                                diff = null
                            } else {
                                openSha = row.sha256
                                diff = null
                                scope.launch {
                                    val reply = JarvisRuntime.fileHistoryRead(
                                        FileHistory.DIFF_PATH, FileHistory.diffQuery(row, hidden),
                                    )
                                    val problem = FileHistory.problem(reply)
                                    val body = reply.body
                                    if (openSha == row.sha256) {
                                        diff = if (problem != null || body == null) {
                                            FileHistory.Diff("", false, problem ?: FileHistory.WORDS.NOT_NOW)
                                        } else {
                                            FileHistory.diff(body)
                                        }
                                    }
                                }
                            }
                        })
                        if (open) {
                            val d = diff
                            if (d == null) {
                                Text("Asking your PC…", style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                            } else {
                                d.words?.let {
                                    Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                                }
                                if (d.text.isNotEmpty()) {
                                    Text(
                                        d.text,
                                        style = MaterialTheme.typography.bodySmall,
                                        fontFamily = FontFamily.Monospace,
                                        color = chrome.textHi,
                                        modifier = Modifier.horizontalScroll(rememberScrollState()),
                                    )
                                }
                            }
                            Gap(6)
                        }
                        Secondary(
                            if (busySha == row.sha256) FileHistory.WORDS.WAITING else FileHistory.WORDS.RESTORE,
                            enabled = canAct && busySha == null,
                            busy = busySha == row.sha256,
                            onClick = {
                                busySha = row.sha256
                                said.remove(row.sha256)
                                scope.launch {
                                    val (blocked, reply) = JarvisRuntime.fileHistoryRestore(FileHistory.restoreBody(row))
                                    busySha = null
                                    if (blocked != null || reply == null) {
                                        said[row.sha256] = blocked ?: FileHistory.WORDS.NOT_NOW
                                        return@launch
                                    }
                                    val problem = FileHistory.problem(reply)
                                    val body = reply.body
                                    if (problem != null || body == null) {
                                        said[row.sha256] = problem ?: FileHistory.WORDS.NOT_NOW
                                        return@launch
                                    }
                                    val done = FileHistory.restored(body)
                                    said[row.sha256] = done.words ?: if (done.ok) "Done." else FileHistory.WORDS.NOT_NOW
                                    // Only a real change re-reads the list; a
                                    // denied card changed nothing.
                                    if (done.changed) reads += 1
                                }
                            },
                        )
                        said[row.sha256]?.let {
                            Gap(4)
                            Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid, modifier = Modifier.liveStatus())
                        }
                        Gap(6)
                    }
                    if (p.more) {
                        Text(
                            "Only the newest ${p.rows.size} are shown.",
                            style = MaterialTheme.typography.labelSmall,
                            color = chrome.textLo,
                        )
                    }
                }
            }
        }
    }
}
