package com.jarvis.client.ui.screens

import android.Manifest
import android.content.Intent
import android.net.Uri
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.jarvis.client.FaceState
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.LinkState
import com.jarvis.client.data.FloatingIconSize
import com.jarvis.client.face.Bindings
import com.jarvis.client.face.CouncilFace
import com.jarvis.client.face.CritterFace
import com.jarvis.client.face.ExtrasNow
import com.jarvis.client.face.Face
import com.jarvis.client.face.FaceStill
import com.jarvis.client.face.FaceView
import com.jarvis.client.face.Faces
import com.jarvis.client.face.Look
import com.jarvis.client.face.OWN_ITEM
import com.jarvis.client.face.RedPanda
import com.jarvis.client.face.SceneStage
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.FaceStudio
import com.jarvis.client.platform.MusicEar
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.parts.pressable
import com.jarvis.client.ui.theme.LocalAccent
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.ui.theme.LocalRadii
import java.time.LocalDate
import java.time.format.DateTimeFormatter
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * The Face studio (the owner, 2026-12-22: "a reworked easy to navigate UI
 * screen on both"): the face as it is now stays at the top, and eight tabs
 * under it - the desktop's own ([FaceStudio.TABS]), with the PC's words.
 *
 * A change shows on the picture at once, because the picture is the same face
 * Home draws. There is no card: this is only how the face looks. Colours, the
 * palette and the animal options stay in Appearance, one tap away.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun FaceStudioScreen(
    face: Face,
    bindings: Bindings,
    glow: Float,
    calmMotion: Boolean,
    stillMotion: Boolean,
    onPickFace: (Face) -> Unit,
    onOpenColours: () -> Unit,
    onBack: () -> Unit,
    modifier: Modifier = Modifier,
    faceVoiceOffer: (@Composable () -> Unit)? = null,
) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    val link by JarvisRuntime.link.collectAsState()
    val stale by JarvisRuntime.stale.collectAsState()
    val shared by JarvisRuntime.appearance.animal.collectAsState()
    val canAct = link == LinkState.CONNECTED && !stale
    var tab by rememberSaveable { mutableStateOf("face") }
    var state by remember { mutableStateOf(FaceState.IDLE) }
    var view by remember { mutableStateOf<FaceStudio.View?>(null) }
    var trouble by remember { mutableStateOf<String?>(null) }
    var said by remember { mutableStateOf<String?>(null) }
    var undo by remember { mutableStateOf<Pair<String, Any>?>(null) }
    var busy by remember { mutableStateOf(false) }

    // Again whenever something changed it from outside: the desktop, or asking Atlas.
    LaunchedEffect(shared?.extras, canAct) {
        when (val r = JarvisRuntime.faceStudio()) {
            is ApiResult.Ok -> {
                view = FaceStudio.parse(r.value)
                trouble = if (view == null) FaceStudio.MISSING else null
            }
            is ApiResult.Failed -> if (view == null) trouble = FaceStudio.replyLine(r)
        }
    }

    // The orb and music tabs are for some faces only; until the PC has answered, only the characters are offered them.
    val tabs = view?.tabs(face.id) ?: FaceStudio.TABS.filter { it.id !in FaceStudio.SOME_FACES || face is CouncilFace }
    LaunchedEffect(tabs, tab) { if (tabs.none { it.id == tab }) tab = "face" }

    fun send(id: String, value: Any, back: Any? = null) {
        if (busy) return
        busy = true
        scope.launch {
            try {
                val (line, now) = JarvisRuntime.setFaceStudio(id, value)
                said = line
                undo = if (now != null && back != null) id to back else null
                if (now != null) view = now
            } finally {
                busy = false
            }
        }
    }

    // The phone's own sound is under Android's microphone permission. Moving to music starts
    // switched on, so nothing asks for that by itself: only this switch, touched, or "Allow".
    var hears by remember { mutableStateOf(MusicEar.look()) }
    val askToHear = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { hears = MusicEar.look() }

    val hangClosed by JarvisRuntime.settings.hangClosed.collectAsState()

    fun set(o: FaceStudio.Option, value: Any) {
        // Back on this phone. When the shared choice is already on there is nothing to tell the PC.
        if (o.id == "hang" && value == true && hangClosed) {
            JarvisRuntime.settings.setHangClosed(false)
            if (view?.option("hang")?.on == true) {
                said = "Back. It shows once you leave Atlas."
                undo = null
                return
            }
        }
        if (o.id == "music_phone" && value == true && !hears) askToHear.launch(Manifest.permission.RECORD_AUDIO)
        send(o.id, value, o.value)
    }

    Column(modifier.fillMaxSize()) {
        TopBar(title = FaceStudio.TITLE, onBack = onBack, subtitle = "The same on your phone and PC")

        // ---- the face, as it is now ----
        Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Box(Modifier.size(164.dp).clip(LocalRadii.current.shellShape).background(chrome.well)) {
                    FaceView(
                        state = state, face = face, bindings = bindings, notches = 0, modifier = Modifier.fillMaxSize(),
                        background = chrome.well, glow = glow, calmMotion = calmMotion, stillMotion = stillMotion,
                        // A picker: the picture is the face named beside it, with no goodbye first.
                        switchAtOnce = true,
                    )
                }
                Spacer(Modifier.size(12.dp))
                Column(Modifier.weight(1f)) {
                    Text(face.name, style = MaterialTheme.typography.titleMedium, color = chrome.textHi)
                    val why = view?.let(FaceStudio::whyLine).orEmpty()
                    if (why.isNotEmpty() && face is CritterFace) Text(why, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                    Gap(6)
                    Quiet("See it: ${STATES.first { it.first == state }.second}", onClick = {
                        state = STATES[(STATES.indexOfFirst { it.first == state } + 1) % STATES.size].first
                    })
                    if (face is CritterFace) Quiet("Do a trick", onClick = { state = FaceState.IDLE; ExtrasNow.trick() })
                }
            }
            val ask = ExtrasNow.doc?.ask
            if (ask != null && shared != null) {
                Gap(6)
                Text(ask, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    Quiet("Yes", enabled = canAct && !busy, onClick = { send("answer", true) })
                    Quiet("No", enabled = !busy, onClick = { send("answer", false) })
                }
            }
            said?.let { line ->
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Text(line, style = MaterialTheme.typography.bodySmall, color = chrome.textMid, modifier = Modifier.weight(1f, fill = false).liveStatus())
                    undo?.let { (id, back) -> Quiet("Undo", enabled = !busy, onClick = { send(id, back) }) }
                }
            }
        }

        // ---- the four tabs, and under Look and More a second row ----
        // Wrapping rows, so nothing is ever off the side of the screen.
        val group = tabs.firstOrNull { it.id == tab }?.group ?: "face"
        FlowRow(Modifier.fillMaxWidth().padding(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            FaceStudio.groups(tabs).forEach { (id, label) ->
                Chip(label, id == group, Role.Tab) { if (id != group) tab = tabs.first { it.group == id }.id }
            }
        }
        val parts = tabs.filter { it.group == group }
        if (parts.size > 1) {
            FlowRow(Modifier.fillMaxWidth().padding(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                parts.forEach { t -> Chip(t.label, t.id == tab, Role.Tab) { tab = t.id } }
            }
        }
        Gap(6)

        // Each tab opens at its own top.
        key(tab) {
            Column(
                Modifier.weight(1f).fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp).padding(bottom = 32.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                val v = view
                val t = tabs.firstOrNull { it.id == tab } ?: tabs.first()
                when {
                    t.id == "face" -> FaceTab(face, bindings, onPickFace, onOpenColours, faceVoiceOffer)
                    v == null -> Text(trouble ?: "Asking your PC...", style = MaterialTheme.typography.bodyMedium, color = chrome.textMid)
                    else -> {
                        val rows = Rows(v, canAct, busy, ::set)
                        t.pictures?.let { id -> v.option(id)?.let { Pictures(v, it, face, bindings, rows) } }
                        t.also.forEach { id -> v.option(id)?.let { rows.One(it) } }
                        t.sections.forEach { id ->
                            val s = v.sections.firstOrNull { it.id == id } ?: return@forEach
                            Heading(s.title, s.detail)
                            if (id == "holidays") {
                                Holidays(v, face, bindings, rows)
                            } else {
                                v.of(id).filter { it.suits(face.id) }.forEach { rows.One(FaceStudio.shownHere(it, hangClosed)) }
                            }
                            if (id == "music" && !hears && v.option("music_phone")?.on == true) {
                                Text(
                                    "Android has not let Atlas hear this phone's own sound yet, so nothing moves to music here. It asks about the microphone, " +
                                        "because that is the permission it keeps this under. The microphone stays off.",
                                    style = MaterialTheme.typography.bodySmall, color = chrome.textMid,
                                )
                                Quiet("Allow", onClick = { askToHear.launch(Manifest.permission.RECORD_AUDIO) })
                            }
                            if (id == "hang") OnThisPhone(v, busy) { send("away_minutes", it) }
                        }
                        if (t.id == "extras") {
                            Heading("All of it", "Your birthday is kept either way.")
                            Secondary("Just the face, no extras", enabled = !busy, modifier = Modifier.fillMaxWidth(), onClick = { send("reset", "plain") })
                            Secondary("Back to how it came", enabled = canAct && !busy, modifier = Modifier.fillMaxWidth(), onClick = { send("reset", "default") })
                        }
                        Text("Or ask Atlas: ${t.say}", style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                    }
                }
            }
        }
    }
}

private val STATES = listOf(
    FaceState.IDLE to "resting", FaceState.LISTENING to "listening", FaceState.THINKING to "thinking",
    FaceState.SPEAKING to "talking", FaceState.APPROVAL to "waiting for yes", FaceState.STANDBY to "asleep",
)

@Composable
private fun Heading(title: String, detail: String) {
    val chrome = LocalChrome.current
    Column(Modifier.padding(top = 8.dp)) {
        Text(title, style = MaterialTheme.typography.titleMedium, color = chrome.textHi, modifier = Modifier.semantics { heading() })
        if (detail.isNotBlank()) Text(detail, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
    }
}

/** A chip as wide as its words: a tab, or one choice. The touch area is 48 dp whatever the words. */
@Composable
private fun Chip(label: String, on: Boolean, role: Role, enabled: Boolean = true, onClick: () -> Unit) {
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    Box(
        Modifier
            .heightIn(min = 48.dp)
            .semantics { selected = on }
            .pressable(enabled = enabled, role = role, onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            label,
            style = MaterialTheme.typography.labelLarge,
            color = if (on) chrome.surface0 else if (enabled) chrome.textMid else chrome.textLo,
            modifier = Modifier.clip(LocalRadii.current.chipShape).background(if (on) accent else chrome.surface2).padding(horizontal = 14.dp, vertical = 9.dp),
        )
    }
}

/** One colour to pick, as itself; its name is for TalkBack. */
@Composable
private fun Swatch(c: FaceStudio.Choice, on: Boolean, enabled: Boolean, onClick: () -> Unit) {
    val colour = remember(c.swatch) { Color(0xFF000000 or (c.swatch!!.drop(1).toLong(16))) }
    Box(
        Modifier.size(52.dp).semantics { selected = on; contentDescription = c.label }
            .pressable(enabled = enabled, role = Role.RadioButton, onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        Box(
            Modifier.size(44.dp).border(if (on) 3.dp else 0.dp, if (on) LocalAccent.current else Color.Transparent, CircleShape)
                .padding(6.dp).clip(CircleShape).background(colour).alpha(if (enabled) 1f else 0.5f),
        )
    }
}

// ---------------------------------------------------------------- the face tab

@Composable
private fun FaceTab(face: Face, bindings: Bindings, onPickFace: (Face) -> Unit, onOpenColours: () -> Unit, voiceOffer: (@Composable () -> Unit)?) {
    var more by rememberSaveable { mutableStateOf(false) }
    voiceOffer?.invoke()
    val shown = Faces.shown(face.id, more)
    // The characters and the animals first: only they wear things and have places.
    val (critters, others) = shown.partition { it is CritterFace }
    val (people, animals) = critters.partition { it is CouncilFace }
    listOf(
        Triple("Animals and the robot", "They wear things, have places of their own, and know tricks.", animals),
        Triple("Characters", "Keepers, heroes and legends. They can do all that too, and hold an orb if you like.", people),
        Triple("The classic faces", "", others),
    ).forEach { (title, detail, list) ->
        if (list.isEmpty()) return@forEach
        Heading(title, detail)
        Grid(list) { f -> FaceSpecimen(face = f, bindings = bindings, isSelected = f.id == face.id, onClick = { onPickFace(f) }) }
    }
    val extra = Faces.extraCount(face.id)
    if (extra > 0) Quiet(Faces.moreFacesWords(extra, more), onClick = { more = !more })
    Secondary("Colours, palette and animal options", modifier = Modifier.fillMaxWidth(), onClick = onOpenColours)
}

@Composable
private fun <T> Grid(list: List<T>, cell: @Composable (T) -> Unit) {
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        list.chunked(3).forEach { row ->
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                row.forEach { Box(Modifier.weight(1f)) { cell(it) } }
                repeat(3 - row.size) { Spacer(Modifier.weight(1f)) }
            }
        }
    }
}

// ------------------------------------------------------------- small pictures

/** One tile: a picture, its name, and whether it is the one in use. */
@Composable
private fun Tile(label: String, on: Boolean, enabled: Boolean, switch: Boolean, onClick: () -> Unit, picture: @Composable () -> Unit) {
    val chrome = LocalChrome.current
    val radii = LocalRadii.current
    val accent = LocalAccent.current
    Column(
        Modifier
            .fillMaxWidth()
            .semantics { if (switch) stateDescription = if (on) "On" else "Off" else selected = on }
            .clip(radii.controlShape)
            .border(if (on) 2.dp else 1.dp, if (on) accent else chrome.hairline, radii.controlShape)
            .pressable(enabled = enabled, role = if (switch) Role.Switch else Role.RadioButton, onClick = onClick)
            .padding(6.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Box(
            Modifier.fillMaxWidth().aspectRatio(1f).clip(radii.insetShape).background(chrome.well)
                .alpha(if (switch && !on) 0.35f else 1f).clearAndSetSemantics { },
        ) { picture() }
        Gap(4)
        Text(
            if (switch) "$label · ${if (on) "on" else "off"}" else label,
            style = MaterialTheme.typography.labelMedium, color = if (on) chrome.textHi else chrome.textMid,
            textAlign = TextAlign.Center, maxLines = 3, overflow = TextOverflow.Ellipsis,
        )
    }
}

/** This animal, dressed as [look] says: one still picture. */
@Composable
private fun Dressed(face: CritterFace, bindings: Bindings, look: Look) {
    val ground = LocalChrome.current.well
    val still = remember(face, bindings, look) { FaceStill(face, bindings, look) }
    // Its shader is built in the background; the picture is drawn again until it is there.
    var again by remember(still) { mutableIntStateOf(0) }
    LaunchedEffect(still) {
        for (ms in longArrayOf(300, 900, 2_000, 4_000, 8_000)) { delay(ms); again++ }
    }
    Canvas(Modifier.fillMaxSize()) {
        again
        with(still) { draw(ground) }
    }
}

/** A place on its own: the animal would hide it. */
@Composable
private fun PlacePicture(place: String) {
    val picture by produceState<ImageBitmap?>(null, place) {
        var waited = 0
        while (!SceneStage.ready && waited++ < 50) delay(100)
        value = withContext(Dispatchers.Default) {
            runCatching { SceneStage.placePicture(place, 240)?.asImageBitmap() }.getOrNull()
        }
    }
    picture?.let { Image(it, contentDescription = null, modifier = Modifier.fillMaxSize(), contentScale = ContentScale.Crop) }
}

@Composable
private fun Pictures(v: FaceStudio.View, o: FaceStudio.Option, face: Face, bindings: Bindings, rows: Rows) {
    val chrome = LocalChrome.current
    if (o.detail.isNotBlank()) Text(o.detail, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
    if (face !is CritterFace) {
        Text(
            "Only the animals, the robot and the characters can wear things and have places. This is how it " +
                "looks on the red panda; pick one of them under Face to use it.",
            style = MaterialTheme.typography.bodySmall, color = chrome.warnInk,
        )
    }
    val animal = face as? CritterFace ?: RedPanda
    val now = ExtrasNow.doc
    val home = ExtrasNow.facts?.home?.get(animal.id) ?: ""
    Grid(o.choices) { c ->
        Tile(FaceStudio.choiceLabel(v, o, c, animal.id), o.picked == c.id, rows.ready(o.id, c.id), false, { rows.set(o, c.id) }) {
            if (o.id == "place") {
                val place = when (c.id) {
                    "home" -> home
                    "atlas" -> now?.place?.let { if (it == "home") home else it } ?: ""
                    "none" -> ""
                    else -> c.id
                }
                if (place.isNotEmpty() && place != "none") PlacePicture(place)
            } else {
                Dressed(animal, bindings, Look(item = when (c.id) { "own" -> OWN_ITEM[animal.id] ?: ""; "none", "atlas" -> ""; else -> c.id }))
            }
        }
    }
}

@Composable
private fun Holidays(v: FaceStudio.View, face: Face, bindings: Bindings, rows: Rows) {
    val all = v.option("holidays") ?: return
    if (face !is CritterFace) {
        Text(
            "Only the animals, the robot and the characters dress up. These pictures are the red panda.",
            style = MaterialTheme.typography.bodySmall, color = LocalChrome.current.warnInk,
        )
    }
    rows.One(all)
    Text("Press one to turn it off or on.", style = MaterialTheme.typography.bodySmall, color = LocalChrome.current.textMid)
    val animal = face as? CritterFace ?: RedPanda
    val day = remember { DateTimeFormatter.ofPattern("d MMM") }
    Grid(v.of("holidays").filter { it.id != "holidays" }) { o ->
        val id = o.id.removePrefix("hol_")
        val date = if (all.on) FaceStudio.nextDay(v, id)?.let { runCatching { LocalDate.parse(it).format(day) }.getOrNull() } else null
        Tile(o.label + (date?.let { ", $it" } ?: ""), o.on, rows.ready(o.id, !o.on), true, { rows.set(o, !o.on) }) {
            Dressed(animal, bindings, Look(hol = id, item = ExtrasNow.facts?.wear?.get(id) ?: ""))
        }
    }
}

// ----------------------------------------------------------------- the options

/** Draws any option the PC lists: a switch, a choice or a day. */
private class Rows(private val v: FaceStudio.View, private val canAct: Boolean, private val busy: Boolean, val set: (FaceStudio.Option, Any) -> Unit) {
    fun ready(id: String, value: Any) = !busy && (canAct || !FaceStudio.waitsForLink(id, value))

    @OptIn(ExperimentalLayoutApi::class)
    @Composable
    fun One(o: FaceStudio.Option) {
        val chrome = LocalChrome.current
        if (o.kind == "switch") {
            SwitchRow(title = o.label, detail = o.detail.ifBlank { null }, checked = o.on, onChange = { set(o, it) }, enabled = ready(o.id, !o.on))
            return
        }
        Column(Modifier.fillMaxWidth()) {
            Text(o.label, style = MaterialTheme.typography.bodyLarge, color = chrome.textHi)
            if (o.detail.isNotBlank()) Text(o.detail, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            if (o.kind == "day") {
                Day(o)
            } else {
                val (colours, words) = o.choices.partition { it.swatch != null }
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    words.forEach { c -> Chip(c.label, o.picked == c.id, Role.RadioButton, ready(o.id, c.id)) { set(o, c.id) } }
                }
                // Skin, in two steps: the shade, then warm, neutral or cool.
                if (colours.isNotEmpty()) {
                    Text("Shade, light to deep", style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                    val depth = FaceStudio.skinParts(o.picked)?.first
                    FlowRow(maxItemsInEachRow = 5) {
                        FaceStudio.skinShades(o).forEach { c -> Swatch(c, FaceStudio.skinParts(c.id)?.first == depth, ready(o.id, c.id)) { set(o, c.id) } }
                    }
                    val undertones = FaceStudio.skinUndertones(o)
                    if (undertones.isNotEmpty()) {
                        Text("Then warm, neutral or cool", style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            undertones.forEach { c -> Chip(c.label, o.picked == c.id, Role.RadioButton, ready(o.id, c.id)) { set(o, c.id) } }
                        }
                    }
                }
            }
        }
    }

    /** A month, then a day in it. Never a year. */
    @OptIn(ExperimentalLayoutApi::class)
    @Composable
    private fun Day(o: FaceStudio.Option) {
        var picking by remember { mutableStateOf(false) }
        var month by remember { mutableIntStateOf(0) }
        val ok = !busy && canAct
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
            Text(FaceStudio.dayWords(o.picked).ifEmpty { "Not set" }, style = MaterialTheme.typography.bodyMedium, color = LocalChrome.current.textHi)
            Quiet(if (picking) "Cancel" else if (o.picked.isEmpty()) "Set it" else "Change", onClick = { picking = !picking; month = 0 })
            if (o.picked.isNotEmpty()) Quiet("Clear", enabled = ok, onClick = { set(o, "") })
        }
        if (picking) {
            FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                if (month == 0) {
                    FaceStudio.MONTHS.forEachIndexed { i, name -> Chip(name, false, Role.Button) { month = i + 1 } }
                } else {
                    (1..FaceStudio.daysIn(month)).forEach { d ->
                        Chip("$d", false, Role.Button, ok) { picking = false; set(o, FaceStudio.day(month, d)) }
                    }
                }
            }
        }
    }
}

/** What only this phone can answer about hanging out: Android's permission, its size, and calling it back. */
@Composable
private fun OnThisPhone(v: FaceStudio.View, busy: Boolean, onAway: (Int) -> Unit) {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    val settings = JarvisRuntime.settings
    val size by settings.floatingIconSize.collectAsState()
    val seen by JarvisRuntime.inSight.collectAsState()
    val allowed = remember(seen, v) { Settings.canDrawOverlays(context) }
    val hang = v.option("hang")?.on == true
    if (ExtrasNow.away()) {
        Quiet("Come back", enabled = !busy, onClick = { onAway(0) })
    } else if (hang) {
        Quiet("Go away for an hour", enabled = !busy, onClick = { onAway(60) })
    }
    Heading("On this phone", "")
    if (hang && !allowed) {
        Text(
            "Android asks first before an app may show over others. Tap the button, find Atlas in the list, and " +
                "turn on \"Allow display over other apps\". Then come back here.",
            style = MaterialTheme.typography.bodySmall, color = chrome.textMid,
        )
        Secondary("Let Atlas show over other apps", modifier = Modifier.fillMaxWidth(), onClick = {
            val ask = Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.parse("package:${context.packageName}"))
            runCatching { context.startActivity(ask) }.onFailure {
                runCatching { context.startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION)) }
            }
        })
    }
    Text("Size over other apps", style = MaterialTheme.typography.bodyLarge, color = chrome.textHi)
    Choices(options = FloatingIconSize.entries, isSelected = { it == size }, label = { it.label }, onPick = { settings.setFloatingIconSize(it) })
    Text(
        "It steps aside for full-screen apps and while Atlas itself is open. It can be seen in a screen recording, " +
            "or when you share your whole screen in a call: Android does not tell apps about those.",
        style = MaterialTheme.typography.bodySmall, color = chrome.textMid,
    )
}
