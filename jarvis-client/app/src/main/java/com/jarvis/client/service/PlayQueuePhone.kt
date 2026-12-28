package com.jarvis.client.service

import android.app.NotificationManager
import android.app.PendingIntent
import android.app.SearchManager
import android.app.Service
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.media.MediaMetadata
import android.media.session.MediaController
import android.media.session.MediaSessionManager
import android.media.session.PlaybackState
import android.net.Uri
import android.os.Bundle
import android.os.IBinder
import android.os.PowerManager
import android.os.SystemClock
import android.provider.MediaStore
import android.provider.Settings
import androidx.core.app.NotificationChannelCompat
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import com.jarvis.client.R
import com.jarvis.client.data.PlayQueue
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch

/**
 * The play queue running on THIS PHONE (data/PlayQueue.kt holds the rules).
 *
 * Generic, for any app (the owner, 2026-12-27): a thing is started with
 * Android's ordinary "play this" request, or by opening its link, and Android's
 * ordinary media controls say when it has ended. Nothing taps the screen.
 *
 * THE PERMISSION. The owner's own typed or spoken sentence is the yes for that
 * one named job: it is listed on the home screen, "Stop" ends it at once, it
 * ends by itself after six hours, and it lives in memory only, so it dies with
 * the app. No model and no outside text can start one.
 *
 * It needs Android's "Notification access", because that is how Android lets an
 * app see the media controls. It does not switch on Atlas's own reading of
 * notifications, which stays as the owner left it. Titles of what is playing
 * are compared to tell when a thing ends, and never saved, sent or logged.
 */
object PlayQueuePhone {

    data class Line(val number: Int, val words: String, val done: Boolean, val now: Boolean)

    /** What the home screen shows. Null when no queue runs. */
    data class View(val lines: List<Line>, val note: String)

    private val _view = MutableStateFlow<View?>(null)
    val view: StateFlow<View?> = _view

    private var queue: PlayQueue.Queue? = null
    private var apps: Map<String, String> = emptyMap()

    /** What opens the current thing by hand, for the "tap to start" notice. */
    private var tapIntent: Intent? = null
    private var tapShown = false

    private val queueWords = Regex("\\b(then|after that|afterwards|followed by|queue)\\b", RegexOption.IGNORE_CASE)

    private val knownPackages = mapOf(
        "youtube" to "com.google.android.youtube",
        "youtube music" to "com.google.android.apps.youtube.music",
        "tidal" to "com.aspiro.tidal",
        "spotify" to "com.spotify.music",
    )

    private val searchPages = mapOf(
        "youtube" to "https://www.youtube.com/results?search_query=",
        "youtube music" to "https://music.youtube.com/search?q=",
        "tidal" to "https://listen.tidal.com/search?q=",
        "spotify" to "https://open.spotify.com/search/",
    )

    const val NONE = "No play queue is running on this phone."

    const val NEEDS_ACCESS =
        "I didn't start it. To know when a song ends, Atlas needs Android's notification access. " +
            "I opened that screen: turn it on for Atlas, then ask again. Atlas's own reading of " +
            "notifications stays as you left it."

    private fun running(): PlayQueue.Queue? = queue?.takeIf { it.active }

    private fun now(): Double = SystemClock.elapsedRealtime() / 1000.0

    /**
     * The owner's own typed or spoken words: the line to show when they are
     * about this phone's play queue, or null for anything else. [linkUp]: the
     * PC can be reached, so a queue sentence this phone has no queue for is
     * the PC's to answer.
     */
    @Synchronized
    fun handle(context: Context, text: String?, linkUp: Boolean): String? {
        val words = text?.trim().orEmpty()
        val active = running()
        if (words.isEmpty() || (active == null && !queueWords.containsMatchIn(words))) return null
        if (PlayQueue.target(words).first == "pc") return null
        val app = context.applicationContext
        val names = { (PlayQueue.KNOWN_APPS + mediaApps(app).keys).distinct() }
        val control = PlayQueue.control(words, active != null) // needs no app list unless adding
            ?: PlayQueue.control(words, active != null, names())
        if (control != null) {
            if (active == null) {
                return when {
                    control is PlayQueue.Control.Add -> start(app, control.items)
                    linkUp -> null
                    else -> NONE
                }
            }
            return act(app, active, control)
        }
        val parsed = PlayQueue.parse(words, names()) ?: return null
        parsed.problem?.let { return PlayQueue.problemWords(it, parsed.items) }
        return start(app, parsed.items)
    }

    private fun act(context: Context, active: PlayQueue.Queue, control: PlayQueue.Control): String {
        return when (control) {
            PlayQueue.Control.Skip -> {
                skip(context)
                if (running() == null) "Skipped. That was the last one." else "Skipped."
            }
            PlayQueue.Control.Stop -> {
                stop(context)
                "Stopped the play queue."
            }
            PlayQueue.Control.Listing -> listing(active)
            is PlayQueue.Control.Remove ->
                if (remove(context, control.number)) "Removed number ${control.number}."
                else "There is no number ${control.number} in the queue."
            is PlayQueue.Control.Add -> {
                missing(context, control.items)?.let { return it }
                if (active.add(control.items)) {
                    publish()
                    "Added to the queue."
                } else {
                    "A play queue holds ${PlayQueue.MAX_ITEMS} things at most."
                }
            }
        }
    }

    private fun listing(q: PlayQueue.Queue): String = "Play queue on this phone:\n" +
        q.items.mapIndexed { i, item ->
            val mark = if (i < q.index) "done" else if (i == q.index) "now" else "next"
            "${i + 1}. ${item.words()} ($mark)"
        }.joinToString("\n")

    /** The first app a queue names that this phone does not have, in words. */
    private fun missing(context: Context, items: List<PlayQueue.Item>): String? {
        apps = mediaApps(context)
        items.forEachIndexed { i, item ->
            if (item.play && item.link.isEmpty() && item.app.isNotEmpty() && apps[item.app] == null) {
                return "${PlayQueue.appName(item.app)} isn't on this phone, so I didn't queue it (number ${i + 1})."
            }
        }
        return null
    }

    private fun start(context: Context, items: List<PlayQueue.Item>): String {
        missing(context, items)?.let { return it }
        val listener = ComponentName(context, PhoneNotificationListenerService::class.java)
        val manager = context.getSystemService(NotificationManager::class.java)
        if (manager?.isNotificationListenerAccessGranted(listener) != true) {
            open(context, Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS))
            return NEEDS_ACCESS
        }
        running()?.let { perform(context, it.stop()) }
        val q = PlayQueue.Queue(items, now())
        queue = q
        tapShown = false
        val started = runCatching {
            ContextCompat.startForegroundService(context, Intent(context, PlayQueueService::class.java))
        }.isSuccess
        if (!started) {
            queue = null
            publish()
            return "Android didn't let Atlas start the queue from the background. Open Atlas and ask again."
        }
        val before = players(context)
        // Whatever is already playing is paused, so there are not two sounds at
        // once and its next track is not mistaken for the first thing.
        perform(context, before.filter { it.playing }.map { PlayQueue.Act.Pause(it.app) })
        perform(context, q.begin(now(), before))
        publish()
        val said = StringBuilder("Started a play queue of ${items.size} things on this phone.")
        if (items.any { it.play && it.link.isEmpty() }) {
            said.append(" If one doesn't start by itself, tap it and I carry on when it ends.")
        }
        if (items.any { it.app == "youtube" }) {
            said.append(" YouTube only keeps playing behind other apps or with the screen off with Premium.")
        }
        if (!Settings.canDrawOverlays(context)) {
            said.append(" To start the next one by itself, Atlas needs \"Display over other apps\".")
        }
        return said.toString()
    }

    @Synchronized
    fun skip(context: Context) {
        val q = running() ?: return
        perform(context, q.advance(now(), players(context)))
        publish()
    }

    @Synchronized
    fun stop(context: Context) {
        val q = running() ?: return
        perform(context, q.stop())
        publish()
    }

    @Synchronized
    fun remove(context: Context, number: Int): Boolean {
        val q = running() ?: return false
        val acts = q.remove(number, now(), players(context)) ?: return false
        perform(context, acts)
        publish()
        return true
    }

    @Synchronized
    fun moveUp(number: Int) {
        running()?.moveUp(number)
        publish()
    }

    /** One step of the clock. False when there is nothing left to watch. */
    @Synchronized
    internal fun tick(context: Context): Boolean {
        val q = running() ?: return false
        perform(context, q.tick(now(), players(context)))
        publish()
        if (q.phase == PlayQueue.Phase.WAITING_YOU) {
            if (!tapShown) {
                tapShown = true
                showTap(context, q)
            }
        } else if (tapShown) {
            tapShown = false
            NotificationManagerCompat.from(context).cancel(NotificationIds.PLAY_QUEUE_TAP)
        }
        return q.active
    }

    @Synchronized
    internal fun ended(context: Context) {
        NotificationManagerCompat.from(context).cancel(NotificationIds.PLAY_QUEUE_TAP)
        tapShown = false
        publish()
    }

    private fun publish() {
        val q = running()
        _view.value = q?.let {
            View(
                lines = q.items.mapIndexed { i, item -> Line(i + 1, item.words(), i < q.index, i == q.index) },
                note = if (q.phase == PlayQueue.Phase.WAITING_YOU) {
                    "Waiting for number ${q.index + 1} to start. Tap it, or skip."
                } else {
                    ""
                },
            )
        }
    }

    /** The one line the running notification shows. */
    @Synchronized
    internal fun headline(): String {
        val q = running() ?: return "Play queue"
        val item = q.current() ?: return "Play queue"
        return "${q.index + 1} of ${q.items.size}: ${item.words()}"
    }

    // ------------------------------------------------------- the real phone ----

    /** Apps that say they can play things, by the name the owner would say. */
    private fun mediaApps(context: Context): Map<String, String> {
        val pm = context.packageManager
        val found = mutableMapOf<String, String>()
        val packages = buildList {
            pm.queryIntentActivities(Intent(MediaStore.INTENT_ACTION_MEDIA_PLAY_FROM_SEARCH), 0)
                .forEach { add(it.activityInfo.packageName) }
            pm.queryIntentServices(Intent("android.media.browse.MediaBrowserService"), 0)
                .forEach { add(it.serviceInfo.packageName) }
        }
        for (pkg in packages.distinct()) {
            if (pkg == context.packageName) continue
            val label = runCatching { pm.getApplicationLabel(pm.getApplicationInfo(pkg, 0)).toString() }
                .getOrNull()?.trim()?.lowercase()
            if (!label.isNullOrEmpty()) found[label] = pkg
        }
        for ((name, pkg) in knownPackages) {
            if (pm.getLaunchIntentForPackage(pkg) != null) found[name] = pkg
        }
        return found
    }

    private fun controllers(context: Context): List<MediaController> {
        val sessions = context.getSystemService(MediaSessionManager::class.java) ?: return emptyList()
        val listener = ComponentName(context, PhoneNotificationListenerService::class.java)
        // Throws when notification access was taken away mid-queue.
        return runCatching { sessions.getActiveSessions(listener) }.getOrDefault(emptyList())
    }

    private fun players(context: Context): List<PlayQueue.Player> = controllers(context).map { c ->
        val meta = c.metadata
        val state = c.playbackState
        val playing = state?.state == PlaybackState.STATE_PLAYING
        var position = (state?.position ?: 0L).coerceAtLeast(0L)
        if (playing && state != null && state.lastPositionUpdateTime > 0) {
            position += ((SystemClock.elapsedRealtime() - state.lastPositionUpdateTime) * state.playbackSpeed).toLong()
        }
        PlayQueue.Player(
            app = c.packageName,
            title = meta?.getString(MediaMetadata.METADATA_KEY_TITLE)
                ?: meta?.getString(MediaMetadata.METADATA_KEY_DISPLAY_TITLE).orEmpty(),
            playing = playing,
            positionS = position / 1000.0,
            durationS = (meta?.getLong(MediaMetadata.METADATA_KEY_DURATION) ?: 0L).coerceAtLeast(0L) / 1000.0,
        )
    }

    private fun perform(context: Context, acts: List<PlayQueue.Act>) {
        for (act in acts) {
            when (act) {
                is PlayQueue.Act.Pause ->
                    controllers(context).firstOrNull { it.packageName == act.app }?.transportControls?.pause()
                is PlayQueue.Act.Open -> startItem(context, act.item)
            }
        }
    }

    private fun startItem(context: Context, item: PlayQueue.Item) {
        val pm = context.packageManager
        fun resolves(intent: Intent) = intent.resolveActivity(pm) != null

        // A song with no app named: a music app this phone has, else Android's own choice.
        val app = item.app.ifEmpty { listOf("youtube music", "tidal", "spotify").firstOrNull { apps[it] != null }.orEmpty() }
        val pkg = apps[app].orEmpty()
        var target = ""
        val intent: Intent
        if (item.link.isNotEmpty()) {
            val view = Intent(Intent.ACTION_VIEW, Uri.parse(item.link))
            val pinned = Intent(view).setPackage(pkg.ifEmpty { null })
            intent = if (pkg.isNotEmpty() && resolves(pinned)) pinned.also { target = pkg } else view
        } else {
            val search = Intent(MediaStore.INTENT_ACTION_MEDIA_PLAY_FROM_SEARCH)
                .setPackage(pkg.ifEmpty { null })
                .putExtra(MediaStore.EXTRA_MEDIA_FOCUS, "vnd.android.cursor.item/*")
                .putExtra(SearchManager.QUERY, item.query)
            val page = searchPages[app]?.let { Intent(Intent.ACTION_VIEW, Uri.parse(it + Uri.encode(item.query))) }
                ?.setPackage(pkg.ifEmpty { null })
            intent = when {
                resolves(search) -> search
                page != null && resolves(page) -> page
                else -> pm.getLaunchIntentForPackage(pkg) ?: search
            }
            target = pkg
        }
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        queue?.expect = target
        tapIntent = intent
        // An app that is already there and takes spoken searches can be asked
        // without opening its screen, which also works with the phone locked.
        val session = controllers(context).firstOrNull { it.packageName == target }
        val takesSearch = (session?.playbackState?.actions ?: 0L) and PlaybackState.ACTION_PLAY_FROM_SEARCH != 0L
        if (item.link.isEmpty() && session != null && takesSearch) {
            session.transportControls.playFromSearch(item.query, Bundle.EMPTY)
        } else {
            open(context, intent)
        }
    }

    private fun open(context: Context, intent: Intent) {
        runCatching { context.startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
    }

    private fun showTap(context: Context, q: PlayQueue.Queue) {
        val intent = tapIntent ?: return
        val manager = NotificationManagerCompat.from(context)
        manager.createNotificationChannel(
            NotificationChannelCompat.Builder(TAP_CHANNEL, NotificationManagerCompat.IMPORTANCE_DEFAULT)
                .setName("Play queue: waiting for you")
                .build(),
        )
        val notification = NotificationCompat.Builder(context, TAP_CHANNEL)
            .setSmallIcon(R.drawable.ic_notification)
            // What is queued is the owner's own business: never mirrored to a watch.
            .setLocalOnly(true)
            .setContentTitle("Tap to play number ${q.index + 1}")
            .setContentText(q.current()?.words().orEmpty())
            .setContentIntent(
                PendingIntent.getActivity(
                    context,
                    0,
                    intent,
                    PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
                ),
            )
            .setAutoCancel(true)
            .build()
        try {
            manager.notify(NotificationIds.PLAY_QUEUE_TAP, notification)
        } catch (e: SecurityException) {
            // Notifications are off for Atlas; the home screen still says it is waiting.
        }
    }

    private const val TAP_CHANNEL = "play_queue_tap"
}

/**
 * Keeps the phone watching while a play queue runs, with Skip and Stop on its
 * notification. It ends itself when the queue does.
 */
class PlayQueueService : Service() {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)
    private var loop: Job? = null
    private var wakeLock: PowerManager.WakeLock? = null
    private var lastStart = 0

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_SKIP -> PlayQueuePhone.skip(this)
            ACTION_STOP -> PlayQueuePhone.stop(this)
        }
        ServiceCompat.startForeground(
            this,
            NotificationIds.PLAY_QUEUE,
            notification(),
            ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE,
        )
        lastStart = startId
        if (loop?.isActive != true) {
            if (wakeLock == null) {
                // A timed pause in the queue must end with the screen off.
                wakeLock = getSystemService(PowerManager::class.java)
                    ?.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "atlas:playqueue")
                    ?.apply { acquire(PlayQueue.MAX_AGE_S * 1000L) }
            }
            loop = scope.launch {
                var shown = ""
                while (isActive) {
                    delay(1000)
                    if (!PlayQueuePhone.tick(this@PlayQueueService)) break
                    val line = PlayQueuePhone.headline()
                    if (line != shown) {
                        shown = line
                        try {
                            NotificationManagerCompat.from(this@PlayQueueService)
                                .notify(NotificationIds.PLAY_QUEUE, notification())
                        } catch (e: SecurityException) {
                            // Notifications are off for Atlas.
                        }
                    }
                }
                PlayQueuePhone.ended(this@PlayQueueService)
                // By number, so a queue started just now keeps the service.
                stopSelf(lastStart)
            }
        }
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        scope.cancel()
        wakeLock?.let { if (it.isHeld) it.release() }
        wakeLock = null
        super.onDestroy()
    }

    private fun notification(): android.app.Notification {
        NotificationManagerCompat.from(this).createNotificationChannel(
            NotificationChannelCompat.Builder(CHANNEL, NotificationManagerCompat.IMPORTANCE_LOW)
                .setName("Play queue")
                .build(),
        )
        fun press(action: String, code: Int) = PendingIntent.getService(
            this,
            code,
            Intent(this, PlayQueueService::class.java).setAction(action),
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        return NotificationCompat.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_notification)
            .setLocalOnly(true)
            .setContentTitle("Play queue")
            .setContentText(PlayQueuePhone.headline())
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .addAction(0, "Skip", press(ACTION_SKIP, 1))
            .addAction(0, "Stop", press(ACTION_STOP, 2))
            .build()
    }

    private companion object {
        const val CHANNEL = "play_queue"
        const val ACTION_SKIP = "com.jarvis.client.playqueue.SKIP"
        const val ACTION_STOP = "com.jarvis.client.playqueue.STOP"
    }
}
