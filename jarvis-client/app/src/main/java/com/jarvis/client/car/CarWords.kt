package com.jarvis.client.car

/**
 * Which typed sentences are about the car. Fixed rules, no model, and only
 * whole sentences that name the car or its battery: "how much battery does my
 * phone have" must never be taken for the car.
 */
object CarWords {

    sealed interface Ask {
        /** [readings] in the order to say them; [volts12] and [codes] as named. */
        data class Read(
            val readings: List<CarObd.Reading> = emptyList(),
            val volts12: Boolean = false,
            val codes: Boolean = false,
        ) : Ask

        data object Off : Ask
        data object On : Ask
    }

    private val EVERYTHING = Ask.Read(CarObd.Reading.entries, volts12 = true, codes = true)

    private const val CAR = "(?:car|bolt|ev)(?:'s)?"
    private const val MY = "(?:my|the) "

    private val OFF = Regex(
        "(?:turn|switch) off $MY(?:car|obd) (?:reader|plug|scanner)" +
            "|(?:turn|switch) $MY(?:car|obd) (?:reader|plug|scanner) off" +
            "|(?:disable|disconnect|stop) $MY(?:car|obd) (?:reader|plug|scanner)",
    )
    private val ON = Regex(
        "(?:turn|switch) on $MY(?:car|obd) (?:reader|plug|scanner)" +
            "|(?:turn|switch) $MY(?:car|obd) (?:reader|plug|scanner) on" +
            "|enable $MY(?:car|obd) (?:reader|plug|scanner)",
    )
    private val ALL = Regex(
        "(?:check|scan|read) $MY$CAR(?: stats| status)?" +
            "|(?:show me |give me |what are )?$MY$CAR (?:stats|status)" +
            "|how is $MY$CAR(?: doing)?",
    )
    private val CODES = Regex(
        "(?:any|does $MY$CAR have(?: any)?|(?:what are |read |check )$MY)?" +
            " ?(?:$CAR )?(?:warning|error|trouble|check engine) codes?(?: (?:on|in) $MY$CAR)?",
    )
    private val CHARGE = Regex(
        "(?:how much (?:charge|battery) (?:does $MY$CAR have|is (?:left )?in $MY$CAR)(?: left)?)" +
            "|(?:what is |check )?$MY$CAR (?:battery|charge)(?: level| percentage)?",
    )
    private val HEALTH = Regex(
        "(?:how is |what is |check )?$MY$CAR battery (?:health|capacity)" +
            "|how healthy is $MY$CAR battery",
    )
    private val TEMPERATURE = Regex(
        "(?:how (?:hot|warm|cold) is $MY$CAR battery)|(?:what is |check )?$MY$CAR battery temp(?:erature)?",
    )
    private val VOLTS12 = Regex(
        "(?:how is |what is |check )?$MY$CAR (?:12|twelve)[ -]?volt(?: battery)?(?: voltage)?",
    )

    fun parse(sentence: String?): Ask? {
        val s = clean(sentence ?: return null)
        // "car codes" alone says which car codes; "error codes" alone could be anything.
        val namesCar = Regex("\\b$CAR\\b").containsMatchIn(s)
        return when {
            OFF.matches(s) -> Ask.Off
            ON.matches(s) -> Ask.On
            namesCar && CODES.matches(s) -> Ask.Read(codes = true)
            HEALTH.matches(s) -> Ask.Read(listOf(CarObd.Reading.CAPACITY))
            TEMPERATURE.matches(s) -> Ask.Read(listOf(CarObd.Reading.COOLANT))
            VOLTS12.matches(s) -> Ask.Read(volts12 = true)
            CHARGE.matches(s) -> Ask.Read(listOf(CarObd.Reading.CHARGE))
            ALL.matches(s) -> EVERYTHING
            else -> null
        }
    }

    private fun clean(sentence: String): String = sentence.lowercase(java.util.Locale.ROOT)
        .replace('’', '\'')
        .replace("what's", "what is")
        .replace("how's", "how is")
        .replace(Regex("[?.!,]"), " ")
        .replace(Regex("\\s+"), " ")
        .trim()
        .removePrefix("hey atlas ")
        .removePrefix("atlas ")
        .removeSuffix(" please")
}
