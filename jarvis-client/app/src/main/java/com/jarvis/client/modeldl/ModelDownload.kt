package com.jarvis.client.modeldl

import com.jarvis.client.localai.DeviceTiers
import com.jarvis.client.localai.LocalAiFlagStore
import com.jarvis.client.localai.ModelStore
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import java.io.FilterInputStream
import java.io.IOException
import java.io.InputStream
import java.net.InetAddress
import java.net.URI
import java.security.MessageDigest
import java.util.Locale

/**
 * Downloading a model for the phone's own engine, from a link the owner
 * pastes (2026-12-14, step 4 of "phone does as much as it can": "in-app model
 * download from a source he picks, with a size and fit check"). This file is
 * the pure half: what link is accepted, whether the file can fit, the
 * fingerprint check, the switch and every sentence. [ModelDownloadAndroid]
 * does the network part and nothing else.
 *
 * The rules, each a refusal to guess:
 *  - Only an `https://` link to a file ending in `.gguf`, on a public host.
 *    No user name or password in the link, no address on this phone, the home
 *    network or the private mesh networks, and every redirect is held to the
 *    same rule before a byte is kept.
 *  - Nothing about the owner is sent: no pairing secret, no Atlas header, no
 *    cookie. The site sees a plain request for one file, and nothing else.
 *  - It starts only on the owner's tap, after the size and fit are shown, and
 *    by default only on Wi-Fi (a model is hundreds of megabytes).
 *  - A file bigger than this phone can run, or than its free space allows, is
 *    refused before it starts; a file that grows past what it said is cut off.
 *  - If the owner gives the file's SHA-256 fingerprint, a mismatch keeps
 *    nothing. Without one, the screen says the file was not checked.
 *  - The download lands through [ModelStore.import], so the same half-file,
 *    no-overwrite and name rules hold as for a file picked on the phone.
 */
object ModelDownloadRules {

    /** Why a pasted link is refused, or null when it is accepted. */
    fun linkProblem(raw: String): String? {
        val text = raw.trim()
        if (text.isEmpty()) return ModelDownloadWords.LINK_EMPTY
        val uri = runCatching { URI(text) }.getOrNull() ?: return ModelDownloadWords.LINK_BAD
        if (uri.scheme?.lowercase(Locale.ROOT) != "https") return ModelDownloadWords.LINK_NOT_HTTPS
        if (uri.rawUserInfo != null) return ModelDownloadWords.LINK_HAS_LOGIN
        val host = uri.host ?: return ModelDownloadWords.LINK_BAD
        if (!publicHostName(host)) return ModelDownloadWords.LINK_PRIVATE
        if (fileName(text) == null) return ModelDownloadWords.LINK_NOT_GGUF
        return null
    }

    /** The model's file name from the link's path, or null when it is not a `.gguf` file. */
    fun fileName(link: String): String? {
        val path = runCatching { URI(link.trim()).path }.getOrNull() ?: return null
        val last = path.substringAfterLast('/')
        return ModelStore.modelName(last)
    }

    /**
     * A host name that cannot be this phone, the home network or a private
     * mesh network, judged from its spelling alone. The resolved address is
     * checked again with [publicAddress] at connect time.
     */
    fun publicHostName(host: String): Boolean {
        val h = host.trim().trimEnd('.').lowercase(Locale.ROOT).removePrefix("[").removeSuffix("]")
        if (h.isEmpty() || !h.contains('.') && !h.contains(':')) return false
        if (h == "localhost" || h.endsWith(".localhost") || h.endsWith(".local") || h.endsWith(".internal") ||
            h.endsWith(".lan") || h.endsWith(".home.arpa") || h.endsWith(".ts.net") || h.endsWith(".nord")
        ) return false
        if (literal(h)) {
            val address = runCatching { InetAddress.getByName(h) }.getOrNull() ?: return false
            return publicAddress(address)
        }
        return true
    }

    /** A resolved address that is on the public internet (not loopback, home network, or the 100.64/10 mesh range). */
    fun publicAddress(address: InetAddress): Boolean {
        if (address.isLoopbackAddress || address.isLinkLocalAddress || address.isSiteLocalAddress ||
            address.isAnyLocalAddress || address.isMulticastAddress
        ) return false
        val b = address.address
        if (b.size == 4) {
            val first = b[0].toInt() and 0xff
            val second = b[1].toInt() and 0xff
            if (first == 100 && second in 64..127) return false // Tailscale and other carrier-grade NAT
            if (first == 0) return false
        } else if (b.size == 16) {
            val first = b[0].toInt() and 0xff
            if (first and 0xfe == 0xfc) return false // unique local fc00::/7
        }
        return true
    }

    private fun literal(h: String): Boolean =
        h.contains(':') || h.all { it.isDigit() || it == '.' }

    /** A SHA-256 fingerprint as 64 hex characters, lower-cased, or null when it is not one. */
    fun fingerprint(raw: String): String? {
        val t = raw.trim().lowercase(Locale.ROOT)
        return t.takeIf { it.length == 64 && it.all { c -> c in '0'..'9' || c in 'a'..'f' } }
    }

    /** What the size check found, before anything is downloaded. */
    sealed interface SizeCheck {
        val words: String

        data class Fits(val bytes: Long?, override val words: String) : SizeCheck
        data class Refused(override val words: String) : SizeCheck
    }

    /**
     * The size and fit check: [bytes] is the size the site reported (null
     * when it did not say), [maxModelBytes] the largest file this phone's
     * memory can plan for ([DeviceTiers.Tier.maxModelBytes]) and [freeBytes]
     * the free space.
     */
    fun sizeCheck(bytes: Long?, maxModelBytes: Long, freeBytes: Long): SizeCheck {
        val size = bytes?.takeIf { it > 0L }
        if (size == null) return SizeCheck.Fits(null, ModelDownloadWords.sizeUnknown(maxModelBytes))
        if (size > maxModelBytes) return SizeCheck.Refused(ModelDownloadWords.tooBig(size, maxModelBytes))
        if (freeBytes < ModelStore.MIN_FREE_BYTES || size > freeBytes - ModelStore.MIN_FREE_BYTES) {
            return SizeCheck.Refused(ModelStore.notEnoughWords(size, freeBytes))
        }
        return SizeCheck.Fits(size, ModelDownloadWords.fits(size, maxModelBytes, freeBytes))
    }

    /** Most bytes to read: the reported size, else the most this phone can run. Past it the copy is cut off. */
    fun byteCap(reported: Long?, maxModelBytes: Long): Long =
        reported?.takeIf { it > 0L }?.let { minOf(it, maxModelBytes) } ?: maxModelBytes
}

/**
 * Reads [input], counts bytes against [cap] and takes a SHA-256 as it goes.
 * Past [cap] it fails, so a file larger than it said cannot fill the phone.
 * At the end it fails when [expected] is given and does not match, so
 * [ModelStore.import] keeps nothing; [mismatch] says which of the two it was.
 */
class CheckedStream(
    input: InputStream,
    private val cap: Long,
    private val expected: String?,
) : FilterInputStream(input) {
    private val digest = MessageDigest.getInstance("SHA-256")
    var count = 0L
        private set
    var mismatch = false
        private set
    var overCap = false
        private set
    var hex: String? = null
        private set

    override fun read(): Int {
        val one = ByteArray(1)
        val got = read(one, 0, 1)
        return if (got < 0) -1 else one[0].toInt() and 0xff
    }

    override fun read(b: ByteArray, off: Int, len: Int): Int {
        val got = super.read(b, off, len)
        if (got < 0) {
            val done = hex ?: digest.digest().joinToString("") { String.format(Locale.ROOT, "%02x", it) }
            hex = done
            if (expected != null && done != expected) {
                mismatch = true
                throw IOException("fingerprint mismatch")
            }
            return got
        }
        count += got
        if (count > cap) {
            overCap = true
            throw IOException("larger than allowed")
        }
        digest.update(b, off, got)
        return got
    }
}

/** "Download only on Wi-Fi", in the Local AI preference file. */
class ModelDownloadSettings(private val store: LocalAiFlagStore) {
    var wifiOnly: Boolean
        get() = store.readBoolean(KEY_WIFI_ONLY, DEFAULT_WIFI_ONLY)
        set(value) {
            store.writeBoolean(KEY_WIFI_ONLY, value)
            writes.value = writes.value + 1
        }

    companion object {
        const val KEY_WIFI_ONLY = "model_download_wifi_only"

        /** On: a model is hundreds of megabytes, and mobile data costs money. */
        const val DEFAULT_WIFI_ONLY = true

        private val writes = MutableStateFlow(0L)
        val changes: StateFlow<Long> = writes.asStateFlow()
    }
}

/** Every sentence of the download. Plain words, held still by `ModelDownloadTest`. */
object ModelDownloadWords {
    const val TITLE = "Get a model from a link"
    const val HELP =
        "Paste a link to one .gguf or .litertlm model file (for example, on Hugging Face open the file's " +
            "page and copy the link of its download button). Atlas first checks the size and " +
            "whether it fits this phone, and downloads nothing until you tap Download. The " +
            "site sees only a request for that file: nothing about you, your PC or your chats " +
            "is sent."
    const val LINK_HINT = "Link to a .gguf or .litertlm file"
    const val SHA_HINT = "SHA-256 fingerprint (optional)"
    const val SHA_HELP =
        "If the site shows the file's SHA-256, paste it and Atlas keeps the file only if it matches."
    const val CHECK = "Check size"
    const val DOWNLOAD = "Download"
    const val CANCEL = "Cancel"
    const val WIFI_LABEL = "Download only on Wi-Fi"
    const val WIFI_DETAIL = "Off: it may use mobile data, which can cost money."

    const val LINK_EMPTY = "Paste a link to a .gguf or .litertlm model file first."
    const val LINK_BAD = "That doesn't look like a web link. Paste the whole link, starting with https://."
    const val LINK_NOT_HTTPS = "Only https:// links are used, so the file can't be swapped on the way."
    const val LINK_HAS_LOGIN = "That link has a user name or password in it. Atlas won't use it."
    const val LINK_PRIVATE =
        "That link points at this phone, your home network or your private mesh network. " +
            "Atlas only downloads models from public websites."
    const val LINK_NOT_GGUF = "That link is not to a .gguf or .litertlm file. Copy the link of the model file itself."
    const val SHA_BAD = "That fingerprint is not a SHA-256 (64 letters and numbers). Leave it empty or paste it again."
    const val NO_WIFI = "This phone is not on Wi-Fi, so nothing was downloaded. Turn off \"Download only on Wi-Fi\" to use mobile data."
    const val NO_NETWORK = "This phone has no internet connection right now, so nothing was downloaded."
    const val REDIRECT_REFUSED =
        "The site sent the download somewhere Atlas won't go (not https, or a private address), so nothing was kept."
    const val CANCELLED = "Download cancelled. Nothing was kept."
    const val BUSY = "A model is already downloading. Wait for it to finish, or cancel it."

    fun siteRefused(code: Int): String =
        "The site answered with an error ($code), so nothing was downloaded. Check that the link still works."

    fun failed(): String = "The download stopped before it finished. Nothing was kept. Try again."

    fun sizeUnknown(maxModelBytes: Long): String =
        "The site didn't say how big the file is. Atlas will stop if it grows past " +
            "${DeviceTiers.bytesText(maxModelBytes)}, the most this phone can run."

    fun tooBig(bytes: Long, maxModelBytes: Long): String =
        "That file is ${DeviceTiers.bytesText(bytes)}, and this phone can run a model of about " +
            "${DeviceTiers.bytesText(maxModelBytes)} at most. Nothing was downloaded. Pick a smaller " +
            "model, or one saved in a smaller format (for example Q4_K_M)."

    fun fits(bytes: Long, maxModelBytes: Long, freeBytes: Long): String =
        "The file is ${DeviceTiers.bytesText(bytes)}. It fits: this phone can run a model of about " +
            "${DeviceTiers.bytesText(maxModelBytes)}, and has ${DeviceTiers.bytesText(freeBytes)} free."

    /** [progress] with the speed and time left after it, once they are steady. */
    fun progressWithPace(copied: Long, total: Long?, pace: DownloadPace?): String =
        progress(copied, total) +
            pace?.words(System.nanoTime() / 1_000_000)?.let { " $it." }.orEmpty()

    fun progress(copied: Long, total: Long?): String =
        if (total != null && total > 0) {
            "Downloading: ${DeviceTiers.bytesText(copied)} of ${DeviceTiers.bytesText(total)} (${copied * 100 / total}%)."
        } else {
            "Downloading: ${DeviceTiers.bytesText(copied)} so far."
        }

    fun done(name: String, checked: Boolean): String =
        "Downloaded $name. " + if (checked) {
            "Its SHA-256 fingerprint matched."
        } else {
            "No fingerprint was given, so it was not checked against the site's."
        }

    const val MISMATCH =
        "The downloaded file's SHA-256 fingerprint did not match the one you gave, so nothing was kept. " +
            "The file may be damaged or not the one you meant."

    const val UNCHECKED =
        "No fingerprint given: the file will be kept without checking it is the one the site meant."

    fun overCap(capBytes: Long): String =
        "The file grew past ${DeviceTiers.bytesText(capBytes)}, more than the site said or this phone can run, " +
            "so Atlas stopped and kept nothing."
}
