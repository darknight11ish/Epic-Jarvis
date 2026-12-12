package com.jarvis.client.net

/**
 * Atlas OFFERS a project chat when the owner's own words name one
 * (2026-12-11). An offer is only ever a question with two buttons: nothing
 * switches by itself, nothing is sent anywhere (the words are compared on the
 * phone with the project names the PC already listed), and "Not now" is
 * remembered for the rest of that conversation.
 *
 * The rule is the desktop's, word for word (`jarvis-desktop/src/chat-project.js`
 * `matchProjectOffer`, and the HUD page's copy): whole words only, exactly one
 * project, and a name shorter than [MIN_LEN] or on [STOPLIST] never offers.
 * Both apps read ONE table of cases, `contract/project-offer-cases.json`
 * (`ProjectOfferTest`).
 */
object ProjectOffer {
    const val MIN_LEN = 4

    val STOPLIST: Set<String> = setOf(
        "chat", "chats", "general", "health", "home", "idea", "ideas", "life", "list", "main",
        "misc", "money", "new", "note", "notes", "other", "personal", "project", "projects",
        "school", "stuff", "test", "testing", "tests", "todo", "todos", "work",
    )

    const val YES = "Chat inside it"
    const val NO = "Not now"

    fun line(name: String): String =
        "That sounds like your project \"$name\". Chat inside it? This starts a new chat that " +
            "uses only that project's notes and numbers."

    private val NON_WORD = Regex("[^\\p{L}\\p{N}]+")

    private fun norm(s: String): String = s.lowercase().replace(NON_WORD, " ").trim()

    /** The one project [text] names, or null (none, several, or a name too short or too common). */
    fun match(text: String, projects: List<ChatProject.Pick>): ChatProject.Pick? {
        val said = " ${norm(text)} "
        if (said.isBlank()) return null
        val hits = projects.filter { p ->
            val n = norm(p.name)
            n.length >= MIN_LEN && n !in STOPLIST && said.contains(" $n ")
        }
        return hits.singleOrNull()
    }
}
