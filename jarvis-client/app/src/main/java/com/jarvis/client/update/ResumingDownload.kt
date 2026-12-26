package com.jarvis.client.update

import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response

/**
 * The app file, fetched so that a dropped connection carries on where it
 * stopped (the owner's phone, 2026-12-21: twice lost at about 5% of the file).
 *
 * It changes only HOW THE BYTES ARRIVE. The same address, the same hosts, and
 * the same checks on the finished file (size, SHA-256, signing certificate) -
 * a wrongly joined file fails the SHA-256 and is deleted.
 *
 * The half-fetched file is kept, named after the checksum it is meant to have,
 * so a newer build can never be glued onto an older one's bytes. It asks for
 * the rest with an HTTP `Range` header; a server that answers with the whole
 * file instead (200) starts it again from nothing.
 *
 * Plain JVM, so `ResumingDownloadTest` drives it with no network.
 */
object ResumingDownload {

    sealed interface Out {
        data class Done(val file: File, val bytes: Long) : Out
        data class No(val why: String) : Out
    }

    /** Tries in a row that gain nothing before it gives up. */
    const val STUCK_TRIES = 4

    /** Tries in all, so a connection that drops every few bytes ends too. */
    const val MAX_TRIES = 40

    const val LOST =
        "The download did not finish: the connection to GitHub was lost. What arrived is kept, " +
            "so trying again carries on from there."

    private const val TOO_LARGE = "That build is larger than this app will download, so nothing was saved."

    fun partName(sha256: String): String = "download-${sha256.take(16)}.part"

    /**
     * True when a 206's `Content-Range` is exactly "the rest of this file, from
     * [have]". Anything else must not be appended.
     */
    fun continues(contentRange: String?, have: Long, total: Long): Boolean =
        contentRange?.trim() == "bytes $have-${total - 1}/$total"

    fun fetch(
        client: OkHttpClient,
        url: String,
        dir: File,
        name: String,
        sha256: String,
        expected: Long,
        max: Long,
        hostOk: (Response) -> Boolean,
        progress: (Long, Long) -> Unit,
        pause: (Long) -> Unit = { Thread.sleep(it) },
        // The owner's "Allow this once" while the phone is offline (offline/PhoneOffline.kt).
        offlinePass: com.jarvis.client.offline.PhoneOffline.Pass? = null,
    ): Out {
        if (expected > max) return Out.No(TOO_LARGE)
        val part = File(dir, partName(sha256))
        // Only this build's half-file is worth keeping.
        dir.listFiles()?.filter { it.name.endsWith(".part") && it.name != part.name }?.forEach { it.delete() }
        // Without a known size there is nothing to resume against.
        if (expected <= 0) part.delete()

        var stuck = 0
        var tries = 0
        while (stuck < STUCK_TRIES && tries < MAX_TRIES) {
            tries++
            if (expected > 0 && part.length() > expected) part.delete()
            val have = part.length()
            if (expected > 0 && have == expected) return place(part, File(dir, name), have)
            try {
                val request = Request.Builder().url(url).get()
                    .header("Accept", "application/vnd.android.package-archive")
                    // A compressed reply would make byte positions meaningless.
                    .header("Accept-Encoding", "identity")
                    .tag(com.jarvis.client.offline.PhoneOffline.Pass::class.java, offlinePass)
                if (have > 0) request.header("Range", "bytes=$have-")
                client.newCall(request.build()).execute().use { response ->
                    // A hop off GitHub's own hosts means stop before writing.
                    if (!hostOk(response)) {
                        return Out.No("The download was sent somewhere that is not GitHub, so it was stopped.")
                    }
                    val append = when {
                        response.code == 200 -> false
                        response.code == 206 && have > 0 &&
                            continues(response.header("Content-Range"), have, expected) -> true
                        // A range the server will not serve: start again.
                        response.code == 206 || response.code == 416 -> {
                            part.delete()
                            null
                        }
                        response.code >= 500 -> null
                        else -> return Out.No("GitHub answered HTTP ${response.code} for the app file.")
                    }
                    if (append != null) {
                        val body = response.body ?: return Out.No("GitHub sent nothing for the app file.")
                        var seen = if (append) have else 0L
                        val total = expected.takeIf { it > 0 } ?: body.contentLength()
                        FileOutputStream(part, append).use { out ->
                            body.byteStream().use { input ->
                                val buffer = ByteArray(64 * 1024)
                                while (true) {
                                    val n = input.read(buffer)
                                    if (n <= 0) break
                                    seen += n
                                    if (seen > max) {
                                        part.delete()
                                        return Out.No(TOO_LARGE)
                                    }
                                    out.write(buffer, 0, n)
                                    progress(seen, total)
                                }
                            }
                        }
                        if (expected <= 0) {
                            if (seen <= 0) return Out.No("GitHub sent an empty app file.")
                            return place(part, File(dir, name), seen)
                        }
                        if (seen == expected) return place(part, File(dir, name), seen)
                        if (seen > expected) {
                            part.delete()
                            return Out.No("The app file was bigger than it should be, so it was not kept.")
                        }
                    }
                }
            } catch (_: IOException) {
                // Lost part-way: what was written stays for the next try.
                if (expected <= 0) part.delete()
            } catch (_: IllegalStateException) {
                if (expected <= 0) part.delete()
            }
            stuck = if (part.length() > have) 0 else stuck + 1
            if (stuck < STUCK_TRIES) pause(1_000L * (stuck + 1))
        }
        return Out.No(LOST)
    }

    private fun place(part: File, file: File, bytes: Long): Out {
        file.delete()
        if (part.renameTo(file)) return Out.Done(file, bytes)
        part.delete()
        return Out.No("The download could not be put in place.")
    }
}
