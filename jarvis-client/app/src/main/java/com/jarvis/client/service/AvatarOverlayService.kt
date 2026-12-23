package com.jarvis.client.service

import androidx.compose.ui.graphics.toArgb
import android.animation.ValueAnimator
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.drawable.GradientDrawable
import android.os.IBinder
import android.provider.Settings
import android.util.Log
import android.util.TypedValue
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.WindowManager
import android.view.animation.AccelerateDecelerateInterpolator
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.LinkState
import com.jarvis.client.MainActivity
import com.jarvis.client.R
import com.jarvis.client.data.ActivityPanelMode
import com.jarvis.client.data.FloatingAvatarMode
import com.jarvis.client.data.FloatingIconSize
import com.jarvis.client.data.FloatingMotion
import com.jarvis.client.data.floatingMotion
import com.jarvis.client.data.PipPresence
import com.jarvis.client.data.Security
import com.jarvis.client.data.floatingAvatarShowsContent
import com.jarvis.client.net.ActivityPanel
import com.jarvis.client.net.CardWords
import com.jarvis.client.net.Steps
import com.jarvis.client.net.TaskSteps
import kotlin.math.abs
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * The Overlay path of "Floating Jarvis" (`data/FloatingAvatar.kt`,
 * `docs/JARVIS-API.md` section 56): a small, draggable Jarvis avatar drawn
 * on top of every other app (`TYPE_APPLICATION_OVERLAY`).
 *
 * Voice only, and display only. This window shows two things - a coloured
 * badge for whether the PC is reachable, and, by dimming the whole avatar,
 * whether this phone is actually listening at all right now (see
 * [updateAvatar]) - and does exactly one thing on a tap: bring the real app
 * to the front. It cannot change a setting, approve a card, or read
 * anything out loud by itself - the microphone it answers to is
 * [WakeWordService]'s own "hey Jarvis" listener, started and stopped from
 * the app's own Checks screen, never from here (rule 4, and CLAUDE.md's "a
 * client must not do speech-to-text": nothing here transcribes anything).
 *
 * Started and stopped only from [MainActivity]'s own `LaunchedEffect`, which
 * is the one place that both reads the setting and re-checks the permission
 * (`Settings.canDrawOverlays`, revocable at any time in Android's own
 * settings) - this service re-checks it too, on principle, since nothing
 * stops it being started some other way (`adb`, a stale PendingIntent).
 *
 * The live activity panel (the owner's request of 2026-12-14, his choice
 * "inside Atlas, and also over other apps when you tap the floating circle"):
 * while Atlas is working, or for a minute after, a tap shows a small panel
 * under the face instead of opening the app - the status, the step it is on
 * and the last few things it did ([ActivityPanel.overlayLines]), with Open
 * Atlas, and Pause and Stop when the owner keeps them on. Those two only ever
 * make Atlas do less; nothing here approves or answers a card - a waiting
 * card is only named, and Open Atlas goes to the app where it is answered.
 * With nothing running a tap opens the app exactly as before. With App lock
 * on the panel shows the status alone.
 *
 * Size and motion (the owner's pick of 2026-12-16, "a small animated icon
 * you can resize in chat"): the icon is one of four sizes
 * ([FloatingIconSize], Medium is the 56 dp it always was), changed in
 * Settings or by chat, and resized here in place. It breathes slowly while
 * this phone listens and pulses while it heard you or Atlas is working
 * ([floatingMotion]); it only shrinks a little from full size, so nothing
 * clips, and it stays still when the owner turns motion off or Android's own
 * "Remove animations" is on.
 *
 * App lock: the same rule the class doc of [floatingAvatarShowsContent]
 * explains - App lock does not change what this badge shows, matching the
 * desktop's own floating face (owner's decision, 2026-09-27, cross-cutting
 * audit finding #7). Tapping it still always opens the real app, whose own
 * lock screen decides what happens next; this service does not duplicate
 * that check, only the little it shows beforehand.
 */
class AvatarOverlayService : Service() {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private var watcher: Job? = null

    private lateinit var windowManager: WindowManager
    private var avatarView: View? = null
    private var iconView: ImageView? = null
    private var shownSize: FloatingIconSize? = null
    private var shownMotion: FloatingMotion? = null
    private var motion: ValueAnimator? = null
    private var looker: Job? = null
    private var dot: View? = null
    private var avatarParams: WindowManager.LayoutParams? = null

    // The live activity panel over other apps (see the class doc).
    private var panelView: LinearLayout? = null
    private var panelWatcher: Job? = null
    private var pipUpNow = false

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        JarvisRuntime.initialize(this)
        ensureChannel(this)
        // Bug audit 2026-09-27, finding #6: this is started with
        // ContextCompat.startForegroundService, so on Android 8.1+ Android
        // crashes the whole app if the service stops without ever calling
        // startForeground() first ("Context.startForegroundService() did
        // not then call Service.startForeground()"). goForeground() is the
        // only call that reaches startForeground(), so it must run before
        // any path below that can call stopSelf() - including the
        // permission check, which used to run first and could stop the
        // service before startForeground() had ever been called.
        if (!goForeground()) {
            stopSelf()
            return
        }
        // Checked again here, not only by the caller: nothing stops this
        // service being started some other way, and adding a window without
        // the permission throws rather than failing quietly. Still runs
        // before the window is ever added, so the permission gate itself is
        // unchanged - only the crash-inducing order above it.
        if (!Settings.canDrawOverlays(this)) {
            Log.w(TAG, "started without the overlay permission; stopping")
            stopSelf()
            return
        }
        if (!addAvatarView()) {
            stopSelf()
            return
        }
        _running.value = true
        watcher = scope.launch {
            combine(
                JarvisRuntime.link,
                JarvisRuntime.settings.security,
                WakeWordService.state,
                // "Floating Jarvis" yields to Android's picture-in-picture
                // window (2026-10-30, docs/PIP-DESIGN.md §2.2): while that
                // window is up this overlay hides its own view - GONE, not a
                // stop, so the setting is untouched - and comes back when the
                // window ends. One Jarvis on screen, and the one showing real
                // content is the one that stays.
                PipPresence.up,
            ) { link, security, listening, pipUp -> Facts(link, security, listening, pipUp) }
                .collect { facts ->
                    updateAvatar(facts.link, facts.security, facts.listening, facts.pipUp)
                }
        }
        val settings = JarvisRuntime.settings
        looker = scope.launch {
            combine(
                settings.floatingIconSize,
                settings.floatingIconMotion,
                WakeWordService.state,
                JarvisRuntime.panelRun,
                PipPresence.up,
            ) { size, motionOn, listening, run, pipUp ->
                val working = run != null && run.endedMs == null
                val move = floatingMotion(
                    motionOn = motionOn,
                    animatorsOn = ValueAnimator.areAnimatorsEnabled(),
                    listening = listening.on,
                    heard = listening == WakeListen.Heard,
                    working = working,
                )
                size to (if (pipUp) FloatingMotion.STILL else move)
            }.collect { (size, move) ->
                resizeAvatar(size)
                animateAvatar(move)
            }
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            // Bug audit 2026-09-27, finding #5: this used to only stop the
            // service, so the setting still said Overlay - the next time
            // MainActivity.onResume ran, its own LaunchedEffect saw Overlay
            // still on and the permission still granted, and started this
            // right back up. "Turn off" now really turns it off, with the
            // exact call Settings' own Floating Jarvis switch uses
            // (MainActivity's onFloatingAvatarChange, wired to
            // SettingsScreen).
            JarvisRuntime.settings.setFloatingAvatar(FloatingAvatarMode.OFF)
            stopSelf()
            return START_NOT_STICKY
        }
        // No restart of its own - the same choice WakeWordService makes, and
        // for the same reason: [MainActivity]'s `LaunchedEffect` is the one
        // place that decides whether this should be running, and it starts
        // this again on its own the next time the app is opened while the
        // setting and the permission both still say yes.
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        _running.value = false
        watcher?.cancel()
        looker?.cancel()
        motion?.cancel()
        motion = null
        closePanel()
        scope.cancel()
        removeAvatarView()
        super.onDestroy()
    }

    // ------------------------------------------------------------- the window

    private fun addAvatarView(): Boolean {
        // `getSystemService(Class<T>)` directly, not through `ContextCompat`:
        // that overload has been the platform's own since API 23, well
        // under this app's `minSdk` 33, and `WindowManager` is one of the
        // standard services it resolves.
        windowManager = getSystemService(WindowManager::class.java) ?: return false
        val size = JarvisRuntime.settings.floatingIconSize.value
        val sizePx = dp(size.dp)
        val icon = ImageView(this).apply {
            setImageResource(R.mipmap.ic_launcher_round)
            background = GradientDrawable().apply {
                shape = GradientDrawable.OVAL
                setColor(Color.parseColor("#04070C"))
            }
        }
        val badge = View(this).apply {
            background = GradientDrawable().apply {
                shape = GradientDrawable.OVAL
                setColor(neutralColor)
            }
            visibility = View.INVISIBLE
        }
        val root = FrameLayout(this).apply {
            addView(icon, FrameLayout.LayoutParams(sizePx, sizePx))
            addView(
                badge,
                FrameLayout.LayoutParams(dp(BADGE_SIZE_DP), dp(BADGE_SIZE_DP)).apply {
                    gravity = Gravity.TOP or Gravity.END
                },
            )
        }
        dot = badge
        iconView = icon
        shownSize = size

        val layoutParams = WindowManager.LayoutParams(
            sizePx,
            sizePx,
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            // NOT_FOCUSABLE: this window never takes key input or steals
            // focus from whatever app is in front. NOT_TOUCH_MODAL: a touch
            // outside this small window passes straight through to the app
            // underneath, rather than this window swallowing the whole
            // screen's touches the way a modal dialog would.
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
            PixelFormat.TRANSLUCENT,
        ).apply {
            gravity = Gravity.TOP or Gravity.START
            x = dp(16)
            y = dp(120)
        }
        root.setOnTouchListener(DragAndTap(layoutParams))
        avatarParams = layoutParams
        val added = runCatching { windowManager.addView(root, layoutParams) }
            .onFailure { Log.w(TAG, "could not add the overlay window", it) }
            .isSuccess
        // Only a window that was really added is remembered (and removed later).
        if (added) {
            avatarView = root
        } else {
            dot = null
            iconView = null
        }
        return added
    }

    private fun removeAvatarView() {
        val view = avatarView ?: return
        avatarView = null
        dot = null
        iconView = null
        runCatching { windowManager.removeView(view) }
            .onFailure { Log.w(TAG, "could not remove the overlay window", it) }
    }

    /**
     * The two things this window shows, and only while [floatingAvatarShowsContent]:
     * whether the PC is reachable (the badge) and whether this phone is
     * actually listening at all (the whole avatar dims when it is not) - the
     * brief's own worry, "if the phone can't reach the PC, the avatar should
     * say so plainly ... rather than floating uselessly", applies just as
     * much to "Listen on this phone" being off: with nothing recording,
     * "open a chat" or anything else said to it can never be heard.
     *
     * And [pipUp]: while Android's picture-in-picture window is up, this
     * overlay YIELDS (2026-10-30, `docs/PIP-DESIGN.md` §2.2) - the whole view
     * goes [View.GONE], not stopped, so the setting and the permission are
     * untouched and the face is shown again the moment the window ends. One
     * Jarvis on screen, and the one showing the owner real content - the small
     * window with the answer or the conversation - is the one that stays.
     */
    private fun updateAvatar(
        link: LinkState,
        security: Security,
        listening: WakeListen,
        pipUp: Boolean,
    ) {
        val view = avatarView
        val badge = dot
        val bg = badge?.background as? GradientDrawable
        pipUpNow = pipUp
        if (pipUp) {
            view?.visibility = View.GONE
            closePanel()
            return
        }
        view?.visibility = View.VISIBLE
        val showsContent = floatingAvatarShowsContent(security.appLock)
        view?.alpha = if (showsContent && listening.on) FULL_ALPHA else DIM_ALPHA
        if (badge == null || bg == null) return
        if (!showsContent) {
            bg.setColor(neutralColor)
            badge.visibility = View.INVISIBLE
            return
        }
        when (link) {
            LinkState.CONNECTED -> badge.visibility = View.INVISIBLE
            LinkState.RECONNECTING -> {
                bg.setColor(warnColor)
                badge.visibility = View.VISIBLE
            }
            LinkState.OFFLINE -> {
                bg.setColor(badColor)
                badge.visibility = View.VISIBLE
            }
        }
    }

    /**
     * A new size from Settings or chat: the window and the icon grow or shrink
     * in place, keeping the top-left corner where the owner dragged it. An
     * open panel closes, since it was placed for the old size.
     */
    private fun resizeAvatar(size: FloatingIconSize) {
        if (size == shownSize) return
        val view = avatarView ?: return
        val icon = iconView ?: return
        val lp = avatarParams ?: return
        val px = dp(size.dp)
        closePanel()
        icon.layoutParams = (icon.layoutParams as FrameLayout.LayoutParams).apply {
            width = px
            height = px
        }
        lp.width = px
        lp.height = px
        val done = runCatching { windowManager.updateViewLayout(view, lp) }
            .onFailure { Log.w(TAG, "could not resize the overlay window", it) }
            .isSuccess
        if (done) shownSize = size
    }

    /** Starts, changes or stops the icon's motion ([FloatingMotion]). */
    private fun animateAvatar(move: FloatingMotion) {
        if (move == shownMotion) return
        shownMotion = move
        motion?.cancel()
        motion = null
        val icon = iconView ?: return
        if (move == FloatingMotion.STILL) {
            icon.scaleX = 1f
            icon.scaleY = 1f
            return
        }
        motion = ValueAnimator.ofFloat(1f, move.low).apply {
            duration = move.periodMs / 2
            repeatMode = ValueAnimator.REVERSE
            repeatCount = ValueAnimator.INFINITE
            interpolator = AccelerateDecelerateInterpolator()
            addUpdateListener {
                val f = it.animatedValue as Float
                icon.scaleX = f
                icon.scaleY = f
            }
            start()
        }
    }

    /**
     * One broadcast of everything the overlay's own view depends on - the four
     * flows [onCreate] combines, named rather than a growing `Triple`/array so
     * the picture-in-picture half cannot be mistaken for the wrong slot.
     */
    private data class Facts(
        val link: LinkState,
        val security: Security,
        val listening: WakeListen,
        val pipUp: Boolean,
    )

    /**
     * Drag to move the window; a short, near-still touch is a tap instead,
     * which brings the real app to the front. The same distinction any
     * floating-icon feature needs, because [WindowManager]'s own touch
     * events give this class both a click and a drag on the same listener,
     * with nothing else to tell them apart.
     */
    private inner class DragAndTap(private val lp: WindowManager.LayoutParams) : View.OnTouchListener {
        private var downX = 0f
        private var downY = 0f
        private var startX = 0
        private var startY = 0
        private var downAt = 0L
        private var dragged = false

        override fun onTouch(v: View, event: MotionEvent): Boolean {
            when (event.action) {
                MotionEvent.ACTION_DOWN -> {
                    downX = event.rawX
                    downY = event.rawY
                    startX = lp.x
                    startY = lp.y
                    downAt = System.currentTimeMillis()
                    dragged = false
                    return true
                }
                MotionEvent.ACTION_MOVE -> {
                    val dx = (event.rawX - downX).toInt()
                    val dy = (event.rawY - downY).toInt()
                    if (!dragged && (abs(dx) > TAP_SLOP_PX || abs(dy) > TAP_SLOP_PX)) {
                        dragged = true
                        closePanel()
                    }
                    if (dragged) {
                        lp.x = startX + dx
                        lp.y = startY + dy
                        // `v` IS the view [addAvatarView] passed to
                        // `addView` (the touch listener is set on that same
                        // `root`, not a child) - `updateViewLayout` must be
                        // called with that exact instance.
                        runCatching { windowManager.updateViewLayout(v, lp) }
                    }
                    return true
                }
                MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                    val quick = System.currentTimeMillis() - downAt < TAP_MAX_MS
                    if (!dragged && quick && event.action == MotionEvent.ACTION_UP) onTap()
                    return true
                }
                else -> return false
            }
        }
    }

    /**
     * A tap on the face: the live activity panel while there is a run to show
     * ([ActivityPanel.tapOpensPanel]), a second tap closes it, and otherwise
     * the app opens exactly as it always has.
     */
    private fun onTap() {
        if (panelView != null) {
            closePanel()
            return
        }
        val mode = JarvisRuntime.settings.activityPanel.value
        if (ActivityPanel.tapOpensPanel(mode, JarvisRuntime.panelRun.value, System.currentTimeMillis())) {
            openPanel()
        } else {
            openApp()
        }
    }

    private fun openPanel() {
        if (panelView != null || pipUpNow) return
        val anchor = avatarParams ?: return
        val metrics = resources.displayMetrics
        val width = minOf(dp(PANEL_WIDTH_DP), metrics.widthPixels - dp(16))
        val panel = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            background = GradientDrawable().apply {
                cornerRadius = dp(14).toFloat()
                setColor(panelColor)
                setStroke(dp(1), edgeColor)
            }
            setPadding(dp(14), dp(12), dp(14), dp(8))
            // The panel's body swallows a tap rather than passing it to the app
            // underneath: a tap here never reaches a control it did not name.
            isClickable = true
        }
        val below = anchor.y < metrics.heightPixels / 2
        val lp = WindowManager.LayoutParams(
            width,
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
            PixelFormat.TRANSLUCENT,
        ).apply {
            gravity = if (below) Gravity.TOP or Gravity.START else Gravity.BOTTOM or Gravity.START
            x = anchor.x.coerceIn(dp(8), maxOf(dp(8), metrics.widthPixels - width - dp(8)))
            y = if (below) {
                anchor.y + anchor.height + dp(8)
            } else {
                metrics.heightPixels - anchor.y + dp(8)
            }
        }
        val added = runCatching { windowManager.addView(panel, lp) }
            .onFailure { Log.w(TAG, "could not add the activity panel", it) }
            .isSuccess
        if (!added) return
        panelView = panel
        panelWatcher = scope.launch {
            while (true) {
                if (!drawPanel(panel)) {
                    closePanel()
                    break
                }
                delay(PANEL_TICK_MS)
            }
        }
    }

    /**
     * Fills the panel from what the app already holds. False when it should
     * close by itself: the setting went Off, or the run ended over a minute
     * ago ([ActivityPanel.pillShown]).
     */
    private fun drawPanel(panel: LinearLayout): Boolean {
        val settings = JarvisRuntime.settings
        val mode = settings.activityPanel.value
        val run = JarvisRuntime.panelRun.value
        val now = System.currentTimeMillis()
        if (mode == ActivityPanelMode.OFF || !ActivityPanel.pillShown(run, now)) return false
        val activity = JarvisRuntime.activity.value
        val linkUp = JarvisRuntime.link.value == LinkState.CONNECTED && !JarvisRuntime.stale.value
        val pending = JarvisRuntime.pending.value
        val chip = ActivityPanel.chip(activity, linkUp, pending.size, run, now)
        val locked = settings.security.value.appLock
        val running = run != null && run.endedMs == null
        val steps = TaskSteps.of(
            JarvisRuntime.panelLog.value, run, activity, CardWords.waiting(pending)?.title, now,
        )
        val lines = if (steps != null) TaskSteps.overlayLines(chip, steps, locked) else ActivityPanel.overlayLines(
            chip = chip,
            current = ActivityPanel.current(activity, JarvisRuntime.activityDetail.value),
            rows = ActivityPanel.rows(JarvisRuntime.panelLog.value, running),
            locked = locked,
            clock = { Steps.clock(it) },
        )
        panel.removeAllViews()
        lines.forEachIndexed { i, line ->
            val view = text(line, if (i == 0) titleColor else bodyColor, if (i == 0) 14f else 13f)
            // The status line is read out when it changes (Working, Waiting...).
            if (i == 0) view.accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
            panel.addView(view)
        }
        val buttons = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.END
        }
        buttons.addView(button(if (pending.isNotEmpty()) TaskSteps.REVIEW else "Open Atlas", titleColor) {
            closePanel()
            openAppPlain()
        })
        if (settings.activityPanelControls.value && ActivityPanel.busy(activity)) {
            if (activity == com.jarvis.client.Activity.PAUSED) {
                buttons.addView(button("Resume", titleColor) { scope.launch { JarvisRuntime.resumeTask() } })
            } else {
                buttons.addView(button("Pause", titleColor) { scope.launch { JarvisRuntime.pauseTask() } })
            }
            buttons.addView(button("Stop", chrome.badInk.toArgb()) { scope.launch { JarvisRuntime.stopFromPanel() } })
        }
        buttons.addView(button("Close", bodyColor) { closePanel() })
        panel.addView(buttons)
        return true
    }

    private fun text(words: String, color: Int, sp: Float) = TextView(this).apply {
        text = words
        setTextColor(color)
        textSize = sp
        setPadding(0, dp(2), 0, dp(2))
    }

    private fun button(words: String, color: Int, onClick: () -> Unit) = TextView(this).apply {
        text = words
        setTextColor(color)
        textSize = 14f
        gravity = Gravity.CENTER
        minHeight = dp(48)
        minWidth = dp(48)
        setPadding(dp(10), 0, dp(10), 0)
        isClickable = true
        setOnClickListener { onClick() }
    }

    private fun closePanel() {
        panelWatcher?.cancel()
        panelWatcher = null
        val view = panelView ?: return
        panelView = null
        runCatching { windowManager.removeView(view) }
            .onFailure { Log.w(TAG, "could not remove the activity panel", it) }
    }

    /**
     * The app, as a plain open: no voice started. Used by the panel's Open
     * button; a waiting card shows on Home there, where it is answered.
     */
    private fun openAppPlain() {
        val intent = Intent(this, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
        runCatching { startActivity(intent) }.onFailure { Log.w(TAG, "could not open the app", it) }
    }

    /**
     * Brings [MainActivity] to the front, ready to talk - the same place
     * saying "open a chat" to a floating avatar reaches
     * ([com.jarvis.client.net.OpenChatPhrase]). Whatever the app lock says
     * happens inside the app itself, exactly as it would from any other
     * launch - this never bypasses it.
     */
    private fun openApp() {
        val intent = Intent(this, MainActivity::class.java)
            .setAction(MainActivity.ACTION_START_VOICE)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
        runCatching { startActivity(intent) }.onFailure { Log.w(TAG, "could not open the app", it) }
    }

    // ------------------------------------------------------------ foreground

    private fun goForeground(): Boolean {
        val stop = PendingIntent.getService(
            this,
            0,
            Intent(this, AvatarOverlayService::class.java).setAction(ACTION_STOP),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val open = PendingIntent.getActivity(
            this,
            0,
            Intent(this, MainActivity::class.java)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        val notification = NotificationCompat.Builder(this, CHANNEL_ID)
            .setLocalOnly(!JarvisRuntime.watchNotificationsAllowed())
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(getString(R.string.avatar_overlay_title))
            .setContentText(getString(R.string.avatar_overlay_text))
            .setStyle(NotificationCompat.BigTextStyle().bigText(getString(R.string.avatar_overlay_text)))
            .setOngoing(true)
            .setSilent(true)
            .setShowWhen(false)
            .setPriority(NotificationCompat.PRIORITY_LOW)
            .setForegroundServiceBehavior(NotificationCompat.FOREGROUND_SERVICE_IMMEDIATE)
            .setContentIntent(open)
            .addAction(0, getString(R.string.avatar_overlay_stop), stop)
            .build()
        return try {
            ServiceCompat.startForeground(
                this,
                NOTIFICATION_ID,
                notification,
                ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE,
            )
            true
        } catch (e: Exception) {
            Log.w(TAG, "startForeground refused", e)
            false
        }
    }

    /** The app's own theme, so the dot and the panel match the rest of Atlas. */
    private val chrome get() = JarvisRuntime.appearance.chrome.value
    private val neutralColor get() = chrome.textLo.toArgb()
    private val warnColor get() = chrome.warnMark.toArgb()
    private val badColor get() = chrome.badMark.toArgb()
    private val panelColor get() = chrome.surface1.copy(alpha = PANEL_ALPHA).toArgb()
    private val edgeColor get() = chrome.hairlineStrong.toArgb()
    private val titleColor get() = chrome.textHi.toArgb()
    private val bodyColor get() = chrome.textMid.toArgb()

    private fun dp(value: Int): Int = TypedValue.applyDimension(
        TypedValue.COMPLEX_UNIT_DIP,
        value.toFloat(),
        resources.displayMetrics,
    ).toInt()

    companion object {
        private const val TAG = "JarvisAvatarOverlay"
        const val CHANNEL_ID = "jarvis_avatar_overlay"
        private const val NOTIFICATION_ID = NotificationIds.AVATAR_OVERLAY
        private const val ACTION_STOP = "com.jarvis.client.STOP_AVATAR_OVERLAY"
        private const val BADGE_SIZE_DP = 16
        private const val TAP_SLOP_PX = 24
        private const val TAP_MAX_MS = 300L
        private const val FULL_ALPHA = 1.0f
        /** Dimmed, not hidden, while nothing is actually listening - still there to tap. */
        private const val DIM_ALPHA = 0.45f

        // The live activity panel over other apps.
        private const val PANEL_WIDTH_DP = 320
        private const val PANEL_TICK_MS = 1_000L
        /** The panel lets a little of the app underneath through. */
        private const val PANEL_ALPHA = 0.94f

        private val _running = MutableStateFlow(false)

        /** Whether the overlay window is up right now. */
        val running: StateFlow<Boolean> = _running.asStateFlow()

        /** Only from [MainActivity]'s own `LaunchedEffect` - see the class doc. */
        fun start(context: Context) {
            if (_running.value) return
            runCatching {
                ContextCompat.startForegroundService(context, Intent(context, AvatarOverlayService::class.java))
            }.onFailure { Log.w(TAG, "could not start", it) }
        }

        /**
         * A no-op when it is not running, rather than starting the service
         * only to stop it again - which would briefly draw the window it is
         * meant to prevent.
         */
        fun stop(context: Context) {
            if (!_running.value) return
            runCatching {
                context.startService(Intent(context, AvatarOverlayService::class.java).setAction(ACTION_STOP))
            }
        }

        fun ensureChannel(context: Context) {
            val manager = ContextCompat.getSystemService(context, NotificationManager::class.java) ?: return
            manager.createNotificationChannel(
                NotificationChannel(
                    CHANNEL_ID,
                    context.getString(R.string.channel_avatar_name),
                    NotificationManager.IMPORTANCE_LOW,
                ).apply {
                    description = context.getString(R.string.channel_avatar_desc)
                    setShowBadge(false)
                },
            )
        }
    }
}
