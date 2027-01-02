package com.jarvis.client.offline

import java.time.LocalDateTime

/**
 * A timer, alarm, reminder or note whose message broke off while it was being
 * sent (2027-01-01). The PC may have got it and done it, so the phone does not
 * do it too: that made two timers, or the same note twice. The same rule as
 * messages kept for the PC ([PcWaitRules.surelyNotArrived]): act here only when
 * the PC surely did not get it, and otherwise say so.
 *
 * Pure Kotlin: `BrokenSendTest` runs it on a plain JVM.
 */
object BrokenSend {

    /**
     * What to say instead of doing [text] on this phone after a send that
     * failed as [kind], or null when the phone may go on as before: the PC
     * never got it, or [text] asks for nothing that could be done twice.
     */
    fun instead(kind: String?, text: String?, now: LocalDateTime): String? {
        if (PcWaitRules.surelyNotArrived(kind)) return null
        // Also when the phone would refuse the wording: the PC may have read it.
        if (PhoneDayReminder.read(text, now) != null) return set("the reminder")
        return when (val action = PhoneTools.parse(text, now.toLocalTime())) {
            is PhoneTools.Action.Timer -> set("the timer")
            is PhoneTools.Action.Alarm -> set(if (action.label == null) "the alarm" else "the reminder")
            is PhoneTools.Action.Note -> said("saved the note", "save it here too")
            is PhoneTools.Action.Refuse -> said("done it", "do it here too")
            PhoneTools.Action.ListNotes, null -> null
        }
    }

    private fun set(what: String): String = said("set $what", "set it here too")

    private fun said(done: String, again: String): String =
        "The connection broke while I was sending this, so your PC may already have $done. " +
            "I did not $again, so you don't get it twice. Check your PC before you ask again."
}
