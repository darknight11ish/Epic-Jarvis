package com.jarvis.client.ui.screens

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import androidx.compose.foundation.layout.Column
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalContext
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiError
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.LooseEnds
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonObject
import java.text.DateFormat
import java.util.Date

/**
 * Coming up: "Loose ends" ([LooseEnds], 2026-12-24) - the desktop's Brain ->
 * Work -> Coming up has the same list. Nothing here runs or approves
 * anything: "Copy what to say" puts a sentence on the clipboard for the owner
 * to send themselves. Changes are held on a stale link. While the private
 * lists are hidden no line is drawn. Not drawn at all on a PC without the
 * route.
 */
@Composable
internal fun LooseEndsSection(canAct: Boolean, privateHidden: Boolean) {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var reads by remember { mutableIntStateOf(0) }
    var view by remember { mutableStateOf<LooseEnds.View?>(null) }
    var said by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var showAll by remember { mutableStateOf(false) }
    var showOlder by remember { mutableStateOf(false) }
    var settings by remember { mutableStateOf(false) }
    // A change waiting for "are you sure?", and a type to offer to switch off.
    var sure by remember { mutableStateOf<Pair<JsonObject, String>?>(null) }
    var off by remember { mutableStateOf<Pair<String, String>?>(null) }

    LaunchedEffect(reads) {
        view = when (val r = JarvisRuntime.looseEnds()) {
            is ApiResult.Ok -> LooseEnds.parse(r.value)
            is ApiResult.Failed -> {
                if (r.error != ApiError.NotFound) said = JarvisRuntime.noticeFor(r.error)
                null
            }
        }
    }
    val v = view ?: run {
        said?.let { Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid) }
        return
    }

    fun change(body: JsonObject) {
        if (busy) return
        busy = true
        said = null
        scope.launch {
            try {
                when (val r = JarvisRuntime.changeLooseEnds(body)) {
                    is ApiResult.Ok ->
                        if (LooseEnds.needsConfirm(r.value)) {
                            sure = body to LooseEnds.message(r.value)
                        } else {
                            said = LooseEnds.message(r.value)
                            off = LooseEnds.askOff(r.value)
                        }
                    is ApiResult.Failed ->
                        said = if (r.error == ApiError.NotFound) LooseEnds.MISSING
                        else JarvisRuntime.noticeFor(r.error)
                }
                reads++
            } finally {
                busy = false
            }
        }
    }

    fun copy(words: String) {
        val clipboard = context.getSystemService(Context.CLIPBOARD_SERVICE) as? ClipboardManager ?: return
        clipboard.setPrimaryClip(ClipData.newPlainText(LooseEnds.TITLE, words))
        said = LooseEnds.COPIED
    }

    val enabled = canAct && !busy

    @Composable
    fun action(label: String, on: Boolean = enabled, onClick: () -> Unit) {
        TextButton(enabled = on, onClick = onClick) { Text(label) }
    }

    @Composable
    fun line(item: LooseEnds.Item) {
        Gap(8)
        Text(item.title, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
        val day = if (item.at > 0) DateFormat.getDateInstance().format(Date(item.at * 1000)) else ""
        Text(listOf(item.why, day, item.where).filter { it.isNotEmpty() }.joinToString(" · "),
            style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        if (item.say.isNotEmpty()) action("Copy what to say", on = true) { copy(item.say) }
        action("Pick a time") {
            copy(item.remindSay)
            change(LooseEnds.actBody("keep", item.key))
        }
        action(if (item.pinned) "Stop keeping" else "Keep") {
            change(LooseEnds.actBody(if (item.pinned) "unkeep" else "keep", item.key))
        }
        if (item.guess) {
            action("Not unfinished") { change(LooseEnds.actBody("not_unfinished", item.key)) }
        } else {
            action("Done") { change(LooseEnds.actBody("done", item.key)) }
            action("Drop it") { change(LooseEnds.actBody("drop", item.key)) }
        }
    }

    @Composable
    fun choices(label: String, key: String, rows: List<LooseEnds.Choice>) {
        Gap(8)
        Text(label, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
        rows.forEach { c ->
            action(if (c.picked) "• ${c.label}" else c.label) { change(LooseEnds.setBody(key, c.value)) }
        }
    }

    Column {
        Gap(12)
        Text(LooseEnds.TITLE, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
        Text(LooseEnds.INTRO, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        if (v.why.isNotEmpty()) {
            Text(v.why, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        }
        if (privateHidden) {
            // Counts only, like the lists above: no line, no title.
            if (v.count > 0) Text("${v.count} still open.", color = chrome.textMid)
            return@Column
        }
        if (v.on) {
            if (v.sure.isEmpty()) Text(LooseEnds.EMPTY, color = chrome.textLo)
            (if (showAll) v.sure else v.sure.take(v.shown)).forEach { line(it) }
            if (v.sure.size > v.shown) {
                action(if (showAll) "Show fewer" else "Show all ${v.sure.size}", on = true) { showAll = !showAll }
            }
            if (v.maybe.isNotEmpty()) {
                Gap(8)
                Text("May be unfinished", style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                v.maybe.forEach { line(it) }
            }
            if (v.old.isNotEmpty()) {
                action("Older (${v.old.size})", on = true) { showOlder = !showOlder }
                if (showOlder) v.old.forEach { line(it) }
            }
        }
        said?.let { Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid) }
        action("Loose ends settings", on = true) { settings = !settings }
        if (settings) {
            action(if (v.on) "Turn the list off" else "Turn the list on") {
                change(LooseEnds.setBody("on", kotlinx.serialization.json.JsonPrimitive(!v.on)))
            }
            v.catchUp?.let { catchUp ->
                action("${LooseEnds.CATCH_UP}: ${if (catchUp) "on" else "off"}") {
                    change(LooseEnds.setBody("catch_up", kotlinx.serialization.json.JsonPrimitive(!catchUp)))
                }
            }
            choices("What Loose ends shows", "show", v.show)
            Text(v.guessWarning, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            choices("Fade after", "fade_days", v.fade)
            choices("Delete after", "delete_days", v.delete)
            v.oldCards?.let { oldCards ->
                action("${LooseEnds.OLD_CARDS}: ${if (oldCards) "on" else "off"}") {
                    change(LooseEnds.setBody("cards", kotlinx.serialization.json.JsonPrimitive(!oldCards)))
                }
            }
            Gap(8)
            v.types.filter { !it.guess || v.guesses }.forEach { t ->
                action("${t.label}: ${if (t.on) "on" else "off"}") { change(LooseEnds.typeBody(t.id, !t.on)) }
            }
            action("Clear the list") { change(LooseEnds.clearBody()) }
        }
    }

    sure?.let { (body, question) ->
        AlertDialog(
            onDismissRequest = { sure = null },
            text = { Text(question) },
            confirmButton = {
                TextButton(enabled = enabled, onClick = {
                    sure = null
                    change(LooseEnds.confirmed(body))
                }) { Text("Yes, remove") }
            },
            dismissButton = { TextButton(onClick = { sure = null }) { Text("Cancel") } },
        )
    }
    off?.let { (type, question) ->
        AlertDialog(
            onDismissRequest = { off = null },
            text = { Text(question) },
            confirmButton = {
                TextButton(enabled = enabled, onClick = {
                    off = null
                    change(LooseEnds.typeBody(type, false))
                }) { Text("Stop listing") }
            },
            dismissButton = { TextButton(onClick = { off = null }) { Text("Keep listing") } },
        )
    }
}
