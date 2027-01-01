package com.jarvis.client.ui.parts

/**
 * The buttons that used to sit under the chat box (Dictate, Voice draft, Tidy up) and now live
 * in More, so the box shows only the microphone (the owner's ask of 2026-12-31). The [id]s are
 * the menu ids in `backend/jarvis_menus.py`, so "hide the Dictate button" and Settings, "Show or
 * hide menus", take one away. The words match the PC's own explanation (`jarvis_quick.py`).
 */
enum class ChatTool(val id: String, val title: String, val about: String) {
    DICTATE("entry.dictate", "Dictate", "Your words are typed into the box, not sent."),
    VOICE_DRAFT("entry.voice-draft", "Voice draft", "Record in pieces, play them back, then type it into the box."),
    TIDY("entry.tidy-up", "Tidy up", "Your PC fixes spelling and grammar in the box, with Undo.");

    companion object {
        const val SECTION = "Writing tools"

        /** The tools More offers now: the same gates the buttons had, and not hidden. */
        fun offered(
            voiceOffered: Boolean,
            busy: Boolean,
            canDictate: Boolean,
            canTidy: Boolean,
            shown: (ChatTool) -> Boolean,
        ): List<ChatTool> {
            if (!voiceOffered || busy) return emptyList()
            return entries.filter { shown(it) && if (it == TIDY) canTidy else canDictate }
        }
    }
}
