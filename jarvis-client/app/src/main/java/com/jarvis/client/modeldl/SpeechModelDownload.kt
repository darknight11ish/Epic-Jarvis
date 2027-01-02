package com.jarvis.client.modeldl

import android.content.Context
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import okhttp3.Call

/**
 * Getting Atlas's speech model onto this phone, on the owner's tap only
 * (2026-12-19, "Phone downloads on tap"). The two files of [SpeechModelFiles]
 * come through [ModelDownloadAndroid.fetchPinned], the same client and rules
 * as every model download on the Local AI screen: https and public hosts only,
 * nothing about the owner sent, the same "Download only on Wi-Fi" switch, and
 * each file kept only if its size and SHA-256 are exactly the listed ones.
 *
 * Nothing here runs by itself, in the background or on a schedule. A file
 * already on the phone is not fetched again, so a download cut off half way
 * picks up at the second file.
 */
object SpeechModelDownload {

    sealed interface State {
        data object Idle : State
        data class Downloading(val copied: Long, val total: Long, val pace: DownloadPace? = null) : State
        data class Done(val words: String) : State
        data class Failed(val words: String) : State
    }

    private val _state = MutableStateFlow<State>(State.Idle)
    val state: StateFlow<State> = _state.asStateFlow()

    @Volatile private var meter = DownloadMeter()

    /** This download, in the status answers' own shape. */
    fun now(): DownloadNow = when (val s = _state.value) {
        is State.Downloading -> DownloadNow.Running("Atlas's speech model", s.copied, s.total, s.pace)
        is State.Done -> DownloadNow.Ended(s.words)
        is State.Failed -> DownloadNow.Ended(s.words)
        State.Idle -> DownloadNow.Nothing
    }

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    @Volatile private var job: Job? = null
    @Volatile private var call: Call? = null
    @Volatile private var cancelled = false

    /** The owner's "Allow this once" for this download (offline/PhoneOffline.kt), or null. */
    @Volatile private var pass: com.jarvis.client.offline.PhoneOffline.Pass? = null

    /** Offline was turned on: a download running without the owner's "allow this once" stops. */
    fun stopIfNotAllowed() {
        if (_state.value is State.Downloading && pass == null) cancel()
    }

    /** As [ModelDownloadAndroid.keepRunning], for the speech model's download. */
    fun keepRunning(): Boolean {
        if (_state.value !is State.Downloading) return false
        if (pass == null) {
            pass = com.jarvis.client.offline.PhoneOffline.Pass(com.jarvis.client.offline.PhoneOffline.Use.MODEL_DOWNLOAD)
        }
        return true
    }

    /** Both files are on this phone. */
    fun here(context: Context): Boolean =
        SpeechModelFiles.allHere(SpeechModelFiles.folder(context.applicationContext.filesDir))

    /** The owner's Download tap (or turning Atlas's speech model on while it is not here yet). */
    fun download(context: Context) {
        if (_state.value is State.Downloading) return
        val app = context.applicationContext
        val folder = SpeechModelFiles.folder(app.filesDir)
        val missing = SpeechModelFiles.missing(folder)
        if (missing.isEmpty()) {
            _state.value = State.Done(SpeechModelWords.here())
            return
        }
        val allowed = com.jarvis.client.offline.PhoneOfflineAndroid.takeNext(com.jarvis.client.offline.PhoneOffline.Use.MODEL_DOWNLOAD)
        ModelDownloadAndroid.networkProblem(app, allowed)?.let { _state.value = State.Failed(it); return }
        pass = allowed
        folder.mkdirs()
        val total = SpeechModelFiles.bytesToGet(missing)
        SpeechModelFiles.spaceProblem(total, folder.usableSpace)?.let { _state.value = State.Failed(it); pass = null; return }
        cancelled = false
        meter = DownloadMeter()
        _state.value = State.Downloading(0L, total)
        DownloadService.start(app)
        job = scope.launch {
            var before = 0L
            var result: State = State.Done(SpeechModelWords.DONE)
            for (part in missing) {
                val ended = ModelDownloadAndroid.fetchPinned(
                    link = part.link,
                    sha256 = part.sha256,
                    bytes = part.bytes,
                    target = java.io.File(folder, part.name),
                    register = { call = it },
                    onProgress = { copied -> showProgress(before + copied, total) },
                    // Read for each file: Offline may have come on since the tap.
                    offlinePass = pass,
                )
                if (ended is ModelDownloadAndroid.Pinned.Refused) {
                    result = State.Failed(if (cancelled) ModelDownloadWords.CANCELLED else ended.words)
                    break
                }
                before += part.bytes
            }
            if (cancelled) result = State.Failed(ModelDownloadWords.CANCELLED)
            pass = null
            _state.value = result
        }
    }

    private fun showProgress(copied: Long, total: Long) {
        if (!cancelled) _state.value = State.Downloading(copied, total, meter.add(copied, total, System.nanoTime() / 1_000_000))
    }

    /** Stops a running download; the half file is removed. */
    fun cancel() {
        cancelled = true
        call?.cancel()
        _state.value = State.Failed(ModelDownloadWords.CANCELLED)
    }

    /** Deletes both files, to free the space. Not while a download runs. */
    fun remove(context: Context) {
        if (_state.value is State.Downloading) return
        val folder = SpeechModelFiles.folder(context.applicationContext.filesDir)
        for (part in SpeechModelFiles.PARTS) {
            java.io.File(folder, part.name).delete()
            java.io.File(folder, part.name + ".part").delete()
        }
        _state.value = State.Done(SpeechModelWords.REMOVED)
    }
}
