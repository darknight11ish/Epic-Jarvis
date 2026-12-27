package com.jarvis.client.ui.parts

import androidx.compose.ui.semantics.Role
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.clickable
import androidx.compose.foundation.Image
import android.util.Base64
import android.graphics.BitmapFactory
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.border
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.jarvis.client.net.VisualCards
import com.jarvis.client.ui.theme.LocalAccent
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.serialization.json.JsonElement
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min

/**
 * One visual card, drawn on the phone (2026-12-08 decision, slice 3). [raw] is the description
 * the PC sent; [VisualCards.check] reads it again and anything off the menu is left out with
 * the "unreadable" line instead. Nothing here runs code from the model, opens a link or loads a
 * page: the card is drawn with Compose shapes and Text from checked words and numbers only.
 *
 * Every picture has its words beside it, because a canvas is invisible to TalkBack: a chart has
 * its table of numbers, a flowchart reads one step at a time and has "All the steps". A quiz
 * (2026-12-12) says each tap in words and names the tapped and the right choice in words, so
 * colour is never the only sign; a step-by-step guide reads one step at a time too. [fromData]
 * is true only when the numbers came from the owner's own data; otherwise the chart says the
 * numbers came from the model's answer.
 *
 * Drawn under a chat answer by ui/screens/VisualPlate.kt (docs/JARVIS-API.md section 270). The
 * desktop draws the same cards in jarvis-desktop/src/visual-card.js.
 */
@Composable
fun VisualCard(
    raw: JsonElement?,
    modifier: Modifier = Modifier,
    fromData: Boolean = false,
    /** A product list's next step, sent as typed words; null draws no buttons. */
    onSend: ((String) -> Unit)? = null,
    /** "Ask a cloud model": opens the same card as the cloud offer. */
    onCloud: ((String) -> Unit)? = null,
) {
    val chrome = LocalChrome.current
    val visual = remember(raw) { VisualCards.check(raw) }
    Column(
        modifier
            .fillMaxWidth()
            .border(1.dp, chrome.hairline, RoundedCornerShape(8.dp))
            .padding(12.dp),
    ) {
        if (visual == null) {
            Text(VisualCards.word("unreadable"), color = chrome.textMid, style = MaterialTheme.typography.bodyMedium)
            return@Column
        }
        Text(
            visual.title,
            color = chrome.textHi,
            style = MaterialTheme.typography.titleSmall,
            modifier = Modifier.semantics { heading() },
        )
        Gap(8)
        when (visual) {
            is VisualCards.Flashcards -> FlashcardsBody(visual)
            is VisualCards.Chart -> ChartBody(visual, fromData)
            is VisualCards.Flowchart -> FlowchartBody(visual)
            is VisualCards.Quiz -> QuizBody(visual)
            is VisualCards.Steps -> StepsBody(visual)
            is VisualCards.Products -> ProductsBody(visual, onSend, onCloud)
        }
    }
}

@Composable
private fun FlashcardsBody(v: VisualCards.Flashcards) {
    val chrome = LocalChrome.current
    var at by remember(v) { mutableIntStateOf(0) }
    var back by remember(v) { mutableStateOf(false) }
    val total = v.cards.size
    val card = v.cards[at]
    Text(VisualCards.fill("card_of", at + 1, total), color = chrome.textLo, style = MaterialTheme.typography.labelSmall)
    Text(
        VisualCards.word(if (back) "back" else "front"),
        color = chrome.textLo,
        style = MaterialTheme.typography.labelSmall,
    )
    Text(
        if (back) card.back else card.front,
        color = chrome.textHi,
        style = MaterialTheme.typography.bodyLarge,
        modifier = Modifier
            .fillMaxWidth()
            .border(1.dp, if (back) LocalAccent.current else chrome.hairlineStrong, RoundedCornerShape(8.dp))
            .padding(16.dp)
            .liveStatus(),
    )
    Row(horizontalArrangement = Arrangement.spacedBy(4.dp), verticalAlignment = Alignment.CenterVertically) {
        Quiet(VisualCards.word("previous_card"), enabled = at > 0) {
            at = max(0, at - 1); back = false
        }
        Quiet(VisualCards.word("turn_over")) { back = !back }
        Quiet(VisualCards.word("next_card"), enabled = at < total - 1) {
            at = min(total - 1, at + 1); back = false
        }
    }
}

@Composable
private fun ChartBody(v: VisualCards.Chart, fromData: Boolean) {
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    var picked by remember(v) { mutableStateOf<Int?>(null) }
    val scale = remember(v) { VisualCards.chartScale(v) }
    val n = v.points.size

    // The picture. Hidden from TalkBack: the table below says every number.
    Canvas(
        Modifier
            .fillMaxWidth()
            .height(180.dp)
            .clearAndSetSemantics { }
            .pointerInput(v) {
                detectTapGestures { tap ->
                    val slot = size.width.toFloat() / n
                    picked = (tap.x / slot).toInt().coerceIn(0, n - 1)
                }
            },
    ) {
        val pad = 8.dp.toPx()
        val top = pad
        val bottom = size.height - pad
        fun y(value: Double): Float =
            (bottom - (value - scale.lo) / (scale.hi - scale.lo) * (bottom - top)).toFloat()
        val zero = y(0.0)
        drawLine(chrome.hairlineStrong, Offset(0f, zero), Offset(size.width, zero), strokeWidth = 1.dp.toPx())
        val slot = size.width / n
        if (v.kind == "bar") {
            v.points.forEachIndexed { i, p ->
                val x = i * slot + slot * 0.15f
                val w = slot * 0.7f
                val yy = y(p.value)
                drawRect(
                    color = if (picked == i) accent else chrome.textMid,
                    topLeft = Offset(x, min(yy, zero)),
                    size = Size(w, max(abs(zero - yy), 1f)),
                )
            }
        } else {
            val path = Path()
            v.points.forEachIndexed { i, p ->
                val pt = Offset(i * slot + slot / 2, y(p.value))
                if (i == 0) path.moveTo(pt.x, pt.y) else path.lineTo(pt.x, pt.y)
            }
            drawPath(path, chrome.textMid, style = Stroke(width = 2.dp.toPx()))
            v.points.forEachIndexed { i, p ->
                val pt = Offset(i * slot + slot / 2, y(p.value))
                drawCircle(if (picked == i) accent else chrome.textMid, radius = (if (picked == i) 6 else 4).dp.toPx(), center = pt)
            }
        }
    }
    val pickedWords = picked?.let { v.points[it].label + ": " + VisualCards.valueWords(v.points[it].value, v.unit) }
    Text(
        pickedWords ?: VisualCards.word(if (v.kind == "bar") "tap_a_bar" else "tap_a_point"),
        color = if (pickedWords != null) chrome.textHi else chrome.textLo,
        style = MaterialTheme.typography.bodyMedium,
        modifier = Modifier.liveStatus(),
    )
    Gap(8)
    Text(VisualCards.word("table_caption"), color = chrome.textMid, style = MaterialTheme.typography.labelMedium)
    Row(Modifier.fillMaxWidth()) {
        Text(VisualCards.word("table_label"), color = chrome.textLo, style = MaterialTheme.typography.labelSmall, modifier = Modifier.weight(1f))
        Text(VisualCards.word("table_value"), color = chrome.textLo, style = MaterialTheme.typography.labelSmall)
    }
    v.points.forEach { p ->
        Row(Modifier.fillMaxWidth().semantics(mergeDescendants = true) { }) {
            Text(p.label, color = chrome.textHi, style = MaterialTheme.typography.bodySmall, modifier = Modifier.weight(1f))
            Text(VisualCards.valueWords(p.value, v.unit), color = chrome.textHi, style = MaterialTheme.typography.bodySmall)
        }
    }
    if (!fromData) {
        Gap(8)
        Text(VisualCards.word("model_numbers"), color = chrome.textMid, style = MaterialTheme.typography.bodySmall)
    }
}

@Composable
private fun FlowchartBody(v: VisualCards.Flowchart) {
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    val layout = remember(v) { VisualCards.flowRows(v) }
    val order = layout.order
    var at by remember(v) { mutableIntStateOf(0) }
    var showAll by remember(v) { mutableStateOf(false) }
    val measurer = rememberTextMeasurer()
    val currentId = order[at]
    val boxText = TextStyle(color = chrome.textHi, fontSize = 12.sp)
    val nodeShape = v.nodes.associate { it.id to it.shape }
    val nodeText = v.nodes.associate { it.id to it.text }

    // The picture: one row per rank from [VisualCards.flowRows]; the current step is ringed in
    // the accent and drawn thicker, so colour is never the only sign. Hidden from TalkBack,
    // which reads the step line below instead.
    val rowHeight = 44.dp
    val rowGap = 28.dp
    Canvas(
        Modifier
            .fillMaxWidth()
            .height(rowHeight * layout.rows.size + rowGap * (layout.rows.size - 1) + 8.dp)
            .clearAndSetSemantics { },
    ) {
        val box = rowHeight.toPx()
        val gap = rowGap.toPx()
        val side = 6.dp.toPx()
        val centres = HashMap<String, Offset>()
        val widths = HashMap<String, Float>()
        layout.rows.forEachIndexed { r, ids ->
            val w = min(168.dp.toPx(), (size.width - side * (ids.size + 1)) / ids.size)
            ids.forEachIndexed { i, id ->
                val cx = side + w / 2 + i * (w + side) + (size.width - ids.size * w - (ids.size + 1) * side) / 2
                centres[id] = Offset(cx, 4.dp.toPx() + r * (box + gap) + box / 2)
                widths[id] = w
            }
        }
        // Arrows first, so boxes sit on top of them.
        for (e in v.edges) {
            val a = centres.getValue(e.from)
            val b = centres.getValue(e.to)
            if (b.y > a.y) {
                val start = Offset(a.x, a.y + box / 2)
                val end = Offset(b.x, b.y - box / 2)
                drawLine(chrome.hairlineStrong, start, end, strokeWidth = 1.5.dp.toPx())
                arrowTip(end, start, chrome.hairlineStrong)
            } else {
                // Back or same row: round the right-hand side, as the desktop does.
                val right = size.width - 2.dp.toPx()
                val path = Path().apply {
                    moveTo(a.x + widths.getValue(e.from) / 2, a.y)
                    lineTo(right, a.y)
                    lineTo(right, b.y)
                    lineTo(b.x + widths.getValue(e.to) / 2, b.y)
                }
                drawPath(path, chrome.hairlineStrong, style = Stroke(width = 1.5.dp.toPx()))
                val tip = Offset(b.x + widths.getValue(e.to) / 2, b.y)
                arrowTip(tip, Offset(right, b.y), chrome.hairlineStrong)
            }
        }
        for ((id, c) in centres) {
            val w = widths.getValue(id)
            val current = id == currentId
            val stroke = Stroke(width = (if (current) 3f else 1.5f).dp.toPx())
            val colour = if (current) accent else chrome.hairlineStrong
            val topLeft = Offset(c.x - w / 2, c.y - box / 2)
            when (nodeShape.getValue(id)) {
                "decision" -> {
                    val inset = min(box / 2, w / 4)
                    val p = Path().apply {
                        moveTo(topLeft.x + inset, topLeft.y)
                        lineTo(topLeft.x + w - inset, topLeft.y)
                        lineTo(topLeft.x + w, c.y)
                        lineTo(topLeft.x + w - inset, topLeft.y + box)
                        lineTo(topLeft.x + inset, topLeft.y + box)
                        lineTo(topLeft.x, c.y)
                        close()
                    }
                    drawPath(p, colour, style = stroke)
                }
                "start", "end" -> drawRoundRect(colour, topLeft, Size(w, box), CornerRadius(box / 2), style = stroke)
                else -> drawRoundRect(colour, topLeft, Size(w, box), CornerRadius(4.dp.toPx()), style = stroke)
            }
            val inner = (w - 16.dp.toPx()).toInt().coerceAtLeast(1)
            val laid = measurer.measure(
                nodeText.getValue(id),
                style = boxText,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
                constraints = Constraints(maxWidth = inner),
            )
            drawText(laid, topLeft = Offset(c.x - laid.size.width / 2f, c.y - laid.size.height / 2f))
        }
    }
    Gap(8)
    Text(VisualCards.fill("step_of", at + 1, order.size), color = chrome.textLo, style = MaterialTheme.typography.labelSmall)
    Text(
        VisualCards.stepLine(v, currentId),
        color = chrome.textHi,
        style = MaterialTheme.typography.bodyLarge,
        modifier = Modifier.liveStatus(),
    )
    Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        Quiet(VisualCards.word("previous_step"), enabled = at > 0) { at = max(0, at - 1) }
        Quiet(VisualCards.word("next_step"), enabled = at < order.size - 1) { at = min(order.size - 1, at + 1) }
        Quiet(VisualCards.word("all_steps")) { showAll = !showAll }
    }
    if (showAll) {
        order.forEachIndexed { i, id ->
            Text(
                "${i + 1}. " + VisualCards.stepLine(v, id),
                color = chrome.textHi,
                style = MaterialTheme.typography.bodySmall,
            )
        }
    }
}

/**
 * A quiz, one question at a time (2026-12-12). It is marked here from the answer number the PC
 * checked; nothing about the taps is kept or sent. One tap per question, then the line under the
 * choices says whether it was right ([VisualCards.quizLine]).
 */
@Composable
private fun QuizBody(v: VisualCards.Quiz) {
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    var at by remember(v) { mutableIntStateOf(0) }
    var picked by remember(v) { mutableIntStateOf(-1) }
    var right by remember(v) { mutableIntStateOf(0) }
    var done by remember(v) { mutableStateOf(false) }
    val total = v.questions.size
    if (done) {
        Text(
            VisualCards.fill("score", right, total),
            color = chrome.textHi,
            style = MaterialTheme.typography.bodyLarge,
            modifier = Modifier.liveStatus(),
        )
        Quiet(VisualCards.word("try_again")) {
            at = 0; picked = -1; right = 0; done = false
        }
    } else {
        val q = v.questions[at]
        Text(VisualCards.fill("question_of", at + 1, total), color = chrome.textLo, style = MaterialTheme.typography.labelSmall)
        Text(q.question, color = chrome.textHi, style = MaterialTheme.typography.bodyLarge)
        if (picked == -1) {
            Text(VisualCards.word("pick_an_answer"), color = chrome.textLo, style = MaterialTheme.typography.labelSmall)
        }
        Gap(4)
        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            q.choices.forEachIndexed { i, choice ->
                val marks = buildList {
                    if (picked != -1 && i == picked) add(VisualCards.word("your_answer"))
                    if (picked != -1 && i == q.answer) add(VisualCards.word("right_answer"))
                }
                val label = if (marks.isEmpty()) choice else "$choice (${marks.joinToString(", ")})"
                val isRight = picked != -1 && i == q.answer
                Text(
                    label,
                    color = chrome.textHi,
                    style = MaterialTheme.typography.bodyMedium,
                    modifier = Modifier
                        .fillMaxWidth()
                        .border(
                            if (isRight) 2.dp else 1.dp,
                            if (isRight || i == picked) accent else chrome.hairlineStrong,
                            RoundedCornerShape(8.dp),
                        )
                        .pressable(enabled = picked == -1) {
                            picked = i
                            if (i == q.answer) right += 1
                        }
                        .padding(horizontal = 12.dp, vertical = 10.dp),
                )
            }
        }
        if (picked != -1) {
            Gap(4)
            Text(
                VisualCards.quizLine(q, picked),
                color = chrome.textHi,
                style = MaterialTheme.typography.bodyMedium,
                modifier = Modifier.liveStatus(),
            )
        }
        val last = at == total - 1
        Quiet(VisualCards.word(if (last) "see_score" else "next_question"), enabled = picked != -1) {
            if (last) done = true else { at += 1; picked = -1 }
        }
    }
    Text(VisualCards.word("not_saved"), color = chrome.textLo, style = MaterialTheme.typography.labelSmall)
}

/** A step-by-step guide, one step at a time, with the whole list one tap away (2026-12-12). */
@Composable
private fun StepsBody(v: VisualCards.Steps) {
    val chrome = LocalChrome.current
    var at by remember(v) { mutableIntStateOf(0) }
    var showAll by remember(v) { mutableStateOf(false) }
    val total = v.steps.size
    val step = v.steps[at]
    Text(VisualCards.fill("step_of", at + 1, total), color = chrome.textLo, style = MaterialTheme.typography.labelSmall)
    Column(Modifier.liveStatus()) {
        Text(step.text, color = chrome.textHi, style = MaterialTheme.typography.bodyLarge)
        if (step.detail.isNotEmpty()) {
            Text(step.detail, color = chrome.textMid, style = MaterialTheme.typography.bodySmall)
        }
    }
    Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        Quiet(VisualCards.word("previous_step"), enabled = at > 0) { at = max(0, at - 1) }
        Quiet(VisualCards.word("next_step"), enabled = at < total - 1) { at = min(total - 1, at + 1) }
        Quiet(VisualCards.word("all_steps")) { showAll = !showAll }
    }
    if (showAll) {
        v.steps.forEachIndexed { i, st ->
            Text(
                "${i + 1}. " + VisualCards.stepWords(st),
                color = chrome.textHi,
                style = MaterialTheme.typography.bodySmall,
            )
        }
    }
}

private fun DrawScope.arrowTip(tip: Offset, from: Offset, colour: Color) {
    val dx = tip.x - from.x
    val dy = tip.y - from.y
    val len = kotlin.math.sqrt(dx * dx + dy * dy).coerceAtLeast(1f)
    val ux = dx / len
    val uy = dy / len
    val s = 7.dp.toPx()
    val p = Path().apply {
        moveTo(tip.x, tip.y)
        lineTo(tip.x - ux * s - uy * s / 2, tip.y - uy * s + ux * s / 2)
        lineTo(tip.x - ux * s + uy * s / 2, tip.y - uy * s - ux * s / 2)
        close()
    }
    drawPath(p, colour)
}

/** The product list: the names open the page, the sort buttons reorder here. */
@Composable
private fun ProductsBody(
    v: VisualCards.Products,
    onSend: ((String) -> Unit)?,
    onCloud: ((String) -> Unit)?,
) {
    val chrome = LocalChrome.current
    val uris = LocalUriHandler.current
    var how by remember(v) { mutableStateOf("own_order") }
    val orders = buildList {
        add("own_order")
        if (v.items.count { it.price != null } > 1) add("cheapest")
        if (v.items.count { it.rating != null } > 1) add("best_rated")
    }
    if (orders.size > 1) {
        Row(Modifier.horizontalScroll(rememberScrollState()), verticalAlignment = Alignment.CenterVertically) {
            Text(VisualCards.PRODUCT_WORDS.getValue("sort_by"), color = chrome.textLo,
                style = MaterialTheme.typography.labelSmall)
            orders.forEach { o ->
                val words = VisualCards.PRODUCT_WORDS.getValue(o)
                Quiet(if (o == how) "● $words" else words) { how = o }
            }
        }
    }
    VisualCards.sortProducts(v.items, how).forEachIndexed { i, item ->
        Gap(10)
        Row(Modifier.fillMaxWidth()) {
            val picture = remember(item.image) { pictureOf(item.image) }
            Column(Modifier.weight(1f)) {
                Text(
                    "${i + 1}. ${item.name}",
                    color = LocalAccent.current,
                    style = MaterialTheme.typography.bodyMedium,
                    modifier = Modifier.clickable(role = Role.Button) {
                        runCatching { uris.openUri(item.url) }
                    },
                )
                val facts = listOfNotNull(
                    if (item.ad) VisualCards.PRODUCT_WORDS.getValue("ad") else null,
                    item.priceWords.ifEmpty { null },
                    VisualCards.starWords(item).ifEmpty { null },
                    item.site,
                )
                Text(facts.joinToString(" \u00b7 "), color = chrome.textLo,
                    style = MaterialTheme.typography.labelSmall)
                if (item.why.isNotEmpty()) {
                    Text(item.why, color = chrome.textMid, style = MaterialTheme.typography.bodySmall)
                }
            }
            if (picture != null) {
                Image(picture, contentDescription = null, modifier = Modifier.padding(start = 8.dp).size(64.dp))
            }
        }
    }
    if (onSend != null && v.next.isNotEmpty()) {
        Gap(10)
        Text(VisualCards.PRODUCT_WORDS.getValue("next"), color = chrome.textLo,
            style = MaterialTheme.typography.labelSmall)
        v.next.forEach { words -> Secondary(words, Modifier.fillMaxWidth()) { onSend(words) } }
    }
    if (onCloud != null && v.cloud.isNotEmpty()) {
        Gap(6)
        Secondary(VisualCards.PRODUCT_WORDS.getValue("ask_cloud"), Modifier.fillMaxWidth()) { onCloud(v.cloud) }
    }
    Gap(8)
    Text(v.note, color = chrome.textLo, style = MaterialTheme.typography.labelSmall)
}

/** The picture the PC sent, decoded; null for none or anything unreadable. */
private fun pictureOf(data: String): ImageBitmap? {
    val encoded = data.substringAfter(";base64,", "")
    if (encoded.isEmpty()) return null
    return runCatching {
        val bytes = Base64.decode(encoded, Base64.DEFAULT)
        BitmapFactory.decodeByteArray(bytes, 0, bytes.size)?.asImageBitmap()
    }.getOrNull()
}

