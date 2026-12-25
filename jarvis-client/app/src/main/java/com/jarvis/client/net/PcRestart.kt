package com.jarvis.client.net

/**
 * Whether the PC's program restarted between two connections, told from the
 * "start number" (`boot`) in its hello. An older PC sends none, and the first
 * hello has nothing to compare with: neither counts as a restart.
 */
object PcRestart {
    fun restarted(last: String?, now: String?): Boolean =
        !last.isNullOrEmpty() && !now.isNullOrEmpty() && last != now
}
