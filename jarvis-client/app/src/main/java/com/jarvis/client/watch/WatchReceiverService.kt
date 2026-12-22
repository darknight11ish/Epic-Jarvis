// APPLE-WATCH-BRIDGE (docs/APPLE-WATCH-BRIDGE.md). Delete this folder to remove it.
package com.jarvis.client.watch

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.IBinder
import android.util.Log
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import com.jarvis.client.MainActivity
import com.jarvis.client.R
import com.jarvis.client.service.NotificationIds
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.runBlocking
import java.net.InetSocketAddress
import java.net.ServerSocket
import java.net.Socket
import java.time.Instant
import java.time.ZoneId
import java.util.concurrent.SynchronousQueue
import java.util.concurrent.ThreadPoolExecutor
import java.util.concurrent.TimeUnit

/**
 * Holds port 8484 open for the iPhone's uploads while the owner's switch is on,
 * with a plain notification saying so. Switch off: this service is not running
 * and no port is open. It never talks to the PC or to any model.
 */
class WatchReceiverService : Service() {

    private var server: ServerSocket? = null
    private val workers = ThreadPoolExecutor(0, 4, 30, TimeUnit.SECONDS, SynchronousQueue())
    private val limit = WrongPasswordLimit(System::currentTimeMillis)

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val store = WatchStore(this)
        if (!goForeground() || !store.enabled) {
            stopSelf()
            return START_NOT_STICKY
        }
        if (server == null) listen(store)
        return START_STICKY
    }

    private fun listen(store: WatchStore) {
        val socket = runCatching {
            ServerSocket().apply {
                reuseAddress = true
                bind(InetSocketAddress(Receiver.PORT))
            }
        }.getOrElse {
            _problem.value = "Port ${Receiver.PORT} could not be opened. Another app may be using it."
            stopSelf()
            return
        }
        server = socket
        _problem.value = null
        _running.value = true
        val receiver = Receiver(store::password, limit, { body -> save(store, body) })
        Thread({
            while (!socket.isClosed) {
                val client = runCatching { socket.accept() }.getOrNull() ?: continue
                runCatching { workers.execute { handle(receiver, client) } }
                    .onFailure { runCatching { client.close() } }
            }
        }, "apple-watch-receiver").start()
    }

    private fun handle(receiver: Receiver, client: Socket) {
        runCatching {
            client.use {
                it.soTimeout = 15_000
                receiver.serve(it.inetAddress, it.getInputStream().buffered(), it.getOutputStream())
                // Let the reply arrive even when the upload was refused unread.
                it.shutdownOutput()
                val drain = ByteArray(8_192)
                var left = Receiver.MAX_BODY_BYTES
                while (left > 0) {
                    val n = it.getInputStream().read(drain)
                    if (n < 0) break
                    left -= n
                }
            }
        }
    }

    /** One upload: read it, write it to Health Connect, remember it for the screen. */
    private fun save(store: WatchStore, body: String): Saved {
        val now = Instant.now()
        val export = HealthExport.read(body, now) ?: return Saved.NotAnExport
        if (!store.enabled) return Saved.Failed("Switched off")
        val writer = HealthWriter(this)
        return runCatching {
            runBlocking {
                if (writer.granted().isEmpty()) error("no permission")
                writer.write(export.readings, now)
            }
        }.fold(
            onSuccess = { count ->
                val left = export.skipped.entries.joinToString("; ") { "${it.value} ${it.key}" }
                val line = "Saved $count readings." + if (left.isEmpty()) "" else " Left out: $left."
                store.updateHistory { it.add(export.readings, now, ZoneId.systemDefault(), line) }
                _problem.value = null
                Saved.Ok(count)
            },
            onFailure = {
                // The exception's class only: no health values go in the log.
                Log.w(TAG, "could not save an upload: ${it.javaClass.simpleName}")
                val why = "Health Connect did not accept the readings. Check Atlas is allowed to write there."
                _problem.value = why
                Saved.Failed(why)
            },
        )
    }

    private fun goForeground(): Boolean {
        ContextCompat.getSystemService(this, NotificationManager::class.java)?.createNotificationChannel(
            NotificationChannel(CHANNEL_ID, "Apple Watch readings", NotificationManager.IMPORTANCE_LOW)
                .apply { setShowBadge(false) },
        )
        val open = PendingIntent.getActivity(
            this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE,
        )
        val notification = NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle("Waiting for Apple Watch readings")
            .setContentText("Turn off in Atlas: Settings, Devices, Apple Watch.")
            .setOngoing(true)
            .setLocalOnly(true)
            .setContentIntent(open)
            .build()
        return try {
            ServiceCompat.startForeground(
                this, NotificationIds.APPLE_WATCH, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE,
            )
            true
        } catch (e: Exception) {
            Log.w(TAG, "startForeground refused: ${e.javaClass.simpleName}")
            false
        }
    }

    override fun onDestroy() {
        runCatching { server?.close() }
        server = null
        workers.shutdownNow()
        _running.value = false
        super.onDestroy()
    }

    companion object {
        private const val TAG = "AtlasAppleWatch"
        private const val CHANNEL_ID = "apple_watch_bridge"

        private val _running = MutableStateFlow(false)
        val running = _running.asStateFlow()

        private val _problem = MutableStateFlow<String?>(null)
        val problem = _problem.asStateFlow()

        /** Starts the receiver if, and only if, the owner's switch is on. */
        fun startIfOn(context: Context) {
            if (!WatchStore(context).enabled) return
            runCatching {
                ContextCompat.startForegroundService(context, Intent(context, WatchReceiverService::class.java))
            }.onFailure { _problem.value = "Android would not start the receiver. Open this screen to try again." }
        }

        fun stop(context: Context) {
            context.stopService(Intent(context, WatchReceiverService::class.java))
        }
    }
}

/** After a restart or an update, the receiver comes back only if the switch was left on. */
class WatchBootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action == Intent.ACTION_BOOT_COMPLETED || intent.action == Intent.ACTION_MY_PACKAGE_REPLACED) {
            WatchReceiverService.startIfOn(context)
        }
    }
}
