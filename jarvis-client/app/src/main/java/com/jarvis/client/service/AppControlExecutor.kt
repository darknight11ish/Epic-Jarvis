package com.jarvis.client.service

import android.content.Context
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.data.AppCommands
import com.jarvis.client.data.AppControl
import com.jarvis.client.data.AppControlCommand
import com.jarvis.client.data.AppControlStore
import com.jarvis.client.data.CardShield
import com.jarvis.client.data.MoneySites
import com.jarvis.client.data.ScreenAsk
import com.jarvis.client.net.ScreenText
import com.jarvis.client.platform.DeviceSecure
import com.jarvis.client.platform.OtherAppShortcuts
import java.util.concurrent.atomic.AtomicBoolean
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.launch
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext

/**
 * Runs ONE carded step. This is the ONLY thing that ever drives
 * [JarvisAccessibilityService] to act, and it acts only on a step the PC's
 * `/api/app-control/step` route returned.
 *
 * It never plans: the plan comes from the PC (the chat tool that will call
 * [start] is the next slice - see the app-control report). It never retries a
 * changed screen, never picks another control and never auto-approves: the PC
 * raises ONE approval card and nothing runs until the owner says yes. The
 * allow-list is enforced here before the request leaves the phone, and again by
 * the PC, and the phone's option and Android's own accessibility switch are
 * both checked first.
 *
 * NOTHING about a screen or typed text is logged. A successful [Reply.Done]
 * means "the approved action was performed", never a claim about what the app
 * then did. A refusal may carry a stable code (`ui_tree_blank`,
 * `text_not_taken`) beside its plain sentence.
 */
object AppControlExecutor {

    /** What one run came to, in plain words for the screen. */
    sealed interface Reply {
        /** The approved step was performed and the PC was told so. */
        data class Done(val sentence: String) : Reply

        /** Nothing ran, or the run stopped; [sentence] says why. */
        data class Stopped(val sentence: String) : Reply

        /** The words on [app]'s screen, read because the owner asked. */
        data class Seen(val app: String, val words: ScreenText.Words) : Reply

        /** Nothing ran, and the reason is one of the fixed refusals. */
        data class Refused(val sentence: String, val code: String = "") : Reply
    }

    /** Asked of every poll; set by [stop] and never cleared, so a stop is final for that run. */
    @Volatile
    private var stopRequested: Boolean = false

    /** One screen run at a time on this phone. */
    private val running = AtomicBoolean(false)

    /** The phone's own Stop. A stop is the safe direction, so it needs no card from the PC. */
    fun stop() {
        stopRequested = true
    }

    /**
     * Asks the PC to act once, waits for the owner's card, performs the ONE
     * approved step and reports the result. The caller supplies the plan the
     * PC's chat proposed; nothing here invents one.
     */
    suspend fun start(
        context: Context,
        plan: AppControl.Step,
        why: String = "",
    ): Reply {
        stopRequested = false
        val store = AppControlStore(context)
        val service = JarvisAccessibilityService.instance()

        // The phone's own checks, before anything is read or sent. ONE read of
        // the screen answers both "which app is in front" and "is there
        // anything readable on it", so a blank screen is named as such instead
        // of being sent to the PC as an empty one.
        val read = withContext(Dispatchers.Main.immediate) { service?.readScreen() }
        val unreadable = read as? JarvisAccessibilityService.Read.Unreadable
        val foreground = when (read) {
            is JarvisAccessibilityService.Read.Seen -> read.snapshot.app
            is JarvisAccessibilityService.Read.Unreadable -> read.app
            null -> ""
        }
        val refusal = AppControl.whyNotAllowed(
            optionOn = store.optionOn(),
            android = store.androidState(),
            allowed = store.entries(),
            foreground = foreground,
            stale = JarvisRuntime.stale.value,
            serviceConnected = service != null,
        )
        // A connected service that cannot read the screen is not "no service":
        // say the honest thing about the screen instead.
        if (refusal == AppControl.Why.NO_SERVICE && unreadable != null) {
            return Reply.Refused(unreadable.sentence, unreadable.code)
        }
        if (refusal != null) return Reply.Refused(AppControl.said(refusal))
        if (!AppControl.ACTIONS.contains(plan.action)) {
            return Reply.Refused(AppControl.said(AppControl.Why.VERB))
        }
        if (plan.action == "type" && plan.text.isNullOrEmpty()) {
            return Reply.Refused(AppControl.said(AppControl.Why.VERB))
        }
        if (plan.target?.id.isNullOrBlank() && plan.target?.text.isNullOrBlank() &&
            plan.action != "back" && plan.action != "home"
        ) {
            return Reply.Refused(AppControl.said(AppControl.Why.VERB))
        }
        // Checked BEFORE the plan is sent, so the PC never raises a card for a
        // step it would have to refuse.
        if (looksLikePasswordTarget(plan)) {
            return Reply.Refused(AppControl.said(AppControl.Why.PASSWORD))
        }

        val snapshot = when (read) {
            is JarvisAccessibilityService.Read.Seen -> read.snapshot
            null -> return Reply.Refused(AppControl.SNAPSHOT_EMPTY)
            is JarvisAccessibilityService.Read.Unreadable ->
                return Reply.Refused(read.sentence, read.code)
        }
        val app = snapshot.app
        if (!store.isAllowed(app)) return Reply.Refused(AppControl.said(AppControl.Why.NOT_LISTED))
        val appName = store.entries().firstOrNull { it.packageName == app }?.label ?: store.labelOf(app)
        val body = AppControl.runBody(store.entries(), app, appName, plan, snapshot)

        val (runStatus, runBody) = JarvisRuntime.api.appControlRun(body)
        val first = AppControl.parseRun(runStatus, runBody)
        val run = when (first) {
            is AppControl.RunReply.Pending -> first
            is AppControl.RunReply.Off ->
                return Reply.Refused(first.sentence.ifBlank { AppControl.said(AppControl.Why.OPTION_OFF) })
            is AppControl.RunReply.Refused -> return Reply.Refused(first.sentence)
            is AppControl.RunReply.Failed -> return Reply.Refused(first.sentence)
            AppControl.RunReply.RouteMissing -> return Reply.Refused(AppControl.NO_ROUTE)
            AppControl.RunReply.Unknown -> return Reply.Refused(AppControl.NO_ANSWER)
        }

        return waitForStep(run.runId, app, plan, service)
    }

    /**
     * Asks the PC to plan ONE step from the owner's words and the masked
     * screen, waits for the owner's card, performs that exact step and reports
     * the result. This is the ONLY planning entry point: there is no auto
     * second step - after a step has run the owner has to press Ask again,
     * which sends a fresh request and raises a fresh card.
     *
     * [onWaiting] is called the moment the PC answers 202, with the plain
     * sentence to show while the card waits (it names the ONE step and the
     * local model that planned it).
     */
    suspend fun askInApp(
        context: Context,
        target: AppControl.AppEntry,
        want: String,
        onWaiting: (String) -> Unit = {},
    ): Reply {
        if (!running.compareAndSet(false, true)) {
            return Reply.Refused(AppControlCommand.ALREADY_RUNNING)
        }
        return try {
            stopRequested = false
            val service = JarvisAccessibilityService.instance()
            withStopOnScreen(service) { planAndRun(context, target, want, onWaiting) }
        } finally {
            running.set(false)
        }
    }

    /**
     * One of the owner's saved commands ([AppCommands]): the app's own shortcut
     * when the command has one and the phone can start it, otherwise a press on
     * the button the command names. Either way the PC raises ONE card first,
     * and nothing is planned by a model.
     */
    suspend fun runSaved(
        context: Context,
        target: AppControl.AppEntry,
        command: AppCommands.Command,
        onWaiting: (String) -> Unit = {},
    ): Reply {
        if (!running.compareAndSet(false, true)) {
            return Reply.Refused(AppControlCommand.ALREADY_RUNNING)
        }
        return try {
            stopRequested = false
            val service = JarvisAccessibilityService.instance()
            withStopOnScreen(service) { savedCommand(context, target, command, onWaiting) }
        } finally {
            running.set(false)
        }
    }

    private suspend fun savedCommand(
        context: Context,
        target: AppControl.AppEntry,
        command: AppCommands.Command,
        onWaiting: (String) -> Unit,
    ): Reply {
        val store = AppControlStore(context)
        val service = JarvisAccessibilityService.instance()
        AppControl.whyNotAllowed(
            optionOn = store.optionOn(),
            android = store.androidState(),
            allowed = store.entries(),
            foreground = target.packageName,
            stale = JarvisRuntime.stale.value,
            serviceConnected = service != null,
        )?.let { return Reply.Refused(AppControl.said(it)) }
        if (service == null) return Reply.Refused(AppControl.said(AppControl.Why.NO_SERVICE))

        if (command.shortcutId.isNotBlank()) {
            val shortcut = OtherAppShortcuts.find(service, target.packageName, command.shortcutId)
            if (shortcut != null) return runShortcut(service, store, target, command, shortcut, onWaiting)
            if (command.press.isBlank()) return Reply.Refused(AppCommands.SHORTCUT_UNAVAILABLE)
        }

        bringToFront(service, target)?.let { return Reply.Stopped(it) }
        val read = withContext(Dispatchers.Main.immediate) { service.readScreen() }
        val snapshot = when (read) {
            is JarvisAccessibilityService.Read.Seen -> read.snapshot
            is JarvisAccessibilityService.Read.Unreadable ->
                return Reply.Refused(read.sentence, read.code)
        }
        if (snapshot.app != target.packageName) {
            return Reply.Refused(AppControl.said(AppControl.Why.TARGET_CHANGED))
        }
        val control = when (val found = AppCommands.findButton(snapshot.controls, command.press)) {
            is AppCommands.Button.Found -> found.control
            AppCommands.Button.NotFound ->
                return Reply.Refused(AppCommands.notFound(command.press, target.label))
            AppCommands.Button.Several ->
                return Reply.Refused(AppCommands.several(command.press, target.label))
        }
        val step = AppControl.Step("tap", control)
        if (looksLikePasswordTarget(step)) return Reply.Refused(AppControl.said(AppControl.Why.PASSWORD))
        if (stopRequested) return Reply.Stopped(STOPPED)
        val body = AppControl.runBody(
            store.entries(), snapshot.app, target.label, step, snapshot, why = command.phrase,
        )
        val (status, answer) = JarvisRuntime.api.appControlRun(body)
        val run = when (val first = AppControl.parseRun(status, answer)) {
            is AppControl.RunReply.Pending -> first
            else -> return runRefusal(first)
        }
        val words = control.text.ifBlank { command.press }
        onWaiting(AppCommands.waiting("press \"$words\"", target.label))
        return waitForStep(run.runId, snapshot.app, step, service, target)
    }

    /** The app's own shortcut: one card, then exactly that shortcut is started. */
    private suspend fun runShortcut(
        service: JarvisAccessibilityService,
        store: AppControlStore,
        target: AppControl.AppEntry,
        command: AppCommands.Command,
        shortcut: OtherAppShortcuts.Item,
        onWaiting: (String) -> Unit,
    ): Reply {
        val body = AppCommands.shortcutBody(
            store.entries(), target, shortcut.id, shortcut.label, command.phrase,
        )
        val (status, answer) = JarvisRuntime.api.appControlRun(body)
        val run = when (val first = AppControl.parseRun(status, answer)) {
            is AppControl.RunReply.Pending -> first
            else -> return runRefusal(first)
        }
        onWaiting(AppCommands.waiting("the shortcut \"${shortcut.label}\"", target.label))
        val deadline = System.currentTimeMillis() + CARD_WAIT_MS
        while (true) {
            if (stopRequested) {
                bestEffortStop(run.runId)
                return Reply.Stopped(STOPPED)
            }
            if (JarvisRuntime.stale.value) {
                bestEffortStop(run.runId)
                return Reply.Stopped(AppControl.said(AppControl.Why.STALE))
            }
            if (System.currentTimeMillis() > deadline) {
                bestEffortStop(run.runId)
                return Reply.Stopped(CARD_UNANSWERED)
            }
            delay(POLL_MS)
            val (peekStatus, peekAnswer) = JarvisRuntime.api.appControlStep(AppControl.peekBody(run.runId))
            when (val peek = AppControl.parseStep(peekStatus, peekAnswer)) {
                AppControl.StepReply.Approved -> Unit
                AppControl.StepReply.Pending, AppControl.StepReply.Unknown -> continue
                AppControl.StepReply.RouteMissing -> return Reply.Refused(AppControl.NO_ROUTE)
                is AppControl.StepReply.Stopped -> return Reply.Stopped(peek.sentence)
                is AppControl.StepReply.Ended ->
                    return Reply.Stopped(peek.sentence.ifBlank { stoppedWords(peek.status) })
                else -> return Reply.Stopped(stoppedWords(""))
            }
            val (stepStatus, stepAnswer) =
                JarvisRuntime.api.appControlStep(AppCommands.shortcutStepBody(run.runId))
            val step = when (val reply = AppControl.parseStep(stepStatus, stepAnswer)) {
                is AppControl.StepReply.Step -> reply.step
                is AppControl.StepReply.Stopped -> return Reply.Stopped(reply.sentence)
                is AppControl.StepReply.Ended ->
                    return Reply.Stopped(reply.sentence.ifBlank { stoppedWords(reply.status) })
                else -> continue
            }
            if (step.action != AppControl.SHORTCUT || step.target?.id != shortcut.id) {
                bestEffortStop(run.runId)
                return Reply.Refused(AppControl.said(AppControl.Why.NOT_PLANNED))
            }
            if (stopRequested) {
                bestEffortStop(run.runId)
                return Reply.Stopped(STOPPED)
            }
            val started = withContext(Dispatchers.Main.immediate) {
                OtherAppShortcuts.start(service, target.packageName, shortcut.id)
            }
            reportResult(run.runId, failed = !started)
            return if (started) Reply.Done("Done. That was the shortcut you approved.")
            else Reply.Refused(AppCommands.SHORTCUT_UNAVAILABLE)
        }
    }

    /**
     * The owner's own "read my screen" or "scroll down" ([com.jarvis.client.data.ScreenAsk])
     * in the listed app [target]. With free scrolling (the default, his
     * decision of 2026-12-30) there is no card: his words are the yes, and
     * nothing is sent to the PC to do it. With "every time", the PC raises one
     * card for the scroll and one for the read, exactly like any other step.
     * Either way: the listed app only, never a fixed "never" app, not on a
     * locked phone, not on a stale link, and Stop is on screen.
     *
     * [up] null means no scroll. [read] reads the words afterwards.
     */
    suspend fun screen(
        context: Context,
        target: AppControl.AppEntry,
        up: Boolean?,
        read: Boolean,
        said: String,
        onWaiting: (String) -> Unit = {},
    ): Reply {
        if (!running.compareAndSet(false, true)) return Reply.Refused(ScreenAsk.BUSY)
        return try {
            stopRequested = false
            val service = JarvisAccessibilityService.instance()
            withStopOnScreen(service) { screenSteps(context, target, up, read, said, onWaiting) }
        } finally {
            running.set(false)
        }
    }

    private suspend fun screenSteps(
        context: Context,
        target: AppControl.AppEntry,
        up: Boolean?,
        read: Boolean,
        said: String,
        onWaiting: (String) -> Unit,
    ): Reply {
        val store = AppControlStore(context)
        val service = JarvisAccessibilityService.instance()
        screenRefusal(context, store, target)?.let { return Reply.Refused(it) }
        if (service == null) return Reply.Refused(AppControl.said(AppControl.Why.NO_SERVICE))
        val free = store.freeScroll()
        bringToFront(service, target)?.let { return Reply.Stopped(it) }
        if (up != null) {
            val step = AppControl.Step(AppControl.SCROLL, null, if (up) "up" else "down")
            val scrolled = if (free) {
                screenStillOk(context, store, service, target)?.let { return it }
                when (val o = withContext(Dispatchers.Main.immediate) { service.scroll(target.packageName, up) }) {
                    JarvisAccessibilityService.Outcome.Done ->
                        Reply.Done(ScreenAsk.scrolled(target.label, up))
                    is JarvisAccessibilityService.Outcome.Refused -> Reply.Refused(o.sentence, o.code)
                }
            } else {
                carded(store, service, target, step, said, "scroll ${step.text}", onWaiting)
            }
            if (scrolled !is Reply.Done) return scrolled
            if (!read) return Reply.Done(ScreenAsk.scrolled(target.label, up))
            delay(SETTLE_MS)
        }
        if (!free) {
            val allowed = carded(
                store, service, target, AppControl.Step(AppControl.READ, null), said,
                "read the screen", onWaiting,
            )
            if (allowed !is Reply.Done) return allowed
        }
        screenStillOk(context, store, service, target)?.let { return it }
        // Off the main thread: a long page is thousands of calls into the other app.
        val words = withContext(Dispatchers.Default) { service.readWords(target.packageName) }
        if (words == null || words.text.isBlank()) {
            return Reply.Refused(AppControl.BLANK_TREE, AppControl.CODE_BLANK_TREE)
        }
        return Reply.Seen(target.label, words)
    }

    /** Every check, without acting: why this phone may not read or scroll [target] now. */
    private fun screenRefusal(context: Context, store: AppControlStore, target: AppControl.AppEntry): String? {
        AppControl.whyNotAllowed(
            optionOn = store.optionOn(),
            android = store.androidState(),
            allowed = store.entries(),
            foreground = target.packageName,
            stale = JarvisRuntime.stale.value,
            serviceConnected = JarvisAccessibilityService.instance() != null,
        )?.let { return AppControl.said(it) }
        store.neverRead(target.packageName, JarvisRuntime.settings.security.value.neverApps)
            ?.let { return it }
        return if (DeviceSecure.isLocked(context)) ScreenAsk.LOCKED else null
    }

    /** Looked again just before acting: Stop, the checks, and the same app still in front. */
    private suspend fun screenStillOk(
        context: Context,
        store: AppControlStore,
        service: JarvisAccessibilityService,
        target: AppControl.AppEntry,
    ): Reply? {
        if (stopRequested) return Reply.Stopped(STOPPED)
        screenRefusal(context, store, target)?.let { return Reply.Refused(it) }
        withContext(Dispatchers.Main.immediate) { service.moneySite(target.packageName) }
            ?.let { return Reply.Refused(it, MoneySites.CODE) }
        val front = withContext(Dispatchers.Main.immediate) { service.frontOtherApp() }
        return if (front == target.packageName) null
        else Reply.Stopped(AppControl.said(AppControl.Why.TARGET_CHANGED))
    }

    /** One card on the PC for one scroll or read ("every time"). */
    private suspend fun carded(
        store: AppControlStore,
        service: JarvisAccessibilityService,
        target: AppControl.AppEntry,
        step: AppControl.Step,
        said: String,
        what: String,
        onWaiting: (String) -> Unit,
    ): Reply {
        bringToFront(service, target)?.let { return Reply.Stopped(it) }
        val seen = withContext(Dispatchers.Main.immediate) { service.readScreen() }
        val snapshot = when (seen) {
            is JarvisAccessibilityService.Read.Seen -> seen.snapshot
            is JarvisAccessibilityService.Read.Unreadable -> return Reply.Refused(seen.sentence, seen.code)
        }
        if (snapshot.app != target.packageName) {
            return Reply.Refused(AppControl.said(AppControl.Why.TARGET_CHANGED))
        }
        if (stopRequested) return Reply.Stopped(STOPPED)
        val body = AppControl.runBody(
            store.entries(), snapshot.app, target.label, step, snapshot, why = said,
        )
        val (status, answer) = JarvisRuntime.api.appControlRun(body)
        val run = when (val first = AppControl.parseRun(status, answer)) {
            is AppControl.RunReply.Pending -> first
            else -> return runRefusal(first)
        }
        onWaiting(ScreenAsk.waitingCard(target.label, what))
        return waitForStep(run.runId, snapshot.app, step, service, target)
    }

    private fun runRefusal(reply: AppControl.RunReply): Reply = when (reply) {
        is AppControl.RunReply.Off ->
            Reply.Refused(reply.sentence.ifBlank { AppControl.said(AppControl.Why.OPTION_OFF) })
        is AppControl.RunReply.Refused -> Reply.Refused(reply.sentence)
        is AppControl.RunReply.Failed -> Reply.Refused(reply.sentence)
        AppControl.RunReply.RouteMissing -> Reply.Refused(AppControl.NO_ROUTE)
        else -> Reply.Refused(AppControl.NO_ANSWER)
    }

    /**
     * The always-visible Stop: up for as long as [block] runs, over every app.
     * It hides only while Atlas's own approval card is on screen, because
     * nothing may sit over a card (and Deny there ends the run).
     */
    private suspend fun withStopOnScreen(
        service: JarvisAccessibilityService?,
        block: suspend () -> Reply,
    ): Reply = coroutineScope {
        val watch = launch(Dispatchers.Main.immediate) {
            CardShield.onScreen.collect { card ->
                if (card) service?.hideStop() else service?.showStop { stop() }
            }
        }
        try {
            block()
        } finally {
            watch.cancel()
            withContext(NonCancellable + Dispatchers.Main.immediate) { service?.hideStop() }
        }
    }

    /**
     * Brings the listed app to the front and waits until its screen can be
     * read. Null when it is there; otherwise the plain reason. Nothing is
     * tapped. Opening is only ever an app on the owner's list.
     */
    private suspend fun bringToFront(
        service: JarvisAccessibilityService,
        app: AppControl.AppEntry,
    ): String? {
        if (frontApp(service) == app.packageName) return null
        val opened = withContext(Dispatchers.Main.immediate) { service.openApp(app.packageName) }
        if (!opened) return "Atlas could not open ${app.label}, so nothing was read and nothing ran."
        val deadline = System.currentTimeMillis() + OPEN_WAIT_MS
        while (System.currentTimeMillis() < deadline) {
            if (stopRequested) return STOPPED
            delay(OPEN_POLL_MS)
            if (frontApp(service) == app.packageName) {
                delay(SETTLE_MS)
                return null
            }
        }
        return "${app.label} did not come to the front, so nothing ran. Is the phone unlocked?"
    }

    private suspend fun frontApp(service: JarvisAccessibilityService): String =
        withContext(Dispatchers.Main.immediate) {
            // A screen with nothing readable is still the app in front; the
            // read that follows says it is blank.
            when (val read = service.readScreen()) {
                is JarvisAccessibilityService.Read.Seen -> read.snapshot.app
                is JarvisAccessibilityService.Read.Unreadable -> read.app
            }
        }

    private suspend fun planAndRun(
        context: Context,
        target: AppControl.AppEntry,
        want: String,
        onWaiting: (String) -> Unit,
    ): Reply {
        val store = AppControlStore(context)
        val service = JarvisAccessibilityService.instance()
        val wantText = want.trim().take(AppControl.WANT_MAX)
        if (wantText.isEmpty()) {
            return Reply.Refused("Type what you want Atlas to do on this screen first.")
        }
        // The phone's own checks, BEFORE the app is opened or anything read.
        // The app asked for is the one that will be in front.
        AppControl.whyNotAllowed(
            optionOn = store.optionOn(),
            android = store.androidState(),
            allowed = store.entries(),
            foreground = target.packageName,
            stale = JarvisRuntime.stale.value,
            serviceConnected = service != null,
        )?.let { return Reply.Refused(AppControl.said(it)) }
        if (service == null) return Reply.Refused(AppControl.said(AppControl.Why.NO_SERVICE))
        bringToFront(service, target)?.let { return Reply.Stopped(it) }
        // As in [start], ONE read answers both the app and "is there anything
        // readable here", so a blank screen is named rather than planned from.
        val read = withContext(Dispatchers.Main.immediate) { service?.readScreen() }
        val unreadable = read as? JarvisAccessibilityService.Read.Unreadable
        val foreground = when (read) {
            is JarvisAccessibilityService.Read.Seen -> read.snapshot.app
            is JarvisAccessibilityService.Read.Unreadable -> read.app
            null -> ""
        }
        val refusal = AppControl.whyNotAllowed(
            optionOn = store.optionOn(),
            android = store.androidState(),
            allowed = store.entries(),
            foreground = foreground,
            stale = JarvisRuntime.stale.value,
            serviceConnected = service != null,
        )
        // A connected service that cannot read the screen is not "no service".
        if (refusal == AppControl.Why.NO_SERVICE && unreadable != null) {
            return Reply.Refused(unreadable.sentence, unreadable.code)
        }
        refusal?.let { return Reply.Refused(AppControl.said(it)) }

        val snapshot = when (read) {
            is JarvisAccessibilityService.Read.Seen -> read.snapshot
            null -> return Reply.Refused(AppControl.SNAPSHOT_EMPTY)
            is JarvisAccessibilityService.Read.Unreadable ->
                return Reply.Refused(read.sentence, read.code)
        }
        val app = snapshot.app
        if (app != target.packageName) return Reply.Refused(AppControl.said(AppControl.Why.TARGET_CHANGED))
        if (stopRequested) return Reply.Stopped(STOPPED)
        val body = AppControl.planBody(store.entries(), wantText, snapshot, target.label)

        val (planStatus, planBody) = JarvisRuntime.api.appControlPlan(body)
        val first = AppControl.parsePlan(planStatus, planBody)
        val pending = when (first) {
            is AppControl.PlanReply.Pending -> first
            is AppControl.PlanReply.Off ->
                return Reply.Refused(first.sentence.ifBlank { AppControl.said(AppControl.Why.OPTION_OFF) })
            is AppControl.PlanReply.Refused -> return Reply.Refused(first.sentence)
            is AppControl.PlanReply.Failed -> return Reply.Refused(first.sentence)
            AppControl.PlanReply.RouteMissing -> return Reply.Refused(AppControl.NO_ROUTE)
            AppControl.PlanReply.Unknown -> return Reply.Refused(AppControl.NO_ANSWER)
        }
        onWaiting(AppControl.planWaitingLine(pending))
        return waitForStep(pending.runId, app, null, service, target)
    }

    /**
     * Waits for the ONE card's answer, then performs exactly the step the PC
     * returned. [plan] is the proposed step for `/run` (it must come back
     * unchanged); it is null for the planning flow, where the PC's own card
     * named the step and the phone only shape-checks it before acting.
     */
    private suspend fun waitForStep(
        runId: String,
        app: String,
        plan: AppControl.Step?,
        service: JarvisAccessibilityService?,
        open: AppControl.AppEntry? = null,
    ): Reply {
        val deadline = System.currentTimeMillis() + CARD_WAIT_MS
        while (true) {
            if (stopRequested) {
                bestEffortStop(runId)
                return Reply.Stopped(STOPPED)
            }
            if (JarvisRuntime.stale.value) {
                bestEffortStop(runId)
                return Reply.Stopped(AppControl.said(AppControl.Why.STALE))
            }
            if (System.currentTimeMillis() > deadline) {
                bestEffortStop(runId)
                return Reply.Stopped(CARD_UNANSWERED)
            }
            delay(POLL_MS)
            if (open != null && service != null) {
                // Ask only whether the card was answered. Approving on this
                // phone leaves Atlas in front, so the approved app is brought
                // back before its screen is read for the step.
                val (status, answer) = JarvisRuntime.api.appControlStep(AppControl.peekBody(runId))
                when (val peek = AppControl.parseStep(status, answer)) {
                    AppControl.StepReply.Approved -> bringToFront(service, open)?.let {
                        bestEffortStop(runId)
                        return Reply.Stopped(it)
                    }
                    AppControl.StepReply.Pending, AppControl.StepReply.Unknown -> continue
                    AppControl.StepReply.RouteMissing -> return Reply.Refused(AppControl.NO_ROUTE)
                    is AppControl.StepReply.Stopped -> return Reply.Stopped(peek.sentence)
                    is AppControl.StepReply.Ended ->
                        return Reply.Stopped(peek.sentence.ifBlank { stoppedWords(peek.status) })
                    else -> return Reply.Stopped(stoppedWords(""))
                }
            }
            val fresh = withContext(Dispatchers.Main.immediate) { service?.readScreen() }
            val freshSnapshot = (fresh as? JarvisAccessibilityService.Read.Seen)?.snapshot
            val (stepStatus, stepBody) = if (freshSnapshot == null) {
                // The screen went away (locked, another window, or nothing
                // readable on it): ask without a snapshot.
                0 to null
            } else {
                JarvisRuntime.api.appControlStep(AppControl.stepBody(runId, freshSnapshot))
            }
            when (val reply = AppControl.parseStep(stepStatus, stepBody)) {
                AppControl.StepReply.Pending, AppControl.StepReply.Approved -> continue
                AppControl.StepReply.RouteMissing -> return Reply.Refused(AppControl.NO_ROUTE)
                AppControl.StepReply.Unknown -> {
                    if (freshSnapshot == null) {
                        // No snapshot to send: the screen is not the one the card
                        // named, so stop - naming a blank screen as blank.
                        bestEffortStop(runId)
                        val unreadable = fresh as? JarvisAccessibilityService.Read.Unreadable
                        return Reply.Stopped(
                            unreadable?.sentence
                                ?: AppControl.said(AppControl.Why.TARGET_CHANGED),
                        )
                    }
                    continue
                }
                is AppControl.StepReply.Failed -> return Reply.Stopped(reply.sentence)
                is AppControl.StepReply.Stopped -> return Reply.Stopped(reply.sentence)
                is AppControl.StepReply.Ended -> return Reply.Stopped(reply.sentence.ifBlank { stoppedWords(reply.status) })
                is AppControl.StepReply.Delivered ->
                    return Reply.Stopped(if (reply.sentence.isBlank()) "That run already ran its one step." else reply.sentence)
                is AppControl.StepReply.Step -> {
                    // The ONE step the PC approved must be the one we asked for
                    // (`/run`); for the planning flow it must at least be one
                    // shape-valid step, and it was validated again by the PC.
                    if (plan != null) {
                        if (!AppControl.matches(plan, reply.step)) {
                            bestEffortStop(runId)
                            return Reply.Refused(AppControl.said(AppControl.Why.NOT_PLANNED))
                        }
                    } else if (!saneStep(reply.step)) {
                        bestEffortStop(runId)
                        return Reply.Refused(AppControl.said(AppControl.Why.VERB))
                    }
                    if (stopRequested) {
                        bestEffortStop(runId)
                        return Reply.Stopped(STOPPED)
                    }
                    val outcome = withContext(Dispatchers.Main.immediate) {
                        JarvisAccessibilityService.instance()?.performStep(reply.step, app)
                    } ?: JarvisAccessibilityService.Outcome.Refused(
                        AppControl.said(AppControl.Why.NO_SERVICE),
                    )
                    when (outcome) {
                        JarvisAccessibilityService.Outcome.Done -> {
                            reportResult(runId, failed = false)
                            return Reply.Done("Done. That was the one step you approved.")
                        }
                        is JarvisAccessibilityService.Outcome.Refused -> {
                            reportResult(runId, failed = true)
                            return Reply.Refused(outcome.sentence, outcome.code)
                        }
                    }
                }
            }
        }
    }

    /** A returned step the phone can act on at all; the PC refuses the rest. */
    private fun saneStep(step: AppControl.Step): Boolean {
        if (!AppControl.ACTIONS.contains(step.action)) return false
        if (step.action == "type" && step.text.isNullOrEmpty()) return false
        if (step.action == AppControl.SCROLL || step.action == AppControl.READ) return true
        if (step.action != "back" && step.action != "home") {
            if (step.target == null) return false
            if (step.target.id.isBlank() && step.target.text.isBlank()) return false
        }
        if (looksLikePasswordTarget(step)) return false
        return true
    }

    /**
     * A password target is refused before the card is raised: the step names a
     * field, and either the target's own words say password/one-time code or
     * the action on it is `type`. `type` alone is not enough to call it a
     * password field - a NON-password text field is exactly what `type` is for
     * - so this is a word check plus the field's own words, and the service
     * checks Android's own `isPassword` flag again immediately before acting.
     */
    private fun looksLikePasswordTarget(plan: AppControl.Step): Boolean {
        val words = buildString {
            append(plan.target?.text.orEmpty()); append(' ')
            append(plan.target?.id.orEmpty())
        }.lowercase()
        return PASSWORD_WORDS.any { words.contains(it) }
    }

    private suspend fun bestEffortStop(runId: String) {
        runCatching { JarvisRuntime.api.appControlStep(AppControl.stopBody(runId)) }
    }

    private suspend fun reportResult(runId: String, failed: Boolean) {
        runCatching { JarvisRuntime.api.appControlStep(AppControl.resultBody(runId, failed)) }
    }

    private fun stoppedWords(status: String): String = when (status) {
        "denied" -> "You said no, so nothing ran."
        "timed_out" -> "The card timed out, so nothing ran."
        "refused" -> "Your PC refused that step, so nothing ran."
        "failed" -> "The step failed, and nothing else will run."
        else -> "The run is over. Nothing else will run."
    }

    /** After this long waiting for the card, the run is stopped rather than left hanging. */
    private const val CARD_WAIT_MS = 240_000L

    /** How often the phone asks for the ONE step while the card waits. */
    private const val POLL_MS = 1_500L

    /** How long an app is given to come to the front, and to settle there. */
    private const val OPEN_WAIT_MS = 8_000L
    private const val OPEN_POLL_MS = 400L
    private const val SETTLE_MS = 800L

    private const val STOPPED = "Stopped. Nothing more will run."
    private const val CARD_UNANSWERED =
        "Your PC is still waiting for you to answer the card, so the run was " +
            "stopped. Nothing ran. Ask again when you are ready to decide."

    private val PASSWORD_WORDS = listOf(
        "password", "passcode", "passphrase", "credential", "verification code",
        "one-time code", "one time code", "otp", "2fa", "two-factor", "two factor",
    )
}
