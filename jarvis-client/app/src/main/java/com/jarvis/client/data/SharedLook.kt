package com.jarvis.client.data

/**
 * One choice both apps share (the face, the state colours, the Galaxy's look),
 * as this phone holds it (2026-12-30). The PC's copy wins over an old one here;
 * a change made on this phone and not yet sent is kept only while the PC still
 * has what this phone last saw there. Pure, so `SharedLookTest` runs it.
 */
internal object SharedLook {

    /** [unsent]: changed on this phone since. [seen]: what the PC was last known to hold. */
    data class Part(val value: String, val unsent: Boolean, val seen: String?)

    /** After reading [pc] from the PC. */
    fun read(here: Part, pc: String): Part =
        if (here.unsent && pc == here.seen) here else Part(pc, unsent = false, seen = pc)

    /** After the PC accepted [sent]. A change made while it was on the way stays unsent. */
    fun sent(here: Part, sent: String): Part = Part(here.value, unsent = here.value != sent, seen = sent)
}
