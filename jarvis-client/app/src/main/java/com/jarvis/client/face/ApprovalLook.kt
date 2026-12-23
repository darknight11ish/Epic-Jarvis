package com.jarvis.client.face

import com.jarvis.client.FaceState

/**
 * How the face shows "waiting on you" - the owner's three approval looks
 * (2026-12-14: "Can you build all 3 options and I can choose which one I
 * want").
 *
 * The problem they fix: approval (amber-4) and listening (ember-4) are both
 * warm, and the spec's own colour audit measures them only 12.1 apart in
 * normal vision and 4.5 apart for a deuteranope (`colour_science`). From
 * across a room the face waiting for a yes looked like the face listening.
 *
 * - [TICK] keeps today's colours and makes the waiting clock TICK: it steps
 *   round one twelfth at a time, once a second, like a second hand, and keeps
 *   going for as long as the card waits. The difference is motion only.
 * - [GREEN_APPROVAL] gives approval its own green (verdant-5) and leaves
 *   listening ember. The spec's audit names this as the option that lifts the
 *   pair to 41 apart (18.7 for a deuteranope).
 * - [GREEN_LISTENING] turns listening green (verdant-4) and leaves approval
 *   amber.
 *
 * NOT a new key in the appearance document. A look is just the two bindings
 * it changes - colours, plus the approval binding's `params.clock` - so it
 * travels through `/api/appearance` exactly as every other colour choice
 * already does, needs no change on the PC's server, and the desktop's Faces
 * window reads the same bindings back as the same look. [of] works the
 * choice out from the bindings, so the picker can never disagree with the
 * face.
 *
 * The default is [TICK]: it changes no colour, so it applies to every install
 * at once, including one whose colours were saved before this setting
 * existed. The desktop's `APPROVAL_LOOKS` in `faces.html` is the same table,
 * and `ApprovalLookTest` holds the two to the same ids, colours and clocks.
 */
enum class ApprovalLook(
    /** The id both apps use for this look. Never shown. */
    val id: String,
    val label: String,
    /** One plain sentence under the choice. */
    val detail: String,
    /** Approval's colour id under this look. */
    val approvalColour: String,
    /** Listening's colour id under this look. */
    val listeningColour: String,
    /** The approval binding's `params.clock`. */
    val clock: String,
) {
    TICK(
        "tick", "Ticking clock",
        "Same colours as now. While Atlas waits for your yes, a clock ticks round the face.",
        "amber-4", "ember-4", CLOCK_TICK,
    ),
    GREEN_APPROVAL(
        "green-approval", "Green for waiting",
        "Waiting on you turns green on the face. Cards and dots stay amber. Listening keeps its orange.",
        "verdant-5", "ember-4", CLOCK_SWEEP,
    ),
    GREEN_LISTENING(
        "green-listening", "Green for listening",
        "Listening turns green. Waiting on you keeps its amber.",
        "amber-4", "verdant-4", CLOCK_SWEEP,
    ),
    ;

    companion object {
        /** The look a fresh install wears, and the one an absent clock means. */
        val DEFAULT = TICK

        fun byId(id: String?): ApprovalLook? = entries.firstOrNull { it.id == id }

        /**
         * The look these bindings are showing, or null when the owner has
         * since picked colours of their own for either state (the editor, or
         * Randomise) - then no choice is marked rather than a wrong one.
         */
        fun of(bindings: Bindings): ApprovalLook? {
            val approval = bindings.of(FaceState.APPROVAL)
            val listening = bindings.of(FaceState.LISTENING)
            val a = approval.color?.let(Palette::familyOf)
            val l = listening.color?.let(Palette::familyOf)
            return when {
                a == "verdant" && l != "verdant" -> GREEN_APPROVAL
                l == "verdant" && a != "verdant" -> GREEN_LISTENING
                a == "amber" && l == "ember" && ticks(approval) -> TICK
                else -> null
            }
        }

        /**
         * True when approval's clock ticks rather than sweeps. Anything but an
         * explicit `"sweep"` ticks, so a document from before this setting -
         * and a value this build does not know - gets the default.
         */
        fun ticks(approval: Binding): Boolean = approval.params.clock != CLOCK_SWEEP

        /**
         * [bindings] with [look] applied: the two states' colours and the
         * clock change, and every other state, pattern and param is left as
         * the owner had it. A state whose pattern makes its own colours (a
         * hue sweep) would ignore the colour, so it goes back to the spec's
         * default pattern - otherwise picking a look could visibly do nothing.
         */
        fun apply(bindings: Bindings, look: ApprovalLook): Bindings {
            fun recolour(state: FaceState, colourId: String, clock: String?): Binding {
                val now = bindings.of(state)
                val fallback = Bindings.DEFAULTS.of(state)
                val pattern = if (now.pattern.kind.makesItsOwnColour()) {
                    fallback.pattern
                } else {
                    now.pattern
                }
                return Binding(
                    pattern = pattern,
                    color = Palette.byId.getValue(colourId),
                    params = if (clock == null) now.params else now.params.copy(clock = clock),
                )
            }
            return Bindings(
                bindings.byState +
                    (FaceState.APPROVAL to recolour(FaceState.APPROVAL, look.approvalColour, look.clock)) +
                    (FaceState.LISTENING to recolour(FaceState.LISTENING, look.listeningColour, null)),
            )
        }

        /**
         * The ticking clock's arc, 0..1, [ageS] seconds into an approval.
         *
         * One step of 1/[TICK_STEPS] every [TICK_S], each step a short
         * ease-out snap of [TICK_SNAP_S] - so it reads as a second hand, not
         * as an animation. A full turn takes twelve seconds and then starts
         * again, for as long as the card waits. Positional only: no
         * brightness change, so nothing here can count as a flash.
         */
        fun tickFrac(ageS: Float): Float {
            if (ageS <= 0f || !ageS.isFinite()) return 0f
            val step = kotlin.math.floor(ageS / TICK_S).toInt()
            val into = (ageS - step * TICK_S) / TICK_SNAP_S
            val k = into.coerceIn(0f, 1f)
            val ease = 1f - (1f - k) * (1f - k) * (1f - k)
            // Steps 0..11 fill one twelfth each; the turn after a full ring
            // starts empty again, which is the clock's "tick" back to twelve.
            val inTurn = step % TICK_STEPS
            return ((inTurn + ease) / TICK_STEPS).coerceIn(0f, 1f)
        }

        private fun PatternKind.makesItsOwnColour(): Boolean =
            this == PatternKind.HUE_SWEEP || this == PatternKind.TEMPERATURE
    }
}

/** `params.clock` values. The wire strings, shared with the desktop. */
const val CLOCK_TICK = "tick"
const val CLOCK_SWEEP = "sweep"

/** One step of the ticking clock, in seconds. */
const val TICK_S = 1f

/** Steps in one turn of the ticking clock: the twelve marks of a clock face. */
const val TICK_STEPS = 12

/** How long one step's snap takes, in seconds. */
const val TICK_SNAP_S = 0.15f
