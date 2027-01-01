package com.jarvis.client.platform

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.net.Uri
import android.provider.ContactsContract
import android.provider.Telephony
import androidx.core.content.ContextCompat
import com.jarvis.client.net.PhoneTexts
import com.jarvis.client.net.TextMany

/**
 * Reads the phone's SMS store for one [PhoneTexts.Request]. Read only: nothing
 * is marked as read, changed or kept, and drafts are left out. The caller has
 * already checked the owner's switch; this checks Android's permission.
 */
object PhoneTextsReader {

    /** The most rows looked at for one request, so a huge store stays quick. */
    private const val MAX_SCAN = 2000

    /** A search by topic looks further back. */
    private const val MAX_SCAN_SEARCH = 20000

    fun hasPermission(context: Context): Boolean =
        ContextCompat.checkSelfPermission(context, Manifest.permission.READ_SMS) ==
            PackageManager.PERMISSION_GRANTED

    fun read(context: Context, request: PhoneTexts.Request): List<PhoneTexts.Row> {
        val names = HashMap<String, String>()
        val rows = ArrayList<PhoneTexts.Row>()
        val projection = arrayOf(
            Telephony.Sms.ADDRESS,
            Telephony.Sms.BODY,
            Telephony.Sms.DATE,
            Telephony.Sms.TYPE,
        )
        val most = if (request.about.isBlank()) MAX_SCAN else MAX_SCAN_SEARCH
        context.contentResolver.query(
            Telephony.Sms.CONTENT_URI,
            projection,
            "${Telephony.Sms.DATE} > ?",
            arrayOf((request.since * 1000).toLong().toString()),
            "${Telephony.Sms.DATE} DESC",
        )?.use { c ->
            var seen = 0
            while (c.moveToNext() && seen < most && rows.size < request.limit) {
                seen++
                val type = c.getInt(3)
                if (type == Telephony.Sms.MESSAGE_TYPE_DRAFT) continue
                val number = c.getString(0).orEmpty()
                val row = PhoneTexts.Row(
                    from = names.getOrPut(number) { nameFor(context, number) },
                    number = number,
                    body = c.getString(1).orEmpty(),
                    at = c.getLong(2) / 1000.0,
                    out = type != Telephony.Sms.MESSAGE_TYPE_INBOX,
                )
                // Filtered while scanning, so "texts from Mom" finds older ones.
                if (PhoneTexts.wanted(row, request)) rows.add(row)
            }
        }
        return PhoneTexts.pick(rows, request)
    }

    /**
     * Who the owner SENT a text to in the window, ready for the card. Newest
     * first, names from the address book only. Nothing is kept.
     */
    fun recipients(context: Context, request: TextMany.Request): TextMany.Found {
        val since = System.currentTimeMillis() - request.days * 86_400_000L
        val sent = ArrayList<TextMany.SentRow>()
        context.contentResolver.query(
            Telephony.Sms.CONTENT_URI,
            arrayOf(Telephony.Sms.ADDRESS, Telephony.Sms.DATE),
            "${Telephony.Sms.TYPE} = ? AND ${Telephony.Sms.DATE} > ?",
            arrayOf(Telephony.Sms.MESSAGE_TYPE_SENT.toString(), since.toString()),
            "${Telephony.Sms.DATE} DESC",
        )?.use { c ->
            while (c.moveToNext() && sent.size < MAX_SCAN_SEARCH) {
                sent.add(TextMany.SentRow(c.getString(0).orEmpty(), c.getLong(1)))
            }
        }
        val names = HashMap<String, String>()
        return TextMany.pick(
            sent,
            request.skip,
            nameFor = { n -> names.getOrPut(n) { nameFor(context, n) }.takeIf { it != n } },
            skipped = { name, number, skip -> PhoneTexts.skipped(name, number, skip) },
        )
    }

    /** The contact's name when the address book has it (and may be read), else the number. */
    private fun nameFor(context: Context, number: String): String {
        if (number.isBlank()) return "Unknown number"
        val allowed = ContextCompat.checkSelfPermission(context, Manifest.permission.READ_CONTACTS) ==
            PackageManager.PERMISSION_GRANTED
        if (!allowed) return number
        val uri = Uri.withAppendedPath(ContactsContract.PhoneLookup.CONTENT_FILTER_URI, Uri.encode(number))
        return runCatching {
            context.contentResolver.query(
                uri, arrayOf(ContactsContract.PhoneLookup.DISPLAY_NAME), null, null, null,
            )?.use { c -> if (c.moveToFirst()) c.getString(0) else null }
        }.getOrNull() ?: number
    }
}
