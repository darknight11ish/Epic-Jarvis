package com.jarvis.client.ui.screens

import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.Roadmap
import com.jarvis.client.platform.SampledDecode
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * The Roadmap - the desktop's Settings block, here on Brain ([Roadmap]).
 *
 * Ideas by status; tap one to read it, see its pictures, open its documents and
 * follow its links. Read-only: changes are made by chat.
 */
@Composable
internal fun RoadmapPlate() {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var view by remember { mutableStateOf<Roadmap.View?>(null) }
    var read by remember { mutableStateOf(false) }
    var open by remember { mutableStateOf<String?>(null) }
    var status by remember { mutableStateOf<Roadmap.Status?>(null) }
    var filter by remember { mutableStateOf(Roadmap.Filter.ALL) }
    var openGroup by remember { mutableStateOf<String?>(null) }
    var topic by remember { mutableStateOf("") }

    fun load() {
        scope.launch {
            status = JarvisRuntime.testingStatus()
            view = JarvisRuntime.roadmapView()
            read = true
        }
    }
    LaunchedEffect(Unit) { load() }

    Section("What's built and tested") {
        Plate {
            Text(
                "Every feature and tool, where it works, and what has been tried on a real PC or phone. " +
                    "Nothing counts as tested without a real run. The Atlas Live labels come from " +
                    "reading the code, not from trying each one by voice.",
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textLo,
            )
            val s = status
            if (s == null) {
                Text(
                    if (read) "Your PC's Atlas has no test record to show here yet." else "Reading…",
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textLo,
                )
            } else {
                Gap(6)
                Text(Roadmap.summary(s), style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
                Roadmap.Filter.entries.forEach { f ->
                    Quiet(
                        if (f == filter) "● ${f.label}" else f.label,
                        onClick = { filter = f },
                    )
                }
                val wanted = s.rows.filter { Roadmap.shows(it, filter) }
                wanted.map { it.group }.distinct().forEach { name ->
                    val rows = wanted.filter { it.group == name }
                    Quiet(
                        "$name (${rows.size})",
                        color = chrome.textHi,
                        onClick = { openGroup = if (openGroup == name) null else name },
                    )
                    if (openGroup == name) rows.forEach { StatusRow(it) }
                }
                if (wanted.isEmpty()) {
                    Text("Nothing matches.", style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                }
            }
            Gap(12)
            Text("Work in progress and ideas", style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
            Text(
                "Ideas and work in progress, from your PC's copy of the repository. To change it, tell Atlas: " +
                    "\"add an idea to the roadmap: ...\" or \"mark ... done\". A card comes first.",
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textLo,
            )
            Quiet("Refresh", onClick = { load() })
            val v = view
            if (v == null) {
                Text(
                    if (read) "Your PC's Atlas has no roadmap to show here yet." else "Reading…",
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textLo,
                )
                return@Plate
            }
            if (v.problem.isNotEmpty()) {
                Text(v.problem, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk)
            }
            val choices = v.choices()
            // A topic the PC no longer has shows everything.
            val picked = topic.takeIf { id -> choices.any { it.id == id } }.orEmpty()
            choices.forEach { c ->
                Quiet(if (c.id == picked) "● ${c.label}" else c.label, onClick = { topic = c.id })
            }
            v.inTopic(picked).forEach { group ->
                Gap(10)
                Text("${group.label} (${group.ideas.size})", style = MaterialTheme.typography.titleSmall,
                    color = chrome.textHi)
                group.ideas.forEach { idea ->
                    val title = if (idea.pending) "${idea.title} (waiting to be merged)" else idea.title
                    Quiet(title, onClick = { open = if (open == idea.slug) null else idea.slug })
                    if (open == idea.slug) IdeaBody(idea)
                }
            }
        }
    }
}

/** One feature or tool: its name, what was tried where, and whether Live can do it. */
@Composable
private fun StatusRow(row: Roadmap.Row) {
    val chrome = LocalChrome.current
    Gap(8)
    Text(row.title, style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
    listOf(true, false).forEach { pc ->
        val words = Roadmap.deviceWords(row, pc) ?: return@forEach
        val seen = if (pc) row.pc else row.phone
        val ink = when (seen?.result) {
            "passed" -> chrome.okInk
            "failed", "blocked" -> chrome.badInk
            "partly" -> chrome.warnInk
            else -> chrome.textLo
        }
        Text(words, style = MaterialTheme.typography.labelSmall, color = ink)
        if (seen != null && seen.note.isNotEmpty()) {
            Text(seen.note, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
        }
    }
    Text(Roadmap.liveWords(row), style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
    if (row.liveWhy.isNotEmpty()) {
        Text(row.liveWhy, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
    }
}

@Composable
private fun IdeaBody(idea: Roadmap.Idea) {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    val lines = listOf("Asked" to idea.asked, "Where it stands" to idea.stands) +
        idea.decisions.map { "To decide" to it }
    lines.filter { it.second.isNotEmpty() }.forEach { (label, text) ->
        Text("$label: $text", style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
        Gap(4)
    }
    idea.links.forEach { link ->
        Quiet(link.label, onClick = {
            runCatching { context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(link.url))) }
        })
    }
    idea.attachments.forEach { att -> AttachmentRow(idea.slug, att) }
}

/** A picture is fetched and shown at once; a text file on a tap. */
@Composable
private fun AttachmentRow(slug: String, att: Roadmap.Attachment) {
    val chrome = LocalChrome.current
    var wanted by remember(slug, att.name) { mutableStateOf(att.kind == "picture") }
    var file by remember(slug, att.name) { mutableStateOf<Roadmap.File?>(null) }
    var failed by remember(slug, att.name) { mutableStateOf(false) }

    LaunchedEffect(slug, att.name, wanted) {
        if (wanted && file == null) {
            file = JarvisRuntime.roadmapFile(slug, att.name)
            failed = file == null
        }
    }

    if (att.kind == "text" && !wanted) {
        Quiet("Open ${att.name}", onClick = { wanted = true })
        return
    }
    val got = file
    val picture = remember(got) { got?.bytes?.let { runCatching { SampledDecode.decode(it, 1080) }.getOrNull() } }
    when {
        picture != null -> Image(
            bitmap = picture.asImageBitmap(),
            contentDescription = att.name,
            modifier = Modifier.fillMaxWidth(),
            contentScale = ContentScale.FillWidth,
        )
        got?.text != null -> Text(got.text, style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
        else -> Text(
            when {
                failed -> "${att.name} could not be read."
                att.kind == "picture" || att.kind == "text" -> "Reading ${att.name}…"
                else -> "${att.name} is in the repository; open it there."
            },
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textLo,
        )
    }
}
