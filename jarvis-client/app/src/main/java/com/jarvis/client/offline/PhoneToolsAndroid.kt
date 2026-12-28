package com.jarvis.client.offline

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.content.pm.ApplicationInfo
import android.provider.AlarmClock
import com.jarvis.client.localai.SharedPrefsLocalAiFlags
import java.io.File
import java.time.LocalTime

/**
 * Carries out a [PhoneTools.Action] on this phone and returns the sentence to
 * show. The only Android half of phone tools.
 *
 * A timer or an alarm is HANDED to the phone's own Clock app with
 * `EXTRA_SKIP_UI` set, because the owner's own sentence asked for it (unlike
 * "Also on my phone", where the Clock app shows its screen so the owner saves
 * it there). The app cannot read back what the Clock app did, so the sentence
 * says the Clock app was asked, never that the timer is running. Uses the
 * `SET_ALARM` permission the app already holds for "Also on my phone".
 */
object PhoneToolsAndroid {

    fun settings(context: Context): PhoneToolsSettings =
        PhoneToolsSettings(SharedPrefsLocalAiFlags(context))

    fun notes(context: Context): PhoneNotes =
        PhoneNotes(File(context.applicationContext.filesDir, PhoneNotes.FILE_NAME))

    /** The action [text] asks for, or null when it asks for none of these. */
    fun parse(text: String?): PhoneTools.Action? = PhoneTools.parse(text, LocalTime.now())

    /**
     * Does [action] and returns what to show. Listing notes works whatever the
     * switch says (it only reads); everything else needs the switch on.
     */
    fun run(context: Context, action: PhoneTools.Action, done: (PhoneTools.Action) -> Unit = {}): String {
        if (action is PhoneTools.Action.ListNotes) {
            return PhoneTools.notesListed(notes(context).all().map { it.text })
        }
        if (!settings(context).enabled) return PhoneTools.OFF
        return when (action) {
            is PhoneTools.Action.Refuse -> action.why
            is PhoneTools.Action.Note -> {
                val kept = notes(context).add(action.text, System.currentTimeMillis())
                if (kept == null) {
                    PhoneNotes.FULL
                } else {
                    done(action)
                    PhoneTools.noteSaid(action.text, kept)
                }
            }
            is PhoneTools.Action.Timer -> {
                val intent = Intent(AlarmClock.ACTION_SET_TIMER).apply {
                    putExtra(AlarmClock.EXTRA_LENGTH, action.seconds)
                    action.label?.let { putExtra(AlarmClock.EXTRA_MESSAGE, it) }
                    putExtra(AlarmClock.EXTRA_SKIP_UI, true)
                    addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                }
                if (start(context, intent)) {
                    done(action)
                    PhoneTools.timerSaid(action.seconds, action.label)
                } else {
                    PhoneTools.NO_CLOCK
                }
            }
            is PhoneTools.Action.Alarm -> {
                val intent = Intent(AlarmClock.ACTION_SET_ALARM).apply {
                    putExtra(AlarmClock.EXTRA_HOUR, action.hour)
                    putExtra(AlarmClock.EXTRA_MINUTES, action.minute)
                    action.label?.let { putExtra(AlarmClock.EXTRA_MESSAGE, it) }
                    putExtra(AlarmClock.EXTRA_SKIP_UI, true)
                    addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                }
                if (start(context, intent)) {
                    done(action)
                    PhoneTools.alarmSaid(action.hour, action.minute, action.label, action.tomorrow)
                } else {
                    PhoneTools.NO_CLOCK
                }
            }
            PhoneTools.Action.ListNotes -> PhoneTools.notesListed(notes(context).all().map { it.text })
        }
    }

    private fun start(context: Context, intent: Intent): Boolean = try {
        // With two clock apps Android asks "Open with", and backing out sets
        // nothing (the owner's phone, 2026-12-28): use the phone's own one.
        val apps = context.packageManager.queryIntentActivities(intent, 0).map { it.activityInfo }
        if (apps.size > 1) {
            apps.firstOrNull { it.applicationInfo.flags and ApplicationInfo.FLAG_SYSTEM != 0 }
                ?.let { intent.setPackage(it.packageName) }
        }
        context.startActivity(intent)
        true
    } catch (e: ActivityNotFoundException) {
        false
    } catch (e: SecurityException) {
        false
    }
}
