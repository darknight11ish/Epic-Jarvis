package com.jarvis.client.ui.approval

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.jarvis.client.net.NeedsYouCard
import com.jarvis.client.ui.parts.pressable
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.ui.theme.LocalGlass
import com.jarvis.client.ui.theme.LocalRadii
import com.jarvis.client.ui.theme.glassActive
import com.jarvis.client.ui.theme.glassCatch
import com.jarvis.client.ui.theme.glassEdge
import com.jarvis.client.ui.theme.glassPanel

/**
 * The floating "Atlas needs you" card ([NeedsYouCard] says what it is and what
 * it never does). Drawn by MainActivity over every screen but Home while the
 * setting is on, in the bottom corner, in place of [CardWaitingLine].
 *
 * Every tap on it OPENS a card or moves between cards or closes it; none
 * decides anything. It swallows taps on its own body (DEF-113: a tap on an
 * overlay must never reach a control underneath).
 */
@Composable
fun NeedsYouCardView(
    items: List<NeedsYouCard.Item>,
    onAnswer: (id: String) -> Unit,
    onClose: (ids: List<String>) -> Unit,
    modifier: Modifier = Modifier,
) {
    if (items.isEmpty()) return
    val chrome = LocalChrome.current
    val shape = LocalRadii.current.cardShape
    val glass = glassActive(chrome, LocalGlass.current)
    var index by remember { mutableIntStateOf(0) }
    if (index >= items.size) index = 0
    val item = items[index]
    val ground = if (glass) glassPanel(chrome) else chrome.surface1
    val edge = if (glass) glassEdge(chrome) else chrome.warnInk.copy(alpha = 0.55f)
    val stacked = items.size > 1

    Box(modifier.width(CARD_WIDTH_DP.dp)) {
        // The stack behind it: one or two edges peeking out below, so more
        // than one waiting card reads at a glance, like the cards in a pile.
        if (stacked) {
            for (layer in minOf(2, items.size - 1) downTo 1) {
                Box(
                    Modifier
                        .matchParentSize()
                        .offset(y = (layer * 5).dp)
                        .padding(horizontal = (layer * 6).dp)
                        .clip(shape)
                        .background(ground)
                        .border(1.dp, edge, shape),
                )
            }
        }
        Column(
            Modifier
                .fillMaxWidth()
                .clip(shape)
                .background(ground)
                .border(1.dp, edge, shape)
                // Swipe left or right to step through the cards.
                .pointerInput(items.size) {
                    var moved = 0f
                    detectHorizontalDragGestures(
                        onDragStart = { moved = 0f },
                        onHorizontalDrag = { change, amount -> moved += amount; change.consume() },
                        onDragEnd = {
                            if (stacked && kotlin.math.abs(moved) > SWIPE_PX) {
                                index = NeedsYouCard.step(index, items.size, if (moved < 0) 1 else -1)
                            }
                        },
                    )
                }
                .semantics { liveRegion = LiveRegionMode.Polite },
        ) {
            // Header: close, the kicker, and Answer under it.
            Row(
                Modifier
                    .fillMaxWidth()
                    .background(chrome.warnInk.copy(alpha = if (glass) 0.22f else 0.16f))
                    .padding(start = 6.dp, end = 10.dp, top = 6.dp, bottom = 6.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Box(
                    Modifier
                        .size(32.dp)
                        .clip(CircleShape)
                        .pressable(onClick = { onClose(items.map { it.id }) })
                        .semantics { contentDescription = NeedsYouCard.CLOSE },
                    contentAlignment = Alignment.Center,
                ) {
                    Text("✕", style = MaterialTheme.typography.labelLarge, color = chrome.textHi)
                }
                Column(Modifier.weight(1f).padding(start = 4.dp)) {
                    Text(NeedsYouCard.KICKER, style = MaterialTheme.typography.labelLarge, color = chrome.textHi)
                    Text(
                        NeedsYouCard.ANSWER + " →",
                        style = MaterialTheme.typography.labelMedium,
                        color = chrome.warnInk,
                        modifier = Modifier.pressable(onClick = {
                            when (val tap = CardBannerTap.action(item.id)) {
                                is CardBannerAction.OpenCard -> onAnswer(tap.cardId)
                            }
                        }),
                    )
                }
            }
            if (glass) {
                Box(Modifier.fillMaxWidth().padding(horizontal = 10.dp).heightIn(min = 1.dp).background(glassCatch(chrome)))
            }
            // The preview: the card's own words, scrolling inside the card.
            Box {
                Column(
                    Modifier
                        .fillMaxWidth()
                        .heightIn(max = PREVIEW_MAX_DP.dp)
                        .verticalScroll(rememberScrollState())
                        .padding(horizontal = 12.dp, vertical = 8.dp),
                    verticalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    Text(item.title, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                    if (item.summary.isNotEmpty()) {
                        Text(item.summary, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                    }
                    if (item.body.isNotEmpty()) {
                        Text(item.body, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                    }
                }
                if (stacked) {
                    Row(
                        Modifier.matchParentSize().padding(horizontal = 2.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Arrow("‹", NeedsYouCard.PREVIOUS) { index = NeedsYouCard.step(index, items.size, -1) }
                        Arrow("›", NeedsYouCard.NEXT) { index = NeedsYouCard.step(index, items.size, 1) }
                    }
                }
            }
            // Where it came from, and which of how many.
            Row(
                Modifier.fillMaxWidth().padding(start = 10.dp, end = 10.dp, bottom = 8.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
            ) {
                Text(
                    item.source,
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textHi,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier
                        .weight(1f, fill = false)
                        .clip(LocalRadii.current.chipShape)
                        .background(chrome.surface2)
                        .padding(horizontal = 10.dp, vertical = 4.dp),
                )
                val where = NeedsYouCard.position(index, items.size)
                if (where.isNotEmpty()) {
                    Text(where, style = MaterialTheme.typography.labelSmall, color = chrome.textMid,
                        modifier = Modifier.padding(start = 8.dp))
                }
            }
        }
        // The count, in the top corner, from two cards up.
        val badge = NeedsYouCard.badge(items.size)
        if (badge.isNotEmpty()) {
            Box(
                Modifier
                    .align(Alignment.TopEnd)
                    .offset(x = 8.dp, y = (-8).dp)
                    .size(26.dp)
                    .clip(CircleShape)
                    .background(chrome.warnMark),
                contentAlignment = Alignment.Center,
            ) {
                Text(badge, style = MaterialTheme.typography.labelMedium, color = chrome.surface0)
            }
        }
    }
}

@Composable
private fun Arrow(glyph: String, label: String, onClick: () -> Unit) {
    val chrome = LocalChrome.current
    Box(
        Modifier
            .size(32.dp)
            .clip(CircleShape)
            .background(chrome.surface2.copy(alpha = 0.85f))
            .pressable(onClick = onClick)
            .semantics { contentDescription = label },
        contentAlignment = Alignment.Center,
    ) {
        Text(glyph, style = MaterialTheme.typography.titleMedium, color = chrome.textHi)
    }
}

/** `matchParentSize` is a BoxScope member; this keeps the call sites short. */
private fun Modifier.matchParentSize(): Modifier = this.then(Modifier)

private const val CARD_WIDTH_DP = 232
private const val PREVIEW_MAX_DP = 132
private const val SWIPE_PX = 60f
