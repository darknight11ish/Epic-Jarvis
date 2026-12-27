package com.jarvis.client.ui.screens

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.selection.toggleable
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.data.OffersPrefs
import com.jarvis.client.net.Hints
import com.jarvis.client.net.Offers
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Toggle
import com.jarvis.client.ui.parts.chargeSweep
import com.jarvis.client.ui.parts.rememberSwitchMove
import com.jarvis.client.ui.theme.LocalAccent
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.ui.theme.LocalRadii
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.launch

/**
 * Home, above the box: the one thing Atlas brings up by itself ([Offers]), or
 * nothing. Its buttons only send words, as if the owner had typed them. Also
 * tells the runtime whether they are typing and whether Home can be seen at all:
 * an offer nobody would see is never asked for, so it is never counted.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun OfferCard(typing: Boolean, dots: Boolean) {
    val chrome = LocalChrome.current
    val owner = LocalLifecycleOwner.current
    SideEffect {
        JarvisRuntime.offerTyping = typing
        JarvisRuntime.offerDots = dots
    }
    LaunchedEffect(owner) {
        owner.lifecycle.repeatOnLifecycle(Lifecycle.State.STARTED) {
            JarvisRuntime.offerSeen = true
            try {
                awaitCancellation()
            } finally {
                JarvisRuntime.offerSeen = false
            }
        }
    }
    val offer by JarvisRuntime.offer.collectAsState()
    val o = offer ?: return
    Column(
        Modifier
            .fillMaxWidth()
            .clip(LocalRadii.current.controlShape)
            .background(LocalAccent.current.copy(alpha = 0.10f))
            .padding(horizontal = 12.dp, vertical = 8.dp),
    ) {
        Text(o.text, style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
        FlowRow(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            o.buttons.forEachIndexed { i, b ->
                Quiet(b.label, color = if (i == 0) null else chrome.textMid) { JarvisRuntime.answerOffer(b.send) }
            }
        }
    }
    Spacer(Modifier.height(8.dp))
}

/**
 * Settings, "When Atlas speaks up": the PC's two switches (GET and POST
 * [Offers.PATH], no card) and whether the card shows on this phone
 * ([OffersPrefs]). Painted from what was really saved, never from the tap.
 */
@Composable
internal fun OffersPlate() {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    val prefs = OffersPrefs.of(LocalContext.current)
    val here by prefs.shown.collectAsState()
    var status by remember { mutableStateOf<Offers.Status?>(null) }
    var said by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(Unit) { status = JarvisRuntime.offersStatus() }

    Gap(16)
    Text(Offers.SETTINGS_TITLE, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
    Text(Offers.SETTINGS_NOTE, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
    status?.let { s ->
        Text(Offers.perDayLine(s.perDay), style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
        val set: (String, Boolean) -> Unit = { which, on ->
            scope.launch {
                val (now, line) = JarvisRuntime.setOffers(which, on)
                if (now != null) status = now
                said = line
            }
        }
        OfferSwitch(Offers.SETTINGS_QUESTIONS, s.questions) { set("questions", it) }
        OfferSwitch(Offers.SETTINGS_IDEAS, s.ideas) { set("ideas", it) }
        s.noticeBusy?.let { on -> OfferSwitch(Offers.SETTINGS_BUSY, on) { set("notice_busy", it) } }
        s.hints?.let { mode ->
            Gap(8)
            Text(Offers.SETTINGS_HINTS, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
            Hints.MODES.forEach { (id, label) ->
                Quiet(if (id == mode) "• $label" else label, color = if (id == mode) null else chrome.textMid) {
                    scope.launch {
                        val (now, line) = JarvisRuntime.setHints(id)
                        if (now != null) status = now
                        said = line
                    }
                }
            }
        }
    }
    OfferSwitch(Offers.SETTINGS_SWITCH, here) { on ->
        said = when {
            !prefs.setShown(on) -> "Not saved: this phone could not keep the choice."
            on -> "On for this phone."
            else -> "Off for this phone."
        }
    }
    said?.takeIf { it.isNotEmpty() }?.let {
        Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
    }
}

@Composable
private fun OfferSwitch(label: String, on: Boolean, onChange: (Boolean) -> Unit) {
    val move = rememberSwitchMove(on, big = false)
    Gap(4)
    Row(
        Modifier.chargeSweep(move).fillMaxWidth().toggleable(value = on, role = Role.Switch, onValueChange = onChange),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(
            label,
            style = MaterialTheme.typography.bodyMedium,
            color = LocalChrome.current.textHi,
            modifier = Modifier.weight(1f),
        )
        Toggle(checked = on, onCheckedChange = null, move = move)
    }
}
