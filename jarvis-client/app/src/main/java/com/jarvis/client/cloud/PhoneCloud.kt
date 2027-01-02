package com.jarvis.client.cloud

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.put

/**
 * "Free cloud when the PC is off" (option 4 of the owner's on-phone model
 * picks, 2026-12-18): when the PC can't be reached and the internet can, a
 * TYPED question may go to a free cloud model the owner has a key for.
 *
 * The rules, all of which this file and `PhoneCloudTest` hold:
 *
 *  - ONE CHECK: every send needs a [CloudPermit], and only [CloudPermit.check]
 *    makes one. It refuses when the switch is off, when the PC's Lockdown was
 *    on the last time the phone heard from it, in an Incognito chat, for a
 *    private-looking question, or without the owner's tap.
 *  - OFF until the owner turns it on ([PhoneCloudSettings]), and each question
 *    asks first on a card: "Send once", "Yes for this session" or "No"
 *    ([CloudGrant]). Nothing is ever sent without one of those taps.
 *  - THE CARD SAYS IT ALL (the owner, 2026-12-30): it shows every word that
 *    will be sent ([CloudRequest.words]) and names every service that may get
 *    them, in order. A yes covers only the services it named
 *    ([CloudState.named]); any other needs a new card.
 *  - Words read from this phone's screenshots are refused here, so every path
 *    to a cloud service is covered ([CloudState.fromScreenshot]).
 *  - Only the typed question leaves the phone, with one fixed line of
 *    instructions ([CloudRequest]). No memory, key facts, earlier messages,
 *    files, pictures, settings or the pairing token: CLAUDE.md rule 1.
 *  - A question that looks private stays on the phone ([CloudPrivacy]).
 *  - Each key goes only to its own service's one host, over https, with no
 *    redirects followed (CLAUDE.md rule 3; [PhoneCloudClient] checks the host
 *    of every request). Keys are kept like the pairing token
 *    ([CloudKeyStore], Android Keystore) and never logged.
 *  - Never DeepSeek ([CloudNever]), the owner's rule of 2026-12-18.
 *  - The services are tried in order, and one that says "too many" or fails
 *    rests for a minute ([CloudRoster]); a refused key is skipped until it is
 *    saved again.
 *  - OpenRouter hands a question to a company it picks, so it is always asked
 *    to use only ones that keep nothing ([CloudRoute.askKeepNothing]). If it
 *    has none, that is said, and it is never asked again without it.
 *  - Every answer says where it came from and why ([CloudWords.answered]).
 *
 * The free services are the ones the Live research picked (PR #2208's
 * `FREE_BRAIN`, plus Cerebras). GitHub Models was on that list but GitHub
 * retired it on 2026-07-30 (docs.github.com/en/rest/models/inference), so it
 * is not here.
 *
 * Pure Kotlin, no Android types, so the rules run on a plain JVM.
 */
data class CloudRoute(
    val id: String,
    val name: String,
    /** The company that receives the question, as the card names it. */
    val company: String,
    val host: String,
    val path: String,
    val model: String,
    /** Where the owner makes a key, as words (never opened by the app). */
    val keyFrom: String,
    /** The free limits as the service states them, in plain words. */
    val limit: String,
    /** Ask for zero data retention on every request (OpenRouter's `provider.zdr`). */
    val askKeepNothing: Boolean = false,
) {
    val url: String get() = "https://$host$path"
}

object CloudRoutes {

    val GROQ = CloudRoute(
        id = "groq",
        name = "Groq",
        company = "Groq",
        host = "api.groq.com",
        path = "/openai/v1/chat/completions",
        model = "openai/gpt-oss-20b",
        keyFrom = "console.groq.com/keys",
        limit = "about 30 questions a minute and 1,000 a day",
    )

    val CEREBRAS = CloudRoute(
        id = "cerebras",
        name = "Cerebras",
        company = "Cerebras",
        host = "api.cerebras.ai",
        path = "/v1/chat/completions",
        model = "gpt-oss-120b",
        keyFrom = "cloud.cerebras.ai",
        limit = "about 30 questions a minute and 14,400 a day",
    )

    val OPENROUTER = CloudRoute(
        id = "openrouter",
        name = "OpenRouter's free models",
        company = "OpenRouter",
        host = "openrouter.ai",
        path = "/api/v1/chat/completions",
        model = "openrouter/free",
        keyFrom = "openrouter.ai/keys",
        limit = "50 questions a day (1,000 after a one-time \$10 top-up); it picks a free model each time",
        askKeepNothing = true,
    )

    /** In the order they are tried. */
    val ALL: List<CloudRoute> = listOf(GROQ, CEREBRAS, OPENROUTER)

    fun byId(id: String): CloudRoute? = ALL.firstOrNull { it.id == id }
}

/** Names that may never be a route, in any host or model. */
object CloudNever {
    val WORDS = listOf("deepseek")

    fun allowed(route: CloudRoute): Boolean = WORDS.none { w ->
        route.host.lowercase().contains(w) || route.model.lowercase().contains(w) ||
            route.id.lowercase().contains(w) || route.name.lowercase().contains(w)
    }
}

/**
 * Questions that stay on the phone because they look like they are about the
 * owner's own private things. A miss on the safe side costs one question that
 * waits for the PC; a miss the other way sends something private, so the list
 * is wide and whole words only.
 */
object CloudPrivacy {

    private val TOPICS: List<Pair<String, List<String>>> = listOf(
        "email" to listOf("email", "emails", "e-mail", "inbox", "my mail", "gmail", "outlook"),
        "files" to listOf("file", "files", "folder", "folders", "document", "documents", "my docs", "attachment", "pdf"),
        "passwords" to listOf(
            "password", "passwords", "passcode", "pin", "login", "log in", "sign in", "credential",
            "credentials", "api key", "token", "2fa", "verification code", "one-time code",
        ),
        "what Atlas remembers" to listOf(
            "remember", "remembered", "memory", "memories", "my facts", "key facts", "about me",
            "do you know me", "what do you know",
        ),
        "your chats" to listOf("my chats", "our chat", "our chats", "chat history", "last conversation", "earlier conversation", "you said earlier"),
        "settings" to listOf("setting", "settings", "my config", "configuration"),
        "your calendar" to listOf("calendar", "my meeting", "my meetings", "my schedule", "appointment", "appointments"),
        "your contacts" to listOf("contact", "contacts", "phone number", "my number", "address book"),
        "your notes" to listOf("my note", "my notes", "my list", "my lists", "journal", "diary"),
        "money" to listOf("bank", "account number", "card number", "credit card", "debit card", "salary", "ssn", "social security"),
        "where you live" to listOf("my address", "home address", "where i live"),
        "your screenshots" to listOf("screenshot", "screenshots", "screen shot", "screen shots"),
        "health" to listOf("diagnosis", "prescription", "medication", "my doctor", "my therapist", "symptom", "symptoms"),
    )

    private val EMAIL_ADDRESS = Regex("[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}")
    private val LONG_NUMBER = Regex("\\d[\\d -]{7,}\\d")
    /** Nine or more digits with phone or card punctuation between them. */
    private val SPLIT_NUMBER = Regex("\\d(?:[ .()/\u2010\u2011-]{0,2}\\d){8,}")
    private val NON_WORD = Regex("[^\\p{L}\\p{N}'@.-]+")
    private val MARKS = Regex("[^\\p{L}\\p{N}]+")
    private val ODD_HYPHENS = Regex("[\u2010\u2011]")

    /**
     * [text] as spaced words, two ways: marks dropped only at the edges of a
     * word ("e-mail." is "e-mail"), and every mark dropped ("my-password").
     */
    private fun spaced(text: String): List<String> {
        val t = text.lowercase().replace('\u2019', '\'').replace(ODD_HYPHENS, "-")
        val edges = t.split(NON_WORD).map { it.trim('\'', '@', '.', '-') }.filter { it.isNotEmpty() }
        return listOf(edges, t.split(MARKS)).map { it.joinToString(" ", " ", " ") }
    }

    /** Why [question] stays on the phone ("email", "passwords" ...), or null when it may go. */
    fun reason(question: String): String? {
        // The crisis check (offline/PhoneCrisis.kt) runs first on every phone
        // path, so this never shows in practice; it is here so the one check
        // before a send can never let such a message go.
        if (com.jarvis.client.offline.PhoneCrisis.crisis(question)) return "how you are feeling"
        if (EMAIL_ADDRESS.containsMatchIn(question)) return "an email address"
        if (LONG_NUMBER.containsMatchIn(question) || SPLIT_NUMBER.containsMatchIn(question)) return "a long number"
        val said = spaced(question)
        for ((why, words) in TOPICS) {
            if (words.any { w -> said.any { it.contains(" $w ") } }) return why
        }
        return null
    }
}

/**
 * The owner's answer on the card, how long a "Yes for this session" lasts, and
 * which services the card named. A yes never reaches a service it did not name.
 */
class CloudGrant(private val clock: () -> Long = System::currentTimeMillis) {

    enum class Answer { ONCE, SESSION, NO }

    private var until = 0L
    private var sessionFor: Set<String> = emptySet()
    private var once: String? = null
    private var onceFor: Set<String> = emptySet()

    /** True while a "Yes for this session" still holds. Never true by itself. */
    val active: Boolean get() = clock() < until

    /** True when a session yes still holds and its card named [route]. */
    fun covers(route: CloudRoute): Boolean = active && route.id in sessionFor

    /** The services (ids) that may get [question]: a session yes's, and "Send once"'s for these words. */
    fun named(question: String): Set<String> =
        (if (active) sessionFor else emptySet()) +
            (if (once == CloudRequest.words(question)) onceFor else emptySet())

    /** "Send once" is used up by the one send it was tapped for. */
    fun spend() { once = null; onceFor = emptySet() }

    /** [routes]: the services the card named. With none, the yes covers none. */
    fun answer(a: Answer, question: String? = null, routes: List<CloudRoute> = emptyList()) {
        val ids = routes.map { it.id }.toSet()
        when (a) {
            Answer.SESSION -> { until = clock() + SESSION_MILLIS; sessionFor = ids }
            Answer.NO -> end()
            Answer.ONCE -> { once = question?.let(CloudRequest::words); onceFor = ids }
        }
    }

    /** Turning the backup off, or a new day of the app, ends the session. */
    fun end() { until = 0L; sessionFor = emptySet(); spend() }

    companion object {
        /** Two hours, the same as Atlas Live's "this session" (PR #2208's SESSION_MINUTES). */
        const val SESSION_MILLIS = 120L * 60 * 1000
    }
}

/** What the one check reads, asked fresh before every send. */
data class CloudState(
    /** The owner's "free cloud" switch. */
    val enabled: Boolean,
    /** The PC's Lockdown, as the phone last heard it. */
    val pcLockdown: Boolean,
    /** The chat is Incognito (temporary). */
    val incognito: Boolean,
    /** The services (ids) the owner's yes named for this question; empty means no yes. */
    val named: Set<String>,
    /** The words hold something read from a screenshot (`ScreenshotStore.carries`). */
    val fromScreenshot: Boolean,
)

/**
 * THE ONE CHECK for the phone's own cloud send. The PC's egress gate cannot be
 * asked (this runs only when the PC is off), so this is the phone's. The
 * constructor is private: [PhoneCloudClient.send] takes a permit, so code that
 * skips [check] does not compile. Anything not clearly allowed is refused.
 */
class CloudPermit private constructor(val route: CloudRoute, val question: String) {

    sealed interface Verdict {
        data class Allowed(val permit: CloudPermit) : Verdict
        data class Refused(val line: String) : Verdict
    }

    companion object {
        fun check(route: CloudRoute, question: String, state: CloudState): Verdict {
            CloudPrivacy.reason(question)?.let { return Verdict.Refused(CloudWords.stays(it)) }
            return when {
                state.fromScreenshot -> Verdict.Refused(CloudWords.SCREENSHOT)
                !state.enabled -> Verdict.Refused(CloudWords.SAID_OFF)
                state.pcLockdown -> Verdict.Refused(CloudWords.LOCKDOWN)
                state.incognito -> Verdict.Refused(CloudWords.INCOGNITO)
                state.named.isEmpty() -> Verdict.Refused(CloudWords.DECLINED)
                route.id !in state.named -> Verdict.Refused(CloudWords.NOT_NAMED)
                !CloudNever.allowed(route) || CloudRoutes.byId(route.id) != route ->
                    Verdict.Refused(CloudWords.NONE_READY)
                else -> Verdict.Allowed(CloudPermit(route, question))
            }
        }
    }
}

/** Which services may be tried now: in order, with a key, not resting, key not refused. */
class CloudRoster(private val clock: () -> Long = System::currentTimeMillis) {

    private val restUntil = mutableMapOf<String, Long>()
    private val refused = mutableSetOf<String>()

    fun usable(hasKey: (CloudRoute) -> Boolean): List<CloudRoute> {
        val now = clock()
        return mayTry(hasKey).filter { (restUntil[it.id] ?: 0L) <= now }
    }

    /**
     * The services a card names: every one that may get the question, in order.
     * One that is resting is named too, because it may be back by the tap.
     * Empty when none could be tried right now.
     */
    fun onCard(hasKey: (CloudRoute) -> Boolean): List<CloudRoute> =
        if (usable(hasKey).isEmpty()) emptyList() else mayTry(hasKey)

    private fun mayTry(hasKey: (CloudRoute) -> Boolean): List<CloudRoute> =
        CloudRoutes.ALL.filter { CloudNever.allowed(it) && hasKey(it) && it.id !in refused }

    /** "Too many", a server error or no answer: rest a minute. */
    fun rest(route: CloudRoute) { restUntil[route.id] = clock() + REST_MILLIS }

    /** The service refused the key: skip it until the owner saves a key again. */
    fun refuse(route: CloudRoute) { refused += route.id }

    /** A new key was saved for [routeId]. */
    fun keySaved(routeId: String) { refused -= routeId; restUntil -= routeId }

    fun isRefused(routeId: String): Boolean = routeId in refused

    companion object {
        const val REST_MILLIS = 60_000L
    }
}

/** The one request body: a fixed line of instructions and the question. Nothing else. */
object CloudRequest {

    const val SYSTEM =
        "You are answering one question for someone whose own assistant is offline. Answer " +
            "briefly and plainly. You know nothing about them."

    const val MAX_TOKENS = 700
    const val MAX_QUESTION_CHARS = 2_000

    /**
     * The exact words that are sent for [question]. The card shows these and
     * [body] sends these, so what is shown and what is sent are the same.
     */
    fun words(question: String): String {
        val cut = question.trim().take(MAX_QUESTION_CHARS)
        // Never half of a two-part character (an emoji) at the cut.
        return (if (cut.lastOrNull()?.isHighSurrogate() == true) cut.dropLast(1) else cut).trim()
    }

    /** True when only the start of [question] fits in one request. */
    fun isCut(question: String): Boolean = words(question) != question.trim()

    fun body(route: CloudRoute, question: String): String = buildJsonObject {
        put("model", route.model)
        put(
            "messages",
            buildJsonArray {
                add(buildJsonObject { put("role", "system"); put("content", SYSTEM) })
                add(buildJsonObject { put("role", "user"); put("content", words(question)) })
            },
        )
        put("max_tokens", MAX_TOKENS)
        put("temperature", 0.6)
        put("stream", false)
        // OpenRouter: only companies that keep nothing, or it refuses the request
        // (openrouter.ai/docs/features/zdr). The PC asks the same.
        if (route.askKeepNothing) put("provider", buildJsonObject { put("zdr", true) })
    }.toString()

    /** What a reply from [route] came to. */
    fun outcome(route: CloudRoute, code: Int, reply: String): CloudOutcome = when {
        code == 401 || code == 403 -> CloudOutcome.KeyRefused
        code == 429 -> CloudOutcome.TooMany
        // OpenRouter answers 404 when no company it has meets the "keep nothing" ask.
        code == 404 && route.askKeepNothing -> CloudOutcome.NoneKeepsNothing
        code !in 200..299 -> CloudOutcome.Failed("HTTP $code")
        else -> parse(reply)?.let { CloudOutcome.Answered(it) } ?: CloudOutcome.Failed("no answer in the reply")
    }

    private val json = Json { ignoreUnknownKeys = true }

    /** The answer's text, or null when the reply has none. */
    fun parse(reply: String): String? = runCatching {
        val root = json.parseToJsonElement(reply).jsonObject
        val choices = root["choices"] as? JsonArray ?: return null
        val message = (choices.firstOrNull() as? JsonObject)?.get("message") as? JsonObject ?: return null
        (message["content"] as? JsonPrimitive)?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }
    }.getOrNull()
}

/** What one try at one service came to. */
sealed interface CloudOutcome {
    data class Answered(val text: String) : CloudOutcome
    /** 429 or "slow down". */
    data object TooMany : CloudOutcome
    /** 401 or 403: the key was refused. */
    data object KeyRefused : CloudOutcome
    /** OpenRouter has no free model right now that keeps nothing. Never asked again without that. */
    data object NoneKeepsNothing : CloudOutcome
    /** Anything else: a server error, no network, no answer in time. */
    data class Failed(val why: String) : CloudOutcome
}

/**
 * Tries the usable services the owner's yes named, in order, for ONE question,
 * asking [CloudPermit] before each, and says which answered. [send] is the network; tests pass a fake.
 */
class PhoneCloudBackup(
    private val roster: CloudRoster,
    private val hasKey: (CloudRoute) -> Boolean,
    private val state: (String) -> CloudState,
    private val send: suspend (CloudPermit) -> CloudOutcome,
) {
    sealed interface Result {
        /** [before]: the services asked first, which may have seen the question too. */
        data class Answered(
            val route: CloudRoute,
            val text: String,
            val before: List<CloudRoute> = emptyList(),
        ) : Result
        data class NoAnswer(val line: String) : Result
    }

    suspend fun answer(question: String): Result {
        CloudPrivacy.reason(question)?.let { return Result.NoAnswer(CloudWords.stays(it)) }
        val routes = roster.usable(hasKey)
        if (routes.isEmpty()) return Result.NoAnswer(CloudWords.NONE_READY)
        val words = CloudRequest.words(question)
        val asked = mutableListOf<CloudRoute>()
        var noneKeepsNothing = false
        for (route in routes) {
            val now = state(words)
            // A service the yes did not name is passed over, never asked.
            if (now.named.isNotEmpty() && route.id !in now.named) continue
            val permit = when (val v = CloudPermit.check(route, words, now)) {
                is CloudPermit.Verdict.Refused -> return Result.NoAnswer(v.line)
                is CloudPermit.Verdict.Allowed -> v.permit
            }
            when (val out = send(permit)) {
                is CloudOutcome.Answered -> return Result.Answered(route, out.text, asked.toList())
                CloudOutcome.TooMany -> roster.rest(route)
                CloudOutcome.KeyRefused -> roster.refuse(route)
                CloudOutcome.NoneKeepsNothing -> { roster.rest(route); noneKeepsNothing = true }
                is CloudOutcome.Failed -> roster.rest(route)
            }
            asked += route
        }
        return Result.NoAnswer(
            when {
                asked.isEmpty() -> CloudWords.NOT_NAMED
                noneKeepsNothing -> CloudWords.NONE_KEEPS_NOTHING
                else -> CloudWords.ALL_FAILED
            },
        )
    }
}

/** The switch, and the first-use choice of which answers first. Both phone-only. */
class PhoneCloudSettings(private val store: com.jarvis.client.localai.LocalAiFlagStore) {

    val enabled: Boolean get() = store.readBoolean(KEY_ENABLED, false)

    /** True: the free cloud is offered before the phone's own model. False (the default): the phone first. */
    val cloudFirst: Boolean get() = store.readBoolean(KEY_CLOUD_FIRST, false)

    /** Whether the owner has answered the first-use question yet. */
    val firstAsked: Boolean get() = store.readBoolean(KEY_FIRST_ASKED, false)

    fun setEnabled(on: Boolean) { store.writeBoolean(KEY_ENABLED, on); bump() }

    /** The PC's Lockdown as last heard, kept so it still holds with the PC off. */
    val pcLockdown: Boolean get() = store.readBoolean(KEY_PC_LOCKDOWN, false)

    fun notePcLockdown(on: Boolean) { store.writeBoolean(KEY_PC_LOCKDOWN, on) }

    fun setCloudFirst(first: Boolean) {
        store.writeBoolean(KEY_CLOUD_FIRST, first)
        store.writeBoolean(KEY_FIRST_ASKED, true)
        bump()
    }

    companion object {
        const val KEY_ENABLED = "cloud_backup"
        const val KEY_CLOUD_FIRST = "cloud_backup_first"
        const val KEY_FIRST_ASKED = "cloud_backup_first_asked"
        const val KEY_PC_LOCKDOWN = "cloud_backup_pc_lockdown"

        private val writes = kotlinx.coroutines.flow.MutableStateFlow(0L)
        val changes: kotlinx.coroutines.flow.StateFlow<Long> = writes

        private fun bump() { writes.value = writes.value + 1 }
    }
}

/** When the card is offered at all. */
object PhoneCloudPolicy {

    /**
     * The card may be offered for a question that just failed because the PC
     * can't be reached: the backup is on, the question is typed text with no
     * picture or file, it is not private, and a service has a key.
     */
    fun offer(
        on: Boolean,
        pcUnreachable: Boolean,
        hasPicture: Boolean,
        hasFile: Boolean,
        question: String,
        anyUsable: Boolean,
        pcLockdown: Boolean,
        incognito: Boolean,
    ): Boolean = on && pcUnreachable && !hasPicture && !hasFile && question.isNotBlank() &&
        CloudPrivacy.reason(question) == null && anyUsable && !pcLockdown && !incognito
}

object CloudWords {

    const val TITLE = "Free cloud when your PC is off"
    const val HELP =
        "When your PC can't be reached, Atlas can send the question you asked, typed or pasted, " +
            "to a free cloud model, after you tap yes on a card (for this question, or for two " +
            "hours if you choose that). Nothing else goes: no memory, key facts, " +
            "earlier messages, files, pictures or settings, and a question that looks private " +
            "stays on this phone. It is not private: the service sees the question, and if one " +
            "doesn't answer, the next one the card names is asked. You make " +
            "each free account and key yourself; Atlas never makes one."
    const val SWITCH = "Offer the free cloud when my PC is off"
    const val SWITCH_ON = "On. A card asks first: for one question, or for two hours."
    const val SWITCH_OFF = "Off. Nothing is sent to any cloud service."
    const val KEYS_TITLE = "Your free keys, tried in this order"
    const val KEY_HINT = "Paste a key"
    const val SAVE = "Save key"
    const val REMOVE = "Remove key"
    const val KEY_SAVED = "Key saved on this phone, encrypted. It goes only to this service."
    const val KEY_NONE = "No key yet."
    const val KEY_REFUSED = "This service refused the key last time. Save a new one to try again."

    fun keyFrom(route: CloudRoute) = "Make a free key at ${route.keyFrom}. Free limit: ${route.limit}."

    const val FIRST_QUESTION = "When your PC can't be reached, which should answer first?"
    const val FIRST_PHONE = "This phone's own model first (my pick)"
    const val FIRST_PHONE_WHY =
        "Private: nothing leaves the phone. The cloud card shows only when the phone can't answer " +
            "(no model, Local AI off, or the phone is too hot)."
    const val FIRST_CLOUD = "The free cloud first"
    const val FIRST_CLOUD_WHY =
        "Usually faster and smarter, but not private: every question still asks you on a card " +
            "first. Saying no lets the phone's model answer instead."
    const val FIRST_CHOSEN_PHONE = "This phone answers first; the cloud is offered after."
    const val FIRST_CHOSEN_CLOUD = "The free cloud is offered first; the phone answers if you say no."

    /** The card: who may get the question, in order, then every word that is sent. */
    fun ask(question: String, routes: List<CloudRoute>): String =
        "Your PC can't be reached. " + card(question, routes)

    /** "Groq, then Cerebras, then OpenRouter". */
    fun names(routes: List<CloudRoute>): String = routes.joinToString(", then ") { it.company }

    fun card(question: String, routes: List<CloudRoute>): String = buildString {
        append("Send just this question to a free cloud service? It goes to ${names(routes)}")
        if (routes.size > 1) {
            append(", stopping at the first that answers. It is not private: each one asked sees these words")
        } else {
            append(". It is not private: ${names(routes)} sees these words")
        }
        append(" and nothing else of yours.")
        if (routes.any { it.askKeepNothing }) append(" $OPENROUTER_PICKS")
        if (CloudRequest.isCut(question)) append(" $CUT")
        append("\n\n\"${CloudRequest.words(question)}\"")
    }

    const val OPENROUTER_PICKS =
        "OpenRouter passes it to a company it picks; Atlas asks it to use only ones that keep nothing."
    const val CUT = "Your question is long, so only the part shown here is sent (2,000 characters)."
    const val SCROLL = "Scroll the box above to read every word."

    const val ONCE = "Send once"
    const val SESSION = "Yes for this session"
    const val NO = "No"

    fun sessionNote(routes: List<CloudRoute>): String =
        "\"Yes for this session\" sends your next questions with no card, to ${names(routes)} only. " +
            "It lasts two hours, or until you turn the free cloud off."

    const val WORKING = "Asking the free cloud…"
    const val WAITING_CARD =
        "Your PC can't be reached. The card above the chat box asks whether to send this " +
            "question to the free cloud."
    const val DECLINED = "Not sent. This question waits for your PC."
    const val LOCKDOWN = "Not sent: Lockdown was on the last time this phone heard from your PC."
    const val INCOGNITO = "Not sent: an Incognito chat never uses the cloud."
    const val NONE_READY = "No free cloud service is ready: add a key in Home, More, Local AI."
    const val NOT_NAMED =
        "Not sent: the services you said yes to aren't ready now. Ask again for a new card."
    const val SCREENSHOT =
        "Not sent: this holds words from a screenshot on this phone, and those never go to a cloud service."
    const val NONE_KEEPS_NOTHING =
        "The free cloud didn't answer. OpenRouter has no free model right now that keeps nothing, so Atlas " +
            "did not use it."
    const val ALL_FAILED =
        "The free cloud services didn't answer just now (busy or out of free questions). Try again in a minute."

    fun stays(why: String): String =
        "This question looks private (it mentions $why), so it stays on this phone and waits for your PC."

    fun answered(route: CloudRoute, before: List<CloudRoute> = emptyList()): String =
        "(Answered by ${route.company}'s free cloud, because your PC can't be reached. Not private: " +
            "${route.company} saw only this question.${alsoSeen(before)})"

    /** Says which services were asked first and did not answer, or nothing. */
    fun alsoSeen(before: List<CloudRoute>): String =
        if (before.isEmpty()) "" else " Asked first, and may have seen it too: ${before.joinToString(", ") { it.company }}."

    const val SAID_ON =
        "The free cloud is on for when your PC is off. Each question asks you on a card first, " +
            "and only the words you typed are sent. It needs a free key: open Home, then More, " +
            "then Local AI."
    const val SAID_OFF = "The free cloud is off. Nothing is sent to any cloud service."

    fun stateLine(on: Boolean): String = if (on) {
        "Yes - the free cloud is on for when your PC is off, and each question asks you first. " +
            "Say \"turn off the free cloud\" to stop it."
    } else {
        "No - the free cloud is off, so nothing is sent to any cloud service. Say \"turn on the " +
            "free cloud\" to have it offered when your PC is off."
    }
}

/** "turn on the free cloud" and friends, as whole sentences (the grammar of LocalAiCommand). */
object CloudBackupCommand {

    enum class Change { ON, OFF, ASK }

    private val NAMES = listOf(
        "the free cloud", "free cloud", "cloud backup", "the cloud backup", "the free cloud backup",
        "free cloud backup", "the phone's cloud backup", "the phones cloud backup",
    )

    private val PHRASES: Map<String, Change> = buildMap {
        for (n in NAMES) {
            put("turn on $n", Change.ON); put("switch on $n", Change.ON); put("enable $n", Change.ON)
            put("turn $n on", Change.ON)
            put("turn off $n", Change.OFF); put("switch off $n", Change.OFF); put("disable $n", Change.OFF)
            put("turn $n off", Change.OFF)
            put("is $n on", Change.ASK); put("is $n off", Change.ASK)
        }
    }

    fun command(text: String?): Change? {
        val said = text.orEmpty().trim().trimEnd('.', '?', '!').trim().lowercase()
            .replace('\u2019', '\'').replace(Regex("\\s+"), " ")
        if (said.isEmpty()) return null
        return PHRASES[said]
    }
}
