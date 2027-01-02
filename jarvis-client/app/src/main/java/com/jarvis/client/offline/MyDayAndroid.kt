package com.jarvis.client.offline

import android.content.Context
import java.io.File
import java.time.LocalDateTime
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * The Android side of [MyDay] and [HowYouLike]: where each is kept (the app's
 * own private storage) and setting the alarms after every change.
 */
object MyDayAndroid {

    private const val FILE = "my_day.json"

    private val writes = MutableStateFlow(0L)

    /** Climbs on every write, so a screen redraws when a chat sentence changed the day. */
    val changes: StateFlow<Long> = writes.asStateFlow()

    fun book(context: Context): MyDayBook {
        val app = context.applicationContext
        val file = File(app.filesDir, FILE)
        return MyDayBook(
            read = { if (file.isFile) file.readText() else null },
            write = { text ->
                val part = File(app.filesDir, "$FILE.part")
                part.writeText(text)
                if (!part.renameTo(file)) {
                    file.delete()
                    part.renameTo(file)
                }
            },
            changed = {
                writes.value = writes.value + 1
                resync(app)
            },
            setAside = { bad -> SetAside.move(file, bad) },
        )
    }

    /** Sets the alarms for what is coming. Safe to call at any time. */
    fun resync(context: Context) {
        runCatching {
            val data = book(context).data()
            com.jarvis.client.service.PhoneAlarms.syncOwn(
                context, MyDay.rings(data, LocalDateTime.now()), MyDay.ids(data),
            )
        }
    }
}

/** "How you like your phone" (see [HowYouLike]), in its own preference file, which the settings backup carries. */
object HowYouLikeAndroid {

    const val PREFS = "jarvis_how_you_like"
    private const val KEY = "how_you_like"

    private val writes = MutableStateFlow(0L)
    val changes: StateFlow<Long> = writes.asStateFlow()

    fun book(context: Context): HowYouLikeBook {
        val prefs = context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
        return HowYouLikeBook(
            read = { prefs.getString(KEY, null) },
            write = { text ->
                prefs.edit().putString(KEY, text).apply()
                writes.value = writes.value + 1
            },
        )
    }

    /** What the phone's model is told about the owner's likes; "" when nothing. */
    fun forModel(context: Context): String = runCatching { HowYouLike.forModel(book(context).data()) }.getOrDefault("")
}
