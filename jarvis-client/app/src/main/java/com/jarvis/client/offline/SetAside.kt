package com.jarvis.client.offline

import java.io.File

/**
 * A file of the owner's that can no longer be read is moved aside, never
 * written over, so what is in it is not lost for good (the same rule as
 * [PhoneChats]). It keeps its name with `.unreadable` added, and an earlier one
 * set aside is never replaced.
 */
object SetAside {
    const val SUFFIX = ".unreadable"

    /**
     * Moves [file] aside if it still holds the [bad] text that could not be
     * read. True when nothing unreadable is left under its name, so writing
     * there is safe.
     */
    @Synchronized
    fun move(file: File, bad: String): Boolean {
        // Another reader may have moved it already, and a good one be here now.
        if (!file.isFile || file.readText() != bad) return true
        var to = File(file.parentFile, file.name + SUFFIX)
        var n = 2
        while (to.exists()) to = File(file.parentFile, "${file.name}$SUFFIX-${n++}")
        return file.renameTo(to)
    }
}
