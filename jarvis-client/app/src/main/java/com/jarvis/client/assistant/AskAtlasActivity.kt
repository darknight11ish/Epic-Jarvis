package com.jarvis.client.assistant

import android.app.Activity
import android.content.Intent
import android.os.Bundle
import com.jarvis.client.MainActivity

/**
 * "Ask Atlas" on text selected in another app (Android's PROCESS_TEXT menu).
 *
 * It does one thing: hands the selected words to [MainActivity] as an ordinary
 * text share, so they get the same rules as any shared text - held in the
 * composer, treated as outside text, sent only when the owner taps Send.
 *
 * A separate activity because Android starts PROCESS_TEXT "for a result" and
 * MainActivity is `singleTask`. Nothing is returned, so the other app's text is
 * never changed.
 */
class AskAtlasActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val text = intent?.getCharSequenceExtra(Intent.EXTRA_PROCESS_TEXT)?.toString()?.trim()
        if (savedInstanceState == null && !text.isNullOrEmpty()) {
            startActivity(
                Intent(this, MainActivity::class.java)
                    .setAction(Intent.ACTION_SEND)
                    .setType("text/plain")
                    .putExtra(Intent.EXTRA_TEXT, text)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            )
        }
        finish()
    }
}
