package com.jarvis.client.assistant

import android.Manifest
import android.content.Intent
import android.os.Bundle
import android.view.WindowManager
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.lifecycle.lifecycleScope
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.LinkState
import com.jarvis.client.MainActivity
import com.jarvis.client.data.PhoneExtras
import com.jarvis.client.data.SecurityRules
import com.jarvis.client.FaceState
import com.jarvis.client.net.Handsfree
import com.jarvis.client.net.NoteCapture
import com.jarvis.client.net.ScreenLook
import com.jarvis.client.platform.DeviceSecure
import com.jarvis.client.service.EventService
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.VoiceButton
import com.jarvis.client.ui.theme.JarvisTheme
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.ui.theme.PlateEdges
import com.jarvis.client.voice.VoiceSession
import kotlinx.coroutines.launch

/**
 * The small Atlas panel over whatever app is in front (the owner's pick of
 * 2026-12-27), opened only by [JarvisVoiceInteractionSession] when the owner
 * turned it on ([PhoneExtras.Switch.PANEL]). Off by default.
 *
 * WHAT IT IS: the same chat and the same talk button as Home, in a sheet at
 * the bottom with the app behind still showing. It talks to the PC exactly as
 * Home does; no words are made on the phone.
 *
 * WHAT IT DELIBERATELY IS NOT: it never shows an approval card and has no way
 * to answer one (it only says one is waiting), it never shows over the lock
 * screen, and it opens the whole app instead when App lock would ask first.
 * Not exported: only the assistant gesture starts it. It closes when the owner
 * leaves it.
 */
class AssistPanelActivity : ComponentActivity() {

    private var micGranted: (() -> Unit)? = null

    private val micPermission = registerForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { granted ->
        if (granted) micGranted?.invoke()
        micGranted = null
    }

    /** True once "Open Atlas" was tapped: the talking goes on in the app. */
    private var handingOver = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val ready = runCatching { JarvisRuntime.initialize(this) }.isSuccess
        if (!ready || !mayShow(this, intent.getBooleanExtra(EXTRA_ASKED_FOR, false))) {
            openAtlas()
            return
        }
        enableEdgeToEdge()
        if (SecurityRules.blockScreenCapture(JarvisRuntime.settings.security.value)) {
            setRecentsScreenshotEnabled(false)
            window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        }
        EventService.start(this)
        JarvisRuntime.startStream()
        lifecycleScope.launch {
            JarvisRuntime.voice.refreshStatus()
            JarvisRuntime.refreshPending()
            if (savedInstanceState == null && intent.getBooleanExtra(EXTRA_LISTEN, false) &&
                JarvisRuntime.voice.status.value.canPushToTalk &&
                // Asking for the microphone is left to a tap on the button.
                JarvisRuntime.voice.recorder.hasPermission()
            ) {
                beginVoice()
            }
        }
        // The "Looked at: ... screen" line is on show from here on.
        ScreenLook.shown()
        setContent { Panel() }
    }

    override fun onStart() {
        super.onStart()
        if (JarvisRuntime.isInitialized) JarvisRuntime.voice.appReturned()
    }

    override fun onStop() {
        super.onStop()
        if (isChangingConfigurations || handingOver || !JarvisRuntime.isInitialized) return
        // Left without "Open Atlas": the microphone closes and nothing goes on
        // being read aloud from a panel that is gone. The answer stays in chat.
        val voice = JarvisRuntime.voice
        when (voice.phase.value) {
            VoiceSession.Phase.CAPTURING -> voice.cancel()
            VoiceSession.Phase.SPEAKING -> voice.stopSpeaking()
            else -> Unit
        }
        finish()
    }

    private fun beginVoice() {
        val voice = JarvisRuntime.voice
        // Read at the press, as on Home: a phone that cannot say counts as locked.
        val unlockedAtPress = !DeviceSecure.isLocked(this)
        if (voice.recorder.hasPermission()) {
            voice.begin(unlockedAtPress = unlockedAtPress)
            return
        }
        micGranted = { voice.begin(unlockedAtPress = unlockedAtPress) }
        micPermission.launch(Manifest.permission.RECORD_AUDIO)
    }

    /**
     * The same order as Home's Send: hands-free and `#note` lines and this
     * phone's own switches are handled here, everything else goes to the PC.
     * Returns the phone's own answer to show, or null.
     */
    private fun sendTyped(words: String): String? {
        Handsfree.command(words)?.let { asked ->
            lifecycleScope.launch { JarvisRuntime.setNotice(JarvisRuntime.handsfreeCommand(asked)) }
            return null
        }
        NoteCapture.prefixed(words)?.let { note ->
            lifecycleScope.launch { JarvisRuntime.fileChatNote(note) }
            return null
        }
        JarvisRuntime.phoneLocalCommand(words)?.let { return it }
        // Screen reading, scrolling and app steps work here as they do on Home.
        JarvisRuntime.startScreenTask(words)?.let { return it }
        JarvisRuntime.sendTypedChatSoon(words)
        return null
    }

    private fun openAtlas() {
        handingOver = true
        startActivity(
            Intent(this, MainActivity::class.java)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP),
        )
        finish()
    }

    @Composable
    private fun Panel() {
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
            BackHandler { finish() }
            Box(Modifier.fillMaxSize()) {
                // The app behind, dimmed. A tap on it closes the panel.
                Box(
                    Modifier
                        .fillMaxSize()
                        .background(Color.Black.copy(alpha = 0.35f))
                        .clickable(
                            interactionSource = remember { MutableInteractionSource() },
                            indication = null,
                            onClickLabel = "Close Atlas",
                        ) { finish() },
                )
                Sheet(Modifier.align(Alignment.BottomCenter))
            }
        }
    }

    @Composable
    private fun Sheet(modifier: Modifier) {
        val chrome = LocalChrome.current
        val voice = JarvisRuntime.voice
        val chat = JarvisRuntime.chat
        val link by JarvisRuntime.link.collectAsState()
        val phase by voice.phase.collectAsState()
        val status by voice.status.collectAsState()
        val transcript by voice.transcript.collectAsState()
        val voiceNotice by voice.notice.collectAsState()
        val notice by JarvisRuntime.notice.collectAsState()
        val question by chat.question.collectAsState()
        val reply by chat.reply.collectAsState()
        val streaming by chat.streaming.collectAsState()
        val error by chat.error.collectAsState()
        val pending by JarvisRuntime.pending.collectAsState()
        val looked by ScreenLook.line.collectAsState()
        val micLevelState = voice.micLevel.collectAsState()
        val micLevel = remember { derivedStateOf { micLevelState.value ?: 0f } }
        var draft by rememberSaveable { mutableStateOf("") }
        var answeredHere by rememberSaveable { mutableStateOf<String?>(null) }
        val connected = link == LinkState.CONNECTED

        Column(
            modifier
                .fillMaxWidth()
                .imePadding()
                .background(chrome.surface1, RoundedCornerShape(topStart = 20.dp, topEnd = 20.dp))
                // Taps inside the sheet must not fall through to the dimmed app.
                .clickable(
                    interactionSource = remember { MutableInteractionSource() },
                    indication = null,
                ) {}
                .navigationBarsPadding()
                .padding(16.dp),
        ) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                Secondary("Open Atlas") { openAtlas() }
                Secondary("Close") { finish() }
            }
            looked?.let {
                Gap(8)
                Text(it, style = MaterialTheme.typography.labelMedium, color = chrome.textMid)
                Gap(4)
                Secondary("Forget what it saw") { ScreenLook.drop() }
                val readScreen by JarvisRuntime.reader.screenAllowed.collectAsState()
                if (readScreen) {
                    Secondary("Read this aloud") {
                        val words = ScreenLook.peekWords()
                        if (words != null && JarvisRuntime.reader.readScreen(words)) openAtlas()
                    }
                }
            }
            Gap(8)
            Column(
                Modifier
                    .fillMaxWidth()
                    .heightIn(max = 260.dp)
                    .verticalScroll(rememberScrollState()),
            ) {
                // The phone's own answer to the last line typed here replaces
                // the older question and answer, so it does not read as theirs.
                val mine = answeredHere
                if (mine != null) {
                    Text(mine, style = MaterialTheme.typography.bodyLarge, color = chrome.textHi)
                } else {
                    val heard = transcript?.takeIf { it.isNotBlank() } ?: question
                    if (!heard.isNullOrBlank()) {
                        Text("You: $heard", style = MaterialTheme.typography.bodyMedium, color = chrome.textMid)
                        Gap(6)
                    }
                    if (reply.isNotBlank()) {
                        Text(reply, style = MaterialTheme.typography.bodyLarge, color = chrome.textHi)
                    }
                }
            }
            val state = when {
                !connected -> "Atlas can't reach your PC right now."
                phase == VoiceSession.Phase.CAPTURING -> "Listening…"
                phase == VoiceSession.Phase.VERIFYING -> com.jarvis.client.MicWords.WAITING
                phase == VoiceSession.Phase.THINKING || (streaming && reply.isBlank()) -> "Thinking…"
                else -> null
            }
            listOfNotNull(state, voiceNotice, notice, error).distinct().forEach {
                Gap(6)
                Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            }
            if (pending.isNotEmpty()) {
                Gap(8)
                Text(
                    if (pending.size == 1) {
                        "1 card is waiting for your yes. Open Atlas to answer it."
                    } else {
                        "${pending.size} cards are waiting for your yes. Open Atlas to answer them."
                    },
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.warnInk,
                )
            }
            if (phase == VoiceSession.Phase.SPEAKING) {
                Gap(8)
                Secondary("Stop speaking") { voice.stopSpeaking() }
            }
            Gap(10)
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                OutlinedTextField(
                    value = draft,
                    onValueChange = { draft = it },
                    placeholder = { Text("Ask Atlas") },
                    modifier = Modifier.weight(1f),
                    maxLines = 3,
                )
                Box(Modifier.padding(start = 8.dp)) {
                    Secondary("Send", enabled = connected && !streaming && draft.isNotBlank()) {
                        val words = draft.trim()
                        draft = ""
                        answeredHere = sendTyped(words)
                    }
                }
                if (status.canPushToTalk) {
                    VoiceButton(
                        enabled = connected,
                        capturing = phase == VoiceSession.Phase.CAPTURING,
                        micLevel = micLevel,
                        onBegin = { answeredHere = null; beginVoice() },
                        onHoldStarted = { voice.holdStarted() },
                        onRelease = { voice.release() },
                        onCancel = { voice.cancel() },
                        modifier = Modifier.padding(start = 8.dp),
                    )
                }
            }
        }
    }

    companion object {
        /** True: start listening as the panel opens. Set by the session only. */
        const val EXTRA_LISTEN = "com.jarvis.client.extra.PANEL_LISTEN"

        /** A button set to "Listen once" opened the panel. This screen is not exported. */
        const val EXTRA_ASKED_FOR = "com.jarvis.client.extra.PANEL_ASKED_FOR"

        fun listenIntent(context: android.content.Context): Intent =
            Intent(context, AssistPanelActivity::class.java)
                .putExtra(EXTRA_LISTEN, true)
                .putExtra(EXTRA_ASKED_FOR, true)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP)

        /** Whether the panel may show now, or the whole app must. Needs the runtime started. */
        fun mayShow(context: android.content.Context, askedFor: Boolean = false): Boolean =
            AssistPanelRules.usePanel(
                // "Listen once" chosen for a button is its own yes to the panel.
                on = askedFor || JarvisRuntime.settings.extraOn(PhoneExtras.Switch.PANEL),
                paired = JarvisRuntime.isPaired() && !JarvisRuntime.phoneOnlyNow(),
                appWouldLock = com.jarvis.client.appLockWouldLock(
                    android.os.SystemClock.elapsedRealtime(),
                    JarvisRuntime.settings.security.value,
                ),
                phoneLocked = DeviceSecure.isLocked(context),
            )
    }
}
