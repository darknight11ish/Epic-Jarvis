package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.jarvis.client.offline.MyDay
import com.jarvis.client.offline.MyDayAndroid
import com.jarvis.client.offline.MyDayWords
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.TextInput
import com.jarvis.client.ui.theme.LocalChrome
import java.time.LocalDate
import java.time.LocalDateTime
import java.time.LocalTime

/**
 * "My day" (offline/MyDay.kt): the phone's own reminders, calendar, lists and
 * morning briefing. Adding is by the same sentences chat takes, in one box, so
 * there is one way to learn; deleting and ticking are buttons.
 */
@Composable
fun MyDayScreen(onBack: () -> Unit, modifier: Modifier = Modifier) {
    val context = LocalContext.current
    val chrome = LocalChrome.current
    val changes by MyDayAndroid.changes.collectAsState()
    val book = remember(context) { MyDayAndroid.book(context) }
    val data = remember(changes) { book.data() }
    var typed by rememberSaveable { mutableStateOf("") }
    var answer by rememberSaveable { mutableStateOf("") }
    val now = LocalDateTime.now()
    val today = now.toLocalDate()
    // Deleting asks first, like the PC's reminders: it cannot be undone.
    var confirm by remember { mutableStateOf<Pair<String, () -> Unit>?>(null) }
    // A damaged file that cannot be set aside makes update throw: say so.
    val change: ((MyDay.Data) -> MyDay.Data) -> Unit = { edit ->
        runCatching { book.update(edit) }
            .onFailure { answer = "That could not be saved, so nothing changed." }
    }
    confirm?.let { (question, yes) -> StoryConfirm(question, "Delete", yes) { confirm = null } }

    Column(modifier.fillMaxSize().imePadding()) {
        TopBar("My day", onBack, subtitle = "Typed reminders and lists also go to your PC, if you have one.")
        Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp)) {
            TextInput(
                value = typed,
                onValueChange = { typed = it },
                label = "Add something",
                placeholder = "remind me Friday at 3 to call Sam",
            )
            Gap(6)
            Secondary("Add", modifier = Modifier.fillMaxWidth(), enabled = typed.isNotBlank()) {
                val command = MyDayWords.parse(typed, LocalDateTime.now())
                if (command == null) {
                    answer = if (MyDayWords.isPlaceReminder(typed, LocalDateTime.now())) MyDayWords.NO_PLACE
                    else MyDayWords.WHEN_EXAMPLE
                } else {
                    answer = book.run(command, LocalDateTime.now())
                    if (command !is MyDayWords.Command.Refuse) typed = ""
                }
            }
            if (answer.isNotEmpty()) {
                Gap(6)
                Text(answer, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            }

            Heading("Today")
            Plate {
                Text(MyDay.briefing(data, today), style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                Gap(8)
                val at = runCatching { MyDay.clock(LocalTime.parse(data.briefing.time)) }.getOrDefault("")
                Text(
                    if (data.briefing.on) "Morning briefing: on, at $at." else "Morning briefing: off.",
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid,
                )
                Quiet(if (data.briefing.on) "Turn the briefing off" else "Turn it on at $at") {
                    answer = book.run(MyDayWords.Command.SetBriefing(!data.briefing.on, null), LocalDateTime.now())
                }
            }

            Heading("Reminders")
            val reminders = data.reminders.sortedBy {
                MyDay.nextTimes(it, now, 1).firstOrNull() ?: LocalDateTime.MAX
            }
            if (reminders.isEmpty()) Empty("No reminders.")
            for (r in reminders) {
                Plate {
                    Text(MyDay.reminderLine(r, now), style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                    Quiet("Delete") {
                        confirm = "Delete the reminder \"${r.text}\"? This cannot be undone." to {
                            change { d -> d.copy(reminders = d.reminders.filterNot { it.id == r.id }) }
                        }
                    }
                }
                Gap(6)
            }

            Heading("Calendar")
            val upcoming = data.events.mapNotNull { e ->
                val first = runCatching { LocalDate.parse(e.date) }.getOrNull() ?: return@mapNotNull null
                val next = MyDay.days(first, e.repeat, today, 1).firstOrNull() ?: return@mapNotNull null
                e to next
            }.sortedWith(compareBy({ it.second }, { it.first.time }))
            if (upcoming.isEmpty()) Empty("Nothing coming up.")
            for ((e, day) in upcoming) {
                Plate {
                    Text(MyDay.eventLine(e, day, today), style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                    if (e.time.isNotEmpty()) {
                        val words = when (e.remind) {
                            null -> "Remind me 30 minutes before"
                            0 -> "Reminds when it starts: turn off"
                            else -> "Reminds 30 minutes before: turn off"
                        }
                        Quiet(words) {
                            // Never a reminder that cannot ring.
                            val remind = if (e.remind != null) null else runCatching {
                                MyDay.remindFor(
                                    LocalDate.parse(e.date), java.time.LocalTime.parse(e.time),
                                    e.repeat, LocalDateTime.now(),
                                )
                            }.getOrNull()
                            if (e.remind == null && remind == null) {
                                answer = "That has already started, so there is nothing to remind you of."
                            } else {
                                change { d ->
                                    d.copy(events = d.events.map {
                                        if (it.id == e.id) it.copy(remind = remind) else it
                                    })
                                }
                            }
                        }
                    }
                    Quiet("Delete") {
                        val every = if (e.repeat != MyDay.Repeat.NONE) " Every time it repeats goes." else ""
                        confirm = "Delete \"${e.title}\" from your calendar?$every This cannot be undone." to {
                            change { d -> d.copy(events = d.events.filterNot { it.id == e.id }) }
                        }
                    }
                }
                Gap(6)
            }

            Heading("Lists")
            if (data.items.isEmpty()) Empty("No lists. Try \"add milk to my shopping list\".")
            for ((list, items) in data.items.groupBy { it.list }.toSortedMap()) {
                Plate {
                    Text(MyDay.title(list), style = MaterialTheme.typography.titleMedium, color = chrome.textHi)
                    for (item in items) {
                        Gap(4)
                        Text(
                            (if (item.done) "Done: " else "") + item.text,
                            style = MaterialTheme.typography.bodyMedium,
                            color = if (item.done) chrome.textLo else chrome.textHi,
                        )
                        Quiet(if (item.done) "Not done" else "Done") {
                            change { d ->
                                d.copy(items = d.items.map {
                                    if (it.id == item.id) it.copy(done = !it.done) else it
                                })
                            }
                        }
                    }
                    if (items.any { it.done }) {
                        Gap(4)
                        Quiet("Clear the done ones") {
                            confirm = "Delete the done items on your $list list? This cannot be undone." to {
                                change { d -> d.copy(items = d.items.filterNot { it.list == list && it.done }) }
                            }
                        }
                    }
                }
                Gap(6)
            }
            Gap(24)
        }
    }
}

@Composable
private fun Heading(text: String) {
    val chrome = LocalChrome.current
    Gap(16)
    Text(text, style = MaterialTheme.typography.titleMedium, color = chrome.textHi)
    Gap(6)
}

@Composable
private fun Empty(text: String) {
    val chrome = LocalChrome.current
    Text(text, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
}
