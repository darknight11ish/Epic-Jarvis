package com.jarvis.client.platform

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import androidx.core.content.FileProvider
import com.jarvis.client.BuildConfig
import com.jarvis.client.data.ClientSettings
import com.jarvis.client.net.ReleaseNotes
import com.jarvis.client.net.UpdateCheck
import com.jarvis.client.update.ApkUpdater
import com.jarvis.client.update.ResumingDownload
import java.io.File
import java.io.IOException
import java.security.MessageDigest
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.withContext
import com.jarvis.client.offline.PhoneOffline
import com.jarvis.client.offline.PhoneOfflineAndroid
import com.jarvis.client.offline.PhoneOfflineWords
import okhttp3.OkHttpClient
import okhttp3.Request

/**
 * The one request to GitHub, for "a newer version is available". What it
 * decides, and why it is shaped this way, is in [UpdateCheck].
 *
 * Its own HTTP client, built from nothing - NOT one of [com.jarvis.client.net.JarvisApi]'s.
 * Those talk to the owner's PC; this talks to github.com, and must not
 * share a connection pool, a timeout tuned for the tailnet, or anything a
 * later change to JarvisApi might add to every request (the token rides
 * on each request there today, not on the client, but that is one refactor
 * away). No redirects: the check connects only to [UpdateCheck.URL], or to
 * [UpdateCheck.RENAMED_URL] when the first says the repository has moved. No cookies and no cache, which is OkHttp's
 * default when none is set.
 */
class UpdateChecker(
    private val settings: ClientSettings,
    /** The PC's offline mode: while on, the phone does not ask GitHub either. */
    private val offlineMode: suspend () -> Boolean = { false },
) {

    /**
     * The version this APK runs (`BuildConfig.VERSION_NAME`): stored beside
     * the cached line, so a line cached by a previous install can never
     * survive the install of a newer APK (see [UpdateCheck.cachedLineForBuild]).
     */
    private val ownVersion = BuildConfig.VERSION_NAME

    /**
     * The cached line this build may show, or null. A line cached against an
     * older install must not survive the install of the very build it
     * announced, and a line naming this build must not be shown as "newer".
     */
    private val cachedLine = UpdateCheck.cachedLineForBuild(
        settings.updateNewerLine,
        settings.updateNewerLineVersion,
        ownVersion,
        UpdateCheck.ownSha(BuildConfig.GIT_SHA),
    )

    private val _state = MutableStateFlow(
        UpdateCheck.State(
            newerLine = cachedLine,
            problem = settings.updateProblem,
            lastTryMs = settings.updateLastTryMs,
        ),
    )
    val state: StateFlow<UpdateCheck.State> = _state.asStateFlow()

    init {
        // Keep the stored file honest too: a cached line this build cannot
        // show is forgotten now, with the version it was cached on, not after
        // the next check. Nothing else stored there is touched.
        if (settings.updateNewerLine != null && cachedLine == null) {
            settings.setUpdateNewerLine(null, null)
        }
    }

    private val _download = MutableStateFlow<UpdateCheck.Download>(UpdateCheck.Download.Idle)

    /** The Download button's own state: idle, fetching, ready, or refused. */
    val download: StateFlow<UpdateCheck.Download> = _download.asStateFlow()

    private val _checking = MutableStateFlow(false)

    /** True while a question to GitHub is out, for the "Check now" button. */
    val checking: StateFlow<Boolean> = _checking.asStateFlow()

    /**
     * The owner's "Allow this once" while the phone's Offline switch is on
     * (offline/PhoneOffline.kt): taken by the "Check now" or Download press it
     * was given for, dropped when that job ends. Never taken by the automatic
     * check, which simply does not run while Offline is on.
     */
    @Volatile private var pass: PhoneOffline.Pass? = null

    private fun Request.Builder.offlinePass(): Request.Builder = tag(PhoneOffline.Pass::class.java, pass)

    private val busy = AtomicBoolean(false)
    private val downloading = AtomicBoolean(false)

    private val http: OkHttpClient by lazy {
        OkHttpClient.Builder()
            .connectTimeout(10, TimeUnit.SECONDS)
            .readTimeout(15, TimeUnit.SECONDS)
            .callTimeout(20, TimeUnit.SECONDS)
            .followRedirects(false)
            .followSslRedirects(false)
            .retryOnConnectionFailure(false)
            // The phone's Offline switch (offline/PhoneOffline.kt).
            // Before DNS and the connection, so a refused request never connects.
            .addInterceptor(PhoneOfflineAndroid.guard(PhoneOffline.Use.UPDATE))
            .addNetworkInterceptor(PhoneOfflineAndroid.guard(PhoneOffline.Use.UPDATE))
            .build()
    }

    /**
     * The APK download needs its own client: GitHub answers a release asset
     * with a redirect to `objects.githubusercontent.com`, and the check's
     * client deliberately follows nothing. Redirects ARE followed here - and
     * every hop is checked to be an https address on github.com or one of its
     * own asset hosts before a byte of it is written.
     */
    private val files: OkHttpClient by lazy {
        OkHttpClient.Builder()
            .connectTimeout(15, TimeUnit.SECONDS)
            .readTimeout(60, TimeUnit.SECONDS)
            .callTimeout(15, TimeUnit.MINUTES)
            .followRedirects(true)
            .followSslRedirects(true)
            .retryOnConnectionFailure(true)
            // The phone's Offline switch: every hop, GitHub's redirect included.
            // Before DNS and the connection, so a refused request never connects.
            .addInterceptor(PhoneOfflineAndroid.guard(PhoneOffline.Use.UPDATE))
            .addNetworkInterceptor(PhoneOfflineAndroid.guard(PhoneOffline.Use.UPDATE))
            .build()
    }

    /** "Check for new versions" was turned off: forget what was shown. */
    fun cleared() {
        _state.value = UpdateCheck.State(lastTryMs = settings.updateLastTryMs)
        forgetDownload()
    }

    /** Removes the downloaded copy, if there is one, and forgets it. */
    fun forgetDownload() {
        (_download.value as? UpdateCheck.Download.Ready)?.file?.delete()
        _download.value = UpdateCheck.Download.Idle
    }

    /**
     * Asks GitHub if the setting is on and a check is due ([UpdateCheck.due]).
     * Never throws; a failure becomes a line on Checks and nothing else.
     */
    suspend fun checkIfDue(onStart: Boolean) {
        if (!settings.updateChecks.value) return
        if (!UpdateCheck.due(System.currentTimeMillis(), settings.updateLastTryMs, onStart)) return
        ask()
    }

    /**
     * The "Check now" button: asks at once, however recently the last check
     * ran. Still nothing while "Check for new versions" is off.
     */
    suspend fun checkNow() {
        if (!settings.updateChecks.value) return
        // Inside a Download press the press's own yes already holds.
        val own = pass == null
        if (own) pass = PhoneOfflineAndroid.takeNext(PhoneOffline.Use.UPDATE)
        try {
            ask()
        } finally {
            if (own) pass = null
        }
    }

    private suspend fun ask() {
        if (!busy.compareAndSet(false, true)) return
        _checking.value = true
        try {
            if (offlineMode()) {
                _state.value = _state.value.copy(problem = "Offline mode is on, so Atlas did not check.")
                return
            }
            if (PhoneOfflineAndroid.problem(PhoneOffline.Use.UPDATE, pass) != null) {
                _state.value = _state.value.copy(problem = PhoneOfflineWords.CHECK_SKIPPED)
                return
            }
            // Recorded before asking, so a request that hangs or crashes is
            // not repeated at once.
            val now = System.currentTimeMillis()
            settings.updateLastTryMs = now
            val fetched = withContext(Dispatchers.IO) { fetch() }
            // Turned off while the request was out: say nothing.
            if (!settings.updateChecks.value) return
            var next = UpdateCheck.next(
                _state.value,
                fetched,
                UpdateCheck.ownSha(BuildConfig.GIT_SHA),
                BuildConfig.GIT_COMMIT_TIME,
                now,
            )
            next.published?.let { p ->
                val notes = withContext(Dispatchers.IO) { fetchNotes() }
                val since = ReleaseNotes.since(notes, BuildConfig.GIT_COMMIT_TIME)
                next = next.copy(published = p.copy(since = since ?: p.since))
            }
            if (!settings.updateChecks.value) return
            // The line and the version that cached it are stored in ONE
            // commit, so a crash between two writes cannot leave a line that
            // looks newer than it is.
            settings.setUpdateNewerLine(next.newerLine, next.newerLine?.let { ownVersion })
            settings.updateProblem = next.problem
            _state.value = next
        } finally {
            _checking.value = false
            busy.set(false)
        }
    }

    /** The check, asked again at the repository's new name if it has been renamed. */
    private fun fetch(): UpdateCheck.Fetched {
        val first = fetchFrom(UpdateCheck.URL)
        val moved = first is UpdateCheck.Fetched.Http && UpdateCheck.hasMoved(first.code)
        return if (moved) fetchFrom(UpdateCheck.RENAMED_URL) else first
    }

    private fun fetchFrom(url: String): UpdateCheck.Fetched {
        val request = Request.Builder()
            .url(url)
            .get()
            // GitHub's documented media type. No token, no header that says
            // which phone or which owner is asking.
            .header("Accept", "application/vnd.github+json")
            .offlinePass()
            .build()
        return try {
            http.newCall(request).execute().use { response ->
                if (response.code != 200) return UpdateCheck.Fetched.Http(response.code)
                val source = response.body?.source() ?: return UpdateCheck.Fetched.Http(response.code)
                // request(n) is true when at least n bytes arrived: one past
                // the cap means this is not a release answer.
                if (source.request(UpdateCheck.MAX_BYTES + 1L)) return UpdateCheck.Fetched.TooBig
                UpdateCheck.Fetched.Body(source.buffer.readUtf8())
            }
        } catch (e: IOException) {
            UpdateCheck.Fetched.NoNetwork
        } catch (e: IllegalStateException) {
            UpdateCheck.Fetched.NoNetwork
        }
    }

    /** `client-changes.json`, or null: a missing list is never a failed check. */
    private fun fetchNotes(): String? {
        val request = Request.Builder().url(ReleaseNotes.URL).get()
            .header("Accept", "application/json")
            .offlinePass()
            .build()
        return try {
            files.newCall(request).execute().use { response ->
                if (response.code != 200 || !UpdateCheck.isGithubHost(response.request.url.host)) return null
                val source = response.body?.source() ?: return null
                if (source.request(ReleaseNotes.MAX_BYTES + 1L)) return null
                source.buffer.readUtf8()
            }
        } catch (_: IOException) {
            null
        } catch (_: IllegalStateException) {
            null
        }
    }

    // ------------------------------------------------ the Download button ----
    // The owner's request of 2026-10-11. Nothing here runs until he presses
    // Download, and nothing is offered to Android's installer until the file's
    // signing certificate has been read out of it and matched against the
    // digest pinned in the app (`UpdateCheck.SIGNER_SHA256`).

    /**
     * Fetches the published APK, checks it against the sha256/size manifest CI
     * publishes beside it, then checks its signing certificate - and only if
     * BOTH match puts it in [download] as `Ready`. Never throws: every ending
     * is a value the screen can show.
     *
     * The manifest half is `update/ApkUpdater.kt`, adapted from Mobile-Harness
     * (MIT). It runs BEFORE the APK is fetched, so a build whose checksum file
     * is missing or unreadable is not downloaded at all - "could not check" is
     * never reported as "up to date". A file that fails either gate is deleted
     * here, where the bytes are, and never reaches Android's installer.
     *
     * [context] is only used for the app's own private cache directory, which
     * is the file's ONLY home: no shared storage, no external path, so nothing
     * else on the phone can swap the bytes between the check and the install.
     */
    suspend fun download(context: Context) {
        if (!downloading.compareAndSet(false, true)) return
        pass = PhoneOfflineAndroid.takeNext(PhoneOffline.Use.UPDATE)
        try {
            PhoneOfflineAndroid.problem(PhoneOffline.Use.UPDATE, pass)?.let {
                _download.value = UpdateCheck.Download.Refused(it)
                return
            }
            _download.value = UpdateCheck.Download.Fetching(0, 0)
            // After a restart the "newer build" line is remembered but the
            // file's address is not (see UpdateCheck.State): ask GitHub again
            // first, or the press would do nothing until the next check.
            if (_state.value.published?.downloadUrl == null) checkNow()
            val p = _state.value.published
            val url = p?.downloadUrl
            if (url == null || !UpdateCheck.isReleaseDownload(url)) {
                // No address, or one that is not this repository's own
                // release. Said out loud unless there is nothing newer.
                _download.value = UpdateCheck.withoutFile(_state.value)
                return
            }
            _download.value = UpdateCheck.Download.Fetching(0, p.downloadBytes)
            // 1. The published checksum. Nothing is downloaded without it.
            val manifest = when (val read = withContext(Dispatchers.IO) { fetchManifest() }) {
                is ApkUpdater.Read.Unreadable -> {
                    _download.value = UpdateCheck.Download.Refused(read.why)
                    return
                }
                is ApkUpdater.Read.Found -> read.manifest
            }
            if (!ApkUpdater.isNewer(manifest, BuildConfig.VERSION_CODE.toLong())) {
                // The release moved between the check and the tap, or this
                // phone is already on the published build. Either way there is
                // nothing to download, and saying "up to date" here would be a
                // different claim from the one that was checked.
                _download.value = UpdateCheck.Download.Refused(ApkUpdater.NOT_NEWER)
                return
            }
            // 2. The APK itself, from the address in the manifest just read.
            // Each build REPLACES the release's file under a new name, so the
            // address remembered from the last check answers HTTP 404 once a
            // newer build is published (the owner's phone, 2026-12-04).
            // `ApkUpdater.read` already holds it to this repository's own
            // release, and the checksum and signing gates below are unchanged.
            val apkUrl = manifest.apkUrl
            val saved = withContext(Dispatchers.IO) { fetchApk(context, apkUrl, manifest.sizeBytes, manifest.sha256) }
            when (saved) {
                is Saved.No -> _download.value = UpdateCheck.Download.Refused(saved.why)
                is Saved.Yes -> {
                    // 3. Size and SHA-256 against the manifest. A mismatch is
                    // deleted here and refused with the reason; a file the
                    // verifier cannot read at all (a vanished file, an I/O
                    // fault) is also a refusal, never a stuck download.
                    val verdict = withContext(Dispatchers.IO) {
                        runCatching { ApkUpdater.verify(saved.file, manifest, apkUrl) }
                            .getOrElse { ApkUpdater.Verdict.Refused(ApkUpdater.UNREADABLE) }
                    }
                    when (verdict) {
                        is ApkUpdater.Verdict.Refused -> {
                            saved.file.delete()
                            _download.value = UpdateCheck.Download.Refused(verdict.why)
                            return
                        }
                        is ApkUpdater.Verdict.Matches -> Unit
                    }
                    // 4. The signing certificate, as before. Both gates must
                    // pass before Ready exists.
                    val cert = withContext(Dispatchers.IO) { certificateSha256(context, saved.file) }
                    _download.value = UpdateCheck.afterFetch(saved.bytes, cert) { _ ->
                        UpdateCheck.Download.Ready(saved.file)
                    }
                    if (_download.value is UpdateCheck.Download.Refused) saved.file.delete()
                }
            }
        } finally {
            pass = null
            downloading.set(false)
        }
    }

    /**
     * Fetches `client-latest.json` from the same release. Follows GitHub's
     * asset redirect (the same client the APK download uses), refuses a hop
     * off GitHub's own hosts, and caps the body.
     */
    private fun fetchManifest(): ApkUpdater.Read {
        if (!ApkUpdater.isManifestUrl(ApkUpdater.MANIFEST_URL)) return ApkUpdater.Read.Unreadable(ApkUpdater.NO_MANIFEST)
        val request = Request.Builder().url(ApkUpdater.MANIFEST_URL).get()
            .header("Accept", "application/json")
            .offlinePass()
            .build()
        return try {
            files.newCall(request).execute().use { response ->
                if (!UpdateCheck.isGithubHost(response.request.url.host)) {
                    return ApkUpdater.Read.Unreadable(ApkUpdater.NO_MANIFEST)
                }
                if (response.code != 200) {
                    return ApkUpdater.httpProblem(response.code)
                }
                val body = response.body ?: return ApkUpdater.Read.Unreadable(ApkUpdater.NO_MANIFEST)
                // request(n) is true when at least n bytes arrived: one past
                // the cap means this is not a manifest.
                val source = body.source()
                if (source.request(ApkUpdater.MAX_MANIFEST_BYTES + 1L)) {
                    return ApkUpdater.Read.Unreadable(ApkUpdater.NO_MANIFEST)
                }
                ApkUpdater.read(source.buffer.readUtf8())
            }
        } catch (_: java.io.IOException) {
            ApkUpdater.Read.Unreadable(ApkUpdater.NO_MANIFEST)
        } catch (_: IllegalStateException) {
            ApkUpdater.Read.Unreadable(ApkUpdater.NO_MANIFEST)
        }
    }

    /** One fetch ended: the bytes are on disk, or they are not. */
    private sealed interface Saved {
        data class Yes(val file: File, val bytes: Long) : Saved
        data class No(val why: String) : Saved
    }

    /**
     * The file itself, carrying on after a dropped connection
     * ([ResumingDownload]). The finished file is checked by the caller exactly
     * as before: size, SHA-256, signing certificate.
     */
    private fun fetchApk(context: Context, url: String, expected: Long, sha256: String): Saved {
        val dir = File(context.cacheDir, UPDATE_DIR)
        if (!dir.exists() && !dir.mkdirs()) {
            return Saved.No("There was nowhere on this phone to put the download.")
        }
        val got = ResumingDownload.fetch(
            client = files,
            url = url,
            dir = dir,
            name = APK_NAME,
            sha256 = sha256,
            expected = expected,
            max = UpdateCheck.MAX_APK_BYTES,
            // A hop off GitHub's own hosts means stop before writing.
            hostOk = { response -> UpdateCheck.isGithubHost(response.request.url.host) },
            progress = { seen, total -> _download.value = UpdateCheck.Download.Fetching(seen, total) },
            offlinePass = pass,
        )
        return when (got) {
            is ResumingDownload.Out.Done -> Saved.Yes(got.file, got.bytes)
            is ResumingDownload.Out.No -> Saved.No(got.why)
        }
    }

    /**
     * The SHA-256 of the certificate [file] is signed with, as Android reads
     * it, or null when it is not an APK, carries no signature, or cannot be
     * read at all. A null is treated as a refusal by [UpdateCheck.afterFetch].
     */
    private fun certificateSha256(context: Context, file: File): String? {
        val flags = PackageManager.GET_SIGNING_CERTIFICATES
        val info = context.packageManager.getPackageArchiveInfo(file.absolutePath, flags) ?: return null
        val signing = info.signingInfo ?: return null
        val cert = (if (signing.hasMultipleSigners()) signing.apkContentsSigners else signing.signingCertificateHistory)
            ?.firstOrNull() ?: return null
        val digest = MessageDigest.getInstance("SHA-256").digest(cert.toByteArray())
        return digest.joinToString("") { "%02x".format(it) }
    }

    /**
     * Hands a VERIFIED file to Android's own installer. Refuses outright
     * unless [download] is `Ready` - the only state a matching certificate
     * produces - so an unverified file can never reach this.
     *
     * Android asks the owner once to allow installs from Jarvis; that is
     * Android's own screen, not a failure of this app.
     */
    fun install(context: Context): Boolean {
        val ready = _download.value as? UpdateCheck.Download.Ready ?: return false
        if (!ready.file.exists()) {
            _download.value = UpdateCheck.Download.Refused("The downloaded file is gone. Download it again.")
            return false
        }
        return try {
            val uri = FileProvider.getUriForFile(
                context,
                "${context.packageName}.updates",
                ready.file,
            )
            val intent = Intent(Intent.ACTION_VIEW)
                .setDataAndType(uri, APK_MIME)
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
            context.startActivity(intent)
            true
        } catch (e: ActivityNotFoundException) {
            _download.value = UpdateCheck.Download.Refused(
                "This phone has no installer that will take the file. Open the release page and install it by hand.",
            )
            false
        } catch (e: IllegalArgumentException) {
            _download.value = UpdateCheck.Download.Refused(
                "The downloaded file could not be handed to the installer. Open the release page instead.",
            )
            false
        }
    }

    companion object {
        private const val APK_NAME = "jarvis-client.apk"

        /**
         * Deletes the downloaded update once that version (or a newer one) is
         * installed (2026-12-26: it used to stay in the cache until the next
         * download). A newer download waiting to be installed is kept, and so
         * is a half-fetched one, which Android cannot read as an app yet.
         */
        fun sweepInstalledDownload(context: Context) {
            val apk = File(File(context.cacheDir, UPDATE_DIR), APK_NAME)
            if (!apk.isFile) return
            val packages = context.packageManager
            val inside = packages.getPackageArchiveInfo(apk.absolutePath, 0) ?: return
            if (inside.packageName != context.packageName) return
            val installed = packages.getPackageInfo(context.packageName, 0)
            if (inside.longVersionCode <= installed.longVersionCode) apk.delete()
        }

        const val UPDATE_DIR = "updates"
        const val APK_MIME = "application/vnd.android.package-archive"
    }
}
