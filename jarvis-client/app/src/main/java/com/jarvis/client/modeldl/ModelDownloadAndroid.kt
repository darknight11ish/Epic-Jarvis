package com.jarvis.client.modeldl

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import com.jarvis.client.localai.DeviceTiersAndroid
import com.jarvis.client.localai.ModelStore
import com.jarvis.client.localai.ModelStoreAndroid
import com.jarvis.client.localai.SharedPrefsLocalAiFlags
import com.jarvis.client.offline.PhoneOffline
import com.jarvis.client.offline.PhoneOfflineAndroid
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import okhttp3.Call
import okhttp3.CookieJar
import okhttp3.Dns
import okhttp3.Interceptor
import okhttp3.OkHttpClient
import okhttp3.Request
import java.io.File
import com.jarvis.client.JarvisRuntime
import java.io.IOException
import java.io.InputStream
import java.net.InetAddress
import java.net.UnknownHostException
import java.util.concurrent.TimeUnit

/**
 * The network half of [ModelDownloadRules]: one plain request for one file,
 * on the owner's tap. This client is its own: it never carries the pairing
 * secret, the Atlas header or a cookie, it talks only https, and every hop
 * and every resolved address is checked to be on the public internet before
 * a byte is read. Nothing here runs by itself, in the background or on a
 * schedule; leaving the app does not stop a download the owner started.
 */
object ModelDownloadAndroid {

    sealed interface State {
        data object Idle : State
        data object Checking : State
        data class Checked(
            val link: String,
            val fingerprint: String?,
            val name: String,
            val bytes: Long?,
            val fits: Boolean,
            val words: String,
        ) : State
        data class Downloading(
            val name: String,
            val copied: Long,
            val total: Long?,
            val pace: DownloadPace? = null,
        ) : State
        data class Done(val name: String, val words: String) : State
        data class Failed(val words: String) : State
    }

    private val _state = MutableStateFlow<State>(State.Idle)
    val state: StateFlow<State> = _state.asStateFlow()

    /** The link the state above is about, so a screen shows it beside the button that started it. */
    private val _link = MutableStateFlow<String?>(null)
    val link: StateFlow<String?> = _link.asStateFlow()

    /** The name being checked or downloaded now, for the status answers. */
    @Volatile private var checkingName = ""

    /** This phone's model download, in the status answers' own shape. */
    fun now(): DownloadNow = when (val s = _state.value) {
        State.Checking -> DownloadNow.Checking(checkingName)
        is State.Downloading -> DownloadNow.Running(s.name, s.copied, s.total, s.pace)
        is State.Done -> DownloadNow.Ended(s.words)
        is State.Failed -> DownloadNow.Ended(s.words)
        else -> DownloadNow.Nothing
    }

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    @Volatile private var job: Job? = null
    @Volatile private var call: Call? = null
    @Volatile private var cancelled = false

    private const val AGENT = "Atlas-phone-model-download"

    /** Every hop must be https on a public host name; checked before the request goes out. */
    private val publicOnly = Interceptor { chain ->
        val url = chain.request().url
        if (!url.isHttps || !ModelDownloadRules.publicHostName(url.host)) {
            throw IOException(ModelDownloadWords.REDIRECT_REFUSED)
        }
        chain.proceed(chain.request())
    }

    /** Resolved addresses on this phone, the home network or a mesh network are dropped. */
    private val publicDns = object : Dns {
        override fun lookup(hostname: String): List<InetAddress> {
            val all = Dns.SYSTEM.lookup(hostname).filter { ModelDownloadRules.publicAddress(it) }
            if (all.isEmpty()) throw UnknownHostException(ModelDownloadWords.REDIRECT_REFUSED)
            return all
        }
    }

    private val client: OkHttpClient by lazy {
        OkHttpClient.Builder()
            .connectTimeout(15, TimeUnit.SECONDS)
            .readTimeout(60, TimeUnit.SECONDS)
            .followRedirects(true)
            .followSslRedirects(false)
            .retryOnConnectionFailure(false)
            .cookieJar(CookieJar.NO_COOKIES)
            .cache(null)
            .dns(publicDns)
            .addNetworkInterceptor(publicOnly)
            // The Offline switch (offline/PhoneOffline.kt): every hop, redirects included.
            // Before DNS and the connection, so a refused request never connects.
            .addInterceptor(PhoneOfflineAndroid.guard(PhoneOffline.Use.MODEL_DOWNLOAD))
            .addNetworkInterceptor(PhoneOfflineAndroid.guard(PhoneOffline.Use.MODEL_DOWNLOAD))
            .build()
    }

    fun settings(context: Context): ModelDownloadSettings = ModelDownloadSettings(SharedPrefsLocalAiFlags(context))

    /**
     * The owner's "Allow this once" for the link being checked and downloaded
     * now (offline/PhoneOffline.kt), or null. Taken when the check starts and
     * dropped when that job ends, so it never covers another download.
     */
    @Volatile private var pass: PhoneOffline.Pass? = null

    private fun Request.Builder.offlinePass(p: PhoneOffline.Pass?): Request.Builder =
        tag(PhoneOffline.Pass::class.java, p)

    /** Offline was turned on: a download running without the owner's "allow this once" stops. */
    fun stopIfNotAllowed() {
        val s = _state.value
        if ((s is State.Downloading || s == State.Checking) && pass == null) cancel()
    }

    /**
     * The download running now carries on after Offline is turned on, on the
     * same pass "allow this once" would give. Its pass ends with it.
     *
     * @return whether one is running.
     */
    fun keepRunning(): Boolean {
        val s = _state.value
        if (s !is State.Downloading && s != State.Checking) return false
        if (pass == null) pass = PhoneOffline.Pass(PhoneOffline.Use.MODEL_DOWNLOAD)
        return true
    }

    /** Back to the empty form, unless a download is running. */
    fun reset() {
        if (_state.value !is State.Downloading && _state.value != State.Checking) {
            _state.value = State.Idle
            _link.value = null
            pass = null
        }
    }

    /** Why nothing may download right now (no internet, or not on Wi-Fi while that rule is on), or null. */
    internal fun networkProblem(context: Context, pass: PhoneOffline.Pass? = null): String? {
        PhoneOfflineAndroid.remember(context)
        PhoneOfflineAndroid.problem(PhoneOffline.Use.MODEL_DOWNLOAD, pass)?.let { return it }
        val manager = context.getSystemService(ConnectivityManager::class.java) ?: return ModelDownloadWords.NO_NETWORK
        val caps = manager.activeNetwork?.let { manager.getNetworkCapabilities(it) }
            ?: return ModelDownloadWords.NO_NETWORK
        if (!caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)) return ModelDownloadWords.NO_NETWORK
        val wifi = caps.hasTransport(NetworkCapabilities.TRANSPORT_WIFI) ||
            caps.hasTransport(NetworkCapabilities.TRANSPORT_ETHERNET)
        if (settings(context).wifiOnly && !wifi) return ModelDownloadWords.NO_WIFI
        return null
    }

    /**
     * The owner's one tap on a recommended model: the same size and fit check
     * as a pasted link, with the suggestion's own fingerprint, and the
     * download starts straight after only when that check says it fits.
     * Nothing else is different: the same Wi-Fi rule, the same plain request.
     */
    fun getRecommended(context: Context, entry: RecommendedModels.Entry) {
        check(context, entry.link, entry.sha256, thenDownload = true)
    }

    /** The size and fit check: one HEAD request, nothing kept. */
    fun check(context: Context, link: String, fingerprintText: String, thenDownload: Boolean = false) {
        if (_state.value is State.Downloading || _state.value == State.Checking) return
        val app = context.applicationContext
        val clean = link.trim()
        _link.value = clean
        ModelDownloadRules.linkProblem(clean)?.let { _state.value = State.Failed(it); return }
        val fp = if (fingerprintText.isBlank()) null else {
            ModelDownloadRules.fingerprint(fingerprintText)
                ?: run { _state.value = State.Failed(ModelDownloadWords.SHA_BAD); return }
        }
        val name = ModelDownloadRules.fileName(clean) ?: run {
            _state.value = State.Failed(ModelDownloadWords.LINK_NOT_GGUF); return
        }
        PhoneOfflineAndroid.remember(app)
        pass = PhoneOfflineAndroid.takeNext(PhoneOffline.Use.MODEL_DOWNLOAD)
        networkProblem(app, pass)?.let { _state.value = State.Failed(it); pass = null; return }
        checkingName = name
        _state.value = State.Checking
        DownloadService.start(app)
        job = scope.launch {
            val tier = DeviceTiersAndroid.read(app)
            val store = ModelStoreAndroid.forApp(app)
            val result = runCatching {
                val request = Request.Builder().url(clean).head().header("User-Agent", AGENT).offlinePass(pass).build()
                client.newCall(request).execute().use { response ->
                    if (!response.isSuccessful) return@runCatching Result.failure<Long?>(IOException(ModelDownloadWords.siteRefused(response.code)))
                    Result.success(
                        response.header("Content-Length")?.toLongOrNull()
                            ?: response.priorResponse?.header("X-Linked-Size")?.toLongOrNull(),
                    )
                }
            }.getOrElse { Result.failure(it) }
            _state.value = result.fold(
                onSuccess = { bytes ->
                    if (store.list().any { it.name.equals(name, ignoreCase = true) }) {
                        State.Failed(ModelStore.ALREADY_HERE_WORDS.format(name))
                    } else {
                        when (val size = ModelDownloadRules.sizeCheck(bytes, tier.maxModelBytes, store.freeBytes())) {
                            is ModelDownloadRules.SizeCheck.Fits -> State.Checked(clean, fp, name, size.bytes, true, size.words)
                            is ModelDownloadRules.SizeCheck.Refused -> State.Failed(size.words)
                        }
                    }
                },
                onFailure = { State.Failed(plain(it)) },
            )
            if (thenDownload && _state.value is State.Checked) {
                download(app)
            } else if (_state.value !is State.Checked) {
                pass = null
            }
        }
    }

    /** The owner's Download tap, after a check that fitted. */
    fun download(context: Context) {
        val checked = _state.value as? State.Checked ?: return
        if (!checked.fits) return
        val app = context.applicationContext
        networkProblem(app, pass)?.let { _state.value = State.Failed(it); pass = null; return }
        cancelled = false
        _state.value = State.Downloading(checked.name, 0L, checked.bytes)
        DownloadService.start(app)
        val meter = DownloadMeter()
        job = scope.launch {
            val tier = DeviceTiersAndroid.read(app)
            val cap = ModelDownloadRules.byteCap(checked.bytes, tier.maxModelBytes)
            var stream: CheckedStream? = null
            _state.value = try {
                val request = Request.Builder().url(checked.link).get().header("User-Agent", AGENT)
                    // The bytes as they are, so "the rest from byte N" means the same N.
                    .header("Accept-Encoding", "identity")
                    .offlinePass(pass).build()
                val running = client.newCall(request)
                call = running
                running.execute().use { response ->
                    if (!response.isSuccessful) {
                        State.Failed(ModelDownloadWords.siteRefused(response.code))
                    } else {
                        val body = response.body ?: return@use State.Failed(ModelDownloadWords.failed())
                        val total = body.contentLength().takeIf { it > 0L } ?: checked.bytes
                        if (total != null && total > tier.maxModelBytes) {
                            State.Failed(ModelDownloadWords.tooBig(total, tier.maxModelBytes))
                        } else {
                            val bytes = resuming(request, response.header("ETag"), body.byteStream(), total)
                            val checkedStream = CheckedStream(bytes, cap, checked.fingerprint)
                            stream = checkedStream
                            val result = ModelStoreAndroid.forApp(app).import(checked.name, total, checkedStream) { copied, all ->
                                val at = System.nanoTime() / 1_000_000
                                _state.value = State.Downloading(checked.name, copied, all, meter.add(copied, all, at))
                            }
                            when (result) {
                                is ModelStore.ImportResult.Ok ->
                                    State.Done(result.model.name, ModelDownloadWords.done(result.model.name, checked.fingerprint != null))
                                is ModelStore.ImportResult.Refused -> State.Failed(refusal(checkedStream, result.reason, cap))
                            }
                        }
                    }
                }
            } catch (failure: Throwable) {
                State.Failed(stream?.let { refusal(it, plain(failure), cap) } ?: plain(failure))
            } finally {
                call = null
                pass = null
            }
        }
    }

    /** How [fetchPinned] ended. */
    internal sealed interface Pinned {
        data object Ok : Pinned
        data class Refused(val words: String, val mismatch: Boolean = false) : Pinned
    }

    /**
     * [first] as it is, or, when the owner leaves "resume downloads" on, a
     * stream that asks the site for the rest after a dropped connection.
     */
    private fun resuming(request: Request, tag: String?, first: InputStream, total: Long?): InputStream {
        val wanted = runCatching { JarvisRuntime.settings.downloadResume.value }.getOrDefault(true)
        if (!wanted) return first
        val strongTag = tag?.takeUnless { it.startsWith("W/") }
        return ResumingStream(
            first = first,
            total = total,
            reopen = { from ->
                // The pass as it is now: Offline may have come on since the first request.
                val again = request.newBuilder().header("Range", "bytes=$from-").offlinePass(pass)
                // The site sends the whole file instead if it has changed.
                strongTag?.let { again.header("If-Range", it) }
                val next = client.newCall(again.build())
                call = next
                if (cancelled) next.cancel()
                val response = next.execute()
                when {
                    response.code == 206 &&
                        ResumingStream.startsAt(response.header("Content-Range"), from) ->
                        response.body?.byteStream() ?: run { response.close(); null }
                    response.code >= 500 || response.code == 429 -> {
                        response.close()
                        throw IOException("the site is busy")
                    }
                    else -> {
                        response.close()
                        null
                    }
                }
            },
            mayRetry = { !cancelled },
            pause = { tries -> Thread.sleep(ResumingStream.waitMs(tries)) },
        )
    }

    /**
     * One fixed file whose size and SHA-256 are known before it starts (Atlas's
     * speech model, [SpeechModelFiles]), through this same client: https only,
     * public hosts only, nothing about the owner sent. It is written to
     * "<name>.part" and given [target]'s name only after every byte arrived and
     * the fingerprint matched; anything else deletes the half file. [register]
     * is handed the running request so the caller can cancel it, then null.
     * Blocking: call it off the main thread.
     */
    internal fun fetchPinned(
        link: String,
        sha256: String,
        bytes: Long,
        target: File,
        register: (Call?) -> Unit,
        onProgress: (Long) -> Unit,
        offlinePass: PhoneOffline.Pass? = null,
    ): Pinned {
        val part = File(target.parentFile, target.name + ".part")
        part.delete()
        var stream: CheckedStream? = null
        try {
            val request = Request.Builder().url(link).get().header("User-Agent", AGENT).offlinePass(offlinePass).build()
            val running = client.newCall(request)
            register(running)
            running.execute().use { response ->
                if (!response.isSuccessful) return Pinned.Refused(ModelDownloadWords.siteRefused(response.code))
                val body = response.body ?: return Pinned.Refused(ModelDownloadWords.failed())
                val told = body.contentLength()
                if (told > 0L && told != bytes) return Pinned.Refused(SpeechModelWords.WRONG_SIZE)
                val checked = CheckedStream(body.byteStream(), bytes, sha256)
                stream = checked
                part.outputStream().use { out ->
                    val buffer = ByteArray(64 * 1024)
                    var shown = 0L
                    while (true) {
                        val got = checked.read(buffer, 0, buffer.size)
                        if (got < 0) break
                        out.write(buffer, 0, got)
                        if (checked.count - shown >= 256 * 1024) {
                            shown = checked.count
                            onProgress(shown)
                        }
                    }
                    out.fd.sync()
                }
                onProgress(checked.count)
                if (checked.count != bytes) {
                    part.delete()
                    return Pinned.Refused(SpeechModelWords.WRONG_SIZE)
                }
                target.delete()
                if (!part.renameTo(target)) {
                    part.delete()
                    return Pinned.Refused(ModelDownloadWords.failed())
                }
                return Pinned.Ok
            }
        } catch (failure: Throwable) {
            part.delete()
            val checked = stream
            return when {
                checked?.mismatch == true -> Pinned.Refused(SpeechModelWords.MISMATCH, mismatch = true)
                checked?.overCap == true -> Pinned.Refused(SpeechModelWords.WRONG_SIZE)
                failure.message == ModelDownloadWords.REDIRECT_REFUSED -> Pinned.Refused(ModelDownloadWords.REDIRECT_REFUSED)
                failure is PhoneOffline.Refused -> Pinned.Refused(failure.message.orEmpty())
                failure is UnknownHostException -> Pinned.Refused(ModelDownloadWords.NO_NETWORK)
                else -> Pinned.Refused(ModelDownloadWords.failed())
            }
        } finally {
            register(null)
        }
    }

    /** Stops a running download; the half file is removed by the store. */
    fun cancel() {
        cancelled = true
        pass = null
        call?.cancel()
        job?.cancel()
        _state.value = State.Failed(ModelDownloadWords.CANCELLED)
    }

    private fun refusal(stream: CheckedStream, reason: String, capBytes: Long): String = when {
        cancelled -> ModelDownloadWords.CANCELLED
        stream.mismatch -> ModelDownloadWords.MISMATCH
        stream.overCap -> ModelDownloadWords.overCap(capBytes)
        reason == ModelStore.COPY_FAILED_WORDS -> ModelDownloadWords.failed()
        else -> reason
    }

    private fun plain(failure: Throwable): String = when {
        cancelled -> ModelDownloadWords.CANCELLED
        failure.message == ModelDownloadWords.REDIRECT_REFUSED -> ModelDownloadWords.REDIRECT_REFUSED
        failure.message?.startsWith("The site answered") == true -> failure.message!!
        failure is PhoneOffline.Refused -> failure.message.orEmpty()
        failure is UnknownHostException -> ModelDownloadWords.NO_NETWORK
        else -> ModelDownloadWords.failed()
    }
}
