package com.jarvis.client.service

import android.Manifest
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.telecom.Call
import android.telecom.CallScreeningService
import android.telecom.Connection
import android.util.Log
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import com.jarvis.client.MainActivity
import com.jarvis.client.R
import com.jarvis.client.data.ContactsLookup
import com.jarvis.client.data.ScreenedCall
import com.jarvis.client.data.UnknownCallerStore
import com.jarvis.client.data.UnknownCallers

/**
 * Help with unknown callers (2026-12-12; the rules are in [UnknownCallers]).
 *
 * Android binds this only after the owner gave Atlas the "Caller ID and spam"
 * role on Android's own screen, and then only for numbers that are not in the
 * owner's contacts - unless Atlas also holds the contacts permission, when it
 * is handed every call and checks the number itself
 * ([ContactsLookup.isContact]). It answers within Android's few-second limit, from the
 * stored choice alone: it never answers, rejects or records the call, and it
 * sends nothing anywhere. When the choice is Off, every call rings as usual.
 */
class AtlasCallScreener : CallScreeningService() {

    override fun onScreenCall(details: Call.Details) {
        val store = UnknownCallerStore(this)
        val incoming = details.callDirection == Call.Details.DIRECTION_INCOMING
        val mode = store.mode()
        val known = incoming && mode != UnknownCallers.Mode.OFF &&
            ContactsLookup.isContact(this, details.handle?.schemeSpecificPart)
        val (keep, silence) = UnknownCallers.decide(mode, incoming, known)
        val response = CallResponse.Builder()
            .setDisallowCall(false)
            .setRejectCall(false)
            .setSilenceCall(silence)
            .setSkipCallLog(false)
            .setSkipNotification(false)
            .build()
        runCatching { respondToCall(details, response) }
            .onFailure { Log.w(TAG, "could not answer Android about a call", it) }
        if (!keep) return
        val call = ScreenedCall(
            number = UnknownCallers.cleanNumber(details.handle?.schemeSpecificPart),
            atMs = System.currentTimeMillis(),
            silenced = silence,
            maybeFaked = details.callerNumberVerificationStatus == Connection.VERIFICATION_STATUS_FAILED,
        )
        store.add(call)
        if (silence) post(this, call)
    }

    private companion object {
        const val TAG = "AtlasCallScreener"

        fun post(context: Context, c: ScreenedCall) {
            val allowed = ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) ==
                PackageManager.PERMISSION_GRANTED
            if (!allowed) return
            val open = PendingIntent.getActivity(
                context,
                NotificationIds.UNKNOWN_CALLER,
                Intent(context, MainActivity::class.java)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
            )
            val locked = NotificationCompat.Builder(context, ScheduleNotifier.SCHEDULE_CHANNEL_ID)
                .setSmallIcon(R.drawable.ic_notification)
                .setContentTitle(UnknownCallers.NOTICE_LOCKED)
                .setLocalOnly(true)
                .build()
            val n = NotificationCompat.Builder(context, ScheduleNotifier.SCHEDULE_CHANNEL_ID)
                .setSmallIcon(R.drawable.ic_notification)
                .setContentTitle(UnknownCallers.noticeTitle(c))
                .setContentText(UnknownCallers.line(c))
                .setCategory(NotificationCompat.CATEGORY_MISSED_CALL)
                .setPriority(NotificationCompat.PRIORITY_DEFAULT)
                .setVisibility(NotificationCompat.VISIBILITY_PRIVATE)
                .setPublicVersion(locked)
                // Someone else's number stays on this phone, so not on a watch either.
                .setLocalOnly(true)
                .setAutoCancel(true)
                .setContentIntent(open)
                .build()
            runCatching {
                NotificationManagerCompat.from(context).notify("unknown-caller", NotificationIds.UNKNOWN_CALLER, n)
            }.onFailure { Log.w(TAG, "could not post the silenced-call notice", it) }
        }
    }
}
