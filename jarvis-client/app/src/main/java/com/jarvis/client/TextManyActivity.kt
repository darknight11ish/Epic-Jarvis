package com.jarvis.client

import android.os.Bundle
import android.view.WindowManager
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.fragment.app.FragmentActivity
import androidx.lifecycle.lifecycleScope
import com.jarvis.client.data.SecurityRules
import com.jarvis.client.net.TextMany
import com.jarvis.client.platform.DeviceSecure
import com.jarvis.client.service.TextManyRun
import com.jarvis.client.ui.approval.BiometricGate
import com.jarvis.client.ui.approval.ShieldApprovalCard
import com.jarvis.client.ui.theme.JarvisTheme
import com.jarvis.client.ui.theme.PlateEdges
import kotlinx.coroutines.launch

/**
 * The one card for a text to many people (the owner's "One list card",
 * 2026-12-31): every recipient by name, the exact words, a tick beside each,
 * and one yes with the fingerprint or PIN. Nothing is sent from the
 * notification that opens this, and leaving the screen while sending stops the
 * rest.
 */
class TextManyActivity : FragmentActivity() {

    private var checking = false
    private var revealed by mutableStateOf(false)
    private var problem by mutableStateOf("")

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // Names of the owner's contacts: never in a screenshot or recording.
        window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        val security = JarvisRuntime.settings.security.value
        revealed = !(security.appLock || security.privateLists)
        setContent { Screen() }
        if (!revealed) {
            reveal()
        }
    }

    override fun onDestroy() {
        if (isFinishing) TextManyRun.stop()
        super.onDestroy()
    }

    private fun reveal() {
        ask("Show the names", "Confirm it is you.", "the names were not shown") { revealed = true }
    }

    /** The same fingerprint or PIN check a risky approval uses. */
    private fun ask(title: String, subtitle: String, what: String, then: () -> Unit) {
        if (checking) return
        checking = true
        val method = JarvisRuntime.settings.security.value.method
        lifecycleScope.launch {
            try {
                if (!DeviceSecure.isSecure(this@TextManyActivity)) {
                    problem = TextMany.NO_LOCK
                    return@launch
                }
                val outcome = BiometricGate.check(this@TextManyActivity, title, subtitle, method)
                when (val verdict = SecurityRules.afterOwnerCheck(method, outcome, what)) {
                    SecurityRules.Verdict.Go -> {
                        problem = ""
                        then()
                    }
                    is SecurityRules.Verdict.Stop -> problem = verdict.say.orEmpty()
                }
            } finally {
                checking = false
            }
        }
    }

    @Composable
    private fun Screen() {
        val appearance = JarvisRuntime.appearance
        val chrome by appearance.chrome.collectAsState()
        val look by appearance.look.collectAsState()
        val bindings by appearance.bindings.collectAsState()
        JarvisTheme(
            chrome = chrome,
            idleColor = bindings.of(FaceState.IDLE).tint ?: com.jarvis.client.face.Palette.ICE_3,
            compact = look.compact,
            sharp = look.sharp,
            textScale = look.textScale,
            easyFont = look.textFont == com.jarvis.client.data.FontPref.EASY,
            edges = PlateEdges.valueOf(look.edges.name),
            transitions = look.transitions,
            switchStyle = com.jarvis.client.ui.theme.SwitchStyle.valueOf(look.toggleStyle.name),
            motionChoice = look.motionChoice,
        ) {
            ShieldApprovalCard()
            Card()
        }
    }

    @Composable
    private fun Card() {
        val state by TextManyRun.state.collectAsState()
        val s = state
        val off = remember(s?.request?.id) { mutableStateOf(emptySet<Int>()) }
        Column(
            Modifier
                .fillMaxSize()
                .background(MaterialTheme.colorScheme.background)
                .safeDrawingPadding()
                .padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            val ink = MaterialTheme.colorScheme.onBackground
            if (s == null) {
                Text(TextMany.EXPIRED, color = ink)
                OutlinedButton(onClick = { finish() }) { Text("Close") }
                return@Column
            }
            Text("Text many people", color = ink, style = MaterialTheme.typography.titleLarge)
            Text("This message, word for word:", color = ink)
            Text(s.request.text, color = ink, style = MaterialTheme.typography.titleMedium)
            Text("Plain texts only: chat apps and picture messages are not seen.", color = ink)
            if (problem.isNotBlank()) Text(problem, color = MaterialTheme.colorScheme.error)
            if (!revealed) {
                Button(onClick = { reveal() }) { Text("Show the names") }
                OutlinedButton(onClick = { TextManyRun.decline(this@TextManyActivity); finish() }) { Text("Don't send") }
                return@Column
            }
            LazyColumn(Modifier.weight(1f).fillMaxWidth()) {
                if (s.waiting) {
                    itemsIndexed(s.people) { i, person ->
                        Row(
                            Modifier
                                .fillMaxWidth()
                                .clickable {
                                    off.value = if (i in off.value) off.value - i else off.value + i
                                },
                            verticalAlignment = Alignment.CenterVertically,
                        ) {
                            Checkbox(checked = i !in off.value, onCheckedChange = null, Modifier.padding(12.dp))
                            Text(person.name, color = ink)
                        }
                    }
                } else {
                    itemsIndexed(s.lines) { _, line ->
                        Text(
                            "${line.person.name}: ${words(line)}",
                            color = ink,
                            modifier = Modifier.padding(vertical = 4.dp),
                        )
                    }
                }
                if (s.leftOut.isNotEmpty()) {
                    item { Text("Left out", color = ink, style = MaterialTheme.typography.titleMedium) }
                    itemsIndexed(s.leftOut) { _, l -> Text("${l.label}: ${l.why}", color = ink) }
                }
            }
            when {
                s.waiting -> {
                    val chosen = s.people.indices.toSet() - off.value
                    Button(
                        enabled = chosen.isNotEmpty(),
                        onClick = {
                            val id = s.request.id
                            ask(
                                TextMany.sendLabel(chosen.size),
                                "One text each, from your number. It cannot be undone.",
                                "nothing was sent",
                            ) {
                                // The list on screen is still the one confirmed.
                                if (TextManyRun.state.value?.request?.id == id) {
                                    TextManyRun.start(this@TextManyActivity, chosen)
                                }
                            }
                        },
                        modifier = Modifier.fillMaxWidth(),
                    ) { Text(TextMany.sendLabel(chosen.size)) }
                    OutlinedButton(
                        onClick = { TextManyRun.decline(this@TextManyActivity); finish() },
                        modifier = Modifier.fillMaxWidth(),
                    ) { Text("Don't send") }
                }
                s.sending -> {
                    Text("Leaving this screen also stops the rest.", color = ink)
                    Button(onClick = { TextManyRun.stop() }, modifier = Modifier.fillMaxWidth()) {
                        Text("Stop sending")
                    }
                }
                else -> {
                    if (s.note.isNotBlank()) Text(s.note, color = ink)
                    OutlinedButton(onClick = { finish() }, modifier = Modifier.fillMaxWidth()) {
                        Text("Close")
                    }
                }
            }
        }
    }

    private fun words(line: TextManyRun.Line): String = when (line.outcome) {
        TextManyRun.Outcome.WAITING -> "waiting"
        TextManyRun.Outcome.SENDING -> "sending"
        TextManyRun.Outcome.SENT -> "sent"
        TextManyRun.Outcome.FAILED -> "not sent. ${line.why}"
        TextManyRun.Outcome.NOT_SENT -> "not sent"
    }
}
