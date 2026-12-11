package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.WriteLikeMe
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * The guided "Teach Atlas your writing" flow, drawn under the "Write like me"
 * plate (JARVIS-API section 133). The desktop page is
 * `jarvis-desktop/src/voiceprint-training.js`; the words come from
 * [WriteLikeMe], so the two apps never say one thing two ways.
 *
 * Steps, in the owner's order (2026-12-10): pick a KIND of writing (text
 * messages, emails, job applications, cover letters, and kinds he adds), write
 * a few in his own words, optionally paste real ones, say which of two drafts
 * sounds more like him, fix one, then see how it is going.
 *
 * Rules kept here: one tap is one change, no approval card, every change goes
 * through [JarvisRuntime] (held on a stale link) and the PC checks it again; the
 * draft text lives in this plate's memory only and is never written anywhere by
 * the phone. Adding a sample, a kind or an edit is allowed from his paired phone (his
 * decision, 2026-12-10); removing a kind stays this-PC-only and shows as the PC's own
 * sentence.
 */
@Composable
internal fun VoiceprintTrainingPlate(canAct: Boolean, onChanged: () -> Unit) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var kind by remember { mutableStateOf("") }
    var plan by remember { mutableStateOf<WriteLikeMe.Plan?>(null) }
    var noticed by remember { mutableStateOf<List<String>>(emptyList()) }
    var reads by remember { mutableIntStateOf(0) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }
    var promptAt by remember { mutableIntStateOf(0) }
    var taskAt by remember { mutableIntStateOf(0) }
    var writeText by remember { mutableStateOf("") }
    var pasteText by remember { mutableStateOf("") }
    var newKind by remember { mutableStateOf("") }
    var trialId by remember { mutableStateOf<String?>(null) }
    var draftA by remember { mutableStateOf("") }
    var draftB by remember { mutableStateOf("") }
    var picked by remember { mutableStateOf(false) }
    var voiceIs by remember { mutableStateOf("") }
    var reveal by remember { mutableStateOf<String?>(null) }
    var fixText by remember { mutableStateOf("") }
    var checkText by remember { mutableStateOf("") }
    var checkOut by remember { mutableStateOf<List<String>>(emptyList()) }

    LaunchedEffect(reads, kind) {
        when (val r = JarvisRuntime.voiceprintTraining(kind)) {
            is ApiResult.Ok -> {
                val p = WriteLikeMe.parsePlan(r.value)
                plan = p
                if (kind != p.type && p.type.isNotBlank()) kind = p.type
                when (val v = JarvisRuntime.voiceprint()) {
                    is ApiResult.Ok -> noticed = WriteLikeMe.noticedLines(v.value, p.type)
                    is ApiResult.Failed -> Unit
                }
            }
            is ApiResult.Failed -> if (WriteLikeMe.missing(r.error)) said = WriteLikeMe.MISSING
        }
    }

    // ONE tap is ONE change. `reads` re-reads the plan afterwards so the counts,
    // the result lines and the notices are always the PC's own.
    fun act(block: suspend () -> Unit) {
        if (busy) return
        busy = true
        scope.launch {
            try {
                block()
            } finally {
                busy = false
                reads += 1
                onChanged()
            }
        }
    }

    val p = plan
    val canTap = canAct && !busy
    Column(modifier = Modifier.fillMaxWidth().padding(vertical = 8.dp)) {
        Text(WriteLikeMe.TRAINING_TITLE, style = MaterialTheme.typography.titleMedium, color = chrome.textHi)
        Text(WriteLikeMe.TRAINING_DETAIL, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        if (p == null) {
            Gap(6)
            Text("Reading…", style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
        } else {
            Gap(8)
            Text(WriteLikeMe.KIND_LABEL, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
            p.kinds.forEach { k ->
                val chosen = k.slug == kind
                Row(verticalAlignment = Alignment.CenterVertically) {
                    // "(in use)" as well as the colour: not by colour alone.
                    Text(
                        if (chosen) "${WriteLikeMe.kindText(k)} (selected)" else WriteLikeMe.kindText(k),
                        style = MaterialTheme.typography.bodyMedium,
                        color = if (chosen) chrome.okInk else chrome.textHi,
                        modifier = Modifier.weight(1f),
                    )
                    if (!chosen) {
                        Quiet("Choose", enabled = canTap, onClick = {
                            kind = k.slug
                            taskAt = 0
                            promptAt = 0
                            trialId = null
                            picked = false
                            reveal = null
                        })
                    }
                }
            }
            val here = p.kinds.firstOrNull { it.slug == kind }
            if (here != null && !here.builtin) {
                Quiet(WriteLikeMe.REMOVE_KIND_LABEL, enabled = canTap, onClick = {
                    act {
                        val out = JarvisRuntime.voiceprintAction(
                            WriteLikeMe.TYPES_REMOVE_PATH, WriteLikeMe.removeTypeBody(kind),
                        )
                        said = out.words ?: out.body?.let { "Removed. Its samples are kept under Anything else." }
                        if (out.body != null) kind = ""
                    }
                })
            }
            Gap(6)
            OutlinedTextField(
                value = newKind,
                onValueChange = { newKind = it.take(40) },
                label = { Text(WriteLikeMe.ADD_KIND_LABEL) },
                supportingText = { Text(WriteLikeMe.ADD_KIND_HINT) },
                enabled = canTap,
                singleLine = true,
                modifier = Modifier.fillMaxWidth(),
            )
            Button(
                enabled = canTap && newKind.isNotBlank(),
                onClick = {
                    act {
                        val out = JarvisRuntime.voiceprintAction(
                            WriteLikeMe.TYPES_PATH, WriteLikeMe.addTypeBody(newKind.trim()),
                        )
                        said = out.words ?: "Added."
                        val slug = (out.body?.get("slug") as? kotlinx.serialization.json.JsonPrimitive)?.content
                        if (slug != null) {
                            kind = slug
                            newKind = ""
                        }
                    }
                },
            ) { Text(WriteLikeMe.ADD_KIND_BUTTON) }

            Gap(10)
            Text(WriteLikeMe.NOTICED_TITLE, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
            if (noticed.isEmpty()) {
                Text(WriteLikeMe.NOTICED_NONE, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
            }
            noticed.forEach { Text("• $it", style = MaterialTheme.typography.bodySmall, color = chrome.textMid) }
            if (p.samplesOfType > 0 && !p.enough) {
                Text(WriteLikeMe.NOTICED_THIN, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            }

            // 1. Write a few in his own words, from the PC's fixed prompts.
            Gap(12)
            Text(WriteLikeMe.WRITE_TITLE, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
            val prompt = p.prompts.getOrNull(promptAt)
            if (prompt == null) {
                Text(
                    "That is all the prompts for now. Add real ones below, or try step 3.",
                    style = MaterialTheme.typography.bodySmall, color = chrome.textMid,
                )
            } else {
                Text(prompt.prompt, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                OutlinedTextField(
                    value = writeText,
                    onValueChange = { writeText = it.take(WriteLikeMe.MAX_TEXT) },
                    enabled = canTap,
                    modifier = Modifier.fillMaxWidth(),
                    maxLines = 6,
                )
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Button(
                        enabled = canTap && writeText.isNotBlank(),
                        onClick = {
                            act {
                                val out = JarvisRuntime.addVoiceprintTo(writeText.trim(), prompt.prompt, kind)
                                said = out.words ?: WriteLikeMe.ADD_SAID
                                if (out.body != null) {
                                    writeText = ""
                                    promptAt += 1
                                }
                            }
                        },
                    ) { Text(WriteLikeMe.WRITE_BUTTON) }
                    Quiet(WriteLikeMe.SKIP_BUTTON, enabled = canTap, onClick = { promptAt += 1; writeText = "" })
                }
            }

            // 2. Real ones he wrote (optional).
            Gap(12)
            Text(WriteLikeMe.PASTE_TITLE, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
            OutlinedTextField(
                value = pasteText,
                onValueChange = { pasteText = it.take(WriteLikeMe.MAX_TEXT) },
                supportingText = { Text(WriteLikeMe.PASTE_HINT) },
                enabled = canTap,
                modifier = Modifier.fillMaxWidth(),
                maxLines = 6,
            )
            Button(
                enabled = canTap && pasteText.isNotBlank(),
                onClick = {
                    act {
                        val out = JarvisRuntime.addVoiceprintTo(pasteText.trim(), "", kind)
                        said = out.words ?: WriteLikeMe.ADD_SAID
                        if (out.body != null) pasteText = ""
                    }
                },
            ) { Text(WriteLikeMe.WRITE_BUTTON) }

            // 3. Which sounds more like him? Two drafts of one fixed task.
            Gap(12)
            Text(WriteLikeMe.TEST_TITLE, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
            val task = if (p.tasks.isEmpty()) null else p.tasks[taskAt % p.tasks.size]
            task?.let { Text(it.task, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi) }
            Button(
                enabled = canTap && task != null,
                onClick = {
                    act {
                        reveal = null
                        picked = false
                        if (p.kinds.none { it.samples > 0 }) {
                            said = WriteLikeMe.TEST_NEEDS
                            return@act
                        }
                        val out = JarvisRuntime.voiceprintAction(
                            WriteLikeMe.DRAFT_PATH, WriteLikeMe.draftBody(kind, task!!.index),
                        )
                        val b = out.body
                        if (b == null) {
                            said = out.words
                        } else {
                            fun field(k: String) =
                                (b[k] as? kotlinx.serialization.json.JsonPrimitive)?.content.orEmpty()
                            trialId = field("trial")
                            draftA = field("a")
                            draftB = field("b")
                            taskAt += 1
                            said = null
                        }
                    }
                },
            ) { Text(WriteLikeMe.TEST_BUTTON) }
            if (trialId != null) {
                Gap(6)
                Text("A", style = MaterialTheme.typography.labelMedium, color = chrome.textLo)
                Text(draftA, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                Gap(6)
                Text("B", style = MaterialTheme.typography.labelMedium, color = chrome.textLo)
                Text(draftB, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                if (!picked) {
                    listOf(
                        "a" to WriteLikeMe.PICK_A,
                        "b" to WriteLikeMe.PICK_B,
                        "neither" to WriteLikeMe.PICK_NEITHER,
                    ).forEach { (which, label) ->
                        Quiet(label, enabled = canTap, onClick = {
                            act {
                                val out = JarvisRuntime.voiceprintAction(
                                    WriteLikeMe.PICK_PATH, WriteLikeMe.pickBody(trialId.orEmpty(), which),
                                )
                                val b = out.body
                                if (b == null) {
                                    said = out.words
                                } else {
                                    picked = true
                                    reveal = WriteLikeMe.revealLine(b)
                                    voiceIs = (b["voice_is"] as? kotlinx.serialization.json.JsonPrimitive)
                                        ?.content.orEmpty()
                                    // Offer the voice draft to fix, whichever he chose.
                                    fixText = if (voiceIs == "a") draftA else draftB
                                }
                            }
                        })
                    }
                }
            }
            reveal?.let {
                Gap(4)
                Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.okInk,
                    modifier = Modifier.liveStatus())
            }

            // 4. Fix one, and let Atlas learn from the change.
            if (picked) {
                Gap(12)
                Text(WriteLikeMe.FIX_TITLE, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
                Text(WriteLikeMe.FIX_HINT, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                OutlinedTextField(
                    value = fixText,
                    onValueChange = { fixText = it.take(WriteLikeMe.MAX_TEXT) },
                    enabled = canTap,
                    modifier = Modifier.fillMaxWidth(),
                    maxLines = 8,
                )
                Button(
                    enabled = canTap && fixText.isNotBlank(),
                    onClick = {
                        act {
                            val before = if (voiceIs == "a") draftA else draftB
                            val out = JarvisRuntime.voiceprintAction(
                                WriteLikeMe.EDIT_PATH,
                                WriteLikeMe.editBody(before, fixText.trim(), kind),
                            )
                            said = out.words ?: "Kept. Atlas learned from your change."
                            if (out.body != null) {
                                trialId = null
                                picked = false
                                fixText = ""
                            }
                        }
                    },
                ) { Text(WriteLikeMe.FIX_BUTTON) }
            }

            // 5. How it is going: his own picks, early against late, and the score.
            Gap(12)
            Text(WriteLikeMe.RESULT_TITLE, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
            val lines = WriteLikeMe.summaryLines(p.summary)
            if (lines.isEmpty()) {
                Text(WriteLikeMe.RESULT_NONE, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
            }
            lines.forEach { Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid) }

            Gap(12)
            Text(WriteLikeMe.CHECK_TITLE, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
            OutlinedTextField(
                value = checkText,
                onValueChange = { checkText = it.take(WriteLikeMe.MAX_TEXT) },
                enabled = canTap,
                modifier = Modifier.fillMaxWidth(),
                maxLines = 5,
            )
            Quiet(WriteLikeMe.CHECK_BUTTON, enabled = canTap && checkText.isNotBlank(), onClick = {
                act {
                    val out = JarvisRuntime.voiceprintAction(
                        WriteLikeMe.SCORE_PATH, WriteLikeMe.scoreBody(checkText.trim(), kind),
                    )
                    checkOut = out.body?.let { WriteLikeMe.scoreLines(it) } ?: listOfNotNull(out.words)
                }
            })
            checkOut.forEach { Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid) }
        }
        said?.let {
            Gap(6)
            Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid,
                modifier = Modifier.liveStatus())
        }
    }
}
