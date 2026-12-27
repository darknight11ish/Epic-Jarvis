package com.jarvis.client.ui.approval

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import androidx.compose.ui.window.SecureFlagPolicy
import com.jarvis.client.data.AtlasLock
import com.jarvis.client.data.CheckOutcome
import com.jarvis.client.platform.AtlasLockStore
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.theme.LocalChrome
import kotlin.coroutines.resume
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext

/**
 * Atlas's own PIN or pattern screen: the question in one place
 * ([BiometricGate] and the Security settings ask it), the dialog in another
 * ([AtlasLockHost], composed once by MainActivity). Like Android's own prompt,
 * leaving Atlas cancels it.
 */
object AtlasLockPrompt {

    /** What a "choose a new one" dialog ends with. */
    class Chosen(val secret: String, val fingerprintToo: Boolean)

    sealed interface Request {
        val kind: AtlasLock.Kind

        class Verify(
            override val kind: AtlasLock.Kind,
            val title: String,
            val subtitle: String,
            val done: (CheckOutcome) -> Unit,
        ) : Request

        class Create(override val kind: AtlasLock.Kind, val done: (Chosen?) -> Unit) : Request
    }

    val request = MutableStateFlow<Request?>(null)

    /** Ask for the current PIN or pattern. */
    suspend fun verify(kind: AtlasLock.Kind, title: String, subtitle: String): CheckOutcome =
        suspendCancellableCoroutine { cont ->
            if (request.value != null) {
                cont.resume(CheckOutcome.FAILED)
                return@suspendCancellableCoroutine
            }
            var mine: Request? = null
            val asked = Request.Verify(kind, title, subtitle) { outcome ->
                if (request.compareAndSet(mine, null) && cont.isActive) cont.resume(outcome)
            }
            mine = asked
            request.value = asked
            cont.invokeOnCancellation { request.compareAndSet(asked, null) }
        }

    /** Ask for a new PIN or pattern, twice. Null when the owner backed out. */
    suspend fun create(kind: AtlasLock.Kind): Chosen? =
        suspendCancellableCoroutine { cont ->
            if (request.value != null) {
                cont.resume(null)
                return@suspendCancellableCoroutine
            }
            var mine: Request? = null
            val asked = Request.Create(kind) { chosen ->
                if (request.compareAndSet(mine, null) && cont.isActive) cont.resume(chosen)
            }
            mine = asked
            request.value = asked
            cont.invokeOnCancellation { request.compareAndSet(asked, null) }
        }

    /** Atlas went out of sight: whatever was being asked is dropped. */
    fun cancel() {
        when (val r = request.value) {
            is Request.Verify -> r.done(CheckOutcome.CANCELLED)
            is Request.Create -> r.done(null)
            null -> Unit
        }
    }
}

/** Draws the dialog while something is being asked. */
@Composable
fun AtlasLockHost() {
    val asked by AtlasLockPrompt.request.collectAsState()
    val r = asked ?: return
    key(r) {
        Dialog(
            onDismissRequest = { AtlasLockPrompt.cancel() },
            // Never in a screenshot, a recording or the recent-apps picture.
            properties = DialogProperties(
                securePolicy = SecureFlagPolicy.SecureOn,
                dismissOnClickOutside = false,
            ),
        ) {
            Surface(color = LocalChrome.current.surface0, shape = RoundedCornerShape(24.dp)) {
                Column(
                    Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(20.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                ) {
                    when (r) {
                        is AtlasLockPrompt.Request.Verify -> VerifyPane(r)
                        is AtlasLockPrompt.Request.Create -> CreatePane(r)
                    }
                }
            }
        }
    }
}

@Composable
private fun VerifyPane(r: AtlasLockPrompt.Request.Verify) {
    val chrome = LocalChrome.current
    val context = LocalContext.current
    val store = remember { AtlasLockStore(context) }
    val scope = rememberCoroutineScope()
    var checking by remember { mutableStateOf(false) }
    var lockedOut by remember { mutableStateOf(store.lockedOut()) }
    var said by remember { mutableStateOf<String?>(null) }
    var waitLeft by remember { mutableLongStateOf(store.waitLeft()) }
    var forgot by remember { mutableStateOf(false) }

    LaunchedEffect(waitLeft > 0) {
        while (waitLeft > 0) {
            delay(1000)
            waitLeft = store.waitLeft()
        }
    }

    if (forgot) {
        Heading(AtlasLock.FORGOT_TITLE)
        Text(
            AtlasLock.forgotWords(r.kind),
            style = MaterialTheme.typography.bodyMedium,
            color = chrome.textMid,
        )
        Gap(12)
        TextButton(onClick = { store.eraseAtlas() }) { Text("Erase and start again", color = chrome.warnInk) }
        TextButton(onClick = { forgot = false }) { Text("Keep everything") }
        return
    }

    Heading(r.title)
    Text(r.subtitle, style = MaterialTheme.typography.bodyMedium, color = chrome.textMid)
    Gap(8)
    val line = when {
        lockedOut -> AtlasLock.lockedOutWords(r.kind)
        waitLeft > 0 -> "Wait ${AtlasLock.waitWords(waitLeft)} before trying again."
        checking -> "Checking…"
        else -> said
    }
    if (line != null) {
        Text(line, style = MaterialTheme.typography.bodyMedium, color = chrome.warnInk)
        Gap(8)
    }

    val ready = !checking && !lockedOut && waitLeft <= 0
    fun submit(secret: String) {
        checking = true
        said = null
        scope.launch {
            val answer = withContext(Dispatchers.Default) { store.verify(secret) }
            checking = false
            when (answer) {
                AtlasLockStore.Answer.Right -> r.done(CheckOutcome.CONFIRMED)
                is AtlasLockStore.Answer.Wrong -> {
                    said = AtlasLock.wrongWords(r.kind, 0)
                    waitLeft = store.waitLeft()
                }
                is AtlasLockStore.Answer.Wait -> waitLeft = answer.waitMs
                AtlasLockStore.Answer.LockedOut -> lockedOut = true
                AtlasLockStore.Answer.Unreadable ->
                    said = "Atlas cannot read its saved ${r.kind.word}, so nothing is let through."
            }
        }
    }

    when (r.kind) {
        AtlasLock.Kind.PIN -> PinPad("OK", enabled = ready, onDone = ::submit)
        AtlasLock.Kind.PATTERN -> PatternPad(enabled = ready, onDone = ::submit)
    }
    Gap(8)
    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        TextButton(onClick = { forgot = true }) { Text("Forgot?") }
        TextButton(onClick = { r.done(CheckOutcome.CANCELLED) }) { Text("Cancel") }
    }
}

@Composable
private fun CreatePane(r: AtlasLockPrompt.Request.Create) {
    val chrome = LocalChrome.current
    var first by remember { mutableStateOf<String?>(null) }
    var said by remember { mutableStateOf<String?>(null) }
    var fingerprintToo by remember { mutableStateOf(true) }
    val word = r.kind.word

    Heading(if (first == null) "Choose an Atlas $word" else "Do it once more")
    Text(
        when {
            first != null -> "Enter the same $word again."
            r.kind == AtlasLock.Kind.PIN -> "${AtlasLock.PIN_MIN} to ${AtlasLock.PIN_MAX} digits, only for Atlas."
            else -> "Join at least ${AtlasLock.PATTERN_MIN_DOTS} dots. Only for Atlas."
        },
        style = MaterialTheme.typography.bodyMedium,
        color = chrome.textMid,
    )
    Gap(8)
    said?.let {
        Text(it, style = MaterialTheme.typography.bodyMedium, color = chrome.warnInk)
        Gap(8)
    }

    fun submit(secret: String) {
        val before = first
        val refused = AtlasLock.refuse(r.kind, secret)
        when {
            refused != null -> said = refused
            before == null -> {
                first = secret
                said = null
            }
            before == secret -> r.done(AtlasLockPrompt.Chosen(secret, fingerprintToo))
            else -> {
                first = null
                said = "Those two did not match. Start again."
            }
        }
    }

    key(first == null) {
        when (r.kind) {
            AtlasLock.Kind.PIN -> PinPad(if (first == null) "Next" else "Save", enabled = true, onDone = ::submit)
            AtlasLock.Kind.PATTERN -> PatternPad(enabled = true, onDone = ::submit)
        }
    }
    Gap(8)
    Row(verticalAlignment = Alignment.CenterVertically) {
        Text("Fingerprint also works", style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
        Switch(
            checked = fingerprintToo,
            onCheckedChange = { fingerprintToo = it },
            modifier = Modifier.padding(start = 12.dp),
        )
    }
    TextButton(onClick = { r.done(null) }) { Text("Cancel") }
}

@Composable
private fun Heading(text: String) {
    Text(text, style = MaterialTheme.typography.titleLarge, color = LocalChrome.current.textHi)
    Gap(8)
}

/** Atlas's own number keys, so no keyboard app ever sees the digits. */
@Composable
private fun PinPad(action: String, enabled: Boolean, onDone: (String) -> Unit) {
    val chrome = LocalChrome.current
    var typed by remember { mutableStateOf("") }
    Text(
        if (typed.isEmpty()) " " else "•".repeat(typed.length),
        style = MaterialTheme.typography.headlineMedium,
        color = chrome.textHi,
        modifier = Modifier.semantics { contentDescription = "${typed.length} digits entered" },
    )
    fun add(digit: Char) {
        if (typed.length < AtlasLock.PIN_MAX) typed += digit
    }
    listOf("123", "456", "789").forEach { row ->
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            row.forEach { d -> Key(d.toString(), enabled) { add(d) } }
        }
    }
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Key("⌫", enabled, description = "Delete the last digit") { typed = typed.dropLast(1) }
        Key("0", enabled) { add('0') }
        Key(action, enabled && typed.length >= AtlasLock.PIN_MIN) {
            val secret = typed
            typed = ""
            onDone(secret)
        }
    }
}

@Composable
private fun Key(label: String, enabled: Boolean, description: String? = null, onClick: () -> Unit) {
    TextButton(
        onClick = onClick,
        enabled = enabled,
        modifier = Modifier.width(80.dp).semantics {
            if (description != null) contentDescription = description
        },
    ) {
        Text(label, style = MaterialTheme.typography.titleLarge)
    }
}

/** Three rows of three dots; the pattern is read when the finger lifts. */
@Composable
private fun PatternPad(enabled: Boolean, onDone: (String) -> Unit) {
    val chrome = LocalChrome.current
    var path by remember { mutableStateOf(emptyList<Int>()) }
    var finger by remember { mutableStateOf<Offset?>(null) }

    fun centre(dot: Int, width: Float) = Offset((dot % 3 + 0.5f) * width / 3, (dot / 3 + 0.5f) * width / 3)
    fun hit(at: Offset, width: Float): Int? = (0..8).firstOrNull {
        (at - centre(it, width)).getDistance() < width / 9
    }

    Canvas(
        Modifier
            .size(240.dp)
            .semantics { contentDescription = "Pattern dots, ${path.size} joined" }
            .pointerInput(enabled) {
                if (!enabled) return@pointerInput
                awaitEachGesture {
                    val down = awaitFirstDown()
                    val width = size.width.toFloat()
                    var drawn = emptyList<Int>()
                    var at = down.position
                    while (true) {
                        hit(at, width)?.let { drawn = AtlasLock.extendPattern(drawn, it) }
                        path = drawn
                        finger = at
                        val change = awaitPointerEvent().changes.firstOrNull { it.id == down.id } ?: break
                        change.consume()
                        if (!change.pressed) break
                        at = change.position
                    }
                    finger = null
                    path = emptyList()
                    if (drawn.isNotEmpty()) onDone(AtlasLock.patternSecret(drawn))
                }
            },
    ) {
        val width = size.width
        path.zipWithNext().forEach { (a, b) ->
            drawLine(chrome.textHi, centre(a, width), centre(b, width), strokeWidth = 6f)
        }
        val from = path.lastOrNull()
        val to = finger
        if (from != null && to != null) drawLine(chrome.textMid, centre(from, width), to, strokeWidth = 4f)
        (0..8).forEach {
            drawCircle(
                if (it in path) chrome.textHi else chrome.textMid,
                radius = if (it in path) width / 24 else width / 36,
                center = centre(it, width),
            )
        }
    }
}
