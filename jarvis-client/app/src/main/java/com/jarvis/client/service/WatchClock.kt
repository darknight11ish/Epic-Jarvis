package com.jarvis.client.service

import android.content.ComponentName
import android.content.Context
import android.media.MediaMetadata
import android.media.session.MediaSessionManager
import android.media.session.PlaybackState
import android.os.SystemClock
import androidx.core.app.NotificationManagerCompat
import com.jarvis.client.net.WatchAlong

/**
 * Where the video on THIS phone is ("Watch a video together", [WatchAlong]).
 *
 * Android lets an app read other apps' media controls only with "Notification
 * access", the access "reading phone notifications" already uses. This reads no
 * notification: only each player's time, whether it plays, its speed and its
 * length - never its title or artwork. It is called only while the PC follows a
 * video on this phone (JarvisRuntime), and what it finds is held for one second.
 */
object WatchClock {
    fun allowed(context: Context): Boolean =
        runCatching { context.packageName in NotificationManagerCompat.getEnabledListenerPackages(context) }
            .getOrDefault(false)

    fun read(context: Context): WatchAlong.Player? {
        if (!allowed(context)) return null
        val controllers = runCatching {
            context.getSystemService(MediaSessionManager::class.java)
                ?.getActiveSessions(ComponentName(context, PhoneNotificationListenerService::class.java))
        }.getOrNull().orEmpty()
        return WatchAlong.pick(
            controllers.mapNotNull { c ->
                val s = c.playbackState ?: return@mapNotNull null
                if (s.position < 0) return@mapNotNull null
                val playing = s.state == PlaybackState.STATE_PLAYING
                val rate = s.playbackSpeed.toDouble().takeIf { it > 0 } ?: 1.0
                val ago = SystemClock.elapsedRealtime() - s.lastPositionUpdateTime
                WatchAlong.Player(
                    app = c.packageName.orEmpty(),
                    positionS = WatchAlong.positionNow(s.position, ago, playing, rate),
                    playing = playing,
                    rate = rate,
                    durationS = (c.metadata?.getLong(MediaMetadata.METADATA_KEY_DURATION) ?: 0L)
                        .coerceAtLeast(0L) / 1000.0,
                )
            },
        )
    }
}
