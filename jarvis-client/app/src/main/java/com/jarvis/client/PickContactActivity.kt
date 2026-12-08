package com.jarvis.client

import android.app.AlertDialog
import android.content.Intent
import android.os.Bundle
import android.os.SystemClock
import android.provider.ContactsContract
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.result.contract.ActivityResultContracts
import androidx.lifecycle.lifecycleScope
import com.jarvis.client.data.PendingText
import com.jarvis.client.net.SmsDispatch
import com.jarvis.client.net.SmsSend
import kotlinx.coroutines.launch

/**
 * The contacts backup (2026-12-06): when Atlas may not read contacts, the
 * owner picks who a waiting voice text goes to, here.
 *
 * The picker is Android's own. A pick gives this app ONE number, for this
 * moment only - no contacts permission is involved. Then a confirm shows the
 * person and the words, and ONLY the owner's tap on Send sends: nothing is
 * sent from a notification and nothing is sent without that tap.
 *
 * It sends through [SmsDispatch], the same code the voice path uses, and says
 * what Android answered. The words come from [PendingText] (memory only, two
 * minutes); with none waiting this closes and says so.
 */
class PickContactActivity : ComponentActivity() {

    private val picker = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
        val uri = result.data?.data
        if (uri == null) {
            // Backed out of the picker: the text keeps waiting until it expires.
            finish()
            return@registerForActivityResult
        }
        val row = runCatching {
            contentResolver.query(
                uri,
                arrayOf(
                    ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME,
                    ContactsContract.CommonDataKinds.Phone.NUMBER,
                ),
                null, null, null,
            )?.use { c -> if (c.moveToFirst()) c.getString(0).orEmpty() to c.getString(1).orEmpty() else null }
        }.getOrNull()
        val number = row?.second?.let { SmsSend.dialable(it) }.orEmpty()
        if (row == null || number.isEmpty()) {
            toast(SmsSend.NO_NUMBER)
            finish()
            return@registerForActivityResult
        }
        confirm(row.first.ifBlank { number }, number)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        if (PendingText.peek(SystemClock.elapsedRealtime()) == null) {
            toast(SmsSend.PICK_EXPIRED)
            finish()
            return
        }
        if (savedInstanceState == null) {
            picker.launch(Intent(Intent.ACTION_PICK, ContactsContract.CommonDataKinds.Phone.CONTENT_URI))
        }
    }

    private fun confirm(name: String, number: String) {
        val text = PendingText.peek(SystemClock.elapsedRealtime())
        if (text == null) {
            toast(SmsSend.PICK_EXPIRED)
            finish()
            return
        }
        AlertDialog.Builder(this)
            .setTitle(getString(R.string.pick_contact_confirm_title, name))
            .setMessage(text)
            .setPositiveButton(R.string.pick_contact_send) { _, _ -> send(name, number, text) }
            .setNegativeButton(R.string.pick_contact_cancel) { _, _ ->
                PendingText.clear()
                finish()
            }
            .setOnCancelListener { finish() }
            .show()
    }

    private fun send(name: String, number: String, text: String) {
        // Cleared BEFORE the send: a second tap can never send it twice.
        PendingText.clear()
        lifecycleScope.launch {
            val sent = SmsDispatch.send(applicationContext, number, text)
            toast(if (sent.ok) getString(R.string.pick_contact_sent, name) else SmsSend.sendFailure(sent.code))
            finish()
        }
    }

    private fun toast(words: String) = Toast.makeText(this, words, Toast.LENGTH_LONG).show()
}
