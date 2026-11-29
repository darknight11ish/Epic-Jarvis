package com.jarvis.client.ui.approval

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.jarvis.client.net.CardWords
import com.jarvis.client.net.PendingItem
import com.jarvis.client.ui.parts.pressable
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.ui.theme.LocalRadii

/**
 * "Open the card" - one line on every screen but Home while an approval card
 * waits, with a link that goes to it on Home.
 *
 * Many buttons away from Home raise a card: a switch in Mind that loosens a
 * rule, the morning briefing's Set up, a voice setting, a model to install.
 * Only a few of those screens had a link to the card; the rest said "Approve
 * it on your PC or on this phone's Home screen" and left the owner to go and
 * find it, and a card could run out of time unseen (the creativity audit,
 * 2026-09-25, finding 5). One line for every screen means no button that
 * raises a card can be missed - including ones added later.
 *
 * The link DECIDES NOTHING: it opens Home on that card, where Deny and
 * Approve are (and the fingerprint, for a risky one). The line shows the
 * card's title only - the PC builds it from its own tables - never the
 * summary or the detail. The desktop's Settings and Brain have the same line
 * (card-link.js), with the same words ([CardWords]).
 *
 * THE WHOLE BAND IS THE TAP TARGET, AND ONLY EVER OPENS (DEF-113, 2026-11-28).
 * This line is drawn as an OVERLAY over every screen but Home, and until this
 * change its only tap target was the little [Quiet] link at the bottom - so a
 * tap on any other part of the drawn band (the kicker, the card's title, the
 * "and N more waiting" line) was delivered to whatever the overlay covered,
 * a control the tap never named. The owner's phone approved a `tier=ask` card
 * from a probe tap on this line's footer, which is the failure this shape is
 * for: a banner that says "Open the card" must open the card and do nothing
 * else, and a tap on it must not reach anything underneath.
 *
 * So: ONE `pressable` on the whole [Column], placed BEFORE the padding so the
 * target includes every pixel the band paints, and the action it can produce
 * is [CardBannerTap]'s sealed [CardBannerAction] - a type with no approve and
 * no deny case. The `when` below has one branch and no `else`, so adding a
 * decision to this banner is a compile error until somebody writes it, here,
 * next to this paragraph. Approving stays where it belongs: the explicit
 * `Approve` button inside the opened card ([ApprovalCard]).
 */
@Composable
fun CardWaitingLine(
    pending: List<PendingItem>,
    onOpen: (id: String) -> Unit,
    modifier: Modifier = Modifier,
) {
    val waiting = CardWords.waiting(pending) ?: return
    val chrome = LocalChrome.current
    val shape = LocalRadii.current.cardShape
    Column(
        modifier
            .fillMaxWidth()
            .clip(shape)
            .background(chrome.surface1)
            .border(1.dp, chrome.warnInk.copy(alpha = 0.55f), shape)
            // The one target, over the whole band: before the padding above so
            // the padding is part of it, and before the texts so every row in
            // the band is drawn inside it. It opens - see the class comment.
            .pressable(
                onClick = {
                    when (val tap = CardBannerTap.action(waiting.id)) {
                        is CardBannerAction.OpenCard -> onOpen(tap.cardId)
                    }
                },
            )
            .padding(horizontal = 12.dp, vertical = 8.dp)
            // Said once as it appears, politely - not on every recomposition.
            .semantics { liveRegion = LiveRegionMode.Polite },
    ) {
        Text(CardWords.KICKER, style = MaterialTheme.typography.labelMedium, color = chrome.warnInk)
        Text(waiting.title, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
        if (waiting.more.isNotEmpty()) {
            Text(waiting.more, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
        }
        // The words are unchanged. This is drawn as plain text rather than as
        // its own control: the band above is the target, so a tap here opens
        // the card through the SAME one action, and a second clickable would
        // only make a second way to say the same thing.
        Text(
            "${CardWords.OPEN_CARD} →",
            style = MaterialTheme.typography.labelMedium,
            color = chrome.warnInk,
            modifier = Modifier.padding(top = 2.dp, start = 10.dp, end = 10.dp, bottom = 6.dp),
        )
    }
}
