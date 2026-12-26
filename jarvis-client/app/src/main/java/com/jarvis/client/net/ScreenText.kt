package com.jarvis.client.net

/**
 * The words on the phone's screen, as the assistant gesture hands them over
 * (the owner's decision of 2026-09-28, docs/SCREEN-DESIGN.md section 3;
 * docs/JARVIS-API.md sections 62 and 96) - flattened, with every password
 * field left out, and never more than [MAX_CHARS].
 *
 * A TIDY OUTLINE (the owner's pick of 2026-12-26, "make any screen clear"):
 * when the screen has things that can be pressed, switched or typed into,
 * they are listed by number, apart from the words around them - easier for
 * the model to read, and the same list the owner can open on Home
 * ([Outline]). Nothing here presses anything. A screen with none of those is
 * the plain lines, as before.
 *
 * NO ANDROID IN THIS FILE, on purpose: [Node] is a plain copy of the few
 * things Android's `AssistStructure.ViewNode` says about one view, made by
 * `assistant/AssistReader.kt`, so the JVM tests can hold every rule with a
 * made-up screen ([com.jarvis.client.ScreenTextTest]).
 *
 * WHAT IS LEFT OUT, and why each rule exists (fail safe: a doubt drops the
 * field, never keeps it):
 *  - a password field: its input type says password (text, visible-password,
 *    web-password or number-password), or its autofill hints say password,
 *    or a credit card number, security code or expiry, or its own name or
 *    hint says so ("password", "passcode", "CVV", "PIN" as a word). The
 *    words INSIDE such a field, and every field inside it, are never read;
 *  - text that is only dots or stars (a masked box an app did not mark);
 *  - a view that is not visible, and everything under it;
 *  - a view whose app said it must not be read ([Node.blocked]).
 * SAID PLAINLY in the app: an app that does not mark its password fields and
 * shows the words as they are typed cannot be told apart from any other text
 * here - the phone cannot know. That is what the "Never look at" list is for.
 *
 * Nothing here is stored or sent: the caller holds the result in memory
 * ([ScreenLook]) and the PC labels it as outside text.
 */
object ScreenText {
    /** The PC caps the same words again ([jarvis_screen.UI_MAX_CHARS]). */
    const val MAX_CHARS = 3000

    /** Views read at most, so a giant list cannot make the gesture slow. */
    const val MAX_NODES = 2500

    /** How deep a view tree is walked. */
    const val MAX_DEPTH = 40

    // android.text.InputType, copied so this file needs no Android.
    const val TYPE_MASK_CLASS = 0x0000000f
    const val TYPE_MASK_VARIATION = 0x00000ff0
    const val TYPE_CLASS_TEXT = 0x00000001
    const val TYPE_CLASS_NUMBER = 0x00000002
    const val TEXT_VARIATION_PASSWORD = 0x00000080
    const val TEXT_VARIATION_VISIBLE_PASSWORD = 0x00000090
    const val TEXT_VARIATION_WEB_PASSWORD = 0x000000e0
    const val NUMBER_VARIATION_PASSWORD = 0x00000010

    /** One view, as much as the rules need. */
    data class Node(
        val text: String? = null,
        val hint: String? = null,
        val idName: String? = null,
        val inputType: Int = 0,
        val autofillHints: List<String> = emptyList(),
        val visible: Boolean = true,
        val blocked: Boolean = false,
        val children: List<Node> = emptyList(),
        /** The view's class name, for telling a button or a text box apart. */
        val cls: String? = null,
        /** `contentDescription`: the name of an icon button, never read as words on its own. */
        val desc: String? = null,
        val clickable: Boolean = false,
        val checkable: Boolean = false,
        val checked: Boolean = false,
        val enabled: Boolean = true,
        /** For a web page: the element's tag, and an `<input>`'s type. */
        val htmlTag: String? = null,
        val htmlType: String? = null,
    )

    /** What one flattening found: the words, how much was cut, how many boxes were skipped. */
    data class Words(
        val text: String,
        val leftOut: Int,
        val skippedPasswordBoxes: Int,
        /** The same screen sorted for the card on Home; null when nothing was read. */
        val outline: Outline? = null,
    )

    /** What one thing on the screen is for. */
    enum class Kind { PRESS, SWITCH, BOX }

    /**
     * One thing that can be used. [state] is "on"/"off" for a switch, what is
     * typed (or "empty") for a box, and empty for a button.
     */
    data class Item(
        val n: Int,
        val kind: Kind,
        val label: String,
        val state: String = "",
        val greyed: Boolean = false,
    )

    /**
     * The screen, sorted: the things that can be used (numbered: buttons, then
     * switches, then boxes) and the words around them. [unnamed] is how many
     * buttons have no name Atlas can read.
     */
    data class Outline(
        val items: List<Item>,
        val lines: List<String>,
        val unnamed: Int,
        val skippedPasswordBoxes: Int,
    ) {
        fun of(kind: Kind): List<Item> = items.filter { it.kind == kind }

        val isEmpty: Boolean get() = items.isEmpty() && lines.isEmpty()
    }

    /** At most this many things listed, and this much of each name. */
    const val MAX_ITEMS = 60
    const val MAX_LABEL = 80

    /** The list of things may take at most this much of [MAX_CHARS]; words get the rest. */
    const val MAX_ITEM_CHARS = 1500

    const val PRESS_HEAD = "Things you can press:"
    const val SWITCH_HEAD = "Switches:"
    const val BOX_HEAD = "Boxes you can type in:"
    const val TEXT_HEAD = "Words on the screen:"
    const val MORE_TEXT = "[More words were on the screen and were left out.]"

    // The short words are bounded by "not a letter or digit" rather than \\b: Java
    // counts "_" as a word character, so \\bpin\\b missed "pin_code" and "card_cvv".
    private val WORDY = Regex("(?i)(pass\\s?word|passcode|passwd|(?<![a-z0-9])cvv2?(?![a-z0-9])|(?<![a-z0-9])cvc2?(?![a-z0-9])|security\\s?code|(?<![a-z0-9])pin(?![a-z0-9])|one[-_ ]?time)")

    /** Only dots, stars, bullets and spaces: a masked box. */
    private val MASKED = Regex("^[\\s\\u2022\\u25CF\\u25CB\\u00B7*.\\u2217\\u2731-]+$")

    /**
     * Autofill hints (View.AUTOFILL_HINT_*, and a web page's `autocomplete`
     * words) that mean a secret or a card.
     */
    private val SECRET_HINTS = listOf(
        "password", "newpassword", "creditcard", "smsotpcode", "sms_otp",
        "current-password", "new-password", "cc-", "one-time-code",
    )

    /** Is this view a password (or card, or one-time code) field? Fail safe. */
    fun isSecretField(n: Node): Boolean {
        val cls = n.inputType and TYPE_MASK_CLASS
        val variation = n.inputType and TYPE_MASK_VARIATION
        if (cls == TYPE_CLASS_TEXT && (variation == TEXT_VARIATION_PASSWORD ||
                variation == TEXT_VARIATION_VISIBLE_PASSWORD || variation == TEXT_VARIATION_WEB_PASSWORD)
        ) return true
        if (cls == TYPE_CLASS_NUMBER && variation == NUMBER_VARIATION_PASSWORD) return true
        if (n.htmlType.equals("password", ignoreCase = true)) return true
        if (n.autofillHints.any { h ->
                val low = h.lowercase()
                SECRET_HINTS.any { low.startsWith(it) }
            }
        ) return true
        val name = listOfNotNull(n.idName, n.hint).joinToString(" ")
        return name.isNotEmpty() && WORDY.containsMatchIn(name)
    }

    private class Walk {
        var budget = MAX_NODES
        var skipped = 0
        var unnamed = 0
        val lines = ArrayList<String>()
        val items = ArrayList<Item>()
    }

    private val SPACES = Regex("\\s+")

    /** One run of spaces each, and nothing at all for a masked box. */
    private fun tidy(s: String?): String {
        val words = s?.replace('\u0000', ' ')?.split(SPACES)?.filter { it.isNotEmpty() }?.joinToString(" ").orEmpty()
        return if (words.isEmpty() || MASKED.matches(words)) "" else words
    }

    private fun short(s: String): String =
        if (s.length <= MAX_LABEL) s else s.substring(0, MAX_LABEL - 1).trimEnd() + "…"

    private val SWITCHES = listOf("Switch", "SwitchCompat", "SwitchMaterial", "CheckBox", "RadioButton", "ToggleButton")

    /** Can this view be used, and how? Null: it is only there to be read. */
    fun kindOf(n: Node): Kind? {
        val cls = n.cls?.substringAfterLast('.').orEmpty()
        val tag = n.htmlTag?.lowercase()
        if (tag == "input") {
            return when (n.htmlType?.lowercase()) {
                "checkbox", "radio" -> Kind.SWITCH
                "button", "submit", "reset", "image" -> Kind.PRESS
                "hidden" -> null
                else -> Kind.BOX
            }
        }
        if (tag == "textarea" || tag == "select") return Kind.BOX
        if (cls.endsWith("EditText") || cls.endsWith("AutoCompleteTextView")) return Kind.BOX
        if (n.checkable || SWITCHES.any { cls.endsWith(it) }) return Kind.SWITCH
        if (n.clickable || tag == "a" || tag == "button" || cls.endsWith("Button")) return Kind.PRESS
        return null
    }

    private fun readable(n: Node): Boolean = n.visible && !n.blocked && !isSecretField(n)

    /** Is anything under [n] usable on its own? Then [n] is only a box around it. */
    private fun holdsUsable(n: Node, depth: Int): Boolean =
        depth < MAX_DEPTH && n.children.any { c ->
            readable(c) && (kindOf(c) != null || holdsUsable(c, depth + 1))
        }

    /**
     * The words that name a button that is nothing but words and pictures
     * under it. Null when they are too long to be a name: then the button gets
     * a shortened one and its words stay with the rest.
     */
    private fun nameFrom(n: Node, depth: Int): String? {
        val parts = ArrayList<String>()
        var length = 0
        fun gather(v: Node, d: Int) {
            if (length > MAX_LABEL || d > MAX_DEPTH || !readable(v)) return
            val own = tidy(v.text).ifEmpty { tidy(v.desc) }
            if (own.isNotEmpty() && own !in parts) {
                parts += own
                length += own.length + 2
            }
            for (c in v.children) gather(c, d + 1)
        }
        gather(n, depth)
        val joined = parts.joinToString(", ")
        return if (joined.length <= MAX_LABEL) joined else null
    }

    private fun addLine(w: Walk, words: String) {
        if (words.isNotEmpty() && (w.lines.isEmpty() || w.lines.last() != words)) w.lines += words
    }

    private fun addItem(w: Walk, kind: Kind, label: String, state: String, n: Node) {
        w.items += Item(0, kind, short(label), state, greyed = !n.enabled)
    }

    private fun walk(n: Node, depth: Int, w: Walk) {
        if (depth > MAX_DEPTH || w.budget <= 0) return
        w.budget -= 1
        if (!n.visible || n.blocked) return
        if (isSecretField(n)) {
            w.skipped += 1
            return                       // nothing in it, nothing under it
        }
        val text = tidy(n.text)
        val kind = kindOf(n)
        if (kind == null) {
            addLine(w, text)
            for (c in n.children) walk(c, depth + 1, w)
            return
        }
        if (kind == Kind.BOX) {
            val hint = tidy(n.hint)
            val label = hint.ifEmpty { tidy(n.desc) }
                .ifEmpty { tidy(n.idName?.replace('_', ' ')) }
                .ifEmpty { "Text box" }
            val typed = if (text == hint) "" else text
            addItem(w, kind, label, if (typed.isEmpty()) "empty" else short(typed), n)
            return
        }
        val state = if (kind == Kind.SWITCH) (if (n.checked) "on" else "off") else ""
        val own = text.ifEmpty { tidy(n.desc) }
        if (holdsUsable(n, depth)) {
            // A row or card with its own buttons inside: keep them apart.
            if (own.isNotEmpty()) addItem(w, kind, own, state, n)
            for (c in n.children) walk(c, depth + 1, w)
            return
        }
        val name = nameFrom(n, depth)
        if (name == null) {
            addItem(w, kind, own.ifEmpty { "Long item" }, state, n)
            addLine(w, text)
            for (c in n.children) walk(c, depth + 1, w)
            return
        }
        if (name.isEmpty()) w.unnamed += 1 else addItem(w, kind, name, state, n)
        // Everything under it is its name; only the secret boxes are still counted.
        for (c in n.children) countSecrets(c, depth + 1, w)
    }

    private fun countSecrets(n: Node, depth: Int, w: Walk) {
        if (depth > MAX_DEPTH || w.budget <= 0) return
        w.budget -= 1
        if (!n.visible || n.blocked) return
        if (isSecretField(n)) {
            w.skipped += 1
            return
        }
        for (c in n.children) countSecrets(c, depth + 1, w)
    }

    /** The sorted screen, numbered buttons first, then switches, then boxes. */
    fun outline(roots: List<Node>): Outline {
        val items = ArrayList<Item>()
        val lines = ArrayList<String>()
        var skipped = 0
        var unnamed = 0
        for (root in roots) {
            val w = Walk()
            walk(root, 0, w)
            items += w.items
            lines += w.lines
            skipped += w.skipped
            unnamed += w.unnamed
        }
        val numbered = items.sortedBy { it.kind.ordinal }.take(MAX_ITEMS)
            .mapIndexed { i, item -> item.copy(n = i + 1) }
        return Outline(numbered, lines, unnamed + (items.size - numbered.size).coerceAtLeast(0), skipped)
    }

    private fun itemLine(i: Item): String {
        val state = if (i.state.isEmpty()) "" else ": ${i.state}"
        val greyed = if (i.greyed) " (greyed out)" else ""
        return "[${i.n}] ${i.label}$state$greyed"
    }

    /** [o] as the words the PC gets, never more than [max] characters. */
    fun render(o: Outline, max: Int = MAX_CHARS): Words {
        val words = o.lines.joinToString("\n").trim()
        if (o.items.isEmpty()) {
            val kept = if (words.length <= max) words else words.substring(0, max).trimEnd()
            return Words(kept, (words.length - max).coerceAtLeast(0), o.skippedPasswordBoxes, o)
        }
        val out = StringBuilder()
        var listed = 0
        var head: Kind? = null
        for (item in o.items) {
            val heading = if (item.kind == head) "" else when (item.kind) {
                Kind.PRESS -> PRESS_HEAD
                Kind.SWITCH -> SWITCH_HEAD
                Kind.BOX -> BOX_HEAD
            } + "\n"
            val line = heading + itemLine(item) + "\n"
            if (out.length + line.length > minOf(MAX_ITEM_CHARS, max)) break
            out.append(line)
            head = item.kind
            listed += 1
        }
        val rest = o.items.size - listed + o.unnamed
        if (rest == 1) out.append("(1 more thing is not listed here.)\n")
        if (rest > 1) out.append("($rest more things are not listed here.)\n")
        var leftOut = 0
        if (words.isNotEmpty()) {
            val room = max - out.length - TEXT_HEAD.length - 1
            if (words.length <= room) {
                out.append(TEXT_HEAD).append('\n').append(words)
            } else {
                val cut = (room - MORE_TEXT.length - 1).coerceAtLeast(0)
                out.append(TEXT_HEAD).append('\n').append(words.substring(0, cut).trimEnd())
                    .append('\n').append(MORE_TEXT)
                leftOut = words.length - cut
            }
        }
        return Words(out.toString().trim().take(max), leftOut, o.skippedPasswordBoxes, o)
    }

    /** One window's words, password fields skipped. */
    fun flatten(root: Node?, max: Int = MAX_CHARS): Words {
        if (root == null) return Words("", 0, 0)
        return flattenAll(listOf(root), max)
    }

    /** Several windows' trees (an assist structure can hold more than one), one after another. */
    fun flattenAll(roots: List<Node>, max: Int = MAX_CHARS): Words = render(outline(roots), max)
}
