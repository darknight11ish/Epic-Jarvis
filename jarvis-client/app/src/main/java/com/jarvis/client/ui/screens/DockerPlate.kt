package com.jarvis.client.ui.screens

import androidx.compose.foundation.layout.Row
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.Docker
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch

/**
 * Docker ([Docker], backend/jarvis_docker.py; the owner's request of
 * 2026-10-09: "add more docker integration into jarvis that can be toggled
 * with settings inside both the android app and desktop program";
 * docs/DOCKER-INTEGRATION-DESIGN.md).
 *
 * Docker does exactly one thing in Jarvis today: it runs SearXNG, the default
 * web-search provider. This is the phone's half of being able to see that and
 * start or stop it, instead of typing `docker compose up -d` on the PC.
 *
 * WHAT THIS SCREEN WILL NOT OFFER, on purpose - each one is a rule in the
 * design note, and the PC refuses them whether or not the phone asks:
 *
 *  * no way to create a container and no way to download an image. A start
 *    whose image is not already on the PC comes back refused by the PC
 *    ([Docker.Service.canStart] false), because a download is a way out of the
 *    PC and needs its own card naming the exact image and registry;
 *  * no button on a container that is not Jarvis's own ([Docker.Service.ours]).
 *    One it did not create is listed as "Not one of Jarvis's" with no buttons,
 *    so silence never reads as ownership;
 *  * no restart, no logs, no delete - none of them is built yet, and the row
 *    says what each service is for instead of pretending to more.
 *
 * Start and Stop are both held while the link is stale (rule 4). A start raises
 * ONE approval card on the PC. "Start web search by itself" is one card to turn
 * on; turning it off is immediate and never held.
 *
 * @param canAct the link is up and fresh.
 */
@Composable
internal fun DockerSection(canAct: Boolean = false) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var reads by remember { mutableIntStateOf(0) }
    var panel by remember { mutableStateOf<Docker.View?>(null) }
    var auto by remember { mutableStateOf<Docker.Auto?>(null) }
    var readError by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf<String?>(null) }

    // A card leaving the queue (approved, denied or expired) re-reads the list,
    // so a row says what really happened rather than what was asked for.
    val queue by JarvisRuntime.pending.collectAsState()
    val cardActions = listOf("docker_service_start", "docker_service_stop", "docker_autostart_on")
    var seen by remember { mutableStateOf(false) }
    LaunchedEffect(queue.any { it.action in cardActions }) {
        val waiting = queue.any { it.action in cardActions }
        val left = seen && !waiting
        seen = waiting
        if (left) reads += 1
    }

    LaunchedEffect(reads) {
        when (val r = JarvisRuntime.dockerContainers()) {
            is ApiResult.Ok -> {
                panel = Docker.view(r.value)
                auto = Docker.auto(r.value)
                readError = null
            }
            is ApiResult.Failed -> readError = JarvisRuntime.noticeFor(r.error)
        }
    }

    val p = panel
    Section(
        p?.title ?: Docker.TITLE,
        trailing = { Quiet("Refresh", onClick = { reads += 1 }) },
    ) {
        Plate {
            Text(
                p?.detail ?: Docker.DETAIL,
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
            )
            Gap(6)
            when {
                p == null && readError != null -> Text(
                    "Couldn't read it: ${readError.orEmpty()}",
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.warnInk,
                )
                p == null -> Text(
                    "Reading…",
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textLo,
                )
                p.line.isNotEmpty() -> Text(
                    p.line,
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.warnInk,
                )
                else -> {
                    p.services.forEach { s ->
                        Gap(8)
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text(
                                s.key.replaceFirstChar { it.uppercase() },
                                style = MaterialTheme.typography.titleSmall,
                                color = if (s.running) chrome.okInk else chrome.textHi,
                                modifier = Modifier.weight(1f),
                            )
                            // The state in words, never by colour alone.
                            Text(
                                s.stateWord,
                                style = MaterialTheme.typography.labelSmall,
                                color = chrome.textMid,
                            )
                        }
                        if (s.provides.isNotEmpty()) {
                            Text(
                                s.provides,
                                style = MaterialTheme.typography.bodySmall,
                                color = chrome.textMid,
                            )
                        }
                        // Where it answers, so "this PC only" is visible rather
                        // than merely claimed.
                        if (s.ours && s.published.isNotEmpty()) {
                            Text(
                                "${s.published} - this PC only",
                                style = MaterialTheme.typography.labelSmall,
                                color = chrome.textLo,
                            )
                        }
                        Gap(4)
                        when {
                            // Not one of Jarvis's: say so, offer nothing. The PC
                            // would refuse anyway; showing no button is the
                            // honest version of that.
                            !s.present || !s.ours -> Text(
                                s.why.ifEmpty { Docker.NOT_OURS },
                                style = MaterialTheme.typography.labelSmall,
                                color = chrome.warnInk,
                            )
                            else -> Row {
                                Quiet(
                                    "Start",
                                    // Starting asks on the PC and is held while
                                    // the link is stale (rule 4), so it needs a
                                    // fresh link as well as an image already here.
                                    enabled = !busy && s.canStart && !s.running && canAct,
                                    onClick = {
                                        busy = true
                                        said = null
                                        go(scope, s.key, Docker.START) { said = it; busy = false; reads += 1 }
                                    },
                                )
                                Gap(10)
                                Quiet(
                                    "Stop",
                                    // Held on a stale link too (rule 4).
                                    enabled = !busy && s.canStop && s.running && canAct,
                                    onClick = {
                                        busy = true
                                        said = null
                                        go(scope, s.key, Docker.STOP) { said = it; busy = false; reads += 1 }
                                    },
                                )
                            }
                        }
                        // A start whose image is not here is refused by the PC,
                        // and this is the PC's own sentence saying why.
                        if (s.ours && !s.canStart && s.why.isNotEmpty()) {
                            Text(
                                s.why,
                                style = MaterialTheme.typography.labelSmall,
                                color = chrome.warnInk,
                            )
                        }
                    }
                    Gap(6)
                    Text(
                        if (busy) Docker.ASKING else Docker.OPENS_A_CARD,
                        style = MaterialTheme.typography.labelSmall,
                        color = chrome.textLo,
                    )
                    if (!canAct) {
                        Text(
                            Docker.WAITING_LINK,
                            style = MaterialTheme.typography.labelSmall,
                            color = chrome.warnInk,
                        )
                    }
                }
            }
            auto?.let { a ->
                Gap(8)
                SwitchRow(
                    title = p?.words?.get("auto_title") ?: "Start web search by itself",
                    detail = p?.words?.get("auto_detail"),
                    checked = a.on,
                    // Off is never held; on waits for a live link and no card up.
                    enabled = !busy && (a.on || (canAct && !a.waiting)),
                    onChange = { wanted ->
                        busy = true
                        said = null
                        scope.launch {
                            said = JarvisRuntime.dockerAutoStart(wanted)
                            busy = false
                            reads += 1
                        }
                    },
                )
                val line = if (a.waiting) p?.words?.get("auto_waiting") else a.last.ifEmpty { null }
                line?.let {
                    Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
                }
            }
            said?.let {
                Gap(4)
                Text(
                    it,
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textMid,
                    modifier = Modifier.liveStatus(),
                )
            }
        }
    }
}

/** One start or stop, with the sentence the PC answered shown under the row. */
private fun go(
    scope: kotlinx.coroutines.CoroutineScope,
    service: String,
    action: String,
    done: (String) -> Unit,
) {
    scope.launch {
        val said = try {
            JarvisRuntime.dockerService(service, action)
        } catch (e: Exception) {
            "Not changed."
        }
        done(said)
    }
}
