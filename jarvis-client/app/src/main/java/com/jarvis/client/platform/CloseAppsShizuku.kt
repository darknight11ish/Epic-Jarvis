package com.jarvis.client.platform

import android.content.ComponentName
import android.content.Context
import android.content.ServiceConnection
import android.content.pm.PackageManager
import android.os.IBinder
import com.jarvis.client.BuildConfig
import com.jarvis.client.ICloseService
import com.jarvis.client.net.CloseApps
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withTimeoutOrNull
import rikka.shizuku.Shizuku

/**
 * Talking to Shizuku, the separate free app the owner installs and starts. It
 * lends Atlas the rights of `adb shell` for one thing: [CloseService]'s
 * force-stop. Shizuku stops when the phone restarts, so every use asks first
 * whether it is there ([state]).
 */
object CloseAppsShizuku {

    private const val REQUEST = 4107

    /** One helper at a time: ending it must not cut off another close. */
    private val one = Mutex()

    fun state(context: Context): CloseApps.Shizuku = try {
        when {
            !Shizuku.pingBinder() ->
                if (installed(context)) CloseApps.Shizuku.NOT_RUNNING else CloseApps.Shizuku.NOT_INSTALLED
            Shizuku.isPreV11() -> CloseApps.Shizuku.TOO_OLD
            Shizuku.checkSelfPermission() != PackageManager.PERMISSION_GRANTED -> CloseApps.Shizuku.NOT_ALLOWED
            else -> CloseApps.Shizuku.READY
        }
    } catch (_: Exception) {
        CloseApps.Shizuku.NOT_RUNNING
    }

    /** Shows Shizuku's own "allow Atlas?" window. */
    fun askPermission() {
        runCatching { Shizuku.requestPermission(REQUEST) }
    }

    private fun installed(context: Context): Boolean =
        runCatching { context.packageManager.getPackageInfo(CloseApps.SHIZUKU_PACKAGE, 0) }.isSuccess

    /**
     * Force-stops each package and answers "" (closed) or a plain reason for
     * each, in order. The helper process is started for this call only and
     * ended after it.
     */
    suspend fun forceStop(context: Context, packages: List<String>): List<String> =
        one.withLock { stopAll(context, packages) }

    private suspend fun stopAll(context: Context, packages: List<String>): List<String> {
        val why = state(context).words
        if (why != null) return packages.map { why }
        val ready = CompletableDeferred<ICloseService?>()
        val connection = object : ServiceConnection {
            override fun onServiceConnected(name: ComponentName?, binder: IBinder?) {
                ready.complete(binder?.let { ICloseService.Stub.asInterface(it) })
            }

            override fun onServiceDisconnected(name: ComponentName?) {
                ready.complete(null)
            }
        }
        val args = Shizuku.UserServiceArgs(
            ComponentName(context.packageName, CloseService::class.java.name),
        ).daemon(false).processNameSuffix("close").tag("close-apps").version(BuildConfig.VERSION_CODE)
        return try {
            Shizuku.bindUserService(args, connection)
            val service = withTimeoutOrNull(15_000) { ready.await() }
            packages.map { pkg ->
                if (service == null) {
                    CloseApps.NO_HELPER
                } else {
                    runCatching { service.forceStop(pkg) }.getOrDefault(CloseApps.NO_HELPER)
                }
            }
        } catch (_: Exception) {
            packages.map { CloseApps.NO_HELPER }
        } finally {
            runCatching { Shizuku.unbindUserService(args, connection, true) }
        }
    }
}
