package com.jarvis.client.platform

import android.content.Context
import android.content.Intent
import androidx.core.content.pm.ShortcutInfoCompat
import androidx.core.content.pm.ShortcutManagerCompat
import androidx.core.graphics.drawable.IconCompat
import com.jarvis.client.MainActivity
import com.jarvis.client.R

/**
 * Puts "Atlas" in the top row of Android's share sheet (the owner's pick of
 * 2026-12-26, "reach Atlas anywhere"), so sharing words to Atlas does not mean
 * hunting through the list of apps below it.
 *
 * Android only offers an app there through a published shortcut whose category
 * matches a `<share-target>` in res/xml/shortcuts.xml. Picking it is an
 * ordinary share to [MainActivity]: the words wait in the chat box, marked as
 * shared, and are sent only when the owner taps Send. Android and the phone
 * maker decide whether and where the row shows it.
 *
 * NOT hidden from the app icon's touch-and-hold menu: Android does not
 * publish a shortcut at all when it is excluded from the launcher, and then
 * there would be no share target. The five fixed shortcuts come first there,
 * so this one is normally not shown.
 */
object ShareShortcut {
    /** Also written in res/xml/shortcuts.xml; a test holds the two equal. */
    const val CATEGORY = "com.jarvis.client.category.SHARE_TO_ATLAS"
    const val ID = "share_to_atlas"

    /** Safe to call at every start: publishing the same id again only updates it. */
    fun publish(context: Context): Boolean = runCatching {
        val shortcut = ShortcutInfoCompat.Builder(context, ID)
            .setShortLabel(context.getString(R.string.app_name))
            .setLongLived(true)
            .setCategories(setOf(CATEGORY))
            .setIcon(IconCompat.createWithResource(context, R.mipmap.ic_launcher_round))
            .setIntent(Intent(context, MainActivity::class.java).setAction(Intent.ACTION_MAIN))
            .build()
        ShortcutManagerCompat.pushDynamicShortcut(context, shortcut)
    }.getOrDefault(false)
}
