package com.jarvis.client.platform

import android.content.Context
import android.content.pm.LauncherApps
import android.content.pm.ShortcutInfo
import android.os.Process

/**
 * Another app's own shortcuts (the list Android shows when its icon is held),
 * for a saved command. Android lets only the home screen app and the phone's
 * chosen assistant read and start them ([LauncherApps.hasShortcutHostPermission]),
 * so these answer nothing unless Atlas is the assistant. Starting one needs the
 * PC's approval card first, in AppControlExecutor.
 */
object OtherAppShortcuts {

    data class Item(val id: String, val label: String)

    private const val MAX = 20

    private fun launcher(context: Context): LauncherApps? =
        context.getSystemService(LauncherApps::class.java)

    fun canRead(context: Context): Boolean =
        runCatching { launcher(context)?.hasShortcutHostPermission() == true }.getOrDefault(false)

    /** The app's enabled shortcuts, or empty when Atlas may not read them. */
    fun list(context: Context, packageName: String): List<Item> = runCatching {
        if (!canRead(context)) return emptyList()
        val query = LauncherApps.ShortcutQuery()
            .setPackage(packageName)
            .setQueryFlags(
                LauncherApps.ShortcutQuery.FLAG_MATCH_DYNAMIC or
                    LauncherApps.ShortcutQuery.FLAG_MATCH_MANIFEST or
                    LauncherApps.ShortcutQuery.FLAG_MATCH_PINNED,
            )
        launcher(context)?.getShortcuts(query, Process.myUserHandle()).orEmpty()
            .filter { it.isEnabled }
            .map { Item(it.id, labelOf(it)) }
            .take(MAX)
    }.getOrDefault(emptyList())

    private fun labelOf(info: ShortcutInfo): String =
        (info.shortLabel ?: info.longLabel)?.toString()?.trim()?.takeIf { it.isNotEmpty() } ?: info.id

    fun find(context: Context, packageName: String, id: String): Item? =
        list(context, packageName).firstOrNull { it.id == id }

    /** True when Android accepted the start. */
    fun start(context: Context, packageName: String, id: String): Boolean = runCatching {
        val apps = launcher(context) ?: return false
        apps.startShortcut(packageName, id, null, null, Process.myUserHandle())
        true
    }.getOrDefault(false)
}
