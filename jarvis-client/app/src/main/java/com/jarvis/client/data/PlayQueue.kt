package com.jarvis.client.data

/**
 * "Play this video, then that song, then pause 5 minutes" - the phone's half of
 * the play queue (the owner's ask, 2026-12-27), with no Android in this file.
 *
 * The phone plays its own queue, with or without the PC. The PC has the same
 * reader for its own queue (backend/jarvis_play_queue.py), and
 * contract/play-queue-cases.json is the table both must answer the same way.
 *
 * GENERIC ON PURPOSE (the owner, the same day: a simple app should not need its
 * own integration): [service.PlayQueuePhone] starts each thing with Android's
 * ordinary "play this" requests and watches Android's ordinary media controls
 * to know when it ended. Nothing here is written for one app.
 */
object PlayQueue {

    const val MAX_ITEMS = 20
    const val MAX_QUERY = 120

    /** Longer than this is a paste, not a queue. */
    const val MAX_SENTENCE = 1500
    const val MAX_WAIT_S = 4 * 3600
    const val MAX_AGE_S = 6 * 3600
    const val START_GRACE_S = 20.0
    const val ADVERT_MAX_S = 65.0
    const val MAX_ADVERTS = 3
    const val NEAR_END_S = 2.5
    const val GONE_S = 5.0

    val KNOWN_APPS = listOf("youtube music", "youtube", "tidal", "spotify")

    private val aliases = mapOf(
        "yt music" to "youtube music",
        "you tube music" to "youtube music",
        "youtube-music" to "youtube music",
        "you tube" to "youtube",
    )

    data class Item(
        val play: Boolean,
        /** Lower-case app name, "" when none was named. */
        val app: String = "",
        val query: String = "",
        val link: String = "",
        val video: Boolean = false,
        val seconds: Int = 0,
    ) {
        fun words(): String {
            if (!play) return "pause for ${saySeconds(seconds)}"
            val what = link.ifEmpty { "“$query”" }
            return if (app.isEmpty()) what else "$what on ${appName(app)}"
        }
    }

    fun appName(app: String): String = when (app) {
        "youtube" -> "YouTube"
        "youtube music" -> "YouTube Music"
        else -> app.split(' ').joinToString(" ") { w -> w.replaceFirstChar { it.uppercase() } }
    }

    fun saySeconds(n: Int): String {
        for ((size, word) in listOf(3600 to "hour", 60 to "minute", 1 to "second")) {
            if (n >= size && n % size == 0) {
                val k = n / size
                return "$k $word${if (k == 1) "" else "s"}"
            }
        }
        return "$n seconds"
    }

    // ------------------------------------------------- reading a sentence ----

    private val numbers = mapOf(
        "a" to 1, "an" to 1, "one" to 1, "two" to 2, "three" to 3, "four" to 4, "five" to 5,
        "six" to 6, "seven" to 7, "eight" to 8, "nine" to 9, "ten" to 10, "fifteen" to 15,
        "twenty" to 20, "thirty" to 30, "forty" to 40, "forty five" to 45, "forty-five" to 45,
        "sixty" to 60,
    )
    private val units = mapOf("second" to 1, "sec" to 1, "minute" to 60, "min" to 60, "hour" to 3600, "hr" to 3600)
    private val num = "(?:\\d{1,4}|" + numbers.keys.sortedByDescending { it.length }.joinToString("|") + ")"
    private val dur = "(half an hour|$num[\\s-]*(?:second|sec|minute|min|hour|hr)s?)"

    private fun re(p: String) = Regex(p, RegexOption.IGNORE_CASE)

    private val waitRe = re(
        "(?:and )?(?:" +
            "(?:pause|wait|stop|break|rest)(?: the (?:music|queue))?(?: for)? $dur(?: break| pause)?|" +
            "(?:take |have )?(?:a )?$dur[\\s-](?:break|pause)|" +
            "(?:take|have) a (?:break|pause) (?:for |of )$dur)",
    )
    private val durationRe = re("($num)[\\s-]*(second|sec|minute|min|hour|hr)s?")
    private val lead = re(
        "^(?:(?:hey|ok|okay)[ ,]+atlas[ ,:]+|atlas[,:] +)?" +
            "(?:(?:can|could|would|will) you +|please +|i(?:'d| would) like you to +|i want you to +)*",
    )
    private val intro = re(
        "^(?:set up|make|start|create|queue up|queue)(?: a| this| the)?(?: play)? queue(?: of| with)? *[:,-] *",
    )
    private val tail = re("(?:[ ,]+(?:please|for me|thanks|thank you))+$")
    private val targetEnd = re("[ ,]+on (?:my |the )?(phone|pc|computer|desktop|laptop)$")
    private val targetStart = re("^on (?:my |the )?(phone|pc|computer|desktop|laptop)[ ,]+")
    private val split = re(
        "(?:\\s*[,.;]\\s*|\\s+)(?:and\\s+after\\s+that|and\\s+then|then|after\\s+that|afterwards|followed\\s+by)\\b[ ,]*",
    )
    private val verb = re("^(?:and )?(?:play|watch|listen to|put on|queue up|queue)(?: me)? +")
    private val bareVerb = re("(?:and )?(?:play|watch|listen to|put on|queue up|queue)")
    private val background = re(" *\\b(?:in the background|in background|with the screen off)\\b")
    private val linkRe = re(
        "(?:https?://|www\\.|youtu\\.be/|(?:music\\.|m\\.)?youtube\\.com/|(?:listen\\.)?tidal\\.com/|open\\.spotify\\.com/)\\S+",
    )
    private val mediaWord = re("\\b(song|track|video|playlist|album|podcast|music)s?\\b")
    private val notAStep = re(
        "^(?:by|and|stop|tell|set|remind|send|open|turn|add|what|when|why|how|is|are|do|does)\\b",
    )
    private val byArtist = Regex("\\S by \\S")
    private val startsBy = re("^by\\b")
    private val endsAnd = re("\\band$")
    private val quotedRe = Regex("\"[^\"]*\"|“[^”]*”")
    private val hiddenRe = Regex("\uE000(\\d+)\uE000")

    private val linkHosts = mapOf(
        "youtube.com" to "youtube", "www.youtube.com" to "youtube", "m.youtube.com" to "youtube",
        "youtu.be" to "youtube", "music.youtube.com" to "youtube music",
        "tidal.com" to "tidal", "listen.tidal.com" to "tidal", "open.spotify.com" to "spotify",
    )

    private fun clean(text: String?): String {
        var t = text.orEmpty().replace('’', '\'').split(Regex("\\s+")).filter { it.isNotEmpty() }.joinToString(" ")
        t = t.trimEnd(' ', '.', '!', '?')
        t = lead.replaceFirst(t, "")
        return tail.replace(t, "").trimEnd(' ', '.', '!', '?')
    }

    /** ("pc" / "phone" / "", the sentence without those words). */
    fun target(text: String?): Pair<String, String> {
        val t = clean(text)
        for (pattern in listOf(targetStart, targetEnd)) {
            val m = pattern.find(t) ?: continue
            val where = if (m.groupValues[1].lowercase() == "phone") "phone" else "pc"
            val rest = (t.substring(0, m.range.first) + t.substring(m.range.last + 1)).trim(' ', ',')
            return where to rest
        }
        return "" to t
    }

    /** Split at "then", never inside quotes, never where the words are part of a title. */
    private fun chunks(text: String): List<String> {
        val quoted = mutableListOf<String>()
        val hidden = quotedRe.replace(text) { m ->
            quoted.add(m.value)
            "\uE000${quoted.size - 1}\uE000"
        }
        val out = mutableListOf<String>()
        var from = 0
        var sep = ""
        fun take(chunk: String) {
            val keep = out.isNotEmpty() && (
                startsBy.containsMatchIn(chunk) || bareVerb.matches(out.last().trim()) ||
                    endsAnd.containsMatchIn(out.last())
                )
            if (keep) out[out.lastIndex] = out.last() + sep + chunk else out.add(chunk)
        }
        for (m in split.findAll(hidden)) {
            take(hidden.substring(from, m.range.first))
            sep = m.value
            from = m.range.last + 1
        }
        take(hidden.substring(from))
        return out.map { c -> hiddenRe.replace(c) { quoted[it.groupValues[1].toInt()] }.trim(' ', ',', '.', ';') }
    }

    private fun names(apps: List<String>): String =
        (apps + aliases.keys).distinct().sortedByDescending { it.length }.joinToString("|") { Regex.escape(it) }

    private fun playStep(chunk: String, apps: List<String>, needMarker: Boolean): Item? {
        var text = chunk.trim(' ', ',', '.', ';')
        val hadVerb = verb.containsMatchIn(text)
        text = verb.replaceFirst(text, "")
        if (!hadVerb && notAStep.containsMatchIn(text)) return null
        text = background.replace(text, "").trim(' ', ',', '.', ';')
        var link = ""
        linkRe.find(text)?.let { m ->
            link = m.value.trimEnd('.', ',', ';', ':', '!', '?', ')', '"', '\'')
            if (!link.lowercase().startsWith("http")) link = "https://$link"
            text = (text.substring(0, m.range.first) + text.substring(m.range.last + 1)).trim(' ', ',', '.', ';')
        }
        var app = ""
        re("(?:^| )(?:on|in|from|with|using|through|via) (?:the |my )?(${names(apps)})(?: app)?$").find(text)?.let { m ->
            app = m.groupValues[1].lowercase()
            text = text.substring(0, m.range.first).trim(' ', ',', '.', ';')
        }
        // "this other song", "the YouTube video how to ..."
        var word = ""
        re(
            "^(?:(this|that|the|my|a|an|another|some) +)?(other +)?(?:(${names(apps)}) +)?" +
                "(song|track|video|playlist|album|podcast|music)\\b( +(?:called|named|titled|of))?[ :,-]*",
        ).find(text)?.let { m ->
            val (det, other, leadApp, media, called) = m.destructured
            val rest = text.substring(m.range.last + 1)
            word = media.lowercase()
            if (leadApp.isNotEmpty() || called.isNotEmpty() || other.isNotEmpty() || rest.isEmpty() ||
                det.lowercase() in listOf("this", "that", "another")
            ) {
                text = rest
                if (app.isEmpty()) app = leadApp.lowercase()
            }
        }
        app = aliases[app] ?: app
        if (link.isNotEmpty() && app.isEmpty()) {
            val host = runCatching { java.net.URI(link).host }.getOrNull().orEmpty().lowercase()
            app = linkHosts[host].orEmpty()
        }
        val query = if (link.isNotEmpty()) "" else text.trim(' ', ',', '.', ';', '"', '\'', '“', '”')
        val marked = link.isNotEmpty() || app.isNotEmpty() || word.isNotEmpty() || mediaWord.containsMatchIn(chunk)
        if (!hadVerb) {
            if (needMarker && !(marked || byArtist.containsMatchIn(text))) return null
            if (query.isEmpty() && link.isEmpty() && word.isEmpty()) return null
        }
        val video = word == "video" || app == "youtube"
        if (video && app.isEmpty()) app = "youtube"
        return Item(true, app = app, query = query.take(MAX_QUERY), link = link, video = video)
    }

    private fun seconds(words: String): Int {
        val w = words.lowercase().trim()
        if (w == "half an hour") return 1800
        val m = durationRe.matchEntire(w) ?: return 0
        val raw = m.groupValues[1]
        val n = raw.toIntOrNull() ?: numbers[raw] ?: return 0
        return n * (units[m.groupValues[2]] ?: 0)
    }

    private fun steps(chunks: List<String>, apps: List<String>, firstNeedsVerb: Boolean): List<Item>? {
        val items = mutableListOf<Item>()
        chunks.forEachIndexed { i, chunk ->
            val wait = waitRe.matchEntire(chunk)
            if (wait != null) {
                val words = wait.groupValues.drop(1).first { it.isNotEmpty() }
                items.add(Item(false, seconds = seconds(words)))
                return@forEachIndexed
            }
            if (i == 0 && firstNeedsVerb && !verb.containsMatchIn(chunk)) return null
            var item = playStep(chunk, apps, needMarker = !(i == 0 && firstNeedsVerb)) ?: return null
            if (item.app.isEmpty() && item.link.isEmpty()) {
                // A song with no app named plays where the last one did.
                val last = items.lastOrNull { it.play && !it.video }
                item = item.copy(app = last?.app.orEmpty())
            }
            items.add(item)
        }
        return items
    }

    data class Problem(val code: String, val number: Int)

    data class Parsed(val items: List<Item>, val problem: Problem? = null)

    private fun problem(items: List<Item>): Problem? {
        if (items.size > MAX_ITEMS) return Problem("too_many", MAX_ITEMS + 1)
        items.forEachIndexed { i, item ->
            if (item.play && item.query.isEmpty() && item.link.isEmpty()) return Problem("need_name", i + 1)
            if (!item.play && item.seconds !in 1..MAX_WAIT_S) return Problem("wait_too_long", i + 1)
        }
        return null
    }

    /** The queue a sentence asks for, or null when it is not asking for one. */
    fun parse(text: String?, apps: List<String> = KNOWN_APPS): Parsed? {
        if (text.orEmpty().length > MAX_SENTENCE) return null
        var t = target(text).second
        val opening = intro.find(t)
        if (opening != null) t = t.substring(opening.range.last + 1)
        val parts = chunks(t)
        if (parts.size < 2 && opening == null) return null
        val items = steps(parts, apps, firstNeedsVerb = opening == null) ?: return null
        if (items.none { it.play }) return null
        if (opening == null) {
            val named = items.any { it.play && (it.app.isNotEmpty() || it.link.isNotEmpty()) }
            val worded = items.zip(parts).any { (item, chunk) -> item.play && mediaWord.containsMatchIn(chunk) }
            // "play chess then pause for 5 minutes" is no queue.
            if (!named && (!items.first().play || !worded)) return null
        }
        return Parsed(items, problem(items))
    }

    sealed interface Control {
        data object Skip : Control
        data object Stop : Control
        data object Listing : Control
        data class Remove(val number: Int) : Control
        data class Add(val items: List<Item>) : Control
    }

    private val skip = re(
        "(?:skip|next)(?: (?:this|that|it|this one|one|the next one))?(?: (?:song|track|video|pause|break))?(?: please)?",
    )

    /** While no queue runs, only a sentence that says "play queue" is a queue's. */
    fun control(text: String?, running: Boolean, apps: List<String> = KNOWN_APPS): Control? {
        if (text.orEmpty().length > MAX_SENTENCE) return null
        val t = target(text).second
        val q = if (running) "(?:the |my )?(?:play ?)?queue" else "(?:the |my )?play ?queue"
        if (running && skip.matches(t)) return Control.Skip
        if (re("(?:stop|cancel|end|clear|quit) $q").matches(t)) return Control.Stop
        if (re("(?:(?:what'?s|what is) (?:in|on) |show(?: me)? |list )$q").matches(t)) return Control.Listing
        val digits = numbers.keys.filter { ' ' !in it }.joinToString("|")
        re("(?:remove|delete|drop) (?:number |item )?(\\d{1,2}|$digits) from $q").matchEntire(t)?.let { m ->
            val word = m.groupValues[1].lowercase()
            return Control.Remove(word.toIntOrNull() ?: numbers[word] ?: 0)
        }
        re("add (.+) to $q").matchEntire(t)?.let { m ->
            val items = steps(chunks(m.groupValues[1]), apps, firstNeedsVerb = false)
            if (!items.isNullOrEmpty() && problem(items) == null) return Control.Add(items)
        }
        return null
    }

    fun problemWords(problem: Problem, items: List<Item>): String = when (problem.code) {
        "too_many" -> "A play queue holds $MAX_ITEMS things at most, so I didn't start it."
        "wait_too_long" ->
            "A pause in the queue can be 4 hours at most (number ${problem.number}), so I didn't start it."
        else -> {
            val what = if (items.getOrNull(problem.number - 1)?.video == true) "video" else "song"
            "I need the name or a link for number ${problem.number}, the $what. Say it like: play lofi " +
                "beats on YouTube, then Yellow by Coldplay on Tidal, then pause for 5 minutes."
        }
    }

    // ---------------------------------------------------- the queue itself ----

    /** One player, as Android reports it. [app] is its package name. */
    data class Player(
        val app: String,
        val title: String,
        val playing: Boolean,
        val positionS: Double = 0.0,
        val durationS: Double = 0.0,
    )

    sealed interface Act {
        data class Open(val item: Item) : Act
        data class Pause(val app: String) : Act
    }

    enum class Phase { IDLE, STARTING, WAITING_YOU, PLAYING, PAUSING, DONE, STOPPED }

    /** The queue. No clock and no Android: [tick] is told both. Not thread-safe. */
    class Queue(items: List<Item>, private val created: Double) {
        val items = items.toMutableList()
        var index = 0
            private set
        var phase = Phase.IDLE
            private set

        /** The package the current thing was opened in, "" when not known. */
        var expect = ""
        private var since = 0.0
        private var baseline = emptyMap<String, String>()
        private var player = ""
        private var title = ""
        private var seenAt = 0.0
        private var duration = 0.0
        private var furthest = 0.0
        private var adverts = 0
        private var goneSince = 0.0
        private var stoppedSince = 0.0

        val active: Boolean get() = phase != Phase.DONE && phase != Phase.STOPPED

        fun current(): Item? = if (active) items.getOrNull(index) else null

        fun begin(now: Double, players: List<Player>): List<Act> {
            val item = current()
            if (item == null) {
                phase = Phase.DONE
                return emptyList()
            }
            since = now
            player = ""
            title = ""
            expect = ""
            adverts = 0
            goneSince = 0.0
            stoppedSince = 0.0
            if (!item.play) {
                phase = Phase.PAUSING
                return emptyList()
            }
            phase = Phase.STARTING
            baseline = players.filter { it.playing }.associate { it.app to it.title }
            return listOf(Act.Open(item))
        }

        private fun leave(): List<Act> = if (player.isEmpty()) emptyList() else listOf(Act.Pause(player))

        fun advance(now: Double, players: List<Player>): List<Act> {
            val acts = leave()
            index += 1
            return acts + begin(now, players)
        }

        fun stop(): List<Act> {
            val acts = if (active) leave() else emptyList()
            phase = Phase.STOPPED
            return acts
        }

        /** Take item [number] (1-based) out. Null when there is no such item. */
        fun remove(number: Int, now: Double, players: List<Player>): List<Act>? {
            val i = number - 1
            if (!active || i !in items.indices) return null
            if (i == index) {
                val acts = leave()
                items.removeAt(i)
                return acts + begin(now, players)
            }
            items.removeAt(i)
            if (i < index) index -= 1
            return emptyList()
        }

        /** Move item [number] one place earlier; only things not started yet. */
        fun moveUp(number: Int) {
            val i = number - 1
            if (i > index + 1 && i in items.indices) items.add(i - 1, items.removeAt(i))
        }

        fun add(more: List<Item>): Boolean {
            if (!active || items.size + more.size > MAX_ITEMS) return false
            items.addAll(more)
            return true
        }

        private fun track(p: Player, now: Double) {
            player = p.app
            title = p.title
            phase = Phase.PLAYING
            seenAt = now
            duration = p.durationS
            furthest = p.positionS
            goneSince = 0.0
            stoppedSince = 0.0
        }

        fun tick(now: Double, players: List<Player>): List<Act> {
            if (!active) return emptyList()
            if (now - created > MAX_AGE_S) return stop()
            val item = current()
            if (item == null) {
                phase = Phase.DONE
                return emptyList()
            }
            if (phase == Phase.PAUSING) {
                return if (now - since >= item.seconds) advance(now, players) else emptyList()
            }
            if (phase == Phase.STARTING || phase == Phase.WAITING_YOU) {
                val started = players.firstOrNull {
                    it.playing && it.title.isNotEmpty() && baseline[it.app] != it.title &&
                        (expect.isEmpty() || it.app == expect)
                }
                if (started != null) {
                    track(started, now)
                } else if (phase == Phase.STARTING && now - since > START_GRACE_S) {
                    phase = Phase.WAITING_YOU
                }
                return emptyList()
            }
            return tickPlaying(now, players)
        }

        private fun tickPlaying(now: Double, players: List<Player>): List<Act> {
            val p = players.firstOrNull { it.app == player }
            if (p == null) {
                if (goneSince == 0.0) goneSince = now
                return if (now - goneSince >= GONE_S) advance(now, players) else emptyList()
            }
            goneSince = 0.0
            val short = duration > 0 && duration <= ADVERT_MAX_S
            val mayBeAdvert = adverts < MAX_ADVERTS && now - seenAt <= ADVERT_MAX_S + 5 && (short || duration <= 0)
            if (p.title.isNotEmpty() && p.title != title) {
                if (mayBeAdvert && p.playing) {
                    adverts += 1
                    track(p, now)
                    return emptyList()
                }
                return advance(now, players)
            }
            val length = p.durationS
            // Same name, another recording (an advert ended).
            if (length > 0 && duration > 0 && kotlin.math.abs(length - duration) > 2.0) furthest = 0.0
            if (length > 0) duration = length
            furthest = maxOf(furthest, p.positionS)
            val nearEnd = duration > 0 && furthest >= duration - NEAR_END_S
            if (p.playing) {
                stoppedSince = 0.0
                // A short track might be an advert: let the player move on first.
                val wait = duration <= ADVERT_MAX_S && adverts < MAX_ADVERTS
                return if (nearEnd && !wait) advance(now, players) else emptyList()
            }
            if (duration > 0 && furthest >= duration - 2 * NEAR_END_S) {
                if (stoppedSince == 0.0) stoppedSince = now
                if (now - stoppedSince >= 2.0) return advance(now, players)
            }
            return emptyList() // paused by the owner: wait for them
        }
    }
}
