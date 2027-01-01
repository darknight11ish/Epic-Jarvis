package com.jarvis.client.service

import androidx.compose.ui.graphics.toArgb
import android.animation.ValueAnimator
import android.app.KeyguardManager
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.Manifest
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.drawable.GradientDrawable
import android.hardware.display.DisplayManager
import android.os.IBinder
import android.os.PowerManager
import android.os.SystemClock
import android.provider.Settings
import android.util.Log
import android.util.TypedValue
import android.view.Gravity
import android.view.HapticFeedbackConstants
import android.view.MotionEvent
import android.view.View
import android.view.ViewConfiguration
import android.view.ViewGroup
import android.view.WindowInsets
import android.view.WindowManager
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import com.jarvis.client.FaceState
import com.jarvis.client.FigureLiveActivity
import com.jarvis.client.InternalLaunch
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.LinkState
import com.jarvis.client.MainActivity
import com.jarvis.client.R
import com.jarvis.client.appLockWouldLock
import com.jarvis.client.data.ActivityPanelMode
import com.jarvis.client.data.CardShield
import com.jarvis.client.data.FLOATING_FPS
import com.jarvis.client.data.FloatingAvatarMode
import com.jarvis.client.data.FloatingClose
import com.jarvis.client.data.FloatingIconSize
import com.jarvis.client.data.FloatingMotion
import com.jarvis.client.data.FloatingTalk
import com.jarvis.client.data.floatingInSight
import com.jarvis.client.data.floatingMotion
import com.jarvis.client.data.floatingScale
import com.jarvis.client.data.HangOut
import com.jarvis.client.data.PipPresence
import com.jarvis.client.data.Security
import com.jarvis.client.data.floatingAvatarShowsContent
import com.jarvis.client.face.ExtrasNow
import com.jarvis.client.face.FaceQuality
import com.jarvis.client.face.FaceTuningAsked
import com.jarvis.client.net.ActivityPanel
import com.jarvis.client.net.AnimalOptions
import com.jarvis.client.net.CardWords
import com.jarvis.client.net.Steps
import com.jarvis.client.net.TaskSteps
import com.jarvis.client.platform.DeviceSecure
import com.jarvis.client.platform.PowerWatch
import com.jarvis.client.voice.LiveRules
import com.jarvis.client.voice.MicPress
import com.jarvis.client.offline.speech.PhoneSpeechRules
import com.jarvis.client.voice.VoiceSession
import kotlin.math.abs
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull

/**
 * The Overlay path of "Floating Atlas" (`data/FloatingAvatar.kt`,
 * `docs/JARVIS-API.md` section 56): a small, draggable Atlas avatar drawn
 * on top of every other app (`TYPE_APPLICATION_OVERLAY`).
 *
 * Voice only. This window shows two things - a coloured
 * badge for whether the PC is reachable, and, by dimming the whole avatar,
 * whether this phone is actually listening at all right now (see
 * [updateAvatar]). A tap brings the real app to the front; holding it is the
 * talk button ([startTalk]) and letting go sends; a double tap opens a small
 * menu (Atlas Live, size, movement, Turn off); dragging it to the Close circle
 * turns it off. It cannot approve a card. Talking goes through the app's own
 * [VoiceSession], so the PC writes the words down (CLAUDE.md: "a client must
 * not do speech-to-text") and every rule of the talk button applies. Nothing
 * is recorded on the lock screen or behind App lock, and the microphone service
 * type is held only while a held recording runs. Atlas Live started from the
 * menu runs behind the figure ([LiveService] holds the microphone): the face
 * acts out what Live is doing, with one line and End Live beside it.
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
 * "Hang out on my screen" (the owner, 2026-12-22; [HangOut], [FloatingFaceView]):
 * while that is on, the window holds the face itself - or a small helper - and
 * keeps the owner company with nothing running. One tap is one of its tricks
 * and two open the app, as on Home. It steps aside for a full-screen app, while
 * the screen is on a TV, for the pictures "Watch with me" takes, and while the
 * app itself is in front; and it walks only when asked to, never while something
 * waits for the owner. "Turn off" on its notification sends it away from this
 * phone only.
 *
 * Battery (the owner, 2026-12-24): nothing here is drawn, moved or timed while
 * nobody can see it - the screen off, the always-on display, the lock screen
 * ([awake]) - and it hears Battery Saver, heat and the owner's own face settings
 * itself, since the app's screen hears nothing while another app is in front.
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
    private var wantedMotion = FloatingMotion.STILL
    private var motion: Job? = null
    private var looker: Job? = null
    private var dot: View? = null

    // "Hang out on my screen" (data/HangOut.kt): the face itself in place of the icon.
    private var faceView: FloatingFaceView? = null
    private var out: Job? = null
    /** The face is what this window shows now, not the icon. */
    private var faceShown = false
    /** Something in front must not be covered: a full-screen app, or the screen is on a TV. */
    private var covering = false
    private var shared = false
    private var movedAt = -HangOut.LEFT_ALONE_MS
    private var avatarParams: WindowManager.LayoutParams? = null

    // The live activity panel over other apps (see the class doc).
    private var panelView: LinearLayout? = null
    private var panelWatcher: Job? = null
    private var pipUpNow = false

    // The Close circle shown while the icon is dragged.
    private var closeTarget: TextView? = null
    /** The panel on screen is the double-tap menu. */
    private var menuUp = false

    // Hold to talk: the recording this window started, and its "Listening" line.
    private var talking = false
    private var talkFrom = 0L
    private var loudest = 0f
    private var talkWatch: Job? = null
    private var talkDone: Job? = null
    private var listenChip: TextView? = null

    // Atlas Live behind the figure: its line and buttons.
    private var liveBar: LinearLayout? = null
    private var liveText: TextView? = null
    private var liveQuiet: View? = null

    /** The phone is awake and unlocked: a window over other apps can be seen ([floatingInSight]). */
    private val awake = MutableStateFlow(true)
    private var stopPower: (() -> Unit)? = null
    private val screen = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) = lookAwake()
    }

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
        showing = this
        // Battery Saver, heat and the owner's face settings, for the face out
        // here. MainActivity passes the same on while the app is in front.
        stopPower = PowerWatch.watch(this) { saver, heat -> FaceQuality.power(saver, heat) }
        FaceQuality.battery = { PowerWatch.battery(applicationContext) }
        ContextCompat.registerReceiver(
            this, screen,
            IntentFilter().apply {
                addAction(Intent.ACTION_SCREEN_OFF)
                addAction(Intent.ACTION_SCREEN_ON)
                addAction(Intent.ACTION_USER_PRESENT)
            },
            ContextCompat.RECEIVER_NOT_EXPORTED,
        )
        lookAwake()
        scope.launch { JarvisRuntime.appearance.faceTuning.collect { FaceQuality.tune(it) } }
        // "Save battery with the face", said while another app is in front.
        scope.launch {
            combine(JarvisRuntime.chat.faceTuningChange, JarvisRuntime.inSight) { change, seen -> change.takeIf { !seen } }
                .collect { if (it != null) FaceTuningAsked.apply(it) }
        }
        watcher = scope.launch {
            combine(
                JarvisRuntime.link,
                JarvisRuntime.settings.security,
                WakeWordService.state,
                // "Floating Atlas" yields to Android's picture-in-picture
                // window (2026-10-30, docs/PIP-DESIGN.md §2.2): while that
                // window is up this overlay hides its own view - GONE, not a
                // stop, so the setting is untouched - and comes back when the
                // window ends. One Atlas on screen, and the one showing real
                // content is the one that stays.
                PipPresence.up,
            ) { link, security, listening, pipUp -> Facts(link, security, listening, pipUp) }
                .collect { facts ->
                    updateAvatar(facts.link, facts.security, facts.listening, facts.pipUp)
                }
        }
        // An approval card is on screen: everything of this service steps away,
        // and comes back when the card leaves ([CardShield]).
        scope.launch { CardShield.onScreen.collect { showOrHide() } }
        out = scope.launch { hangOut() }
        scope.launch {
            JarvisRuntime.liveStatus.map { LiveRules.onHere(it) }.distinctUntilChanged().collectLatest { on ->
                while (on) {
                    drawLive()
                    delay(LIVE_TICK_MS)
                }
                hideLive()
            }
        }
        // Outside Live the face also acts out what this phone is doing itself:
        // hearing, waiting for the answer, reading it out.
        scope.launch {
            combine(
                JarvisRuntime.voice.phase,
                JarvisRuntime.chat.streaming,
                JarvisRuntime.face,
                JarvisRuntime.faceOffline,
                JarvisRuntime.liveStatus,
            ) { phase, streaming, face, offline, live ->
                if (LiveRules.onHere(live)) return@combine
                val now = FloatingTalk.working(
                    calm = !offline && face != FaceState.APPROVAL && face != FaceState.ERROR,
                    hearing = phase == VoiceSession.Phase.CAPTURING,
                    thinking = streaming || phase == VoiceSession.Phase.VERIFYING ||
                        phase == VoiceSession.Phase.THINKING,
                    speaking = phase == VoiceSession.Phase.SPEAKING,
                )
                faceView?.live = now?.let(::faceFor)
            }.collect {}
        }
        val settings = JarvisRuntime.settings
        looker = scope.launch {
            combine(
                settings.floatingIconSize,
                settings.floatingIconMotion,
                WakeWordService.state,
                // A run on the PC, or a turn of this phone's own.
                combine(
                    JarvisRuntime.panelRun,
                    JarvisRuntime.voice.phase,
                    JarvisRuntime.chat.streaming,
                ) { run, phase, streaming ->
                    (run != null && run.endedMs == null) || streaming ||
                        (phase != VoiceSession.Phase.OFF && phase != VoiceSession.Phase.CAPTURING)
                },
                PipPresence.up,
            ) { size, motionOn, listening, working, pipUp ->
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
            turnOff(byHand = intent.getBooleanExtra(EXTRA_BY_HAND, false))
            return START_NOT_STICKY
        }
        // No restart of its own - the same choice WakeWordService makes, and
        // for the same reason: [MainActivity]'s `LaunchedEffect` is the one
        // place that decides whether this should be running, and it starts
        // this again on its own the next time the app is opened while the
        // setting and the permission both still say yes.
        return START_NOT_STICKY
    }

    /**
     * Turns the floating icon off: the notification's "Turn off", the drag to
     * the Close circle and the hold-down menu all come here.
     */
    private fun turnOff(byHand: Boolean) {
        // By the owner's own hand: the hanging-out face also stays away from
        // this phone until asked for again. The shared choice is not changed.
        if (byHand && ExtrasNow.doc?.on("hang") == true) {
            JarvisRuntime.settings.setHangClosed(true)
        }
        // Bug audit 2026-09-27, finding #5: the setting goes Off too, with the
        // same call Settings' own switch uses - stopping the service alone let
        // MainActivity start it again the next time the app was opened.
        JarvisRuntime.settings.setFloatingAvatar(FloatingAvatarMode.OFF)
        stopSelf()
    }

    override fun onDestroy() {
        _running.value = false
        showing = null
        watcher?.cancel()
        looker?.cancel()
        out?.cancel()
        motion?.cancel()
        motion = null
        if (stopPower != null) runCatching { unregisterReceiver(screen) }
        stopPower?.invoke()
        stopPower = null
        closePanel()
        hideCloseTarget()
        endTalk(send = false)
        hideLive()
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
        val face = FloatingFaceView(this).apply { visibility = View.GONE }
        val root = FrameLayout(this).apply {
            addView(icon, FrameLayout.LayoutParams(sizePx, sizePx))
            addView(face, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT))
            addView(
                badge,
                FrameLayout.LayoutParams(dp(BADGE_SIZE_DP), dp(BADGE_SIZE_DP)).apply {
                    gravity = Gravity.TOP or Gravity.END
                },
            )
        }
        FloatingFaceView.slowScreen(icon)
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
            // HARDWARE_ACCELERATED: the animals are drawn by a shader, which
            // Android only runs on the graphics chip.
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL or
                WindowManager.LayoutParams.FLAG_HARDWARE_ACCELERATED,
            PixelFormat.TRANSLUCENT,
        ).apply {
            gravity = Gravity.TOP or Gravity.START
            x = dp(16)
            y = dp(120)
        }
        root.setOnTouchListener(DragAndTap(layoutParams))
        // For TalkBack, whose double tap is a click: it opens the app at once.
        // Talking and the menu are its own actions, since a hold and a double
        // tap on the face are gestures TalkBack keeps for itself.
        root.contentDescription = getString(R.string.avatar_overlay_open)
        root.setOnClickListener { openApp() }
        ViewCompat.addAccessibilityAction(root, getString(R.string.avatar_overlay_talk)) { _, _ ->
            if (talking) endTalk(send = true) else startTalk(held = false)
            true
        }
        ViewCompat.addAccessibilityAction(root, getString(R.string.avatar_overlay_menu)) { _, _ ->
            closePanel()
            openMenu()
            true
        }
        // Whether the app in front has the whole screen (a video, a game): it
        // has hidden the status bar.
        root.setOnApplyWindowInsetsListener { _, insets ->
            covering = !insets.isVisible(WindowInsets.Type.statusBars())
            showOrHide()
            insets
        }
        avatarParams = layoutParams
        val added = runCatching { windowManager.addView(root, layoutParams) }
            .onFailure { Log.w(TAG, "could not add the overlay window", it) }
            .isSuccess
        // Only a window that was really added is remembered (and removed later).
        if (added) {
            avatarView = root
            faceView = face
        } else {
            dot = null
            iconView = null
        }
        return added
    }

    private fun removeAvatarView() {
        val view = avatarView ?: return
        avatarView = null
        faceView = null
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
     * Atlas on screen, and the one showing the owner real content - the small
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
        showOrHide()
        if (pipUp) {
            closePanel()
            return
        }
        val showsContent = floatingAvatarShowsContent(security.appLock)
        // Only the icon: the face says how things are by itself, and it is
        // there for company whether or not this phone listens.
        iconView?.alpha = if (showsContent && listening.on) FULL_ALPHA else DIM_ALPHA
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
        shownSize = size
        fit()
    }

    /** The window as big as what is in it: the icon, or the whole animal. */
    private fun fit() {
        val size = shownSize ?: return
        val view = avatarView ?: return
        val icon = iconView ?: return
        val lp = avatarParams ?: return
        val px = dp(size.dp)
        val menu = menuUp
        closePanel()
        icon.layoutParams = (icon.layoutParams as FrameLayout.LayoutParams).apply {
            width = px
            height = px
        }
        val whole = if (faceShown) dp(HangOut.faceDp(size)) else px
        lp.width = whole
        lp.height = whole
        runCatching { windowManager.updateViewLayout(view, lp) }
            .onFailure { Log.w(TAG, "could not resize the overlay window", it) }
        // The menu's own Smaller and Bigger keep it open, beside the new size.
        if (menu) openMenu()
    }

    // ------------------------------------------------ hanging out (HangOut.kt)

    /** Whether anyone could see it, asked again whenever the screen or the lock changes. */
    private fun lookAwake() {
        val on = getSystemService(PowerManager::class.java)?.isInteractive != false
        val locked = getSystemService(KeyguardManager::class.java)?.isKeyguardLocked == true
        val now = floatingInSight(on, locked)
        if (awake.value == now) return
        awake.value = now
        // Unlocked: somebody is looking at it again.
        if (now) FaceQuality.used(SystemClock.uptimeMillis())
        showOrHide()
    }

    /** The face, the icon, or nothing at all. */
    private fun showOrHide() {
        val root = avatarView ?: return
        val icon = JarvisRuntime.settings.floatingAvatar.value == FloatingAvatarMode.OVERLAY
        // The face also steps aside for its own app, a full screen and a shared one.
        val away = faceShown && (covering || shared || JarvisRuntime.inSight.value)
        val show = !pipUpNow && !CardShield.onScreen.value &&
            awake.value && !away && !outOfPicture && (faceShown || icon)
        root.visibility = if (show) View.VISIBLE else View.GONE
        if (!show) closePanel()
        // Nothing keeps listening behind a lock screen or a card.
        if (!show && !outOfPicture) endTalk(send = false)
        liveBar?.visibility = root.visibility
        if (CardShield.onScreen.value) hideCloseTarget()
        moveIcon()
    }

    /** Swaps the icon for the face when it hangs out, and back. */
    private fun dress(face: Boolean) {
        if (face == faceShown) return
        faceShown = face
        faceView?.visibility = if (face) View.VISIBLE else View.GONE
        iconView?.visibility = if (face) View.GONE else View.VISIBLE
        closePanel()
        fit()
        showOrHide()
    }

    /** Where the window's corner may be: inside the screen, clear of the bars. */
    private fun room(): HangOut.Room {
        val m = windowManager.currentWindowMetrics
        val bars = m.windowInsets.getInsetsIgnoringVisibility(
            WindowInsets.Type.systemBars() or WindowInsets.Type.displayCutout(),
        )
        val gap = dp(HangOut.MARGIN_DP)
        val side = avatarParams?.width ?: 0
        // The window's own zero is below the status bar and right of a side bar.
        val r = (m.bounds.width() - bars.left - bars.right - side - gap).toDouble()
        val b = (m.bounds.height() - bars.top - bars.bottom - side - gap).toDouble()
        val g = gap.toDouble()
        return HangOut.Room(g, g, maxOf(g, r), maxOf(g, b))
    }

    private fun put(at: Pair<Double, Double>) {
        val view = avatarView ?: return
        val lp = avatarParams ?: return
        lp.x = at.first.toInt()
        lp.y = at.second.toInt()
        runCatching { windowManager.updateViewLayout(view, lp) }
    }

    private suspend fun hangOut() {
        var corner = ""
        var place = ""
        var width = 0
        var path = emptyList<Pair<Double, Double>>()
        var here = 0.0 to 0.0
        var looks = 0
        var next = SystemClock.elapsedRealtime() + 40_000L
        var askedWanted = 0L
        while (true) {
            if (!awake.value) {
                // Asleep in a pocket: no timer at all until the phone is unlocked.
                path = emptyList()
                // On the lock screen it also looks for itself now and then, in
                // case Android's word that the phone was unlocked never came.
                if (getSystemService(PowerManager::class.java)?.isInteractive == true) {
                    withTimeoutOrNull(LOCKED_LOOK_MS) { awake.first { it } }
                    lookAwake()
                } else {
                    awake.first { it }
                }
                continue
            }
            delay(if (path.isEmpty()) HANG_TICK_MS else WALK_STEP_MS)
            // The app stops this service when it is turned off, but only while
            // one of its screens is up. It also stops itself, so no permanent
            // notice stays behind for a figure that is Off or no longer allowed
            // (the field test of 2026-12-31).
            if (SystemClock.elapsedRealtime() - askedWanted >= HANG_TICK_MS) {
                askedWanted = SystemClock.elapsedRealtime()
                val wanted = FloatingTalk.stillWanted(
                    canDraw = Settings.canDrawOverlays(this),
                    iconOn = JarvisRuntime.settings.floatingAvatar.value == FloatingAvatarMode.OVERLAY,
                    hanging = ExtrasNow.doc?.on("hang"),
                    hangClosed = JarvisRuntime.settings.hangClosed.value,
                )
                if (!wanted) {
                    stopSelf()
                    return
                }
            }
            val x = ExtrasNow.doc
            val out = HangOut.wanted(x, JarvisRuntime.settings.hangClosed.value, System.currentTimeMillis()) &&
                FloatingFaceView.faceNow() != null
            dress(out)
            if (out && path.isEmpty() && looks++ % 4 == 0) shared = onAnotherScreen()
            showOrHide()
            if (!out || x == null || avatarView?.visibility != View.VISIBLE) {
                path = emptyList()
                if (!out) corner = ""
                continue
            }
            val now = SystemClock.elapsedRealtime()
            val room = room()
            val screen = resources.displayMetrics.widthPixels
            if (x.pick("hang_corner") != corner || x.pick("hang_where") != place || screen != width) {
                // Asked for a corner, or the phone was turned round.
                corner = x.pick("hang_corner")
                place = x.pick("hang_where")
                width = screen
                put(HangOut.cornerSpot(corner, room))
                path = emptyList()
                next = now + 40_000L
            }
            val state = JarvisRuntime.face.value
            val grave = JarvisRuntime.faceSerious.value || JarvisRuntime.faceOffline.value ||
                JarvisRuntime.pending.value.isNotEmpty() || state == FaceState.APPROVAL || state == FaceState.ERROR
            val still = AnimalOptions.effectiveStill(
                JarvisRuntime.appearance.animal.value,
                JarvisRuntime.appearance.look.value.stillAnimal,
                JarvisRuntime.appearance.animalMigrated.value,
            )
            val may = !grave && !still && !talking && liveBar == null && panelView == null && JarvisRuntime.settings.floatingIconMotion.value &&
                ValueAnimator.areAnimatorsEnabled() && now - movedAt > HangOut.LEFT_ALONE_MS
            if (!may) {
                path = emptyList()
                continue
            }
            if (path.isEmpty()) {
                if (now < next) continue
                val lp = avatarParams ?: continue
                here = lp.x.toDouble() to lp.y.toDouble()
                path = HangOut.walk(place, here, room, Math.random(), Math.random())
                next = now + ((if (place == "wander") 110_000L else 55_000L) * (1 + Math.random())).toLong()
                continue
            }
            val to = path.first()
            val dx = to.first - here.first
            val dy = to.second - here.second
            val far = kotlin.math.hypot(dx, dy)
            val pace = maxOf(1.0, HangOut.SPEED_DP * resources.displayMetrics.density * WALK_STEP_MS / 1000.0)
            if (far <= pace) {
                here = to
                path = path.drop(1)
                next = maxOf(next, now + 30_000L)
            } else {
                here = here.first + dx / far * pace to here.second + dy / far * pace
            }
            put(here)
        }
    }

    /**
     * The screen is also on a TV or a projector. A screen RECORDING, or a
     * screen shared in a call, is something Android tells no app about (its
     * callback counts an app's own screens, never a window like this one), so
     * the face can be seen in those - it shows nothing of the owner's.
     */
    private fun onAnotherScreen(): Boolean = getSystemService(DisplayManager::class.java)
        ?.getDisplays(DisplayManager.DISPLAY_CATEGORY_PRESENTATION)?.isNotEmpty() == true

    /** Starts, changes or stops the icon's motion ([FloatingMotion]). */
    private fun animateAvatar(move: FloatingMotion) {
        if (move == wantedMotion) return
        wantedMotion = move
        moveIcon()
    }

    /**
     * The icon's motion as it should be now: [wantedMotion] while the icon is
     * what is on screen, and none behind the face or with the window hidden.
     */
    private fun moveIcon() {
        val icon = iconView ?: return
        val seen = !faceShown && avatarView?.visibility == View.VISIBLE
        val move = if (seen) wantedMotion else FloatingMotion.STILL
        if (move == shownMotion) return
        shownMotion = move
        motion?.cancel()
        motion = null
        fun size(f: Float) {
            icon.scaleX = f
            icon.scaleY = f
        }
        size(1f)
        if (move == FloatingMotion.STILL) return
        motion = scope.launch {
            val from = SystemClock.uptimeMillis()
            while (true) {
                delay(1000L / FLOATING_FPS)
                size(floatingScale(move, SystemClock.uptimeMillis() - from))
            }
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
     * Drag to move the window, or onto the Close circle to turn it off; hold
     * still to talk and let go to send (slide away to drop it); a short,
     * near-still touch is a tap, and two are the menu. The same distinction any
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
        private var lastTap = 0L
        /** This touch is the second tap of a double tap. */
        private var second = false
        private val single = Runnable {
            lastTap = 0L
            onTap()
        }
        private var held = false
        private var overClose = false
        private var holder: View? = null
        private val hold = Runnable {
            val view = holder ?: return@Runnable
            held = true
            view.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS)
            closePanel()
            startTalk(held = true)
        }

        override fun onTouch(v: View, event: MotionEvent): Boolean {
            when (event.action) {
                MotionEvent.ACTION_DOWN -> {
                    downX = event.rawX
                    downY = event.rawY
                    startX = lp.x
                    startY = lp.y
                    downAt = System.currentTimeMillis()
                    dragged = false
                    held = false
                    overClose = false
                    holder = v
                    second = lastTap != 0L &&
                        SystemClock.elapsedRealtime() - lastTap < ViewConfiguration.getDoubleTapTimeout()
                    // The first tap waits to see whether this is its second.
                    v.removeCallbacks(single)
                    faceView?.touched()
                    v.postDelayed(hold, ViewConfiguration.getLongPressTimeout().toLong())
                    return true
                }
                MotionEvent.ACTION_MOVE -> {
                    val dx = (event.rawX - downX).toInt()
                    val dy = (event.rawY - downY).toInt()
                    if (talking) {
                        // A finger that wobbles while talking does not drag it.
                        val away = dp(FloatingTalk.SLIDE_AWAY_DP)
                        if (abs(dx) <= away && abs(dy) <= away) return true
                        endTalk(send = false)
                    }
                    if (!dragged && (abs(dx) > TAP_SLOP_PX || abs(dy) > TAP_SLOP_PX)) {
                        dragged = true
                        v.removeCallbacks(hold)
                        closePanel()
                        showCloseTarget()
                    }
                    if (dragged) {
                        lp.x = startX + dx
                        lp.y = startY + dy
                        // `v` IS the view [addAvatarView] passed to
                        // `addView` (the touch listener is set on that same
                        // `root`, not a child) - `updateViewLayout` must be
                        // called with that exact instance.
                        runCatching { windowManager.updateViewLayout(v, lp) }
                        val over = overCloseTarget(event.rawX, event.rawY)
                        if (over != overClose) {
                            overClose = over
                            if (over) v.performHapticFeedback(HapticFeedbackConstants.LONG_PRESS)
                            markCloseTarget(over)
                        }
                    }
                    return true
                }
                MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                    val quick = System.currentTimeMillis() - downAt < TAP_MAX_MS
                    v.removeCallbacks(hold)
                    holder = null
                    hideCloseTarget()
                    endTalk(send = event.action == MotionEvent.ACTION_UP)
                    if (dragged) movedAt = SystemClock.elapsedRealtime()
                    if (dragged && overClose && event.action == MotionEvent.ACTION_UP) {
                        Toast.makeText(this@AvatarOverlayService, CLOSED_WORDS, Toast.LENGTH_LONG).show()
                        turnOff(byHand = true)
                        return true
                    }
                    if (!dragged && !held && quick && event.action == MotionEvent.ACTION_UP) {
                        // One tap is a trick, or the panel or the app; two
                        // are the menu, so those two wait a moment.
                        val trick = faceShown && panelView == null && !panelFits() &&
                            ExtrasNow.tapIsTrick(FloatingFaceView.character(), JarvisRuntime.face.value)
                        faceView?.touched()
                        if (second) {
                            lastTap = 0L
                            closePanel()
                            openMenu()
                        } else {
                            lastTap = SystemClock.elapsedRealtime()
                            if (trick) {
                                ExtrasNow.trick()
                            } else {
                                v.postDelayed(single, ViewConfiguration.getDoubleTapTimeout().toLong())
                            }
                        }
                    }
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
        if (panelFits()) openPanel() else openApp()
    }

    private fun panelFits(): Boolean = ActivityPanel.tapOpensPanel(
        JarvisRuntime.settings.activityPanel.value,
        JarvisRuntime.panelRun.value,
        System.currentTimeMillis(),
    )

    /**
     * The panel under the face. With [menu] it holds the double-tap menu
     * instead of the live activity lines.
     */
    private fun openPanel(menu: Boolean = false) {
        if (panelView != null || pipUpNow || CardShield.onScreen.value) return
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
        menuUp = menu
        if (menu) {
            drawMenu(panel)
            return
        }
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

    private fun openMenu() = openPanel(menu = true)

    /**
     * The double-tap menu (the owner's requests of 2026-12-23 and 2026-12-25):
     * Atlas Live first, then how big the icon is, whether it moves, open the
     * app, turn it off. Nothing here touches security or a card.
     */
    private fun drawMenu(panel: LinearLayout) {
        val settings = JarvisRuntime.settings
        val size = settings.floatingIconSize.value
        val moving = settings.floatingIconMotion.value
        fun row(vararg buttons: View) = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            buttons.forEach { addView(it) }
        }
        panel.removeAllViews()
        val live = JarvisRuntime.liveOnHere()
        panel.addView(
            row(
                button(if (live) LiveRules.END_LIVE else "Atlas Live", titleColor) {
                    closePanel()
                    if (live) JarvisRuntime.liveEndNow() else startLive()
                },
            ),
        )
        panel.addView(
            row(
                button("Smaller", titleColor) {
                    size.step(-1)?.let { settings.setFloatingIconSize(it) }
                },
                button("Bigger", titleColor) {
                    size.step(1)?.let { settings.setFloatingIconSize(it) }
                },
            ),
        )
        panel.addView(
            row(
                button(if (moving) "Movement: on" else "Movement: off", titleColor) {
                    settings.setFloatingIconMotion(!moving)
                    drawMenu(panel)
                },
            ),
        )
        panel.addView(
            row(
                button("Open Atlas", titleColor) {
                    closePanel()
                    openAppPlain()
                },
                button("Turn off", chrome.badInk.toArgb()) { turnOff(byHand = true) },
                button("Close menu", bodyColor) { closePanel() },
            ),
        )
    }

    // ------------------------------------------------ hold to talk

    /**
     * The talk button, from the floating figure. [held] false is TalkBack's
     * action, which has no finger to lift: a pause sends, as a tap on Home does.
     */
    private fun startTalk(held: Boolean) {
        if (talking || CardShield.onScreen.value) return
        val voice = JarvisRuntime.voice
        val security = JarvisRuntime.settings.security.value
        val why = FloatingTalk.refusal(
            phoneLocked = DeviceSecure.isLocked(this),
            appWouldLock = appLockWouldLock(SystemClock.elapsedRealtime(), security),
            micAllowed = micAllowed(),
            pcAnswered = voice.answered.value,
            canTalk = voice.status.value.canPushToTalk,
            cannotWhy = voice.status.value.listening.pushToTalkWhy,
            linkUp = JarvisRuntime.link.value == LinkState.CONNECTED,
            phoneHearsAway = PhoneSpeechRules.micWithoutLink(JarvisRuntime.phoneSpeechSettings(this).engine),
        )
        if (why != null) return say(why)
        // Live has the microphone already: the figure is being heard.
        if (JarvisRuntime.liveOnHere()) return say(LiveRules.SEEN.getValue("busy_mic") + ".")
        // Android lets a service record only as a microphone service, and may
        // refuse that from behind another app.
        talkDone?.cancel()
        if (!goForeground(mic = true)) return say(FloatingTalk.BLOCKED)
        // Refused above unless the phone is unlocked right now.
        voice.begin(unlockedAtPress = true)
        val refused = voice.notice.value
        if (refused != null && refused != MicPress.RECORDING) {
            goForeground()
            return say(refused)
        }
        if (held) voice.holdStarted()
        talking = true
        talkFrom = SystemClock.elapsedRealtime()
        loudest = 0f
        showListening(if (held) FloatingTalk.LISTENING else FloatingTalk.LISTENING_TAP)
        talkWatch = scope.launch {
            var opened = false
            while (talking) {
                delay(TALK_TICK_MS)
                loudest = maxOf(loudest, voice.micLevel.value ?: 0f)
                val on = recording(voice)
                if (on) opened = true
                // Refused: take the chip down now and give the recorder's reason.
                if (!opened && ended(voice) != null) endTalk(send = false)
                // It ended by itself: the time cap, a pause, or no microphone.
                if (opened && !on) endTalk(send = true)
            }
        }
    }

    private fun micAllowed(): Boolean =
        ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) ==
            PackageManager.PERMISSION_GRANTED

    private fun recording(voice: VoiceSession): Boolean =
        voice.phase.value == VoiceSession.Phase.CAPTURING || voice.queueRecording.value

    private fun ended(voice: VoiceSession): String? =
        FloatingTalk.endedWith(recording(voice), voice.notice.value, MicPress.RECORDING)

    /** Lets go: [send] as a release of the talk button, else nothing is kept. */
    private fun endTalk(send: Boolean) {
        if (!talking) return
        talking = false
        talkWatch?.cancel()
        talkWatch = null
        hideListening()
        val voice = JarvisRuntime.voice
        // Only silence, to the last sample: Android muted the microphone.
        // A recorder that refused gave its own reason; that one is said, not this.
        val why = ended(voice)
        val muted = send && why == null &&
            FloatingTalk.heardNothing(loudest, SystemClock.elapsedRealtime() - talkFrom)
        if (send && !muted && why == null) voice.release() else voice.cancel()
        if (muted) say(FloatingTalk.BLOCKED)
        why?.let { say(it) }
        talkDone = scope.launch {
            // The microphone type stays until the recorder has stopped.
            while (recording(voice)) delay(TALK_TICK_MS)
            goForeground()
            if (!send || muted || why != null) return@launch
            // What the app would show under its talk button, said here too.
            voice.awaitIdle()
            voice.notice.value?.let { say(it) }
        }
    }

    private fun say(words: String) {
        Toast.makeText(this, words, Toast.LENGTH_LONG).show()
    }

    /** The clear sign that the microphone is open. Never takes a touch. */
    private fun showListening(words: String) {
        hideListening()
        val view = text("\uD83C\uDFA4 $words", titleColor, 14f).apply {
            setPadding(dp(14), dp(8), dp(14), dp(8))
            background = pill(badColor)
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
        }
        val lp = WindowManager.LayoutParams(
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE,
            PixelFormat.TRANSLUCENT,
        ).apply {
            gravity = Gravity.TOP or Gravity.START
        }
        // Off the figure: nothing is drawn over Atlas's face (the owner's rule).
        // Out of sight until it has a size, so it never flashes in the corner.
        view.alpha = 0f
        runCatching { windowManager.addView(view, lp) }
            .onSuccess {
                listenChip = view
                view.post {
                    placeBeside(view)
                    view.alpha = 1f
                }
            }
            .onFailure { Log.w(TAG, "could not add the listening line", it) }
    }

    private fun hideListening() {
        val view = listenChip ?: return
        listenChip = null
        runCatching { windowManager.removeView(view) }
            .onFailure { Log.w(TAG, "could not remove the listening line", it) }
    }

    private fun pill(edge: Int) = GradientDrawable().apply {
        cornerRadius = dp(20).toFloat()
        setColor(panelColor)
        setStroke(dp(2), edge)
    }

    // ------------------------------------------------ Atlas Live behind it

    /**
     * Atlas Live from the menu, without opening Atlas ([FigureLiveActivity]).
     * App lock that would ask again, or a microphone not yet allowed, needs the
     * app itself: then it opens, as the Live tile does.
     */
    private fun startLive() {
        if (DeviceSecure.isLocked(this)) return say(FloatingTalk.LOCKED)
        val security = JarvisRuntime.settings.security.value
        val locked = appLockWouldLock(SystemClock.elapsedRealtime(), security)
        val intent = if (locked || !micAllowed()) {
            if (locked) say(FloatingTalk.APP_LOCK)
            Intent(this, MainActivity::class.java)
                .setAction(MainActivity.ACTION_START_LIVE)
                .putExtra(InternalLaunch.EXTRA_PROOF, InternalLaunch.token(this))
                .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP)
        } else {
            Intent(this, FigureLiveActivity::class.java)
        }
        runCatching { startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
            .onFailure { Log.w(TAG, "could not start Atlas Live", it) }
    }

    /** The face acts out Live, and one line with End Live stays beside the figure. */
    private fun drawLive() {
        val voice = JarvisRuntime.voice
        val phase = voice.phase.value
        val micOpen = LiveService.listening.value && JarvisRuntime.liveMic.value != null
        val now = FloatingTalk.live(
            speaking = phase == VoiceSession.Phase.SPEAKING,
            thinking = phase == VoiceSession.Phase.THINKING || JarvisRuntime.liveFlash.value.let {
                it.thinking && SystemClock.elapsedRealtime() < it.until
            },
            micOpen = micOpen,
        )
        faceView?.live = faceFor(now)
        val why = LiveRules.sign(
            JarvisRuntime.liveStatus.value,
            stale = JarvisRuntime.stale.value || JarvisRuntime.liveLinkDown,
            cardShown = JarvisRuntime.liveCardHolds(),
        ).detail
        val words = FloatingTalk.liveWords(now, micOpen, why)
        if (liveBar == null) addLiveBar()
        liveText?.let { if (it.text.toString() != words) it.text = words }
        liveQuiet?.visibility = if (now == FloatingTalk.Live.SPEAKING) View.VISIBLE else View.GONE
        placeLiveBar()
    }

    private fun faceFor(doing: FloatingTalk.Live): FaceState? = when (doing) {
        FloatingTalk.Live.LISTENING -> FaceState.LISTENING
        FloatingTalk.Live.THINKING -> FaceState.THINKING
        FloatingTalk.Live.SPEAKING -> FaceState.SPEAKING
        FloatingTalk.Live.WAITING -> null
    }

    private fun addLiveBar() {
        if (CardShield.onScreen.value) return
        val words = text("", titleColor, 14f).apply {
            maxWidth = dp(PANEL_WIDTH_DP) / 2
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
        }
        val quiet = button(LiveRules.STOP_TALKING, titleColor) { JarvisRuntime.voice.stopSpeaking() }
        val bar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = Gravity.CENTER_VERTICAL
            setPadding(dp(14), 0, dp(6), 0)
            background = pill(badColor)
            // On a narrow screen the words wrap, never the buttons.
            addView(words, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
            quiet.setSingleLine()
            addView(quiet)
            // Ending is never held and never asks.
            val end = button(LiveRules.END_LIVE, chrome.badInk.toArgb()) { JarvisRuntime.liveEndNow() }
            end.setSingleLine()
            addView(end)
        }
        val lp = WindowManager.LayoutParams(
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL,
            PixelFormat.TRANSLUCENT,
        ).apply { gravity = Gravity.TOP or Gravity.START }
        runCatching { windowManager.addView(bar, lp) }
            .onSuccess {
                liveBar = bar
                liveText = words
                liveQuiet = quiet
                bar.visibility = avatarView?.visibility ?: View.GONE
            }
            .onFailure { Log.w(TAG, "could not add the Live line", it) }
    }

    /** Under the figure, or above it when it is low on the screen. */
    private fun placeLiveBar() {
        placeBeside(liveBar ?: return)
    }

    private fun placeBeside(bar: View) {
        val anchor = avatarParams ?: return
        val lp = bar.layoutParams as? WindowManager.LayoutParams ?: return
        val screen = resources.displayMetrics
        val x = (anchor.x + anchor.width / 2 - bar.width / 2)
            .coerceIn(dp(8), maxOf(dp(8), screen.widthPixels - bar.width - dp(8)))
        val y = if (anchor.y < screen.heightPixels / 2) {
            anchor.y + anchor.height + dp(4)
        } else {
            anchor.y - maxOf(bar.height, dp(48)) - dp(4)
        }
        if (x == lp.x && y == lp.y) return
        lp.x = x
        lp.y = y
        runCatching { windowManager.updateViewLayout(bar, lp) }
    }

    private fun hideLive() {
        faceView?.live = null
        val view = liveBar ?: return
        liveBar = null
        liveText = null
        liveQuiet = null
        runCatching { windowManager.removeView(view) }
            .onFailure { Log.w(TAG, "could not remove the Live line", it) }
    }

    private fun showCloseTarget() {
        if (closeTarget != null || CardShield.onScreen.value) return
        val view = text("\u2715\nClose", titleColor, 14f).apply {
            gravity = Gravity.CENTER
        }
        val px = dp(CLOSE_SIZE_DP)
        val lp = WindowManager.LayoutParams(
            px,
            px,
            WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or
                WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE,
            PixelFormat.TRANSLUCENT,
        ).apply {
            gravity = Gravity.BOTTOM or Gravity.CENTER_HORIZONTAL
            y = dp(CLOSE_FROM_BOTTOM_DP) - px / 2
        }
        val added = runCatching { windowManager.addView(view, lp) }
            .onFailure { Log.w(TAG, "could not add the close circle", it) }
            .isSuccess
        if (!added) return
        closeTarget = view
        markCloseTarget(false)
    }

    private fun markCloseTarget(over: Boolean) {
        val view = closeTarget ?: return
        view.background = GradientDrawable().apply {
            shape = GradientDrawable.OVAL
            setColor(if (over) badColor else panelColor)
            setStroke(dp(1), edgeColor)
        }
        view.scaleX = if (over) 1f else 0.85f
        view.scaleY = if (over) 1f else 0.85f
    }

    /** Only while the circle is really on screen: no circle, no closing. */
    private fun overCloseTarget(x: Float, y: Float): Boolean {
        if (closeTarget == null) return false
        val screen = windowManager.maximumWindowMetrics.bounds
        return FloatingClose.over(x, y, screen.width(), screen.height(), dp(CLOSE_FROM_BOTTOM_DP), dp(CLOSE_REACH_DP))
    }

    private fun hideCloseTarget() {
        val view = closeTarget ?: return
        closeTarget = null
        runCatching { windowManager.removeView(view) }
            .onFailure { Log.w(TAG, "could not remove the close circle", it) }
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
            rows = ActivityPanel.rows(ActivityPanel.ofRun(JarvisRuntime.panelLog.value, run), running),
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
        menuUp = false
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

    /** [mic] adds the microphone type, only while the figure records. */
    private fun goForeground(mic: Boolean = false): Boolean {
        val stop = PendingIntent.getService(
            this,
            0,
            Intent(this, AvatarOverlayService::class.java).setAction(ACTION_STOP).putExtra(EXTRA_BY_HAND, true),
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
                ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE or
                    if (mic) ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE else 0,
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
        private const val EXTRA_BY_HAND = "by_hand"
        private const val HANG_TICK_MS = 500L
        private const val LOCKED_LOOK_MS = 2_000L
        private const val WALK_STEP_MS = 33L
        /** How long the picture for "Watch with me" waits for the face to be gone from the screen. */
        private const val OUT_OF_PICTURE_MS = 120L
        private const val BADGE_SIZE_DP = 16
        private const val TAP_SLOP_PX = 24
        private const val TAP_MAX_MS = 300L
        private const val TALK_TICK_MS = 100L
        private const val LIVE_TICK_MS = 300L
        private const val FULL_ALPHA = 1.0f
        private const val CLOSE_SIZE_DP = 72
        private const val CLOSE_FROM_BOTTOM_DP = 112
        private const val CLOSE_REACH_DP = 80
        private const val CLOSED_WORDS = "Floating icon turned off. Turn it on again in Atlas: Settings, or Face studio, Moving about."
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

        @Volatile private var outOfPicture = false
        private var showing: AvatarOverlayService? = null

        /**
         * Runs [take] - one picture of the screen for a question - with this
         * window off the screen, so Atlas's own face is never in its own
         * picture. Nothing to do, and no wait, when it is not showing.
         */
        suspend fun <T> withoutFace(take: suspend () -> T): T {
            val up = withContext(Dispatchers.Main) {
                val s = showing?.takeIf { it.avatarView?.visibility == View.VISIBLE }
                if (s != null) { outOfPicture = true; s.showOrHide() }
                s
            } ?: return take()
            return try {
                delay(OUT_OF_PICTURE_MS)
                take()
            } finally {
                withContext(NonCancellable + Dispatchers.Main) { outOfPicture = false; up.showOrHide() }
            }
        }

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
