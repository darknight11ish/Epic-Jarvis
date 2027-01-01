package com.jarvis.client.service

import android.app.ActivityManager
import android.app.KeyguardManager
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.provider.Settings
import android.provider.Telephony
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.content.ContextCompat
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.R
import com.jarvis.client.net.DefaultAppsRoute
import com.jarvis.client.net.WatchAlong

/**
 * This phone's default apps (see [DefaultAppsRoute]). Two ways, one setting:
 * ask Android each time (the default), or keep a list the owner allowed. The
 * list stays in this app's private storage and is sent nowhere. Opening is
 * only ever a hand-over: Atlas reads nothing from the app and taps nothing in
 * it. The PC's [phone_apps] list is about Atlas controlling apps over adb and
 * is not involved.
 */
object PhoneDefaultApps {
    private const val PREFS = "default_apps"
    private const val KEEP = "keep"
    private const val CHANNEL_ID = "jarvis_open_app"

    private val SELECTORS = mapOf(
        "maps" to Intent.CATEGORY_APP_MAPS,
        "browser" to Intent.CATEGORY_APP_BROWSER,
        "email" to Intent.CATEGORY_APP_EMAIL,
        "music" to Intent.CATEGORY_APP_MUSIC,
        "texting" to Intent.CATEGORY_APP_MESSAGING,
        "calendar" to Intent.CATEGORY_APP_CALENDAR,
    )

    /** A default app: its package and the name Android shows for it. */
    data class App(val pkg: String, val name: String)

    private fun prefs(context: Context) = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun keeping(context: Context): Boolean = prefs(context).getBoolean(KEEP, false)

    /** Android's answer right now, or null when it has no single default. */
    fun systemDefault(context: Context, category: String): App? {
        val pm = context.packageManager
        // The link Android's own default is chosen for, where there is one: an
        // app rarely lists the "app category" forms as a default handler.
        val intent = when (category) {
            "maps" -> Intent(Intent.ACTION_VIEW, Uri.parse(DefaultAppsRoute.geoUri("x")))
            "browser" -> Intent(Intent.ACTION_VIEW, Uri.parse("https://"))
            "email" -> Intent(Intent.ACTION_SENDTO, Uri.parse("mailto:"))
            "calendar" -> Intent(Intent.ACTION_VIEW, Uri.parse("content://com.android.calendar/time/"))
            else -> Intent.makeMainSelectorActivity(Intent.ACTION_MAIN, SELECTORS[category] ?: return null)
        }
        if (category == "texting") {
            val pkg = Telephony.Sms.getDefaultSmsPackage(context) ?: return null
            val label = runCatching { pm.getApplicationInfo(pkg, 0).loadLabel(pm).toString() }.getOrNull()
            return label?.let { App(pkg, it) }
        }
        // Music has no default link, so any single handler of the category counts.
        val flags = if (category == "music") 0 else PackageManager.MATCH_DEFAULT_ONLY
        val info = pm.resolveActivity(intent, flags)?.activityInfo ?: return null
        // "android" is the chooser: nothing has been picked as the default.
        if (info.packageName == "android") return null
        return App(info.packageName, info.applicationInfo.loadLabel(pm).toString())
    }

    private fun kept(context: Context, category: String): App? {
        val stored = prefs(context).getString(category, null) ?: return null
        val pkg = stored.substringBefore('\n')
        if (context.packageManager.getLaunchIntentForPackage(pkg) == null) return null
        return App(pkg, stored.substringAfter('\n'))
    }

    fun current(context: Context, category: String): App? =
        (if (keeping(context)) kept(context, category) else null) ?: systemDefault(context, category)

    /** Looks every category up and saves it. Only after the owner's yes. */
    fun scan(context: Context) {
        val edit = prefs(context).edit().clear().putBoolean(KEEP, true)
        for (category in DefaultAppsRoute.CATEGORIES.keys) {
            systemDefault(context, category)?.let { edit.putString(category, "${it.pkg}\n${it.name}") }
        }
        edit.apply()
    }

    /** Deletes the list and goes back to asking Android each time. */
    fun forget(context: Context) {
        prefs(context).edit().clear().apply()
    }

    fun lines(context: Context): List<String> = DefaultAppsRoute.CATEGORIES.map { (id, title) ->
        val name = if (keeping(context)) kept(context, id)?.name else systemDefault(context, id)?.name
        "$title: ${name ?: "Android names none"}"
    }

    /** An installed app the owner named, by the name on its icon. */
    private fun named(context: Context, name: String): App? {
        val pm = context.packageManager
        val launcher = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
        val apps = pm.queryIntentActivities(launcher, 0).map {
            App(it.activityInfo.packageName, it.loadLabel(pm).toString())
        }
        return apps.firstOrNull { it.name.equals(name, ignoreCase = true) }
            ?: apps.filter { it.name.contains(name, ignoreCase = true) }.singleOrNull()
    }

    /** Does what the answer asked. Returns a sentence to show, or null. */
    fun run(context: Context, request: DefaultAppsRoute.Request): String? = when (request.action) {
        "directions" -> directions(context, request)
        "open" -> open(context, request)
        "show" -> lines(context).joinToString("; ")
        "refresh" -> if (keeping(context)) {
            scan(context)
            lines(context).joinToString("; ")
        } else {
            "This phone keeps no list, so there is nothing to refresh. Settings, Default apps."
        }
        "delete", "ask" -> {
            forget(context)
            "This phone keeps no list now, and asks Android each time."
        }
        else -> null
    }

    private fun directions(context: Context, request: DefaultAppsRoute.Request): String? {
        val wanted = request.app.takeIf { it.isNotEmpty() }?.let { named(context, it) }
        val app = wanted ?: current(context, "maps")
        val missing = if (request.app.isNotEmpty() && wanted == null) {
            "${request.app} is not on this phone, so I used your usual maps app. "
        } else {
            ""
        }
        val plan = DefaultAppsRoute.plan(app?.pkg.orEmpty(), app?.name.orEmpty(), request.stops, request.mode)
        val view = Intent(Intent.ACTION_VIEW, Uri.parse(plan.address))
        val pinned = Intent(view).setPackage(app?.pkg)
        val intent = if (app != null && pinned.resolveActivity(context.packageManager) != null) pinned else view
        val said = launch(context, intent) ?: (missing + plan.note)
        return said.trim().ifEmpty { null }
    }

    private fun open(context: Context, request: DefaultAppsRoute.Request): String? {
        val title = DefaultAppsRoute.CATEGORIES.getValue(request.category).lowercase()
        val app = request.app.takeIf { it.isNotEmpty() }?.let { named(context, it) }
            ?: current(context, request.category)
        val intent = app?.let { context.packageManager.getLaunchIntentForPackage(it.pkg) }
            ?: Intent.makeMainSelectorActivity(Intent.ACTION_MAIN, SELECTORS.getValue(request.category))
        return launch(context, intent)
            ?: if (request.app.isNotEmpty() && app?.name?.contains(request.app, ignoreCase = true) != true) {
                "${request.app} is not on this phone, so I opened your usual $title app."
            } else {
                null
            }
    }

    /**
     * Starts [intent], or puts up a notification to tap when Android will not
     * let an app in the background start another. Null when it opened.
     */
    private fun launch(context: Context, intent: Intent): String? {
        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        val me = ActivityManager.RunningAppProcessInfo().also { ActivityManager.getMyMemoryState(it) }
        val how = WatchAlong.howToOpen(
            locked = context.getSystemService(KeyguardManager::class.java)?.isKeyguardLocked != false,
            inFront = me.importance == ActivityManager.RunningAppProcessInfo.IMPORTANCE_FOREGROUND,
            drawOverApps = Settings.canDrawOverlays(context),
        )
        if (how == "open") {
            return if (runCatching { context.startActivity(intent) }.isSuccess) {
                null
            } else {
                "This phone has no app that can open that."
            }
        }
        val tap = PendingIntent.getActivity(
            context, NotificationIds.OPEN_APP, intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
        )
        return if (notify(context, tap)) "Tap the notification to open it." else
            "Android would not let Atlas open it from the background."
    }

    private fun notify(context: Context, tap: PendingIntent): Boolean {
        if (ContextCompat.checkSelfPermission(context, android.Manifest.permission.POST_NOTIFICATIONS) !=
            PackageManager.PERMISSION_GRANTED
        ) {
            return false
        }
        val manager = ContextCompat.getSystemService(context, NotificationManager::class.java) ?: return false
        return runCatching {
            manager.createNotificationChannel(
                NotificationChannel(CHANNEL_ID, "Opening an app you asked for", NotificationManager.IMPORTANCE_HIGH),
            )
            NotificationManagerCompat.from(context).notify(
                NotificationIds.OPEN_APP,
                NotificationCompat.Builder(context, CHANNEL_ID)
                    // Where the owner is going is their own business: never mirrored to a watch.
                    .setLocalOnly(true)
                    .setSmallIcon(R.drawable.ic_notification)
                    .setContentTitle("Tap to open")
                    .setContentText("You asked Atlas to open an app.")
                    .setContentIntent(tap)
                    .setAutoCancel(true)
                    .setSilent(JarvisRuntime.phoneQuietNow())
                    .build(),
            )
        }.isSuccess
    }
}
