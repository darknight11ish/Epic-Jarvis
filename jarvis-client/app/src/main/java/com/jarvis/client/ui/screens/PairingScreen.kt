package com.jarvis.client.ui.screens

import com.jarvis.client.ui.theme.liquidField
import com.jarvis.client.ui.theme.LocalLiquid
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.jarvis.client.R
import com.jarvis.client.data.PairingKey
import com.jarvis.client.ui.theme.LocalAccent
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Quiet
import androidx.compose.ui.platform.LocalContext
import com.jarvis.client.platform.LocalNetworkPermission
import com.jarvis.client.ui.parts.Secondary
import com.jarvis.client.ui.parts.TextInput

/**
 * Host and token, and nothing else.
 *
 * The token field is write-only and masked: a stored token is never read back
 * into the UI. That is not theatre — it is the only secret this app holds, and
 * `JARVIS-API.md` §1 is explicit that for a native client it is the only thing
 * protecting the backend.
 *
 * Also the screen for pairing AGAIN. Once paired there used to be no way back
 * here at all, while the app's own error told the owner to "paste it again" -
 * so a changed token, or a move to NordVPN Meshnet (which gives the desktop a
 * new name), was a dead end short of clearing the app's storage. When
 * [onCancel] is set, this is that second visit: the saved desktop and token
 * are still in use, and they stay in use until the new ones connect.
 */
@Composable
fun PairingScreen(
    /** The host to show. When [onHostChange] is set this IS the field's value. */
    initialHost: String,
    hasToken: Boolean,
    /**
     * The address the stored token was paired with - set only when [hasToken].
     * A token is reused for this address only; any other address needs a
     * freshly typed token (data/PairingKey.kt `freshTokenRequired`).
     */
    savedHost: String = "",
    busy: Boolean,
    /** The last handshake failure, in words the user can act on. */
    notice: String?,
    onPair: (host: String, token: String) -> Unit,
    onOpenReadiness: () -> Unit,
    modifier: Modifier = Modifier,
    /**
     * Hands every edit of the host up to the caller, which then owns it.
     *
     * The host used to live only in this screen's own saved state, seeded from
     * the saved setting and written back only on Connect. Opening Platform
     * checks took this screen out of composition, so the address being typed
     * was gone when the owner came back - and Checks had reported on the old,
     * usually blank, one. Owned by the caller, it survives the visit and Checks
     * can judge it. Null keeps the old self-contained behaviour.
     */
    onHostChange: ((String) -> Unit)? = null,
    /** Opens Help. Null hides it. Help answers "do I need Tailscale?", which is
     *  a question someone asks BEFORE they can pair, not after. */
    onOpenHelp: (() -> Unit)? = null,
    /** Set when a desktop is already paired: leaves this screen and keeps it. */
    onCancel: (() -> Unit)? = null,
    /**
     * Told true while the token is shown in plain letters ("Show token"),
     * and false when it is hidden again or this screen goes: the caller
     * blocks screenshots and screen recording meanwhile (FLAG_SECURE,
     * SecurityRules.blockScreenCapture).
     */
    onKeyShownChange: (Boolean) -> Unit = {},
    /**
     * Offer "Scan the code on your PC" and "Type the code instead"
     * (docs/PAIRING-DESIGN.md §7.2) above the old address-and-token form,
     * which then folds away under "Use the old shared key instead".
     */
    offerCodePairing: Boolean = false,
    /** The key the PC handed over after its card was approved, and the address to save with it. */
    onDeviceKey: (address: String, key: String) -> Unit = { _, _ -> },
) {
    val chrome = LocalChrome.current
    val accent = LocalAccent.current

    // Keyed, so a host that changes underneath us (a fresh value read back from
    // settings) replaces the field instead of being ignored for the life of the
    // saved value. Only used when the caller does not own the host.
    var localHost by rememberSaveable(initialHost) { mutableStateOf(initialHost) }
    val host = if (onHostChange != null) initialHost else localHost
    // A stored token is used for the desktop it was paired with ONLY. When the
    // owner edits the address, the token field must be filled again - otherwise
    // Connect would carry the old device key to the new host (M11).
    val freshTokenNeeded = PairingKey.freshTokenRequired(hasToken, savedHost, host)
    val setHost: (String) -> Unit = { value ->
        if (onHostChange != null) {
            onHostChange(value)
        } else {
            localHost = value
        }
    }

    // `remember`, NEVER `rememberSaveable`.
    //
    // rememberSaveable writes its value into the Activity's saved-instance
    // Bundle, which is handed to system_server and kept across rotation and
    // process death. That put the pairing token - the one secret this app holds,
    // and per JARVIS-API.md §1 the only thing protecting the backend - in plain
    // text outside the app's own storage and outside the Keystore that exists
    // precisely to hold it. The cost of not saving it is that a rotation
    // mid-typing clears the field, which is the right trade for a secret.
    var token by remember { mutableStateOf("") }

    // "Show token" (phone walk-through C8, 2026-09-27): the token is 43
    // characters typed from the PC's screen, and typing it blind meant one
    // wrong letter and no way to find it. Hidden by default, `remember` for
    // the same reason as the token (a rotation hides it again), and nothing
    // about it is saved anywhere. While it is shown the screen cannot be
    // captured (onKeyShownChange).
    var keyShown by remember { mutableStateOf(false) }
    // And while a pairing code, the camera pointed at one, or the four words
    // are on screen (CodePairingSection): screenshots are blocked the same way.
    var codeShown by remember { mutableStateOf(false) }
    val anySecretShown = keyShown || codeShown
    DisposableEffect(anySecretShown) {
        onKeyShownChange(anySecretShown)
        onDispose { onKeyShownChange(false) }
    }
    // The old form, folded away when the QR code is offered; open otherwise.
    var oldFormOpen by remember { mutableStateOf(!offerCodePairing) }

    // Set once the token has been handed over, so the field can be emptied
    // without disabling Connect. `hasToken` is read once by the caller and does
    // not update, and MainActivity stores the token BEFORE the handshake - so
    // after a failed handshake a token IS stored, and the retry must stay
    // available with the field blank.
    //
    // Re-pairing differs in one way: a failed attempt puts the OLD token back
    // (see MainActivity's onPair), so a blank retry sends the old token with
    // whatever address is typed. That is what the field's own "leave this
    // blank to keep it" already promises, so it needs no extra wording.
    var handedOver by remember { mutableStateOf(false) }

    /** The context the permission check needs; never saved, and nothing secret. */
    val context = LocalContext.current

    /**
     * Set only when the owner actively refused local network access while
     * connecting on a phone that gates it. Draws the plain sentence and a
     * "Try again" beside the Connect button.
     */
    var localNetworkRefused by remember { mutableStateOf(false) }

    /**
     * Hands the typed address and token over, and forgets the token from the
     * field. Pulled out of the button so that the local-network permission
     * prompt can run FIRST and the same work then happens on the retry - rather
     * than the pairing call being duplicated between the two paths, which is
     * how one of them quietly stops matching the other.
     */
    fun pairNow() {
        onPair(host, token)
        // Cleared the moment it is handed over. On success this screen leaves
        // composition anyway; on failure the secret is already in the Keystore
        // and does not need to sit in a text field on an unlocked phone waiting
        // for a retry.
        handedOver = handedOver || token.isNotBlank()
        token = ""
        keyShown = false
    }

    /**
     * Asked for from this screen, at the moment the address is typed, rather
     * than at app start - a permission dialog before the app has shown what it
     * is for is the one people refuse, and the refusal is sticky. See
     * [LocalNetworkPermission] for why this is Android 17+ only and why asking
     * on an older phone would be wrong.
     */
    val localNetworkPermission = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { allowed ->
        // A yes carries straight on with the same tap. A no does NOT fire a
        // pairing call that is already known to fail: on Android 17 the socket
        // is blocked, so the attempt would come back as "Your PC isn't
        // answering" - the exact misleading message this feature exists to stop.
        // Instead the owner gets one plain sentence and a Try again beside the
        // button they just pressed.
        if (allowed || !LocalNetworkPermission.blocked(context)) {
            pairNow()
        } else {
            localNetworkRefused = true
        }
    }

    Column(
        modifier
            .fillMaxSize()
            .background(chrome.surface0).liquidField(LocalLiquid.current, LocalAccent.current, chrome.cloudInk)
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 18.dp),
    ) {
        Spacer(Modifier.height(28.dp))

        // Ease-of-use audit #17: the whole of this app's onboarding is one
        // picture and one sentence, above the pairing form - never a 3-step
        // tour like the desktop's (see ARCHITECTURE.md §8 for why). Only on
        // the genuine first pairing (`onCancel` is null exactly then, never
        // once a desktop is already paired): a re-pair is a returning owner
        // changing an address, not someone meeting Atlas for the first time.
        if (onCancel == null) {
            Image(
                painter = painterResource(R.mipmap.ic_launcher_foreground),
                contentDescription = null,
                modifier = Modifier
                    .align(Alignment.CenterHorizontally)
                    .size(96.dp),
            )
            Spacer(Modifier.height(14.dp))
            Text(
                "This is Atlas: an assistant that runs on your own PC, not " +
                    "someone else's server. Connect this phone to it below.",
                style = MaterialTheme.typography.bodyMedium,
                color = chrome.textMid,
                textAlign = TextAlign.Center,
                modifier = Modifier
                    .fillMaxWidth()
                    .align(Alignment.CenterHorizontally),
            )
            Spacer(Modifier.height(22.dp))
        }

        Text("ATLAS", style = MaterialTheme.typography.titleLarge, color = accent)
        Text(
            if (onCancel != null) "Change desktop or token" else "Pair with your desktop",
            style = MaterialTheme.typography.labelSmall,
            color = chrome.textMid,
        )
        if (onCancel != null) {
            Spacer(Modifier.height(10.dp))
            Text(
                "Your current desktop and token stay saved and in use until the new " +
                    "ones connect. If they do not, nothing changes.",
                style = MaterialTheme.typography.bodySmall,
                color = chrome.textMid,
            )
        }

        if (offerCodePairing) {
            Spacer(Modifier.height(22.dp))
            CodePairingSection(
                address = host,
                onAddressChange = setHost,
                busy = busy,
                onDeviceKey = onDeviceKey,
                onSecretShown = { codeShown = it },
            )
            Spacer(Modifier.height(14.dp))
            Quiet(
                if (oldFormOpen) "Hide the old shared key form" else "Use the old shared key instead",
                color = chrome.textMid,
            ) { oldFormOpen = !oldFormOpen }
        }

        if (oldFormOpen) {
            Spacer(Modifier.height(22.dp))
            TextInput(
                value = host,
                onValueChange = setHost,
                label = "Desktop address",
                placeholder = "your-desktop.tailnet.ts.net:4719  (or ….nord:4719 for Meshnet)",
                // Plain words first. The old text ended on "the network security
                // config can permit a name but cannot express a CIDR range", which
                // is true and useless to someone who has not written an Android
                // manifest. Platform checks keeps the technical version.
                supportingText = "The desktop's name on your private network: its " +
                    "Tailscale name (ends in .ts.net) or its NordVPN Meshnet name (ends " +
                    "in .nord). A number like 100.x will not work, because Android only " +
                    "lets this app use names it has been told about. Leave off :4719 and " +
                    "it is added for you. An address on the open internet, a public tunnel " +
                    "such as ngrok included, is refused, so your token is never sent there.",
                keyboardOptions = KeyboardOptions(
                    keyboardType = KeyboardType.Uri,
                    imeAction = ImeAction.Next,
                ),
            )

            Spacer(Modifier.height(14.dp))
            TextInput(
                value = token,
                // The PC shows the token in groups of four; the spaces are for
                // reading only and are dropped as they are typed (PairingKey).
                onValueChange = { token = PairingKey.clean(it) },
                password = !keyShown,
                label = if (hasToken) "Replace token" else "Pairing token",
                placeholder = "On the PC: Settings, Show the token for my phone",
                supportingText = when {
                    freshTokenNeeded -> PairingKey.FRESH_TOKEN_REQUIRED
                    hasToken -> "A token is stored. Leave this blank to keep it."
                    else -> "Kept encrypted on this phone, in Android's secure key storage."
                },
                // Password keyboard either way, shown or not: no suggestions, and
                // the keyboard does not learn the token.
                keyboardOptions = KeyboardOptions(
                    keyboardType = KeyboardType.Password,
                    imeAction = ImeAction.Done,
                ),
            )
            if (token.isNotEmpty() || keyShown) {
                Quiet(
                    if (keyShown) "Hide token" else "Show token",
                    color = chrome.textMid,
                    modifier = Modifier.align(Alignment.End),
                ) { keyShown = !keyShown }
            }
        }

        if (localNetworkRefused) {
            Spacer(Modifier.height(14.dp))
            Text(
                // Plain words, and it names the exact symptom the owner would
                // otherwise meet with nothing to go on: on Android 17 the
                // app's own connection error says "Your PC isn't answering",
                // which reads as a backend fault rather than a permission.
                "Atlas is not allowed on your local network, so it cannot " +
                    "reach your PC - that is what Android is blocking, not your " +
                    "desktop. Allow it and try again, or connect from the PC " +
                    "instead.",
                style = MaterialTheme.typography.bodySmall,
                color = chrome.badInk,
                modifier = Modifier
                    .background(chrome.badInk.copy(alpha = 0.10f), RoundedCornerShape(10.dp))
                    .padding(12.dp),
            )
            Spacer(Modifier.height(10.dp))
            Secondary(
                text = "Try again",
                onClick = { localNetworkPermission.launch(LocalNetworkPermission.PERMISSION) },
            )
        }

        if (notice != null) {
            Spacer(Modifier.height(14.dp))
            Text(
                notice,
                style = MaterialTheme.typography.bodySmall,
                color = chrome.badInk,
                modifier = Modifier
                    .background(chrome.badInk.copy(alpha = 0.10f), RoundedCornerShape(10.dp))
                    .padding(12.dp),
            )
        }

        Spacer(Modifier.height(20.dp))
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            // Only with the old form open: with the QR code offered, "Scan
            // the code on your PC" is the one filled button on this screen.
            if (oldFormOpen) Primary(
                text = "Connect",
                busy = busy,
                enabled = !busy && host.isNotBlank() &&
                    (token.isNotBlank() || handedOver || (hasToken && !freshTokenNeeded)),
                modifier = Modifier.weight(1f),
                onClick = {
                    // Local network access, asked for HERE and not at app start,
                    // because this is the moment the owner types the desktop's
                    // address - so the prompt has the context that makes it
                    // answerable. Android 17+ only; on every phone this app has
                    // run on so far it is already allowed, so `pairNow` runs on
                    // the first tap and nothing changes.
                    if (LocalNetworkPermission.blocked(context)) {
                        localNetworkPermission.launch(LocalNetworkPermission.PERMISSION)
                    } else {
                        pairNow()
                    }
                },
            )

            // Secondary, not Primary (visual-5): Connect is the one action
            // this screen is for, so it is the only filled button on it.
            Secondary(
                text = "Platform checks",
                color = chrome.textMid,
                modifier = Modifier.weight(1f),
                onClick = onOpenReadiness,
            )
        }

        if (onOpenHelp != null || onCancel != null) {
            Spacer(Modifier.height(8.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                if (onOpenHelp != null) {
                    Quiet("Help", color = chrome.textMid, onClick = onOpenHelp)
                }
                if (onCancel != null) {
                    // Disabled while busy. During an attempt the new address
                    // and token are already the saved ones, and if the attempt
                    // then connected, the new desktop would be kept - the
                    // opposite of what this button says. Once the attempt
                    // ends (at most the short call timeout), leaving works
                    // again, with the old pair back in place if it failed.
                    Quiet(
                        "Keep current desktop",
                        color = chrome.textMid,
                        enabled = !busy,
                        onClick = onCancel,
                    )
                }
            }
        }

        Spacer(Modifier.height(28.dp))
    }
}
