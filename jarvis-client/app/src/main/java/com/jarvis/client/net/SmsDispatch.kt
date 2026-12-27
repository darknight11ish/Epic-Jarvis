package com.jarvis.client.net

import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.Build
import android.util.Log
import androidx.core.content.ContextCompat
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withTimeoutOrNull
import kotlin.coroutines.resume

/**
 * The ONE place this app asks Android to send a text message.
 *
 * Moved here from `HandsfreeService` (2026-12-06) without changing what it
 * does, so the tap-to-pick screen sends exactly the way the voice path does:
 * one message, the platform's own verdict, never "sent" on a guess. Nothing is
 * kept here - the number and the words live in the call and in the string
 * Android's SMS service holds while it sends.
 */
object SmsDispatch {
    private const val TAG = "JarvisSms"
    private const val SMS_SENT = "com.jarvis.client.SMS_SENT"

    /** How long to wait for the SMS service's own verdict before saying so. */
    private const val SMS_RESULT_TIMEOUT_MS = 20_000L

    /** No verdict came back at all: never read as "sent". */
    private const val RESULT_TIMEOUT = -2

    /** The send could not even be attempted. */
    private const val RESULT_UNKNOWN = -1

    private var startSeq = 1000

    data class Sent(val ok: Boolean, val code: Int)

    /** One send, and the platform's own answer - never an assumption. */
    suspend fun send(context: Context, number: String, text: String): Sent {
        val manager = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            context.getSystemService(android.telephony.SmsManager::class.java)
        } else {
            @Suppress("DEPRECATION")
            android.telephony.SmsManager.getDefault()
        } ?: return Sent(false, RESULT_UNKNOWN)

        val seq = startSeq
        startSeq += 1
        val action = "$SMS_SENT.$seq"
        return withTimeoutOrNull(SMS_RESULT_TIMEOUT_MS) {
            suspendCancellableCoroutine { cont ->
                // A dynamically registered receiver: this app exports no SMS
                // receiver in its manifest, so nothing outside this app can
                // answer for it. `resultCode` is the SMS service's own verdict.
                val receiver = object : android.content.BroadcastReceiver() {
                    override fun onReceive(received: Context?, intent: Intent?) {
                        val code = resultCode
                        runCatching { context.unregisterReceiver(this) }
                        if (cont.isActive) cont.resume(Sent(code == android.app.Activity.RESULT_OK, code))
                    }
                }
                val registered = runCatching {
                    ContextCompat.registerReceiver(
                        context,
                        receiver,
                        android.content.IntentFilter(action),
                        ContextCompat.RECEIVER_NOT_EXPORTED,
                    )
                }.isSuccess
                if (!registered) {
                    if (cont.isActive) cont.resume(Sent(false, RESULT_UNKNOWN))
                    return@suspendCancellableCoroutine
                }
                val pi = PendingIntent.getBroadcast(
                    context,
                    seq,
                    Intent(action).setPackage(context.packageName),
                    PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
                )
                val queued = runCatching {
                    // Android's own count, never a length of ours: one part holds
                    // 160 plain characters but only 70 once the text has an
                    // emoji or a curly quote, and Android refuses an over-long part.
                    val parts = manager.divideMessage(text)
                    if (parts.size > 1) {
                        manager.sendMultipartTextMessage(
                            number, null, parts, arrayListOf(pi), null,
                        )
                    } else {
                        manager.sendTextMessage(number, null, text, pi, null)
                    }
                }
                if (queued.isFailure) {
                    Log.w(TAG, "the SMS service refused the send", queued.exceptionOrNull())
                    runCatching { context.unregisterReceiver(receiver) }
                    if (cont.isActive) cont.resume(Sent(false, RESULT_UNKNOWN))
                }
                cont.invokeOnCancellation {
                    runCatching { context.unregisterReceiver(receiver) }
                }
            }
        } ?: Sent(false, RESULT_TIMEOUT)
    }
}
