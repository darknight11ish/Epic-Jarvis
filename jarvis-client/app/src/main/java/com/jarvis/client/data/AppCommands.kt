package com.jarvis.client.data

import com.jarvis.client.net.JarvisJson
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.put

/**
 * The owner's own voice and typed commands (2026-12-26, the owner's "all of the
 * above"): a phrase they save once, with an app from their list and either a
 * button to press or one of the app's own shortcuts. "Record bird sounds for
 * me" can then mean "press Sound ID in Merlin". Pure, so `AppCommandsTest`
 * checks it without a phone.
 *
 * Running one still needs ONE approval card on the PC, exactly like any other
 * app control step: this only saves what the step should be. Only words the
 * owner typed or said are ever matched (the same rule as [AppControlCommand]),
 * and the whole sentence must be the saved phrase, so it never fires from
 * part of an ordinary message.
 */
object AppCommands {

    /** At least one of [press] and [shortcutId] is set; a shortcut is tried first. */
    data class Command(
        val phrase: String,
        val packageName: String,
        val press: String = "",
        val shortcutId: String = "",
        val shortcutLabel: String = "",
    )

    const val MAX_COMMANDS = 30
    const val PHRASE_MAX = 80
    const val PRESS_MAX = 80
    private const val STORE_VERSION = 1

    /** A sentence reduced to what is compared: no case, no lead-in, no punctuation, no "please". */
    fun key(text: String?): String {
        val low = text.orEmpty().trim().replace(Regex("\\s+"), " ").lowercase()
            .replace(AppControlCommand.LEAD, "")
        return low.replace(Regex("[.,!?;:\"“”]"), " ")
            .replace(Regex("\\s+"), " ").trim()
            .removeSuffix(" please").trim()
    }

    /** The saved command whose phrase is the whole of [text], or null. */
    fun match(text: String?, commands: List<Command>): Command? {
        val said = key(text)
        if (said.isEmpty()) return null
        return commands.firstOrNull { key(it.phrase) == said }
    }

    /** The new list, or why nothing was added. */
    data class Added(val commands: List<Command>, val error: String?)

    fun add(commands: List<Command>, wanted: Command, allowed: List<AppControl.AppEntry>): Added {
        val phrase = wanted.phrase.trim().replace(Regex("\\s+"), " ")
        val press = wanted.press.trim().replace(Regex("\\s+"), " ")
        val error = when {
            key(phrase).split(" ").size < 2 -> TOO_SHORT
            phrase.length > PHRASE_MAX -> TOO_LONG
            allowed.none { it.packageName == wanted.packageName } -> NEEDS_APP
            press.isEmpty() && wanted.shortcutId.isBlank() -> NEEDS_ACTION
            press.length > PRESS_MAX -> PRESS_TOO_LONG
            commands.any { key(it.phrase) == key(phrase) } -> ALREADY_USED
            commands.size >= MAX_COMMANDS -> TOO_MANY
            else -> null
        }
        if (error != null) return Added(commands, error)
        return Added(commands + wanted.copy(phrase = phrase, press = press), null)
    }

    fun remove(commands: List<Command>, phrase: String): List<Command> =
        commands.filterNot { it.phrase == phrase }

    fun storeJson(commands: List<Command>): String = buildJsonObject {
        put("v", STORE_VERSION)
        put("commands", buildJsonArray {
            commands.take(MAX_COMMANDS).forEach { c ->
                add(buildJsonObject {
                    put("phrase", c.phrase)
                    put("app", c.packageName)
                    put("press", c.press)
                    put("shortcut_id", c.shortcutId)
                    put("shortcut_label", c.shortcutLabel)
                })
            }
        })
    }.toString()

    /** Missing, broken or another version reads as none. */
    fun parseStored(raw: String?): List<Command> {
        if (raw.isNullOrBlank()) return emptyList()
        val root = runCatching { JarvisJson.parseToJsonElement(raw) as? JsonObject }.getOrNull()
            ?: return emptyList()
        if ((root["v"] as? JsonPrimitive)?.contentOrNull != STORE_VERSION.toString()) return emptyList()
        val rows = root["commands"] as? JsonArray ?: return emptyList()
        return rows.mapNotNull { row ->
            val o = row as? JsonObject ?: return@mapNotNull null
            fun s(k: String) = (o[k] as? JsonPrimitive)?.takeIf { it.isString }?.content.orEmpty()
            val c = Command(s("phrase"), s("app"), s("press"), s("shortcut_id"), s("shortcut_label"))
            c.takeIf {
                key(c.phrase).isNotEmpty() && AppControl.validPackage(c.packageName) &&
                    (c.press.isNotBlank() || c.shortcutId.isNotBlank())
            }
        }.distinctBy { key(it.phrase) }.take(MAX_COMMANDS)
    }

    /** Which control on the screen the saved words mean. */
    sealed interface Button {
        data class Found(val control: AppControl.Control) : Button
        data object NotFound : Button
        data object Several : Button
    }

    /**
     * The one control whose words are [press]; if none says exactly that, the
     * one button whose words contain it. Two that fit is [Button.Several]:
     * Atlas never picks between them.
     */
    fun findButton(controls: List<AppControl.Control>, press: String): Button {
        val want = key(press)
        if (want.isEmpty()) return Button.NotFound
        val exact = controls.filter { key(it.text) == want }
        val pool = if (exact.isNotEmpty()) {
            exact.filter { it.clickable }.ifEmpty { exact }
        } else {
            controls.filter { it.clickable && " ${key(it.text)} ".contains(" $want ") }
        }
        val distinct = pool.distinctBy { it.id to it.text }
        return when {
            distinct.isEmpty() -> Button.NotFound
            distinct.size > 1 -> Button.Several
            else -> Button.Found(distinct.first())
        }
    }

    // ------------------------------------------------------- plain words ----

    const val TITLE = "Your own commands"
    const val DETAIL =
        "Save words you like to say, with what Atlas should do in one of your listed apps. " +
            "Saying or typing exactly those words asks to do it, with an approval card each " +
            "time. One press per command, on the screen the app opens to. You can also say " +
            "\"when I say ..., press ... in ...\", \"forget the command ...\" or " +
            "\"what are my commands\"."
    const val EMPTY = "No commands saved yet."
    const val ADD = "Add a command"
    const val CLOSE = "Close"
    const val SAVE = "Save command"
    const val PHRASE_HINT = "Record bird sounds for me"
    const val PHRASE_LABEL = "What you will say"
    const val APP_LABEL = "In which app"
    const val NO_APPS_YET = "Add the app to the list above first."
    const val SHORTCUT_LABEL = "What to do"
    const val SHORTCUT_PRESS = "Press a button in the app"
    const val PRESS_HINT = "Sound ID"
    const val PRESS_LABEL = "The words on the button"
    const val PRESS_BACKUP_LABEL = "Button to press if the shortcut is gone (optional)"
    const val SHORTCUTS_NEED_ASSISTANT =
        "To use an app's own shortcuts too, make Atlas your phone's assistant " +
            "(Settings, Reach Atlas)."

    const val TOO_SHORT = "Use at least two words, so it does not fire by accident."
    const val TOO_LONG = "Keep it to $PHRASE_MAX characters or fewer."
    const val PRESS_TOO_LONG = "Keep the button's words to $PRESS_MAX characters or fewer."
    const val NEEDS_APP = "Pick one of your listed apps."
    const val NEEDS_ACTION = "Pick a shortcut, or type the words on the button to press."
    const val ALREADY_USED = "You already have a command with those words. Remove it first."
    const val TOO_MANY = "That is $MAX_COMMANDS commands already. Remove one first."

    const val OFF =
        "That is one of your saved commands, but app control is off. Turn it on in Settings."
    const val APP_GONE =
        "That saved command's app is no longer on your list, so nothing ran. Add it again in Settings."
    const val SHORTCUT_UNAVAILABLE =
        "Atlas cannot use that app's shortcut now. It needs to be your phone's assistant, and " +
            "the app must still offer it. Nothing ran."

    fun notFound(press: String, app: String): String =
        "There is no \"$press\" on $app's screen right now, so nothing ran."

    fun several(press: String, app: String): String =
        "More than one thing on $app's screen says \"$press\", so nothing ran."

    fun running(command: Command, app: String): String =
        "Running \"${command.phrase}\" in $app. An approval card comes first, and Stop is on screen."

    fun waiting(what: String, app: String): String =
        "Waiting for you to approve: $what in $app."

    /** The one line under a saved command. */
    fun summary(command: Command, app: String): String = when {
        command.shortcutId.isNotBlank() && command.press.isNotBlank() ->
            "$app: shortcut \"${command.shortcutLabel}\", or press \"${command.press}\""
        command.shortcutId.isNotBlank() -> "$app: shortcut \"${command.shortcutLabel}\""
        else -> "$app: press \"${command.press}\""
    }

    /** `POST /api/app-control/run`'s body for a shortcut: no screen, because none is used. */
    fun shortcutBody(
        allowed: List<AppControl.AppEntry>,
        app: AppControl.AppEntry,
        id: String,
        label: String,
        phrase: String,
    ): String = buildJsonObject {
        put("allowed", buildJsonArray { allowed.forEach { add(JsonPrimitive(it.packageName)) } })
        put("app", app.packageName)
        put("app_name", app.label)
        put("step", buildJsonObject {
            put("action", AppControl.SHORTCUT)
            put("target", buildJsonObject {
                put("id", id)
                put("text", label)
            })
            put("why", phrase)
        })
    }.toString()

    /** `{"run": id}`: hand me the approved shortcut. */
    fun shortcutStepBody(run: String): String = buildJsonObject { put("run", run) }.toString()
}
