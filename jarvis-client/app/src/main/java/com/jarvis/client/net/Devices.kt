package com.jarvis.client.net

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.longOrNull
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * Settings -> Devices on the phone (docs/PAIRING-DESIGN.md §6.4, §7.2): every
 * device that has its own key, with Remove, and the old shared key's row.
 * The shapes and the words; [com.jarvis.client.ui.screens.DevicesSection]
 * draws them. Pure Kotlin, so the JVM tests read it.
 *
 * Never a key and never a hash in any of this - the PC does not send them.
 */
object Devices {

    const val PATH = "/api/devices"
    const val REMOVE_PATH = "/api/devices/remove"
    const val LABEL_PATH = "/api/devices/label"
    const val SHARED_PATH = "/api/devices/shared"

    /** This phone tells the PC how full its battery is (battery both ways, 2026-12-12). */
    const val BATTERY_PATH = "/api/devices/battery"

    /** One-button clipboard push (2026-12-12): this phone's button, and the PC's holding slot for it. */
    const val CLIP_PUSH_PATH = "/api/clip/push"
    const val CLIP_INBOX_PATH = "/api/clip/inbox"
    const val CLIP_CLEAR_PATH = "/api/clip/clear"

    /** This phone asks how full the PC's battery is. A read. */
    const val PC_BATTERY_PATH = "/api/pc/battery"

    /**
     * Every route [JarvisApi.devicesPost] is allowed to send.
     *
     * One list, checked in one place, because the alternative has already cost
     * a feature: the label route was added to this object but not to the guard
     * inside `devicesPost`, so "Name this device…" never left the phone. It
     * failed locally with "not a devices route" - an answer the UI then
     * reported as *"Your PC answered in a way this app can't read"*, sending
     * the owner to run `apply-patches.ps1` against a PC that was perfectly up to
     * date. Measured 2026-10-10 (`docs/ANDROID-PAIRED-AUDIT-2026-10-10.md`).
     */
    val POST_PATHS: Set<String> = setOf(REMOVE_PATH, LABEL_PATH, SHARED_PATH, BATTERY_PATH, CLIP_PUSH_PATH, CLIP_CLEAR_PATH, DeviceCleanup.PATH)

    const val SHARED_PROMPT_RETIRE =
        "Your phone now signs risky approvals. Retire the old shared key now so unverified devices cannot approve risky actions."

    data class Device(
        val id: String,
        val name: String,
        val kind: String,
        val created: Long?,
        val lastSeen: Long?,
        val thisDevice: Boolean,
        val removable: Boolean,
        /**
         * The owner's own name for this device (docs/MULTI-DEVICE-DESIGN.md,
         * the first slice): what he typed on the PC or on the phone, kept
         * beside the key. Empty on the wire when there is none - which is how
         * every device read before this feature arrived reads too, so an older
         * PC needs nothing from here.
         */
        val label: String = "",
        /**
         * What to put on screen: the label when there is one, else the name
         * the device gave itself at pairing ("Pixel 9"). Sent by the PC
         * (`shown`), so this phone and the PC's Settings page can never word
         * one device differently; computed here only for a PC too old to send
         * it, which is exactly `label ?: name`.
         */
        val shown: String = "",
        /**
         * Signed approvals (design §11): "waiting", "true" or "false" -
         * null when the PC's row has no such field (an older PC).
         */
        val approvalKey: String? = null,
        /**
         * What the owner switched OFF for this phone on the PC (the per-phone
         * abilities page, 2026-12-11), each as the PC's own words
         * ("Send files and photos to this PC"). Empty when everything is on,
         * which is also how an older PC reads. The phone only SHOWS this: the
         * switches are changed on the PC, so a phone can never widen itself.
         */
        val abilitiesOff: List<String> = emptyList(),
        /** Another phone's battery as the PC last heard it (0-100), or null. */
        val batteryPercent: Int? = null,
        val batteryCharging: Boolean = false,
    ) {
        /** The name to show, working the same way on an older PC. */
        val displayName: String get() = shown.ifBlank { label.ifBlank { name } }
    }

    data class Shared(
        val retired: Boolean,
        val retiredAt: Long?,
        /**
         * A device holds a key of its own, so the old shared key now works
         * from this PC only - whether or not the owner ever pressed Retire
         * (backend 2026-10-05). False on an older PC that does not say.
         */
        val firstPairOnly: Boolean = false,
        val lastOtherSeen: Long?,
        val lastOtherAddress: String?,
    )

    data class View(
        /** "pc", "shared", or this device's id. */
        val you: String?,
        val devices: List<Device>,
        val shared: Shared?,
        val pairingAvailable: Boolean,
        val pairingWhyNot: String?,
    ) {
        /** True when this phone talks with a key of its own, not the old shared one. */
        val usesOwnKey: Boolean get() = you != null && you != "pc" && you != "shared"
    }

    private fun JsonObject?.str(key: String): String? =
        (this?.get(key) as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull

    private fun JsonObject?.long(key: String): Long? =
        (this?.get(key) as? JsonPrimitive)?.takeIf { !it.isString }?.longOrNull

    private fun JsonObject?.bool(key: String): Boolean? =
        (this?.get(key) as? JsonPrimitive)?.takeIf { !it.isString }?.booleanOrNull

    /** `approval_key`: true, false or "waiting" on the wire; anything else is "not said". */
    private fun approvalKeyOf(el: kotlinx.serialization.json.JsonElement?): String? {
        val p = el as? JsonPrimitive ?: return null
        if (p.isString) return p.content.takeIf { it == "waiting" || it == "true" || it == "false" }
        return p.booleanOrNull?.toString()
    }

    /** `GET /api/devices`, read. A row without an id or a name is left out. */
    fun parse(obj: JsonObject): View {
        val you = obj.str("you")
        val rows = (obj["devices"] as? JsonArray).orEmpty().mapNotNull { el ->
            val o = el as? JsonObject ?: return@mapNotNull null
            val id = o.str("id") ?: return@mapNotNull null
            val name = o.str("name") ?: return@mapNotNull null
            Device(
                id = id,
                name = name,
                kind = o.str("kind") ?: "phone",
                created = o.long("created"),
                lastSeen = o.long("last_seen"),
                thisDevice = o.bool("this_device") == true || (you != null && id == you),
                removable = o.bool("removable") == true && id != "pc",
                label = o.str("label").orEmpty(),
                shown = o.str("shown").orEmpty(),
                approvalKey = approvalKeyOf(o["approval_key"]),
                batteryPercent = ((o["battery"] as? JsonObject)?.long("percent"))?.toInt()?.takeIf { it in 0..100 },
                batteryCharging = (o["battery"] as? JsonObject).bool("charging") == true,
                abilitiesOff = (o["abilities"] as? JsonArray).orEmpty().mapNotNull { a ->
                    val ao = a as? JsonObject ?: return@mapNotNull null
                    if (ao.bool("on") == false) ao.str("what") ?: ao.str("id") else null
                },
            )
        }
        val s = obj["shared"] as? JsonObject
        val shared = s?.let {
            Shared(
                retired = it.bool("retired") == true,
                retiredAt = it.long("retired_at"),
                firstPairOnly = it.bool("first_pair_only") == true,
                lastOtherSeen = it.long("last_other_seen"),
                lastOtherAddress = it.str("last_other_address"),
            )
        }
        val pairing = obj["pairing"] as? JsonObject
        return View(
            you = you,
            devices = rows,
            shared = shared,
            pairingAvailable = pairing.bool("available") == true,
            pairingWhyNot = pairing.str("why_not"),
        )
    }

    // ── Words ─────────────────────────────────────────────────────────────

    const val MISSING = "Your PC's Atlas does not have a device list yet."

    /**
     * What this card says when the phone has NOT reached the PC at all, which
     * is a different fact from [MISSING] and used to be reported as it.
     *
     * Before 2026-10-28 the row drew [MISSING] whenever `JarvisRuntime.version`
     * was null - and that is null both for a genuinely old PC *and* for a PC
     * that is simply not answering. So a paired phone whose PC was off, asleep,
     * or logged out of Tailscale was told its Atlas "does not have a device
     * list yet": a claim about the PC that the phone had no evidence for, on
     * the one card that could have said what to do instead.
     */
    const val NOT_REACHED = "This phone cannot reach your PC right now, so its list of devices is not shown here."

    /**
     * The one sentence choosing between [MISSING] and [NOT_REACHED] - a pure
     * function, so the choice is tested without a screen
     * (`PairFromSettingsTest`). [versionKnown] is whether the phone has read
     * the PC's version at all: false means "not reached", never "too old".
     */
    fun notShown(versionKnown: Boolean): String = if (versionKnown) MISSING else NOT_REACHED

    /**
     * "Pair with your PC" - the way BACK INTO pairing from Settings, added
     * 2026-10-28 after the owner reported his phone would not pair and
     * "Settings has nothing for pair/reconnect to the PC".
     *
     * It was true. Settings' only pairing-adjacent control was
     * [UNPAIR_BUTTON] - which DESTROYS the pairing and then tells the owner to
     * "pair again" - and the two non-destructive ways back to the pair screen
     * were both unreachable by name: the Home status line (which looks like
     * text, not a button) and "Platform checks" -> "Change desktop or token".
     * Meanwhile the pairing screen is drawn only while `!paired || repairing`,
     * so a phone that still holds a token - exactly the state a rotated key, a
     * reinstalled PC or a moved address leaves it in - never saw it again.
     *
     * The words are the pair screen's own ("Pair with your desktop"), with
     * "PC" because that is the word the Devices card and the owner both use.
     */
    const val PAIR_BUTTON = "Pair with your PC"

    /** Under [PAIR_BUTTON]: what it does, and the promise that it is safe. */
    const val PAIR_HELP =
        "Pair this phone again, or change which PC it talks to. " +
            "Your saved PC and token stay until new ones connect."

    const val SHARED_ROW = "Old shared key - used by this PC, and by devices paired before per-device keys."

    /**
     * The row's line once the first device has a key of its own, so the shared
     * key now works on this PC only - the PC's own words (`DEVICES_WORDS[
     * "shared_first_pair_row"]`, 2026-10-05). Not "Retired": nobody retired it,
     * and saying so would teach the owner the wrong thing about what to do.
     */
    const val SHARED_FIRST_PAIR_ROW =
        "The first device has its own key, so the old shared key now works on this PC only."

    const val THIS_PHONE = "This phone"

    /** "Remove Pixel 9? ..." - asked in place before anything is sent. */
    fun removeQuestion(device: Device): String =
        if (device.thisDevice) {
            "Remove this phone? This phone will stop reaching Atlas at once and go back to the pairing screen."
        } else {
            "Remove ${device.displayName}? It stops reaching Atlas at once. To use it again, pair it again with " +
                "the QR code."
        }

    /**
     * The line under a device's name: "phone · paired 3 Sep · last active 2 min ago".
     *
     * "LAST ACTIVE", NOT "LAST USED" (phone field test, 2026-10-29, REPORT.md
     * B6). The PC writes `last_seen` on ANY request the device makes, at most
     * once a minute (`jarvis_devices.wrap_token_ok` -> `_note_seen`), and this
     * app's own background reads count (the approval check runs all day; the
     * model check, every 90 seconds, only while the app is in sight). So the number is "when this phone last
     * checked in with the PC", and a phone sitting in a pocket with the app
     * open read "last used just now" beside a phone the owner had not touched.
     * The old wording claimed deliberate use, which the number cannot support.
     */
    /**
     * "Switched off on your PC: ...", or null when everything is on. Words
     * for the Devices screen; the switches themselves are on the PC.
     */
    fun abilitiesLine(device: Device): String? =
        if (device.abilitiesOff.isEmpty()) null
        else "Switched off on your PC: " + device.abilitiesOff.joinToString("; ") + "."

    /** One phone's battery line from the PC's list, or null. */
    fun batteryLineOf(device: Device): String? = batteryLine(device.batteryPercent, device.batteryCharging)

    /** The body of `POST /api/devices/battery`: a whole number and a yes/no, nothing else. */
    fun batteryBody(percent: Int, charging: Boolean): String =
        JsonObject(
            mapOf("percent" to JsonPrimitive(percent.coerceIn(0, 100)), "charging" to JsonPrimitive(charging)),
        ).toString()

    /** "Battery 83% and charging", or null when the PC did not say. */
    fun batteryLine(percent: Int?, charging: Boolean): String? =
        if (percent == null || percent !in 0..100) null
        else "Battery $percent%" + if (charging) " and charging" else ""

    /**
     * What `GET /api/pc/battery` said, in words. A PC with no battery (most
     * desktops) is an answer, not an error. Null when the answer cannot be read.
     */
    fun pcBatteryLine(obj: JsonObject?): String? {
        if (obj == null || obj.bool("ok") != true) return null
        if (obj.bool("present") != true) return "This PC has no battery."
        val line = batteryLine(obj.long("percent")?.toInt(), obj.bool("charging") == true) ?: return null
        return "This PC: " + line.replaceFirst("Battery", "battery")
    }

    /** The most a clipboard push may carry; the PC refuses more. */
    const val CLIP_MAX_CHARS = 20_000

    /** The body of `POST /api/clip/push`: the text and nothing else. */
    fun clipPushBody(text: String): String =
        JsonObject(mapOf("text" to JsonPrimitive(text))).toString()

    const val CLIP_CLEAR_BODY = """{"which":"to_phone"}"""

    /** Why a clipboard cannot be sent before it leaves the phone, or null. */
    fun clipProblem(text: String?): String? = when {
        text.isNullOrBlank() -> "Your clipboard is empty, so there is nothing to send."
        text.length > CLIP_MAX_CHARS -> "That is too long to send (the most is $CLIP_MAX_CHARS characters)."
        else -> null
    }

    /** What the PC said about a push, in words. The PC's own sentence wins. */
    fun clipPushSaid(code: Int, body: JsonObject?): String = when (code) {
        200 -> "Sent to your PC. It waits there for ten minutes, and nothing changes on the PC until you press Copy."
        423 -> body.str("error") ?: "Sending your clipboard is switched off for this phone on your PC."
        else -> body.str("error") ?: "Your PC did not take that. Nothing was sent."
    }

    /** What the PC is holding for this phone: the text, or null when nothing waits. */
    fun clipInbox(obj: JsonObject?): String? =
        if (obj?.bool("has") == true) obj.str("text")?.takeIf { it.isNotEmpty() } else null

    /** "Your PC sent 11 characters", for the Copy card. */
    fun clipInboxLine(chars: Int): String =
        "Your PC sent " + (if (chars == 1) "1 character" else "$chars characters") + ". It waits for ten minutes."

    /** Said under the list: where these switches are. */
    const val ABILITIES_HELP = "What each phone may do is switched on or off on your PC, in Settings, Devices."

    fun detailLine(device: Device, nowSec: Long, locale: Locale = Locale.getDefault()): String {
        val parts = mutableListOf(if (device.kind == "pc") "PC" else device.kind)
        device.created?.let { parts += "paired " + day(it, locale) }
        device.lastSeen?.let { parts += "last active " + ago(nowSec - it) }
        return parts.joinToString(" · ")
    }

    /** "3 Sep". */
    fun day(sec: Long, locale: Locale = Locale.getDefault()): String =
        SimpleDateFormat("d MMM", locale).format(Date(sec * 1000L))

    /** "just now", "4 minutes ago", "2 hours ago", "3 days ago". */
    fun ago(seconds: Long): String {
        val s = seconds.coerceAtLeast(0L)
        fun n(v: Long, unit: String) = if (v == 1L) "1 $unit ago" else "$v ${unit}s ago"
        return when {
            s < 60L -> "just now"
            s < 3_600L -> n(s / 60L, "minute")
            s < 86_400L -> n(s / 3_600L, "hour")
            else -> n(s / 86_400L, "day")
        }
    }

    /** The shared key row's state line (design §7.1's three states, plus the
     *  first-pairing one the backend reports from 2026-10-05). */
    fun sharedLine(shared: Shared, nowSec: Long, locale: Locale = Locale.getDefault()): String = when {
        shared.retired ->
            "Retired" + (shared.retiredAt?.let { " on " + day(it, locale) } ?: "") +
                " - it now works on this PC only."
        shared.firstPairOnly -> SHARED_FIRST_PAIR_ROW
        shared.lastOtherSeen != null && nowSec - shared.lastOtherSeen < 30L * 86_400L ->
            "Last used from another device" +
                (shared.lastOtherAddress?.let { " ($it)" } ?: "") + " " + ago(nowSec - shared.lastOtherSeen) +
                ". Pair that device first."
        shared.lastOtherSeen != null ->
            "No other device has used it since " + day(shared.lastOtherSeen, locale) + "."
        else -> "No other device has used it."
    }

    /** Asked in place before "Retire for other devices". */
    fun retireQuestion(shared: Shared, nowSec: Long): String {
        val recent = shared.lastOtherSeen != null && nowSec - shared.lastOtherSeen < 30L * 86_400L
        val base = "Retire the old shared key for other devices? Any device still using it stops reaching Atlas " +
            "at once. This PC keeps using it."
        return if (recent && shared.lastOtherAddress != null) {
            "$base It was used from ${shared.lastOtherAddress} " + ago(nowSec - shared.lastOtherSeen!!) + "."
        } else {
            base
        }
    }

    fun removeBody(id: String): String = JsonObject(mapOf("id" to JsonPrimitive(id))).toString()

    const val RETIRE_BODY = "{\"retired\":true}"

    /** What `POST /api/devices/remove` said, in words. */
    fun removeSaid(code: Int, body: JsonObject?, name: String): String = when (code) {
        200 -> "$name was removed. It can no longer reach Atlas."
        404 -> if (body.str("reason") == "no_such_device") "$name was already removed." else MISSING
        400 -> if (body.str("reason") == "not_removable") "This PC cannot be removed." else "Not removed. Try again."
        else -> body.str("error")?.let { "Not removed. $it" } ?: "Not removed. Try again."
    }

    /** Was the removed device this phone itself? */
    fun removedThisPhone(body: JsonObject?): Boolean = body.bool("was_this_device") == true

    // ── Unpair & clear the token (M10) ────────────────────────────────────
    //
    // The phone's own "forget this desktop" action. It reuses the SAME
    // `/api/devices/remove` route the device list's Remove button already uses
    // (no new backend route, no desktop-side change needed: the PC's existing
    // device list is the revoke/rotation surface), then clears the local
    // Keystore token and address. Even when the PC cannot be reached the local
    // secret is cleared; the sentence says which half happened.
    //
    // IT IS NOT A PC RESET (2026-11-02, the owner's bug report). It clears
    // what THIS PHONE owns - its pairing, its token, its resume point - and
    // never a setting on the PC. The voice Atlas speaks in, its speed and an
    // animal's voice are the owner's PC-wide settings (`voices/state.json`),
    // and resetting the app must not change them, so the prompt says so: the
    // owner asked for "when I reset the jarvis Android app it changes the
    // voice to the default" to stop being true, and a reset that never touches
    // that file cannot be what changes it. The re-paired phone reads the
    // stored choice back (`JarvisRuntime.refreshCustomVoices()` after pairing).

    const val UNPAIR_BUTTON = "Unpair & clear the token"

    const val UNPAIR_PROMPT =
        "This forgets the desktop on this phone and clears its pairing token now. " +
            "If the PC can be reached, this device is also removed from its list. " +
            "You will need to pair again with the PC's token (or QR code). " +
            "Anything still waiting to be sent to that PC is deleted, as are its lists and facts " +
            "copied to this phone. Your notes and My day stay. " +
            "Your PC's own settings are kept - the voice Atlas speaks in, its speed and " +
            "any animal's voice stay exactly as you chose them."

    /** What [removeSaid] plus the local half said, once the token is gone. */
    fun unpairSaid(removedOnPc: Boolean): String =
        if (removedOnPc) {
            "Unpaired. This phone's token is cleared and the PC removed it from its list. Pair again to use Atlas."
        } else {
            "Unpaired. This phone's token is cleared. The PC could not be reached, so remove this " +
                "device there too (Settings, Devices)."
        }

    // ── Naming a device (docs/MULTI-DEVICE-DESIGN.md, the first slice) ────
    //
    // The owner's own name for a device he already paired: kept beside its key
    // on the PC, shown here and on the PC. No approval card - a label grants
    // nothing and revokes nothing - and never held on a stale link, exactly
    // like Remove. A device can never approve another device: that stays the
    // PC's pairing card, on the PC, with Windows Hello.
    //
    // The four sentences are the PC's own (`DEVICES_WORDS` in
    // backend/jarvis_devices.py), checked word for word by
    // backend/test_devices.py, so a reworded backend cannot leave this phone
    // behind.

    /** Plain ASCII "..." on purpose: this sentence is compared word for word
     *  with the PC's own by backend/test_devices.py, which reads this file as
     *  UTF-8 while devices.rs is read under the machine's own encoding. */
    const val LABEL_BUTTON = "Name this device..."

    const val LABEL_PROMPT =
        "What should Atlas call this device? Leave it empty to go back to the name it gave itself."

    const val LABEL_BAD =
        "Use a shorter label, with letters, numbers, spaces and - _ . ' ( ) only. Leave it empty to go back " +
            "to the name the device gave itself."

    /** One label, quoted: the same rule the PC applies (letters and digits of
     *  any script, space, and `- _ . ' ( )`, 1-40 characters, or empty). */
    fun labelProblem(label: String): String? {
        if (label.isEmpty()) return null
        if (label.codePointCount(0, label.length) > 40) return LABEL_BAD
        var i = 0
        while (i < label.length) {
            val cp = label.codePointAt(i)
            val ok = Character.isLetterOrDigit(cp) || (cp < 0x80 && cp.toChar() in LABEL_EXTRA)
            if (!ok) return LABEL_BAD
            i += Character.charCount(cp)
        }
        return null
    }

    private val LABEL_EXTRA = setOf(' ', '-', '_', '.', '\'', '(', ')')

    fun labelBody(id: String, label: String): String =
        JsonObject(mapOf("id" to JsonPrimitive(id), "label" to JsonPrimitive(label))).toString()

    /** "{name} is what this device is called now." */
    fun labelDone(shown: String): String = "$shown is what this device is called now."

    /** What `POST /api/devices/label` said, in words. `shown` is the name the
     *  PC says the device has now, or the one this phone already had. */
    fun labelSaid(code: Int, body: JsonObject?, shown: String): String = when (code) {
        200 -> labelDone(body.str("shown") ?: shown)
        404 -> if (body.str("reason") == "no_such_device") "$shown is no longer on the list." else MISSING
        400 -> if (body.str("reason") == "bad_label") LABEL_BAD
        else if (body.str("reason") == "not_labelable") "This PC has no label - it is always this PC."
        else "Not named. Try again."
        else -> body.str("error")?.let { "Not named. $it" } ?: "Not named. Try again."
    }

    /** What `POST /api/devices/shared {"retired": true}` said, in words. */
    fun retireSaid(code: Int, body: JsonObject?): String = when {
        code == 200 -> "The old shared key is retired for other devices. This PC keeps using it."
        code == 409 && body.str("reason") == "uses_it_yourself" ->
            "This phone is still using the old shared key. Pair it with the QR code first, or it would cut " +
                "itself off."
        code == 404 -> MISSING
        else -> body.str("error")?.let { "Not changed. $it" } ?: "Not changed. Try again."
    }
}

/**
 * Why the PC refused this phone's key, when it said (design §5.3): the
 * backend adds `"key": "device_removed"` or `"key": "shared_retired"` to a
 * 401. Every request's 401 passes through [note] (an OkHttp interceptor in
 * [JarvisApi]), and every answered request made with a key clears it
 * ([clear]), so [reason] is always about the latest answer. Only the reason
 * word is kept - never the body, never the key.
 */
object KeyRefusal {

    const val DEVICE_REMOVED = "device_removed"
    const val SHARED_RETIRED = "shared_retired"
    const val SHARED_FIRST_PAIR_ONLY = "shared_first_pair_only"

    const val DEVICE_REMOVED_WORDS =
        "Your PC doesn't know this phone's key: it was removed there, or this is a new or reinstalled PC. " +
            "Pair again with the QR code in Settings, Devices, on your PC."
    const val SHARED_RETIRED_WORDS =
        "This phone was using the old shared key, which has been retired on your PC. Pair it with the QR " +
            "code in Settings, Devices, on your PC."
    const val SHARED_FIRST_PAIR_ONLY_WORDS =
        "This PC gives every device its own key now, so the old shared key works on this PC only. Pair " +
            "this phone with the QR code in Settings, Devices, on your PC."

    private val _reason = MutableStateFlow<String?>(null)
    val reason: StateFlow<String?> = _reason.asStateFlow()

    /** The reason word in a 401's body, or null. */
    fun reasonIn(bodyText: String?): String? {
        val obj = runCatching { JarvisJson.parseToJsonElement(bodyText.orEmpty()) as? JsonObject }.getOrNull()
        val key = (obj?.get("key") as? JsonPrimitive)?.takeIf { it.isString }?.content
        return key?.takeIf { it == DEVICE_REMOVED || it == SHARED_RETIRED || it == SHARED_FIRST_PAIR_ONLY }
    }

    /** A 401 arrived, with this body. */
    fun note(bodyText: String?) {
        _reason.value = reasonIn(bodyText)
    }

    /** A request made with the key was answered without a 401. */
    fun clear() {
        if (_reason.value != null) _reason.value = null
    }

    /** The sentence for [reason], or null when the PC gave none. */
    fun words(reason: String? = _reason.value): String? = when (reason) {
        DEVICE_REMOVED -> DEVICE_REMOVED_WORDS
        SHARED_RETIRED -> SHARED_RETIRED_WORDS
        SHARED_FIRST_PAIR_ONLY -> SHARED_FIRST_PAIR_ONLY_WORDS
        else -> null
    }

    /** Is [text] one of this object's sentences? (MainActivity matches notices as strings.) */
    fun isWords(text: String?): Boolean = text == DEVICE_REMOVED_WORDS ||
        text == SHARED_RETIRED_WORDS || text == SHARED_FIRST_PAIR_ONLY_WORDS
}
