package com.jarvis.client.ui.screens

import com.jarvis.client.ui.theme.liquidField
import com.jarvis.client.ui.theme.LocalLiquid
import com.jarvis.client.ui.theme.LocalAccent
import androidx.compose.material3.TextButton
import com.jarvis.client.voice.WayAction
import com.jarvis.client.voice.WaysIn
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.jarvis.client.data.ApprovalCheck
import com.jarvis.client.data.CheckAvailability
import com.jarvis.client.data.CheckMethod
import com.jarvis.client.data.LiveEnd
import com.jarvis.client.data.RelockAfter
import com.jarvis.client.data.Security
import com.jarvis.client.data.SecurityRules
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Notice
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Primary
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome

/**
 * Security: the app lock and the fingerprint settings (`data/Security.kt`).
 *
 * Every control hands the WHOLE new settings record to [onChange], and the
 * caller decides: a loosening waits for a fingerprint or PIN check, a
 * tightening is saved at once (`SecurityRules.loosens`). This screen never
 * saves anything itself, so there is no path from a tap here to a looser
 * setting that skips the check.
 *
 * Saved on this phone only, never sent to the PC.
 */
@Composable
fun SecurityScreen(
    security: Security,
    /** What the phone says about [security]'s method right now. */
    availability: CheckAvailability,
    onChange: (Security) -> Unit,
    onBack: () -> Unit,
    /** Choose a new Atlas PIN or pattern. */
    onChangeOwnLock: () -> Unit = {},
    /** True while a fingerprint or PIN check for a change is up. */
    busy: Boolean = false,
    notice: String? = null,
    onDismissNotice: () -> Unit = {},
    /** Open Android's own screen-lock settings. */
    onOpenLockSettings: () -> Unit = {},
    modifier: Modifier = Modifier,
    /**
     * A section to bring into view once: only "look" (the Looking at your screen
     * switch, opened from Settings, Picture mode). Anything else is a no-op.
     */
    initialSection: String? = null,
    onSectionConsumed: () -> Unit = {},
) {
    val chrome = LocalChrome.current
    val listState = rememberLazyListState()
    // The rows above "look" that are always there are app-lock, live-end,
    // approvals and private (see the item keys below); a notice and the
    // no-check warning are the two that may or may not be.
    val showNoCheck = availability != CheckAvailability.READY && availability != CheckAvailability.NOT_NOW
    LaunchedEffect(initialSection) {
        val section = initialSection ?: return@LaunchedEffect
        if (section == "look") {
            listState.animateScrollToItem(
                4 + (if (notice != null) 1 else 0) + (if (showNoCheck) 1 else 0),
            )
        }
        onSectionConsumed()
    }
    Column(modifier.fillMaxSize().background(chrome.surface0).liquidField(LocalLiquid.current, LocalAccent.current, chrome.cloudInk).navigationBarsPadding()) {
        TopBar("Security", onBack, subtitle = "Lock and fingerprint, on this phone only")

        LazyColumn(
            Modifier.weight(1f).fillMaxWidth(),
            state = listState,
            contentPadding = PaddingValues(16.dp),
            verticalArrangement = Arrangement.spacedBy(20.dp),
        ) {
            if (notice != null) {
                item(key = "notice") { Notice(notice, onDismissNotice) }
            }

            // The one warning that changes what the other settings do. Said
            // here rather than discovered at the next approval. Shown with
            // every lock off too, since 2026-09-25: a phone with no screen
            // lock refuses risky approvals whatever the settings say (the
            // owner's "no lock, no risky approval").
            if (showNoCheck) {
                item(key = "no-check") {
                    // Not a Notice: that has a Dismiss, and this cannot be
                    // dismissed - it is true until the phone is set up.
                    Plate(tone = chrome.warnInk.copy(alpha = 0.10f), outline = chrome.warnInk.copy(alpha = 0.35f)) {
                        Text(
                            SecurityRules.noCheckWarning(security),
                            style = MaterialTheme.typography.bodyMedium,
                            color = chrome.warnInk,
                            modifier = Modifier.liveStatus(),
                        )
                        if (availability == CheckAvailability.NOT_SET_UP) {
                            Quiet(SecurityRules.OPEN_LOCK_SETTINGS, onClick = onOpenLockSettings)
                        }
                    }
                }
            }

            item(key = "app-lock") {
                Section("App lock") {
                    Plate {
                        SwitchRow(
                            title = "Lock Atlas",
                            detail = "Opening Atlas needs your fingerprint or phone PIN.",
                            checked = security.appLock,
                            enabled = !busy,
                            onChange = { onChange(security.copy(appLock = it)) },
                        )
                        Gap(12)
                        Setting(
                            "Lock again after",
                            caption = "How long Atlas can be out of sight before it asks again. " +
                                "It also decides when hidden memory lists hide again.",
                        ) {
                            Choices(
                                options = RelockAfter.entries,
                                isSelected = { it == security.relockAfter },
                                label = { it.label },
                                enabled = !busy,
                                onPick = { onChange(security.copy(relockAfter = it)) },
                            )
                        }
                        Gap(12)
                        SwitchRow(
                            title = SecurityRules.ALLOW_CAPTURE_TITLE,
                            detail = SecurityRules.ALLOW_CAPTURE_DETAIL,
                            checked = security.allowCapture,
                            enabled = !busy,
                            onChange = { onChange(security.copy(allowCapture = it)) },
                        )
                    }
                }
            }

            // "End Live when" (the owner's decision of 2026-09-28): the same
            // setting as the PC's. The looser choice asks for the fingerprint
            // or PIN (SecurityRules.loosens), like everything else here.
            item(key = "live-end") {
                Section(SecurityRules.LIVE_END_TITLE) {
                    Plate {
                        Choices(
                            options = LiveEnd.entries,
                            isSelected = { it == security.liveEnd },
                            label = { it.label },
                            enabled = !busy,
                            onPick = { onChange(security.copy(liveEnd = it)) },
                        )
                        Gap(6)
                        Text(
                            SecurityRules.LIVE_END_DETAIL,
                            style = MaterialTheme.typography.bodySmall,
                            color = chrome.textLo,
                        )
                    }
                }
            }

            item(key = "approvals") {
                Section("Fingerprint for approvals") {
                    Plate {
                        Choices(
                            options = ApprovalCheck.entries,
                            isSelected = { it == security.approvals },
                            label = { it.label },
                            enabled = !busy,
                            onPick = { onChange(security.copy(approvals = it)) },
                        )
                        Gap(6)
                        Text(
                            // The owner's request of 2026-11-01: a small card is
                            // approved by the card alone. The list itself is
                            // SecurityRules.SMALL_ACTIONS; these words say what it
                            // means without naming every action on it.
                            "Some cards are approved by the card alone: looking things up " +
                                "(a web search or page, the news, your calendar or notes), " +
                                "lights, plugs and fans, sending a file to this phone, an " +
                                "email draft, tidying your inbox, and GitHub labels or " +
                                "closing an issue. Other risky cards still ask, and so does " +
                                "any card that was rushed. Risky only asks for all of " +
                                "these too. Denying never asks.",
                            style = MaterialTheme.typography.bodySmall,
                            color = chrome.textLo,
                        )
                        Gap(12)
                        SwitchRow(
                            title = SecurityRules.SWIPE_TITLE,
                            detail = SecurityRules.SWIPE_DETAIL,
                            checked = security.swipeDecides,
                            enabled = !busy,
                            onChange = { onChange(security.copy(swipeDecides = it)) },
                        )
                    }
                }
            }

            item(key = "private") {
                Section("Fingerprint for private lists") {
                    Plate {
                        SwitchRow(
                            title = "Hide memory lists and chat history",
                            // The desktop's words, word for word (SecurityRules.PRIVATE_HIDES).
                            detail = SecurityRules.PRIVATE_HIDES + " Show, on the Brain screen, " +
                                "asks for your fingerprint or PIN first. Screenshots of Atlas " +
                                "are blocked while this is on.",
                            checked = security.privateLists,
                            enabled = !busy,
                            onChange = { onChange(security.copy(privateLists = it)) },
                        )
                        Gap(6)
                        Text(
                            "Chat answers are not hidden. Your PC does not say which answers used " +
                                "your email, calendar, notes or memory, so this phone cannot tell " +
                                "them apart.",
                            style = MaterialTheme.typography.bodySmall,
                            color = chrome.textLo,
                        )
                    }
                }
            }

            // "Look at this" on the phone (the owner's decision of 2026-09-28):
            // the assistant gesture reading the screen's words, and the
            // Never look at list. Off by default; turning it on and taking an
            // app off the list ask for the fingerprint or PIN like the rest.
            item(key = "look") {
                LookSection(security, busy, onChange)
            }

            // The headphone button (the owner, 2026-12-22): off by default,
            // and turning it on asks for the fingerprint or PIN.
            item(key = "headset-live") {
                Section("Headphone and assistant buttons") {
                    Plate {
                        SwitchRow(
                            title = com.jarvis.client.voice.HeadsetStart.TITLE,
                            big = true,
                            detail = com.jarvis.client.voice.HeadsetStart.DETAIL,
                            checked = security.headsetStartsLive,
                            enabled = !busy,
                            onChange = { onChange(security.copy(headsetStartsLive = it)) },
                        )
                        Gap(6)
                        Text(
                            com.jarvis.client.voice.HeadsetStart.APP_LOCK_NOTE,
                            style = MaterialTheme.typography.bodySmall,
                            color = chrome.textLo,
                        )
                        Gap(10)
                        WayChoice(WaysIn.HEADSET_TITLE, security.headsetAction, !busy) {
                            onChange(security.copy(headsetAction = it))
                        }
                        Gap(8)
                        WayChoice(WaysIn.ASSISTANT_TITLE, security.assistantAction, !busy) {
                            onChange(security.copy(assistantAction = it))
                        }
                        Text(WaysIn.NOTE, style = MaterialTheme.typography.bodySmall, color = chrome.textLo)
                    }
                }
            }

            item(key = "method") {
                Section("What counts as you") {
                    Plate {
                        CheckMethod.entries.chunked(2).forEach { pair ->
                            Choices(
                                options = pair,
                                isSelected = { it == security.method },
                                label = { it.label },
                                enabled = !busy,
                                onPick = {
                                    if (it != security.method) {
                                        onChange(security.copy(method = it, atlasFingerprint = false))
                                    }
                                },
                            )
                            Gap(6)
                        }
                        val own = security.method.ownLock
                        if (own != null) {
                            SwitchRow(
                                title = "Fingerprint also works",
                                detail = "Your fingerprint opens Atlas as well as the ${own.word}. " +
                                    "It stops by itself if a fingerprint is added or removed on this phone.",
                                checked = security.atlasFingerprint,
                                enabled = !busy,
                                onChange = { onChange(security.copy(atlasFingerprint = it)) },
                            )
                            Gap(6)
                            Quiet("Change Atlas ${own.word}", enabled = !busy, onClick = onChangeOwnLock)
                            Gap(6)
                        }
                        Text(
                            SecurityRules.METHOD_DETAIL,
                            style = MaterialTheme.typography.bodySmall,
                            color = chrome.textLo,
                        )
                    }
                }
            }

            item(key = "rules") {
                Text(
                    // The first sentence used to say "Turning something on is
                    // instant", and two switches on this very screen ask for the
                    // fingerprint or PIN on the way ON ("Swipe to approve or
                    // deny", "Let Atlas read this phone's screen") - both are
                    // loosenings (data/Security.kt's SecurityRules.loosens,
                    // MainActivity's ownerCheck), so the footer contradicted the
                    // screen it sat on (first Android audit, finding 4).
                    "Saved on this phone only, never sent to your PC. Turning something " +
                        "off, or making it looser, asks for your fingerprint or PIN " +
                        "first. The notification and the widget can deny, " +
                        "never approve.",
                    style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid,
                )
            }
        }
    }
}

/**
 * What the whole app shows while the app lock is shut. Nothing behind it
 * is composed, so nothing from Atlas is on screen - or in the recent-apps
 * picture, which MainActivity also turns off while the lock is on.
 */
@Composable
fun LockedScreen(
    /** What opens it ([SecurityRules.lockedDetail]). */
    detail: String,
    /** Why the last try did not open it, or null. */
    message: String?,
    busy: Boolean,
    onUnlock: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val chrome = LocalChrome.current
    Column(
        modifier.fillMaxSize().background(chrome.surface0).liquidField(LocalLiquid.current, LocalAccent.current, chrome.cloudInk).padding(24.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text(
            "Atlas is locked",
            style = MaterialTheme.typography.titleLarge,
            color = chrome.textHi,
            modifier = Modifier.semantics { heading() },
        )
        Gap(8)
        Text(
            detail,
            style = MaterialTheme.typography.bodyMedium,
            color = chrome.textMid,
            textAlign = TextAlign.Center,
        )
        if (message != null) {
            Gap(12)
            Text(
                message,
                style = MaterialTheme.typography.bodyMedium,
                color = chrome.warnInk,
                textAlign = TextAlign.Center,
            )
        }
        Gap(24)
        Primary("Unlock", modifier = Modifier.fillMaxWidth(), busy = busy, enabled = !busy, onClick = onUnlock)
    }
}

/**
 * A Mind section whose contents are hidden by "Hide memory lists and chat history". The
 * title stays, so the owner knows what is there; the contents are not
 * composed at all until Show is confirmed.
 */
@Composable
internal fun HiddenSection(title: String, busy: Boolean, onShow: () -> Unit) {
    val chrome = LocalChrome.current
    Section(title) {
        Plate {
            Text(
                "Hidden. Tap Show and confirm it is you.",
                style = MaterialTheme.typography.bodyMedium,
                color = chrome.textMid,
            )
            Gap(6)
            Quiet(if (busy) "Checking…" else "Show", enabled = !busy, onClick = onShow)
        }
    }
}

/** One choice out of the four, the chosen one ticked. */
@androidx.compose.runtime.Composable
private fun WayChoice(title: String, chosen: WayAction, enabled: Boolean, pick: (WayAction) -> Unit) {
    Text(title, style = MaterialTheme.typography.titleSmall)
    WayAction.entries.forEach { way ->
        TextButton(enabled = enabled, onClick = { pick(way) }) {
            Text((if (way == chosen) "\u2713 " else "    ") + way.label)
        }
    }
}
