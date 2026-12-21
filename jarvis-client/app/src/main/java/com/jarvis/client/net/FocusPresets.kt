package com.jarvis.client.net

import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.put

/**
 * The focus presets: combinations of local models, chosen for a kind of work,
 * each explained in the PC's own words before the owner uses it.
 *
 * ONE contract for both apps: `backend/jarvis_presets.py` supplies every word
 * here (`preset.title`, `focus`, `what`, `cost`, `worse`, the model and lane
 * labels); a client must never write its own description of a preset or name a
 * model itself. The generated fixture both apps build against is
 * `backend/fixtures/work_presets.json` (tools/gen_work_presets.py; regenerate,
 * never hand-edit), and [FocusPresetsTest] reads that real file.
 *
 * The new contract's answer carries the `presets[]` rows (the PC's own list -
 * no count typed here), the PC's `hardware` (with the `questionnaire`) and
 * `recommendations`, the saved `chosen` id when the PC has one, and the lane
 * the PC's chat points at right now (`active_lane`, and the same lane in the
 * PC's own words as `lane`). This object keeps those blocks so the client
 * parses the WHOLE shape rather than only the rows; what the screens draw is
 * [presets], [chosen] and the live lane. The chip and the plate render one row
 * per preset, never a hardcoded list.
 *
 * WHAT A PRESS ASKS FOR (the sentence's rule, and what the PC sends about it).
 * On the route both apps' own preset controls call (`POST /api/work/apply`)
 * EVERY row in `presets[]` applies with NO approval card - the heavy ones too
 * since 2026-11-16 - and the ONE row that still raises a card is Cloud, which
 * the PC sends as a separate `cloud_preset` row, never inside `presets[]`.
 * The contract carries NO per-row card field: `apply` is action/route/
 * lane_start/auto only, on the GET answer and on the apply answer alike, so
 * [HOW_PICKING_WORKS] cannot be derived and is plain words instead of a typed
 * id list (a client never names a preset; that is how the old sentence drifted).
 * The day the PC sends a per-row `carded` flag the sentence must be derived
 * from it - [FocusPresetsTest] fails then, on purpose, so this note is read.
 *
 * WHAT "CURRENT" MEANS. [chosen] is what the PC saved as picked; `active_lane`
 * is the lane its chat uses now. They can disagree after the PC restarts or
 * reconciles a dead pooled lane, so a row is marked [CHOSEN] only while the
 * PC's own lane agrees with the preset's, and [CHOSEN_NOT_RUNNING] otherwise.
 * Neither field names a MODEL, so the phone says which LANE answers, never
 * which model is loaded - a same-lane model switch is invisible here, and a
 * running-model field is the thing that would settle it (see the PR body).
 *
 * Generic over the list: the owner added `general_uncensored` as a fifth
 * preset and may change Agentic+Vision's model after a measurement, so this
 * object never hardcodes an id, a count, a model name or a lane. A
 * `pending: true` preset is drawn with the PC's own "being prepared" words and
 * no apply button.
 *
 * ONE action: using a preset posts the single apply action the contract names
 * (`apply.apply_route`, today `/api/work/apply`; an older contract only names
 * `switch_route`, which is the existing switch_model card). The body for the
 * apply route is `{"preset": "<id>"}` - the body its backend test expects -
 * and the fallback switch route keeps the existing `{"ref": "<model>"}` body.
 * Nothing is automatic ([Apply.auto] must be false), nothing is posted while
 * the link is stale, and a success never means the switch happened - the
 * caller re-reads the list.
 *
 * THE MEASURED SPEED IS ON THE ROW, NOT BEHIND A TAP (the owner's ask,
 * 2026-11-17). It lives inside each preset's existing `measured` object:
 * `tok_s` is the number, `tok_s_on` the day it was measured (`2026-11-17`) and
 * `tok_s_note` the PC's own sentence about the measurement. A PC that has not
 * been updated yet sends `tok_s` alone, and the row still draws the number with
 * no day and no note - the shipped shape must never read as "not measured". A
 * missing or null `tok_s` IS not measured: never 0 and never a pass.
 * [speedLine] is the row's own words and [speedSpoken] the same line as words
 * for a screen reader.
 */
object FocusPresets {

    const val PATH = "/api/work"

    /** The contract's own apply route (presets.patch, 2026-10-18). */
    const val APPLY_PATH = "/api/work/apply"

    // ---- local UI labels only; every word about a preset comes from the contract ----
    const val TITLE = "Focus presets"
    const val KICKER = "What are you working on?"
    const val CHOOSE = "Choose a preset"
    const val NO_CHOICE = "No preset chosen"
    const val USE_THIS = "Use this preset"

    /**
     * The box at the top of the list: what is loading, what is in use, or that
     * the pick is not what is running. Null when the PC does not say. "In use"
     * needs the PC to have named both its saved pick and its lane.
     */
    fun statusBox(
        view: View,
        busyId: String?,
        notice: String? = null,
        noticeId: String? = null,
    ): Pair<String, Boolean>? {
        // A press that did not work is said at the top, with the PC's reason
        // (owner's report 2026-12-04: the reason sat far below the button).
        if (busyId == null && notice != null && noticeId != null && pressFailed(notice)) {
            val name = view.preset(noticeId)?.title ?: noticeId
            return "$name did not load. $notice" to false
        }
        if (busyId != null) {
            val name = view.preset(busyId)?.title ?: busyId
            return "Loading $name... this can take a few minutes." to false
        }
        val chosen = view.current ?: return null
        // The PC read its own lane and found a DIFFERENT model loaded (field
        // report 2026-12-10, D6): say which one is really answering.
        view.answering?.takeIf { it.mismatch }?.let {
            return "Not loaded: you picked ${chosen.title}, but ${it.model} is answering instead." to false
        }
        if (runningKey(view) == null) return null
        return if (chosenNotRunning(view)) {
            "Not loaded: you picked ${chosen.title}, but your PC is running something else." to false
        } else {
            "\u2713 In use now: ${titleWithMemory(chosen)}" to true
        }
    }

    /**
     * The memory size (context window) this preset runs at, in the PC's own
     * numbers: the saved slider choice (`windows.chosen`) when the preset has a
     * slider, else the preset's own `context`. Null when the PC sends neither -
     * nothing is guessed. (Owner's report 2026-12-11: the menu named the
     * selected preset but not its window.)
     */
    fun contextTokens(preset: Preset): Int? =
        (preset.windows?.chosen ?: preset.context)?.takeIf { it > 0 }

    /** "64K memory": the stop's own label when it has one, else tokens / 1024. Null when unknown. */
    fun memoryWords(preset: Preset): String? {
        val tokens = contextTokens(preset) ?: return null
        val label = preset.windows?.stops?.firstOrNull { it.ctx == tokens }?.label
            ?: "${Math.round(tokens / 1024.0)}K"
        return "$label memory"
    }

    /** "General \u00b7 64K memory", or just the title when the PC names no size. */
    fun titleWithMemory(preset: Preset): String =
        memoryWords(preset)?.let { "${preset.title} \u00b7 $it" } ?: preset.title

    /** True when a press's sentence says it did not work, or could not be confirmed. */
    fun pressFailed(notice: String): Boolean =
        notice.startsWith("Not changed") || notice == COULD_NOT_CONFIRM

    /** The memory-size slider's one sentence - the same words the desktop's Presets menu says. */
    const val WINDOW_WORDS =
        "How much a conversation can hold before it forgets the start. A bigger size is " +
            "slower. Picking one applies this preset at that size."
    const val CHOSEN = "Current"
    /**
     * The mark when the PC saved this preset but its chat is on a DIFFERENT
     * lane now (the restart/reconcile case). "Current" beside a row that is not
     * running is the same lie as a switch drawn as off before the PC answered,
     * so the row says what it really is.
     */
    const val CHOSEN_NOT_RUNNING = "Chosen - not running now"
    /** The chip's short form of [CHOSEN_NOT_RUNNING], after the preset's name. */
    const val NOT_RUNNING = "not running"
    /**
     * What the plate says ONE press does, before the rows. Plain words, no
     * preset id and no model in it: a client must never name a preset (that is
     * how the old "Coding and Medical raise one approval card" sentence drifted
     * from the PC). Every claim is the PC's rule for the route both apps' own
     * preset controls call: a local row applies at once with no card (the heavy
     * ones included since 2026-11-16), the old model stops first, a heavy row
     * fills all three cards, the same preset asked for in chat still asks, and
     * Cloud - the one row still carded, and the one row this list does not
     * draw - is chosen from the PC's menu or in chat, never here. It is a
     * constant so [FocusPresetsTest] holds it against the PC's own proof
     * instead of a composable hiding the words where no test can read them.
     */
    const val HOW_PICKING_WORKS =
        "Presets choose the local model and card for the work you are about to do. " +
            "Picking one applies the change straight away, with no approval card: the " +
            "old model stops first, and cold loads on this PC measured about 12 " +
            "seconds to about a minute. A heavy preset also fills all three cards " +
            "while it runs - its row says what that costs. Asking for the same " +
            "preset in chat still asks you first; Cloud is the one row whose own " +
            "pick still raises one card, and it is chosen on the PC's menu or in " +
            "chat, never from this list."
    const val WHY = "What it is for:"
    const val COST = "What it costs:"
    const val WORSE = "What it is worse at:"
    /** The PC's own two or three sentences on why this model was picked (2026-12-20). */
    const val MODEL_REASON = "Why this model:"
    /** The row's unit; the short form the owner asked to see (`38.1 tok/s`). */
    const val TOK_S = "tok/s"
    /**
     * The row's honest answer when the contract has no number - a missing
     * field and an explicit null are the same thing here, never 0 and never a
     * pass. [speedSpoken] says it in words for a screen reader.
     */
    const val NOT_MEASURED = "Speed: not measured"
    /** [NOT_MEASURED] spoken out, so a screen reader hears a sentence. */
    const val NOT_MEASURED_SPOKEN = "Speed not measured."
    const val MODELS = "Model and card:"
    const val HELPER = "Second worker:"
    const val PENDING = "Being prepared"
    /**
     * A second press while one preset is still being loaded is answered with
     * this and posts nothing: one load at a time. The row's own button says
     * [PENDING] while it waits (owner report 2026-11-21: a load that outlives
     * the screen must never look pressable again).
     */
    const val ALREADY_APPLYING = PENDING + " - wait for that one to finish."
    /**
     * The notice when the PC answered the apply but did not report the pressed
     * preset's own lane active within the wait ([com.jarvis.client.JarvisRuntime]'s
     * two minutes). An honest stop, not a failure: the load may still be
     * going, so nothing is re-posted and nothing is claimed either way.
     */
    const val COULD_NOT_CONFIRM =
        "Your PC accepted the preset, but did not report it running within two " +
            "minutes. It may still be loading - open this again to check."
    /**
     * The notice once the re-reads showed the pressed preset's own lane
     * active, when the PC's apply answer carried no sentence of its own
     * ([applyWords] wins over this). It names no model: the phone can see a
     * LANE, never which model is loaded (see the top of this object).
     */
    const val APPLIED = "Preset applied - your PC's chat is on that preset's lane now."
    /**
     * The COST of a heavy preset: all three cards at once, and the other models
     * paused while it runs. It is not a refusal any more (2026-11-02): the PC
     * has a pooled both-card lane, so the phone offers the preset and this is
     * what it says trying it means. The PC sends its own `heavy_words`; this is
     * the fallback for an older PC, and the same sentence both desktop copies
     * carry.
     */
    const val HEAVY_COST =
        "This preset needs all three cards at once as one pooled lane. While it runs, " +
            "the everyday model is paused - it comes back when you apply another " +
            "preset. Loading it takes up to about a minute."
    const val APPLY_UNPUBLISHED =
        "The PC has not published this preset's apply action yet, so nothing can be asked here."
    const val STALE =
        "Not connected to the desktop, so using a preset waits until the link is back."
    const val UPDATE =
        "This PC's Atlas does not have focus presets yet. Update the backend, then open this again."
    const val ASKING = "Asking your PC for the focus presets…"
    const val WAITING =
        "Asked. Your PC raises one approval card; nothing changes until you approve it."
    const val NOTHING_CHANGED = "Nothing was changed."

    /**
     * The phone's ONE read-only sentence about the PC's cloud setting (2026-10-27).
     * The phone never offers the switch: turning escalation ON is a loosening
     * that needs the approval card only the PC's own command path holds, so the
     * phone only says what the PC has already decided.
     */
    fun cloudLine(cloud: Cloud): String = when {
        cloud.escalateOn && cloud.provider.isNotBlank() ->
            "The cloud may answer hard questions through ${cloud.provider} - set on your PC."
        cloud.escalateOn -> "The cloud may answer hard questions - set on your PC."
        else -> "Cloud escalation is off - set on your PC."
    }

    data class Lane(val key: String, val card: String, val port: Int?, val words: String)

    data class Helper(val model: String, val lane: Lane, val context: Int?)

    /**
     * A preset's measured numbers, from the one nested `measured` object.
     * [tokensPerSecond] is `measured.tok_s` - null means NOT measured, so a
     * missing field and an explicit null are the same answer (never 0 and
     * never a pass). [measuredOn] is `measured.tok_s_on` and [note] is
     * `measured.tok_s_note`; both stay null on a PC that has not been updated
     * yet, and the number is drawn then with no day and no note.
     */
    data class Measured(
        val tokensPerSecond: Double?,
        val sizeGib: Double?,
        val vramGib: Double?,
        val spillGib: Double?,
        val measuredOn: String? = null,
        val note: String? = null,
    )

    /**
     * The ONE action for this preset, exactly as the contract names it. [route]
     * is the contract's own apply route when it publishes one; older contracts
     * only carry [switchRoute], which is the existing switch_model card, and
     * that is then the action. [auto] must stay false.
     */
    data class Apply(
        val action: String,
        val route: String?,
        val body: JsonObject?,
        val switchRoute: String?,
        val laneStart: Boolean,
        val auto: Boolean,
    ) {
        /** The route to post, or null when the contract names no action yet. */
        val postRoute: String? get() = route ?: switchRoute
    }
    data class Preset(
        val id: String,
        val title: String,
        val focus: String,
        val what: String,
        val cost: String,
        val worse: String,
        val model: String,
        val lane: Lane,
        val context: Int?,
        val helper: Helper?,
        val measured: Measured?,
        val pending: Boolean,
        /** true when the preset's model needs all three cards together (the PC's words say why). */
        val heavyMode: Boolean,
        /** The PC's own plain-words COST of a heavy preset; "" for every other one. */
        val heavyWords: String = "",
        val apply: Apply,
        /** The memory-size slider's measured stops (2026-12-02), or null when the preset has none. */
        val windows: Windows? = null,
        /** Two or three plain sentences on why this model, with only the deciding numbers; "" when the PC sends none. */
        val whyModel: String = "",
    )

    /** One measured memory size: [ctx] tokens, its short [label] ("64K") and the PC's plain [words]. */
    data class WindowStop(val ctx: Int, val label: String, val words: String)

    /** The PC's `windows` block: only measured stops, and the one it has [chosen]. */
    data class Windows(val chosen: Int?, val stops: List<WindowStop>)

    /**
     * `active_lane: {key, base_url}` - the lane the PC's chat points at right
     * now. [key] is the PC's own lane key ("main", "pooled") and null when the
     * address is not a lane the PC knows. It names a LANE, never a preset: many
     * presets share one lane, and it does not name the loaded model either.
     */
    data class ActiveLane(val key: String?, val baseUrl: String?)

    /**
     * `lane: {key, card, words, label, ready, why}` - the same lane in the PC's
     * own words (`live_status`), so the screen can say what is running without
     * writing a sentence of its own. `ready == false` means the PC has applied
     * no preset yet and [why] is its own reason.
     */
    data class LaneNow(
        val key: String?,
        val card: String,
        val words: String,
        val label: String,
        val ready: Boolean,
        val why: String,
    )

    /**
     * `answering: {matches, model}` - what the PC's own lane really holds
     * (2026-12-08). [mismatch] is true ONLY for an explicit `matches: false`
     * with a model named; a missing or null `matches` is "not known", never a
     * claim either way.
     */
    data class Answering(val matches: Boolean?, val model: String) {
        val mismatch: Boolean get() = matches == false && model.isNotBlank()
    }

    data class View(
        val presets: List<Preset>,
        val chosen: String?,
        val found: String?,
        val switchPath: String?,
        /** The PC's own cards, as the answer sends them (`detected`). */
        val hardware: JsonObject? = null,
        /** The detected-card block, whichever shape carried it. */
        val detected: JsonObject? = null,
        /** focus/priority choices and answers (inside `hardware` in the fixture; top-level live). */
        val questionnaire: JsonObject? = null,
        /** The 1/2/3-GPU rows the PC worked out; parsed, not drawn by this feature yet. */
        val recommendations: JsonObject? = null,
        /** The lane the PC's chat points at right now (a lane, never a preset). */
        val activeLane: ActiveLane? = null,
        /** The same lane in the PC's own words; older PCs send none. */
        val laneNow: LaneNow? = null,
        val applyPath: String? = null,
        /**
         * The PC's cloud block on the same answer (additive, 2026-10-27; older
         * PCs send none and this stays null). READ ONLY - the phone draws one
         * sentence from it and offers no control.
         */
        val cloud: Cloud? = null,
        /** What the lane really holds; null on an older PC. */
        val answering: Answering? = null,
        /**
         * The preset the PC loads by itself when Atlas starts
         * (`startup_preset`, 2026-11-22); null on a PC that sends none.
         * Set and cleared through [StartupPreset].
         */
        val startup: StartupPreset.Saved? = null,
    ) {
        fun preset(id: String): Preset? = presets.firstOrNull { it.id == id }
        val current: Preset? get() = chosen?.let(::preset)
    }

    /**
     * `cloud: {provider, providers, escalate: {on, why}}` - the additive block
     * the PC sends beside the presets. [provider] is the one provider the PC
     * would use; [escalateOn] is the PC's own "escalate to the cloud when the
     * work is too complex" file, [why] its own sentence when it has one.
     */
    data class Cloud(val provider: String, val escalateOn: Boolean, val why: String)

    sealed interface Read {
        data object NotAsked : Read
        data class Loaded(val view: View) : Read
        data class Failed(val words: String) : Read
    }

    /** Parses the one contract shape. Null when there is no `presets` array. */
    fun parse(root: JsonObject): View? {
        val array = root["presets"] as? JsonArray ?: return null
        val presets = array.mapNotNull { element ->
            val o = element as? JsonObject ?: return@mapNotNull null
            val id = o.str("id") ?: return@mapNotNull null
            val title = o.str("title") ?: id
            val lane = parseLane(o.obj("lane")) ?: return@mapNotNull null
            val apply = parseApply(o.obj("apply")) ?: return@mapNotNull null
            Preset(
                id = id,
                title = title,
                focus = o.str("focus").orEmpty(),
                what = o.str("what").orEmpty(),
                cost = o.str("cost").orEmpty(),
                worse = o.str("worse").orEmpty(),
                model = o.str("model").orEmpty(),
                lane = lane,
                context = o.int("context"),
                helper = o.obj("helper")?.let { h ->
                    val helperLane = parseLane(h.obj("lane")) ?: return@let null
                    Helper(h.str("model").orEmpty(), helperLane, h.int("context"))
                },
                measured = parseMeasured(o),
                pending = o.bool("pending") ?: false,
                heavyMode = o.bool("heavy_mode") ?: false,
                heavyWords = o.str("heavy_words").orEmpty(),
                apply = apply,
                windows = parseWindows(o.obj("windows")),
                whyModel = o.str("why_model").orEmpty(),
            )
        }
        if (presets.isEmpty()) return null
        val chosen = root.str("chosen")
            ?: root.str("chosen_id")
            ?: root.str("current")
            ?: presets.firstOrNull { it.id == root.str("current_id") }?.id
            ?: presets.firstOrNull { root.bool("chosen") == true }?.id
        // The live GET /api/work answer (jarvis_presets.live_status) carries
        // `hardware` as the detected-card block and `questionnaire` beside it;
        // the generated fixture's `hardware` wraps both. Accept both, keep the
        // apply path parsed, and parse BOTH live-lane blocks: `active_lane` is
        // the pointer the PC keeps and `lane`/`lane_status` carries the same
        // answer in its own words. The chip and the plate now draw the lane, so
        // the running-vs-picked state is read here, not in a composable.
        val hardware = root.obj("hardware")
        val detected = hardware?.obj("detected") ?: hardware
        val questionnaire = hardware?.obj("questionnaire") ?: root.obj("questionnaire")
        return View(
            presets = presets,
            chosen = chosen,
            found = root.str("found"),
            switchPath = root.str("switch_path"),
            hardware = hardware,
            detected = detected,
            questionnaire = questionnaire,
            recommendations = root.obj("recommendations"),
            activeLane = parseActiveLane(root.obj("active_lane")),
            laneNow = parseLaneNow(root.obj("lane") ?: root.obj("lane_status")),
            applyPath = root.str("apply_path"),
            startup = StartupPreset.parse(root.obj("startup_preset")),
            answering = root.obj("answering")?.let { a ->
                Answering(a.bool("matches"), a.str("model").orEmpty())
            },
            cloud = root.obj("cloud")?.let { c ->
                val escalate = c.obj("escalate")
                Cloud(
                    provider = c.str("provider").orEmpty(),
                    escalateOn = escalate?.bool("on") ?: false,
                    why = escalate?.str("why").orEmpty(),
                )
            },
        )
    }

    fun readOf(result: ApiResult<JsonObject>): Read = when (result) {
        is ApiResult.Ok -> parse(result.value)?.let { Read.Loaded(it) } ?: Read.Failed(UPDATE)
        is ApiResult.Failed -> when (val error = result.error) {
            ApiError.NotFound, ApiError.NotAvailable -> Read.Failed(UPDATE)
            is ApiError.Server ->
                if (error.code == 501) Read.Failed(UPDATE)
                else Read.Failed("Could not read the focus presets. " + PlainErrors.forApiError(error).text)
            else -> Read.Failed("Could not read the focus presets. " + PlainErrors.forApiError(error).text)
        }
    }

    /**
     * Null when this preset may be used now, else the one sentence saying why not.
     *
     * Heavy mode is NOT one of the reasons any more (2026-11-02): the PC's
     * pooled both-card lane applies it, so the phone offers it like every other
     * preset and its cost is shown as the preset's own [Preset.cost] /
     * [Preset.worse] lines, plus [HEAVY_COST] where the card has no PC words.
     */
    fun blocker(view: View, preset: Preset, stale: Boolean, linkUp: Boolean): String? = when {
        !linkUp -> STALE
        stale -> STALE
        preset.pending -> PENDING + ". " + preset.cost
        preset.apply.auto -> APPLY_UNPUBLISHED
        preset.apply.postRoute == null -> APPLY_UNPUBLISHED
        else -> null
    }

    /**
     * What the phone says about a heavy preset beside its cost: the PC's own
     * `heavy_words` when it sends one, else the shared fallback. Never empty for
     * a heavy preset and "" for every other one, so a card can add it as a line.
     */
    fun heavyCost(preset: Preset): String =
        if (!preset.heavyMode) "" else preset.heavyWords.ifBlank { HEAVY_COST }

    /**
     * The body for the contract's action: an explicit contract body wins; the
     * merged apply route takes `{"preset": "<id>"}` (the body its backend
     * test expects); the old switch fallback keeps `{"ref": "<model>"}`.
     */
    fun applyBody(preset: Preset, context: Int? = null): JsonObject {
        preset.apply.body?.let { return it }
        val route = preset.apply.postRoute ?: return buildJsonObject { }
        return if (route == APPLY_PATH || route.endsWith("/work/apply")) {
            // The memory-size slider (2026-12-02): ONE number, and only one of the
            // stops this preset's own PC listed - never a size typed or guessed here.
            val size = context?.takeIf { c -> preset.windows?.stops?.any { it.ctx == c } == true }
            buildJsonObject {
                put("preset", preset.id)
                if (size != null) put("context", size)
            }
        } else {
            buildJsonObject {
                if (preset.model.isNotBlank()) put("ref", preset.model)
            }
        }
    }

    fun applyRoute(preset: Preset): String? = preset.apply.postRoute

    /**
     * A short line for the chat chip: the picked preset's PC title, or a local
     * prompt. When the PC's own lane says that preset is not the one running,
     * the chip says so too - the chip is where the owner reads which preset the
     * phone is talking about ([CHOSEN_NOT_RUNNING] would not fit on it).
     */
    fun chipLabel(view: View?): String {
        val chosen = view?.current ?: return NO_CHOICE
        val name = titleWithMemory(chosen)
        if (view.answering?.mismatch == true) return "$name ($NOT_RUNNING)"
        return if (chosenNotRunning(view)) "$name ($NOT_RUNNING)" else name
    }

    /**
     * The lane the PC's chat uses now, or null when the PC does not say. It
     * prefers the `active_lane` pointer and falls back to the `lane` block's
     * key, so a PC that sends only one of the two is still read.
     */
    fun runningKey(view: View?): String? =
        view?.activeLane?.key?.takeIf { it.isNotBlank() }
            ?: view?.laneNow?.key?.takeIf { it.isNotBlank() }

    /**
     * True only when the PC named BOTH the saved preset and the lane its chat
     * uses, and the preset's own lane is not that lane - the restart/reconcile
     * case the PC keeps a `restart_reconcile` record for. A PC that sends one
     * of the two, or neither, is never called mismatched: silence is not proof,
     * and the screen must not invent a disagreement it cannot see. It also
     * cannot see a model swapped on the same lane (the PC sends no
     * running-model field), so this compares lanes, never models.
     */
    fun chosenNotRunning(view: View?): Boolean {
        val v = view ?: return false
        val chosen = v.current ?: return false
        val running = runningKey(v) ?: return false
        return chosen.lane.key.isNotBlank() && chosen.lane.key != running
    }

    /**
     * The mark after a row's title: [CHOSEN] only while the PC's own lane
     * agrees, [CHOSEN_NOT_RUNNING] when it does not, null on every other row.
     */
    fun rowMark(view: View, preset: Preset): String? = when {
        view.chosen != preset.id -> null
        chosenNotRunning(view) -> CHOSEN_NOT_RUNNING
        else -> CHOSEN
    }

    /**
     * What the PC says it is running now, in the PC's own words, or null when
     * it does not say. `lane.label` is the PC's own "card · words" sentence; an
     * older PC that sends only `active_lane` gets the same lane's words from
     * the preset rows (they carry the contract's lane table), and a PC that
     * sends neither gets no sentence at all - never a guess, and never "nothing
     * is running".
     */
    fun runningLine(view: View?): String? {
        val v = view ?: return null
        val lane = v.laneNow
        if (lane != null) {
            if (!lane.ready) {
                val why = lane.why.trim()
                return if (why.isEmpty()) null else "Your PC says: $why"
            }
            val words = lane.label.trim().ifEmpty { laneWords(lane.card, lane.words) }
            if (words.isNotEmpty()) return "Your PC's chat is on $words now."
        }
        val key = v.activeLane?.key?.takeIf { it.isNotBlank() } ?: return null
        val row = v.presets.firstOrNull { it.lane.key == key } ?: return null
        val words = laneWords(row.lane.card, row.lane.words)
        return if (words.isEmpty()) null else "Your PC's chat is on $words now."
    }

    /**
     * The sentence under the list when the saved preset and the PC's lane
     * disagree: what was picked, that the PC is not running it, and the one
     * press that puts it back. Null when there is no disagreement to report.
     */
    fun chosenElsewhereLine(view: View?): String? {
        val v = view ?: return null
        if (!chosenNotRunning(v)) return null
        val chosen = v.current ?: return null
        return "${chosen.title} is the preset you picked last, but your PC is not " +
            "running it now. Use ${chosen.title} again to switch your PC back to it."
    }

    /** "card · words" from the contract's own lane strings; never a client label. */
    private fun laneWords(card: String, words: String): String =
        listOf(card.trim(), words.trim()).filter { it.isNotEmpty() }.joinToString(" · ")

    /** One line per preset for a closed list: title, then the backend's focus words. */
    fun headLine(preset: Preset): String =
        if (preset.focus.isBlank()) preset.title else "${preset.title} - ${preset.focus}"

    /** Model/card words, assembled only from the contract's own strings. */
    fun modelLine(preset: Preset): String {
        val context = preset.context?.let { n -> ", ${"%,d".format(n)} tokens" }.orEmpty()
        return "${preset.model} on ${preset.lane.card} (${preset.lane.words})$context"
    }

    fun helperLine(preset: Preset): String? = preset.helper?.let { h ->
        "${h.model} on ${h.lane.card} (${h.lane.words})" +
            (h.context?.let { n -> ", ${"%,d".format(n)} tokens" }.orEmpty())
    }

    /**
     * The row's visible measured speed: "38.1 tok/s - measured 2026-11-17", or
     * [NOT_MEASURED]. The day is drawn only when the contract names it, so an
     * older PC's nested `measured.tok_s` still shows its number.
     */
    fun speedLine(preset: Preset): String {
        val measured = preset.measured ?: return NOT_MEASURED
        val tokens = measured.tokensPerSecond ?: return NOT_MEASURED
        val speed = String.format(java.util.Locale.UK, "%.1f %s", tokens, TOK_S)
        val on = measured.measuredOn?.trim().orEmpty()
        return if (on.isEmpty()) speed else "$speed - measured $on"
    }

    /**
     * The same line as a screen reader should HEAR it: the unit spelled out in
     * words and the day in words ("Measured 38.1 tokens per second on 17
     * November 2026"), with the PC's own [Measured.note] after it. The visible
     * "38.1 tok/s" would be read as "38 point 1 tok slash s"; this sentence is
     * not. A preset nobody measured gets [NOT_MEASURED_SPOKEN].
     *
     * The NOTE is the PC's own sentence and is also the tooltip a human reads,
     * so it is allowed to carry the compact unit ("... two runs read 40.3-51.2
     * tok/s ..."). Speech never may, so the replacement is applied to the WHOLE
     * returned line, not only to the head this function builds: a note a future
     * PR adds, or one the backend composes, cannot reach a screen reader as
     * "tok slash s" (the real fixture's Coding note did exactly that; a required
     * check caught it, 2026-11-18).
     */
    fun speedSpoken(preset: Preset): String {
        val measured = preset.measured ?: return NOT_MEASURED_SPOKEN
        val tokens = measured.tokensPerSecond ?: return NOT_MEASURED_SPOKEN
        val speed = String.format(java.util.Locale.UK, "%.1f tokens per second", tokens)
        val on = spellDay(measured.measuredOn)
        val head = if (on == null) "Measured $speed" else "Measured $speed on $on"
        val note = measured.note?.trim().orEmpty()
        val line = if (note.isEmpty()) "$head." else "$head. $note"
        return line.replace(TOK_S, "tokens per second")
    }

    /**
     * "2026-11-17" -> "17 November 2026", so a screen reader says a day instead
     * of "two thousand twenty-six dash eleven dash seventeen". Anything that
     * is not an ISO day is said exactly as it came; blank is null.
     */
    fun spellDay(iso: String?): String? {
        val text = iso?.trim().orEmpty()
        if (text.isEmpty()) return null
        return try {
            java.time.LocalDate.parse(text).format(
                java.time.format.DateTimeFormatter.ofPattern("d MMMM yyyy", java.util.Locale.UK),
            )
        } catch (_: java.time.format.DateTimeParseException) {
            text
        }
    }

    /**
     * The PC's own sentence on an apply answer, or null when it sent none.
     * The same three fields [replyLine] reads, exposed so the runtime can keep
     * the PC's words once it has watched the load finish ([APPLIED] is the
     * fallback when there are none).
     */
    fun applyWords(body: JsonObject?): String? =
        body?.str("words") ?: body?.str("message") ?: body?.str("line")

    /** What the PC answered to the one apply POST, in its own words when it gives any. */
    fun replyLine(code: Int, body: JsonObject?): String = when (code) {
        200 -> applyWords(body)
            ?: if (body?.bool("changed") == true) {
                // The apply route's success body carries no sentence of its own
                // (backend/jarvis_presets.py's 200 body has `preset`, `model`,
                // `switched` and the rest, but no `words`). A 200 also does not
                // prove the switch happened - the caller watches the PC's lane
                // ([com.jarvis.client.JarvisRuntime.presetApplying] and the two
                // minutes of reads) - so this fallback says only what the phone
                // knows: the PC answered, and the reads show what is in use now.
                "Preset applied. Your PC answered; the list is being re-read to " +
                    "show what is in use now."
            } else {
                WAITING
            }
        202 -> applyWords(body) ?: WAITING
        else -> body?.str("error")?.let { "Not changed. $it" } ?: NOTHING_CHANGED
    }

    /** What the PC answered, in the PC's words when it gives any. */
    fun replyLine(result: ApiResult<JsonObject>): String = when (result) {
        is ApiResult.Ok -> {
            val body = result.value
            body.str("words") ?: body.str("message") ?: body.str("line") ?: WAITING
        }
        is ApiResult.Failed -> when (val error = result.error) {
            ApiError.NotFound, ApiError.NotAvailable -> UPDATE
            is ApiError.Server -> if (error.code == 501) UPDATE else "Not changed. " + PlainErrors.forApiError(error).text
            else -> "Not changed. " + PlainErrors.forApiError(error).text
        }
    }

    // ------------------------------------------------------------------ json ----

    /**
     * The measured block from the ONE contract shape: every value lives inside
     * the preset's `measured` object (the same object that already carries
     * `size_gib`, `vram_gib` and `spill_gib`). `tok_s` is the number,
     * `tok_s_on` the day it was measured and `tok_s_note` the PC's own sentence
     * about it; the last two are optional, and the shipped PC sends `tok_s`
     * alone, which still renders as a number (no day, no note). A missing or
     * null `tok_s` is NOT measured - a zero, a negative or a non-finite number
     * is no measurement either - so the row can never draw an invented 0.
     */
    private fun parseMeasured(o: JsonObject): Measured? {
        val m = o.obj("measured") ?: return null
        val tokens = m.double("tok_s")?.takeIf { it.isFinite() && it > 0.0 }
        val measuredOn = m.str("tok_s_on")?.trim()?.takeIf { it.isNotEmpty() }
        val note = m.str("tok_s_note")?.trim()?.takeIf { it.isNotEmpty() }
        val sizeGib = m.double("size_gib")
        val vramGib = m.double("vram_gib")
        val spillGib = m.double("spill_gib")
        if (tokens == null && sizeGib == null && vramGib == null && spillGib == null &&
            measuredOn == null && note == null
        ) {
            return null
        }
        return Measured(tokens, sizeGib, vramGib, spillGib, measuredOn, note)
    }

    /**
     * `active_lane: {key, base_url}`, both optional: a PC that has applied no
     * preset yet sends a null key with its default address. A key is kept as
     * the PC wrote it; this parser never translates it into a preset.
     */
    /** `windows: {chosen, rungs: [{ctx, label, words}]}`; a stop with no number is dropped. */
    private fun parseWindows(o: JsonObject?): Windows? {
        val rungs = o?.get("rungs") as? JsonArray ?: return null
        val stops = rungs.mapNotNull { element ->
            val r = element as? JsonObject ?: return@mapNotNull null
            val ctx = r.int("ctx")?.takeIf { it > 0 } ?: return@mapNotNull null
            WindowStop(
                ctx = ctx,
                label = r.str("label")?.takeIf { it.isNotBlank() } ?: "${ctx / 1024}K",
                words = r.str("words").orEmpty(),
            )
        }
        return if (stops.isEmpty()) null else Windows(o.int("chosen"), stops)
    }

    private fun parseActiveLane(o: JsonObject?): ActiveLane? = o?.let {
        ActiveLane(
            key = it.str("key")?.trim()?.takeIf { key -> key.isNotEmpty() },
            baseUrl = it.str("base_url")?.trim()?.takeIf { url -> url.isNotEmpty() },
        )
    }

    /**
     * `lane: {key, card, words, label, ready, why}`. `ready` defaults to true
     * when the field is absent but the block exists (an older PC that sent a
     * lane without the flag is not "not ready"); `why` is only read when
     * `ready` is false.
     */
    private fun parseLaneNow(o: JsonObject?): LaneNow? = o?.let {
        LaneNow(
            key = it.str("key")?.trim()?.takeIf { key -> key.isNotEmpty() },
            card = it.str("card").orEmpty(),
            words = it.str("words").orEmpty(),
            label = it.str("label").orEmpty(),
            ready = it.bool("ready") ?: true,
            why = it.str("why").orEmpty(),
        )
    }

    private fun parseLane(o: JsonObject?): Lane? = o?.let {
        Lane(
            key = it.str("key").orEmpty(),
            card = it.str("card").orEmpty(),
            port = it.int("port"),
            words = it.str("words").orEmpty(),
        )
    }

    private fun parseApply(o: JsonObject?): Apply? {
        if (o == null) return null
        fun routeOf(key: String): String? = (o[key] as? JsonPrimitive)?.contentOrNull
            ?.takeIf { it.startsWith("/api/") }
        return Apply(
            action = o.str("action") ?: USE_THIS,
            route = routeOf("route") ?: routeOf("path") ?: routeOf("apply_route"),
            body = o["body"] as? JsonObject,
            switchRoute = routeOf("switch_route"),
            laneStart = o.bool("lane_start") ?: false,
            auto = o.bool("auto") ?: false,
        )
    }

    private fun JsonObject.str(key: String): String? =
        (this[key] as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull

    private fun JsonObject.bool(key: String): Boolean? =
        (this[key] as? JsonPrimitive)?.booleanOrNull

    private fun JsonObject.int(key: String): Int? =
        (this[key] as? JsonPrimitive)?.intOrNull

    private fun JsonObject.double(key: String): Double? =
        (this[key] as? JsonPrimitive)?.doubleOrNull

    private fun JsonObject.obj(key: String): JsonObject? = this[key] as? JsonObject
}
