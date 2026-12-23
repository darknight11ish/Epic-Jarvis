package com.jarvis.client.ui.parts

import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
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
import com.jarvis.client.voice.TapWords
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

/** "My words" (the desktop's voice-words-settings.js): the PC's list. Forget asks first. */
@Composable
fun MyWordsPlate() {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var view by remember { mutableStateOf<TapWords.View?>(null) }
    var said by remember { mutableStateOf<String?>(null) }
    var word by remember { mutableStateOf("") }
    var asking by remember { mutableStateOf<String?>(null) }

    suspend fun load() {
        val (got, why) = JarvisRuntime.voiceFixes()
        view = got
        said = why
    }

    fun send(body: JsonObject, onOk: () -> Unit = {}) {
        scope.launch {
            val why = JarvisRuntime.voiceFix(body)
            if (why == null) {
                onOk()
                load()
            } else {
                said = why
            }
        }
    }

    LaunchedEffect(Unit) { load() }

    @Composable
    fun Item(key: String, text: String, body: JsonObject) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Text(text, style = MaterialTheme.typography.bodySmall, color = chrome.textHi,
                modifier = Modifier.weight(1f))
            Quiet(
                if (asking == key) "Really forget?" else "Forget",
                color = chrome.textLo,
                modifier = Modifier.semantics { contentDescription = "Forget $text" },
                onClick = { if (asking == key) send(body) else asking = key },
            )
        }
    }

    Plate {
        Text(TapWords.TITLE, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
        Text(TapWords.DETAIL, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        val v = view
        if (v != null) {
            OutlinedTextField(
                value = word,
                onValueChange = { word = it.take(60) },
                singleLine = true,
                label = { Text("A name or word") },
                modifier = Modifier.fillMaxWidth(),
            )
            Row {
                Quiet("Add word", enabled = word.isNotBlank(), onClick = {
                    send(buildJsonObject { put("op", "add_word"); put("word", word.trim()) }) { word = "" }
                })
                Quiet(if (v.enabled) "Stop applying fixes" else "Apply fixes again", onClick = {
                    send(buildJsonObject { put("op", "enable"); put("on", !v.enabled) })
                })
            }
            v.words.forEach { w ->
                Item("w:$w", w, buildJsonObject { put("op", "forget"); put("word", w) })
            }
            v.fixes.forEach { f ->
                Item("f:${f.id}", f.line, buildJsonObject { put("op", "forget"); put("id", f.id) })
            }
            if (v.words.isEmpty() && v.fixes.isEmpty()) {
                Text(TapWords.EMPTY, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
            }
        }
        said?.let {
            Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.warnInk)
        }
    }
}
