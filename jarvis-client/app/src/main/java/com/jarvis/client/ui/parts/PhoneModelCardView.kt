package com.jarvis.client.ui.parts

import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.phonemodel.Need
import com.jarvis.client.phonemodel.PhoneModelCard
import com.jarvis.client.phonemodel.PhoneModelWords
import com.jarvis.client.ui.theme.LocalChrome

/**
 * The phone's model card under the chat (phonemodel/PhoneModelChat.kt): the
 * "phone or PC?" question, the download offer, and how a download or a speed
 * test is going. Nothing is downloaded or changed without a tap here.
 */
@Composable
fun PhoneModelCardView(card: PhoneModelCard) {
    val chrome = LocalChrome.current
    Column(Modifier.fillMaxWidth().padding(bottom = 6.dp)) {
        Text(PhoneModelWords.TITLE, style = MaterialTheme.typography.labelMedium, color = chrome.textMid)
        val words = when (card) {
            is PhoneModelCard.WhichDevice -> PhoneModelWords.WHICH_DEVICE
            is PhoneModelCard.Needs -> "What matters most?"
            is PhoneModelCard.Offer -> "Download ${card.entry.title}?"
            is PhoneModelCard.Working -> card.words
            is PhoneModelCard.Ready -> card.words
            is PhoneModelCard.Tested -> card.words
            is PhoneModelCard.Note -> card.words
        }
        Text(words, style = MaterialTheme.typography.bodySmall, color = chrome.textHi)
        Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState())) {
            when (card) {
                is PhoneModelCard.WhichDevice -> {
                    Quiet(PhoneModelWords.THIS_PHONE) { JarvisRuntime.phoneModelThisPhone(card.original) }
                    Quiet(PhoneModelWords.MY_PC) { JarvisRuntime.phoneModelMyPc(card.original) }
                }
                is PhoneModelCard.Needs -> {
                    listOf(
                        PhoneModelWords.QUICK_BUTTON to Need.FAST,
                        PhoneModelWords.BEST_BUTTON to Need.BEST,
                        PhoneModelWords.SPACE_BUTTON to Need.SMALL,
                    ).forEach { (label, need) ->
                        Quiet(label) { JarvisRuntime.phoneModelNeed(label, need) }
                    }
                }
                is PhoneModelCard.Offer -> {
                    Quiet(PhoneModelWords.DOWNLOAD) { JarvisRuntime.phoneModelDownload() }
                    Quiet(PhoneModelWords.NOT_NOW, color = chrome.textLo) { JarvisRuntime.phoneModelDismiss() }
                }
                is PhoneModelCard.Ready -> {
                    Quiet(if (card.turnOnFirst) PhoneModelWords.TURN_ON_AND_TEST else PhoneModelWords.TEST) {
                        JarvisRuntime.phoneModelTest()
                    }
                }
                is PhoneModelCard.Tested -> if (card.fastest != null) {
                    Quiet(PhoneModelWords.USE_FOR_QUICK) { JarvisRuntime.phoneModelUseForQuick() }
                }
                is PhoneModelCard.Working, is PhoneModelCard.Note -> Unit
            }
            if (card !is PhoneModelCard.Offer) {
                Quiet(PhoneModelWords.CLOSE, color = chrome.textLo) { JarvisRuntime.phoneModelDismiss() }
            }
        }
    }
}
