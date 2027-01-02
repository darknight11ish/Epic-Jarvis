package com.jarvis.client.localai

import android.content.ContentResolver
import android.net.Uri
import android.provider.OpenableColumns
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Kicker
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.TextInput
import com.jarvis.client.ui.parts.Toggle
import com.jarvis.client.ui.screens.TopBar
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * "Local AI" - a model running on this phone, in its own screen.
 *
 * ## What is drawn, and what is not
 *
 * The screen opens with a switch that is **off**. While it is off there is no
 * engine, no model and no file picker: only the explanation, the one permanent
 * label and the switch. Turning it on shows the models already on the phone
 * and an Import button; loading a model is a separate tap, and only a full
 * conversation with a loaded model draws the chat.
 *
 * Nothing downloads. The only way a model arrives is the owner picking a
 * `.gguf` file they already put on the phone. Nothing loads by itself: the
 * engine is created inside the Load tap.
 *
 * ## Leaving the screen frees the model
 *
 * [DisposableEffect] calls `controller.close()` when the screen leaves the
 * composition, which destroys the native handle. A model is hundreds of
 * megabytes; keeping it alive on the way back to Home is how the next app on
 * the phone gets killed. That is the memory-saving rule that matters, and it
 * had to stay while the idle rule changed: within the screen, five minutes
 * with nothing asked (or typed) frees the model too (`LocalEnginePolicy`).
 *
 * ## The keyboard must not hide the input or Send (field test, 2026-11-13)
 *
 * The chat used to be one plate at the end of the scrolling list, so with the
 * keyboard up the list clipped it and `Send` left the accessibility tree
 * entirely - the tester could only send after pressing BACK. The chat history
 * still scrolls (it is a list item), but the composer (field, Send, Clear) is
 * now pinned below the list, inside the app's root `imePadding()`, so the
 * keyboard shrinks the screen and the composer stays on it. The permanent
 * label is pinned above the list for the same reason: it must be readable
 * even while a question is being typed.
 *
 * ## The file picker is the one step that needs exact words
 *
 * Android's document picker is a different app. The Import plate therefore
 * says exactly what to tap - the button, the picker, then Open - because
 * "import a model" alone is not enough for a beginner holding a phone.
 */
@Composable
fun LocalAiScreen(
    onBack: () -> Unit,
    /** The fingerprint or PIN check, before the phone-alone cloud is turned up. */
    ownerCheck: (then: () -> Unit, stopped: (String?) -> Unit) -> Unit,
    modifier: Modifier = Modifier,
    /** "Hide memory lists and chat history" hides the saved chats here too. */
    privateHidden: Boolean = false,
    onShowPrivate: () -> Unit = {},
    showPrivateBusy: Boolean = false,
) {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    // With no PC at all, nothing on this screen talks about one (2026-12-27).
    val noPc = remember { com.jarvis.client.JarvisRuntime.phoneOnlyNow() }
    val scope = rememberCoroutineScope()
    val controller = remember(context) {
        // The phone's automatic fallback may hold a model; free it first.
        com.jarvis.client.JarvisRuntime.releasePhoneFallback()
        LocalAiController(
            engineFactory = { PhoneEngine(llama = LlamaEngine(), litert = LiteRtEngine(context.cacheDir.path)) },
            store = ModelStoreAndroid.forApp(context),
            tier = DeviceTiersAndroid.read(context),
            settings = LocalAiSettings(SharedPrefsLocalAiFlags(context)),
            history = BenchmarkAndroid.history(context),
            memory = BenchmarkAndroid.memory(),
            persona = { SharedPrefsLocalPersona(context).read() },
            onModelDeleted = { LiteRtEngine.clearCache(context.cacheDir.path, it) },
            lowMemory = {
                com.jarvis.client.JarvisRuntime.settings.freeAiMemory.value &&
                    DeviceTiersAndroid.lowOnMemory(context)
            },
        )
    }
    val state by controller.state.collectAsState()

    var draft by rememberSaveable { mutableStateOf("") }
    var pickerNotice by remember { mutableStateOf<String?>(null) }
    var pendingDelete by remember { mutableStateOf<String?>(null) }
    var showMore by rememberSaveable { mutableStateOf(false) }
    val automationChanges by com.jarvis.client.data.PhoneAutomationStore.changes.collectAsState()
    val automationWaiting = remember(automationChanges) {
        com.jarvis.client.data.PhoneAutomationStore(context).all().any { !it.approved }
    }

    DisposableEffect(controller) {
        onDispose { controller.close() }
    }

    // Re-read the folder when the switch goes on, and after an import the
    // controller refreshes on its own.
    LaunchedEffect(state.switchOn) {
        if (state.switchOn) controller.refreshModels()
    }

    // The screen's heartbeat. It is the only caller of tick(), so the
    // five-minute idle unload and the 180-second cap exist exactly while this
    // screen does.
    LaunchedEffect(state.switchOn) {
        if (!state.switchOn) return@LaunchedEffect
        while (true) {
            delay(TICK_MILLIS)
            controller.tick()
        }
    }

    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri: Uri? ->
        if (uri == null) return@rememberLauncherForActivityResult
        val picked = queryPicked(context.contentResolver, uri)
        if (picked == null) {
            pickerNotice = "Atlas could not read that file's name. Tap Import a model and pick it again."
        } else {
            pickerNotice = null
            scope.launch {
                controller.importModel(picked.name, picked.size) {
                    runCatching { context.contentResolver.openInputStream(uri) }.getOrNull()
                }
            }
        }
    }

    fun send() {
        val text = draft.trim()
        if (text.isEmpty() || !state.switchOn) return
        draft = ""
        scope.launch { controller.send(text) }
    }

    // The chat exists once a model is loaded (or is being loaded, or a reply
    // is running). It decides whether the composer is pinned at the bottom of
    // the screen; the history itself stays in the scrolling list above it.
    val chatVisible = state.loadedModel != null || state.engine == EngineState.READY ||
        state.engine == EngineState.GENERATING

    // Follow the conversation. The chat is the LAST item of a long list (models,
    // import, speed test come first), so a reply used to land below the fold,
    // behind the pinned input box, and read as "no reply" (field test
    // 2026-12-10). Whenever a line is added or the reply grows, scroll to the
    // end so the newest words sit just above the box.
    val listState = rememberLazyListState()
    LaunchedEffect(
        chatVisible,
        LocalAiScroll.followKey(state.lines.size, state.streamingText.length, state.generating),
    ) {
        if (LocalAiScroll.shouldFollow(chatVisible, state.lines.size, state.streamingText, state.generating)) {
            val last = listState.layoutInfo.totalItemsCount - 1
            if (last >= 0) listState.scrollToItem(last)
        }
    }

    val addModel: LazyListScope.() -> Unit = {
        item(key = "add-heading") {
            Kicker(LocalAiWords.ADD_A_MODEL)
        }

        item(key = "import") {
            Plate {
                Primary(
                    LocalAiWords.IMPORT,
                    enabled = !state.busy && !state.generating,
                    busy = state.busy && state.importName != null,
                    onClick = { picker.launch(arrayOf("*/*")) },
                )
                Gap(6)
                Text(
                    LocalAiWords.IMPORT_HELP,
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textMid,
                )
            }
        }

        item(key = "recommended-models") {
            // Two fixed suggestions with one Download tap each
            // (2026-12-19): the same check, fingerprint and store as
            // a pasted link, so the backup can be set up in one tap.
            com.jarvis.client.modeldl.RecommendedModelsPlate(
                enabled = !state.busy && !state.generating,
                refresh = state.models.size.toLong(),
            )
        }

        item(key = "model-from-link") {
            // A model fetched from a link the owner pastes (2026-12-14):
            // checked for size and fit first, fetched only on a tap,
            // and kept through the same store as an imported file.
            com.jarvis.client.modeldl.ModelFromLinkPlate(
                enabled = !state.busy && !state.generating,
                onLanded = { scope.launch { controller.refreshModels() } },
            )
        }
    }

    Column(modifier.fillMaxSize().background(chrome.surface0)) {
        TopBar(LocalAiWords.TITLE, onBack, subtitle = LocalAiWords.SUBTITLE)

        // The permanent label, pinned above the scrolling list rather than
        // living in it. It is drawn on every visit, on and off, because the
        // one thing this screen must never blur is which machine is
        // answering - and when the keyboard is up the list scrolls, so a
        // label inside it is exactly the thing that would scroll away.
        Column(
            Modifier.fillMaxWidth().padding(horizontal = 18.dp).padding(top = 4.dp),
        ) {
            Plate {
                Text(
                    LocalAiWords.PERMANENT_LABEL,
                    style = MaterialTheme.typography.bodyMedium,
                    color = chrome.textHi,
                    modifier = Modifier.semantics {
                        contentDescription = LocalAiWords.PERMANENT_LABEL
                    },
                )
            }
        }

        LazyColumn(
            state = listState,
            verticalArrangement = Arrangement.spacedBy(10.dp),
            modifier = Modifier.weight(1f).fillMaxWidth().padding(horizontal = 18.dp),
        ) {
            item(key = "switch") {
                Plate {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text(
                                LocalAiWords.SWITCH_LABEL,
                                style = MaterialTheme.typography.bodyLarge,
                                color = chrome.textHi,
                            )
                            Text(
                                if (state.switchOn) {
                                    if (noPc) com.jarvis.client.offline.PhoneOnlyWords.MODEL_ON else LocalAiWords.SWITCH_ON_DETAIL
                                } else {
                                    if (noPc) com.jarvis.client.offline.PhoneOnlyWords.MODEL_OFF else LocalAiWords.SWITCH_OFF_DETAIL
                                },
                                style = MaterialTheme.typography.labelSmall,
                                color = chrome.textMid,
                            )
                        }
                        Toggle(
                            checked = state.switchOn,
                            enabled = !state.generating && !state.busy,
                            onCheckedChange = { on -> scope.launch { controller.setSwitch(on) } },
                        )
                    }
                }
            }

            // Installed models first (seen on a real phone, 2026-12-22: they sat
            // below every option and download).
            if (state.switchOn) {
                item(key = "models-heading") {
                    Kicker(LocalAiWords.MODELS)
                }

                if (state.models.isEmpty() && !(state.busy && state.importName != null)) {
                    item(key = "no-models") {
                        Text(
                            LocalAiWords.NO_MODELS,
                            style = MaterialTheme.typography.bodyMedium,
                            color = chrome.textMid,
                        )
                    }
                }

                items(state.models, key = { it.name }) { model ->
                    ModelRow(
                        model = model,
                        loaded = state.loadedModel == model.name,
                        engineState = state.engine,
                        busy = state.busy || state.generating,
                        onLoad = { scope.launch { controller.load(model.name) } },
                        onUnload = { scope.launch { controller.unload() } },
                        onDelete = { pendingDelete = model.name },
                    )
                }

                // Several models for different jobs (phonemodel/, 2026-12-27).
                if (state.models.count { it.verdict.fits } > 1) {
                    item(key = "which-model") {
                        com.jarvis.client.phonemodel.PhoneModelChoicesPlate(state.models)
                    }
                }

                if (state.engine == EngineState.UNAVAILABLE) {
                    item(key = "no-engine") {
                        Text(
                            LocalAiWords.NO_ENGINE_NOTE,
                            style = MaterialTheme.typography.bodySmall,
                            color = chrome.textMid,
                        )
                    }
                }
            }

            if (!state.switchOn) {
                item(key = "off") {
                    Plate {
                        Text(
                            LocalAiWords.INTRO,
                            style = MaterialTheme.typography.bodyMedium,
                            color = chrome.textMid,
                        )
                        Gap(8)
                        Text(
                            LocalAiWords.OFF_NOTE,
                            style = MaterialTheme.typography.bodySmall,
                            color = chrome.textMid,
                        )
                        Gap(10)
                        Text(
                            controller.tier.summary,
                            style = MaterialTheme.typography.labelSmall,
                            color = chrome.textLo,
                        )
                        Gap(8)
                        Text(
                            LocalAiWords.BRING_YOUR_OWN,
                            style = MaterialTheme.typography.bodySmall,
                            color = chrome.textMid,
                        )
                    }
                }
            }

            val notice = state.notice
            if (notice != null) {
                item(key = "notice") {
                    StatusLine(
                        text = notice,
                        problem = state.noticeIsProblem,
                        onDismiss = {
                            controller.dismissNotice()
                            pickerNotice = null
                        },
                    )
                }
            }
            val localNotice = pickerNotice
            if (localNotice != null) {
                item(key = "picker-notice") {
                    StatusLine(
                        text = localNotice,
                        problem = true,
                        onDismiss = { pickerNotice = null },
                    )
                }
            }

            if (state.switchOn) {
                if (state.busy && state.importName != null) {
                    item(key = "import-progress") {
                        Text(
                            LocalAiWords.progressLine(state.importCopied, state.importTotal),
                            style = MaterialTheme.typography.bodyMedium,
                            color = chrome.textHi,
                        )
                    }
                }
                // With no model yet, adding one IS the everyday thing.
                if (state.models.isEmpty()) addModel()
            }

            // A draft waiting for its approval is in sight without opening More
            // (data/PhoneAutomations.kt); otherwise they sit with the rest.
            if (automationWaiting) {
                item(key = "automations-waiting") { com.jarvis.client.ui.screens.PhoneAutomationsPlate() }
            }

            // Everything else, one tap away (the owner's choice of 2026-12-22).
            item(key = "more") {
                Quiet(
                    if (showMore) LocalAiWords.FEWER_OPTIONS else LocalAiWords.MORE_OPTIONS,
                    onClick = { showMore = !showMore },
                )
            }
            if (showMore) {
            if (!automationWaiting) {
                item(key = "automations") { com.jarvis.client.ui.screens.PhoneAutomationsPlate() }
            }

            item(key = "phone-chats") {
                // What this phone answered by itself (offline/PhoneChats.kt).
                com.jarvis.client.ui.screens.PhoneChatsPlate(privateHidden, onShowPrivate, showPrivateBusy)
            }

            item(key = "connected-help") {
                // The phone's model helping while the PC IS connected
                // (2026-12-19): key facts and quick answers, both off by default.
                if (!noPc) ConnectedHelpPlate()
            }

            item(key = "phone-tools") {
                // Phone tools while the PC is off (2026-12-14): its own switch,
                // independent of the model switch above, because it loads no model.
                val toolsChanges by com.jarvis.client.offline.PhoneToolsSettings.changes.collectAsState()
                val tools = remember(context) { com.jarvis.client.offline.PhoneToolsAndroid.settings(context) }
                val toolsOn = remember(toolsChanges) { tools.enabled }
                val kept = remember(toolsChanges) {
                    com.jarvis.client.offline.PhoneToolsAndroid.notes(context).all().size
                }
                Plate {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Column(Modifier.weight(1f)) {
                            Text(
                                com.jarvis.client.offline.PhoneToolsSettings.LABEL,
                                style = MaterialTheme.typography.bodyLarge,
                                color = chrome.textHi,
                            )
                            Text(
                                (if (toolsOn) {
                                    com.jarvis.client.offline.PhoneToolsSettings.ON_DETAIL
                                } else {
                                    com.jarvis.client.offline.PhoneToolsSettings.OFF_DETAIL
                                }).let { if (noPc) com.jarvis.client.offline.PhoneOnlyWords.withoutPc(it) else it },
                                style = MaterialTheme.typography.labelSmall,
                                color = chrome.textMid,
                            )
                            if (kept > 0) {
                                Text(
                                    "Notes kept on this phone: $kept. Type \"show my phone notes\" to see them.",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = chrome.textMid,
                                )
                            }
                        }
                        Toggle(
                            checked = toolsOn,
                            enabled = true,
                            onCheckedChange = { on -> tools.setEnabled(on) },
                        )
                    }
                }
            }

            item(key = "phone-speech") {
                // Hearing the owner on this phone while the PC is off
                // (2026-12-14): one choice of three. Each row's switch picks it;
                // turning the chosen one off goes back to "your PC only".
                val speechChanges by com.jarvis.client.offline.speech.PhoneSpeechSettings.changes.collectAsState()
                val speech = remember(context) {
                    com.jarvis.client.offline.speech.PhoneSpeechSettings(SharedPrefsLocalAiFlags(context))
                }
                val engine = remember(speechChanges) { speech.engine }
                Plate {
                    Column {
                        Text(
                            com.jarvis.client.offline.speech.PhoneSpeechWords.LABEL,
                            style = MaterialTheme.typography.bodyLarge,
                            color = chrome.textHi,
                        )
                        Text(
                            com.jarvis.client.offline.speech.PhoneSpeechWords.detail(engine)
                                .let { if (noPc) com.jarvis.client.offline.PhoneOnlyWords.withoutPc(it) else it },
                            style = MaterialTheme.typography.labelSmall,
                            color = chrome.textMid,
                        )
                        for (choice in listOf(
                            com.jarvis.client.offline.speech.PhoneSpeechSettings.Engine.PHONE_MODEL,
                            com.jarvis.client.offline.speech.PhoneSpeechSettings.Engine.ANDROID_OFFLINE,
                        )) {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                Text(
                                    com.jarvis.client.offline.speech.PhoneSpeechWords.choice(choice),
                                    style = MaterialTheme.typography.bodyMedium,
                                    color = chrome.textHi,
                                    modifier = Modifier.weight(1f),
                                )
                                Toggle(
                                    checked = engine == choice,
                                    enabled = true,
                                    onCheckedChange = { on ->
                                        speech.setEngine(
                                            if (on) choice else com.jarvis.client.offline.speech.PhoneSpeechSettings.Engine.PC_ONLY,
                                        )
                                        // Turning Atlas's speech model on is the owner's tap to get
                                        // its files when they are not here yet (2026-12-19).
                                        if (on && choice == com.jarvis.client.offline.speech.PhoneSpeechSettings.Engine.PHONE_MODEL &&
                                            !com.jarvis.client.modeldl.SpeechModelDownload.here(context)
                                        ) {
                                            com.jarvis.client.modeldl.SpeechModelDownload.download(context)
                                        }
                                    },
                                )
                            }
                        }
                        if (engine == com.jarvis.client.offline.speech.PhoneSpeechSettings.Engine.PHONE_MODEL) {
                            com.jarvis.client.modeldl.SpeechModelPart()
                        }
                    }
                }
            }

            if (!noPc) item(key = "pc-wait") {
                // Typed messages kept for the PC while it is off (2026-12-14,
                // offline/PcWait.kt): keep them, and send them by themselves.
                val waitChanges by com.jarvis.client.offline.PcWaitSettings.changes.collectAsState()
                val wait = remember(context) {
                    com.jarvis.client.offline.PcWaitSettings(SharedPrefsLocalAiFlags(context))
                }
                val keep = remember(waitChanges) { wait.keep }
                val auto = remember(waitChanges) { wait.auto }
                Plate {
                    Column {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f)) {
                                Text(
                                    com.jarvis.client.offline.PcWaitWords.LABEL,
                                    style = MaterialTheme.typography.bodyLarge,
                                    color = chrome.textHi,
                                )
                                Text(
                                    com.jarvis.client.offline.PcWaitWords.DETAIL,
                                    style = MaterialTheme.typography.labelSmall,
                                    color = chrome.textMid,
                                )
                            }
                            Toggle(checked = keep, enabled = true, onCheckedChange = { on -> wait.keep = on })
                        }
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Column(Modifier.weight(1f)) {
                                Text(
                                    com.jarvis.client.offline.PcWaitWords.AUTO_LABEL,
                                    style = MaterialTheme.typography.bodyMedium,
                                    color = chrome.textHi,
                                )
                                Text(
                                    com.jarvis.client.offline.PcWaitWords.AUTO_DETAIL,
                                    style = MaterialTheme.typography.labelSmall,
                                    color = chrome.textMid,
                                )
                            }
                            Toggle(checked = auto, enabled = keep, onCheckedChange = { on -> wait.auto = on })
                        }
                    }
                }
            }

            // The free cloud when the PC is off (cloud/PhoneCloud.kt): off
            // until the owner turns it on, and every question asks first.
            item(key = "cloud-backup") {
                if (noPc) {
                    com.jarvis.client.cloud.PhoneOnlyCloudPlate(ownerCheck)
                } else {
                    com.jarvis.client.cloud.PhoneCloudPlate()
                }
            }

                if (state.switchOn) {
                    if (state.models.isNotEmpty()) addModel()
                item(key = "benchmark") {
                    BenchmarkPlate(
                        state = state,
                        onRun = { scope.launch { controller.runBenchmark() } },
                        onClear = { scope.launch { controller.clearBenchmarks() } },
                    )
                }
                }
            }

            // Last, so a new reply is what the list scrolls to.
            if (state.switchOn) {
                if (chatVisible) {
                    item(key = "chat") {
                        ChatHistoryPlate(state)
                    }
                }
            }

            item(key = "space-bottom") { Spacer(Modifier.height(12.dp)) }
        }

        // The composer lives OUTSIDE the scrolling list and after it, so it is
        // pinned just above the bottom of the screen. The root's `imePadding`
        // is what keeps this Column above the keyboard (MainActivity applies
        // it once, app-wide); a list item could be scrolled or clipped out of
        // the tree, and with the keyboard up that is exactly what used to
        // happen to the field and to Send. Never add a second `imePadding`
        // here - the root already pays that inset.
        if (chatVisible) {
            ChatComposer(
                state = state,
                draft = draft,
                onDraftChange = {
                    draft = it
                    controller.noteTyping()
                },
                onSend = { send() },
                onClear = { draft = "" },
                modifier = Modifier.fillMaxWidth().padding(horizontal = 18.dp),
            )
            Spacer(Modifier.height(8.dp))
        }
    }

    val deleteName = pendingDelete
    if (deleteName != null) {
        Dialog(onDismissRequest = { pendingDelete = null }) {
            Plate(Modifier.fillMaxWidth()) {
                Text(
                    LocalAiWords.DELETE,
                    style = MaterialTheme.typography.titleMedium,
                    color = chrome.textHi,
                )
                Gap(6)
                Text(
                    LocalAiWords.deleteQuestion(deleteName),
                    style = MaterialTheme.typography.bodyMedium,
                    color = chrome.textMid,
                )
                Gap(10)
                Row(horizontalArrangement = Arrangement.End, modifier = Modifier.fillMaxWidth()) {
                    Quiet(LocalAiWords.CANCEL, color = chrome.textMid) { pendingDelete = null }
                    Quiet(LocalAiWords.DELETE_YES, color = chrome.warnInk) {
                        pendingDelete = null
                        scope.launch { controller.deleteModel(deleteName) }
                    }
                }
            }
        }
    }
}

/** One model: what it is, whether it fits, and the three things to do with it. */
@Composable
private fun ModelRow(
    model: LocalAiModel,
    loaded: Boolean,
    engineState: EngineState,
    busy: Boolean,
    onLoad: () -> Unit,
    onUnload: () -> Unit,
    onDelete: () -> Unit,
) {
    val chrome = LocalChrome.current
    val fits = model.verdict.fits
    Plate {
        Text(
            model.name,
            style = MaterialTheme.typography.bodyLarge,
            color = chrome.textHi,
        )
        Gap(2)
        Text(
            LocalAiWords.modelDetail(model),
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textMid,
        )
        Gap(4)
        Text(
            model.verdict.words,
            style = MaterialTheme.typography.bodySmall,
            color = if (fits) chrome.textMid else chrome.warnInk,
        )
        val refusal = LocalAiWords.refusalLine(model.verdict)
        if (refusal != null) {
            Gap(2)
            Text(
                refusal,
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textLo,
            )
        }
        Gap(6)
        Row(verticalAlignment = Alignment.CenterVertically) {
            if (loaded) {
                Secondary(LocalAiWords.UNLOAD, enabled = !busy, onClick = onUnload)
            } else {
                Primary(
                    if (engineState == EngineState.LOADING && busy) {
                        LocalAiWords.LOADING
                    } else {
                        LocalAiWords.LOAD
                    },
                    enabled = fits && !busy && engineState != EngineState.UNAVAILABLE &&
                        engineState != EngineState.LOADING,
                    onClick = onLoad,
                )
            }
            Spacer(Modifier.weight(1f))
            Quiet(LocalAiWords.DELETE, color = chrome.textMid, enabled = !busy, onClick = onDelete)
        }
    }
}

/** The conversation so far: a scrolling list item above the pinned composer. */
@Composable
private fun BenchmarkPlate(state: LocalAiState, onRun: () -> Unit, onClear: () -> Unit) {
    val chrome = LocalChrome.current
    val ready = state.engine == EngineState.READY && state.loadedModel != null
    Plate {
        Text(
            BenchmarkWords.HEADING,
            style = MaterialTheme.typography.bodyLarge,
            color = chrome.textHi,
        )
        Gap(4)
        Text(
            BenchmarkWords.INTRO,
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textMid,
        )
        Gap(8)
        Primary(
            BenchmarkWords.RUN,
            enabled = ready && !state.busy && !state.generating,
            busy = state.benchmarking,
            onClick = onRun,
        )
        if (state.benchmarking) {
            Gap(6)
            Text(
                BenchmarkWords.RUNNING,
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textMid,
            )
        } else if (!ready) {
            Gap(6)
            Text(
                BenchmarkWords.LOAD_FIRST,
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textMid,
            )
        }
        Gap(10)
        Text(
            BenchmarkWords.HISTORY,
            style = MaterialTheme.typography.labelMedium,
            color = chrome.textHi,
        )
        if (state.benchmarks.isEmpty()) {
            Text(
                BenchmarkWords.NONE_YET,
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textMid,
            )
        } else {
            state.benchmarks.forEach { result ->
                Gap(4)
                Text(
                    BenchmarkWords.summary(result),
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid,
                )
            }
            Gap(6)
            Quiet(BenchmarkWords.CLEAR, color = chrome.textMid, onClick = onClear)
        }
    }
}

@Composable
private fun ChatHistoryPlate(state: LocalAiState) {
    val chrome = LocalChrome.current
    Plate {
        Kicker(LocalAiWords.CHAT)
        Gap(6)
        if (state.lines.isEmpty() && state.streamingText.isEmpty() && !state.generating) {
            Text(
                LocalAiWords.CHAT_EMPTY,
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
            )
        }
        for (line in state.lines) {
            ChatLineView(line)
        }
        if (state.generating || state.streamingText.isNotEmpty()) {
            Text(
                if (state.streamingText.isEmpty()) LocalAiWords.THINKING else state.streamingText,
                style = MaterialTheme.typography.bodyMedium,
                color = chrome.textHi,
            )
        }
    }
}

/**
 * The pinned composer: the draft field, Send and Clear.
 *
 * It sits outside the scrolling list so the keyboard cannot take it away.
 * `maxLines = 3` rather than the list version's 4 because this box is pinned:
 * a four-line draft plus the button row would push the composer past the
 * space the keyboard leaves on a small phone.
 *
 * Clear discards the draft. The draft is `rememberSaveable` and survives
 * leaving the screen, which the 2026-11-13 field test found had no way out
 * except killing the app; it is placed beside Send so the row's height does
 * not change.
 */
@Composable
private fun ChatComposer(
    state: LocalAiState,
    draft: String,
    onDraftChange: (String) -> Unit,
    onSend: () -> Unit,
    onClear: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val chrome = LocalChrome.current
    Plate(modifier) {
        TextInput(
            value = draft,
            onValueChange = onDraftChange,
            placeholder = LocalAiWords.ASK_PLACEHOLDER,
            singleLine = false,
            maxLines = 3,
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Send),
            keyboardActions = KeyboardActions(onSend = { onSend() }),
        )
        Gap(6)
        Row(verticalAlignment = Alignment.CenterVertically) {
            Primary(
                LocalAiWords.SEND,
                enabled = state.engine == EngineState.READY && !state.busy && draft.isNotBlank(),
                onClick = onSend,
            )
            Spacer(Modifier.width(6.dp))
            Quiet(
                LocalAiWords.CLEAR,
                color = chrome.textMid,
                enabled = draft.isNotEmpty(),
                onClick = onClear,
            )
        }
        Gap(6)
        Text(
            LocalAiWords.CHAT_NOTE,
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textLo,
        )
    }
}

/** One message, and for the phone's replies the measured speed. */
@Composable
private fun ChatLineView(line: ChatLine) {
    val chrome = LocalChrome.current
    val fromPhone = line.from == ChatLine.From.PHONE
    Text(
        if (fromPhone) "On this phone" else "You",
        style = MaterialTheme.typography.labelSmall,
        color = if (fromPhone) chrome.textLo else chrome.textMid,
    )
    Text(
        line.text,
        style = MaterialTheme.typography.bodyMedium,
        color = chrome.textHi,
    )
    if (line.warning.isNotEmpty()) {
        Gap(6)
        Text(
            line.warning,
            style = MaterialTheme.typography.bodyMedium,
            color = chrome.textHi,
        )
        Gap(6)
    }
    if (fromPhone) {
        Text(
            LocalAiWords.speedLine(line.tokensPerSecond),
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textLo,
        )
        if (line.stoppedAtTimeLimit) {
            Text(
                LocalAiWords.HARD_CAP_SHORT,
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textLo,
            )
        }
    }
    Gap(6)
}

/** A notice line with a Dismiss, in the app's own plate shape. */
@Composable
private fun StatusLine(text: String, problem: Boolean, onDismiss: () -> Unit) {
    val chrome = LocalChrome.current
    Plate(tone = if (problem) chrome.warnInk.copy(alpha = 0.10f) else chrome.surface1) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                text,
                style = MaterialTheme.typography.bodySmall,
                color = if (problem) chrome.warnInk else chrome.textMid,
                modifier = Modifier.weight(1f),
            )
            Quiet("Dismiss", color = chrome.textMid, onClick = onDismiss)
        }
    }
}

/** The SAF document's display name and reported size, or null when it has no name. */
private fun queryPicked(resolver: ContentResolver, uri: Uri): Picked? {
    var name: String? = null
    var size: Long? = null
    runCatching {
        resolver.query(
            uri,
            arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE),
            null,
            null,
            null,
        )?.use { cursor ->
            if (cursor.moveToFirst()) {
                val nameIndex = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                if (nameIndex >= 0) name = cursor.getString(nameIndex)
                val sizeIndex = cursor.getColumnIndex(OpenableColumns.SIZE)
                if (sizeIndex >= 0 && !cursor.isNull(sizeIndex)) size = cursor.getLong(sizeIndex)
            }
        }
    }
    val fallback = uri.lastPathSegment?.substringAfterLast('/')
    val chosen = (name ?: fallback)?.trim()
    if (chosen.isNullOrEmpty()) return null
    return Picked(chosen, size)
}

private data class Picked(val name: String, val size: Long?)

/** Twice a second is enough for a five-minute rule and cheap for the battery. */
private const val TICK_MILLIS = 500L

/** When the Local AI list should jump to the newest chat words (pure, so it is unit-tested). */
object LocalAiScroll {
    /** Changes whenever there is something new to show at the bottom of the chat. */
    fun followKey(lineCount: Int, streamingLength: Int, generating: Boolean): Long =
        lineCount * 1_000_003L + streamingLength * 2L + if (generating) 1L else 0L

    /** Only once the chat exists, and only if it has any words or is working on some. */
    fun shouldFollow(chatVisible: Boolean, lineCount: Int, streamingText: String, generating: Boolean): Boolean =
        chatVisible && (lineCount > 0 || streamingText.isNotEmpty() || generating)
}
