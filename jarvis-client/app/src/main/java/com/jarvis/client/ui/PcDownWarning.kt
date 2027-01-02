package com.jarvis.client.ui

import android.content.Context
import android.os.VibrationEffect
import android.os.Vibrator
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.union
import androidx.compose.foundation.layout.only
import androidx.compose.foundation.layout.displayCutout
import androidx.compose.foundation.layout.WindowInsetsSides
import androidx.compose.foundation.layout.consumeWindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.compositeOver
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import com.jarvis.client.offline.PcDown
import com.jarvis.client.offline.PcDownWords
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.Toggle
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.flow.MutableStateFlow
import java.text.DateFormat
import java.util.Date

/** How the warning looks, chosen in Settings. Saved on this phone only. */
object PcDownLook {
    enum class Colour(val label: String) { AMBER("Amber"), RED("Red"), GREY("Grey") }

    data class Look(val colour: Colour = Colour.AMBER, val edge: Boolean = true, val buzz: Boolean = false)

    private val state = MutableStateFlow<Look?>(null)

    private fun prefs(context: Context) = context.getSharedPreferences("pc_down", Context.MODE_PRIVATE)

    fun look(context: Context): MutableStateFlow<Look?> {
        if (state.value == null) {
            val p = prefs(context)
            state.value = Look(
                Colour.entries.firstOrNull { it.name == p.getString("colour", null) } ?: Colour.AMBER,
                p.getBoolean("edge", true),
                p.getBoolean("buzz", false),
            )
        }
        return state
    }

    fun set(context: Context, look: Look) {
        prefs(context).edit()
            .putString("colour", look.colour.name)
            .putBoolean("edge", look.edge)
            .putBoolean("buzz", look.buzz)
            .apply()
        state.value = look
    }

    /** One short buzz, only when the owner turned it on. */
    fun buzz(context: Context) {
        if (look(context).value?.buzz != true) return
        runCatching {
            context.getSystemService(Vibrator::class.java)
                ?.vibrate(VibrationEffect.createOneShot(350L, VibrationEffect.DEFAULT_AMPLITUDE))
        }
    }
}

/** The same top edge the activity pill uses: the status bar and any camera cut-out. */
@Composable
private fun topInsets(): WindowInsets =
    WindowInsets.statusBars.union(WindowInsets.displayCutout).only(WindowInsetsSides.Top)

@Composable
private fun tone(colour: PcDownLook.Colour): Pair<Color, Color> {
    val chrome = LocalChrome.current
    return when (colour) {
        PcDownLook.Colour.AMBER -> chrome.warnMark to chrome.warnInk
        PcDownLook.Colour.RED -> chrome.badMark to chrome.badInk
        PcDownLook.Colour.GREY -> chrome.textLo to chrome.textHi
    }
}

/**
 * The banner above whatever screen is showing, and the soft edge around it.
 * The layout is the same whether the warning is up or not, so a screen keeps
 * its own state when the link drops and returns.
 */
@Composable
fun PcDownFrame(
    enabled: Boolean,
    context: Context,
    content: @Composable () -> Unit,
) {
    val chrome = LocalChrome.current
    val down by PcDown.now.collectAsState()
    val saved by PcDownLook.look(context).collectAsState()
    val look = saved ?: PcDownLook.Look()
    val shown = enabled && down.shown
    val (mark, ink) = tone(look.colour)
    Column(
        Modifier
            .fillMaxSize()
            .background(chrome.surface0)
            .drawWithContent {
                drawContent()
                if (shown && look.edge) {
                    val w = 3.dp.toPx()
                    drawRect(
                        mark.copy(alpha = 0.6f),
                        topLeft = Offset(w / 2, w / 2),
                        size = Size(size.width - w, size.height - w),
                        style = Stroke(w),
                    )
                }
            },
    ) {
        if (shown) {
            val time = DateFormat.getTimeInstance(DateFormat.SHORT).format(Date(down.since))
            Column(
                Modifier
                    .fillMaxWidth()
                    .background(mark.copy(alpha = 0.18f).compositeOver(chrome.surface1))
                    .clickable { PcDown.openCard() }
                    .windowInsetsPadding(topInsets())
                    .padding(horizontal = 16.dp, vertical = 10.dp)
                    .semantics(mergeDescendants = true) { liveRegion = LiveRegionMode.Polite },
            ) {
                Text(PcDownWords.TITLE, style = MaterialTheme.typography.titleMedium, color = ink)
                Text(PcDownWords.since(time), style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            }
        }
        Box(
            Modifier
                .weight(1f)
                .then(if (shown) Modifier.consumeWindowInsets(topInsets()) else Modifier),
        ) { content() }
    }
}

/** The choices, once each time the link drops. Nothing here approves anything. */
@Composable
fun PcDownCard(
    reason: String,
    vpnLine: String?,
    keepOn: Boolean,
    phoneModelOn: Boolean,
    onKeep: () -> Unit,
    onSetUpPhone: () -> Unit,
    onRetry: () -> Unit,
) {
    val chrome = LocalChrome.current
    Dialog(onDismissRequest = { PcDown.closeCard() }) {
        Column(
            Modifier
                .fillMaxWidth()
                .background(chrome.surface1)
                .verticalScroll(rememberScrollState())
                .padding(16.dp),
        ) {
            Text(PcDownWords.CARD_TITLE, style = MaterialTheme.typography.titleMedium, color = chrome.textHi)
            Gap(4)
            Text(reason, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            if (vpnLine != null) {
                Text(vpnLine, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk)
            }
            Choice(PcDownWords.KEEP_TITLE, if (keepOn) PcDownWords.KEEP_ON else PcDownWords.KEEP_OFF)
            if (!keepOn) {
                Primary(PcDownWords.KEEP_BUTTON, modifier = Modifier.fillMaxWidth(), onClick = onKeep)
            }
            Choice(PcDownWords.PHONE_TITLE, if (phoneModelOn) PcDownWords.PHONE_ON else PcDownWords.PHONE_OFF)
            if (!phoneModelOn) {
                Secondary(PcDownWords.PHONE_BUTTON, modifier = Modifier.fillMaxWidth(), onClick = onSetUpPhone)
            }
            Gap(12)
            Secondary(PcDownWords.RETRY, modifier = Modifier.fillMaxWidth(), onClick = onRetry)
            Gap(8)
            Text(PcDownWords.WAITS, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
            Quiet(PcDownWords.CLOSE, onClick = { PcDown.closeCard() })
        }
    }
}

@Composable
private fun Choice(title: String, detail: String) {
    val chrome = LocalChrome.current
    Gap(12)
    Text(title, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
    Text(detail, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
    Gap(6)
}

/** The three choices about the warning's look, inside Settings' Appearance card. */
@Composable
fun PcDownSettings(context: Context) {
    val chrome = LocalChrome.current
    val saved by PcDownLook.look(context).collectAsState()
    val look = saved ?: PcDownLook.Look()
    Text(PcDownWords.SETTING_TITLE, style = MaterialTheme.typography.titleSmall, color = chrome.textHi)
    Text(PcDownWords.SETTING_DETAIL, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
    Gap(8)
    Row {
        PcDownLook.Colour.entries.forEach { c ->
            val tap = { PcDownLook.set(context, look.copy(colour = c)) }
            if (c == look.colour) Primary(c.label, onClick = tap) else Secondary(c.label, onClick = tap)
            Spacer(Modifier.width(8.dp))
        }
    }
    SwitchLine(PcDownWords.EDGE_LABEL, look.edge) { PcDownLook.set(context, look.copy(edge = it)) }
    SwitchLine(PcDownWords.BUZZ_LABEL, look.buzz) { PcDownLook.set(context, look.copy(buzz = it)) }
}

@Composable
private fun SwitchLine(label: String, checked: Boolean, onChange: (Boolean) -> Unit) {
    val chrome = LocalChrome.current
    Gap(8)
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(label, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi, modifier = Modifier.weight(1f))
        Toggle(checked = checked, onCheckedChange = onChange)
    }
}
