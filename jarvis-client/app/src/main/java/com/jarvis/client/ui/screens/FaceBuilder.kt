package com.jarvis.client.ui.screens

import android.graphics.BitmapFactory
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Slider
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.FilterQuality
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import com.jarvis.client.net.FaceStudio
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.pressable
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.ui.theme.LocalRadii
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/**
 * "Build your own" in the Face studio (the owner, 2026-12-24, "Build it into
 * Atlas"): the desktop's builder(), on a phone. Every part, word and colour
 * comes from the PC (jarvis_face_made.py), so a part added there appears here;
 * only its picture has to be in assets/made. A part this one can't have says
 * why when it is pressed.
 *
 * What differs from the desktop is room: one colour is open at a time, and
 * "Any color" is three sliders, since Android has no colour picker of its own.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun Builder(
    v: FaceStudio.View, m: FaceStudio.Maker, worn: Boolean, part: String, ready: Boolean,
    onPart: (String) -> Unit, set: (FaceStudio.Option, Any) -> Unit, send: (String, Any) -> Unit, onUse: () -> Unit, say: (String) -> Unit,
) {
    val chrome = LocalChrome.current
    val s = m.sections.firstOrNull { it.id == part } ?: m.sections.first()
    Text(m.about, style = MaterialTheme.typography.bodyMedium, color = chrome.textMid)
    if (!worn) Secondary("Use this one", enabled = ready, modifier = Modifier.fillMaxWidth(), onClick = onUse)
    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Quiet("Surprise me", enabled = ready, onClick = { send("made", "surprise") })
        Quiet("New outfit", enabled = ready, onClick = { send("made", "outfit") })
        Quiet("New colors", enabled = ready, onClick = { send("made", "colors") })
        Quiet("Back a step", enabled = ready && m.back, onClick = { send("made", "back") })
        Quiet("Forward", enabled = ready && m.again, onClick = { send("made", "again") })
    }
    FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        m.sections.forEach { x -> Chip(x.title, x.id == s.id, Role.Tab) { onPart(x.id) } }
    }
    if (s.detail.isNotBlank()) Text(s.detail, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
    when (s.id) {
        "made_start" -> {
            Grid(m.ready.withIndex().toList(), columns = 4) { (i, name) ->
                Tile(name, m.name == name, ready, false, { send("made_ready", name) }) { Cell("ready", i, m.ready.size) }
            }
            Secondary("Start plain", enabled = ready, modifier = Modifier.fillMaxWidth(), onClick = { send("made", "new") })
        }
        "made_saved" -> Saved(m, ready, send)
        else -> {
            if (s.id == "made_color") Sets(m, ready) { send("made_set", it) }
            var open by rememberSaveable(s.id) { mutableStateOf("") }
            v.of(s.id).forEach { o ->
                when {
                    o.kind == "color" -> Colour(o, ready, open == o.id, { open = if (open == o.id) "" else o.id }) { set(o, it) }
                    o.kind == "slider" -> Amount(o, ready) { set(o, it) }
                    o.pics != null -> Strip(o, ready, say) { set(o, it) }
                    o.kind == "choice" -> Column(Modifier.fillMaxWidth()) {
                        Name(o)
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            o.choices.forEach { c -> Chip(c.label, o.picked == c.id, Role.RadioButton, ready) { set(o, c.id) } }
                        }
                    }
                }
            }
        }
    }
    Text("Or ask Atlas: ${s.say}", style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
}

@Composable
private fun Name(o: FaceStudio.Option) {
    val chrome = LocalChrome.current
    Text(o.label, style = MaterialTheme.typography.bodyLarge, color = chrome.textHi)
    if (o.detail.isNotBlank()) Text(o.detail, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
}

/** A choice of a part, by its picture. */
@Composable
private fun Strip(o: FaceStudio.Option, ready: Boolean, say: (String) -> Unit, onPick: (String) -> Unit) {
    Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Name(o)
        Grid(o.choices.withIndex().toList(), columns = 4) { (i, c) ->
            Box(Modifier.semantics { if (c.off != null) contentDescription = "${c.label}. ${c.off}" }) {
                Tile(c.label, o.picked == c.id, ready || c.off != null, false, { c.off?.let(say) ?: onPick(c.id) }) {
                    Cell(o.pics!!, i, o.choices.size, dim = c.off != null)
                }
            }
        }
    }
}

/** One picture out of a strip of them (assets/made, one to a choice, in the PC's order). */
@Composable
private fun Cell(strip: String, at: Int, of: Int, dim: Boolean = false) {
    val assets = LocalContext.current.applicationContext.assets
    val all by produceState<ImageBitmap?>(null, strip) {
        value = withContext(Dispatchers.IO) { Strips.of(strip) { assets.open("made/$it.webp").use(BitmapFactory::decodeStream)?.asImageBitmap() } }
    }
    val picture = all ?: return
    Canvas(Modifier.fillMaxSize()) {
        val w = picture.width / of
        drawImage(
            picture, IntOffset(w * at, 0), IntSize(w, picture.height), IntOffset.Zero, IntSize(size.width.toInt(), size.height.toInt()),
            alpha = if (dim) 0.3f else 1f, filterQuality = FilterQuality.Medium,
        )
    }
}

/** The strips on screen now and the few before them: about 1 MB each, one read for all of a strip's tiles. */
private object Strips {
    private val kept = object : LinkedHashMap<String, ImageBitmap?>(8, 0.75f, true) {
        override fun removeEldestEntry(eldest: MutableMap.MutableEntry<String, ImageBitmap?>?) = size > 4
    }

    @Synchronized
    fun of(name: String, read: (String) -> ImageBitmap?): ImageBitmap? =
        if (name in kept) kept[name] else runCatching { read(name) }.getOrNull().also { kept[name] = it }
}

private fun colourOf(hex: String) = Color(0xFF000000 or hex.drop(1).toLong(16))

/** A few colours side by side: a set that goes together, or a saved one's own. */
@Composable
private fun Dots(colors: List<String>, modifier: Modifier = Modifier) {
    Row(modifier.clip(LocalRadii.current.chipShape)) { colors.forEach { Box(Modifier.size(20.dp, 30.dp).background(colourOf(it))) } }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Sets(m: FaceStudio.Maker, ready: Boolean, onPick: (Int) -> Unit) {
    Text("Colors that go together", style = MaterialTheme.typography.bodyLarge, color = LocalChrome.current.textHi)
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        m.sets.forEachIndexed { i, set ->
            Box(
                Modifier.heightIn(min = 48.dp).semantics { contentDescription = "Colors that go together, ${i + 1}" }.pressable(enabled = ready, role = Role.Button, onClick = { onPick(i) }),
                contentAlignment = Alignment.Center,
            ) { Dots(set) }
        }
    }
}

/** One colour: what it is now, and when open the ready ones and any other. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Colour(o: FaceStudio.Option, ready: Boolean, open: Boolean, onOpen: () -> Unit, onPick: (String) -> Unit) {
    val chrome = LocalChrome.current
    val now = o.choices.firstOrNull { it.id == o.picked }?.label
    Column(Modifier.fillMaxWidth()) {
        Row(
            Modifier.fillMaxWidth().heightIn(min = 52.dp).pressable(role = Role.Button, onClick = onOpen),
            verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Box(Modifier.size(32.dp).clip(CircleShape).background(colourOf(o.picked)).border(1.dp, chrome.hairline, CircleShape))
            Text(o.label, style = MaterialTheme.typography.bodyLarge, color = chrome.textHi, modifier = Modifier.weight(1f))
            Text(if (open) "Close" else now?.replaceFirstChar(Char::uppercase) ?: "Your own color", style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        }
        if (!open) return@Column
        FlowRow(maxItemsInEachRow = 6) { o.choices.forEach { c -> Swatch(c, o.picked == c.id, ready) { onPick(c.id) } } }
        AnyColour(o, ready, onPick)
    }
}

@Composable
private fun AnyColour(o: FaceStudio.Option, ready: Boolean, onPick: (String) -> Unit) {
    var showing by remember { mutableStateOf(false) }
    Quiet(if (showing) "Hide the sliders" else "Any color", onClick = { showing = !showing })
    if (!showing) return
    val at = remember(o.picked) { FaceStudio.hsv(o.picked) }
    var h by remember(o.picked) { mutableFloatStateOf(at[0]) }
    var s by remember(o.picked) { mutableFloatStateOf(at[1]) }
    var l by remember(o.picked) { mutableFloatStateOf(at[2]) }
    val hex = FaceStudio.hex(h, s, l)
    val done = { if (hex != o.picked) onPick(hex) }
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Box(Modifier.size(56.dp).clip(LocalRadii.current.insetShape).background(colourOf(hex)))
        Column(Modifier.weight(1f)) {
            Bar("Color", h, 0f..360f, ready, { h = it }, done)
            Bar("Strength", s, 0f..1f, ready, { s = it }, done)
            Bar("Lightness", l, 0f..1f, ready, { l = it }, done)
        }
    }
}

@Composable
private fun Bar(label: String, value: Float, range: ClosedFloatingPointRange<Float>, ready: Boolean, onMove: (Float) -> Unit, onDone: () -> Unit) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text(label, style = MaterialTheme.typography.bodySmall, color = LocalChrome.current.textMid, modifier = Modifier.width(76.dp))
        Slider(value, onMove, enabled = ready, valueRange = range, onValueChangeFinished = onDone, modifier = Modifier.weight(1f).semantics { contentDescription = label })
    }
}

/** A size or a shape, from one end to the other. Sent when the finger lifts. */
@Composable
private fun Amount(o: FaceStudio.Option, ready: Boolean, onPick: (Double) -> Unit) {
    val chrome = LocalChrome.current
    var at by remember(o.amount) { mutableFloatStateOf(o.amount) }
    Column(Modifier.fillMaxWidth()) {
        Name(o)
        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            Text(o.low, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            Slider(
                at, { at = it }, enabled = ready, onValueChangeFinished = { onPick(Math.round(at * 50) / 50.0) },
                modifier = Modifier.weight(1f).semantics { contentDescription = "${o.label}: from ${o.low} to ${o.high}" },
            )
            Text(o.high, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
        }
    }
}

@Composable
private fun Saved(m: FaceStudio.Maker, ready: Boolean, send: (String, Any) -> Unit) {
    val chrome = LocalChrome.current
    var name by rememberSaveable(m.name) { mutableStateOf(m.name) }
    var sure by remember(m.saved) { mutableStateOf("") }
    Text("Save this one", style = MaterialTheme.typography.bodyLarge, color = chrome.textHi)
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        OutlinedTextField(
            value = name, onValueChange = { name = it.take(24) }, singleLine = true, placeholder = { Text("A name for it") },
            modifier = Modifier.weight(1f).semantics { contentDescription = "A name for it" },
        )
        Quiet("Save", enabled = ready, onClick = { send("made_save", name.trim()) })
    }
    if (m.saved.isEmpty()) Text("None saved yet.", style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
    m.saved.forEach { k ->
        Column(Modifier.fillMaxWidth()) {
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Column(Modifier.weight(1f)) {
                    Text(k.name, style = MaterialTheme.typography.bodyLarge, color = chrome.textHi)
                    Text(k.about, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                }
                Dots(k.colors)
            }
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
                if (k.open) Text("Open now", style = MaterialTheme.typography.bodySmall, color = chrome.textMid, modifier = Modifier.padding(end = 6.dp))
                else Quiet("Open", enabled = ready, onClick = { send("made_open", k.id) })
                Quiet(if (sure == k.id) "Delete it for good?" else "Delete", enabled = ready, onClick = { if (sure == k.id) send("made_delete", k.id) else sure = k.id })
            }
        }
    }
}
