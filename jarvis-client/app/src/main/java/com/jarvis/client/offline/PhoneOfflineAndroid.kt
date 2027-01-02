package com.jarvis.client.offline

import android.content.Context
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import com.jarvis.client.localai.SharedPrefsLocalAiFlags
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.Toggle
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import okhttp3.Interceptor

/**
 * The Android half of the Offline switch ([PhoneOffline]): where the choice is
 * stored, the one guard every internet client carries, the "Allow this once"
 * question, and the Settings plate.
 */
object PhoneOfflineAndroid {

    @Volatile private var app: Context? = null

    private val _on = MutableStateFlow(false)

    /** The switch, for screens that redraw when it changes. */
    val on: StateFlow<Boolean> = _on.asStateFlow()

    /** Remembers where the choice is stored. Called as the app starts, and by every entry point. */
    fun remember(context: Context) {
        val a = context.applicationContext
        app = a
        _on.value = PhoneOffline.Settings(SharedPrefsLocalAiFlags(a)).on
    }

    /**
     * Is Offline on? Read from the stored choice each time. Before the app has
     * told this object where that is (it does so as it starts), the answer is
     * "on": an internet request with no known choice is refused, never let go.
     */
    fun isOn(): Boolean {
        val a = app ?: return true
        return PhoneOffline.Settings(SharedPrefsLocalAiFlags(a)).on
    }

    fun isOn(context: Context): Boolean {
        remember(context)
        return _on.value
    }

    /**
     * Turns the switch. Turning it on stops a model download that is running
     * without the owner's "allow this once" (the speech model's too).
     */
    fun setOn(context: Context, value: Boolean) {
        val a = context.applicationContext
        PhoneOffline.Settings(SharedPrefsLocalAiFlags(a)).setOn(value)
        remember(a)
        if (value) {
            com.jarvis.client.modeldl.ModelDownloadAndroid.stopIfNotAllowed()
            com.jarvis.client.modeldl.SpeechModelDownload.stopIfNotAllowed()
        }
    }

    /**
     * Turns Offline on at the end of "Just this phone" set-up without stopping
     * a model download the person had already started there. Only that running
     * download carries on; a new one asks as usual.
     *
     * @return whether a download is still running.
     */
    fun setOnKeepingDownloads(context: Context): Boolean {
        val model = com.jarvis.client.modeldl.ModelDownloadAndroid.keepRunning()
        val speech = com.jarvis.client.modeldl.SpeechModelDownload.keepRunning()
        setOn(context, true)
        return model || speech
    }

    @Volatile private var next: Pair<PhoneOffline.Pass, Long>? = null

    /** Keeps the owner's one yes for the job their tap starts next (a minute at most). */
    fun allowNext(pass: PhoneOffline.Pass) {
        next = pass to System.currentTimeMillis()
    }

    /** The yes kept by [allowNext] for [use], taken so it cannot be used twice; null otherwise. */
    fun takeNext(use: PhoneOffline.Use): PhoneOffline.Pass? = synchronized(this) {
        val (pass, at) = next ?: return null
        if (pass.use != use) return null
        next = null
        pass.takeIf { System.currentTimeMillis() - at in 0..NEXT_MS }
    }

    private const val NEXT_MS = 60_000L

    /** The plain line a pre-check shows, or null when [use] may go. */
    fun problem(use: PhoneOffline.Use, pass: PhoneOffline.Pass?): String? =
        if (PhoneOffline.allows(isOn(), use, pass)) null else PhoneOfflineWords.refused(use)

    /**
     * The one guard: added with `addNetworkInterceptor` to every client that
     * can reach the internet, so it sees every hop of every request, redirects
     * included. A request goes when Offline is off, or when it carries the
     * owner's [PhoneOffline.Pass] for this same kind of job as its tag.
     */
    fun guard(use: PhoneOffline.Use): Interceptor = Interceptor { chain ->
        val pass = chain.request().tag(PhoneOffline.Pass::class.java)
        if (!PhoneOffline.allows(isOn(), use, pass)) throw PhoneOffline.Refused(use)
        chain.proceed(chain.request())
    }
}

/**
 * The "Offline is on. Allow this one download?" question for a button. [run]
 * goes straight on while Offline is off; while it is on, it asks, and only the
 * owner's tap on "Allow this once" makes the [PhoneOffline.Pass], kept with
 * [PhoneOfflineAndroid.allowNext] for the one job the tap then starts.
 */
class OfflineGate internal constructor(private val app: Context) {
    internal class Pending(val use: PhoneOffline.Use, val go: () -> Unit)

    internal var pending by mutableStateOf<Pending?>(null)

    /** Runs [go] now while Offline is off; while it is on, only after the owner's "Allow this once". */
    fun run(use: PhoneOffline.Use, go: () -> Unit) {
        if (!PhoneOfflineAndroid.isOn(app)) {
            go()
        } else if (use.mayAllowOnce) {
            pending = Pending(use, go)
        }
    }
}

/** One [OfflineGate] for a screen, with its question drawn when it is asking. */
@Composable
fun rememberOfflineGate(): OfflineGate {
    val context = LocalContext.current
    val gate = remember(context) { OfflineGate(context.applicationContext) }
    val asking = gate.pending
    if (asking != null) {
        AlertDialog(
            onDismissRequest = { gate.pending = null },
            title = { Text(PhoneOfflineWords.ASK_TITLE) },
            text = { Text(PhoneOfflineWords.ask(asking.use)) },
            confirmButton = {
                TextButton(onClick = {
                    gate.pending = null
                    PhoneOfflineAndroid.allowNext(PhoneOffline.Pass(asking.use))
                    asking.go()
                }) { Text(PhoneOfflineWords.ALLOW_ONCE) }
            },
            dismissButton = {
                TextButton(onClick = { gate.pending = null }) { Text(PhoneOfflineWords.NOT_NOW) }
            },
        )
    }
    return gate
}

/** The Settings plate: one switch and what it does and does not cover. */
@Composable
fun PhoneOfflineSection() {
    val context = LocalContext.current
    val chrome = LocalChrome.current
    remember(context) { PhoneOfflineAndroid.remember(context) }
    val on by PhoneOfflineAndroid.on.collectAsState()
    Section(PhoneOfflineWords.TITLE) {
        Plate {
            Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.fillMaxWidth()) {
                Column(Modifier.weight(1f)) {
                    Text(PhoneOfflineWords.SWITCH, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                    Text(PhoneOfflineWords.stateLine(on), style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                }
                Toggle(checked = on, onCheckedChange = { PhoneOfflineAndroid.setOn(context, it) })
            }
            Gap(8)
            Text(PhoneOfflineWords.STILL_WORKS, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Gap(4)
            Text(PhoneOfflineWords.CANNOT_CONTROL, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            if (on) {
                Gap(4)
                Text(PhoneOfflineWords.UPDATES, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            }
        }
    }
}
