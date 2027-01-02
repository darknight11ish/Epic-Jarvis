package com.jarvis.client.data

import com.jarvis.client.ui.theme.MotionArea
import com.jarvis.client.ui.theme.MotionChoice
import com.jarvis.client.ui.theme.MotionStyle
import android.content.Context
import android.os.SystemClock
import androidx.core.content.edit
import com.jarvis.client.FaceState
import com.jarvis.client.face.Binding
import com.jarvis.client.face.Bindings
import com.jarvis.client.face.Palette
import com.jarvis.client.face.Params
import com.jarvis.client.face.Pattern
import com.jarvis.client.net.GalaxyLook
import com.jarvis.client.ui.theme.Chrome
import com.jarvis.client.ui.theme.Themes
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import org.json.JSONObject
import kotlin.random.Random

/**
 * What the app looks like: the theme, the face, and the seven state bindings.
 *
 * The theme stays per device - Compose and the desktop's CSS cannot share
 * drawing code, and it is a taste, not a vocabulary. The face and its
 * bindings ARE a shared vocabulary: a phone whose `thinking` is violet while
 * the desktop's is green has learned a private language, so [toSyncDocument]
 * and [applySyncDocument] read and write `/api/appearance`, per
 * `docs/APPEARANCE-API.md` on the desktop branch. Gated on the `appearance`
 * capability by [JarvisRuntime], so a backend that predates the route is
 * simply never asked, and this store works exactly as it always did.
 *
 * The shared animal switches ([animal], 2026-09-28) are read from the same
 * document, never written into it: they change through `/api/animal`.
 *
 * Everything else here is per device and never synced: the theme, the dark
 * theme Follow the system returns to ([preferredDark]), the face size, the
 * [look] record, and the face editor's [faceTuning] (sharpness and frame
 * rate among it).
 */
class AppearanceStore(context: Context) {

    private val prefs = context.applicationContext
        .getSharedPreferences(PREFS, Context.MODE_PRIVATE)
    private val offers = OffersPrefs.of(context)

    /** What the mode that is on did to Simple Home ([stepModeHome]). */
    private val modePrefs = context.applicationContext.getSharedPreferences("modes", Context.MODE_PRIVATE)

    private val _chrome = MutableStateFlow(Themes.byId(prefs.getString(KEY_THEME, null)))
    val chrome: StateFlow<Chrome> = _chrome.asStateFlow()

    private val _followSystem = MutableStateFlow(prefs.getBoolean(KEY_FOLLOW_SYSTEM, false))

    /** When set, the OS's light/dark choice picks between Daylight and the dark theme below. */
    val followSystem: StateFlow<Boolean> = _followSystem.asStateFlow()

    private val _faceId = MutableStateFlow(prefs.getString(KEY_FACE, null) ?: "")
    val faceId: StateFlow<String> = _faceId.asStateFlow()

    private val _bindings = MutableStateFlow(loadBindings())
    val bindings: StateFlow<Bindings> = _bindings.asStateFlow()

    private val _galaxy = MutableStateFlow(GalaxyLook.byId(prefs.getString(KEY_GALAXY, null)))

    /**
     * The Galaxy's look (the owner's "galaxy models", 2026-10-28).
     *
     * Shared, not per device: it is one key in `/api/appearance`, next to the
     * face, so choosing a look on either app draws it on both. It used to be a
     * `localStorage` key on the PC alone, which meant the phone could not know
     * it, let alone draw it.
     *
     * [GalaxyLook.Constellation] is the desktop's own default and is not a flat
     * layout - the desktop's is its force simulation - so the phone draws its
     * zen ring for it. The picture says which look it is actually drawing
     * ([com.jarvis.client.net.GalaxyPicture.Picture.drawn]) rather than letting
     * the two apps disagree in silence.
     */
    val galaxy: StateFlow<GalaxyLook> = _galaxy.asStateFlow()

    fun setGalaxy(value: GalaxyLook) {
        // Constellation is never sent (see [toSyncDocument]), so it is not waiting to be.
        setUnsent(SHARED_GALAXY, value != GalaxyLook.Constellation)
        putGalaxy(value)
    }

    private fun putGalaxy(value: GalaxyLook) {
        prefs.edit { putString(KEY_GALAXY, value.id) }
        _galaxy.value = value
    }

    private val _faceSize = MutableStateFlow(FaceSize.byId(prefs.getString(KEY_FACE_SIZE, null)))

    private val _paletteScheme = MutableStateFlow(
        com.jarvis.client.face.PaletteScheme.byId(prefs.getString(KEY_PALETTE_SCHEME, null)),
    ).also { com.jarvis.client.face.PaletteSchemes.active = it.value }

    /**
     * Which palette the faces paint with: the OKLCH redo ("Even", the
     * default) or the palette as it was (owner's pick 5A, 2026-12-13, kept
     * changeable). Per device, like [faceSize]: colour ids are the same under
     * both, so [toSyncDocument] leaves it out and the desktop has its own.
     */
    val paletteScheme: StateFlow<com.jarvis.client.face.PaletteScheme> = _paletteScheme.asStateFlow()

    fun setPaletteScheme(value: com.jarvis.client.face.PaletteScheme) {
        prefs.edit { putString(KEY_PALETTE_SCHEME, value.id) }
        com.jarvis.client.face.PaletteSchemes.active = value
        _paletteScheme.value = value
    }

    /**
     * How big the face is drawn on Home. Per device, like the theme, and for
     * the same reason: it is a taste about this screen, not part of the
     * shared vocabulary - so [toSyncDocument] leaves it out.
     */
    val faceSize: StateFlow<FaceSize> = _faceSize.asStateFlow()

    fun setFaceSize(value: FaceSize) {
        prefs.edit { putString(KEY_FACE_SIZE, value.id) }
        _faceSize.value = value
        tellFace()
    }

    private val _look = MutableStateFlow(loadLook())

    /**
     * Everything else about how THIS phone looks, as one record: the Home
     * layout, glow, motion, density, shape, text size, panel edges and the
     * behaviour switches. See [Look].
     *
     * One record rather than a key per setting, so a dozen controls are one
     * save and one read. Per device, like the theme, and never in
     * [toSyncDocument]: none of it is part of the vocabulary the desktop
     * shares, and none of it touches the desktop's settings.
     */
    val look: StateFlow<Look> = _look.asStateFlow()

    /**
     * A change the owner made (every screen, button and chat command). A Simple
     * Home set by hand is the owner's: a mode that had turned it on lets go.
     */
    fun setLook(value: Look) {
        if (value.simpleHome != _look.value.simpleHome) {
            modePrefs.edit { putBoolean(KEY_SIMPLE_BY_MODE, false) }
        }
        saveLook(value)
    }

    /** Simple Home for the mode that is on ([com.jarvis.client.net.Modes.homeStep]). */
    fun stepModeHome(activation: String, layout: String) {
        val step = com.jarvis.client.net.Modes.homeStep(
            activation,
            layout,
            _look.value.simpleHome,
            com.jarvis.client.net.Modes.HomeMemory(
                handled = modePrefs.getString(KEY_SIMPLE_HANDLED, null).orEmpty(),
                setByMode = modePrefs.getBoolean(KEY_SIMPLE_BY_MODE, false),
            ),
        )
        modePrefs.edit {
            putString(KEY_SIMPLE_HANDLED, step.memory.handled)
            putBoolean(KEY_SIMPLE_BY_MODE, step.memory.setByMode)
        }
        step.set?.let { saveLook(_look.value.copy(simpleHome = it)) }
    }

    /** Clamped and saved. Anything out of range is pulled back in, never refused. */
    private fun saveLook(value: Look) {
        val clamped = value.clamped()
        prefs.edit { putString(KEY_LOOK, encodeLook(clamped)) }
        val was = _look.value
        _look.value = clamped
        // They set one of the extras themselves: Atlas has no need to ask about it.
        offers.addChosen(
            com.jarvis.client.net.Offers.extrasChanged(
                glass = (was.glass == GlassPref.ON) to (clamped.glass == GlassPref.ON),
                tabDots = was.tabDots to clamped.tabDots,
                jobCard = was.jobCard to clamped.jobCard,
            ),
        )
    }

    /**
     * The face's share of Home, as set by dragging the handle there.
     *
     * Only the owner's own drag should come here. A temporary shrink - for an
     * approval, or while typing - is Home's business and must not be saved,
     * or the owner's layout would be overwritten by the app's.
     */
    fun setFaceFraction(value: Float) = setLook(_look.value.copy(faceFraction = value))

    private val _faceTuning = MutableStateFlow(FaceTuning.decode(prefs.getString(KEY_FACE_TUNING, null)))

    /**
     * The face editor's phone-only settings: quality, frame rate, speed, Auto
     * adjust and Battery saver. See [FaceTuning]. Per device and never in
     * [toSyncDocument]: what this phone's graphics can draw says nothing about
     * the desktop's.
     */
    val faceTuning: StateFlow<FaceTuning> = _faceTuning.asStateFlow()

    init { tellFace() }

    /** What a question to the PC says this phone's face is set to ([com.jarvis.client.net.DeviceFacts.face]). */
    private fun tellFace() = com.jarvis.client.net.DeviceFacts.setFace(_faceTuning.value.encode(), _faceSize.value.id)

    /** Clamped and saved. */
    fun setFaceTuning(value: FaceTuning) {
        val clamped = value.clamped()
        prefs.edit { putString(KEY_FACE_TUNING, clamped.encode()) }
        _faceTuning.value = clamped
        tellFace()
    }

    // Never picked: the screen's full rate (2026-12-30, the owner). A saved
    // "follow" or a number is left exactly as it was.
    private val _screenRate = MutableStateFlow(
        if (!prefs.contains(ScreenRate.PREFS_KEY)) {
            ScreenRate.FULL
        } else {
            ScreenRate.decode(prefs.getString(ScreenRate.PREFS_KEY, null))
        },
    )

    /**
     * The **screen's** refresh rate the owner picked, or null to follow the
     * phone. Per device - it is a fact about this panel - and never in
     * [toSyncDocument].
     *
     * **Not the face's frame rate.** [faceTuning]'s `frameRate` is how often
     * the animal is drawn; this is what the panel is asked to run at. They are
     * kept in two fields on purpose: see [ScreenRate]'s own doc, which says why
     * merging them would be wrong.
     */
    val screenRate: StateFlow<Float?> = _screenRate.asStateFlow()

    /**
     * Saves the pick. A null, non-finite or non-positive value means "follow
     * the phone" and is stored as [ScreenRate.FOLLOW_PHONE] - the way back to
     * whatever the phone was using.
     */
    fun setScreenRate(hz: Float?) {
        val clean = if (hz != null && hz.isFinite() && (hz > 0f || hz == ScreenRate.FULL)) hz else null
        prefs.edit { putString(ScreenRate.PREFS_KEY, ScreenRate.encode(clean)) }
        _screenRate.value = clean
    }

    private val _animal = MutableStateFlow(
        com.jarvis.client.net.AnimalOptions.decode(prefs.getString(KEY_ANIMAL, null)),
    )

    /**
     * "Keep the animal still" and the animal's behaviour switches, as the PC
     * last told this phone (the owner's decisions of 2026-09-28, "Animal
     * options") - SHARED with the desktop and kept on the PC, unlike
     * everything else in this store except the face and the colours. Null
     * until the PC has been heard (an older PC). Kept here too so the face
     * wears it at once on the next start, before the PC answers. Written only
     * from the PC's own answers ([applySyncDocument], [setAnimal]).
     */
    val animal: StateFlow<com.jarvis.client.net.AnimalOptions.Shared?> = _animal.asStateFlow()

    fun setAnimal(value: com.jarvis.client.net.AnimalOptions.Shared) {
        prefs.edit { putString(KEY_ANIMAL, com.jarvis.client.net.AnimalOptions.encode(value)) }
        _animal.value = value
    }

    private val _animalMigrated = MutableStateFlow(prefs.getBoolean(KEY_ANIMAL_MIGRATED, false))

    /** Whether this phone's old Still ([Look.stillAnimal]) has reached the PC (or had nothing to send). */
    val animalMigrated: StateFlow<Boolean> = _animalMigrated.asStateFlow()

    fun markAnimalMigrated() {
        prefs.edit { putBoolean(KEY_ANIMAL_MIGRATED, true) }
        _animalMigrated.value = true
    }

    private val _preferredDark = MutableStateFlow(loadPreferredDark())

    /**
     * The dark theme Follow the system comes back to when the phone goes dark.
     *
     * This used to be worked out from the CURRENT theme, which is Daylight
     * all day while following - so the answer was always Reactor, and a Void
     * or Ember Dusk owner got Reactor at every dusk (the audit's custom-8).
     * Now it is remembered: every dark theme accepted by [setTheme] is
     * written here, and [setPreferredDark] sets it directly for the "Theme
     * for dark mode" list shown while following.
     */
    val preferredDark: StateFlow<Chrome> = _preferredDark.asStateFlow()

    /** Dark themes only. Daylight is never "the theme for dark mode", so it is ignored. */
    fun setPreferredDark(theme: Chrome) {
        if (!theme.dark) return
        if (_preferredDark.value.id == theme.id) return
        prefs.edit { putString(KEY_PREFERRED_DARK, theme.id) }
        _preferredDark.value = theme
    }

    /**
     * What was stored, if it is still a dark theme; otherwise the current
     * theme if that is dark (an install from before this key existed keeps
     * what it has); otherwise the default.
     */
    private fun loadPreferredDark(): Chrome {
        val stored = prefs.getString(KEY_PREFERRED_DARK, null)
        Themes.ALL.firstOrNull { it.id == stored && it.dark }?.let { return it }
        val current = _chrome.value
        return if (current.dark) current else Themes.DEFAULT
    }

    /**
     * When the theme last changed, in wall-clock millis.
     *
     * A theme switch does not go through `resolve()`, so the flash governor
     * cannot see it — the governor measures the *state* colour and a theme
     * changes the surface under it. That makes the theme system the one
     * genuinely new photosensitivity hazard the feature introduces, and this
     * timestamp is half of how it is closed: [canChangeNow] enforces a dwell so
     * two switches cannot produce two opposing luminance swings inside the
     * budget. The other half is the crossfade duration and rate, in the UI.
     *
     * Enforced in the store rather than the UI on purpose, so a double-tap or a
     * system dark/light flap cannot get past it either.
     */
    // elapsedRealtime, not wall clock. An NTP correction backwards — or a
    // manual date change — made the elapsed value negative, so this returned
    // false and the theme locked for the length of the jump: every tap answered
    // "one theme change at a time", and the follow-the-system effect discarded
    // the refusal and silently stayed on the wrong theme with no retry.
    private var lastChangeAt = 0L

    fun canChangeNow(nowMs: Long = SystemClock.elapsedRealtime()): Boolean =
        nowMs - lastChangeAt >= THEME_DWELL_MS

    fun setTheme(theme: Chrome, nowMs: Long = SystemClock.elapsedRealtime()): Boolean {
        if (theme.id == _chrome.value.id) {
            setPreferredDark(theme)
            return true
        }
        if (!canChangeNow(nowMs)) return false
        lastChangeAt = nowMs
        prefs.edit { putString(KEY_THEME, theme.id) }
        _chrome.value = theme
        // Remembered for Follow the system. A no-op for Daylight.
        setPreferredDark(theme)
        return true
    }

    fun setFollowSystem(value: Boolean) {
        prefs.edit { putBoolean(KEY_FOLLOW_SYSTEM, value) }
        _followSystem.value = value
    }

    fun setFace(id: String) {
        setUnsent(SHARED_FACE, true)
        putFace(id)
    }

    private fun putFace(id: String) {
        if (id != _faceId.value) swapColors(_faceId.value, id)
        prefs.edit { putString(KEY_FACE, id) }
        _faceId.value = id
    }

    /**
     * Each face keeps its own colors. With the PC reachable its copy wins
     * (the next read replaces these); this is for a phone on its own, or one
     * that cannot reach the PC right now. The rule is in [FaceColors].
     */
    private fun swapColors(from: String, to: String) {
        val stored = runCatching { JSONObject(prefs.getString(KEY_FACE_COLORS, null) ?: "{}") }
            .getOrDefault(JSONObject())
        fun colors(text: String) = parseBindings(JSONObject(text))
        val faces = stored.optJSONObject("faces") ?: JSONObject()
        val kept = faces.keys().asSequence().mapNotNull { id ->
            runCatching {
                val f = faces.getJSONObject(id)
                id to FaceColors.Colors(colors(f.getString("b")), f.optBoolean("u"))
            }.getOrNull()
        }.toMap()
        val base = stored.optString("base").takeIf { it.isNotEmpty() }
            ?.let { runCatching { colors(it) }.getOrNull() }
        val (store, now) = FaceColors.swap(
            FaceColors.Store(base, kept), from, to,
            FaceColors.Colors(_bindings.value, unsent(SHARED_BINDINGS)),
        )
        val out = JSONObject()
        store.faces.forEach { (id, c) ->
            out.put(id, JSONObject().put("b", encode(c.bindings)).put("u", c.unsent))
        }
        prefs.edit {
            putString(
                KEY_FACE_COLORS,
                JSONObject().put("base", encode(store.base ?: now.bindings)).put("faces", out).toString(),
            )
        }
        setUnsent(SHARED_BINDINGS, now.unsent)
        putBindings(now.bindings)
    }

    fun setBindings(value: Bindings) {
        setUnsent(SHARED_BINDINGS, true)
        putBindings(value)
    }

    private fun putBindings(value: Bindings) {
        prefs.edit { putString(KEY_BINDINGS, encode(value)) }
        _bindings.value = value
    }

    /**
     * One state's binding, from the face editor's Pattern and Colour
     * controls. The others are left exactly as they are.
     */
    fun setBinding(state: FaceState, binding: Binding) {
        setBindings(Bindings(_bindings.value.byState + (state to binding)))
    }

    fun resetBindings() {
        setUnsent(SHARED_BINDINGS, true)
        prefs.edit { remove(KEY_BINDINGS) }
        _bindings.value = Bindings.DEFAULTS
    }

    /**
     * Re-rolls the four states that may be randomised.
     *
     * `approval` and `error` are pinned to their families and `banked` and
     * `standby` are neutral by definition — "waiting on you is amber or green",
     * and a green alarm is a design you have to explain. So this moves idle,
     * listening, thinking and speaking and leaves the rest where they are.
     *
     * Every candidate is checked against the spec's separation rule AND against
     * a measured ΔE gate, because the written rule is a proxy and the proxy is
     * too crude: it compares hue-ring distance and step difference, and by that
     * measure the *shipped* defaults fail (idle ice-3 against speaking ice-4 is
     * distance 0, step difference 1) while measuring a perfectly healthy 15.6.
     */
    fun randomise(seed: Long = System.nanoTime()) {
        val rng = Random(seed)
        val families = Palette.families.filter { it != "neutral" }
        val current = _bindings.value.byState.toMutableMap()

        repeat(40) {
            val picks = RANDOMISABLE.associateWith { state ->
                val family = families.random(rng)
                val step = if (rng.nextBoolean()) 3 else 4
                val colour = Palette.byId.getValue("$family-$step")
                val pattern = patternsFor(state).random(rng)
                Binding(pattern, if (pattern.kind.derivesItsOwnHue()) null else colour, timingFor(pattern, rng))
            }
            val colours = picks.values.mapNotNull { it.color }
            // Listening never lands in approval's own colour family. With the
            // approval look on "Green for waiting" (ApprovalLook), a roll that
            // put listening on green as well would undo that whole choice.
            val approvalFamily = current[FaceState.APPROVAL]?.color?.let(Palette::familyOf)
            val listeningFamily = picks[FaceState.LISTENING]?.color?.let(Palette::familyOf)
            val clashes = approvalFamily != null && approvalFamily == listeningFamily
            if (!clashes && separated(colours)) {
                picks.forEach { (state, binding) -> current[state] = binding }
                setBindings(Bindings(current))
                return
            }
        }
        // Forty tries and nothing separated well enough. Leaving it alone is the
        // right failure: a re-roll that produced two states the same colour
        // would be worse than a re-roll that visibly did nothing.
    }

    /**
     * ΔE-2000 is not worth porting for this, so the gate is a cheap perceptual
     * distance that agrees with it on the question actually being asked: are
     * these two obviously different at arm's length. Weighted toward the
     * red-green axis's collapse under deuteranopia, which is the failure mode
     * that matters — verdant-4 and rose-4 are 67.7 apart to most eyes and 8.2
     * apart to a deuteranope, and both simulate to the same beige.
     */
    private fun separated(colours: List<androidx.compose.ui.graphics.Color>): Boolean {
        for (i in colours.indices) {
            for (j in i + 1 until colours.size) {
                if (distance(colours[i], colours[j]) < MIN_SEPARATION) return false
            }
        }
        return true
    }

    private fun distance(
        a: androidx.compose.ui.graphics.Color,
        b: androidx.compose.ui.graphics.Color,
    ): Float {
        // Luminance difference survives every vision model; the chroma terms do
        // not, so luminance is weighted highest.
        val dl = (com.jarvis.client.ui.theme.relativeLuminance(a) -
            com.jarvis.client.ui.theme.relativeLuminance(b))
        // Blue-yellow is the axis a deuteranope and a protanope both keep.
        val by = ((a.blue - (a.red + a.green) / 2f) - (b.blue - (b.red + b.green) / 2f))
        val rg = ((a.red - a.green) - (b.red - b.green))
        return kotlin.math.sqrt(
            (dl * dl * 4f + by * by * 2f + rg * rg * 0.5f).toDouble(),
        ).toFloat()
    }

    private fun patternsFor(state: FaceState): List<Pattern> = when (state) {
        FaceState.IDLE -> listOf(Pattern.BREATHE, Pattern.SOLID, Pattern.GRADIENT)
        FaceState.LISTENING -> listOf(Pattern.SOLID, Pattern.BREATHE)
        FaceState.THINKING -> listOf(
            Pattern.SWEEP, Pattern.RAINBOW, Pattern.CYCLE, Pattern.TEMPERATURE, Pattern.COMET,
        )
        FaceState.SPEAKING -> listOf(Pattern.REACTIVE, Pattern.GRADIENT)
        else -> listOf(Pattern.SOLID)
    }

    /**
     * `randomise.timing` — a breathe for standby is slow and one for an active
     * state is quick, and the two must not be the same number.
     */
    private fun timingFor(pattern: Pattern, rng: Random): Params = when (pattern.kind) {
        com.jarvis.client.face.PatternKind.BREATHE ->
            Params(periodS = 2.6f + rng.nextFloat() * 1.6f)
        com.jarvis.client.face.PatternKind.HUE_SWEEP ->
            Params(periodS = 4f + rng.nextFloat() * 3f)
        else -> Params()
    }

    private fun com.jarvis.client.face.PatternKind.derivesItsOwnHue(): Boolean =
        this == com.jarvis.client.face.PatternKind.HUE_SWEEP ||
            this == com.jarvis.client.face.PatternKind.TEMPERATURE

    // ------------------------------------------------------------ storage ----

    /**
     * The wire shape, written locally so there is never a second shape.
     *
     * This used to key states by Kotlin enum name (`IDLE`) and write params as
     * flat siblings of `pattern`. `/api/appearance` keys by the SPEC's state
     * ids (`idle`) and nests `params` inside each binding, so a sync would have
     * needed a translation layer between two formats that differ for no reason
     * other than which language wrote them first. The desktop hit the mirror of
     * this and says it cost a real bug in both directions.
     *
     * So the local store now uses the wire shape. There is nothing to
     * translate when sync lands, and no second format to keep in step.
     * [loadBindings] still reads the old one, so an existing install migrates
     * on its next write rather than losing its face.
     */
    private fun encode(b: Bindings): String = bindingsToJson(b).toString()

    /** The object [encode] serialises - factored out so the sync document can share it. */
    private fun bindingsToJson(b: Bindings): JSONObject {
        val root = JSONObject()
        for ((state, binding) in b.byState) {
            val o = JSONObject()
            o.put("pattern", binding.pattern.id)
            binding.color?.let { c -> Palette.byId.entries.firstOrNull { it.value == c } }
                ?.let { o.put("color", it.key) }
            val p = JSONObject()
            binding.params.periodS?.let { p.put("period_s", it.toDouble()) }
            binding.params.spanDeg?.let { p.put("span_deg", it.toDouble()) }
            binding.params.offsetDeg?.let { p.put("offset_deg", it.toDouble()) }
            binding.params.sat?.let { p.put("sat", it.toDouble()) }
            binding.params.light?.let { p.put("light", it.toDouble()) }
            binding.params.sharpness?.let { p.put("sharpness", it.toDouble()) }
            binding.params.gain?.let { p.put("gain", it.toDouble()) }
            binding.params.loud?.let { c -> Palette.byId.entries.firstOrNull { it.value == c } }
                ?.let { p.put("loud", it.key) }
            // Approval's waiting clock (ApprovalLook): the wire value as is.
            binding.params.clock?.let { p.put("clock", it) }
            if (p.length() > 0) o.put("params", p)
            root.put(state.wireId, o)
        }
        return root
    }

    /**
     * `POST /api/appearance`'s body, per `docs/APPEARANCE-API.md`: `face`,
     * `bindings` and `galaxy`, nothing else, and only those changed ON THIS
     * PHONE and not yet sent ([SharedLook]): a key left out keeps the PC's
     * value, so an old copy here never overwrites a newer choice there. The server owns `updated` and
     * stamps it itself, and the theme is deliberately not here. Faces, state
     * colours and the Galaxy's look are a shared vocabulary across the owner's
     * devices; the theme is a per-screen taste the desktop's own CSS and this
     * app's Compose theme cannot share drawing code for anyway, and the
     * contract does not ask for it.
     */
    fun toSyncDocument(): JSONObject {
        val root = JSONObject()
        _faceId.value.takeIf { it.isNotBlank() && unsent(SHARED_FACE) }?.let { root.put("face", it) }
        if (unsent(SHARED_BINDINGS)) root.put("bindings", bindingsToJson(_bindings.value))
        // The look travels too (2026-10-28). The constellation is left OUT
        // rather than sent as "constellation": it is what the desktop shows
        // when nobody has chosen one, and a phone that has never been near the
        // switch must not overwrite a look chosen on the PC.
        _galaxy.value.takeIf { it.id != GalaxyLook.Constellation.id && unsent(SHARED_GALAXY) }
            ?.let { root.put("galaxy", it.id) }
        return root
    }

    /**
     * Applies a document read from `GET /api/appearance` (or an unwrapped
     * `POST` echo). Unknown fields are ignored per the contract's own
     * tolerate-both-directions rule; a state missing from `bindings` keeps
     * the spec default, the same as [loadBindings] already does for a local
     * document with gaps in it.
     *
     * An ABSENT `galaxy` (or an empty one) means the PC is on its default look,
     * and that is applied as the constellation - otherwise a look chosen on the
     * phone would stick here while the PC went back to its own, which is the
     * private-language problem in a new place.
     */
    fun applySyncDocument(doc: JSONObject) {
        doc.optString("face").takeIf { it.isNotEmpty() }?.let {
            putFace(fromPc(SHARED_FACE, _faceId.value, it))
        }
        doc.optJSONObject("bindings")?.let {
            val pc = encode(parseBindings(it))
            val keep = fromPc(SHARED_BINDINGS, encode(_bindings.value), pc)
            if (keep == pc) putBindings(parseBindings(it))
        }
        if (doc.has("galaxy")) {
            val pc = GalaxyLook.byId(doc.optString("galaxy")).id
            putGalaxy(GalaxyLook.byId(fromPc(SHARED_GALAXY, _galaxy.value.id, pc)))
        }
        // animal.patch (2026-09-28): the shared animal switches ride along.
        // Never sent back - [toSyncDocument] leaves them out, and the PC
        // ignores them in a POST; they change through POST /api/animal.
        doc.optJSONObject("animal")?.let { a ->
            com.jarvis.client.net.AnimalOptions.decode(a.toString())?.let { setAnimal(it) }
        }
    }

    /** The PC has [doc] (a [toSyncDocument] it answered OK to). */
    fun markSent(doc: JSONObject) {
        doc.optString("face").takeIf { it.isNotEmpty() }?.let { noteSent(SHARED_FACE, _faceId.value, it) }
        doc.optJSONObject("bindings")?.let {
            noteSent(SHARED_BINDINGS, encode(_bindings.value), encode(parseBindings(it)))
        }
        doc.optString("galaxy").takeIf { it.isNotEmpty() }?.let { noteSent(SHARED_GALAXY, _galaxy.value.id, it) }
    }

    private fun unsent(key: String) = prefs.getBoolean("unsent_$key", false)

    private fun setUnsent(key: String, value: Boolean) = prefs.edit { putBoolean("unsent_$key", value) }

    private fun part(key: String, value: String) =
        SharedLook.Part(value, unsent(key), prefs.getString("seen_$key", null))

    private fun keepPart(key: String, part: SharedLook.Part) = prefs.edit {
        putBoolean("unsent_$key", part.unsent)
        putString("seen_$key", part.seen)
    }

    private fun fromPc(key: String, here: String, pc: String): String =
        SharedLook.read(part(key, here), pc).also { keepPart(key, it) }.value

    private fun noteSent(key: String, here: String, sent: String) =
        keepPart(key, SharedLook.sent(part(key, here), sent))

    /**
     * The spec's id for a state - lowercase, and checked against the spec's
     * own `states[].id` list by SpecDriftTest rather than assumed.
     */
    private val FaceState.wireId: String get() = name.lowercase()

    /**
     * Anything unreadable falls back to the defaults rather than throwing. A
     * corrupt preference must not be a phone that will not open.
     */
    private fun loadBindings(): Bindings = runCatching {
        val raw = prefs.getString(KEY_BINDINGS, null) ?: return Bindings.DEFAULTS
        parseBindings(JSONObject(raw))
    }.getOrDefault(Bindings.DEFAULTS)

    /**
     * Shared by [loadBindings] (a local document, possibly in the old
     * enum-keyed shape) and [applySyncDocument] (a synced document, always
     * wire-shaped). Anything unreadable falls back to the spec default for
     * that state rather than throwing - a corrupt or partial document must
     * not be a phone that will not open, or that loses every OTHER state's
     * choice over one bad entry.
     */
    private fun parseBindings(root: JSONObject): Bindings {
        val out = Bindings.DEFAULTS.byState.toMutableMap()
        for (state in FaceState.entries) {
            // Both shapes. The wire id is what is written now; the enum name is
            // what older installs have on disk, and dropping it would reset a
            // face the owner chose deliberately.
            val o = root.optJSONObject(state.wireId) ?: root.optJSONObject(state.name) ?: continue
            val pattern = Pattern.byId(o.optString("pattern")) ?: continue
            val colour = o.optString("color").takeIf { it.isNotEmpty() }?.let { Palette.byId[it] }
            // Params nested, falling back to the flat siblings of the old
            // shape. `optJSONObject` returns null rather than throwing when
            // the key is absent or is not an object.
            val pj = o.optJSONObject("params") ?: o
            // `isFinite`, because `optDouble` answers NaN for anything it
            // cannot coerce — and NaN is not caught by runCatching, so the
            // "anything unreadable falls back to the defaults" promise above
            // did not hold for it. NaN then survives every clamp in the
            // renderer (`NaN < 0.05` is false, so coerceAtLeast returns NaN),
            // reaches Color(), and `NaN.toInt()` is 0: the face renders pure
            // black on black, invisibly, and it persists across restarts
            // because it is in preferences.
            fun f(key: String): Float? =
                if (pj.has(key)) pj.optDouble(key).takeIf { it.isFinite() }?.toFloat() else null
            out[state] = Binding(
                pattern = pattern,
                color = colour,
                params = Params(
                    periodS = f("period_s"),
                    spanDeg = f("span_deg"),
                    offsetDeg = f("offset_deg"),
                    sat = f("sat"),
                    light = f("light"),
                    sharpness = f("sharpness"),
                    gain = f("gain"),
                    loud = pj.optString("loud").takeIf { it.isNotEmpty() }?.let { Palette.byId[it] },
                    // Kept only as one of the two values both apps know; anything
                    // else is dropped, so it falls back to ApprovalLook.DEFAULT's
                    // clock rather than carrying a word no renderer draws.
                    clock = pj.optString("clock")
                        .takeIf { it == com.jarvis.client.face.CLOCK_TICK || it == com.jarvis.client.face.CLOCK_SWEEP },
                ),
            )
        }
        return Bindings(out)
    }

    /**
     * [Look] as JSON, keyed in snake_case like the bindings. Every field is
     * written, so a later default change does not silently move a setting
     * the owner chose.
     */
    private fun encodeLook(l: Look): String = JSONObject().apply {
        put("face_fraction", l.faceFraction.toDouble())
        put("nav_always_shown", l.navAlwaysShown)
        put("glow", l.glow.toDouble())
        put("motion", l.motion.id)
        put("motion_style", l.motionChoice.style.id)
        put("motion_off", l.motionChoice.off.joinToString(",") { it.id })
        put("motion_speed", l.motionChoice.speed.id)
        put("anim_theme_colours", l.motionChoice.themeColours)
        put("startup_animation", l.startupAnimation.id)
        put("startup_speed", l.startupSpeed.toDouble())
        put("startup_colour", l.startupColour.id)
        put("still_animal", l.stillAnimal)
        put("compact", l.compact)
        put("sharp", l.sharp)
        put("text_scale", l.textScale.toDouble())
        put("text_font", l.textFont.id)
        put("edges", l.edges.id)
        put("transitions", l.transitions)
        put("glass", l.glass.id)
        put("glass_level", l.glassLevel.id)
        put("liquid", l.liquid)
        put("clear_glass", l.clearGlass)
        put("tabs_at_bottom", l.tabsAtBottom)
        put("liquid_clear", l.liquidClear)
        put("toggle_style", l.toggleStyle.id)
        put("needs_you_card", l.needsYouCard)
        put("tab_dots", l.tabDots)
        put("simple_home", l.simpleHome)
        put("answer_thumbs", l.answerThumbs)
        put("answer_steps", l.answerSteps)
        put("answer_usage", l.answerUsage)
        put("task_board", l.taskBoard)
        put("job_card", l.jobCard)
        put("make_room_for_approvals", l.makeRoomForApprovals)
        put("shrink_while_typing", l.shrinkWhileTyping)
        put("follow_reply", l.followReply)
        put("tap_face_opens_mind", l.tapFaceOpensMind)
    }.toString()

    /**
     * Same promise as [loadBindings]: anything unreadable falls back to the
     * default for that field, and a wholly unreadable record is the default
     * look. NaN is refused by `isFinite` for the reason [parseBindings] gives,
     * and [Look.clamped] pulls anything out of range back in.
     */
    /**
     * The "How see-through" slider. Before the two sets of glass controls were
     * one, the widgets had their own Low / Medium / High: with no glass theme
     * on, that pick wins, so nothing changes for the owner.
     */
    private fun seeThrough(o: JSONObject, d: Look): Int {
        val stored = o.optInt("liquid_clear", d.liquidClear)
        val themed = o.optBoolean("liquid") || o.optBoolean("clear_glass")
        if (themed || !o.has("glass_level")) return stored
        val level = GlassLevel.byId(o.optString("glass_level"))
        return if (GlassLevel.at(stored) == level) stored else level.seeThrough
    }

    private fun loadLook(): Look = runCatching {
        val raw = prefs.getString(KEY_LOOK, null) ?: return Look()
        val o = JSONObject(raw)
        val d = Look()
        fun f(key: String, default: Float): Float =
            if (o.has(key)) o.optDouble(key).takeIf { it.isFinite() }?.toFloat() ?: default else default
        fun b(key: String, default: Boolean): Boolean =
            if (o.has(key)) o.optBoolean(key, default) else default
        Look(
            faceFraction = f("face_fraction", d.faceFraction),
            // Three-way on purpose: a record that says `false` is an owner who
            // chose hidden, and a record that says nothing takes the default.
            // `b(..., d.navAlwaysShown)` would read the same here; this shape
            // is what `tabsRowShown` is unit-tested through.
            navAlwaysShown = tabsRowShown(
                if (o.has("nav_always_shown")) o.optBoolean("nav_always_shown") else null,
            ),
            glow = f("glow", d.glow),
            // A face kept on Calm before the one Motion setting (2026-12-21)
            // moves to Custom with faces held still, so it stays calm.
            motion = if (o.has("motion_style")) MotionPref.byId(o.optString("motion")) else MotionPref.FOLLOW,
            motionChoice = motionChoiceFrom(
                if (o.has("motion_style")) o.optString("motion_style") else null,
                o.optString("motion_off"),
                o.optString("motion"),
            ).copy(
                speed = com.jarvis.client.ui.theme.AnimationSpeed.byId(o.optString("motion_speed")),
                themeColours = b("anim_theme_colours", true),
            ),
            startupAnimation = com.jarvis.client.ui.theme.StartupStyle.byId(o.optString("startup_animation")),
            startupSpeed = f("startup_speed", 0f),
            startupColour = com.jarvis.client.ui.theme.StartupColour.byId(o.optString("startup_colour")),
            stillAnimal = b("still_animal", d.stillAnimal),
            compact = b("compact", d.compact),
            sharp = b("sharp", d.sharp),
            textScale = f("text_scale", d.textScale),
            textFont = FontPref.byId(o.optString("text_font")),
            edges = EdgePref.byId(o.optString("edges")),
            transitions = b("transitions", d.transitions),
            glass = if (o.has("glass")) GlassPref.byId(o.optString("glass")) else d.glass,
            glassLevel = GlassLevel.byId(o.optString("glass_level")),
            liquid = b("liquid", d.liquid),
            clearGlass = b("clear_glass", d.clearGlass),
            tabsAtBottom = b("tabs_at_bottom", d.tabsAtBottom),
            liquidClear = seeThrough(o, d),
            toggleStyle = SwitchStylePref.byId(o.optString("toggle_style")),
            needsYouCard = b("needs_you_card", d.needsYouCard),
            tabDots = b("tab_dots", d.tabDots),
            simpleHome = b("simple_home", d.simpleHome),
            answerThumbs = b("answer_thumbs", d.answerThumbs),
            answerSteps = b("answer_steps", d.answerSteps),
            answerUsage = b("answer_usage", d.answerUsage),
            taskBoard = b("task_board", d.taskBoard),
            jobCard = b("job_card", d.jobCard),
            makeRoomForApprovals = b("make_room_for_approvals", d.makeRoomForApprovals),
            shrinkWhileTyping = b("shrink_while_typing", d.shrinkWhileTyping),
            followReply = b("follow_reply", d.followReply),
            tapFaceOpensMind = b("tap_face_opens_mind", d.tapFaceOpensMind),
        ).clamped()
    }.getOrDefault(Look())

    private companion object {
        const val PREFS = "jarvis_appearance"
        const val KEY_THEME = "theme"
        const val KEY_FOLLOW_SYSTEM = "follow_system"
        const val KEY_FACE = "face"
        const val KEY_FACE_COLORS = "face_colors"
        const val KEY_BINDINGS = "bindings"
        const val KEY_GALAXY = "galaxy"
        const val KEY_SIMPLE_BY_MODE = "set_simple_home"
        const val KEY_SIMPLE_HANDLED = "simple_handled"
        const val SHARED_FACE = "face"
        const val SHARED_BINDINGS = "bindings"
        const val SHARED_GALAXY = "galaxy"
        const val KEY_FACE_SIZE = "face_size"
        const val KEY_PALETTE_SCHEME = "palette_scheme"
        const val KEY_LOOK = "look"
        const val KEY_PREFERRED_DARK = "preferred_dark"
        const val KEY_FACE_TUNING = "face_tuning"
        const val KEY_ANIMAL = "animal_shared"
        const val KEY_ANIMAL_MIGRATED = "animal_still_migrated"

        /**
         * 500ms crossfade plus 500ms dwell means two opposing swings can be no
         * closer than a second apart: 1.0 transitions/s against a budget of 3.
         */
        const val THEME_DWELL_MS = 500L

        val RANDOMISABLE = listOf(
            FaceState.IDLE, FaceState.LISTENING, FaceState.THINKING, FaceState.SPEAKING,
        )

        const val MIN_SEPARATION = 0.28f
    }
}

/**
 * How big the face is drawn on Home - or whether it is there at all.
 *
 * Extra large is the default (the owner, 2026-10-13). It was Large (260dp),
 * and he reported that on a real phone the face was "way too small" on every
 * option except Full screen, and that choosing a different size changed
 * nothing he could see. He was right, and the cause was in HomeScreen, not
 * here: a fixed size was only a MAXIMUM, so the face was capped by whatever
 * height the pane had left rather than by the size he picked - Large (260dp)
 * and Medium (200dp) both came out at the leftover and looked the same.
 * HomeScreen now grows the pane to hold the chosen size, and the default is
 * the largest size that still shows the chat under the face.
 *  - [fill]: the face grows to fill its panel instead of stopping at [sizeDp].
 *    Costs more to draw on every frame than a fixed size does.
 *  - [voiceOnly]: Home becomes the face and a microphone - the chat and the
 *    typing box step aside. HomeScreen brings the normal layout back on its
 *    own whenever something needs reading or deciding (an approval, a task
 *    running), and the status line stays on screen in every size.
 *  - [hidden]: no face on Home at all; the conversation takes the room. The
 *    status line carries what the face was saying - link, activity, lane.
 *
 * Small and Tiny were offered for a day and taken out at the owner's
 * request; a phone that saved either lands on Medium, the nearest one left,
 * rather than jumping back up to the default.
 */
enum class FaceSize(
    val id: String,
    val label: String,
    val sizeDp: Int,
    val fill: Boolean = false,
    val voiceOnly: Boolean = false,
    val hidden: Boolean = false,
) {
    FULL_SCREEN("full_screen", "Full screen", 260, fill = true, voiceOnly = true),
    EXTRA_LARGE("extra_large", "Extra large", 260, fill = true),
    LARGE("large", "Large", 260),
    MEDIUM("medium", "Medium", 200),
    HIDDEN("hidden", "Hidden", 0, hidden = true),
    ;

    companion object {
        val DEFAULT = EXTRA_LARGE

        /** Ids that were once offered and are not any more, and where they went. */
        private val RETIRED = mapOf("small" to MEDIUM, "tiny" to MEDIUM)

        /** Anything unknown or missing is the default, never a crash. */
        fun byId(id: String?): FaceSize =
            entries.firstOrNull { it.id == id } ?: RETIRED[id] ?: DEFAULT
    }
}

/**
 * How the face should move, on top of what the phone itself asks for.
 *
 * [FOLLOW] leaves it to the phone's own "remove animations" setting, as the
 * app always has. [CALM] slows the face's motion down whatever the phone
 * says. Neither ever speeds anything up, and neither touches the flash
 * limits in `face/Spec.kt`, which apply to every setting identically.
 *
 * [FULL] exists because the shared contract between the UI-audit slices
 * names it, but the Appearance screen does NOT offer it and every reader
 * should treat it exactly like [FOLLOW]. The audit's table has "Full" as a
 * choice, and the only thing it could add over Follow is overriding the
 * phone's own request for less motion - which is speeding motion up, and
 * the rule for this work is that motion settings may only reduce. Offering
 * it is the owner's decision to make, not a default to slip in.
 */
enum class MotionPref(val id: String, val label: String) {
    FOLLOW("follow", "Follow phone"),
    CALM("calm", "Calm"),
    FULL("full", "Full"),
    ;

    companion object {
        fun byId(id: String?): MotionPref = entries.firstOrNull { it.id == id } ?: FOLLOW
    }
}

/**
 * The stored Motion pick. With no `motion_style` yet, the old face-only Calm
 * ([oldPref] "calm") becomes Custom with faces held still; anything else is
 * Standard.
 */
fun motionChoiceFrom(style: String?, off: String?, oldPref: String?): MotionChoice {
    if (style == null) {
        return if (oldPref == MotionPref.CALM.id) {
            MotionChoice(MotionStyle.CUSTOM, setOf(MotionArea.FACES))
        } else {
            MotionChoice()
        }
    }
    val areas = off.orEmpty().split(",").mapNotNull { MotionArea.byId(it) }.toSet()
    return MotionChoice(MotionStyle.byId(style), areas)
}

/**
 * Whether the face should run in calm motion (FaceView's `calmMotion`).
 *
 * One rule, read by both places that draw a face - Home and the Appearance
 * preview - so the preview never shows a speed Home will not. Calm when the
 * owner picked Calm, or when they left it on Follow and the phone itself asks
 * for less motion (animations off, the same flag `Motion.reduced` reads).
 * [MotionPref.FULL] is treated as Follow, for the reason its KDoc gives: it
 * may never override the phone's own request for less motion.
 */
fun MotionPref.calmFace(phoneAsksLessMotion: Boolean): Boolean = when (this) {
    MotionPref.CALM -> true
    MotionPref.FOLLOW, MotionPref.FULL -> phoneAsksLessMotion
}

/**
 * The line around each panel. Stored here as the phone's own choice; the
 * theme code draws it (`ui/theme`'s own edge enum is mapped from this by id,
 * so the two can be renamed independently without a stored preference
 * breaking).
 */
enum class EdgePref(val id: String, val label: String) {
    HAIRLINE("hairline", "Hairline"),
    BEVEL("bevel", "Bevel"),
    NONE("none", "None"),
    ;

    companion object {
        fun byId(id: String?): EdgePref = entries.firstOrNull { it.id == id } ?: HAIRLINE
    }
}

/**
 * How switches move (2026-12-20, the owner: "All, by importance"). The names
 * match the theme's `SwitchStyle`, which says what each one does.
 */
enum class SwitchStylePref(val id: String, val label: String) {
    IMPORTANCE("importance", "By importance"),
    CHARGE("charge", "Charge up everywhere"),
    DROP("drop", "Liquid drop everywhere"),
    PLAIN("plain", "Plain"),
    ;

    companion object {
        /** Anything unknown, or a record saved before this existed, is the default. */
        fun byId(id: String?): SwitchStylePref = entries.firstOrNull { it.id == id } ?: PLAIN
    }
}

/**
 * The glass look (2026-12-19, the owner: "I really like the glass widgets on
 * ios. Can we integrate the full glass widgets as an option into atlas").
 * On by default since 2026-12-24. On: the home screen widgets go see-through (floating things
 * only, 2026-12-22). High Contrast keeps them solid whatever this says.
 */
enum class GlassPref(val id: String, val label: String) {
    OFF("off", "Off"),
    ON("on", "On"),
    ;

    companion object {
        /**
         * An older "full" or "lite" is On. Anything unknown is Off.
         */
        fun byId(id: String?): GlassPref =
            if (id == "full" || id == "lite") ON else entries.firstOrNull { it.id == id } ?: OFF
    }
}

/**
 * How see-through the glass look is (2026-12-23). Medium unless picked. It
 * only changes the widgets' tint; High Contrast keeps them solid anyway.
 */
enum class GlassLevel(val id: String, val label: String) {
    LOW("low", "Low"),
    MEDIUM("medium", "Medium"),
    HIGH("high", "High"),
    ;

    /** Where this strength sits on the 0-100 "How see-through" slider. */
    val seeThrough: Int get() = when (this) { LOW -> 20; MEDIUM -> 50; HIGH -> 80 }

    /** One step [more] see-through, or less, stopping at the ends. */
    fun step(more: Boolean): GlassLevel =
        entries[(ordinal + if (more) 1 else -1).coerceIn(0, entries.lastIndex)]

    companion object {
        /** Anything unknown, or a record saved before this existed, is Medium. */
        fun byId(id: String?): GlassLevel = entries.firstOrNull { it.id == id } ?: MEDIUM

        /** The widget strength for a slider value. */
        fun at(seeThrough: Int): GlassLevel = when {
            seeThrough < 34 -> LOW
            seeThrough > 66 -> HIGH
            else -> MEDIUM
        }
    }
}

/**
 * The Font setting (2026-12-22): the phone's own font (Atlas's usual look
 * here), or Atkinson Hyperlegible, made for easy reading.
 */
enum class FontPref(val id: String, val label: String) {
    STANDARD("atlas", "Standard"),
    EASY("easy", "Easy to read"),
    ;

    companion object {
        /**
         * "system" is the PC's word for its plain font; here that is the
         * standard one. Anything unknown is Standard too.
         */
        fun byId(id: String?): FontPref = entries.firstOrNull { it.id == id } ?: STANDARD
    }
}

/**
 * Everything about how this phone looks that is not the theme, the face,
 * the state colours or the face size - which each keep the key they always
 * had, so nothing an existing install chose moves.
 *
 * Appearance only. Nothing here reaches the desktop or its settings: the
 * phone's rule against deep config editing is about the backend, and this
 * is a paint choice on one screen.
 *
 * A record the phone saved before the presets were removed may still carry
 * a "based_on" key; [loadLook] simply does not read it.
 */
data class Look(
    /** The face's share of Home, 0.20..0.85. The rest is the conversation. */
    val faceFraction: Float = DEFAULT_FACE_FRACTION,
    /**
     * The tabs row on Home: always shown (true) or hidden until swiped.
     *
     * Shown by default since 2026-10-05 - the ease-of-use audit's do-first
     * table, row 3 ("Phone: show the way around", docs/EASE-OF-USE-AUDIT-
     * 2026-09-27.md: `navAlwaysShown = false` today; keep "hide" as an
     * Appearance option). Brain, Inbox, Live, Appearance and Help were one
     * swipe and one 14x8 dp chevron away from anyone who did not already know
     * they were there. (Reminders is in Appearance's place in the row since
     * 2026-11-02 - Appearance is Settings-only now - but the setting itself is
     * unchanged: the row is still shown or hidden as a whole.)
     *
     * The default moving does NOT move an owner who already chose. Every
     * field of this record is written on save ([encodeLook] says why), so a
     * record that says `nav_always_shown: false` means he chose hidden and
     * [loadLook] reads it back as false; only a record with no such key - a
     * fresh install, or one saved before this field existed - takes the new
     * default. That is why this is a plain flip and not a migration.
     */
    val navAlwaysShown: Boolean = true,
    /**
     * Multiplier on the face's glow, 0.25..1. The caller multiplies it with
     * the theme's own `Chrome.postScale`, so it can only ever dim the glow
     * below the theme's level, never brighten it past that.
     */
    val glow: Float = 1f,
    val motion: MotionPref = MotionPref.FOLLOW,
    /** The one Motion setting, 2026-12-21. See [MotionChoice]. */
    val motionChoice: MotionChoice = MotionChoice(),
    /** The start-up animation (ui/StartupAnimation.kt). This phone only. */
    val startupAnimation: com.jarvis.client.ui.theme.StartupStyle = com.jarvis.client.ui.theme.StartupStyle.RIBBON,
    /** 0.25..2, or 0 for the picture's own usual speed. */
    val startupSpeed: Float = 0f,
    val startupColour: com.jarvis.client.ui.theme.StartupColour = com.jarvis.client.ui.theme.StartupColour.THEME,
    /**
     * "Keep the animal still" as this phone kept it before 2026-09-28's
     * "Animal options" made it shared with the desktop (kept on the PC now,
     * [AppearanceStore.animal]). Still read for two things only: the
     * one-time move of an "on" to the PC (JarvisRuntime.moveOldStill), and
     * an older PC that cannot share it yet (the Animal options section then
     * offers the switch here, on this phone only). What the face uses is
     * [com.jarvis.client.net.AnimalOptions.effectiveStill].
     */
    val stillAnimal: Boolean = false,
    /** Tighter padding and list spacing. */
    val compact: Boolean = false,
    /** Square-ish corners instead of rounded ones. */
    val sharp: Boolean = false,
    /**
     * Multiplier on top of the phone's own text size, 0.9..1.3. 1 means
     * "follow the phone": the phone's font-scale setting still applies
     * underneath whatever this is, so there is no separate "follow" value.
     */
    val textScale: Float = 1f,
    /** The font. See [FontPref]. */
    val textFont: FontPref = FontPref.STANDARD,
    val edges: EdgePref = EdgePref.HAIRLINE,
    /**
     * Screen changes fade and slide. Off when false - and also off whenever
     * the phone asks for less motion, whatever this says.
     */
    val transitions: Boolean = true,
    /**
     * The glass look. See [GlassPref]. This, [tabDots] and [jobCard] start on
     * since 2026-12-24 (the owner: "default as on (especially the visual)").
     * As with [navAlwaysShown], a phone that saved a look before keeps what
     * the record says; it is asked once instead (net/Offers.kt).
     */
    val glass: GlassPref = GlassPref.ON,
    /** How see-through the glass look is. See [GlassLevel]. */
    val glassLevel: GlassLevel = GlassLevel.MEDIUM,
    /** The Aurora Glass theme (2026-12-30, ui/theme/Liquid.kt). Off to start. */
    val liquid: Boolean = false,
    /** How see-through it is, 0 to 100. */
    val liquidClear: Int = com.jarvis.client.ui.theme.LiquidGlass.CLEAR_DEFAULT,
    /** The Liquid Glass theme. Never on together with [liquid]. */
    val clearGlass: Boolean = false,
    /** Home's tabs at the foot of the chat rather than at the top (the default). */
    val tabsAtBottom: Boolean = false,
    /** How switches move. See [SwitchStylePref]. */
    val toggleStyle: SwitchStylePref = SwitchStylePref.PLAIN,
    /**
     * The floating "Atlas needs you" card (2026-12-19, net/NeedsYouCard.kt):
     * off by default; while on, it takes the place of the "Open the card" line.
     */
    val needsYouCard: Boolean = false,
    /**
     * Dots on Home's tabs row (2026-12-19, ui/TabDots.kt): a small dot on a
     * tab while something there waits for you. On by default since 2026-12-24.
     */
    val tabDots: Boolean = true,
    /**
     * Simple Home (2026-12-26, the owner's "Tidy plus Simple Home"): Home shows
     * only Atlas's face, the chat and the typing box. Off by default. The
     * safety signs, approval cards and the Stop card stay (ui/screens/SimpleHome.kt).
     */
    val simpleHome: Boolean = false,
    /**
     * Thumbs under every answer (2026-12-19): the existing Right and Wrong
     * marks as thumbs up and down right under the answer, not only in its
     * menu. Off by default; the marks themselves are unchanged.
     */
    val answerThumbs: Boolean = false,
    /**
     * Steps under answers (2026-12-19, net/AnswerSteps.kt): a short
     * checklist of the tools the answer used, by name. Off by default.
     */
    val answerSteps: Boolean = false,
    /** Tokens and speed under the latest answer (net/AnswerUsage.kt). Off by default. */
    val answerUsage: Boolean = false,
    /** The task board (2026-12-19, net/TaskBoard.kt): lanes over Jobs. Off by default. */
    val taskBoard: Boolean = false,
    /** Job cards under answers (2026-12-19, net/JobCard.kt). On by default since 2026-12-24. */
    val jobCard: Boolean = true,

    // Behaviour switches -----------------------------------------------------
    /**
     * Shrink the face while an approval is waiting, so Approve and Deny are
     * on screen. It only moves the layout; it never decides anything.
     */
    val makeRoomForApprovals: Boolean = true,
    /** Shrink the face while the keyboard is open. */
    val shrinkWhileTyping: Boolean = true,
    /** Keep the newest words of a streaming reply in view. */
    val followReply: Boolean = true,
    /** Tapping the face opens Mind. False: it does nothing. */
    val tapFaceOpensMind: Boolean = true,
) {
    /** Every number pulled into its range, and NaN back to its default. */
    /** The one "Glass" choice these three flags add up to. */
    val glassChoice: com.jarvis.client.ui.theme.GlassChoice
        get() = when {
            clearGlass -> com.jarvis.client.ui.theme.GlassChoice.LIQUID
            liquid -> com.jarvis.client.ui.theme.GlassChoice.AURORA
            glass == GlassPref.ON -> com.jarvis.client.ui.theme.GlassChoice.FROSTED
            else -> com.jarvis.client.ui.theme.GlassChoice.OFF
        }

    fun withGlass(choice: com.jarvis.client.ui.theme.GlassChoice): Look = copy(
        glass = if (choice == com.jarvis.client.ui.theme.GlassChoice.OFF) GlassPref.OFF else GlassPref.ON,
        liquid = choice == com.jarvis.client.ui.theme.GlassChoice.AURORA,
        clearGlass = choice == com.jarvis.client.ui.theme.GlassChoice.LIQUID,
    )

    /** The one "How see-through" slider: the app's panes and the widgets. */
    fun withSeeThrough(value: Int): Look = value.coerceIn(0, 100).let {
        copy(liquidClear = it, glassLevel = GlassLevel.at(it))
    }

    fun clamped(): Look = copy(
        faceFraction = faceFraction.orIfNotFinite(DEFAULT_FACE_FRACTION)
            .coerceIn(MIN_FACE_FRACTION, MAX_FACE_FRACTION),
        glow = glow.orIfNotFinite(1f).coerceIn(MIN_GLOW, 1f),
        textScale = textScale.orIfNotFinite(1f).coerceIn(MIN_TEXT_SCALE, MAX_TEXT_SCALE),
        liquidClear = liquidClear.coerceIn(0, 100),
        liquid = liquid && !clearGlass,
    )

    companion object {
        /** Home's own limits: neither pane may be dragged away entirely. */
        const val DEFAULT_FACE_FRACTION = 0.75f
        const val MIN_FACE_FRACTION = 0.20f
        const val MAX_FACE_FRACTION = 0.85f

        /** Glow only ever dims, and never so far the face disappears. */
        const val MIN_GLOW = 0.25f

        const val MIN_TEXT_SCALE = 0.9f
        const val MAX_TEXT_SCALE = 1.3f

        private fun Float.orIfNotFinite(default: Float): Float = if (isFinite()) this else default
    }
}

/**
 * Whether the tabs row on Home is always shown, from what the stored record
 * says - or, when it says nothing, from the default.
 *
 * `stored` is `nav_always_shown` read out of the saved look record, or null
 * when the record does not mention it at all: a fresh install, or a record
 * saved before the field existed. Those take the default, which is "shown"
 * since 2026-10-05. A record that says `false` is an owner who chose "Hidden
 * until swiped", and it stays hidden - the default moving must never overwrite
 * a choice. [AppearanceStore.loadLook] is the only caller; it is a function of
 * its own so this three-way rule can be unit-tested without org.json, which a
 * JVM test only has as a stub.
 */
fun tabsRowShown(stored: Boolean?): Boolean = stored ?: Look().navAlwaysShown
