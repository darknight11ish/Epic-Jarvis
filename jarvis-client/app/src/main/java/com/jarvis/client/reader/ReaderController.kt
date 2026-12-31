package com.jarvis.client.reader

import android.app.KeyguardManager
import android.content.Context
import com.jarvis.client.net.ApiError
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.ReaderText
import com.jarvis.client.net.SaidAloud
import com.jarvis.client.story.Pcm
import com.jarvis.client.story.StoryOutput
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

/** What the Reader screen draws. [text] lives in memory only; only a hash and a place are kept. */
data class ReaderState(
    val text: String = "",
    val pieces: List<ReaderText.Piece> = emptyList(),
    val index: Int = 0,
    val playing: Boolean = false,
    val preparing: Boolean = false,
    val speed: Float = 1f,
    /** The words came off the screen: they are dropped when the Reader closes. */
    val fromScreen: Boolean = false,
    /** One sentence to show, or "". */
    val said: String = "",
)

/** Words the app just read off the screen, waiting for "Read this aloud". */
data class ScreenOffer(val app: String, val words: String, val at: Long)

/**
 * The Reader: its own copy of a text, read one piece at a time in the PC's voice.
 * Process-wide, so a rotation loses nothing. It never uses the phone's own voice.
 */
class ReaderController(
    private val context: Context,
    private val scope: CoroutineScope,
    private val say: suspend (String) -> ApiResult<SaidAloud>,
    private val describe: (ApiError) -> String,
    /** Why the PC cannot be asked right now, or null. */
    private val blocked: () -> String?,
    /** True while the voice must be quiet: app lock, or another voice speaking. */
    hidden: () -> Boolean,
    /** Stops the app's other readers, so two voices never speak. */
    private val stopOthers: () -> Unit,
) {
    private val prefs = context.getSharedPreferences("atlas_reader", Context.MODE_PRIVATE)
    private val out = StoryOutput(context, hidden)

    private val _state = MutableStateFlow(ReaderState())
    val state: StateFlow<ReaderState> = _state.asStateFlow()

    private val _interactive = MutableStateFlow(prefs.getBoolean(KEY_INTERACTIVE, false))
    val interactive: StateFlow<Boolean> = _interactive.asStateFlow()

    private val _screenAllowed = MutableStateFlow(prefs.getBoolean(KEY_SCREEN, false))
    val screenAllowed: StateFlow<Boolean> = _screenAllowed.asStateFlow()

    private val _offer = MutableStateFlow<ScreenOffer?>(null)
    val offer: StateFlow<ScreenOffer?> = _offer.asStateFlow()

    /** Set to ask the app to show the Reader (the assistant panel's button). */
    private val _show = MutableStateFlow(false)
    val show: StateFlow<Boolean> = _show.asStateFlow()

    private var job: Job? = null

    init {
        out.onPaused = {
            _state.update { it.copy(playing = false) }
            remember()
        }
    }

    fun setInteractive(on: Boolean) {
        _interactive.value = on
        prefs.edit().putBoolean(KEY_INTERACTIVE, on).apply()
    }

    /** Off drops anything that came from the screen. */
    fun setScreenAllowed(on: Boolean) {
        _screenAllowed.value = on
        prefs.edit().putBoolean(KEY_SCREEN, on).apply()
        if (!on) {
            _offer.value = null
            if (_state.value.fromScreen) clear()
        }
    }

    private fun phoneLocked(): Boolean =
        context.getSystemService(KeyguardManager::class.java)?.isDeviceLocked != false

    /** The app read the screen for another reason: keep a copy to offer, when allowed. */
    fun offerScreen(app: String, words: String) {
        if (!_screenAllowed.value || words.isBlank()) return
        _offer.value = ScreenOffer(app, words, System.currentTimeMillis())
    }

    /** Takes the offered screen words, if they are still fresh. */
    fun readOffered() {
        val o = _offer.value ?: return
        _offer.value = null
        if (System.currentTimeMillis() - o.at > OFFER_MS) {
            tell("That screen read is too old. Ask Atlas to read your screen again.")
            return
        }
        readScreen(o.words)
    }

    /** "Read this aloud" on screen words. Refused unless the switch is on and the phone unlocked. */
    fun readScreen(words: String): Boolean {
        if (!_screenAllowed.value) return false
        if (phoneLocked()) {
            tell("Unlock your phone first.")
            return false
        }
        if (ReaderText.looksMoneyOrPin(words)) {
            tell(ReaderText.MONEY_REFUSED)
            _show.value = true
            return false
        }
        load(words, fromScreen = true)
        _show.value = true
        return true
    }

    fun shown() {
        _show.value = false
    }

    /** Takes a new text. The place is the one kept for these exact words. */
    fun load(text: String, fromScreen: Boolean = false) {
        halt()
        val trimmed = text.replace("\r\n", "\n").replace('\r', '\n').trim()
        if (trimmed.length > ReaderText.MAX_CHARS) {
            _state.value = ReaderState(said = ReaderText.TOO_LONG, speed = _state.value.speed)
            return
        }
        val pieces = ReaderText.split(trimmed)
        val kept = ReaderText.places(prefs.getString(KEY_PLACES, null))[ReaderText.key(trimmed)] ?: 0
        _state.value = ReaderState(
            text = trimmed,
            pieces = pieces,
            index = kept.coerceIn(0, maxOf(0, pieces.size - 1)),
            speed = _state.value.speed,
            fromScreen = fromScreen,
            said = if (pieces.isEmpty()) ReaderText.EMPTY else "",
        )
    }

    fun clear() {
        halt()
        _state.value = ReaderState(speed = _state.value.speed)
    }

    /** The screen closed: screen words are dropped; anything else waits, paused. */
    fun leave() {
        _offer.value = null
        if (_state.value.fromScreen) clear() else pause()
    }

    fun play() {
        val s = _state.value
        if (s.pieces.isEmpty()) return
        blocked()?.let {
            tell(it)
            return
        }
        stopOthers()
        out.takeFocus()
        if (job?.isActive == true && out.paused) {
            out.paused = false
            _state.update { it.copy(playing = true, said = "") }
            return
        }
        start(s.index)
    }

    fun pause() {
        if (!_state.value.playing) return
        out.paused = true
        _state.update { it.copy(playing = false) }
        remember()
    }

    /** Goes to sentence [index]; reads on from there when [keepOn]. */
    fun jumpTo(index: Int, keepOn: Boolean) {
        val s = _state.value
        if (index !in s.pieces.indices) return
        halt()
        _state.update { it.copy(index = index, said = "") }
        remember()
        if (keepOn) play()
    }

    fun back() = jumpTo(_state.value.index - 1, _state.value.playing)

    fun next() = jumpTo(_state.value.index + 1, _state.value.playing)

    /** Stop: back to the start, and the place is forgotten. */
    fun stop() {
        halt()
        _state.update { it.copy(index = 0, said = "") }
        remember()
    }

    fun setSpeed(speed: Float) {
        out.speed = speed
        _state.update { it.copy(speed = speed) }
    }

    fun tell(said: String) {
        _state.update { it.copy(said = said) }
    }

    private fun halt() {
        job?.cancel()
        job = null
        out.paused = false
        out.dropFocus()
        _state.update { it.copy(playing = false, preparing = false) }
    }

    private fun remember() {
        val s = _state.value
        if (s.pieces.isEmpty() || s.fromScreen) return
        val next = ReaderText.remember(prefs.getString(KEY_PLACES, null), ReaderText.key(s.text), s.index)
        prefs.edit().putString(KEY_PLACES, next).apply()
    }

    private fun start(from: Int) {
        job?.cancel()
        out.paused = false
        out.speed = _state.value.speed
        _state.update { it.copy(playing = true, preparing = true, said = "") }
        val pieces = _state.value.pieces
        job = scope.launch(Dispatchers.IO) {
            val why = read(pieces, from)
            out.dropFocus()
            _state.update {
                if (why.isEmpty()) {
                    it.copy(playing = false, preparing = false, index = 0)
                } else {
                    it.copy(playing = false, preparing = false, said = why)
                }
            }
            remember()
        }
    }

    /** Reads from [from] to the end. "" when it got there, else why it stopped. */
    private suspend fun read(pieces: List<ReaderText.Piece>, from: Int): String = coroutineScope {
        var ahead: Deferred<ApiResult<SaidAloud>>? = null
        var why = ""
        var i = from
        while (i < pieces.size) {
            if (_state.value.fromScreen && phoneLocked()) {
                why = "Stopped because your phone locked."
                break
            }
            _state.update { it.copy(index = i) }
            remember()
            val asked = ahead ?: async { say(pieces[i].text) }
            ahead = if (i + 1 < pieces.size) async { say(pieces[i + 1].text) } else null
            val said = asked.await()
            _state.update { it.copy(preparing = false) }
            if (said is ApiResult.Failed) {
                why = describe(said.error)
                break
            }
            val clip = (said as ApiResult.Ok).value
            if (clip !is SaidAloud.Audio) {
                why = NO_VOICE
                break
            }
            val pcm = Pcm.read(clip.wav)
            if (pcm == null) {
                why = NO_VOICE
                break
            }
            out.play(pcm)
            i++
        }
        ahead?.cancel()
        why
    }

    private companion object {
        const val KEY_INTERACTIVE = "interactive"
        const val KEY_SCREEN = "read_screen"
        const val KEY_PLACES = "places"
        const val OFFER_MS = 120_000L
        const val NO_VOICE = "Your PC has no voice to read this with, so nothing was read."
    }
}
