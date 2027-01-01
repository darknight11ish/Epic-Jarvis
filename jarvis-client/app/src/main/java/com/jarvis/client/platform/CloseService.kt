package com.jarvis.client.platform

import com.jarvis.client.ICloseService
import com.jarvis.client.net.CloseApps
import java.util.concurrent.TimeUnit
import kotlin.system.exitProcess

/**
 * Runs in the separate process Shizuku starts, with the rights of `adb shell`.
 * It does exactly one thing: `am force-stop <package>` (the owner's choice of
 * 2026-12-31). The package is checked again here, and no argument can be
 * anything but a package name, so no other command can be built from it.
 */
class CloseService : ICloseService.Stub() {

    override fun destroy() {
        exitProcess(0)
    }

    override fun forceStop(packageName: String?): String {
        val pkg = packageName.orEmpty()
        if (!CloseApps.isPackage(pkg) || CloseApps.never(pkg) != null) return CloseApps.REFUSED
        return try {
            val process = ProcessBuilder("am", "force-stop", pkg).redirectErrorStream(true).start()
            if (!process.waitFor(10, TimeUnit.SECONDS)) {
                process.destroy()
                "Android did not answer in time."
            } else if (process.exitValue() != 0) {
                "Android refused."
            } else {
                ""
            }
        } catch (_: Exception) {
            "Android refused."
        }
    }
}
