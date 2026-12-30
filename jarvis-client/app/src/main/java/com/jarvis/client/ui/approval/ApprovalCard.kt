package com.jarvis.client.ui.approval

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.Animatable
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.State
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.data.Security
import com.jarvis.client.data.SecurityRules
import com.jarvis.client.net.CardDetail
import com.jarvis.client.net.CardBodyWords
import com.jarvis.client.net.CardRisk
import com.jarvis.client.net.CardSummary
import com.jarvis.client.net.CardWords
import com.jarvis.client.net.FormReview
import com.jarvis.client.net.PendingItem
import com.jarvis.client.net.ReplaceConfirm
import com.jarvis.client.net.SignedApproval
import com.jarvis.client.ui.parts.Affirm
import com.jarvis.client.ui.parts.Meter
import com.jarvis.client.ui.parts.Pill
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Refuse
import com.jarvis.client.ui.parts.TextInput
import com.jarvis.client.ui.theme.JarvisType
import com.jarvis.client.ui.theme.LocalAccent
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.ui.theme.LocalRadii
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlin.math.roundToInt

/**
 * What an expired card says, in ONE place: the line that explains why nothing
 * can be decided, and (since DEF-010, 2026-10-11) also what is drawn where the
 * buttons used to be. Two copies of this sentence would let the explanation and
 * the dead control drift apart, which is the defect itself.
 *
 * The words are NOT written here any more (2026-10-28): the FACT is
 * [CardWords.TIMED_OUT], the sentence the PC draws too, and [CardWords.TIMED_OUT_NEXT]
 * is this phone's own advice on top of it - the PC has no use for it because
 * the owner is already in front of the window that raises cards. Both come from
 * `backend/jarvis_card_words.py`, so the two screens cannot word the same
 * expired card differently.
 */
private val EXPIRED_WHY =
    "${CardWords.TIMED_OUT} ${CardWords.TIMED_OUT_NEXT}"

/**
 * Feasibility I110, "Slower Approve on risky cards": how long a heavy card's
 * Approve stays disabled at minimum, matching the desktop's own
 * `heavy-approve.js` `MIN_DELAY_MS`.
 */
private const val HEAVY_APPROVE_DELAY_MS = 2000L

/**
 * One pending approval.
 *
 * The card's job is to make the cost of answering wrongly visible before the
 * answer is given. Two fields do most of that work, and both come from the
 * server: `risk.why` says what happens if this goes the wrong way, and `raised`
 * says that outside text tried to hurry the reader into not asking.
 */
@Composable
fun ApprovalCard(
    item: PendingItem,
    blocker: String?,
    denyBlocker: String? = null,
    focused: Boolean = false,
    onApprove: () -> Unit,
    onDeny: () -> Unit,
    onAmend: suspend (note: String) -> Unit = {},
    onRefresh: () -> Unit = {},
    swipeAllowed: Boolean = true,
    security: Security = Security(),
    signedApprovals: SignedApproval.State? = null,
    pictureHidden: Boolean = false,
    modifier: Modifier = Modifier,
    showFooter: Boolean = true,
    cardMode: String = CardSummary.DEFAULT,
    moreLabel: String = CardSummary.MORE_LABEL,
    lessLabel: String = CardSummary.LESS_LABEL,
    cardLook: CardSummary.Look = CardSummary.Look(),
    positionKey: String = "",
) = ApprovalCard(
    item = item,
    blocker = blocker,
    denyBlocker = denyBlocker,
    focused = focused,
    onApprove = { _ -> onApprove() },
    onDeny = { _ -> onDeny() },
    onAmend = onAmend,
    onRefresh = onRefresh,
    swipeAllowed = swipeAllowed,
    security = security,
    signedApprovals = signedApprovals,
    pictureHidden = pictureHidden,
    modifier = modifier,
    showFooter = showFooter,
    cardMode = cardMode,
    moreLabel = moreLabel,
    lessLabel = lessLabel,
    cardLook = cardLook,
    positionKey = positionKey,
)

@Composable
fun ApprovalCard(
    item: PendingItem,
    /** Null when a decision can be taken; the reason when it cannot. */
    blocker: String?,
    /**
     * The same for the DENY direction, and null more often than [blocker]: a
     * stale link holds Approve and never Deny (2026-10-17). Defaulted so every
     * caller that predates the split keeps the old both-directions behaviour
     * from [blocker].
     */
    denyBlocker: String? = null,
    /**
     * This is the card a notification or digest row asked to open.
     *
     * Outlined only. Nothing about the decision itself changes - rule 4 says
     * nothing is ever approved without a deliberate answer, and being pointed
     * at is not an answer.
     */
    focused: Boolean = false,
    onApprove: (onReset: () -> Unit) -> Unit,
    onDeny: (onReset: () -> Unit) -> Unit,
    /**
     * Re-read the waiting list - drawn in Approve's place on a card whose
     * detail did not arrive ([CardDetail]).
     *
     * WHY REFRESH AND NOT A DISABLED APPROVE. The owner was shown a
     * `change_own_config` card about his cloud settings with no detail on it and
     * a normal Approve (2026-11-18). The fix at the cause keeps the detail the
     * backend sent (`normalisePendingRow`); this action is the safety net for
     * any row that still arrives without one: the card says [CardDetail.MISSING_LINE]
     * and offers Deny and a re-read, never a yes to something it cannot show.
     * Defaulted, so a caller that draws no queue read is unchanged in behaviour
     * except that the Approve it would have drawn is a Refresh.
     */
    onRefresh: () -> Unit = {},
    /**
     * A note typed before the first decision - AUTONOMY-PROPOSALS.md §3b.
     * NOT a decision and approves nothing. The desktop
     * (`backend/task-control.patch`) keeps the note with this card - the card
     * itself does not change - and hands it to the model together with the
     * owner's answer. A failure is shown through the same shared notice
     * every other read on this screen uses, never hidden.
     * Suspend, so this card can hold its own "sending" state without a new
     * field threaded through from outside.
     */
    onAmend: suspend (note: String) -> Unit = {},
    /**
     * Security's "Swipe to approve or deny" (the owner, 2026-09-28). False:
     * no swipe decides this card, whatever `risk.swipe_ok` says, and the
     * card's help line stops offering the gesture. Buttons are unchanged.
     */
    swipeAllowed: Boolean = true,
    /**
     * Security, for the one line under the buttons that says what pressing
     * Approve will ask for ([SecurityRules.approveCheckWords]) - the owner's
     * ruling of 2026-10-30: the phone's fingerprint for the same cards the
     * desktop asks Windows Hello for. Defaulted, so a screen that does not
     * thread it draws the default method's sentence and nothing else changes;
     * this line decides NOTHING - [com.jarvis.client.MainActivity.approveItem]
     * runs the check before any approval is sent, whether or not it is drawn.
     */
    security: Security = Security(),
    /**
     * This phone's signed-approval state ([SignedApproval.stateOf]), or null
     * when it has not been read (or the PC could not be read). It is what the
     * line under the buttons needs to say what Approve will REALLY ask for
     * (DEF-022, fixed 2026-10-31): with signed approvals OFF / needing turning
     * on again / waiting for the PC's yes, a risky card's Approve shows the
     * offer notice instead of a fingerprint prompt. Defaulted, so a caller that
     * does not thread it draws the prompt sentence - which is also what the
     * PLAIN path really does. It gates nothing.
     */
    signedApprovals: SignedApproval.State? = null,
    /**
     * "Hide memory lists and chat history" is on: a "submit this form" card
     * shows a line instead of the form's picture, and never asks for it.
     */
    pictureHidden: Boolean = false,
    modifier: Modifier = Modifier,
    /**
     * The "Nothing runs until you decide." line under the buttons.
     *
     * On by default, so every existing caller is unchanged. The 09-23 audit
     * (visual-7) points out it repeats on every card; a list that says it
     * once, above the cards, can pass false here. Wording only - it gates
     * nothing, and turning it off changes no decision path.
     */
    showFooter: Boolean = true,
    /**
     * The PC's own card setting ([com.jarvis.client.net.CardSummary]): "start
     * short" (the default) draws the short summary with an "Explain more"
     * control, "always show everything" draws the whole card from the start.
     * Cosmetic only - it changes which words are drawn and nothing about the
     * decision, and it is read from the PC so both apps agree.
     */
    cardMode: String = CardSummary.DEFAULT,
    /** The control's own words, as the PC last sent them. */
    moreLabel: String = CardSummary.MORE_LABEL,
    lessLabel: String = CardSummary.LESS_LABEL,
    /** Where the risk rating sits, its reasons and the text size (2026-12-27). */
    cardLook: CardSummary.Look = CardSummary.Look(),
    positionKey: String = "",
) {
    // Nothing may sit over a card while it can be seen (2026-12-24).
    ShieldApprovalCard()
    val scope = rememberCoroutineScope()
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    val cardShape = LocalRadii.current.cardShape
    val offset = remember(item.id) { Animatable(0f) }
    // The owner's "Explain more" (2026-10-09; net/CardSummary): which text
    // this card draws, and whether its own control is open.
    //
    // KEYED ON item.id, exactly as showContext and showAmend below are, and
    // that is what keeps one card's opening from touching another's: a
    // different card is a different key, so it starts folded, and the state is
    // dropped when the card leaves the queue instead of being carried onto the
    // next one that reuses a slot in the list.
    // A card that cannot be undone, leaves the PC or was rushed starts open
    // (the owner's pick of 2026-12-27): it is read without a tap.
    var showMore by rememberSaveable(item.id) { mutableStateOf(item.isHeavy) }
    val rating = remember(item.rating) { CardRisk.read(item.rating) }
    // A heavy or High card is always open: nothing essential (who it goes to,
    // the amount, attachments) may be folded away.
    val mustStayOpen = item.isHeavy || rating?.level == CardRisk.HIGH
    // Remembered: a long card is read again only when something it shows changed.
    val shown = remember(item, mustStayOpen, cardMode, showMore, moreLabel, lessLabel) {
        CardSummary.shown(
            mode = if (mustStayOpen) CardSummary.ALWAYS_FULL else cardMode,
            summary = item.notice?.summary,
            full = item.notice?.full,
            detail = item.detail,
            expanded = showMore,
            moreLabel = moreLabel,
            lessLabel = lessLabel,
        )
    }
    // The card's OWN first sentence, never blank and never cut mid-word, for a
    // PC whose notice carries no short words yet (an older backend): the same
    // fallback jarvis_card_words.summary_for uses, so the two agree.
    val foldedLine = shown.summary ?: CardWords.summaryFallback(item.notice?.full, item.title)
    // WHAT THIS CARD CAN SAY IT IS ASKING FOR - the blank-cheque guard
    // (2026-11-18, measured on the owner's phone: a cloud `change_own_config`
    // card drew no detail and a normal Approve). [CardDetail] owns the rule so
    // the drawing and the JVM test cannot disagree: a readable detail keeps the
    // ordinary Approve, and an absent one replaces Approve with Refresh and
    // adds the plain sentence below. Deny is untouched either way.
    val detailOffers = remember(item) { CardDetail.actions(item.detail, item.cutOff) }
    var showContext by rememberSaveable(item.id) { mutableStateOf(false) }
    var showAmend by rememberSaveable(item.id) { mutableStateOf(false) }
    var amendText by rememberSaveable(item.id) { mutableStateOf("") }
    var amendSending by remember(item.id) { mutableStateOf(false) }
    // UI-AUDIT-2026-09-26 item 6 & Section 5.2: set the instant either button is tapped,
    // but reset if the decision check (e.g. fingerprint cancelled) or send fails,
    // so buttons are not locked permanently.
    var decided by remember(item.id) { mutableStateOf(false) }

    // Accidental touch-through guard when a card slides under the thumb after another card resolves.
    // [positionKey] changes when this card has been moved by something else (a
    // card above it came or went), so the guard starts again (2026-12-30: it
    // ran only when the card was first drawn). Scrolling does not change it.
    var swapGuardElapsed by remember(item.id) { mutableStateOf(false) }
    LaunchedEffect(item.id, positionKey) {
        swapGuardElapsed = false
        delay(350)
        swapGuardElapsed = true
    }

    val expiry = item.expiresAtMs
    // One state change, at the deadline - not one a second.
    //
    // `now` used to tick here in the card body and be read here, so the title,
    // the summary, the risk line and both buttons re-ran every second, for
    // every card on screen carrying a deadline, on the thread already drawing
    // the reactor. Nothing in the body wants the clock; it wants the single
    // fact of whether the deadline has passed, and that changes exactly once.
    // The seconds counter now lives in rememberSecondsLeft below, and only
    // ExpiryBar and ExpiryCountdown read it.
    var expired by remember(item.id, expiry) {
        mutableStateOf(expiry != null && System.currentTimeMillis() >= expiry)
    }
    LaunchedEffect(item.id, expiry) {
        if (expiry == null) return@LaunchedEffect
        val wait = expiry - System.currentTimeMillis()
        if (wait > 0) delay(wait)
        expired = true
    }
    // Seconds to the deadline, as a State the card body never reads. Only the
    // two small readers below (the bar at the top, the "00:43" readout at the
    // bottom) take `.value`, so the per-second tick recomposes those two and
    // nothing else - the same split ExpiryCountdown made, now shared by both.
    val secondsLeft: State<Long>? = if (expiry != null) rememberSecondsLeft(expiry) else null
    val canDecide = blocker == null && !expired && swapGuardElapsed
    // The deny direction has its own blocker since 2026-10-17: a stale link
    // holds Approve and never Deny (page 7's "refusing is never held").
    val canDeny = denyBlocker == null && !expired && swapGuardElapsed

    // Feasibility I110, "Slower Approve on risky cards": a heavy card's
    // Approve stays disabled for HEAVY_APPROVE_DELAY_MS. Its whole text is
    // open from the start (above), so there is nothing to open first. Deny is
    // never gated by this.
    val heavy = item.isHeavy
    var heavyDelayElapsed by remember(item.id) { mutableStateOf(!heavy) }
    LaunchedEffect(item.id, heavy) {
        if (!heavy) return@LaunchedEffect
        delay(HEAVY_APPROVE_DELAY_MS)
        heavyDelayElapsed = true
    }
    val heavyGateOk = !heavy || heavyDelayElapsed

    // A proposal with several options needs one named alongside the approval,
    // and the phone's approve route carries none yet (AUTONOMY-PROPOSALS §3b's
    // decide route is not built on any backend). So approving is refused here
    // and the card says where to choose. Denying needs no option and stays.
    //
    // AND A CARD WITH NO READABLE DETAIL HAS NO APPROVE AT ALL (2026-11-18):
    // the sRGB button would send a yes to a change the owner was never shown.
    // The swipe below reads this same fact, so the gesture cannot approve what
    // the button refuses.
    val canApprove = canDecide && !item.needsChoice &&
        heavyGateOk && detailOffers.approve

    // WHAT PRESSING APPROVE WILL ASK FOR (the owner's ruling of 2026-10-30,
    // corrected for DEF-022 on 2026-10-31). Null when Approve asks for nothing,
    // or when this card has no Approve to press at all: a
    // `needsChoice` card's is drawn but disabled until the PC knows which plan -
    // neither can reach a prompt, so neither may promise one. The sentence
    // itself is [SecurityRules.approveCheckWords]'s, from the same rules the
    // press uses - including [signedApprovals], so a risky card whose Approve
    // would only offer to turn signed approvals on says THAT, never a
    // fingerprint prompt.
    val approveCheck =
        if (item.needsChoice || !detailOffers.approve) {
            null
        } else {
            SecurityRules.approveCheckWords(security, item, signedApprovals)
        }

    // A decision on this screen is felt, not just seen - a swipe is answered
    // with no visual confirmation until the card has already animated off
    // screen, and the tap targets are exactly where a thumb already is.
    // Captured as plain values here (a @Composable read) so the closures
    // below - one of them a suspend lambda inside `pointerInput`, which is
    // not a composable context - can call them without one.
    val approve: () -> Unit = {
        decided = true
        com.jarvis.client.ui.Haptics.play(com.jarvis.client.ui.HapticCue.APPROVED)
        onApprove { decided = false }
    }
    val deny: () -> Unit = {
        decided = true
        com.jarvis.client.ui.Haptics.play(com.jarvis.client.ui.HapticCue.DENIED)
        // "No, and tell Atlas what to do instead" (2026-11-06, the owner's
        // ruling, Hermes borrow #1). A DENY with text in the note field sends
        // that text FIRST, through the note route this card already uses
        // (POST /api/pending/<id>/amend via `onAmend`), so the turn waiting on
        // this card reads it WITH the denial (jarvis_task_control.take_amend ->
        // the tool result's `owner_note`) and the next attempt can change
        // course without the owner retyping the request. The denial itself is
        // unchanged: one card, no standing permission, and an empty note sends
        // exactly what it always did. A note that fails to send never blocks
        // the denial - refusing is the safe direction.
        val redirect = amendText.trim()
        if (redirect.isEmpty()) {
            onDeny { decided = false }
        } else {
            scope.launch {
                runCatching { onAmend(redirect) }
                amendText = ""
                showAmend = false
                onDeny { decided = false }
            }
        }
    }

    // Review ruling 8.2 (2026-10-20): a state-REPLACING card takes TWO presses
    // of Approve. The first arms it and sends NOTHING (the button's own label
    // becomes CONFIRM_LABEL and the card says what the second press does);
    // only the second press calls `approve()`, which is the one decision path.
    // Everything else - Deny, a left swipe, an ordinary card - is untouched.
    //
    // The swipe's right (approve) direction is refused for these cards further
    // down: a swipe is a gesture people make without reading, which is exactly
    // the incident this guard exists for. Denying by swipe still works.
    val replace = ReplaceConfirm.applies(item)
    var replaceArmed by rememberSaveable(item.id) { mutableStateOf(false) }
    val approvePress: () -> Unit = {
        if (replace && !replaceArmed) {
            // Armed, and nothing sent. The state change is visible (the label
            // below) and audible through the live region on the heading.
            replaceArmed = true
        } else {
            approve()
        }
    }

    // Swipe, gated on `canDecide` rather than `canApprove`.
    //
    // A swipe is a gesture people make without reading. That is fine for
    // "switch to the other model", where rollback is one tap and nothing left
    // the machine. It is not fine for sending an email. The test is a single
    // server-computed field and nothing else - not re-derived here, not cached
    // against an id, and refused outright for anything carrying `raised`.
    //
    // Gating the whole gesture on `canApprove` used to also take deny-by-swipe
    // down with it: a `needsChoice` item sets `canApprove = false` (below), so
    // `item.swipeable && canApprove` was false for it, and BOTH directions
    // went dead - while the help text two blocks down, gated only on
    // `item.swipeable`, kept promising "Swipe right to approve, left to
    // deny" underneath a card that could not feel either. Deny needs no
    // option and stays available on a `needsChoice` item everywhere else on
    // this screen (the Deny button's own `enabled = canDecide`, not
    // `canApprove`); the swipe gesture is the one place that rule was not
    // actually wired through. So the gesture detector is live whenever a
    // decision of EITHER kind could be sent, and only the completed drag
    // decides which direction is honoured.
    val swipeThresholdPx = with(LocalDensity.current) { 96.dp.toPx() }
    // The owner's switch comes first: off, the gesture is not there at all.
    val swipeOn = item.swipeable && swipeAllowed
    // A card that hands over lasting power can be denied by a swipe, but only
    // its button approves it (2026-12-30).
    val swipeApproves = item.swipeApproves
    val swipeModifier = if ((canDecide || canDeny) && swipeOn && !decided) {
        // Keyed on every gate the drag-end lambda reads, not just the card id:
        // `pointerInput` keeps the values from the composition that created it,
        // so keying on the id alone froze `canApprove` at its creation value -
        // a heavy card's swipe could never approve after its 2 s gate opened,
        // and a stale-link swipe still tried the approve path (the 2026-10-24
        // round-2 audit, M11). A key change restarts the gesture, which is
        // right: the gates moved, so the gesture's answer must too.
        Modifier.pointerInput(item.id, canApprove, canDeny, replace, swipeApproves) {
            detectHorizontalDragGestures(
                onDragEnd = {
                    scope.launch {
                        // The decision is sent first and the card springs
                        // back into place; it leaves the screen only when the
                        // desktop's answer removes it from `pending`.
                        //
                        // It used to animate fully off screen and THEN send
                        // the decision, so a refusal - expired, unreachable,
                        // already handled on the desktop - left an invisible
                        // card whose item was still waiting. Nothing on this
                        // surface may show "gone" before the desktop says so;
                        // that is the same rule the notification Deny follows.
                        // The haptic in approve()/deny() is the acknowledgement,
                        // and the buttons grey out while the decision is in
                        // flight, so the spring-back does not read as "ignored".
                        when {
                            // A right-swipe past the threshold on a needsChoice
                            // item springs back and does nothing - the same
                            // silent refusal a disabled Approve button already
                            // gives a tap, not a new behaviour invented here.
                            offset.value > swipeThresholdPx && canApprove && !replace && swipeApproves -> {
                                approve()
                                offset.animateTo(0f)
                            }
                            offset.value < -swipeThresholdPx && canDeny -> {
                                deny()
                                offset.animateTo(0f)
                            }
                            else -> offset.animateTo(0f)
                        }
                    }
                },
                onDragCancel = { scope.launch { offset.animateTo(0f) } },
            ) { change, drag ->
                change.consume()
                scope.launch { offset.snapTo(offset.value + drag) }
            }
        }
    } else {
        Modifier
    }

    // Worked out here, above the card, because it decides two things now:
    // the red line near the buttons (as before) and whether the deadline
    // readout is shown in its place.
    val why = when {
        expired -> EXPIRED_WHY
        blocker != null -> blocker
        // Used to say "choose one on the desktop" - wrong, per
        // docs/JARVIS-API.md §8: the desktop's own option buttons send
        // the same request no matter which one is clicked, because
        // `decide_approval` drops `option_id` before it reaches the
        // server. Neither client can send a choice today.
        item.needsChoice ->
            "This proposal offers ${item.options.size} options, and no Atlas client " +
                "can pick one yet. Deny still works here."
        else -> null
    }

    // "Card text: larger" (Settings, Approval cards) scales this card only.
    val density = LocalDensity.current
    val cardDensity = if (cardLook.largeText) {
        Density(density.density, density.fontScale * 1.2f)
    } else {
        density
    }
    CompositionLocalProvider(LocalDensity provides cardDensity) {
    // The shared card shape and tokens, not a literal 14dp and the old `T`
    // shim. `clip` before `background` so the fill follows the shape exactly;
    // the border is drawn on the same shape.
    Column(
        modifier = modifier
            .fillMaxWidth()
            .offset { IntOffset(offset.value.roundToInt(), 0) }
            .then(swipeModifier)
            .clip(cardShape)
            .background(chrome.surface1)
            .border(
                if (focused) 2.dp else 1.dp,
                if (focused) accent else chrome.warnInk.copy(alpha = 0.35f),
                cardShape,
            )
            .padding(14.dp),
    ) {
        // The deadline as a thin bar that runs down, once a second, at the
        // data's rate - the audit's "a smooth decrease, not a luminance
        // flash". It sits first, along the card's top, so how long is left
        // is the first thing the eye meets, before the title. Shown until
        // the moment the deadline passes, blocked or not: the clock keeps
        // running while the stream is stale, and saying so is honest.
        if (expiry != null && secondsLeft != null && !expired) {
            ExpiryBar(expiry, secondsLeft)
            Spacer(Modifier.height(10.dp))
        }

        // The title gets the full width, and the reach badge sits on its own
        // line under it - always, not only at large text sizes.
        //
        // They used to share one Row, the title weighted and the badge
        // measured first. At 200% text, "LEAVES THIS MACHINE" alone is about
        // 250dp of a ~350dp card, which left the title a ~100dp column and
        // one word per line (a11y-11). A line of its own costs one row of
        // height at 100% and fixes every size above it.
        // One card on every screen (CardWords): the label, then the PC's own
        // title for it - "Atlas wants to search the web", never a code name.
        NeedsYesLabel()
        Spacer(Modifier.height(2.dp))
        Text(
            text = item.title,
            style = MaterialTheme.typography.titleMedium,
            color = chrome.warnInk,
        )
        item.task?.takeIf { it.isNotBlank() }?.let { taskName ->
            Spacer(Modifier.height(2.dp))
            Text(
                text = "Raised by $taskName",
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textMid,
            )
        }
        Spacer(Modifier.height(6.dp))
        // The rating says where it goes and whether it can be undone, so the
        // old badges are only for a PC that sends none.
        if (rating == null) {
            ReachBadge(item)
        } else if (!cardLook.ratingAtBottom) {
            RiskBlock(rating, item.id, cardLook.reasonsOnCard, item.risk.why)
        }

        // HIDDEN BYTES (2026-11-06, the owner's ruling, Hermes borrow #1). One
        // warning pill per entry the PC found in this card's own text: a
        // zero-width character, a bidi control, another control byte, or a
        // long run of padding. The text below is drawn UNCHANGED - a bad
        // character is reported, never deleted, so the owner still sees the
        // exact request. `hiddenBytesMore` is what the PC's cap left out.
        if (item.hiddenBytes.isNotEmpty() || item.hiddenBytesMore > 0) {
            Spacer(Modifier.height(8.dp))
            for (hidden in item.hiddenBytes) {
                Pill(hidden.label, color = chrome.badInk)
                Spacer(Modifier.height(4.dp))
            }
            if (item.hiddenBytesMore > 0) {
                Pill("and ${item.hiddenBytesMore} more", color = chrome.badInk)
            }
        }

        // WHAT THIS CARD COSTS (2026-11-06, the owner's ruling, Hermes borrow
        // #7). One quiet line, on a card that can spend money only:
        //   Est. $0.003 · Monthly cloud ledger: $1.14 / $10.00
        // The numbers are the PC's own. When it could not read the ledger or
        // the price it sends the reason, and this shows the reason - never an
        // invented figure on a spending decision.
        item.cost?.let { cost ->
            Spacer(Modifier.height(8.dp))
            Text(
                text = cost.line,
                style = MaterialTheme.typography.labelMedium,
                color = chrome.textMid,
            )
        }

        // Review ruling 8.2: the cards that REPLACE what is already there say
        // so in plain words before anything else on the card. Never colour
        // alone - the heading is real text, so it survives a screen reader, a
        // monochrome screen and colour-blindness. The Approve button below
        // then asks for its second press.
        if (replace) {
            Spacer(Modifier.height(10.dp))
            Text(
                text = ReplaceConfirm.heading(item),
                style = MaterialTheme.typography.titleSmall,
                color = chrome.badInk,
                modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
            )
            Spacer(Modifier.height(2.dp))
            Text(
                text = ReplaceConfirm.note(item),
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textHi,
            )
        }

        // The card's own first sentence, when the PC sent no short words (an
        // older backend). Outside the fold: it IS the short summary then.
        //
        // Never when it would only repeat the title drawn directly above it.
        // That is now the one case that gets here: a card whose only text was
        // machine JSON is folded by [CardSummary.shown] with its title as the
        // readable line (field test 2026-10-29, B7), and drawing the fallback
        // under the title would say the same sentence twice.
        if (shown.summary == null && shown.body.isEmpty() &&
            foldedLine.isNotBlank() && foldedLine != item.title
        ) {
            Spacer(Modifier.height(8.dp))
            Text(
                foldedLine,
                style = MaterialTheme.typography.bodyMedium,
                color = chrome.textHi,
                modifier = Modifier
                    .heightIn(max = 240.dp)
                    .verticalScroll(rememberScrollState()),
            )
        }

        // THE SHORT SUMMARY, then the "Explain more" control (the owner's
        // request of 2026-10-09). Folded, the summary is what the card shows
        // and the whole text is one tap away; "always show everything" puts
        // the whole text here instead and draws no control, because there is
        // nothing folded away.
        //
        // A tag-suggestion card shows the version without the chat's title
        // while "Hide memory lists and chat history" is on (TagSuggest), and
        // [PendingItem.shownSummary] is the one place that decides it - the
        // line it stood on before this change.
        val line = shown.summary?.let { s ->
            if (s == item.summary) item.shownSummary(JarvisRuntime.privateListsHidden) else s
        }
        if (!line.isNullOrBlank()) {
            Spacer(Modifier.height(8.dp))
            Text(
                line,
                style = MaterialTheme.typography.bodyMedium,
                color = chrome.textHi,
            )
        }
        if (shown.control) {
            Spacer(Modifier.height(4.dp))
            // The shared `Quiet` part, not `clickable` on a Text - the -10dp
            // offset cancels its own inner padding so the words line up with
            // the text above, exactly as "Show detail" below does.
            Quiet(
                text = shown.label,
                modifier = Modifier.offset(x = (-10).dp),
                onClick = {
                    showMore = !showMore
                },
            )
        }
        if (shown.body.isNotBlank()) {
            Spacer(Modifier.height(if (shown.expanded) 4.dp else 0.dp))
            // The whole card: the PC's own `full` text (why it matters, whether
            // outside text pushed it up, that nothing has happened yet) and the
            // row's own `detail` (the exact line, command or value being agreed
            // to). Both together are everything a person is agreeing to.
            // Words the PC wrote for a person read in the ordinary face; a
            // command, a diff or a plan keeps the code face.
            val written = remember(item.detail) { CardBodyWords.isWritten(item.detail) }
            val bodyStyle = if (written) {
                MaterialTheme.typography.bodyMedium
            } else {
                MaterialTheme.typography.bodySmall.copy(fontFamily = JarvisType.mono)
            }
            val bodyColor = if (written) chrome.textHi else chrome.textMid
            if (shown.body.length > CardBodyWords.LONG) {
                // The same scrolling box, drawn a piece at a time: a card can
                // carry 80,000 characters, too tall for one Text.
                val pieces = remember(shown.body) { CardBodyWords.pieces(shown.body) }
                LazyColumn(
                    modifier = Modifier
                        .padding(top = 2.dp)
                        .fillMaxWidth()
                        .heightIn(max = 320.dp),
                ) {
                    items(pieces) { piece ->
                        Text(text = piece.removeSuffix("\n"), style = bodyStyle, color = bodyColor)
                    }
                }
            } else {
                Text(
                    text = shown.body,
                    style = bodyStyle,
                    color = bodyColor,
                    modifier = Modifier
                        .padding(top = 2.dp)
                        .heightIn(max = 320.dp)
                        .verticalScroll(rememberScrollState()),
                )
            }
        }

        // The choices, when the desktop offers more than one plan. Each is a
        // complete plan of its own (§3a), shown whole: label, what it does,
        // and whether any step is heavy. Read-only on the phone until a
        // decide route can carry the chosen id - see `why` above.
        if (item.options.isNotEmpty()) {
            Spacer(Modifier.height(10.dp))
            OptionsList(item.options)
        }

        // The rush warning, if outside text tried to hurry the reader. The quote
        // is the attacker's own words and showing them is the entire point; the
        // surrounding context is page text, so it stays behind a tap.
        item.raised?.let { raised ->
            Spacer(Modifier.height(10.dp))
            RaisedChip(
                raised = raised,
                expanded = showContext,
                onToggle = { showContext = !showContext },
            )
        }

        // risk.why goes on the card whether or not a swipe is allowed. A card
        // that explains why it will not take a gesture teaches the rule; one
        // that silently refuses reads as a bug.
        //
        // `item.swipeable` alone used to decide the wording, which is what
        // let this card promise "Swipe right to approve" over a needsChoice
        // item, where the gesture handler above will spring back and do
        // nothing on exactly that swipe - the options list rendered above
        // already explains why (§3b: no route yet to say which plan was
        // meant), so this line drops the approve half rather than repeat it.
        // Left-to-deny is never dropped: it works whenever `item.swipeable`
        // does, `needsChoice` or not.
        // With a rating, why is inside its details; only the swipe help is left.
        if (item.risk.why.isNotBlank() && (rating == null || swipeOn)) {
            Spacer(Modifier.height(10.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                // Drawn marks, not "↔" and "✋". The hand was a full-colour
                // system emoji - the one bitmap-looking glyph in a UI that is
                // otherwise drawn and monochrome, and it looked different on
                // every phone maker's emoji set. Decorative: the sentence
                // beside it says the same thing in words.
                if (swipeOn) {
                    SwipeGlyph(chrome.okMark)
                } else {
                    TapGlyph(chrome.textMid)
                }
                Spacer(Modifier.width(8.dp))
                Text(
                    text = (when {
                        swipeOn && canApprove && !replace && !swipeApproves ->
                            "Swipe left to deny. Approve this one with its button — ${item.risk.why}"
                        swipeOn && canApprove && !replace ->
                            "Swipe right to approve, left to deny — ${item.risk.why}"
                        swipeOn && canApprove ->
                            // Review ruling 8.2: an approve swipe is refused on
                            // a card that replaces what is there; the sentence
                            // must not promise a gesture that does nothing.
                            "Swipe left to deny — this card replaces what is there, so approve it with its button, twice — ${item.risk.why}"
                        swipeOn -> "Swipe left to deny — ${item.risk.why}"
                        else -> item.risk.why
                    }).let { words ->
                        if (rating == null) words else words.removeSuffix(" — ${item.risk.why}")
                    },
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid,
                    modifier = Modifier.weight(1f),
                )
            }
        }

        // The old "Show detail" toggle that stood here is GONE, and its text is
        // not: the row's own `detail` (a command, a diff, a plan's text) is now
        // the second half of what "Explain more" opens, above. One control on
        // the card instead of two, which is the point of the owner's request -
        // and `shown.body` still draws it word for word.

        // The picture of a web form Atlas filled in (FormReview). Only a
        // "submit this form" card has one; nothing else changes - the decision
        // path below is untouched, and the picture never approves anything.
        item.formPicture?.let { pictureId ->
            Spacer(Modifier.height(10.dp))
            if (pictureHidden) {
                Text(
                    FormReview.HIDDEN_BY_SETTING,
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textHi,
                )
            } else {
                FormPicture(pictureId)
            }
        }

        if (rating != null && cardLook.ratingAtBottom) {
            Spacer(Modifier.height(10.dp))
            RiskBlock(rating, item.id, cardLook.reasonsOnCard, item.risk.why)
        }

        if (why != null) {
            Spacer(Modifier.height(10.dp))
            // Announced, politely, when it appears or changes. This is the
            // line that says "you cannot act right now" - a stale stream, a
            // decision already in flight, a deadline gone - and a screen
            // reader user otherwise finds out only by trying a button that
            // no longer answers. Never put on the countdown: that changes
            // every second and would never stop talking.
            Text(
                why,
                style = MaterialTheme.typography.labelMedium,
                color = chrome.badInk,
                modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
            )
        } else if (secondsLeft != null) {
            Spacer(Modifier.height(10.dp))
            ExpiryCountdown(secondsLeft)
        }

        // Feasibility I110. Only shown when nothing higher up (`why`) is
        // already explaining why Approve is off - this is additive, never a
        // second reason competing for the same line.
        if (why == null && heavy && !heavyGateOk) {
            Spacer(Modifier.height(6.dp))
            Text(
                "Approve unlocks in a moment.",
                style = MaterialTheme.typography.labelMedium,
                color = chrome.textHi,
                modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
            )
        }

        // A note before the first decision - AUTONOMY-PROPOSALS.md §3b.
        // Hidden entirely once the card cannot be decided at all: typing a
        // note about a request that has already expired or gone stale has
        // nothing to attach itself to.
        if (canDecide) {
            Spacer(Modifier.height(4.dp))
            Quiet(
                text = if (showAmend) "Hide note" else "Add a note, or say what to do instead before denying",
                modifier = Modifier.offset(x = (-10).dp),
                onClick = { showAmend = !showAmend },
            )
            AnimatedVisibility(showAmend) {
                Column(Modifier.padding(top = 2.dp)) {
                    TextInput(
                        value = amendText,
                        onValueChange = { amendText = it },
                        placeholder = "Wait, only do X — or add Y too…",
                    )
                    Spacer(Modifier.height(6.dp))
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Quiet(
                            if (amendSending) "Sending…" else "Send note",
                            enabled = !amendSending && amendText.isNotBlank(),
                            onClick = {
                                val note = amendText
                                amendSending = true
                                scope.launch {
                                    onAmend(note)
                                    amendSending = false
                                    amendText = ""
                                    showAmend = false
                                }
                            },
                        )
                        Spacer(Modifier.width(8.dp))
                        Text(
                            "Sends the note only - approves nothing. The desktop should " +
                                "come back with a new plan that accounts for it.",
                            style = MaterialTheme.typography.labelSmall,
                            color = chrome.textMid,
                            modifier = Modifier.weight(1f),
                        )
                    }
                }
            }
        }

        // THE BLANK CHEQUE, SAID OUT LOUD (2026-11-18). The owner was shown a
        // live `change_own_config` card about his cloud settings with no detail
        // on it and a normal Approve. The renderer now keeps the detail the
        // backend sent (`normalisePendingRow`), and this line plus the Refresh
        // below are what happens when a row still arrives without one: the card
        // says so in plain words and cannot be approved - the only ways forward
        // are a re-read or a refusal. Not drawn on an expired card: it is no
        // longer decidable either way, and DEF-010 already draws the one reason
        // where the buttons were.
        if (!expired && detailOffers.refresh) {
            Spacer(Modifier.height(10.dp))
            Text(
                text = CardDetail.missingLine(remember(item) { item.cutOff }),
                style = MaterialTheme.typography.labelMedium,
                color = chrome.badInk,
                modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
            )
        }

        Spacer(Modifier.height(12.dp))
        // Filled against outlined, not green against red.
        //
        // These two were identical rounded rectangles distinguished by colour
        // alone, and this is the one pair in the app where colour cannot carry
        // it: verdant-4 and rose-4 are 67.7 ΔE apart normally and 8.2 apart to
        // a deuteranope, where they simulate to nearly the same beige —
        // #cbc4ac against #b9ae83, a difference of 1.2 on an axis that was
        // 99.7 wide. Shape survives that, and survives a photograph, a still
        // frame and peripheral vision with it.
        //
        // Deny on the left, Approve on the right - the same order on every
        // screen, the desktop's included (CardWords.BUTTONS,
        // docs/ARCHITECTURE.md §3). It is also where this card's swipe goes:
        // right approves, left denies.
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            // AN EXPIRED CARD SHOWS NO BUTTONS (DEF-010, 2026-10-11).
            //
            // Measured on the owner's phone: he tapped Approve several times on
            // an expired card, nothing happened, and nothing acknowledged the
            // tap - because `canDecide` is false once the deadline passes, so
            // both buttons were correctly disabled and correctly inert. The
            // gate was right and the reason was already on screen (`why`, drawn
            // above), and he still tapped: a faded control captioned by a line
            // he had not connected to it does not read as "you cannot act".
            //
            // So the dead state is no longer expressed by dimming the pair: while
            // expired this row draws NOTHING AT ALL. Nothing to tap, and the
            // reason is said ONCE, above, where the decision would have been -
            // not twice on one small card (the lead's ruling, 2026-10-11).
            if (!expired) {
                Refuse(CardWords.BUTTONS[0], enabled = canDeny && !decided, onClick = deny)
                // APPROVE BECOMES REFRESH WHEN THE CARD CANNOT SAY WHAT IT IS
                // ASKING FOR (2026-11-18, [CardDetail]): a yes the owner was
                // never shown the meaning of is the blank cheque this card
                // exists to prevent. It is REPLACED, not dimmed - a faded button
                // captioned by a line nobody connects to it reads as a bug
                // (DEF-010's lesson). Deny is outside this branch on purpose:
                // refusing needs no reading and is never held.
                if (detailOffers.refresh) {
                    Quiet(
                        CardDetail.REFRESH,
                        enabled = !decided,
                        onClick = onRefresh,
                    )
                } else {
                    // Review ruling 8.2: on a state-replacing card the first
                    // press only arms it - the label says which press this is,
                    // so a person reading the button sees the state change and
                    // nothing has been sent while it still reads "Approve".
                    Affirm(
                        if (replace && replaceArmed) ReplaceConfirm.CONFIRM_LABEL
                        else CardWords.BUTTONS[1],
                        enabled = canApprove && !decided,
                        onClick = approvePress,
                    )
                }
            }
        }
        // THE ONE LINE THAT SAYS A CHECK IS COMING (the owner's ruling of
        // 2026-10-30: the phone's fingerprint for the same cards the desktop
        // asks Windows Hello for). Under the buttons, on its own line, rather
        // than as a third child of the Row above: a sentence squeezed between
        // Deny and Approve wraps to three words a line on a narrow phone. The
        // buttons themselves keep the shared CardWords.BUTTONS ("Deny",
        // "Approve") word for word, so the two apps' card controls still read
        // the same. An expired card draws nothing at all (DEF-010), and a card
        // with no Approve to press has `approveCheck == null`.
        if (!expired && approveCheck != null) {
            Spacer(Modifier.height(6.dp))
            Text(
                text = approveCheck,
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textMid,
            )
        }
        if (showFooter) {
            Spacer(Modifier.height(8.dp))
            Text(
                "Nothing runs until you decide.",
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textMid,
            )
        }
    }
    }
}

/**
 * Whole seconds until [expiryMs], rounded UP.
 *
 * Up, so the readout says 00:01 for the last partial second and reaches 00:00
 * only at the moment the card flips to "Expired". Rounding down showed 00:00
 * for up to a second while the buttons still worked, which reads as a clock
 * that is wrong.
 */
private fun secondsUntil(expiryMs: Long, nowMs: Long = System.currentTimeMillis()): Long =
    ((expiryMs - nowMs + 999L) / 1000L).coerceAtLeast(0L)

/**
 * One clock per card, ticking on the second boundary.
 *
 * Returned as a [State] rather than a value so that only the composables that
 * read `.value` recompose on each tick. The card body only passes it along.
 * Sleeps to the next boundary rather than a flat 1000ms, so "00:43" changes
 * when the second actually turns, not up to a second late.
 */
@Composable
private fun rememberSecondsLeft(expiryMs: Long): State<Long> {
    val left = remember(expiryMs) { mutableLongStateOf(secondsUntil(expiryMs)) }
    LaunchedEffect(expiryMs) {
        while (true) {
            val now = System.currentTimeMillis()
            left.longValue = secondsUntil(expiryMs, now)
            if (now >= expiryMs) break
            val toBoundary = (expiryMs - now) % 1000L
            delay(if (toBoundary == 0L) 1000L else toBoundary)
        }
    }
    return left
}

/**
 * The thin bar along the card's top that runs down to the deadline.
 *
 * Full when this phone first showed the card, empty at the deadline. The API
 * sends only when an approval expires, not when it was raised, so "full" can
 * only mean "when you first saw it" - a card opened with 40 seconds left
 * starts full and empties in 40 seconds, which is the part that matters to
 * the person reading it. Saveable, so a rotation does not refill it.
 *
 * It uses the shared [Meter], which glides between values over the motion
 * token's duration: one smooth step down per second, never a flash. With
 * reduced motion on, that glide is zero and it steps.
 */
@Composable
private fun ExpiryBar(expiryMs: Long, secondsLeft: State<Long>) {
    val chrome = LocalChrome.current
    // Keyed on the deadline: if the desktop moves it, the bar starts over
    // from the new one instead of measuring against the old total.
    val total = rememberSaveable(expiryMs) { secondsLeft.value.coerceAtLeast(1L) }
    val fraction = secondsLeft.value.toFloat() / total.toFloat()
    Meter(
        fraction = fraction,
        color = chrome.warnMark,
        track = chrome.hairline,
        height = 2,
        // The words are in the readout at the bottom of the card; a bar is
        // read out as nothing useful, so it says nothing.
        modifier = Modifier.clearAndSetSemantics { },
    )
}

/**
 * The readout's three facts as data: the label, the digits, and whether the
 * last minute has started.
 *
 * WHY A FUNCTION AND NOT THREE LOCALS IN THE COMPOSABLE. This is the part of
 * the timer a JVM test can hold: [ExpiryCountdown] needs Compose to run and
 * this project has no Compose UI test (the same limit `ExpiredCardShowsNoButtonsTest`
 * names for itself). So the rule - the last minute says "EXPIRING SOON" - and
 * the clock's own wording live here, where `CardTimerTest` drives every
 * boundary with no device, and the composable below only reads them. What is
 * drawn and what is tested cannot drift apart.
 *
 * WHAT IT COUNTS (the owner's ruling of 2026-10-30: "if there is a card with a
 * limited time of any kind, be sure to put the timer on it"). `expires_at_ms`
 * is `normalisePendingRow`'s reading of the backend's `expires_in`: the
 * REQUEST's remaining wait, computed against this phone's clock at the moment
 * the queue was read. The card still has no deadline of its own - nothing is
 * refused here because the clock reached zero - so a row with no `expires_in`
 * (a pairing, a key registration, a restore) draws no timer at all.
 */
internal data class CountdownReadout(
    val label: String,
    val digits: String,
    val soon: Boolean,
)

internal fun countdownReadout(sec: Long): CountdownReadout {
    val left = sec.coerceAtLeast(0L)
    val soon = left in 1L..60L
    return CountdownReadout(
        label = if (soon) "EXPIRING SOON" else "EXPIRES IN",
        digits = clockCountdown(left),
        soon = soon,
    )
}

/**
 * The deadline readout: "EXPIRES IN 00:43", the number in the machine face.
 *
 * Its own composable purely so the per-second tick invalidates this row and
 * nothing else. Kept in the card body, the same tick re-ran the title, the
 * summary, the risk line and both buttons once a second per card.
 *
 * "00:43" rather than the old "Expires in 0m 43s": a clock reads at a glance,
 * and the fixed-width digits do not shuffle the line sideways every second.
 * Past ten minutes the seconds are noise, so it says "12 MIN". Under a minute
 * the label becomes "EXPIRING SOON" and both halves turn warning-coloured
 * (2026-10-30: the owner's timer, and a visible warning in the last minute).
 *
 * A screen reader hears the sentence, not the digits - "zero zero colon forty
 * three" is not an answer. There is deliberately no live region here: it
 * changes every second and would never stop talking.
 */
@Composable
private fun ExpiryCountdown(secondsLeft: State<Long>) {
    val chrome = LocalChrome.current
    val left = secondsLeft.value
    val readout = countdownReadout(left)
    Row(
        verticalAlignment = Alignment.CenterVertically,
        modifier = Modifier.clearAndSetSemantics { contentDescription = spokenCountdown(left) },
    ) {
        Text(
            readout.label,
            style = MaterialTheme.typography.labelSmall,
            color = if (readout.soon) chrome.warnInk else chrome.textMid,
        )
        Spacer(Modifier.width(8.dp))
        Text(
            readout.digits,
            style = JarvisType.machine,
            color = if (readout.soon) chrome.warnInk else chrome.textHi,
        )
    }
}

/**
 * "00:43" under ten minutes, "12 MIN" under an hour, "2 H 05 MIN" beyond.
 *
 * Padded by hand rather than with `String.format`, which uses the phone's
 * locale and would print Arabic-Indic or Devanagari digits on some phones -
 * inside a monospace readout that is meant to be read like an instrument.
 */
private fun clockCountdown(sec: Long): String = when {
    sec >= 3600L -> "${sec / 3600L} H ${((sec % 3600L) / 60L).toString().padStart(2, '0')} MIN"
    sec >= 600L -> "${sec / 60L} MIN"
    else -> "${(sec / 60L).toString().padStart(2, '0')}:${(sec % 60L).toString().padStart(2, '0')}"
}

private fun spokenCountdown(sec: Long): String {
    val h = sec / 3600L
    val m = (sec % 3600L) / 60L
    val s = sec % 60L
    fun unit(n: Long, one: String) = if (n == 1L) "1 $one" else "$n ${one}s"
    return when {
        h > 0L -> "Expires in ${unit(h, "hour")} ${unit(m, "minute")}"
        sec >= 600L -> "Expires in ${unit(m, "minute")}"
        m > 0L -> "Expires in ${unit(m, "minute")} ${unit(s, "second")}"
        else -> "Expires in ${unit(s, "second")}"
    }
}

/**
 * "Swipe works on this one": a short horizontal stroke with a head at each
 * end - the drawn version of the "↔" it replaces.
 *
 * Drawn in a 16dp box with round caps, the same stroke weight family as the
 * nav icons (NavIcons.kt), so it sits in the text line like they do.
 */
@Composable
private fun SwipeGlyph(tint: Color) {
    Box(
        Modifier
            .size(16.dp)
            .drawBehind {
                val w = 1.5.dp.toPx()
                val y = size.height / 2f
                val l = size.width * 0.12f
                val r = size.width * 0.88f
                val head = size.width * 0.22f
                drawLine(tint, Offset(l, y), Offset(r, y), w, cap = StrokeCap.Round)
                drawLine(tint, Offset(l, y), Offset(l + head, y - head), w, cap = StrokeCap.Round)
                drawLine(tint, Offset(l, y), Offset(l + head, y + head), w, cap = StrokeCap.Round)
                drawLine(tint, Offset(r, y), Offset(r - head, y - head), w, cap = StrokeCap.Round)
                drawLine(tint, Offset(r, y), Offset(r - head, y + head), w, cap = StrokeCap.Round)
            },
    )
}

/**
 * "Tap a button for this one": a ring with a pressed point at its centre -
 * a fingertip on glass, not a hand.
 *
 * Replaces "✋", which was the one full-colour system emoji on the card and
 * drew differently on every phone maker's emoji font. The meaning it carried
 * is kept: this card will not take a gesture, it wants a deliberate tap.
 */
@Composable
private fun TapGlyph(tint: Color) {
    Box(
        Modifier
            .size(16.dp)
            .drawBehind {
                val w = 1.5.dp.toPx()
                drawCircle(
                    color = tint,
                    radius = size.minDimension / 2f - w,
                    style = Stroke(width = w),
                )
                drawCircle(color = tint, radius = size.minDimension * 0.14f)
            },
    )
}

@Composable
private fun OptionsList(options: List<com.jarvis.client.net.ProposalOption>) {
    val chrome = LocalChrome.current
    val shape = LocalRadii.current.controlShape
    Column(
        Modifier
            .fillMaxWidth()
            .clip(shape)
            .background(chrome.surface1)
            .border(1.dp, chrome.hairline, shape)
            .padding(10.dp),
    ) {
        Text(
            if (options.size == 1) "The plan" else "${options.size} ways to do this",
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textMid,
        )
        options.forEachIndexed { i, option ->
            Spacer(Modifier.height(if (i == 0) 6.dp else 8.dp))
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(
                    option.label.ifBlank { option.id.ifBlank { "Option ${i + 1}" } },
                    style = MaterialTheme.typography.titleSmall,
                    color = chrome.textHi,
                    modifier = Modifier.weight(1f),
                )
                if (option.weight.equals("heavy", ignoreCase = true)) {
                    Spacer(Modifier.width(8.dp))
                    // The shared label shape - fully round means "a fact,
                    // not a button" - instead of a hand-set 6dp corner.
                    Pill("HEAVY", color = chrome.warnInk)
                }
            }
            if (option.summary.isNotBlank()) {
                Spacer(Modifier.height(2.dp))
                Text(option.summary, style = MaterialTheme.typography.bodySmall, color = chrome.textMid)
            }
        }
    }
}

/**
 * Where this action reaches, as the shared [Pill]: fully round, which in this
 * app means "a label, not a control". It was a 6dp-cornered box of its own,
 * which is the shape the app's buttons use.
 */
@Composable
private fun ReachBadge(item: PendingItem) {
    val chrome = LocalChrome.current
    if (!item.risk.classified) {
        Pill("UNCLASSIFIED", color = chrome.badInk)
    } else {
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            if (item.risk.reach == "outbound") {
                Pill("LEAVES THIS MACHINE", color = chrome.warnInk)
            }
            if (item.risk.reversible == "no") {
                Pill("NO UNDO", color = chrome.warnInk)
            }
            if (item.risk.reach != "outbound" && item.risk.reversible != "no") {
                Pill("LOCAL", color = chrome.textMid)
            }
        }
    }
}

@Composable
private fun RaisedChip(
    raised: com.jarvis.client.net.Raised,
    expanded: Boolean,
    onToggle: () -> Unit,
) {
    val chrome = LocalChrome.current
    val shape = LocalRadii.current.controlShape
    Column(
        Modifier
            .fillMaxWidth()
            .clip(shape)
            .background(chrome.badInk.copy(alpha = 0.10f))
            .border(1.dp, chrome.badInk.copy(alpha = 0.4f), shape)
            .padding(10.dp),
    ) {
        Text(
            text = raised.text.ifBlank { "Tier raised — this text tried to rush you" },
            style = MaterialTheme.typography.labelMedium,
            color = chrome.badInk,
        )
        if (raised.quote.isNotBlank()) {
            Spacer(Modifier.height(6.dp))
            Text(
                text = "“${raised.quote}”",
                style = MaterialTheme.typography.bodyMedium,
                color = chrome.textHi,
            )
        }
        if (raised.source.isNotBlank()) {
            Spacer(Modifier.height(4.dp))
            // Named, never quoted.
            Text(
                text = "from ${raised.source}",
                style = MaterialTheme.typography.labelSmall,
                color = chrome.textMid,
            )
        }
        // No repeat of the count here. The scanner folds it into `text` already
        // — the API's own example is "Tier raised — this text tried to rush you
        // (4th time today)" — so rendering it again said the same thing twice in
        // two different wordings, which reads like two separate warnings.
        if (raised.context.isNotBlank()) {
            Spacer(Modifier.height(2.dp))
            // The shared Quiet part, not `clickable` on a Text - see the
            // matching note in ApprovalCard. The -10dp cancels Quiet's own
            // inner padding so the words line up with the text above.
            Quiet(
                text = if (expanded) "Hide surrounding text" else "Show surrounding text",
                modifier = Modifier.offset(x = (-10).dp),
                onClick = onToggle,
            )
            AnimatedVisibility(expanded) {
                // Page or document text. Never shown without the user asking:
                // it is the attacker's medium, and a card that unfolds into a
                // wall of it becomes the thing nobody reads.
                Text(
                    text = raised.context,
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid,
                    modifier = Modifier.padding(top = 2.dp),
                )
            }
        }
    }
}

/**
 * What decides where the card [id] sits among [waiting] (their ids, in the
 * order drawn): the cards above it, and whether the "N waiting on you" heading
 * is there. Read by [ApprovalCard]'s mis-tap guard.
 */
internal fun cardPositionKey(waiting: List<String>, id: String): String =
    waiting.takeWhile { it != id }.joinToString(",") + "|" + (waiting.size > 1)
