package com.jarvis.client.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.width
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.jarvis.client.net.TaskSteps
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.theme.LocalChrome

/**
 * A task as plain-words steps ([TaskSteps]). [onReview] only OPENS the
 * waiting card; [details] is the old tool log, folded under "Details".
 */
@Composable
fun TaskStepsView(
    view: TaskSteps.View,
    onReview: () -> Unit,
    modifier: Modifier = Modifier,
    details: @Composable () -> Unit = {},
) {
    val chrome = LocalChrome.current
    var open by rememberSaveable { mutableStateOf(false) }
    Column(modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(4.dp)) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.Top) {
            Text(
                view.title,
                style = MaterialTheme.typography.titleSmall,
                color = chrome.textHi,
                modifier = Modifier.weight(1f).semantics { heading() },
            )
            Text(view.count, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
        }
        view.earlierLine?.let {
            Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
        }
        view.rows.forEach { row ->
            val now = row.mark == TaskSteps.Mark.CURRENT || row.mark == TaskSteps.Mark.WAITING
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    row.mark.glyph,
                    style = MaterialTheme.typography.bodyMedium,
                    color = when (row.mark) {
                        TaskSteps.Mark.DONE -> chrome.okMark
                        TaskSteps.Mark.WAITING -> chrome.warnMark
                        else -> chrome.textMid
                    },
                    modifier = Modifier.width(20.dp),
                )
                Text(
                    row.text,
                    style = if (now) MaterialTheme.typography.titleSmall else MaterialTheme.typography.bodySmall,
                    color = if (row.mark == TaskSteps.Mark.TODO) chrome.textMid else chrome.textHi,
                    modifier = Modifier.weight(1f),
                )
                if (row.review) Quiet(TaskSteps.REVIEW, onClick = onReview)
            }
        }
        view.changed?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textHi) }
        view.problem?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk) }
        Quiet(if (open) "${TaskSteps.DETAILS} ⌄" else "${TaskSteps.DETAILS} ›", color = chrome.textMid) {
            open = !open
        }
        if (open) details()
    }
}
