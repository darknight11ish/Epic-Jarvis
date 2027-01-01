package com.jarvis.client.ui.screens

import com.jarvis.client.localai.LocalAiWords

/**
 * The words of the one "More" menu (the owner's ask of 2026-10-25).
 *
 * Pure Kotlin with no Compose and no Android, for the same reason
 * [com.jarvis.client.ui.FindWords] and [com.jarvis.client.ui.SettingsJump] are
 * pure: a JVM unit test can hold the words still, and the source-pin test can
 * name them once instead of retyping them. The controls' own words stay in
 * their own homes where one exists (`TemporaryChat.START`/`END`,
 * `ChatHistory.EARLIER_CHATS`, `Thinking.ONE_SHOT_LABEL`,
 * `FocusPresets`); this object only names the labels that were plain text in
 * the composer before the move.
 *
 * NOTHING in this file decides whether a row is drawn - `HomeMoreMenu` asks
 * the same state gates the controls carried when they sat around the box
 * (thinkOffered, the coach's route + switch, notificationsAttachable). So a
 * PC that never offered a control still cannot see it here. The Photos gate
 * is the one that moved: since 2026-11-01 it lives inside the Attach row's
 * own picker (`AttachFile.mimeTypes`), not on a row of its own.
 */
internal object MoreMenuWords {

    /** The button beside the composer and the face bar, and the dialog's title. */
    const val MORE = "More"

    /**
     * One line under the title, said in plain words because a menu that is
     * suddenly the only door to the chat's controls is worth opening with an
     * explanation: only the controls this PC really offers are listed.
     *
     * Since the owner's choice of 2026-10-30 the chat half is short on purpose:
     * five rows at most. The three chat modes (Think, Coach this, Incognito)
     * moved one tap further, behind [MODES]. Since 2026-11-10 the Home screen's
     * top strip is split: its informational cards are the section above these
     * rows, and its two safety cards stay on Home (drawn compact there), which
     * is why the sentence names the two halves it has.
     */
    const val SUBTITLE =
        "The Home cards that are not safety controls, the writing tools, then the chat's own " +
            "controls, the modes, and what you can send with a question. Only " +
            "what this PC offers is listed. The Local AI row is the phone's own " +
            "model, which needs no PC at all."

    /**
     * "New chat" - starts a fresh conversation, the same mechanism the idle
     * timer uses ([com.jarvis.client.net.ChatSession.newConversationSaid]).
     * The owner's question of 2026-10-27: "how do i open new ones?".
     */
    const val NEW_CHAT = "New chat"

    /** Under "New chat": what a new chat does to the one before it. */
    const val NEW_CHAT_DETAIL = "A fresh conversation. The last one stays in History."

    /**
     * "History" - past conversations, one tap away (the owner's ask of
     * 2026-11-10: the phone should be able to reach old chats easily). It opens
     * the SAME HistoryScreen the status line's own "History" link opens; the
     * status line's one-tap door is kept, so this is a second, more discoverable
     * way to the one surface, not a second list.
     */
    const val HISTORY = "History"

    /** Under "History": what the screen holds, and that it is the PC's own list. */
    const val HISTORY_DETAIL = "Every chat your PC kept."

    /**
     * "Local AI" (2026-11-13): the phone's own on-device model screen, in
     * `com.jarvis.client.localai`. The words come from [LocalAiWords.TITLE] so
     * the menu row and the screen's title can never drift apart.
     *
     * It is the one row here that does not touch the PC at all, which is why
     * its detail says so: the owner must never mistake this chat for the one
     * whose answers come from the desktop.
     */
    const val LOCAL_AI = LocalAiWords.TITLE

    /** Under "Local AI": which machine answers there. */
    const val LOCAL_AI_DETAIL = LocalAiWords.MORE_DETAIL

    /**
     * The one row that holds the chat's three modes now (the owner's choice of
     * 2026-10-30: "Tuck the rare ones behind one Filters button" was about
     * History; the same wish shortened this menu). It opens a small sub-sheet
     * with Think, Coach this and Incognito - each acting exactly as it did when
     * it was a row here.
     */
    const val MODES = "Modes"

    /** Under "Modes": the sub-sheet is the three one-question switches, nothing more. */
    const val MODES_SUBTITLE = "One question at a time. Each works exactly as it did in More."

    /** Under "Modes": what the three switches are, in a phrase that fits every PC. */
    const val MODES_DETAIL = "The chat's one-question switches"

    /** "Chat only" (2026-12-11): the chat and its box fill the screen. */
    const val CHAT_ONLY = "Chat only"

    /** Under "Chat only": what goes away, and what never does. */
    const val CHAT_ONLY_DETAIL =
        "Hides the face, tabs and cards. The status line, approvals and Stop stay."

    /** The way back, drawn above the chat while it is on. */
    const val CHAT_ONLY_EXIT = "Show everything again"

    /** The sub-sheet's way back to the short menu, beside Close. */
    const val MODES_BACK = "Back"

    /**
     * Under "Earlier chats" ([com.jarvis.client.net.ChatHistory.EARLIER_CHATS]),
     * which was already here but unlabelled: where that row really goes, so
     * the owner's other question of 2026-10-27 - "where can i find old jarvis
     * chats?" - is answered by the menu that holds it.
     *
     * NO LONGER DRAWN (2026-10-30): it opened History, and History is the list -
     * Home's status line now opens it in one tap, so the row said nothing the
     * screen did not. The words are kept here so the sentence the owner was
     * told has one home, not none.
     */
    const val EARLIER_DETAIL = "Every chat your PC kept, in History"

    /**
     * Under "Pinned messages" ([com.jarvis.client.data.ChatPins.TITLE]).
     *
     * NO LONGER DRAWN (2026-10-30): the list moved into History's header as one
     * compact "Pinned" action, the same screen one tap away.
     */
    const val PINNED_DETAIL = "Messages you pinned, newest first"

    /**
     * The line above the box while NOTHING has been said yet. It is the one
     * moment the owner is looking at an empty chat with no idea where the old
     * ones went - the question he asked on 2026-10-27 - so the answer is
     * written where he was already looking. Corrected 2026-10-30: Earlier chats
     * left the More menu, so this line no longer sends him there.
     */
    const val EMPTY_HINT =
        "Old chats are in History, one tap away. New chat is in More, or under a finished answer."

    /**
     * "Atlas Presets" (the owner's words) - opens the Brain's Hardware plate.
     *
     * NO LONGER DRAWN IN MORE (2026-10-30): Home already has a one-tap
     * "Presets →" door in ModelDoorsRow beside the Galaxy (2026-10-27), so this
     * row was the second way to the same plate and left the short menu.
     */
    const val PRESETS = "Atlas Presets"

    /** The line under the row: where the presets really are, so the next screen is not a surprise. */
    const val PRESETS_DETAIL = "In Brain, under Hardware"

    /**
     * "Attach a file" (2026-10-29; the ONE way to send a document, a recording
     * OR a photo since 2026-11-01, when the separate Photo row went; recordings
     * since 2026-11-18, the owner's ".m4a will not attach" report). A document
     * is one PDF, Word, Excel, PowerPoint, text, Markdown or CSV file, read on
     * the owner's PC within the question it is sent with; a RECORDING (WAV,
     * MP3, M4A, AAC, FLAC, OGG, OPUS or WMA) is transcribed on the same PC by
     * the same reader `my_files` uses, and the phone never transcribes
     * anything. A photo picked here goes down its own picture path, exactly as
     * the Photo row did. No new permission, no upload route and no switch.
     */
    const val FILE = "Attach a file"

    /** Under "Attach a file" while this phone's own model is the one that would look. */
    const val FILE_PHONE_DETAIL = "A photo only for now. This phone looks at it itself; nothing is sent."

    /**
     * Under "Attach a file": what really happens to it, so the row is not
     * mistaken for an upload that is kept somewhere. Every kind and every
     * cap is named - documents and recordings' 2.5 MB is `AttachFile.MAX_BYTES`,
     * and the photo's 1.5 MB is `ChatPicture.MAX_JPEG_BYTES`, which the phone
     * shrinks the photo to fit rather than a limit on what may be picked. The
     * chip above the box says the rest (the outside-text sentence).
     */
    const val FILE_DETAIL =
        "A document, a recording or a photo, up to 2.5 MB (a photo is shrunk to fit). " +
            "Read on your PC."

    /** The Notifications key while phone notifications are on and one was captured. */
    const val NOTIFICATIONS = "Notifications"

    /** "Quick note" - opens the note plate in the conversation. */
    const val QUICK_NOTE = "Quick note"
    const val HELP = "Help"
    const val HELP_DETAIL = "Answers, tutorials, and Find anything"

    const val PRIVACY = "Privacy"
    const val PRIVACY_DETAIL =
        "The main privacy controls: what may leave your PC, what Atlas remembers, and what it may do"

    /** The dialog's own close, the app's word for it everywhere. */
    const val CLOSE = "Close"
}
