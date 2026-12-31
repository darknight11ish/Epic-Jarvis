package com.jarvis.client.ui.screens

import com.jarvis.client.ui.theme.liquidField
import com.jarvis.client.ui.theme.LocalLiquid
import com.jarvis.client.ui.theme.LocalAccent
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.jarvis.client.net.MakeYourOwn
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.TextInput
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome

/** This app's copy of the PC's words, or null if it cannot be read. */
@Composable
private fun rememberMakeData(): MakeYourOwn.Data? {
    val context = LocalContext.current
    return remember(context) {
        runCatching {
            context.assets.open(MakeYourOwn.ASSET).bufferedReader().use { it.readText() }
                .let(MakeYourOwn::read)
        }.getOrNull()
    }
}

/** How one idea is built, and what is in the way. */
@Composable
private fun PlanText(data: MakeYourOwn.Data, plan: MakeYourOwn.Plan) {
    val chrome = LocalChrome.current
    Text(
        plan.title,
        style = MaterialTheme.typography.titleMedium,
        color = chrome.textHi,
        modifier = Modifier.semantics { heading() },
    )
    Gap(6)
    Text("${data.label("how_label")}: ${plan.how}", style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
    Gap(6)
    Text("${data.label("needs_label")}: ${plan.needs}", style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
    for (why in plan.blocked) {
        Gap(6)
        Text("${data.label("blocked_label")}: $why", style = MaterialTheme.typography.bodySmall, color = chrome.warnInk)
    }
    if (plan.example.isNotEmpty() && plan.example != plan.box) {
        Gap(6)
        Text("${data.label("try_label")}: “${plan.example}”", style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
    }
}

/**
 * "Make your own" (the owner's ask, 2026-12-27): say an idea, see how to build
 * it or what is in the way. It builds nothing and sends nothing: the one
 * button, [onUse], only puts a sentence in the chat box.
 */
@Composable
fun MakeScreen(
    onBack: () -> Unit,
    onUse: (String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val chrome = LocalChrome.current
    val data = rememberMakeData()
    var idea by rememberSaveable { mutableStateOf("") }
    var asked by rememberSaveable { mutableStateOf("") }

    Column(modifier.fillMaxSize().background(chrome.surface0).liquidField(LocalLiquid.current, LocalAccent.current, chrome.cloudInk)) {
        TopBar(data?.label("title") ?: "Make your own", onBack, subtitle = data?.label("line"))
        Column(
            Modifier.weight(1f).fillMaxWidth().verticalScroll(rememberScrollState())
                .padding(horizontal = 18.dp),
        ) {
            if (data == null) {
                Text(
                    "This page could not be read from this copy of the app.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = chrome.warnInk,
                )
                return@Column
            }
            Gap(8)
            Text(data.label("intro"), style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
            Gap(4)
            Text(data.label("honest"), style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Gap(12)
            TextInput(
                value = idea,
                onValueChange = { idea = it.take(data.maxIdea) },
                label = data.label("ask"),
                singleLine = false,
                maxLines = 4,
            )
            Gap(10)
            Primary(
                data.label("show"),
                modifier = Modifier.fillMaxWidth(),
                enabled = idea.isNotBlank(),
                onClick = { asked = idea },
            )
            if (asked.isNotBlank()) {
                val plan = remember(data, asked) { MakeYourOwn.plan(data, asked) }
                Gap(12)
                Plate(Modifier.liveStatus()) {
                    PlanText(data, plan)
                    if (plan.box.isNotEmpty()) {
                        Gap(10)
                        Text("“${plan.box}”", style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                        Gap(8)
                        Secondary(data.label("send"), modifier = Modifier.fillMaxWidth()) { onUse(plan.box) }
                        Gap(4)
                        Text(data.label("send_note"), style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                    }
                }
            }
            Gap(16)
            Text(data.label("examples_title"), style = MaterialTheme.typography.titleMedium, color = chrome.textHi)
            for (example in data.examples) {
                Gap(8)
                Secondary(example, modifier = Modifier.fillMaxWidth()) {
                    idea = example
                    asked = example
                }
            }
            Gap(24)
        }
    }
}

/**
 * The first screen's "Make Atlas yours": the line and three examples. A tap
 * shows how that one is built, right there; nothing leaves the screen.
 */
@Composable
fun MakeTeaser(modifier: Modifier = Modifier) {
    val chrome = LocalChrome.current
    val data = rememberMakeData() ?: return
    var picked by rememberSaveable { mutableStateOf(-1) }
    Plate(modifier) {
        Text(data.label("line"), style = MaterialTheme.typography.titleMedium, color = chrome.textHi)
        Gap(4)
        Text(data.label("honest"), style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        data.chips.forEachIndexed { index, chip ->
            Gap(8)
            Secondary(chip, modifier = Modifier.fillMaxWidth()) {
                picked = if (picked == index) -1 else index
            }
            val example = data.examples.getOrNull(index)
            if (picked == index && example != null) {
                Gap(8)
                Column(Modifier.liveStatus()) {
                    Text("“$example”", style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                    Gap(6)
                    PlanText(data, MakeYourOwn.plan(data, example).copy(example = ""))
                }
            }
        }
    }
}
