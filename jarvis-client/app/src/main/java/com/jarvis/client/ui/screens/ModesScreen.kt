package com.jarvis.client.ui.screens

import com.jarvis.client.ui.theme.liquidField
import com.jarvis.client.ui.theme.LocalLiquid
import com.jarvis.client.ui.theme.LocalAccent
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.Modes
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.TextInput
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/** The phone's shade of each of the PC's colour names (jarvis_modes.COLOURS). */
fun modeColour(name: String): Color = when (name) {
    "blue" -> Color(0xFF4C8DFF)
    "teal" -> Color(0xFF1FB5A8)
    "green" -> Color(0xFF3FAE5A)
    "amber" -> Color(0xFFD99A1C)
    "orange" -> Color(0xFFE8702A)
    "rose" -> Color(0xFFE0567A)
    "purple" -> Color(0xFF9A6CF0)
    else -> Color(0xFF8A93A0)
}

@Composable
internal fun ModeDot(colour: String, size: Int = 10, modifier: Modifier = Modifier) {
    Box(modifier.size(size.dp).clip(CircleShape).background(modeColour(colour)))
}

/**
 * Modes (2026-12-27; [Modes], backend/jarvis_modes.py), the phone's half of the
 * desktop's Brain -> Modes: pick the mode that is on for both, make one, change
 * one, hide or remove it. Every change is the PC's and held on a stale link
 * ([canAct]); the PC's own sentence is what is shown back.
 */
@Composable
fun ModesScreen(onBack: () -> Unit, canAct: Boolean, modifier: Modifier = Modifier) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    val view by JarvisRuntime.modes.collectAsState()
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }
    // Null: no editor. A Holder with a null mode: a new mode.
    var editing by remember { mutableStateOf<Editing?>(null) }
    var removing by remember { mutableStateOf<Modes.Mode?>(null) }

    LaunchedEffect(Unit) { JarvisRuntime.refreshModes() }

    fun send(body: String, after: () -> Unit = {}) {
        if (!canAct || busy) return
        busy = true
        said = null
        scope.launch {
            try {
                val (ok, words) = JarvisRuntime.modesWrite(body)
                said = words
                if (ok) after()
            } finally {
                busy = false
            }
        }
    }

    Column(modifier.fillMaxSize().background(chrome.surface0).liquidField(LocalLiquid.current, LocalAccent.current, chrome.cloudInk)) {
        TopBar(Modes.TITLE, onBack, subtitle = "The same mode on your PC and this phone")
        Column(
            Modifier.weight(1f).fillMaxWidth().verticalScroll(rememberScrollState())
                .padding(horizontal = 18.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            Text(Modes.UNDER, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            said?.let {
                Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid,
                    modifier = Modifier.liveStatus())
            }
            val v = view
            if (v == null) {
                Text(Modes.MISSING, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                Gap(8)
                return@Column
            }
            val open = editing
            if (open != null) {
                ModeEditor(
                    view = v,
                    mode = open.mode,
                    canSave = canAct && !busy,
                    onSave = { body -> send(body) { editing = null } },
                    onCancel = { editing = null },
                    onReset = { send(Modes.actionBody("reset", it.name)) { editing = null } },
                    onRemove = { removing = it },
                )
                Gap(12)
                return@Column
            }
            Text(
                v.active?.let { "${it.title} mode is on" } ?: Modes.NONE_ON,
                style = MaterialTheme.typography.titleSmall, color = chrome.textHi,
            )
            v.shown.forEach { m ->
                val on = v.active?.name == m.name
                Plate(outline = if (on) modeColour(m.colour) else null) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        ModeDot(m.colour)
                        Text(
                            "  " + m.title + if (on) "  ·  On" else "",
                            style = MaterialTheme.typography.titleSmall, color = chrome.textHi,
                        )
                    }
                    Text(m.summary, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        Quiet(if (on) "Turn off" else "Use", color = chrome.okInk, enabled = canAct && !busy, onClick = {
                            send(if (on) Modes.offBody() else Modes.startBody(m.name))
                        })
                        Quiet("Edit", onClick = { said = null; editing = Editing(m) })
                        Quiet("Hide", color = chrome.textMid, enabled = canAct && !busy, onClick = {
                            send(Modes.actionBody("hide", m.name))
                        })
                    }
                }
            }
            Primary("New mode", enabled = canAct && !busy, onClick = { said = null; editing = Editing(null) })
            if (v.gone.isNotEmpty()) {
                Text("Hidden and removed", style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
                v.gone.forEach { g ->
                    Quiet("Bring back ${g.name}", enabled = canAct && !busy, onClick = {
                        send(Modes.actionBody("show", g.id))
                    })
                }
            }
            if (v.rules.isNotEmpty()) {
                Text("Turns on by itself", style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
                v.rules.forEach { r ->
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(r.words, style = MaterialTheme.typography.bodySmall, color = chrome.textMid,
                            modifier = Modifier.weight(1f))
                        Quiet("Remove", color = chrome.textMid, enabled = canAct && !busy, onClick = {
                            send(Modes.actionBody("unrule", r.mode))
                        })
                    }
                }
            }
            Gap(16)
        }
    }

    removing?.let { m ->
        AlertDialog(
            onDismissRequest = { removing = null },
            title = { Text("Remove ${m.title}?") },
            text = { Text(Modes.REMOVE_ASK) },
            confirmButton = {
                TextButton(onClick = {
                    removing = null
                    send(Modes.actionBody("remove", m.name)) { editing = null }
                }) { Text("Remove it") }
            },
            dismissButton = { TextButton(onClick = { removing = null }) { Text("Keep it") } },
        )
    }
}

private class Editing(val mode: Modes.Mode?)

@Composable
private fun ModeEditor(
    view: Modes.View,
    mode: Modes.Mode?,
    canSave: Boolean,
    onSave: (String) -> Unit,
    onCancel: () -> Unit,
    onReset: (Modes.Mode) -> Unit,
    onRemove: (Modes.Mode) -> Unit,
) {
    val chrome = LocalChrome.current
    var name by remember(mode) { mutableStateOf(mode?.name ?: "") }
    var colour by remember(mode) { mutableStateOf(mode?.colour ?: "grey") }
    var picked by remember(mode) { mutableStateOf(mode?.values ?: emptyMap()) }
    var tools by remember(mode) { mutableStateOf(mode?.toolsOff ?: emptyList()) }

    Text(
        mode?.let { "Edit ${it.title}" } ?: "New mode",
        style = MaterialTheme.typography.titleSmall, color = chrome.textHi,
    )
    if (mode == null || !mode.builtin) {
        TextInput(name, { name = it.take(24) }, label = "Name, like gym or trip")
    }
    Text("Colour", style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
    Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
        view.choices["colour"].orEmpty().forEach { c ->
            Row(
                verticalAlignment = Alignment.CenterVertically,
                modifier = Modifier.semantics { contentDescription = c.name + if (colour == c.id) ", chosen" else "" },
            ) {
                ModeDot(c.id, size = if (colour == c.id) 14 else 10)
                Quiet(if (colour == c.id) "[${c.name}]" else c.name,
                    color = if (colour == c.id) chrome.okInk else chrome.textLo,
                    onClick = { colour = c.id })
            }
        }
    }
    Modes.CHOICE_ROWS.forEach { (key, label) ->
        val options = view.choices[key].orEmpty()
        if (options.isNotEmpty()) {
            Text(label, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Row(Modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                (listOf(Modes.Choice("", "Leave as is")) + options).forEach { o ->
                    val chosen = (picked[key] ?: "") == o.id
                    Quiet(if (chosen) "[${o.name}]" else o.name,
                        color = if (chosen) chrome.okInk else chrome.textLo,
                        onClick = { picked = picked + (key to o.id) })
                }
            }
        }
    }
    Text("Tools the AI leaves alone in this mode", style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
    view.choices["tools_off"].orEmpty().forEach { g ->
        val held = g.id in tools
        Quiet(if (held) "✓ ${g.name}" else g.name,
            color = if (held) chrome.okInk else chrome.textLo,
            onClick = { tools = if (held) tools - g.id else tools + g.id })
    }
    val body = Modes.saveBody(mode, name, Modes.valuesOf(picked, colour, tools))
    Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
        Primary("Save", enabled = canSave && body != null, onClick = { body?.let(onSave) })
        Quiet("Cancel", onClick = onCancel)
        if (mode != null && mode.builtin && mode.changed) {
            Quiet("Reset", enabled = canSave, onClick = { onReset(mode) })
        }
        if (mode != null && !mode.builtin) {
            Quiet("Remove", color = chrome.textMid, enabled = canSave, onClick = { onRemove(mode) })
        }
    }
}
