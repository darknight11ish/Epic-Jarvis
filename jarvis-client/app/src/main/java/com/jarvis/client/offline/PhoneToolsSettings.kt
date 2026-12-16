package com.jarvis.client.offline

import com.jarvis.client.localai.LocalAiFlagStore
import com.jarvis.client.localai.LocalAiSettings
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

/**
 * The switch for [PhoneTools]: "Phone tools while your PC is off".
 *
 * ON by default, unlike the Local AI switch: it loads no model and uses no
 * memory, it only ever acts on the owner's own plain sentence, only while the
 * PC cannot be reached, and all it can do is hand a timer or alarm to the
 * phone's Clock app or keep a note in a private file. The owner can turn it off
 * on the Local AI screen, by typing "turn off phone tools", or (once the phone
 * can hear while the PC is off) by saying it.
 *
 * Kept in the same private preference file as the Local AI switch
 * ([LocalAiSettings.PREFS]), under its own key, on this phone only.
 */
class PhoneToolsSettings(private val store: LocalAiFlagStore) {

    val enabled: Boolean
        get() = store.readBoolean(KEY, DEFAULT_ENABLED)

    fun setEnabled(on: Boolean) {
        store.writeBoolean(KEY, on)
        writes.value = writes.value + 1
    }

    companion object {
        const val KEY = "phone_tools"
        const val DEFAULT_ENABLED = true

        const val LABEL = "Phone tools while your PC is off"
        const val ON_DETAIL =
            "On. With your PC off, plain requests for a timer, alarm, reminder or note are done on " +
                "this phone (timers and alarms in its Clock app)."
        const val OFF_DETAIL = "Off. With your PC off, those requests are not done on this phone."

        private val writes = MutableStateFlow(0L)

        /** Climbs on every write, so a screen redraws when the switch changes elsewhere. */
        val changes: StateFlow<Long> = writes.asStateFlow()
    }
}

/**
 * "turn on phone tools" / "turn off phone tools" / "are phone tools on?",
 * typed (and, once the phone can hear with the PC off, spoken). Whole sentences
 * only, the same way as [com.jarvis.client.localai.LocalAiCommand].
 */
object PhoneToolsCommand {

    enum class Change { ON, OFF, ASK }

    const val SAID_ON =
        "Phone tools are on. While your PC is off, this phone sets timers, alarms and reminders " +
            "in its Clock app and keeps notes, when you ask plainly - for example \"set a timer " +
            "for 10 minutes\"."
    const val SAID_OFF =
        "Phone tools are off. While your PC is off, this phone will not set timers, alarms or " +
            "reminders or keep notes."

    fun stateLine(on: Boolean): String = if (on) {
        "Yes - phone tools are on, so timers, alarms, reminders and notes work on this phone while " +
            "your PC is off. Say \"turn off phone tools\" to change that."
    } else {
        "No - phone tools are off. Say \"turn on phone tools\" to let this phone set timers, " +
            "alarms, reminders and notes while your PC is off."
    }

    private val NAMES = listOf(
        "phone tools", "the phone tools", "the phone's tools", "the phones tools",
        "tools on this phone", "the tools on this phone",
    )

    private val PHRASES: Map<String, Change> = buildMap {
        for (n in NAMES) {
            put("turn on $n", Change.ON); put("switch on $n", Change.ON); put("enable $n", Change.ON)
            put("turn $n on", Change.ON)
            put("turn off $n", Change.OFF); put("switch off $n", Change.OFF); put("disable $n", Change.OFF)
            put("turn $n off", Change.OFF)
            put("are $n on", Change.ASK); put("are $n off", Change.ASK); put("are $n turned on", Change.ASK)
        }
    }

    fun command(text: String?): Change? {
        val said = PhoneTools.clean(text).lowercase()
        if (said.isEmpty()) return null
        return PHRASES[said]
    }
}
