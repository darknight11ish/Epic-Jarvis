package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.Schedule
import com.jarvis.client.net.ScheduleEdit
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.TextInput
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/** Change one timer, alarm, reminder or to-do item ([ScheduleEdit]). */
@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun ScheduleEditDialog(
    job: Schedule.Job,
    canAct: Boolean,
    onSaid: (String) -> Unit,
    onClose: () -> Unit,
) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var form by remember(job.id) { mutableStateOf(ScheduleEdit.formOf(job)) }
    var problem by remember(job.id) { mutableStateOf("") }
    var saving by remember(job.id) { mutableStateOf(false) }

    AlertDialog(
        onDismissRequest = { if (!saving) onClose() },
        title = { Text(ScheduleEdit.TITLE) },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState())) {
                if (job.kind != "timer" || job.text.isNotEmpty()) {
                    TextInput(form.text, { form = form.copy(text = it) }, label = "What")
                    Gap(8)
                }
                if (job.kind == "timer") {
                    TextInput(form.minutes, { form = form.copy(minutes = it) }, label = "Minutes",
                        supportingText = ScheduleEdit.TIMER_MINUTES_HINT)
                } else if (job.kind != "todo" && !job.repeats) {
                    TextInput(form.date, { form = form.copy(date = it) }, label = "Date",
                        placeholder = "2026-12-31")
                    Gap(8)
                    TextInput(form.time, { form = form.copy(time = it) }, label = "Time",
                        placeholder = "07:30")
                } else if (job.repeats && job.kind != "todo") {
                    TextInput(form.time, { form = form.copy(time = it) }, label = "Time",
                        placeholder = "07:30")
                    Gap(8)
                    Text("Repeat: ${form.repeat.words}", style = MaterialTheme.typography.bodySmall)
                    FlowRow(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                        ScheduleEdit.Repeat.entries
                            .filter { it != ScheduleEdit.Repeat.KEEP || form.repeat == it }
                            .forEach { r ->
                                Quiet(r.words, enabled = !saving, onClick = { form = form.copy(repeat = r) })
                            }
                    }
                    if (form.repeat == ScheduleEdit.Repeat.CUSTOM) {
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                            ScheduleEdit.DAY_NAMES.forEachIndexed { d, name ->
                                Quiet(if (d in form.days) "✓ $name" else name, enabled = !saving, onClick = {
                                    form = form.copy(days = if (d in form.days) form.days - d else form.days + d)
                                })
                            }
                        }
                    }
                    Text(ScheduleEdit.REPEAT_CARD_WORDS, style = MaterialTheme.typography.labelSmall,
                        color = chrome.textLo)
                }
                if (problem.isNotEmpty()) {
                    Gap(8)
                    Text(problem, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk)
                }
            }
        },
        confirmButton = {
            TextButton(enabled = canAct && !saving, onClick = {
                when (val outcome = ScheduleEdit.change(job, form)) {
                    is ScheduleEdit.Outcome.Stop -> problem = outcome.words
                    is ScheduleEdit.Outcome.Send -> {
                        saving = true
                        scope.launch {
                            val (ok, sentence) = JarvisRuntime.scheduleEdit(outcome.body)
                            saving = false
                            if (ok) {
                                onSaid(sentence)
                                onClose()
                            } else {
                                problem = sentence
                            }
                        }
                    }
                }
            }) { Text(ScheduleEdit.SAVE) }
        },
        dismissButton = {
            TextButton(enabled = !saving, onClick = onClose) { Text(ScheduleEdit.CANCEL) }
        },
    )
}
