package com.jarvis.client.service

/**
 * Every notification id and foreground-service id this app uses, in ONE place.
 *
 * Why: Android tells notifications apart by their number (plus an optional
 * tag). Two notifications with the same number replace each other, and
 * cancelling one removes the other. That already happened twice: the chatbot
 * line and the "Hey Atlas is off since the phone restarted" notice both used
 * 0x3200, and the wake-word service and the screen-watch service both used
 * 0x4A57 as their foreground-service notification. Keeping the numbers side by
 * side makes a clash visible, and `NotificationIdsTest` fails if two are equal.
 *
 * A new notification adds its number HERE (and to [ALL]), never in its own file.
 *
 * [APPROVAL_FIRST] and up is [ApprovalNotifier]'s own running range (one number
 * per waiting approval), so every other id must stay below it.
 */
object NotificationIds {
    // Live (foreground service, the offer, and "Live ended - Resume").
    const val LIVE = 0x4A4C
    const val LIVE_OFFER = 0x4A4D
    const val LIVE_RESUME = 0x4A4E

    // Foreground-service notifications of the other services.
    const val EVENT_LINK = 0x4A56
    const val WAKE_WORD = 0x4A57
    const val AVATAR_OVERLAY = 0x4A58
    const val SCREEN_WATCH = 0x4A59

    // Read aloud kept going while the app is not in front (2026-11-15, the
    // owner: "it should continue the read outloud" when he leaves the app).
    const val READ_ALOUD = 0x4A60

    // Atlas in Android Auto while it reads (CarMediaService, 2026-12-27).
    const val CAR_MEDIA = 0x4A62

    // Call recording (2026-11-04): the one ongoing notice while a call is
    // recorded - armed, then recording with the clock, then Stop.
    const val CALL_RECORD = 0x4A5A

    // The Story desk is recording (story/StoryRecorder.kt): one ongoing line with Stop.
    const val STORY_RECORD = 0x4A61

    /** That recording can no longer be saved. Its own number: the line above must stay up. */
    const val STORY_TROUBLE = 0x32F2

    // APPLE-WATCH-BRIDGE: the receiver's foreground-service notice.
    const val APPLE_WATCH = 0x4A5B

    // Hands-free (2026-11-04): the service's own ongoing line, the card waiting
    // to be answered, and the one line about a text message. Three numbers,
    // never one: cancelling the card's notification must not take the
    // service's own with it (a foreground service whose notification is
    // cancelled is killed by Android on some builds), and a "sent to Alex" line
    // must survive the card that prompted it. They start after call recording's
    // 0x4A5A, which landed first.
    const val HANDSFREE = 0x4A5D
    const val HANDSFREE_CARD = 0x4A5E
    const val HANDSFREE_SMS = 0x4A5F

    // Reminders and alarms (also given a tag per job, but kept distinct anyway).
    const val SCHEDULE = 0x3100

    // Notifiers.
    const val CHATBOT = 0x3200
    const val SUPPORT_CHAT = 0x3201
    const val HANDOFF = 0x3202
    const val WAKE_RESUME = 0x3203

    // "Call recording kept on this phone": a finished recording the PC has not
    // taken yet, kept on this phone until it can be sent.
    const val CALL_RECORD_WAITING = 0x3204

    /** "The conversation may be done", while a call is being recorded. */
    const val CALL_RECORD_QUIET = 0x32F1

    // A background job that ENDED (2026-11-16): one notice per job, on the
    // reminders channel, tagged `job:<id>:<state>` so a replayed event
    // replaces its own notice instead of posting a second one. Its own number
    // rather than Schedule's, because that range's posts are reconciled
    // against `/api/schedule` and a job is not in it.
    const val JOB_DONE = 0x3205

    // A quote from the owner's own list (2026-12-12, jarvis_quotes.py). One
    // notice that each new quote replaces, so a missed one never piles up.
    const val QUOTE = 0x3206
    // A place reminder going off (2026-12-12, PlaceAlerts): tagged
    // `place:<id>`, so each reminder has its own notice.
    const val PLACE_REMINDER = 0x3209

    // A call from an unknown number that Atlas silenced (2026-12-12,
    // AtlasCallScreener): one notice, replaced by the next silenced call.
    const val UNKNOWN_CALLER = 0x320A

    // A day counter's milestone (2026-12-12, jarvis_day_counters.py), tagged
    // `counter:<id>` so each counter keeps its own notice.
    const val COUNTER = 0x3207

    // "Update my phone" asked on the PC: the one notification whose tap starts
    // this phone's own updater (net/PhoneAppUpdate.kt).
    const val PHONE_UPDATE = 0x3208

    // "Atlas has a question for you" (2026-12-22, ChoiceNotifier): one notice.
    const val CHOICE = 0x320B

    // "Watch a video together" (2026-12-25, WatchSteps): the video to tap, or "it has ended".
    const val WATCH_VIDEO = 0x320C

    // Battery notes (service/BatteryWatch, 2026-12-26): Battery Saver came on,
    // and "check the battery settings".
    const val BATTERY_SAVER = 0x320D
    const val BATTERY_SETUP = 0x320E

    // The play queue (PlayQueuePhone): its running notice, and "tap to play".
    const val PLAY_QUEUE = 0x320F
    const val PLAY_QUEUE_TAP = 0x3210

    // This phone's own downloads (modeldl/DownloadService.kt): the progress
    // notice while one runs, and one line when it ends. 0x3211 is left for the
    // "open an app" notice.
    const val PHONE_DOWNLOAD = 0x3212
    const val PHONE_DOWNLOAD_ENDED = 0x3213
    // "Open my maps app" from the background (PhoneDefaultApps): the one to tap.
    const val OPEN_APP = 0x3211

    // Approvals: one summary line, then one number per waiting card from FIRST up.
    const val APPROVAL_SUMMARY = 0x4AFF
    const val APPROVAL_FIRST = 0x4B00

    /** Every id above by name, for the test that checks none is used twice. */
    val ALL: List<Pair<String, Int>> = listOf(
        "LIVE" to LIVE,
        "LIVE_OFFER" to LIVE_OFFER,
        "LIVE_RESUME" to LIVE_RESUME,
        "EVENT_LINK" to EVENT_LINK,
        "WAKE_WORD" to WAKE_WORD,
        "AVATAR_OVERLAY" to AVATAR_OVERLAY,
        "SCREEN_WATCH" to SCREEN_WATCH,
        "APPLE_WATCH" to APPLE_WATCH, // APPLE-WATCH-BRIDGE
        "PHONE_UPDATE" to PHONE_UPDATE,
        "READ_ALOUD" to READ_ALOUD,
        "CAR_MEDIA" to CAR_MEDIA,
        "CALL_RECORD" to CALL_RECORD,
        "STORY_RECORD" to STORY_RECORD,
        "STORY_TROUBLE" to STORY_TROUBLE,
        "HANDSFREE" to HANDSFREE,
        "HANDSFREE_CARD" to HANDSFREE_CARD,
        "HANDSFREE_SMS" to HANDSFREE_SMS,
        "SCHEDULE" to SCHEDULE,
        "CHATBOT" to CHATBOT,
        "SUPPORT_CHAT" to SUPPORT_CHAT,
        "HANDOFF" to HANDOFF,
        "WAKE_RESUME" to WAKE_RESUME,
        "CALL_RECORD_WAITING" to CALL_RECORD_WAITING,
        "CALL_RECORD_QUIET" to CALL_RECORD_QUIET,
        "JOB_DONE" to JOB_DONE,
        "QUOTE" to QUOTE,
        "CHOICE" to CHOICE,
        "WATCH_VIDEO" to WATCH_VIDEO,
        "BATTERY_SAVER" to BATTERY_SAVER,
        "BATTERY_SETUP" to BATTERY_SETUP,
        "PLAY_QUEUE" to PLAY_QUEUE,
        "PLAY_QUEUE_TAP" to PLAY_QUEUE_TAP,
        "PHONE_DOWNLOAD" to PHONE_DOWNLOAD,
        "PHONE_DOWNLOAD_ENDED" to PHONE_DOWNLOAD_ENDED,
        "OPEN_APP" to OPEN_APP,
        "COUNTER" to COUNTER,
        "PLACE_REMINDER" to PLACE_REMINDER,
        "UNKNOWN_CALLER" to UNKNOWN_CALLER,
        "APPROVAL_SUMMARY" to APPROVAL_SUMMARY,
        "APPROVAL_FIRST" to APPROVAL_FIRST,
    )
}
