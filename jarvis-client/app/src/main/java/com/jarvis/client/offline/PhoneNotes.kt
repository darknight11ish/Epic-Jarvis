package com.jarvis.client.offline

import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json
import java.io.File
import java.io.IOException

/**
 * Notes the owner asked for while the PC could not be reached, kept on this
 * phone ([PhoneTools.Action.Note]).
 *
 * One private file in the app's own files folder (`phone_notes.json`): not on
 * shared storage, never sent, and in a backup only when the owner saves one. A note is not in
 * the PC's notes until something sends it there, and every sentence that
 * mentions these notes says so.
 *
 * At most [MAX_NOTES] are kept; when full, a new note is refused in words
 * rather than an old one being dropped without asking. The file is written to
 * a `.part` file and renamed, so a killed app never leaves half a list. A file
 * that is damaged anyway is set aside ([SetAside]), never written over.
 *
 * Pure JVM ([File] only): `PhoneNotesTest` runs it on a temporary folder.
 */
class PhoneNotes(private val file: File) {

    @Serializable
    data class Note(val text: String, val savedAtMillis: Long)

    @Synchronized
    fun all(): List<Note> = runCatching { read() }.getOrDefault(emptyList())

    /** Adds one note; returns how many are kept afterwards, or null when the list is full. */
    @Synchronized
    fun add(text: String, nowMillis: Long): Int? {
        val notes = read()
        if (notes.size >= MAX_NOTES) return null
        val next = notes + Note(text.take(MAX_CHARS), nowMillis)
        write(next)
        return next.size
    }

    /** Reads, changes and writes under one lock (a restore, which only ever adds). */
    @Synchronized
    fun update(change: (List<Note>) -> List<Note>) = write(change(read()).take(MAX_NOTES))

    /** Removes the notes whose [Note.savedAtMillis] and text match exactly; returns how many went. */
    @Synchronized
    fun remove(gone: Collection<Note>): Int {
        val notes = read()
        val keep = notes.filterNot { it in gone }
        if (keep.size != notes.size) write(keep)
        return notes.size - keep.size
    }

    /** Throws when the notes are there but cannot be read, so nothing is written over them. */
    private fun read(): List<Note> {
        if (!file.isFile) return emptyList()
        val text = file.readText()
        runCatching { JSON.decodeFromString(LIST, text) }.onSuccess { return it }
        if (!SetAside.move(file, text)) throw IOException("the notes file could not be set aside")
        return emptyList()
    }

    private fun write(notes: List<Note>) {
        file.parentFile?.mkdirs()
        val part = File(file.parentFile, file.name + ".part")
        part.writeText(JSON.encodeToString(LIST, notes))
        if (!part.renameTo(file)) {
            file.delete()
            part.renameTo(file)
        }
    }

    companion object {
        const val FILE_NAME = "phone_notes.json"
        const val MAX_NOTES = 200
        const val MAX_CHARS = 2_000

        const val FULL =
            "This phone already keeps 200 notes, so this one was not saved."

        private val JSON = Json { ignoreUnknownKeys = true }
        private val LIST = ListSerializer(Note.serializer())
    }
}
