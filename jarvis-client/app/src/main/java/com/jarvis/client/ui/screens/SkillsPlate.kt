package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.Skills
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonObject

/**
 * Installed skills on Mind, with Remove - the desktop's Brain window,
 * Faculties, Skills ([com.jarvis.client.net.Skills]).
 *
 * Remove asks "are you sure" in place, in the desktop's words, then goes -
 * never held on a stale link, because it only takes something away. If the
 * PC raises an approval card for it, the line under the list says so and
 * where the card is. The one way to add a skill from here is by naming it in
 * [AddonCheckBlock]: the PC checks it first and asks on its own cards.
 *
 * When the answer has not come back, or holds no list, [fallback] draws the
 * section as before (the raw keys, "Reading…", "Not on this backend").
 */
@Composable
internal fun SkillsSection(data: JsonObject?, menu: JsonObject? = null, fallback: @Composable () -> Unit) {
    val skills = remember(data) { data?.let { Skills.read(it) } }
    if (skills == null) {
        fallback()
        return
    }
    val off = remember(menu) { Skills.readOff(menu) }
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var confirm by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }

    Section("Skills") {
        Plate {
            Text(
                "Installed, with what the safety scanner said about each.",
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textLo,
            )
            Gap(8)
            if (skills.isEmpty()) {
                Text(
                    "No skills installed, or the scanner has quarantined them all.",
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textLo,
                )
            }
            Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                skills.forEach { s ->
                    Column(Modifier.fillMaxWidth()) {
                        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                            Text(s.title, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi,
                                modifier = Modifier.weight(1f))
                            Text(s.verdict, style = MaterialTheme.typography.labelSmall,
                                color = if (s.clean) chrome.okInk else chrome.warnInk)
                        }
                        s.lines.forEach {
                            Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                        }
                        val name = s.name
                        if (name != null) {
                            if (confirm == name) {
                                Text(Skills.removeWarning(name), style = MaterialTheme.typography.bodySmall,
                                    color = chrome.warnInk)
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    Quiet("Yes, remove it", color = chrome.badInk, enabled = !busy, onClick = {
                                        confirm = null
                                        busy = true
                                        scope.launch {
                                            said = JarvisRuntime.removeSkill(name)
                                            busy = false
                                        }
                                    })
                                    Quiet("Keep it", onClick = { confirm = null })
                                }
                            } else {
                                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                    Quiet("Turn off", enabled = !busy, onClick = {
                                        busy = true
                                        scope.launch {
                                            said = JarvisRuntime.setSkillOn(name, false)
                                            busy = false
                                        }
                                    })
                                    Quiet("Remove", color = chrome.badInk, enabled = !busy,
                                        onClick = { confirm = name })
                                }
                            }
                        }
                    }
                }
            }
            if (off.isNotEmpty()) {
                Gap(12)
                Text("Turned off", style = MaterialTheme.typography.labelSmall, color = chrome.textHi)
                Text(
                    "Kept on the PC, not offered to Atlas. ${Skills.TURN_ON_NOTE}",
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textLo,
                )
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    off.forEach { s ->
                        Column(Modifier.fillMaxWidth()) {
                            Text(s.name, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                            s.description?.let {
                                Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                            }
                            s.expects?.let {
                                Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                            }
                            s.wontWork?.let {
                                Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.warnInk)
                            }
                            Quiet("Turn on", enabled = !busy, onClick = {
                                busy = true
                                scope.launch {
                                    said = JarvisRuntime.setSkillOn(s.name, true)
                                    busy = false
                                }
                            })
                        }
                    }
                }
            }
            said?.let {
                Gap(6)
                Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textHi,
                    modifier = Modifier.liveStatus())
            }
            Gap(12)
            AddonCheckBlock()
            Gap(12)
            SelfTestBlock()
            Gap(12)
            DraftBlock()
        }
    }
}

/** The desktop's "Draft a skill". Adding the draft is done on the PC. */
@Composable
private fun DraftBlock() {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var want by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }

    Text("Draft a skill", style = MaterialTheme.typography.labelSmall, color = chrome.textHi)
    Text(
        "The model on your PC writes a draft into your private folder. It stays off until " +
            "you read it and add it on the PC.",
        style = MaterialTheme.typography.labelSmall,
        color = chrome.textLo,
    )
    OutlinedTextField(
        value = want,
        onValueChange = { want = it.take(1000) },
        label = { Text("What the skill should do") },
        enabled = !busy,
        modifier = Modifier.fillMaxWidth(),
    )
    Quiet("Draft", enabled = !busy && want.isNotBlank(), onClick = {
        busy = true
        said = "Writing the draft. This can take a minute."
        scope.launch {
            said = JarvisRuntime.draftSkill(want)
            busy = false
        }
    })
    said?.let {
        Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textHi,
            modifier = Modifier.liveStatus())
    }
}

/** "Does Atlas use it properly?" - the desktop's "Self-test a skill or tool". */
@Composable
private fun SelfTestBlock() {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var name by remember { mutableStateOf("") }
    var ask by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }

    Text("Self-test a skill or tool", style = MaterialTheme.typography.labelSmall, color = chrome.textHi)
    Text(
        "Atlas tries a few requests with it. Only sums, your saved facts, notes, reminders and " +
            "to-dos are really looked up on the PC; everything else is pretend.",
        style = MaterialTheme.typography.labelSmall,
        color = chrome.textLo,
    )
    OutlinedTextField(
        value = name,
        onValueChange = { name = it.take(64) },
        label = { Text("Skill or tool name") },
        singleLine = true,
        enabled = !busy,
        modifier = Modifier.fillMaxWidth(),
    )
    OutlinedTextField(
        value = ask,
        onValueChange = { ask = it.take(400) },
        label = { Text("A request to try (optional)") },
        singleLine = true,
        enabled = !busy,
        modifier = Modifier.fillMaxWidth(),
    )
    Quiet("Self-test", enabled = !busy && name.isNotBlank(), onClick = {
        busy = true
        said = "Testing. This can take a minute or two."
        scope.launch {
            said = JarvisRuntime.selfTest(name, ask)
            busy = false
        }
    })
    said?.let {
        Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textHi,
            modifier = Modifier.liveStatus())
    }
}

/** "Is this safe, and will it work here?" - the desktop's "Check an add-on first". */
@Composable
private fun AddonCheckBlock() {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var source by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var result by remember { mutableStateOf<Skills.AddonCheck?>(null) }

    fun send(what: String, add: Boolean) {
        busy = true
        result = null
        scope.launch {
            result = JarvisRuntime.checkAddon(what, add)
            busy = false
        }
    }

    Text("Check an add-on first", style = MaterialTheme.typography.labelSmall, color = chrome.textHi)
    Text(
        "Type a ClawHub or Hermes skill (clawhub:name or hermes:name). Atlas says whether it " +
            "looks OK and what would not work here. It never runs anything in it.",
        style = MaterialTheme.typography.labelSmall,
        color = chrome.textLo,
    )
    OutlinedTextField(
        value = source,
        onValueChange = { source = it.take(500) },
        label = { Text("Add-on to check") },
        placeholder = { Text("clawhub:name") },
        singleLine = true,
        enabled = !busy,
        modifier = Modifier.fillMaxWidth(),
    )
    Quiet("Check", enabled = !busy && source.isNotBlank(), onClick = { send(source, false) })
    if (busy) {
        Text("Checking. If a card appears, answer it.", style = MaterialTheme.typography.bodySmall,
            color = chrome.textHi, modifier = Modifier.liveStatus())
    }
    result?.let { r ->
        Text(r.words, style = MaterialTheme.typography.bodySmall, color = chrome.textHi,
            modifier = Modifier.liveStatus())
        r.addable?.let { name ->
            Quiet("Add it (turned off)", enabled = !busy, onClick = { send(name, true) })
        }
    }
}
