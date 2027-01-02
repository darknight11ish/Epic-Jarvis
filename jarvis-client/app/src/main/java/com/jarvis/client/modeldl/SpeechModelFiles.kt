package com.jarvis.client.modeldl

import com.jarvis.client.localai.DeviceTiers
import com.jarvis.client.offline.speech.MoonshineSpeech
import java.io.File

/**
 * Atlas's own speech model for the phone (Moonshine Tiny), fetched on the
 * owner's tap instead of built into the app (the owner's pick of 2026-12-19:
 * "Phone downloads on tap"). The app stays small; the two model files come
 * from Useful Sensors' own Hugging Face repository the first time the owner
 * taps Download, and each is kept only if its size and SHA-256 fingerprint
 * are exactly the ones written here.
 *
 * The links name one fixed commit of that repository, not "main", so what
 * they point at cannot move. The sizes and fingerprints were read from the
 * repository's own file pages and their Git LFS pointer files on 2026-12-19,
 * and both agreed. A file that differs by even one byte is refused and
 * nothing is kept ([CheckedStream]).
 *
 * This is not a catalogue: it is one fixed pair of files, never fetched or
 * updated from anywhere. The token list ([MoonshineSpeech.TOKENS_FILE],
 * about 240 KB) and the licence still ship inside the app, so only the two
 * big files travel.
 *
 * Pure Kotlin, no Android types: `SpeechModelFilesTest` holds every value.
 */
object SpeechModelFiles {

    /** One model file. */
    data class Part(
        /** The file name it lands under, exactly as on the site. */
        val name: String,
        /** The direct https link to the file, at a fixed commit. */
        val link: String,
        /** The file's SHA-256, as the site lists it. */
        val sha256: String,
        /** The file's size in bytes, as the site lists it. */
        val bytes: Long,
    )

    /** The repository commit the links are pinned to (the commit that added these files). */
    const val COMMIT = "2501abfb39e0e1475dfbf4b0e8404cf6115013f0"

    /** Where on the site: the quantized Tiny model, the same pair the 2026-12-14 port was written for. */
    const val SITE_FOLDER = "https://huggingface.co/moonshine-ai/moonshine/resolve/$COMMIT/onnx/merged/tiny/quantized/"

    val ENCODER = Part(
        name = MoonshineSpeech.ENCODER_FILE,
        link = SITE_FOLDER + MoonshineSpeech.ENCODER_FILE,
        sha256 = "c6fc4b7bc5af75c0591fd157a1f3829b533d18e9769a888fd95a62e470dd4f4a",
        bytes = 7_937_661L,
    )

    val DECODER = Part(
        name = MoonshineSpeech.DECODER_FILE,
        link = SITE_FOLDER + MoonshineSpeech.DECODER_FILE,
        sha256 = "eed87831c3a6103534aae7d47a5d485025c659a1323901513961c39fe8a1a367",
        bytes = 20_243_286L,
    )

    /** Both files, the small one first. */
    val PARTS: List<Part> = listOf(ENCODER, DECODER)

    /** Both files together. */
    val TOTAL_BYTES: Long = PARTS.sumOf { it.bytes }

    /** The folder inside the app's own private files folder. Nothing else writes there. */
    fun folder(filesDir: File): File = File(filesDir, MoonshineSpeech.DIR)

    /**
     * The files not on this phone yet. A file counts as here only when it has
     * exactly the listed size: it is written under a temporary name and given
     * its real name only after its fingerprint matched, so a half file or a
     * refused one never has the real name.
     */
    fun missing(folder: File): List<Part> = PARTS.filter { File(folder, it.name).length() != it.bytes }

    /** Both files are on this phone. */
    fun allHere(folder: File): Boolean = missing(folder).isEmpty()

    /** The bytes still to download. */
    fun bytesToGet(missing: List<Part>): Long = missing.sumOf { it.bytes }

    /** Room to leave besides these two small files (28 MB together). */
    const val KEEP_FREE_BYTES: Long = 64L * 1024 * 1024

    /** Why there is no room for [needed] bytes when [freeBytes] are free, or null when there is. */
    fun spaceProblem(needed: Long, freeBytes: Long): String? =
        if (freeBytes < KEEP_FREE_BYTES || needed > freeBytes - KEEP_FREE_BYTES) {
            SpeechModelWords.notEnoughSpace(needed, freeBytes)
        } else {
            null
        }
}

/** Every sentence of the speech model's download. Plain words, held still by `SpeechModelFilesTest`. */
object SpeechModelWords {
    const val TITLE = "Atlas's speech model on this phone"

    fun notHere(): String =
        "Not on this phone yet. Tap Download to get it (${DeviceTiers.bytesText(SpeechModelFiles.TOTAL_BYTES)}) " +
            "from Useful Sensors' page on Hugging Face. Atlas checks each file's SHA-256 fingerprint " +
            "and keeps it only if it matches. The site sees only a request for the files: nothing " +
            "about you, your PC or your chats is sent."

    fun button(): String = "Download (${DeviceTiers.bytesText(SpeechModelFiles.TOTAL_BYTES)})"

    const val WIFI_NOTE =
        "Like the other downloads on this screen, it waits for Wi-Fi unless you turn off " +
            "\"Download only on Wi-Fi\"."

    fun here(): String =
        "On this phone (${DeviceTiers.bytesText(SpeechModelFiles.TOTAL_BYTES)}). Both files matched " +
            "their fingerprints when they were downloaded."

    const val REMOVE = "Remove from this phone"

    const val REMOVED =
        "Removed. With your PC off, the microphone will say the model is not on this phone until " +
            "you download it again."

    fun progress(copied: Long, total: Long): String =
        "Downloading: ${DeviceTiers.bytesText(copied)} of ${DeviceTiers.bytesText(total)} " +
            "(${if (total > 0) copied * 100 / total else 0}%)."

    const val DONE =
        "Downloaded. Both files matched their fingerprints, so Atlas can hear you on this phone " +
            "while your PC is off."

    const val MISMATCH =
        "A downloaded file's SHA-256 fingerprint did not match the one Atlas expects, so nothing " +
            "was kept. The file may be damaged or changed on the site. Try again later."

    const val WRONG_SIZE =
        "The site sent a file of a different size than Atlas expects, so nothing was kept. Try " +
            "again later."

    fun notEnoughSpace(needed: Long, freeBytes: Long): String =
        "There is not enough free space on this phone. The speech model needs about " +
            "${DeviceTiers.bytesText(needed)}, and this phone has about " +
            "${DeviceTiers.bytesText(freeBytes)} free."
}
