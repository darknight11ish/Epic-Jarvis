package com.jarvis.client.ui

import android.view.View
import android.view.ViewGroup
import androidx.compose.ui.Modifier
import androidx.compose.ui.node.RootForTest
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsNode
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.SemanticsPropertyKey
import androidx.compose.ui.semantics.getAllSemanticsNodes
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.AnnotatedString
import com.jarvis.client.net.ScreenAction

/*
 * The hands for "close that", "scroll down", "type ...", "press ..."
 * (net/ScreenControlRoute.kt). Only this app's own window, and only an
 * ALLOW-LIST: tabs, controls marked [voicePressable], and text boxes marked
 * [voiceTypable] that are not password boxes. Approval cards, fingerprint
 * prompts and Settings switches are not marked, so there is nothing to press.
 * A dialog is a window of its own and is never reached. Typing only fills the
 * box: nothing is sent.
 */

private val VoicePress = SemanticsPropertyKey<Unit>("AtlasVoicePress")
private val VoiceType = SemanticsPropertyKey<Unit>("AtlasVoiceType")

/** An ordinary button "press <its words>" may press. Never one that acts. */
fun Modifier.voicePressable(): Modifier = semantics { this[VoicePress] = Unit }

/** A text box "type ..." may fill. Never a password, key, token or setting. */
fun Modifier.voiceTypable(): Modifier = semantics { this[VoiceType] = Unit }

object ScreenControl {

    /**
     * Press, type or scroll on the screen under [view]. Returns the line to
     * show. ("close" and "back" are the activity's own, in `MainActivity`.)
     */
    fun perform(view: View, what: ScreenAction): String {
        val root = composeRoot(view) ?: return "Nothing was done: there is no screen to work on."
        val nodes = root.semanticsOwner.getAllSemanticsNodes(mergingEnabled = false)
        return when (what.action) {
            "press" -> press(root, what.name)
            "type" -> type(nodes, what.text)
            "scroll" -> scroll(nodes, what.dir)
            else -> "Nothing was done."
        }
    }

    private fun composeRoot(view: View): RootForTest? {
        if (view is RootForTest) return view
        if (view !is ViewGroup) return null
        for (i in 0 until view.childCount) {
            composeRoot(view.getChildAt(i))?.let { return it }
        }
        return null
    }

    private fun SemanticsNode.shown(): Boolean =
        boundsInWindow.width > 0f && boundsInWindow.height > 0f &&
            !config.contains(SemanticsProperties.Disabled)

    private fun press(root: RootForTest, name: String): String {
        // The merged tree, so a button carries its own words.
        val buttons = root.semanticsOwner.getAllSemanticsNodes(mergingEnabled = true).filter {
            it.shown() && it.config.contains(SemanticsActions.OnClick) &&
                (it.config.getOrNull(SemanticsProperties.Role) == Role.Tab || it.config.contains(VoicePress))
        }
        val labels = buttons.map { node ->
            node.config.getOrNull(SemanticsProperties.Text)?.joinToString(" ") { it.text }
                ?: node.config.getOrNull(SemanticsProperties.ContentDescription)?.joinToString(" ")
                ?: ""
        }
        val found = ScreenAction.matching(name, labels)
        return when {
            found.isEmpty() -> "Nothing was pressed: there is no ordinary button called \"$name\" on this screen."
            found.size > 1 -> "Nothing was pressed: more than one button here is called \"$name\"."
            else -> {
                buttons[found[0]].config.getOrNull(SemanticsActions.OnClick)?.action?.invoke()
                "Pressed \"$name\"."
            }
        }
    }

    private fun typable(node: SemanticsNode): Boolean =
        node.shown() && node.config.contains(SemanticsActions.SetText) &&
            !node.config.contains(SemanticsProperties.Password) &&
            generateSequence(node) { it.parent }.take(4).any { it.config.contains(VoiceType) }

    private fun type(nodes: List<SemanticsNode>, words: String): String {
        val boxes = nodes.filter(::typable)
        val box = boxes.firstOrNull { it.config.getOrNull(SemanticsProperties.Focused) == true }
            ?: boxes.singleOrNull()
            ?: return "Nothing was typed: tap a text box first."
        val current = box.config.getOrNull(SemanticsProperties.EditableText)?.text.orEmpty()
        val cursor = box.config.getOrNull(SemanticsProperties.TextSelectionRange)
        // No cursor, or a box not in use: the words go at the end.
        val focused = box.config.getOrNull(SemanticsProperties.Focused) == true
        val start = if (focused && cursor != null) cursor.min else current.length
        val end = if (focused && cursor != null) cursor.max else current.length
        val next = ScreenAction.inserted(current, start, end, words)
        val done = box.config.getOrNull(SemanticsActions.SetText)?.action?.invoke(AnnotatedString(next))
        return if (done == true) "Typed it into the box. It has not been sent."
        else "Nothing was typed: that box would not take it."
    }

    private fun scroll(nodes: List<SemanticsNode>, dir: String): String {
        val list = nodes.filter {
            it.shown() && it.config.contains(SemanticsActions.ScrollBy) &&
                it.config.contains(SemanticsProperties.VerticalScrollAxisRange)
        }.maxByOrNull { it.boundsInWindow.width * it.boundsInWindow.height }
            ?: return "Nothing to scroll on this screen."
        val step = list.boundsInWindow.height * 0.8f
        val by = when (dir) {
            "up" -> -step
            "down" -> step
            "top" -> -1_000_000f
            else -> 1_000_000f
        }
        list.config.getOrNull(SemanticsActions.ScrollBy)?.action?.invoke(0f, by)
        return if (dir == "up" || dir == "down") "Scrolled $dir." else "Scrolled to the $dir."
    }
}
