package com.jarvis.client.story

import com.jarvis.client.net.JarvisJson
import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.longOrNull
import kotlinx.serialization.json.put

/** A recording still on this phone, not yet saved by the PC. */
data class WaitingRecording(
    val id: String,
    val person: String,
    val personName: String,
    val title: String,
    val seconds: Double,
    val bytes: Long,
    val at: Long,
    /** The recording ended badly: the app stopped first, or the recorder failed. */
    val unfinished: Boolean = false,
    /** The kind of file that plays up to the moment it was cut off ([StoryFiles.SAFE]). */
    val survives: Boolean = false,
    val sending: Boolean = false,
    val sentBytes: Long = 0,
) {
    /** What the list adds about a recording that ended badly; "" for a whole one. */
    val cutWords: String
        get() = when {
            !unfinished -> ""
            survives -> "It was cut off. What was recorded before that is kept."
            else -> "It was cut off, so it may not play."
        }
}

/**
 * The story recordings on this phone: the sound, and a small note beside it saying
 * whose it is. A family story cannot be told twice, so nothing here throws sound
 * away because something went wrong. No Android types, so a plain test can hold it.
 */
internal class StoryFiles(val folder: File) {

    /** How a recording ended, decided by [ending]. */
    enum class Ending { KEPT, KEPT_CUT, NOTHING }

    /** The sound of [id], whichever kind of file it is. */
    fun sound(id: String): File = KINDS.map { fresh(id, it) }.firstOrNull { it.exists() } ?: fresh(id, SAFE)

    /** Where a new recording of [kind] goes. */
    fun fresh(id: String, kind: String) = File(folder, "$id.$kind")

    private fun info(id: String) = File(folder, "$id.json")

    /** Almost no room left: a recording would be lost. Zero is "the phone did not say". */
    fun full(): Boolean = folder.usableSpace in 1 until NEEDED_BYTES

    /** What was written so far survives the phone losing power. Never creates the file. */
    fun settle(id: String) {
        runCatching { FileInputStream(sound(id)).use { it.fd.sync() } }
    }

    fun save(id: String, person: String, name: String, title: String, ms: Long, at: Long, finished: Boolean): Boolean =
        replace(
            info(id),
            buildJsonObject {
                put("person", person)
                put("name", name)
                put("title", title)
                put("seconds", ms / 1000.0)
                put("at", at)
                put("finished", finished)
            }.toString(),
        )

    /** Every recording on the phone but [running], newest first. */
    fun waiting(running: String): List<WaitingRecording> =
        folder.listFiles { f -> f.extension in KINDS }.orEmpty().mapNotNull { f ->
            val key = f.nameWithoutExtension
            if (key == running) return@mapNotNull null
            val o = runCatching { JarvisJson.parseToJsonElement(info(key).readText()) as? JsonObject }.getOrNull()
            fun str(k: String) = (o?.get(k) as? JsonPrimitive)?.contentOrNull.orEmpty()
            WaitingRecording(
                id = key,
                person = str("person"),
                personName = str("name"),
                title = str("title"),
                seconds = (o?.get("seconds") as? JsonPrimitive)?.doubleOrNull ?: 0.0,
                bytes = f.length(),
                at = (o?.get("at") as? JsonPrimitive)?.longOrNull ?: f.lastModified(),
                unfinished = str("finished") != "true",
                survives = f.extension == SAFE,
            )
        }.sortedByDescending { it.at }

    fun delete(id: String) {
        KINDS.forEach { fresh(id, it).delete() }
        info(id).delete()
    }

    companion object {
        /**
         * Sound that plays up to the last moment written (AAC in ADTS frames, each
         * with its own header). The older kind is an MP4 whose index is written only
         * when it is closed: cut off, or out of room, it cannot be played at all.
         */
        const val SAFE = "aac"
        const val OLD = "m4a"
        private val KINDS = listOf(SAFE, OLD)

        /** About ten minutes of sound. */
        const val NEEDED_BYTES = 5L * 1024 * 1024

        /** A recorder stopped this soon fails because it has nothing yet, as Android documents. */
        const val TOO_SHORT_MS = 3_000L

        const val FULL = "This phone is almost full, so a recording could not be kept. Free some space first."
        const val WAS_SHORT = "That was too short to keep."
        const val NOTHING_SAVED = "Nothing of that recording could be saved. Check this phone's free space."

        /** Said when a recording ended badly and is kept. [survives]: it plays up to the cut. */
        fun cut(survives: Boolean): String = "The recording ended with a fault. " +
            (if (survives) "What was saved before that is kept on this phone. " else "It is kept on this phone, but it may not play. ") +
            "Press Send now to send it to your PC."

        /** [stopped]: the recorder closed cleanly. Failing to is never a reason to delete real sound. */
        fun ending(stopped: Boolean, ms: Long, bytes: Long): Ending = when {
            stopped -> Ending.KEPT
            bytes <= 0 || ms < TOO_SHORT_MS -> Ending.NOTHING
            else -> Ending.KEPT_CUT
        }

        /**
         * Writes [text] to [file] as one step: on a full phone the old words stay,
         * where writing over them left an empty note and a recording nobody was shown.
         */
        fun replace(file: File, text: String): Boolean = runCatching {
            val part = File(file.parentFile, file.name + ".part")
            val whole = runCatching {
                FileOutputStream(part).use {
                    it.write(text.toByteArray())
                    it.fd.sync()
                }
            }.isSuccess
            val done = whole && part.renameTo(file)
            if (!done) part.delete()
            done
        }.getOrDefault(false)
    }
}

/**
 * Notices that a running recording is no longer being saved (a full phone, a
 * recorder that died). Android does not report it for this kind of file, and
 * the clock on the screen would simply run on.
 */
internal class SavingWatch {
    private var bytes = 0L

    /** How much of the recording was being saved, in recorded time. */
    var savedMs = 0L
        private set

    var stalled = false
        private set

    /** [ms]: recorded time, without the pauses. True once, when saving has stopped. */
    fun look(ms: Long, size: Long): Boolean {
        if (size > bytes) {
            bytes = size
            savedMs = ms
            stalled = false
            return false
        }
        if (stalled || ms - savedMs < LIMIT_MS) return false
        stalled = true
        return true
    }

    companion object {
        const val LIMIT_MS = 15_000L

        /** [survives]: the file plays up to where it was cut ([StoryFiles.SAFE]). */
        fun words(savedMs: Long, survives: Boolean): String {
            val s = savedMs / 1000
            val clock = if (s >= 3600) "%d:%02d:%02d".format(s / 3600, s / 60 % 60, s % 60) else "%d:%02d".format(s / 60, s % 60)
            val kept = when {
                s <= 0 -> "Nothing is saved so far."
                survives -> "Everything up to $clock is kept."
                else -> "What was saved stays on this phone."
            }
            return "Atlas can no longer save this recording. This phone may be full. " +
                "Stop it, free some space and start again. $kept"
        }
    }
}
