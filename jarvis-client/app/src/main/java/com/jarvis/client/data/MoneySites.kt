package com.jarvis.client.data

/**
 * No reading or scrolling a bank or money website in a phone browser (the
 * owner's choice, 2026-12-30), the web half of the bank-app rule.
 *
 * The phone sees only what Android gives it: the browser's address bar. So
 * this is a best-effort check on the site's address, not a guarantee. A bank
 * whose address has none of these words or names is not caught, and neither
 * is a bank page shown inside an app that is not a browser. When a browser's
 * address bar cannot be read, the answer is "no" rather than a guess.
 * The address is looked at and dropped; it is never kept, logged or sent.
 */
object MoneySites {

    const val MONEY = "That looks like a bank or money website, so Atlas will not read or " +
        "use it. That is a fixed rule."

    const val CANNOT_TELL = "Atlas cannot see which website this browser is showing, so it " +
        "will not read or use it. Scroll to the top so the address bar shows, then ask again."

    const val CODE = "money_site"

    /** One address bar node: what it says, and whether he is typing in it. */
    data class Bar(val text: String, val typing: Boolean = false)

    private val CHROMIUM = listOf(
        "com.android.chrome", "com.chrome.beta", "com.chrome.dev", "com.chrome.canary",
        "org.chromium.chrome", "com.brave.browser", "com.brave.browser_beta",
        "com.brave.browser_nightly", "com.microsoft.emmx", "com.vivaldi.browser",
        "com.kiwibrowser.browser", "com.ecosia.android",
    )

    /** Address bar view ids, by browser. A browser not here has an empty list. */
    private val BARS: Map<String, List<String>> =
        CHROMIUM.associateWith { listOf("url_bar") } +
            listOf(
                "org.mozilla.firefox", "org.mozilla.firefox_beta", "org.mozilla.fenix",
                "org.mozilla.focus",
            ).associateWith {
                listOf("mozac_browser_toolbar_url_view", "mozac_browser_toolbar_edit_url_view")
            } +
            mapOf(
                "com.sec.android.app.sbrowser" to listOf("location_bar_edit_text"),
                "com.duckduckgo.mobile.android" to listOf("omnibarTextInput"),
                "com.opera.browser" to listOf("url_field"),
                "com.opera.mini.native" to listOf("url_field"),
                "com.opera.gx" to listOf("url_field"),
            )

    fun knownBrowser(packageName: String): Boolean = packageName in BARS

    /** The full view ids to look for in [packageName]'s window. */
    fun barIds(packageName: String): List<String> =
        BARS[packageName].orEmpty().map { "$packageName:id/$it" }

    /**
     * Why this browser screen may not be read or used, or null when it may.
     * [bars] is every address bar node found; none at all is "cannot tell".
     */
    fun refusal(bars: List<Bar>): String? = when {
        bars.any { looksMoney(it.text) } -> MONEY
        bars.isEmpty() || bars.any { it.typing } -> CANNOT_TELL
        else -> null
    }

    /** How long a checked page stays trusted while the browser hides its bar. */
    const val KEEP_MS = 10 * 60_000L

    /** Per browser: the title of the last page whose address was seen and passed, and when. */
    private val passed = HashMap<String, Pair<String, Long>>()

    /**
     * [refusal], for a browser that hides its address bar once a page is
     * scrolled (Chrome does): with no bar at all, the page is allowed only when
     * its title is the one that passed here in the last [KEEP_MS]. A new page
     * brings the bar back, so it is checked again. Kept in memory only.
     */
    @Synchronized
    fun refusalFor(app: String, bars: List<Bar>, pageTitle: String, nowMs: Long): String? {
        val now = refusal(bars)
        val title = pageTitle.trim()
        if (now == null) {
            if (title.isNotEmpty()) passed[app] = title to nowMs else passed.remove(app)
            return null
        }
        if (now == MONEY) {
            passed.remove(app)
            return now
        }
        if (bars.isNotEmpty() || title.isEmpty() || looksMoney(title)) return now
        val last = passed[app] ?: return now
        return if (last.first == title && nowMs - last.second in 0..KEEP_MS) null else now
    }

    /** Sites whose address says nothing about money. The site and all under it. */
    private val DOMAINS = setOf(
        "chase.com", "wellsfargo.com", "citi.com", "capitalone.com", "capitalone.co.uk",
        "americanexpress.com", "discover.com", "usaa.com", "navyfederal.org", "ally.com",
        "synchrony.com", "truist.com", "pnc.com", "td.com", "bmo.com", "cibc.com",
        "halifax.co.uk", "nationwide.co.uk", "tsb.co.uk", "rbs.co.uk", "lloyds.com",
        "venmo.com", "cash.app", "zellepay.com", "chime.com", "wise.com",
        "transferwise.com", "moneygram.com", "westernunion.com", "remitly.com",
        "payoneer.com", "skrill.com", "pay.google.com", "wallet.google.com",
        "fidelity.com", "schwab.com", "vanguard.com", "etrade.com", "robinhood.com",
        "merrilledge.com", "ml.com", "ibkr.com", "interactivebrokers.com", "etoro.com",
        "trading212.com", "kraken.com", "binance.com", "binance.us", "crypto.com",
        "gemini.com", "blockchain.com", "sofi.com", "affirm.com", "klarna.com",
        "afterpay.com", "creditkarma.com", "experian.com", "equifax.com",
        "transunion.com", "n26.com", "monzo.com", "ing.com", "ing.de", "ing.nl",
    )

    /** Names distinctive enough to count as a whole part of any address. */
    private val NAMES = setOf(
        "paypal", "hsbc", "barclays", "barclaycard", "natwest", "santander", "bbva",
        "revolut", "coinbase",
    )

    /** Words with "bank" in them that are not about money. */
    private val NOT_BANKS = listOf(
        "foodbank", "powerbank", "riverbank", "databank", "bloodbank", "sandbank",
        "snowbank", "embankment",
    )

    private val HOST = Regex("""^[\p{L}\p{N}_-]+(\.[\p{L}\p{N}_-]+)*\.\p{L}[\p{L}\p{N}-]+$""")

    /** "https://me@www.Chase.com:443/login?x" -> "www.chase.com"; null if not an address. */
    fun hostOf(word: String): String? {
        val bare = word.trim().lowercase()
            .substringAfter("://")
            .substringBefore('/').substringBefore('?').substringBefore('#')
            .substringAfterLast('@')
            .substringBefore(':')
            .trim('.')
        return bare.takeIf { HOST.matches(it) }
    }

    private fun moneyWord(part: String): Boolean {
        val rest = NOT_BANKS.fold(part) { s, word -> s.replace(word, "") }
        return "bank" in rest || "creditunion" in rest || part.endsWith("fcu") || part in NAMES
    }

    fun moneyHost(host: String): Boolean =
        DOMAINS.any { host == it || host.endsWith(".$it") } || host.split('.').any(::moneyWord)

    /**
     * Whether an address bar's words point at a money site. With an address in
     * them only the site's name counts, never the page path (a news story about
     * a bank is not a bank). Without one (some browsers can show a page title,
     * or he searched), the words themselves are checked.
     */
    fun looksMoney(barText: String): Boolean {
        val words = barText.split(Regex("""\s+""")).filter { it.isNotBlank() }
        val hosts = words.mapNotNull(::hostOf)
        if (hosts.isNotEmpty()) return hosts.any(::moneyHost)
        return words.any { moneyWord(it.lowercase().trim { c -> !c.isLetterOrDigit() }) }
    }
}
