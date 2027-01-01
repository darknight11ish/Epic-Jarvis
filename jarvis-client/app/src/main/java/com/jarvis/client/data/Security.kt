package com.jarvis.client.data

import com.jarvis.client.voice.WayAction
import com.jarvis.client.net.PendingItem
import com.jarvis.client.net.SignedApproval

/**
 * The phone's lock and fingerprint settings, and every decision made from
 * them - with no Android in this file, so the JVM tests can hold each rule.
 *
 * Saved on this phone only ([ClientSettings.security]), never sent to the PC:
 * they decide who may use THIS phone, not what Atlas may do. The PC's own
 * permission gate is unchanged by any of it.
 *
 * Five settings (and a few added later), all off or at today's behaviour by default:
 *
 * - [Security.appLock]: opening Atlas needs the fingerprint or phone PIN.
 * - [Security.relockAfter]: how long Atlas may be away before it locks again.
 * - [Security.approvals]: which approvals need the fingerprint. The default,
 *   [ApprovalCheck.SMALL], is the owner's request of 2026-11-01: a small
 *   read-only card - a web search, a page, the news - is approved by the card
 *   alone, and everything else that is risky still asks. [ApprovalCheck.RISKY]
 *   is today's rule (every risky card asks, the small ones included) and
 *   [ApprovalCheck.EVERY] asks on every card.
 * - [Security.privateLists]: Mind's memory lists stay hidden behind a Show.
 * - [Security.method]: the same lock as this phone (fingerprint, strong face,
 *   PIN, pattern or password), fingerprint only, or Atlas's own PIN or
 *   pattern (the owner, 2026-12-26; `data/AtlasLock.kt`).
 *
 * Loosening any of them needs a successful check first; tightening is
 * instant ([SecurityRules.loosens]). Denying an approval is never gated.
 */
data class Security(
    val appLock: Boolean = false,
    val relockAfter: RelockAfter = RelockAfter.ONE_MINUTE,
    val approvals: ApprovalCheck = ApprovalCheck.SMALL,
    val privateLists: Boolean = false,
    val method: CheckMethod = CheckMethod.FINGERPRINT_OR_PIN,
    /**
     * "Swipe to approve or deny" on the phone's approval cards (the owner,
     * 2026-09-28: a setting that can be turned off). On by default - the
     * behaviour before the setting existed. Off, every card is decided with
     * its buttons only, even one the PC marks `risk.swipe_ok`. Turning it off
     * is stricter, so instant; turning it back on loosens, so it needs the
     * check ([SecurityRules.loosens]).
     */
    val swipeDecides: Boolean = true,
    /**
     * "End Live when" (the owner's decision of 2026-09-28, the Atlas Live
     * extras: the same setting as the PC's). With App lock on, Atlas Live
     * on this phone ends when App lock would ask again (the default, as
     * before), or - looser, so it asks for the fingerprint or PIN - only
     * when the phone's own screen lock comes on ([SecurityRules.liveEndsNow]).
     * With App lock off neither ends it. Back to the default is instant.
     */
    val liveEnd: LiveEnd = LiveEnd.APP_LOCK,
    /**
     * "Let the assistant gesture read the screen" (the owner's decision of
     * 2026-09-28, docs/SCREEN-DESIGN.md section 3): OFF by default. Turning
     * it on lets Atlas read the words on the phone's screen when the owner
     * invokes the assistant, so it LOOSENS what Atlas may see and asks for
     * the fingerprint or PIN ([SecurityRules.loosens]); off is instant.
     */
    val screenRead: Boolean = false,
    /**
     * "Start Atlas Live from my headphone button" (the owner, 2026-12-22): OFF
     * by default. On, a headset's voice-command press starts Live with no tap,
     * under [com.jarvis.client.voice.HeadsetStart]'s conditions. Another app
     * can send the same signal, so turning it on loosens and asks for the
     * fingerprint or PIN ([SecurityRules.loosens]); off is instant.
     */
    val headsetStartsLive: Boolean = false,
    /** What holding the headphone button does (voice/WaysIn.kt). Opening the mic still needs the switch above. */
    val headsetAction: WayAction = WayAction.BACKGROUND,
    /**
     * What holding the assistant button does. A choice that opens the
     * microphone loosens, so it asks for the fingerprint or PIN.
     */
    val assistantAction: WayAction = WayAction.LISTEN,
    /**
     * The apps the owner never wants looked at, on top of the built-in ones
     * ([ScreenNever]: Atlas itself, password managers, bank-looking apps).
     * Adding is stricter, so instant; taking one off loosens, so it asks for
     * the fingerprint or PIN.
     */
    val neverApps: Set<String> = emptySet(),
    /**
     * "Allow screenshots while locked" (2026-12-11, asked for by chat: "allow
     * screenshots"): OFF by default, which is today's rule - App lock or
     * "Hide memory lists and chat history" blocks screenshots, recordings and
     * casts ([SecurityRules.blockScreenCapture]). On, those two no longer
     * block them; a pairing code, a backup recovery code, "Solve it here" and a
     * form picture still do. Turning it on loosens, so it asks for the
     * fingerprint or PIN ([SecurityRules.loosens]); off is instant. The lock
     * itself stays on.
     */
    val allowCapture: Boolean = false,
    /**
     * With Atlas's own PIN or pattern ([CheckMethod.ownLock]): the
     * fingerprint is accepted too. Means nothing with the other two methods.
     */
    val atlasFingerprint: Boolean = false,
) {
    /**
     * True when the owner has asked for anything stricter than the defaults.
     * Then a phone with no way to check also keeps the app lock and hidden
     * lists shut, and refuses every approval that needed the check. (A risky
     * approval is refused on such a phone either way - the owner's "no lock,
     * no risky approval", 2026-09-25.)
     */
    val anyLockOn: Boolean
        get() = appLock || approvals == ApprovalCheck.EVERY || privateLists ||
            method == CheckMethod.FINGERPRINT_ONLY || method.ownLock != null
}

/** How long Atlas may be out of sight before opening it needs the check again. */
enum class RelockAfter(val wire: String, val ms: Long, val label: String) {
    NOW("now", 0L, "Straight away"),
    ONE_MINUTE("1m", 60_000L, "1 min"),
    FIVE_MINUTES("5m", 5 * 60_000L, "5 min"),
    FIFTEEN_MINUTES("15m", 15 * 60_000L, "15 min"),
    ;

    companion object {
        fun fromWire(s: String?): RelockAfter = entries.firstOrNull { it.wire == s } ?: ONE_MINUTE
    }
}

/**
 * When App lock ends Atlas Live on this phone - the same setting as the PC's
 * (`live_end`: "When App lock would ask again" / "Only when Windows locks").
 */
enum class LiveEnd(val wire: String, val label: String) {
    /** The default, strict: when App lock would lock Atlas again ("Lock again after"). */
    APP_LOCK("app_lock", "When App lock would ask again"),

    /** Looser: only when the phone's own screen lock comes on. */
    SCREEN_LOCK("screen_lock", "Only when the phone's screen locks"),
    ;

    companion object {
        /** Missing or unreadable reads as the strict default, never the looser one. */
        fun fromWire(s: String?): LiveEnd = entries.firstOrNull { it.wire == s } ?: APP_LOCK
    }
}

/** Which approvals ask for the fingerprint. */
enum class ApprovalCheck(val wire: String, val label: String) {
    /**
     * THE OWNER'S REQUEST OF 2026-11-01: *"for small approvals like asking
     * jarvis to search the web (for things like weather or the news or
     * anything small) i would like to only have to approve the card, not
     * necessarily use my fingerprint on top of approving the card."*
     *
     * A SMALL card - a read-only action on [SecurityRules.SMALL_ACTIONS] whose
     * own risk row says it changes nothing - is approved by the card alone.
     * Every other risky card still asks, and anything unclassified, anything
     * that writes, spends, sends, deletes or changes an account, a device, the
     * network, an app or a permission is not small and still asks. The default.
     */
    SMALL("small", "Small cards"),

    /** Today's rule: outbound, cannot be undone, unclassified, or rushed. */
    RISKY("risky", "Risky only"),

    EVERY("every", "Every approval"),
    ;

    companion object {
        /** Missing or unreadable is the SHIPPED default, never something
         *  stricter: a phone that has never saved this setting behaves like a
         *  freshly paired one, which is the owner's request of 2026-11-01. */
        fun fromWire(s: String?): ApprovalCheck = entries.firstOrNull { it.wire == s } ?: SMALL
    }
}

/** What counts as "it is you". */
enum class CheckMethod(val wire: String, val label: String) {
    /**
     * The same as unlocking the phone: a strong fingerprint (or face, where
     * Android rates it strong), or the phone's PIN, pattern or password.
     */
    FINGERPRINT_OR_PIN("fingerprint_or_pin", "Same as this phone"),

    /** A strong fingerprint (or strong face) only. No PIN. */
    FINGERPRINT_ONLY("fingerprint_only", "Fingerprint only"),

    /** A PIN that only opens Atlas. */
    ATLAS_PIN("atlas_pin", "Atlas PIN"),

    /** A pattern that only opens Atlas. */
    ATLAS_PATTERN("atlas_pattern", "Atlas pattern"),
    ;

    /** Atlas's own lock this method uses, or null when Android does the checking. */
    val ownLock: AtlasLock.Kind?
        get() = when (this) {
            ATLAS_PIN -> AtlasLock.Kind.PIN
            ATLAS_PATTERN -> AtlasLock.Kind.PATTERN
            FINGERPRINT_OR_PIN, FINGERPRINT_ONLY -> null
        }

    companion object {
        fun fromWire(s: String?): CheckMethod = entries.firstOrNull { it.wire == s } ?: FINGERPRINT_OR_PIN
    }
}

/**
 * How one fingerprint or PIN check ended. Moved here from `BiometricGate`
 * so the rules below can be tested without Android.
 */
enum class CheckOutcome {
    /** The owner confirmed. */
    CONFIRMED,

    /** They dismissed it. Not an error - the thing simply is not done. */
    CANCELLED,

    /**
     * This phone has no way to check at all with the chosen method: nothing
     * set up (no fingerprint, and - for any choice but "Fingerprint only" - no screen lock
     * either), or no hardware. What happens then is [SecurityRules]' call.
     */
    UNAVAILABLE,

    /**
     * The check exists but could not be shown just now (the sensor was busy,
     * or the prompt failed to open), even after one retry. Nothing is done.
     */
    FAILED,
}

/**
 * Whether this phone can check at all with a given method, asked before a
 * setting is tightened (so the owner cannot lock themselves out by choosing
 * something the phone cannot do).
 */
enum class CheckAvailability {
    READY,

    /** The hardware is there but nothing is set up: no fingerprint, or no screen lock. */
    NOT_SET_UP,

    /** This phone cannot do this kind of check at all. */
    NO_HARDWARE,

    /** Busy or unknown just now. */
    NOT_NOW,
}

object SecurityRules {

    /**
     * Every action that is SMALL: an explicit list, never a guess from the
     * words on a card. The same list, the same name and the same order as
     * `jarvis_owner_check.SMALL_ACTIONS` on the PC, and the subset of it whose
     * action can reach this phone at all.
     *
     *   the web reads   search_the_web (one web search's words), web_research,
     *                   news_read, page_read, github_read, browse_model_catalog
     *   the local reads calendar_read, email_read, notes_search, home_read,
     *                   read_calendar, read_files_readonly, read_joplin_note,
     *                   read_logseq_page
     *
     * Each one has a row in the gate's own risk table saying it changes
     * nothing, and every one is a READ. What is deliberately NOT here:
     * anything that writes, spends, sends, deletes, or changes an account, a
     * credential, a device, the network, an app or a permission -
     * `docker_service_stop` is the nearest miss (local and undoable, and it
     * stops something).
     */
    val SMALL_ACTIONS: Set<String> = setOf(
        // the web reads
        "search_the_web",
        "web_research",
        "news_read",
        "page_read",
        "github_read",
        // Your own GitHub, read on demand, 2026-11-03. A small read like the
        // one above: it changes nothing on GitHub. The three GitHub ACTIONS are
        // deliberately absent - each posts or starts something in the owner's
        // name and cannot be taken back, so each still asks for the fingerprint.
        "github_inspect",
        "browse_model_catalog",
        // Reads too, the owner's choice of 2026-12-23.
        "github_search_run",
        "github_search_run_authenticated",
        "research_authenticated",
        "check_tool_updates",
        // the local reads
        "calendar_read",
        "email_read",
        "notes_search",
        "home_read",
        "read_calendar",
        "read_files_readonly",
        "read_joplin_note",
        "read_logseq_page",
    )

    /**
     * The owner's choice of 2026-12-23: these always need the fingerprint or
     * PIN, although the gate's row calls them local or easy to undo. The same
     * list as `jarvis_owner_check.ALWAYS_CHECKED_ACTIONS` on the PC.
     */
    val ALWAYS_CHECKED_ACTIONS: Set<String> = setOf(
        "pr_worker_enable",
        "payments_enable",
        "connect_mail",
        "modify_own_code",
        "screen_history_on",
        "learning_sensitive_enable",
    )

    /**
     * Today's rule, unchanged: anything that leaves the machine, cannot be
     * undone, or was not classified by the server (which arrives as both),
     * plus anything outside text tried to rush.
     */
    fun riskyByToday(item: PendingItem): Boolean {
        if (item.action in ALWAYS_CHECKED_ACTIONS) return true
        if (!item.risk.classified) return true
        if (item.risk.reach == "outbound") return true
        if (item.risk.reversible == "no") return true
        // A rush latch means outside text tried to hurry this decision.
        // Slowing it down is the entire response.
        if (item.raised != null) return true
        return false
    }

    /**
     * The owner's choice of 2026-12-05: these are approved by the card alone
     * too. The same list as `jarvis_owner_check.CARD_ONLY_ACTIONS`. A home
     * card counts only when the PC marked it `everyday` (lights, plugs, fans).
     * They are not [SMALL_ACTIONS]. (No notification approves any card at
     * all since 2026-12-13: every approval opens the card first.)
     */
    val CARD_ONLY_ACTIONS: Set<String> = setOf(
        "read_web_page",
        "read_web_pages",
        "web_archive",
        "send_file_to_phone",
        "draft_email",
        "tidy_inbox",
        "github_issue_labels",
        "github_issue_state",
    )

    /** `jarvis_owner_check.is_card_only`: never a rushed or unclassified card. */
    fun isCardOnly(item: PendingItem): Boolean {
        val action = item.action ?: return false
        val listed = action in CARD_ONLY_ACTIONS || (action == "home_control" && item.everyday)
        return listed && item.risk.classified && item.raised == null
    }

    /**
     * True when [item] is a SMALL approval: a read-only action on
     * [SMALL_ACTIONS] whose own risk row says it changes nothing.
     *
     * Fails toward asking. Anything this cannot read - no action, an action
     * that is not on the list, a `risk` the PC did not classify, a
     * `reversible` that is not "yes", a rush latch - is not small, so the
     * card keeps the check it has today. `is_risky`'s fail-closed default is
     * the same direction.
     *
     * The PC decides this same question itself (`jarvis_owner_check.is_small`)
     * and the shared `contract/risky-approval-cases.json` carries both
     * answers for every row, so the two cannot drift (SmallApprovalContractTest).
     */
    fun isSmall(item: PendingItem): Boolean {
        val action = item.action ?: return false
        if (action !in SMALL_ACTIONS) return false
        if (!item.risk.classified) return false
        if (item.risk.reversible != "yes") return false
        if (item.risk.reach != "local" && item.risk.reach != "outbound") return false
        if (item.raised != null) return false
        return true
    }

    /**
     * Whether approving [item] asks for the check.
     *
     * [ApprovalCheck.SMALL], the default, is the owner's request of
     * 2026-11-01: the small read-only cards skip it, and [riskyByToday] holds
     * for every other card - so this is never less than today's rule for a
     * card that is not small. [ApprovalCheck.RISKY] is exactly today's rule;
     * [ApprovalCheck.EVERY] asks on every card.
     */
    fun approvalNeedsCheck(s: Security, item: PendingItem): Boolean = item.alwaysChecked || when (s.approvals) {
        ApprovalCheck.SMALL -> riskyByToday(item) && !isSmall(item) && !isCardOnly(item)
        ApprovalCheck.RISKY -> riskyByToday(item)
        ApprovalCheck.EVERY -> true
    }

    /**
     * Whether pressing Approve on [item] takes the SIGNED path - the phone's
     * approval key, unlocked by the fingerprint (net/SignedApproval.kt).
     *
     * A signature can only be made after the fingerprint, so a card that must
     * not ask cannot be signed: it goes the plain way, and the PC accepts that
     * for a small card because it reads the same rule (`jarvis_owner_check.
     * approve_check`: a card that is small in the same mode needs no device
     * signature). A card that is not risky never needed one.
     */
    fun approveTakesSignedPath(s: Security, item: PendingItem): Boolean =
        item.alwaysChecked || (riskyByToday(item) && approvalNeedsCheck(s, item))

    /**
     * THE OWNER'S RULING OF 2026-10-30, ON THE CARD ITSELF: *"if there is
     * anything that needs approval for Atlas on desktop with the Windows Hello
     * PIN as well, make the Android app require a fingerprint to approve the
     * same card - but I can approve the same level of card on Android as well."*
     *
     * What pressing Approve will ask for, in plain words, or null when it asks
     * for nothing. Read ONLY from the things the press itself reads:
     * [approvalNeedsCheck] and [Security.method], plus - for a risky card - the
     * signed-approval state [SignedApproval.stateOf] that decides between the
     * prompt and the offer path ([SignedApproval.pathFor]). So this line cannot
     * promise a check that will not happen, or stay silent about one that will.
     * (DEF-022, fixed 2026-10-31: before this the line promised the fingerprint
     * prompt even while signed approvals were off and Approve only showed the
     * offer notice.)
     *
     * IT GATES NOTHING. [approvalNeedsCheck] and the `BiometricGate` prompt
     * decide; this is the sentence under the buttons. A test
     * (`ApproveAsksFingerprintTest`) holds the two together: every card that
     * asks has words, and every card with words asks.
     *
     * WHY IT IS THE PHONE'S HALF OF ONE RULE. The desktop's cards that need
     * Windows Hello are exactly `jarvis_owner_check.is_risky`'s - not
     * classified, leaves the PC, cannot be undone, or was rushed - and that is
     * the rule [riskyByToday] implements, held to the PC's own answers by the
     * shared `contract/risky-approval-cases.json`. So the same card asks on
     * both apps: Windows Hello on the PC, this phone's own check here, with a
     * fresh key signature when signed approvals are on
     * (`net/SignedApproval.kt`, PAIRING-DESIGN §11). Nothing in [Security]
     * reaches the PC; the PC's gate is unchanged by any of it.
     *
     * The sentences name the fingerprint because that is what the owner asked
     * to be told, and they say "or PIN" only when this phone's method really
     * allows the PIN. They are the same family as the desktop's own
     * "Asks Windows Hello - your PIN, fingerprint or face - then shows this
     * list.", shortened for a card.
     */
    fun approveCheckWords(
        s: Security,
        item: PendingItem,
        signed: SignedApproval.State? = null,
    ): String? {
        if (!approvalNeedsCheck(s, item)) return null
        // DEF-022 (fixed 2026-10-31): a RISKY card does not always take the
        // local prompt. [SignedApproval.pathFor] sends it down the offer path
        // when signed approvals are OFF, need turning on again, or are waiting
        // for the PC's yes - and that path shows the offer notice INSTEAD of a
        // fingerprint prompt. So the line below the button must say what will
        // really happen, not promise a prompt that will not appear. A null
        // state (not read yet / the read failed) is honestly the prompt case:
        // the PLAIN path still runs the local check.
        if (item.alwaysChecked || riskyByToday(item)) {
            when (signed) {
                SignedApproval.State.OFF -> return APPROVE_ASKS_SIGNED_OFF
                SignedApproval.State.AGAIN -> return APPROVE_ASKS_SIGNED_AGAIN
                SignedApproval.State.WAITING -> return APPROVE_ASKS_SIGNED_WAITING
                else -> Unit
            }
        }
        val own = s.method.ownLock
        if (own != null) {
            val first = if (s.atlasFingerprint) "your fingerprint or Atlas ${own.word}" else "your Atlas ${own.word}"
            // A signed approval also needs Android's own check: the PC trusts
            // only the key that Android unlocks. With the fingerprint allowed,
            // one touch does both.
            val thenAndroid = signed == SignedApproval.State.ON && !s.atlasFingerprint &&
                (item.alwaysChecked || riskyByToday(item))
            return "Approve asks for $first" +
                if (thenAndroid) ", then your fingerprint or the phone's PIN." else "."
        }
        return if (s.method == CheckMethod.FINGERPRINT_ONLY) {
            APPROVE_ASKS_FINGERPRINT
        } else {
            APPROVE_ASKS_FINGERPRINT_OR_PIN
        }
    }

    /** A card's Approve asks for a strong fingerprint, and nothing else (Fingerprint only). */
    const val APPROVE_ASKS_FINGERPRINT = "Approve asks for your fingerprint."

    /** A card's Approve asks for the fingerprint or the phone's PIN - the default method. */
    const val APPROVE_ASKS_FINGERPRINT_OR_PIN = "Approve asks for your fingerprint or PIN."

    /**
     * Signed approvals are OFF (DEF-022): pressing Approve shows the offer
     * notice instead of a prompt, so the line says that instead of promising
     * one. The requirement itself is still said, in plain words.
     */
    const val APPROVE_ASKS_SIGNED_OFF =
        "Approve asks you to turn signed approvals on first. Risky approvals from this phone " +
            "need your fingerprint or PIN once they are on."

    /** Signed approvals need turning on again: the phone's key stopped working. */
    const val APPROVE_ASKS_SIGNED_AGAIN =
        "Approve asks you to turn signed approvals on again first. This phone's approval key " +
            "stopped working."

    /** A card that turns signed approvals on is already waiting for the PC's yes. */
    const val APPROVE_ASKS_SIGNED_WAITING =
        "Approve asks you to answer the card that turns signed approvals on first."

    /** Shown once, after the first pairing, when App lock is turned on by default. */
    const val SETUP_LOCK_ON =
        "App lock is on. Atlas will ask for your fingerprint or PIN when it comes back."

    /** Shown once, after the first pairing, when the phone cannot check a person. */
    const val SETUP_LOCK_OFF =
        "App lock stays off because this phone has no screen lock. Risky approvals stay " +
            "refused until it has one to check."

    /**
     * What a phone's security settings should be right after its FIRST pairing.
     *
     * The owner's decision of 2026-10-18: App lock defaults ON at setup, so a
     * newly paired phone is protected without first asking. It is only a
     * DEFAULT for a phone that is not paired yet:
     *  - an already-paired phone (a re-pair) is left exactly as it is, so an
     *    owner who deliberately turned App lock off is not overruled and an
     *    unlocked session is not relocked;
     *  - a phone with no way to check (no screen lock, no usable biometrics)
     *    stays off, because turning it on would lock the owner out
     *    ([refuseTightening]).
     */
    fun setupDefault(current: Security, canCheck: Boolean, alreadyPaired: Boolean): Security =
        when {
            alreadyPaired -> current
            // No way to check: the setup adds no lock, and never removes one
            // the owner already had (availability can be transiently busy).
            !canCheck -> current
            else -> current.copy(appLock = true)
        }

    /**
     * Whether notification CONTENT must be redacted. This is the single rule
     * every notifier uses:
     *  - App lock or "Hide memory lists and chat history" say the owner does
     *    not want the words where someone else can read them;
     *  - a phone whose own screen lock is NOT secure has no lock between a
     *    notification and a stranger, so App lock off must not mean "show the
     *    words on the lock screen" (M12). Android's `VISIBILITY_PRIVATE` still
     *    shows private content on a swipe-only lock screen; the redacted
     *    public version is used in that state too.
     *
     * [deviceSecure] is `KeyguardManager.isDeviceSecure()`; callers that
     * cannot read it pass false (redact - the safe direction).
     */
    fun notificationsLocked(s: Security, deviceSecure: Boolean): Boolean =
        s.appLock || s.privateLists || !deviceSecure

    /**
     * What to do after a check. [Stop.say] is null when nothing needs saying.
     * [Stop.offerLockSettings]: the fix is in Android's own settings, so the
     * message comes with a button that opens them ([OPEN_LOCK_SETTINGS]).
     */
    sealed interface Verdict {
        data object Go : Verdict
        data class Stop(val say: String?, val offerLockSettings: Boolean = false) : Verdict
    }

    /**
     * After the check for an approval. Only a confirmed check lets it through.
     *
     * UNAVAILABLE - this phone has no way to check - refuses, whatever the
     * settings say: the owner's "no lock, no risky approval" (2026-09-25).
     * With no lock turned on only a risky approval comes here
     * ([approvalNeedsCheck]), and it used to go through without a check; a
     * phone anyone can pick up and unlock was a way round the one check that
     * matters. The sentence says how to fix it, with a button that opens
     * Android's settings. The PC says the same about Windows Hello
     * (lock/rules.rs `NO_HELLO_NO_RISKY`, jarvis_owner_check.NOT_SET_UP).
     */
    fun afterApprovalCheck(s: Security, outcome: CheckOutcome): Verdict = when (outcome) {
        CheckOutcome.CONFIRMED -> Verdict.Go
        CheckOutcome.CANCELLED -> Verdict.Stop(null)
        CheckOutcome.FAILED -> Verdict.Stop(CHECK_NOT_SHOWN)
        CheckOutcome.UNAVAILABLE ->
            if (s.anyLockOn) {
                Verdict.Stop(noCheckSentence(s.method, APPROVAL_LEAD), offerLockSettings = true)
            } else {
                Verdict.Stop(NO_SCREEN_LOCK, offerLockSettings = true)
            }
    }

    /**
     * True when [text] is one of [afterApprovalCheck]'s "this phone cannot
     * check" sentences, so the notice that shows it offers
     * [OPEN_LOCK_SETTINGS]. Matched on the whole sentence: nothing else the
     * app says gets the button.
     */
    fun offersLockSettings(text: String?): Boolean =
        text != null && (
            text == NO_SCREEN_LOCK ||
                CheckMethod.entries.any { text == noCheckSentence(it, APPROVAL_LEAD) }
            )

    /**
     * The warning on the Security screen while this phone cannot check.
     * [Security.anyLockOn] decides what it covers: with no lock on, only risky
     * approvals are held.
     */
    fun noCheckWarning(s: Security): String =
        if (s.anyLockOn) {
            noCheckSentence(
                s.method,
                "Approvals that need the check are refused for now, and the app " +
                    "lock and hidden lists stay shut.",
            )
        } else {
            noCheckSentence(s.method, "Risky approvals are refused for now.")
        }

    /**
     * What "Hide memory lists and chat history" hides - the SAME sentence as
     * the desktop's `PRIVATE_HIDES` (security-settings.js; continuity audit
     * 2026-09-26, #1). SecurityRulesTest and the desktop's tests/security.mjs
     * check each other's copy.
     */
    const val PRIVATE_HIDES = "Your memory lists, chat history and deep questions, the " +
        "words of your timers, reminders and lists, the morning briefing's lines and what a " +
        "focus session is on stay hidden until you confirm it is you. Their notifications say " +
        "only what kind of thing is due."

    private const val APPROVAL_LEAD = "Nothing was approved."

    /**
     * A risky approval on a phone with no screen lock and no lock turned on
     * in Atlas (the owner's decision, 2026-09-25). The PC's words for
     * Windows Hello have the same shape.
     */
    const val NO_SCREEN_LOCK =
        "Nothing was approved. This phone has no screen lock, so Atlas cannot check it is you, " +
            "and risky approvals are refused until it has one. Set a screen lock in Android's " +
            "Settings (Security, Screen lock) to approve risky actions."

    /** The button beside a "this phone cannot check" notice. */
    const val OPEN_LOCK_SETTINGS = "Open screen-lock settings"

    /**
     * After the check asked for before a loosening, or before Show or
     * Unlock. Only a real confirmation lets it through: a phone that cannot
     * check cannot loosen, or anyone holding it could turn the locks off
     * and then approve.
     */
    fun afterOwnerCheck(method: CheckMethod, outcome: CheckOutcome, what: String): Verdict = when (outcome) {
        CheckOutcome.CONFIRMED -> Verdict.Go
        CheckOutcome.CANCELLED -> Verdict.Stop(null)
        CheckOutcome.FAILED -> Verdict.Stop("The fingerprint or PIN check could not be shown just now, so $what. Try again in a moment.")
        CheckOutcome.UNAVAILABLE -> Verdict.Stop(noCheckSentence(method, what.replaceFirstChar { it.uppercase() } + "."))
    }

    /**
     * True when screenshots, screen recording and casting of Atlas are
     * blocked (Android's FLAG_SECURE, set in MainActivity; apps security
     * audit L5, the owner's decision 2026-09-25). On while App lock or "Hide
     * memory lists and chat history" is on: both say the owner does not want
     * what Atlas shows seen by someone else, and a screenshot, a recording
     * or a cast screen is another way to see it. The whole app, not chosen
     * screens: memory, history and answers are on most of them. Off with
     * both off, so nothing changes for an owner who asked for neither. The
     * recent-apps picture is blank under the same rule.
     *
     * [keyShown]: the pairing token is shown in plain letters on the pairing
     * screen ("Show token", phone walk-through C8, 2026-09-27). While it is,
     * the screen cannot be captured whatever the settings say - the token is
     * the one secret that opens Atlas - and the rule falls back to the
     * settings the moment it is hidden again.
     *
     * [handoffShown]: "Solve it here" shows a live picture of the PC's
     * browser window (the owner's decision of 2026-09-28: never saved on
     * either side), so it cannot be captured either while it shows.
     *
     * [formPictureShown]: an approval card shows the picture of a web form
     * Atlas filled in (the owner's decision of 2026-09-30, FormReview; never
     * saved, not cleaned), so same rule while it shows.
     *
     * [codeShown]: a backup's ONE-TIME RECOVERY CODE is on screen
     * ([Backup.codeShown], raised by BackupPlate's RecoveryCodeDialog). The
     * code is the only thing that opens a backup holding memory, chat history
     * and settings, Atlas keeps no copy of it, and it is shown once - so a
     * screenshot, a screen recording, a cast, or the recent-apps picture taken
     * with the dialog up is the whole key (privacy audit P-3, 2026-10-27). The
     * same shape as [keyShown], which already covers the pairing code.
     */
    fun blockScreenCapture(
        s: Security,
        keyShown: Boolean = false,
        handoffShown: Boolean = false,
        formPictureShown: Boolean = false,
        codeShown: Boolean = false,
    ): Boolean =
        (!s.allowCapture && (s.appLock || s.privateLists)) ||
            keyShown || handoffShown || formPictureShown || codeShown

    /**
     * True when going from [from] to [to] weakens anything. Any one field is
     * enough: a change that tightens one thing and loosens another still
     * needs the check.
     */
    fun loosens(from: Security, to: Security): Boolean =
        (from.appLock && !to.appLock) ||
            to.relockAfter.ms > from.relockAfter.ms ||
            approvalRank(to.approvals) < approvalRank(from.approvals) ||
            (from.privateLists && !to.privateLists) ||
            (from.method == CheckMethod.FINGERPRINT_ONLY && to.method == CheckMethod.FINGERPRINT_OR_PIN) ||
            (!from.swipeDecides && to.swipeDecides) ||
            (from.liveEnd == LiveEnd.APP_LOCK && to.liveEnd == LiveEnd.SCREEN_LOCK) ||
            (!from.screenRead && to.screenRead) ||
            (!from.headsetStartsLive && to.headsetStartsLive) ||
            (!from.assistantAction.opensMic && to.assistantAction.opensMic) ||
            (!from.allowCapture && to.allowCapture) ||
            ScreenNever.removes(from.neverApps, to.neverApps)

    /**
     * True when the lock itself changes: what counts as you, or whether the
     * fingerprint also works with Atlas's own lock. Any such change asks for
     * the CURRENT lock first, even a stricter one (the owner, 2026-12-26) -
     * or someone holding the unlocked phone could set a PIN of their own.
     */
    fun lockChanged(from: Security, to: Security): Boolean =
        from.method != to.method || from.atlasFingerprint != to.atlasFingerprint

    /**
     * How much asking each choice does, smallest first: Small cards, then
     * Risky only (today's rule), then Every approval. Moving DOWN this ladder
     * is a loosening, so it asks for the fingerprint or PIN first.
     */
    fun approvalRank(mode: ApprovalCheck): Int = when (mode) {
        ApprovalCheck.SMALL -> 0
        ApprovalCheck.RISKY -> 1
        ApprovalCheck.EVERY -> 2
    }

    /**
     * Why a tightening cannot be taken, or null when it can. [availability]
     * is what the phone says about [to]'s method.
     *
     * Only a change that would lock the owner out is refused: turning
     * anything on when the phone has no way to check at all. Everything
     * else tightens at once.
     */
    fun refuseTightening(to: Security, availability: CheckAvailability): String? {
        if (!to.anyLockOn) return null
        return when (availability) {
            CheckAvailability.READY, CheckAvailability.NOT_NOW -> null
            CheckAvailability.NO_HARDWARE ->
                if (to.method == CheckMethod.FINGERPRINT_ONLY) {
                    "This phone has no fingerprint sensor that Android rates as strong, " +
                        "so Fingerprint only would lock you out. Nothing was changed."
                } else {
                    "This phone cannot check a fingerprint or PIN, so this lock would " +
                        "lock you out. Nothing was changed."
                }
            CheckAvailability.NOT_SET_UP ->
                if (to.method == CheckMethod.FINGERPRINT_ONLY) {
                    "Add a fingerprint in Android's Settings first (Security), then " +
                        "choose Fingerprint only. Nothing was changed."
                } else {
                    "Set a screen lock in Android's Settings first (Security, Screen lock), " +
                        "then turn this on. Nothing was changed."
                }
        }
    }

    /** The sentence for "the chosen method cannot check on this phone". */
    fun noCheckSentence(method: CheckMethod, lead: String): String =
        if (method == CheckMethod.FINGERPRINT_ONLY) {
            "$lead This phone has no fingerprint set up, and you chose Fingerprint only. " +
                "Add a fingerprint in Android's Settings (Security)."
        } else {
            "$lead This phone has no screen lock, so Atlas cannot check it is you. " +
                "Set one in Android's Settings (Security, Screen lock)."
        }

    /** What the lock screen says opens Atlas. */
    fun lockedDetail(s: Security): String {
        val own = s.method.ownLock
        return when {
            own != null && s.atlasFingerprint -> "Use your fingerprint or Atlas ${own.word} to open it."
            own != null -> "Use your Atlas ${own.word} to open it."
            s.method == CheckMethod.FINGERPRINT_ONLY -> "Use your fingerprint to open it."
            else -> "Use your fingerprint or the phone's PIN, pattern or password to open it."
        }
    }

    /** One line for the Security card on Checks. */
    fun summary(s: Security): String {
        val swipeOff = (if (s.swipeDecides) "" else " $SWIPE_OFF_SUMMARY") +
            (if (s.appLock && s.liveEnd == LiveEnd.SCREEN_LOCK) " $LIVE_END_SUMMARY" else "")
        if (!s.anyLockOn) {
            return when (s.approvals) {
                ApprovalCheck.SMALL -> "Off. Your fingerprint or PIN is asked for risky approvals only, " +
                    "apart from the small read-only ones.$swipeOff"
                else -> "Off. Your fingerprint or PIN is asked for risky approvals only.$swipeOff"
            }
        }
        val parts = buildList {
            add(if (s.appLock) "App lock on (${s.relockAfter.label.lowercase()})" else "App lock off")
            add(
                when (s.approvals) {
                    ApprovalCheck.EVERY -> "every approval asks"
                    ApprovalCheck.RISKY -> "risky approvals ask"
                    ApprovalCheck.SMALL -> "risky approvals ask, apart from small ones"
                },
            )
            if (s.privateLists) add("memory lists hidden")
            if (s.method == CheckMethod.FINGERPRINT_ONLY) add("fingerprint only")
            s.method.ownLock?.let { add("Atlas's own ${it.word}") }
        }
        return parts.joinToString(", ").replaceFirstChar { it.uppercase() } + "." + swipeOff
    }

    /**
     * Does Atlas Live on this phone end now, and why ("app_lock" or
     * "screen_lock", the PC's end reasons) - or null. [appLockWouldLock]:
     * App lock would lock Atlas now ([LockSession.wouldLock]);
     * [screenLocked]: the phone's own screen lock is on (Android's
     * KeyguardManager.isDeviceLocked). With App lock off, nothing here ends
     * Live - as before the setting existed.
     */
    fun liveEndsNow(s: Security, appLockWouldLock: Boolean, screenLocked: Boolean): String? {
        if (!s.appLock) return null
        return when (s.liveEnd) {
            LiveEnd.APP_LOCK -> if (appLockWouldLock) "app_lock" else null
            LiveEnd.SCREEN_LOCK -> if (screenLocked) "screen_lock" else null
        }
    }

    /** The Security screen's "End Live when" setting, and what it does. */
    const val LIVE_END_TITLE = "End Live when"
    const val LIVE_END_DETAIL =
        "While App lock is on. \"When App lock would ask again\" ends Atlas Live after " +
            "\"Lock again after\" away from Atlas. \"Only when the phone's screen locks\" lets " +
            "you use other apps while you talk, and ends Live when the phone locks. Choosing " +
            "that asks for your fingerprint or PIN."

    /** Said on Checks' Security line when Live ends only at the screen lock. */
    const val LIVE_END_SUMMARY = "Live ends only when the phone's screen locks."

    /** Said on Checks' Security line when swiping is off. */
    const val SWIPE_OFF_SUMMARY = "Swiping to decide is off."

    /** The Security screen's switch, and what it does. */
    const val SWIPE_TITLE = "Swipe to approve or deny"
    const val SWIPE_DETAIL =
        "On cards your PC marks as safe for a quick gesture, swipe right to approve " +
            "and left to deny. Off, every card is decided with its buttons only. " +
            "Turning it back on asks for your fingerprint or PIN."

    const val CHECK_NOT_SHOWN =
        "The fingerprint or PIN check could not be shown just now, so nothing was sent. " +
            "Try again in a moment."

    // ------------------------------------------------------------ storage --

    /** The settings as the strings [ClientSettings] saves. Nothing here is secret. */
    fun toStored(s: Security): Map<String, String> = mapOf(
        KEY_APP_LOCK to s.appLock.toString(),
        KEY_RELOCK to s.relockAfter.wire,
        KEY_APPROVALS to s.approvals.wire,
        KEY_PRIVATE to s.privateLists.toString(),
        KEY_METHOD to s.method.wire,
        KEY_SWIPE to s.swipeDecides.toString(),
        KEY_LIVE_END to s.liveEnd.wire,
        KEY_SCREEN_READ to s.screenRead.toString(),
        KEY_HEADSET_LIVE to s.headsetStartsLive.toString(),
        KEY_HEADSET_ACTION to s.headsetAction.wire,
        KEY_ASSISTANT_ACTION to s.assistantAction.wire,
        KEY_NEVER_APPS to ScreenNever.toStored(s.neverApps),
        KEY_ALLOW_CAPTURE to s.allowCapture.toString(),
        KEY_ATLAS_FINGERPRINT to s.atlasFingerprint.toString(),
    )

    /**
     * Back from storage. A value that cannot be read falls back to the
     * default for that one setting - which is today's behaviour, never
     * something looser than it.
     */
    fun fromStored(get: (String) -> String?): Security = Security(
        appLock = get(KEY_APP_LOCK) == "true",
        relockAfter = RelockAfter.fromWire(get(KEY_RELOCK)),
        approvals = ApprovalCheck.fromWire(get(KEY_APPROVALS)),
        privateLists = get(KEY_PRIVATE) == "true",
        method = CheckMethod.fromWire(get(KEY_METHOD)),
        // Missing or unreadable reads as on: the behaviour before the
        // setting existed, never something looser than it.
        swipeDecides = get(KEY_SWIPE) != "false",
        liveEnd = LiveEnd.fromWire(get(KEY_LIVE_END)),
        // Missing or unreadable reads as OFF: the stricter reading.
        screenRead = get(KEY_SCREEN_READ) == "true",
        // Missing or unreadable reads as OFF: the press only opens the screen.
        headsetStartsLive = get(KEY_HEADSET_LIVE) == "true",
        headsetAction = WayAction.fromWire(get(KEY_HEADSET_ACTION), WayAction.BACKGROUND),
        // A stored "chat" under the old key was usually only the old default
        // being saved with everything else, so it does not count as a choice.
        assistantAction = WayAction.fromWire(
            get(KEY_ASSISTANT_ACTION) ?: get(KEY_ASSISTANT_ACTION_OLD)?.takeIf { it != WayAction.CHAT.wire },
            WayAction.LISTEN,
        ),
        neverApps = ScreenNever.fromStored(get(KEY_NEVER_APPS)),
        // Missing or unreadable reads as OFF: screenshots stay blocked.
        allowCapture = get(KEY_ALLOW_CAPTURE) == "true",
        // Missing or unreadable reads as OFF: only the Atlas PIN or pattern.
        atlasFingerprint = get(KEY_ATLAS_FINGERPRINT) == "true",
    )

    const val KEY_APP_LOCK = "security_app_lock"
    const val KEY_RELOCK = "security_relock_after"
    const val KEY_APPROVALS = "security_approvals"
    const val KEY_PRIVATE = "security_private_lists"
    const val KEY_METHOD = "security_method"
    const val KEY_SWIPE = "security_swipe_decides"
    const val KEY_LIVE_END = "security_live_end"
    const val KEY_SCREEN_READ = "security_screen_read"
    const val KEY_HEADSET_LIVE = "headset_starts_live"
    const val KEY_HEADSET_ACTION = "security_headset_action"
    const val KEY_ASSISTANT_ACTION = "security_assistant_call"

    /** The key before 2026-12-31, when "Open Atlas" was the default. Read only. */
    const val KEY_ASSISTANT_ACTION_OLD = "security_assistant_action"
    const val KEY_NEVER_APPS = "security_never_apps"
    const val KEY_ALLOW_CAPTURE = "security_allow_capture"
    const val KEY_ATLAS_FINGERPRINT = "security_atlas_fingerprint"

    const val METHOD_DETAIL =
        "\"Same as this phone\" uses your fingerprint, or the phone's PIN, pattern or password. " +
            "An Atlas PIN or pattern is separate and only opens Atlas. Face unlock counts only " +
            "if Android rates this phone's face unlock as secure enough for apps; on many " +
            "phones it does not, and Atlas cannot change that. Changing any of this asks for " +
            "your current lock first."

    const val ALLOW_CAPTURE_TITLE = "Allow screenshots while locked"
    const val ALLOW_CAPTURE_DETAIL =
        "Off: screenshots, recordings and casting are blocked while App lock or " +
            "hidden memory lists are on. On: they work, but a pairing code, a backup " +
            "recovery code and \"Solve it here\" are still never captured. Turning it " +
            "on asks for your fingerprint or PIN. You can also say \"allow screenshots\" " +
            "or \"block screenshots again\" in chat."
}

/**
 * The app lock's clock: whether Atlas is unlocked right now, and whether
 * Mind's private lists are showing. One per process, fed monotonic times
 * (`SystemClock.elapsedRealtime`) by the activity. Nothing here is saved,
 * so a restarted app always starts locked.
 *
 * The one subtle part is the fingerprint or PIN check itself. Android's PIN
 * screen is a separate window, so asking for the PIN takes Atlas out of
 * sight for a few seconds - which with "Straight away" would lock the app
 * the moment it had been unlocked. So an absence that happens during a
 * check is decided when the check ends: a confirmed check means the owner
 * is here and the absence does not count; anything else means it counts
 * from when they left.
 */
class LockSession {
    var unlocked: Boolean = false
        private set

    /** Mind's private lists are showing. Hidden again whenever the app relocks. */
    var privateShown: Boolean = false
        private set

    private var awayFrom: Long? = null
    private var awayBeforeCheck: Long? = null
    private var inSight = true
    private var checking = false

    /** Whether the whole app should be behind the lock screen now. */
    fun locked(s: Security): Boolean = s.appLock && !unlocked

    /** Whether Mind's private lists should be hidden now. */
    fun privateHidden(s: Security): Boolean = s.privateLists && !privateShown

    /**
     * Whether App lock WOULD lock Atlas now, were it brought back in sight:
     * locked already, or out of sight for "Lock again after" or longer (a
     * fingerprint or PIN check under way does not count). Asks nothing and
     * changes nothing. Atlas Live on this phone ends then.
     */
    fun wouldLock(nowMs: Long, s: Security): Boolean {
        if (!s.appLock) return false
        if (!unlocked) return true
        if (checking) return false
        val from = awayFrom ?: return false
        val away = nowMs - from
        return away < 0 || away >= s.relockAfter.ms
    }

    /** Atlas went out of sight (not a rotation - the activity checks that). */
    fun left(nowMs: Long) {
        inSight = false
        if (awayFrom == null) awayFrom = nowMs
    }

    /** Atlas is back in sight. */
    fun returned(nowMs: Long, s: Security) {
        inSight = true
        if (checking) return
        settle(nowMs, s)
    }

    fun beginCheck() {
        checking = true
        awayBeforeCheck = awayFrom
    }

    /** The check ended. [nowMs] and [s] decide an absence that happened during it. */
    fun endCheck(outcome: CheckOutcome, nowMs: Long, s: Security) {
        checking = false
        if (outcome == CheckOutcome.CONFIRMED) {
            // The owner just proved they are here, so an absence that began
            // during the check was the check (Android's PIN screen). Cleared
            // whether or not Atlas is back in sight yet: the success can
            // arrive a moment before the activity is shown again. An absence
            // from before the check - there should not be one - still counts.
            awayFrom = awayBeforeCheck
            if (inSight) settle(nowMs, s)
            return
        }
        if (inSight) settle(nowMs, s)
    }

    fun unlock() {
        unlocked = true
    }

    fun showPrivate() {
        privateShown = true
    }

    /** Turning the app lock on: the owner is the one holding the phone, so stay open. */
    fun lockTurnedOn() {
        unlocked = true
    }

    private fun settle(nowMs: Long, s: Security) {
        val from = awayFrom ?: return
        awayFrom = null
        val away = nowMs - from
        // A clock that went backwards is treated as a long absence: the
        // safe direction.
        if (away < 0 || away >= s.relockAfter.ms) {
            unlocked = false
            privateShown = false
        }
    }
}
