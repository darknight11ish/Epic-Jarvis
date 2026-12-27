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
 *    or offline mode was on the last time the phone heard from it, in an
 *    Incognito chat, for a private-looking question, one that says to keep it
 *    here, or without the owner's tap.
 *  - OFF until the owner turns it on ([PhoneCloudSettings]), and each question
 *    asks first on a card: "Send once", "Yes for this session" or "No"
 *    ([CloudGrant]). Nothing is ever sent without one of those taps.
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
    val host: String,
    val path: String,
    val model: String,
    /** Where the owner makes a key, as words (never opened by the app). */
    val keyFrom: String,
    /** The free limits as the service states them, in plain words. */
    val limit: String,
) {
    val url: String get() = "https://$host$path"
}

object CloudRoutes {

    val GROQ = CloudRoute(
        id = "groq",
        name = "Groq",
        host = "api.groq.com",
        path = "/openai/v1/chat/completions",
        model = "openai/gpt-oss-20b",
        keyFrom = "console.groq.com/keys",
        limit = "about 30 questions a minute and 1,000 a day",
    )

    val CEREBRAS = CloudRoute(
        id = "cerebras",
        name = "Cerebras",
        host = "api.cerebras.ai",
        path = "/v1/chat/completions",
        model = "gpt-oss-120b",
        keyFrom = "cloud.cerebras.ai",
        limit = "about 30 questions a minute and 14,400 a day",
    )

    val OPENROUTER = CloudRoute(
        id = "openrouter",
        name = "OpenRouter's free models",
        host = "openrouter.ai",
        path = "/api/v1/chat/completions",
        model = "openrouter/free",
        keyFrom = "openrouter.ai/keys",
        limit = "50 questions a day (1,000 after a one-time \$10 top-up); it picks a free model each time",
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
        "health" to listOf("diagnosis", "prescription", "medication", "my doctor", "my therapist", "symptom", "symptoms"),
    )

    /**
     * The PC router's health, family, money and life topics
     * (`jarvis_router._PRIVATE_TERMS`), so the phone keeps what the PC would
     * keep (2026-12-27: it kept far less, so "I am pregnant" or "my boss"
     * could go out under a "yes for this session" without a card). Matched
     * against the question itself, not the word-spaced form.
     */
    private val PATTERNS: List<Pair<String, Regex>> = listOf(
        "health" to
            """\b(?:diabet\w*|insulin|cholesterol|blood (?:pressure|sugar|tests?|results?|work)|hypertension|hiv|stds|stis|herpes|hepatitis|cancer\w*|tumou?rs?|chemo\w*|asthma\w*|epilep\w*|dementia|alzheimer\w*|parkinson'?s|migraines?|heart (?:attack|condition|disease|failure)|pregnan\w*|miscarr\w*|abortion\w*|ivf|fertility|infertil\w*|contracepti\w*|birth control|menopaus\w*|menstrua\w*|biopsy|medical|medications?|medicines?|pills|antidepressants?|hospitals?)\b|\b\d+(?:\.\d+)?\s?mg\b|\b(?:my|our)\s+(?:[\w'-]+\s+)?(?:doctor|gp|dentist|psychiatrist|psychologist|nurse|surgeon|diagnos(?:is|es))\b""",
        "a medicine" to
            """\b(?:sertraline|zoloft|fluoxetine|prozac|citalopram|escitalopram|lexapro|paroxetine|venlafaxine|duloxetine|cymbalta|mirtazapine|bupropion|wellbutrin|quetiapine|alprazolam|xanax|diazepam|valium|lorazepam|ativan|clonazepam|adderall|ritalin|vyvanse|metformin|ozempic|wegovy|semaglutide|mounjaro|statins?|lisinopril|levothyroxine|warfarin|gabapentin|oxycodone|hydrocodone|codeine|tramadol|morphine|fentanyl|opioids?|methadone|suboxone)\b""",
        "mental health" to
            """\b(?:depress\w*|anxiet\w*|panic attack\w*|therap\w*|self[- ]harm\w*|suicid\w*|mental (?:health|illness)|psychiatr\w*|counsell?ing|adhd|autis\w*|ocd|ptsd|trauma|schizo\w*|eating disorder\w*|anorexi\w*|bulimi\w*|addictions?|rehab|alcoholi\w*|lonel\w+|grie(?:f|ving|ve)|bereave\w*|heartbroken|ashamed|humiliat\w*)\b|\bfeel(?:s|ing)? (?:so |really |very )?(?:empty|numb|worthless|hopeless|alone|sad|miserable|overwhelmed|stressed|scared)\b|\bcan'?t (?:cope|go on)\b|\bget(?:ting)? out of bed\b""",
        "your own people" to
            """\b(?:my|our)\s+(?:[\w'-]+\s+)?(?:son|daughter|child|children|kids?|wife|husband|girlfriend|boyfriend|fianc[eé]e?|boss|coworkers?|colleagues?|landlord|teacher)\b|\b(?:divorc\w*|custody|cheating on|affair with|having an affair|bully\w*)\b""",
        "money" to
            """\b(?:tax(?:es)?|tax return|financ\w*|invoic\w*|bankrupt\w*|in debt|laid off|made redundant|unemployed|evict\w*|foreclos\w*|repossess\w*|debt collectors?|bailiffs?|iban|routing number|sort code|cvv|payslip)\b|\b(?:got|been|being) fired\b|\b(?:lost|losing|quit|quitting) my job\b|\b(?:i|we)\s+(?:only\s+|still\s+)?(?:earn|owe)\b|\b(?:i|we)\s+(?:make|get)\s+[£$€]?\d[\d,.]*k?\s+(?:a|per)\s+(?:week|month|year|hour)\b|\b(?:my|our)\s+(?:(?!technical\b)[\w'-]+\s+)?(?:debts?|overdraft|mortgage|loans?|rent|wages?|pay ?check|savings|pension|income)\b|\bcan(?:not|'t)\s+(?:cover|afford|pay|make)\s+(?:the\s+|my\s+|our\s+)?(?:rent|mortgage|bills?)\b""",
        "the law" to
            """\b(?:arrested|charged with|convict(?:ed|ion)|criminal record|(?:drunk|drink)[- ]driving|dui|in (?:jail|prison)|probation|lawsuit)\b""",
        "who you are" to
            """\b(?:i|i'm|im)\b[^.?!\n]{0,20}?\b(?:gay|lesbian|bisexual|transgender|trans|queer|asexual|non-?binary)\b|\b(?:coming|come|came) out (?:to|as)\b|\bmy sexuality\b|\b(?:my|our)\s+(?:religion|faith|politics|vote)\b|\bi\s+(?:\w+ly\s+)?(?:vote|voted)\b""",
        "where you live or an ID" to
            """\b\d{1,5}[a-z]?\s+[a-z'-]{2,}\s+(?:lane|street|road|avenue|crescent|terrace)\b|\b(?:passport|driver'?s licen[cs]e|national insurance|my social (?:is|number)|(?:my|our) address)\b""",
        "something private" to
            """\b(?:confidential|only i know|nobody (?:else )?knows|(?:don'?t|do not) tell (?:anyone|anybody))\b""",
    ).map { (why, p) -> why to Regex(p) }

    private val EMAIL_ADDRESS = Regex("[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}")
    private val LONG_NUMBER = Regex("\\d[\\d -]{7,}\\d")
    private val NON_WORD = Regex("[^\\p{L}\\p{N}'@.-]+")

    /** Why [question] stays on the phone ("email", "passwords" ...), or null when it may go. */
    fun reason(question: String): String? {
        // The crisis check (offline/PhoneCrisis.kt) runs first on every phone
        // path, so this never shows in practice; it is here so the one check
        // before a send can never let such a message go.
        if (com.jarvis.client.offline.PhoneCrisis.crisis(question)) return "how you are feeling"
        if (EMAIL_ADDRESS.containsMatchIn(question)) return "an email address"
        if (LONG_NUMBER.containsMatchIn(question)) return "a long number"
        val lower = question.lowercase().replace('\u2019', '\'')
        val said = " " + lower.replace(NON_WORD, " ").trim() + " "
        for ((why, words) in TOPICS) {
            if (words.any { said.contains(" $it ") }) return why
        }
        for ((why, pattern) in PATTERNS) {
            if (pattern.containsMatchIn(lower)) return why
        }
        return null
    }
}

/**
 * "Keep this local", "don't use the cloud": the owner's own no, said in the
 * question (the PC's `jarvis_router.keep_local_request`, 2026-12-27). Such a
 * question is never offered or sent, and it ends a "Yes for this session".
 */
object CloudKeepLocal {
    private const val CLOUD =
        "(?:(?:the |a |any |your )?(?:cloud(?:\\s+(?:ai|model|brain|help|service))?|deepseek|openai|chat\\s?gpt|online ai))"
    private const val LEAD = "(?:(?:please|and|so|then|ok|okay|now|just|also|hey atlas|atlas|can you|could you|would you|will you)[\\s,]+)*"
    private const val TAIL =
        "(?:\\s+(?:for (?:this|it|that)(?: one| question| chat| conversation)?|(?:in|for) (?:this|the) (?:chat|conversation)|for anything|this time|from now on|ever|at all|please|here|to answer(?: this| it| that)?))*"
    private const val START = "(?:^|[.?!,;:\\n(\"]|\\s[-\u2013\u2014]\\s)\\s*"
    private const val END = "\\s*(?=$|[.?!,;:\\n)\"]|[-\u2013\u2014]\\s)"
    private val PHRASES = listOf(
        "(?:don'?t|do not|never)\\s+(?:ever\\s+)?(?:use|ask|contact|call)\\s+$CLOUD",
        "(?:don'?t|do not|never)\\s+(?:ever\\s+)?(?:send|share|forward|upload)\\s+(?:this|that|it|anything)\\s+" +
            "(?:(?:to|with)\\s+$CLOUD|anywhere|to anyone|out|online|off (?:my|this|the) (?:pc|computer|phone))",
        "keep\\s+(?:this|it|that|everything)(?:\\s+(?:one|question|chat|conversation))?\\s+" +
            "(?:local|offline|off (?:the )?cloud|private|on (?:my|this|the) (?:pc|computer|phone))(?:\\s+only)?",
        "(?:answer|do|explain|handle|solve)(?:\\s+(?:this|it|that|me)(?:\\s+one)?)?\\s+" +
            "(?:locally|offline|on (?:my|this|the) (?:pc|computer|phone)(?:\\s+only)?|without (?:using |sending (?:it |this )?to )?$CLOUD)",
        "(?:local(?:ly)?|offline|on[- ]device|on (?:my|this) phone)\\s+only",
        "keep it local",
        "no cloud(?:\\s+(?:ai|for (?:this|it|that)(?: one)?))?",
        "without (?:using |sending (?:it |this )?to )?$CLOUD",
        "(?:explain|write|draft|list|compare|solve|work out|summari[sz]e|help me|tell me|give me)\\b" +
            "(?:(?!\\b(?:how|that|which)\\b)[^.?!\\n]){0,200}?\\swithout (?:using |sending (?:it |this )?to )?$CLOUD",
    ).map { Regex("$START$LEAD(?:$it)$TAIL$END") }

    fun asked(question: String): Boolean {
        val lower = question.lowercase().replace('\u2019', '\'')
        return PHRASES.any { it.containsMatchIn(lower) }
    }
}

/**
 * Names and contact details in a question (2026-12-27), the same rules as the
 * PC's `jarvis_cloud_check.find_private`. A question with one is never sent on
 * a "Yes for this session": each one is asked about on its own. It will miss
 * some names; the card still shows every word.
 */
object CloudPrivate {
    private val FIRST_NAMES: Set<String> = (
        "aaron abdul abigail adam adrian ahmed aidan aisha alan albert alejandro alex alexander " +
        "alexis alice alicia alison allan allison amanda amber amelia amir amy ana andrea andrew " +
        "angela anita ann anna anne annie anthony antonio aria ariana arthur ashley ashok audrey " +
        "austin ava barbara beatriz becky ben benjamin beth betty beverly bianca blake bob bobby " +
        "brandon brenda brian brianna bridget brittany brooke bruce bryan caleb cameron camila carl " +
        "carla carlos carmen carol caroline carrie casey catherine cathy cecilia charles charlie " +
        "charlotte chelsea chen cheryl chloe chris christian christina christine christopher cindy " +
        "claire clara claudia cody colin connor courtney craig cristina crystal cynthia daisy dakota " +
        "dana daniel daniela danielle darren dave david deborah debra delia denise dennis derek diana " +
        "diane diego dolores dominic don donald donna dora dorothy doug douglas dustin dylan eddie " +
        "edgar edward eileen elaine eleanor elena eli elijah elisa elizabeth ella ellen ellie elliot " +
        "emily emma enrique eric erica erik erin ernest esther ethan eugene eva evan evelyn fatima " +
        "felicia felix fernando fiona florence frances francesca francisco frederick gabriel gabriela " +
        "gail gary gavin gemma geoffrey george gerald gina gloria gordon graham grant greg gregory " +
        "gwen hailey hannah harold harper harriet harry hassan hayden hazel heather heidi helen henry " +
        "holly howard hugh hunter ian ibrahim imani imran irene isaac isabel isabella isaiah ivan " +
        "jack jackie jackson jacob jacqueline jade jake james jamie jan jane janet janice jared " +
        "jasmine jason javier jay jayden jean jeff jeffrey jenna jennifer jenny jeremy jerome jerry " +
        "jesse jessica jesus jill jim jimmy joan joanna jocelyn jodie joe joel joey john johnny jon " +
        "jonathan jordan jorge jose joseph josephine josh joshua juan juanita judith judy julia " +
        "julian juliana julie julio justin kaitlyn kara karen karina kate katelyn katherine kathleen " +
        "kathryn kathy katie katrina kayla keith kelly kelsey ken kendra kenneth kevin kim kimberly " +
        "kirsten krista kristen kristin kristina kyle lacey lara larry latoya laura lauren lawrence " +
        "leah lee leo leon leonard leslie levi liam lila lillian lily linda lindsay lisa liz logan " +
        "lois lorena lori lorraine louis louise lucas lucia lucille lucy luis luke lydia lynn mabel " +
        "mackenzie maddie madeline madison maggie malcolm mandy manuel marc marcia marco marcus " +
        "margaret margarita maria mariah marie marilyn mario marisa marissa marjorie marlene marsha " +
        "martha martin marvin mary mason mateo matilda matt matthew maureen maurice maxine maya megan " +
        "meghan melanie melinda melissa melody mercedes meredith mia michael michaela michelle miguel " +
        "mikayla mike mila mildred miles miranda miriam misty mitchell mohamed mohammed molly mona " +
        "monica morgan muhammad murray nadia nancy naomi natalia natalie natasha nathan nathaniel " +
        "neil nelson nia nicholas nick nicole nikki nina noah noel nora norma norman olga oliver " +
        "olivia omar oscar owen paige pam pamela paola parker pat patricia patrick paul paula pauline " +
        "pedro peggy penny perry peter philip phillip phoebe phyllis pippa preston priya quentin " +
        "quinn rachel rafael raj ralph ramon randall randy raquel raul ray raymond reba rebecca reed " +
        "reese regina renee reuben rex rhonda ricardo richard rick ricky rita rob robert roberta " +
        "roberto robin rochelle rodney rodrigo roger roland roman ron ronald rosa rosalie rosemary " +
        "ross rowan roxanne roy ruben ruby rudy russell ruth ryan sabrina sadie sally salma sam " +
        "samantha samir samuel sandra sandy sanjay santiago sara sarah sasha savannah scarlett scott " +
        "sean sebastian selena serena sergio seth shane shannon shari sharon shaun shawn sheila " +
        "shelby shelly sheri sherry shirley sidney sierra silvia simon sofia sonia sonya sophia " +
        "sophie spencer stacey stacy stanley stefan stella stephanie stephen sterling steve steven " +
        "stuart sue summer susan suzanne sydney sylvia tabitha tamara tami tammy tanisha tanya tara " +
        "tasha taylor ted teresa teri terrance terrence terri terry tess tessa thelma theodore " +
        "theresa thomas tiffany tim timothy tina toby todd tom tommy toni tony tonya tracey traci " +
        "tracy travis trent trevor tricia trisha tristan troy tucker tyler tyrone ursula valentina " +
        "valerie vanessa vera vernon veronica vicki vickie vicky victor victoria vince vincent violet " +
        "virginia vivian wade walter wanda warren wayne wendy wesley whitney wilbur wiley william " +
        "willie willow wilma winifred winston wyatt xavier ximena yasmin yolanda yusuf yvette yvonne " +
        "zachary zack zane zara zoe zoey"
        ).split(' ').filter { it.isNotEmpty() }.toSet()

    private const val NAME = "[A-Z][a-z]+(?:['-][A-Z]?[a-z]+)?"
    private val CONTACT = listOf(
        Regex("""[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}"""),
        Regex("""(?<![\w.])\+?\d(?:[\s().-]{0,2}\d){8,}(?!\w)"""),
        Regex("""(?<![\w.$£€-])\d{3}[-.]\d{4}(?![\w.-]*\d)"""),
        Regex(
            """\b\d{1,5}[A-Za-z]?\s+(?:[A-Za-z][A-Za-z'-]*\s+){1,3}(?:street|st|avenue|ave|road|rd|lane|ln|drive|dr|boulevard|blvd|court|ct|way|place|pl|terrace|close|crescent|parkway|pkwy|highway|hwy)\b""",
            RegexOption.IGNORE_CASE,
        ),
        Regex("""\b[A-Z]{1,2}\d[A-Z\d]?\s+\d[A-Z]{2}\b"""),
    )
    private val TITLED = Regex("""\b(?:Mr|Mrs|Ms|Miss|Mx|Dr|Prof)\.?\s+$NAME""")
    private val RELATION = Regex(
        "\\b(?i:my|our|his|her|their)\\s+(?:(?i:new|old|former|ex)\\s+)?(?i:son|daughter|child|kid|wife|husband|" +
            "partner|girlfriend|boyfriend|fiance|fiancee|mum|mom|dad|mother|father|sister|brother|aunt|uncle|" +
            "cousin|niece|nephew|grandma|grandpa|grandmother|grandfather|friend|neighbou?r|boss|manager|" +
            "colleague|coworker|assistant|client|customer|tenant|landlord|doctor|dentist|teacher|student|" +
            "roommate|flatmate|nanny|babysitter)(?:'s)?,?\\s+" + NAME,
    )
    private val WORD = Regex("""\b$NAME\b""")

    /** True when [question] holds a name or a contact detail. */
    fun found(question: String): Boolean =
        CONTACT.any { it.containsMatchIn(question) } || TITLED.containsMatchIn(question) ||
            RELATION.containsMatchIn(question) ||
            WORD.findAll(question).any { it.value.lowercase() in FIRST_NAMES }
}

/**
 * The owner's never-send list (the PC's `jarvis_cloud_kinds.never_hit`), as
 * this phone last heard it: whole words, capitals and accents aside.
 */
object CloudNeverList {
    private fun fold(text: String): String =
        java.text.Normalizer.normalize(text, java.text.Normalizer.Form.NFKD)
            .replace(Regex("\\p{Mn}+"), "").lowercase().split(Regex("\\s+"))
            .filter { it.isNotEmpty() }.joinToString(" ")

    fun hit(question: String, words: List<String>): String? {
        val said = fold(question)
        return words.firstOrNull { w ->
            val f = fold(w)
            f.isNotEmpty() && Regex("(?<![\\p{L}\\p{N}_])" + Regex.escape(f) + "(?![\\p{L}\\p{N}_])")
                .containsMatchIn(said)
        }
    }
}

/** The owner's answer on the card, and how long a "Yes for this session" lasts. */
class CloudGrant(private val clock: () -> Long = System::currentTimeMillis) {

    enum class Answer { ONCE, SESSION, NO }

    private var until = 0L
    private var once: String? = null

    /** True while a "Yes for this session" still holds. Never true by itself. */
    val active: Boolean get() = clock() < until

    /** True when the owner's tap covers [question]: a session yes, or "Send once" for these words. */
    fun allows(question: String): Boolean =
        once == question || (active && !CloudPrivate.found(question))

    /** "Send once" is used up by the one send it was tapped for. */
    fun spend() { once = null }

    fun answer(a: Answer, question: String? = null) {
        when (a) {
            Answer.SESSION -> until = clock() + SESSION_MILLIS
            Answer.NO -> { until = 0L; once = null }
            Answer.ONCE -> once = question
        }
    }

    /** Turning the backup off, or a new day of the app, ends the session. */
    fun end() { until = 0L; once = null }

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
    /** The owner's tap covers this question ([CloudGrant.allows]). */
    val granted: Boolean,
    /** The PC's offline mode (Atlas stops using the internet), as last heard. */
    val pcOffline: Boolean = false,
    /** The never-send list as last heard from the PC; null: it cannot be read. */
    val neverSend: List<String>? = emptyList(),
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
            if (CloudKeepLocal.asked(question)) return Verdict.Refused(CloudWords.KEPT_HERE)
            CloudPrivacy.reason(question)?.let { return Verdict.Refused(CloudWords.stays(it)) }
            val never = state.neverSend ?: return Verdict.Refused(CloudWords.NEVER_UNREADABLE)
            if (CloudNeverList.hit(question, never) != null) return Verdict.Refused(CloudWords.ON_NEVER_LIST)
            return when {
                !state.enabled -> Verdict.Refused(CloudWords.SAID_OFF)
                state.pcLockdown -> Verdict.Refused(CloudWords.LOCKDOWN)
                state.pcOffline -> Verdict.Refused(CloudWords.PC_OFFLINE)
                state.incognito -> Verdict.Refused(CloudWords.INCOGNITO)
                !state.granted -> Verdict.Refused(CloudWords.DECLINED)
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
        return CloudRoutes.ALL.filter {
            CloudNever.allowed(it) && hasKey(it) && it.id !in refused && (restUntil[it.id] ?: 0L) <= now
        }
    }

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

    fun body(route: CloudRoute, question: String): String = buildJsonObject {
        put("model", route.model)
        put(
            "messages",
            buildJsonArray {
                add(buildJsonObject { put("role", "system"); put("content", SYSTEM) })
                add(buildJsonObject { put("role", "user"); put("content", question.take(MAX_QUESTION_CHARS)) })
            },
        )
        put("max_tokens", MAX_TOKENS)
        put("temperature", 0.6)
        put("stream", false)
    }.toString()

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
    /** Anything else: a server error, no network, no answer in time. */
    data class Failed(val why: String) : CloudOutcome
}

/**
 * Tries the usable services in order for ONE question, asking [CloudPermit]
 * before each, and says which answered. [send] is the network; tests pass a fake.
 */
class PhoneCloudBackup(
    private val roster: CloudRoster,
    private val hasKey: (CloudRoute) -> Boolean,
    private val state: (String) -> CloudState,
    private val send: suspend (CloudPermit) -> CloudOutcome,
) {
    sealed interface Result {
        data class Answered(val route: CloudRoute, val text: String) : Result
        data class NoAnswer(val line: String) : Result
    }

    suspend fun answer(question: String): Result {
        CloudPrivacy.reason(question)?.let { return Result.NoAnswer(CloudWords.stays(it)) }
        val routes = roster.usable(hasKey)
        if (routes.isEmpty()) return Result.NoAnswer(CloudWords.NONE_READY)
        for (route in routes) {
            val permit = when (val v = CloudPermit.check(route, question, state(question))) {
                is CloudPermit.Verdict.Refused -> return Result.NoAnswer(v.line)
                is CloudPermit.Verdict.Allowed -> v.permit
            }
            when (val out = send(permit)) {
                is CloudOutcome.Answered -> return Result.Answered(route, out.text)
                CloudOutcome.TooMany -> roster.rest(route)
                CloudOutcome.KeyRefused -> roster.refuse(route)
                is CloudOutcome.Failed -> roster.rest(route)
            }
        }
        return Result.NoAnswer(CloudWords.ALL_FAILED)
    }
}

/**
 * The phone's own lines in the cloud log (2026-12-27): when the free cloud was
 * asked with no PC. Time, company and whether it went; never a word.
 */
object PhoneCloudLog {
    const val KEEP = 30

    data class Entry(val at: Long, val company: String, val answered: Boolean)

    fun add(list: List<Entry>, entry: Entry): List<Entry> = (list + entry).takeLast(KEEP)

    /** "14:05 - sent to Google, free" - [clock] formats the time. */
    fun line(entry: Entry, clock: (Long) -> String): String =
        "${clock(entry.at)} - sent to ${entry.company}" +
            if (entry.answered) ", free" else " (no answer), free"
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
        pcOffline: Boolean = false,
    ): Boolean = on && pcUnreachable && !hasPicture && !hasFile && question.isNotBlank() &&
        !CloudKeepLocal.asked(question) && CloudPrivacy.reason(question) == null && anyUsable &&
        !pcLockdown && !pcOffline && !incognito
}

object CloudWords {

    const val TITLE = "Free cloud when your PC is off"
    const val HELP =
        "When your PC can't be reached, Atlas can send just the question you typed to a free " +
            "cloud model, after you tap yes on a card. Nothing else goes: no memory, key facts, " +
            "earlier messages, files, pictures or settings, and a question that looks private " +
            "stays on this phone. It is not private: the service sees the question. You make " +
            "each free account and key yourself; Atlas never makes one."
    const val SWITCH = "Offer the free cloud when my PC is off"
    const val SWITCH_ON = "On. Each question asks you first."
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

    fun ask(question: String, route: CloudRoute): String =
        "Your PC can't be reached. Send just this question to ${route.name}'s free cloud? " +
            "It is not private: ${route.name} sees these words and nothing else.\n\n\"${question.take(CloudRequest.MAX_QUESTION_CHARS)}\""

    const val ONCE = "Send once"
    const val SESSION = "Yes for this session"
    const val NO = "No"
    const val SESSION_NOTE = "\"Yes for this session\" lasts two hours, or until you turn the free cloud off."

    const val WORKING = "Asking the free cloud…"
    const val WAITING_CARD =
        "Your PC can't be reached. The card above the chat box asks whether to send this " +
            "question to the free cloud."
    const val DECLINED = "Not sent. This question waits for your PC."
    const val LOCKDOWN = "Not sent: Lockdown was on the last time this phone heard from your PC."
    const val INCOGNITO = "Not sent: an Incognito chat never uses the cloud."
    const val PC_OFFLINE = "Not sent: offline mode was on the last time this phone heard from your PC."
    const val KEPT_HERE = "Not sent: you asked to keep this off the cloud. It waits for your PC."
    const val ON_NEVER_LIST = "Not sent: it has a word from your never-send list. It waits for your PC."
    const val NEVER_UNREADABLE = "Not sent: your never-send list could not be read on this phone."
    const val NONE_READY = "No free cloud service is ready: add a key in Home, More, Local AI."
    const val ALL_FAILED =
        "The free cloud services didn't answer just now (busy or out of free questions). Try again in a minute."

    fun stays(why: String): String =
        "This question looks private (it mentions $why), so it stays on this phone and waits for your PC."

    fun answered(route: CloudRoute): String =
        "(Answered by ${route.name}'s free cloud, because your PC can't be reached. Not private: " +
            "${route.name} saw only this question.)"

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
