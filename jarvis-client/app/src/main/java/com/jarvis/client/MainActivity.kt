package com.jarvis.client

import kotlinx.coroutines.flow.combine
import android.view.MotionEvent
import android.view.KeyEvent
import android.Manifest
import android.app.PendingIntent
import android.app.PictureInPictureParams
import android.app.RemoteAction
import android.app.role.RoleManager
import android.content.Intent
import android.content.res.Configuration
import android.graphics.drawable.Icon
import android.media.audiofx.AcousticEchoCanceler
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.SystemClock
import android.provider.Settings
import android.util.Rational
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.SystemBarStyle
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.wrapContentWidth
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.displayCutout
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.systemBars
import androidx.compose.foundation.layout.union
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.Saver
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.dp
import androidx.core.app.NotificationManagerCompat
import androidx.fragment.app.FragmentActivity
import androidx.lifecycle.lifecycleScope
import com.jarvis.client.data.CheckMethod
import com.jarvis.client.data.CheckOutcome
import com.jarvis.client.data.FloatingAvatarMode
import com.jarvis.client.data.FloatingIconSize
import com.jarvis.client.data.LockSession
import com.jarvis.client.data.NothingToBackUpException
import com.jarvis.client.data.PipLayout
import com.jarvis.client.data.PipMode
import com.jarvis.client.data.PipPresence
import com.jarvis.client.data.PipWords
import com.jarvis.client.data.AtlasLock
import com.jarvis.client.data.Security
import com.jarvis.client.data.SecurityRules
import com.jarvis.client.data.SettingsBackup
import com.jarvis.client.data.SettingsBackupStore
import com.jarvis.client.data.calmFace
import com.jarvis.client.face.FaceBudget
import com.jarvis.client.face.FaceQuality
import com.jarvis.client.face.Faces
import com.jarvis.client.net.ApiError
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.ApprovalRefusal
import com.jarvis.client.net.AttachFile
import com.jarvis.client.net.SharedFile
import com.jarvis.client.net.ChatPicture
import com.jarvis.client.net.PhotoReminder
import com.jarvis.client.net.CustomVoices
import com.jarvis.client.net.Feedback
import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.NoteCapture
import com.jarvis.client.net.PromptCoach
import com.jarvis.client.net.Provenance
import com.jarvis.client.net.SecondCard
import com.jarvis.client.net.SignedApproval
import com.jarvis.client.net.StagedLine
import com.jarvis.client.net.UpdateCheck
import com.jarvis.client.net.Upload
import android.security.keystore.KeyPermanentlyInvalidatedException
import com.jarvis.client.platform.ApprovalKey
import com.jarvis.client.platform.AtlasLockStore
import com.jarvis.client.platform.CrashLog
import com.jarvis.client.platform.DeviceSecure
import com.jarvis.client.platform.DisplayRate
import com.jarvis.client.platform.LocalNetworkPermission
import com.jarvis.client.platform.PictureEncoder
import com.jarvis.client.platform.PlatformReadiness
import com.jarvis.client.platform.PowerWatch
import com.jarvis.client.net.PendingItem
import com.jarvis.client.service.ApprovalNotifier
import com.jarvis.client.service.AvatarOverlayService
import com.jarvis.client.service.EventService
import com.jarvis.client.service.WakeWordService
import com.jarvis.client.net.WakeWord
import com.jarvis.client.net.MenuLogic
import com.jarvis.client.net.ScreenAction
import com.jarvis.client.ui.ScreenControl
import com.jarvis.client.voice.BargeIn
import com.jarvis.client.voice.WakeRules
import com.jarvis.client.ui.BottomReserve
import com.jarvis.client.ui.NavBackHandler
import com.jarvis.client.ui.NavScreens
import com.jarvis.client.ui.OpenPlace
import com.jarvis.client.ui.Screen
import com.jarvis.client.ui.reach
import com.jarvis.client.ui.SettingsSearch
import com.jarvis.client.ui.approval.AtlasLockPrompt
import com.jarvis.client.ui.approval.BiometricGate
import com.jarvis.client.ui.approval.CardWaitingLine
import com.jarvis.client.ui.rememberNavState
import com.jarvis.client.ui.screens.AppearanceScreen
import com.jarvis.client.ui.screens.ApprovalsScreen
import com.jarvis.client.ui.screens.BrainScreen
import com.jarvis.client.ui.screens.CallRecordCard
import com.jarvis.client.ui.screens.ConnectionInfo
import com.jarvis.client.ui.screens.CrashScreen
import com.jarvis.client.ui.screens.FaceSpecimen
import com.jarvis.client.ui.screens.FaceVoiceOfferFromPc
import com.jarvis.client.ui.screens.FaqScreen
import com.jarvis.client.ui.screens.FeaturesScreen
import com.jarvis.client.ui.screens.HistoryScreen
import com.jarvis.client.ui.screens.HomeActions
import com.jarvis.client.ui.screens.HomeScreen
import com.jarvis.client.ui.screens.PhotoReminderDialog
import com.jarvis.client.ui.screens.HomeState
import com.jarvis.client.ui.screens.InboxScreen
import com.jarvis.client.ui.screens.LockedScreen
import com.jarvis.client.ui.screens.PairingScreen
import com.jarvis.client.ui.screens.ReadinessScreen
import com.jarvis.client.ui.screens.SecurityScreen
import com.jarvis.client.ui.screens.SettingsScreen
import com.jarvis.client.ui.screens.UnknownCallersCard
import com.jarvis.client.ui.screens.WakeWordSwitchesCard
import com.jarvis.client.ui.screens.VoiceCheckScreen
import com.jarvis.client.ui.screens.VoiceTrainingScreen
import com.jarvis.client.ui.screens.VoicesScreen
import com.jarvis.client.ui.theme.LocalAccent
import com.jarvis.client.ui.theme.JarvisTheme
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.ui.theme.LocalMotion
import com.jarvis.client.ui.theme.PlateEdges
import com.jarvis.client.ui.theme.Themes
import com.jarvis.client.ui.theme.systemPrefersDark
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject

/**
 * The one activity.
 *
 * FragmentActivity rather than ComponentActivity, for exactly one reason:
 * `BiometricPrompt` takes a FragmentActivity or a Fragment and nothing else —
 * it needs a fragment manager to survive a configuration change while the
 * system prompt is on screen. FragmentActivity *is* a ComponentActivity, so
 * `setContent`, `enableEdgeToEdge` and `registerForActivityResult` are
 * unaffected.
 */
class MainActivity : FragmentActivity() {

    private val permissionTick = mutableIntStateOf(0)

    /**
     * What the last "Set Atlas as the assistant app" tap ended up doing, or
     * null. Android offers no way to ask whether the role can actually be
     * REQUESTED before asking for it: on the owner's handset
     * `isRoleAvailable` answers yes while the permission controller refuses
     * with "Role is not requestable: android.app.role.ASSISTANT" and closes
     * its own screen without drawing anything (measured on the attached
     * phone, 2026-10-09). The screen used to swallow that, so the button
     * looked dead; the outcome is reported here instead.
     */
    private val assistantRoleNote = mutableStateOf<String?>(null)

    /** The plain line the last "Start link" tap produced, or null. */
    private val linkStartNote = mutableStateOf<String?>(null)

    /** The approval a notification asked us to open, or null. */
    private val focusApproval = mutableStateOf<String?>(null)

    /**
     * Text handed to this app by another app's share sheet, waiting to be
     * picked up as the "Shared text" chip above the chat box. Cleared the
     * moment `App()` consumes it, so the same share cannot be re-applied on a
     * later recomposition.
     */
    private val sharedText = mutableStateOf<String?>(null)

    /** Words picked from another app's text menu, "Rewrite with Atlas" (RewriteText). Consumed once. */
    private val processText = mutableStateOf<String?>(null)

    /**
     * A photo handed to this app by another app's share sheet, waiting to be
     * attached to the next question - under the Photo button's own rule
     * ([ChatPicture.sharedRefusal]). Consumed once, like [sharedText].
     */
    private val sharedPicture = mutableStateOf<Uri?>(null)

    /**
     * A document or recording handed to this app by another app's share
     * sheet, waiting to be read into the chat box's attachment
     * ([attachSharedFile]). Consumed once, like [sharedText].
     */
    private val sharedFile = mutableStateOf<Uri?>(null)

    /**
     * Set when the [com.jarvis.client.widget.QuickLinkWidget]'s Mic action
     * opened the app. Consumed the same way [focusApproval] is: a
     * `LaunchedEffect` reads it once and clears it, so a later
     * recomposition does not re-fire the mic.
     */
    private val startVoiceRequested = mutableStateOf(false)

    /** The Atlas Live notification was tapped: its screen. */
    private val openLiveRequested = mutableStateOf(false)

    /**
     * The Atlas Live Quick Settings tile (start) or the "Live ended - Resume"
     * notification (resume) asked to start Live here: null, "start" or
     * "resume". Acted on only once the app is unlocked (App lock), then
     * cleared.
     */
    private val startLiveRequested = mutableStateOf<String?>(null)

    /** A headset press that may start Live (voice/HeadsetStart.kt). Never kept behind a lock. */
    private val headsetStartRequested = mutableStateOf(false)

    /**
     * Text shared with "Talk about this in Live" (the Share sheet's second
     * Atlas entry, the activity-alias ShareToLive): held for the Live
     * screen's box, sent only when the owner taps Send, tagged "shared" -
     * outside text, like any shared item. Consumed once.
     */
    private val liveSharedText = mutableStateOf<String?>(null)

    /** "Solve it here" - the "a website needs you" alert was tapped. */
    private val openHandoffRequested = mutableStateOf(false)

    /** The PC's "update this phone" offer was tapped - see [readUpdatePhoneIntent]. */
    private val updatePhoneRequested = mutableStateOf(false)

    /**
     * The quick-note field on Home is open - see [readQuickNoteIntent].
     *
     * Its open/closed flag is ALSO written into the saved instance state
     * ([onSaveInstanceState]), so a rotation does not close the sheet and drop
     * a typed note (2026-11-02). The note's own words are saved by the sheet's
     * `rememberSaveable`; this flag is the only thing that would have told the
     * sheet to go away.
     */
    private val quickNoteOpen = mutableStateOf(false)

    /** The briefing notification was tapped - see [readBriefingIntent]. Consumed once. */
    private val openBriefingRequested = mutableStateOf(false)

    /**
     * A finished background job's notification was tapped - see [readWorkIntent].
     * The Work pane, where the result already is; the notice never carried it.
     * Consumed once.
     */
    private val openWorkRequested = mutableStateOf(false)

    /** The calendar widget's tap opened the Calendar screen - see [readCalendarIntent]. */
    /** A widget tap's action, consumed once - see [readWidgetTapIntent]. */
    private val widgetTapRequested = mutableStateOf<String?>(null)

    private val openCalendarRequested = mutableStateOf(false)

    /** The calendar widget's tap while the feature is off: Settings at "calendar". */
    private val openCalendarSettingsRequested = mutableStateOf(false)

    /**
     * The assistant gesture just looked at the screen (or said why it did not):
     * go Home, and start the look's two minutes once the app is unlocked
     * ([readLookIntent], [ScreenLook.shown]). Consumed once.
     */
    private val openLookRequested = mutableStateOf(false)

    /**
     * The sentence an app-icon shortcut asks ("Brief me now." or "What did I
     * miss?" - [AppShortcuts]), waiting to be sent from Home. See
     * [readShortcutQuestionIntent]. Consumed once.
     */
    private val shortcutQuestion = mutableStateOf<String?>(null)

    /**
     * When the restart notice was tapped (`SystemClock.elapsedRealtime`), or
     * null - see [readResumeListeningIntent]. Consumed once, after App lock,
     * and only while fresh ([RESUME_REQUEST_FRESH_MS]).
     */
    private val resumeListeningRequestedAt = mutableStateOf<Long?>(null)

    /** Why listening could not be started from the restart notice; shown once in Settings, Voice. */
    private val resumeListeningNotice = mutableStateOf<String?>(null)

    /** An empty tile slot was tapped - see [readTileSettingsIntent]. Consumed once. */
    private val openTileSettingsRequested = mutableStateOf(false)

    /** Set when the runtime itself failed to start. Shown instead of the app. */
    private val startupError = mutableStateOf<String?>(null)

    /** The start-up animation is waiting to play, or playing. */
    private val startupPending = mutableStateOf(false)

    /** The previous run's crash, read once at launch. */
    private val lastCrash = mutableStateOf<String?>(null)

    /**
     * Bumped whenever [lockSession] changes, so App() reads it again. The
     * session itself lives for the whole process (bottom of this file): a
     * rotation builds a new activity, and must neither unlock nor relock.
     */
    private val lockTick = mutableIntStateOf(0)

    /**
     * Whether Android is showing this activity in a picture-in-picture window
     * right now (2026-10-30, `docs/PIP-DESIGN.md` §3).
     *
     * Set from [onPictureInPictureModeChanged] and read by `App()`, which draws
     * the PiP layout instead of the current screen while it is true. Android
     * mirrors whatever the activity shows into the little window, so without
     * this the window would be a shrunken Settings screen or a shrunken History
     * list - which is not a design, it is an accident.
     */
    private val pipNow = mutableStateOf(false)

    /** A fingerprint or PIN check for Unlock, Show or a Security change is up. */
    private val ownerCheckBusy = mutableStateOf(false)

    /** Why the lock screen did not open, or null. */
    private val lockMessage = mutableStateOf<String?>(null)

    /** Why a Security change was refused, or null. */
    private val securityNotice = mutableStateOf<String?>(null)

    private val notificationPermission = registerForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { permissionTick.intValue += 1 }

    /**
     * Local network access, which only Android 17+ gates.
     *
     * The tick re-reads [PlatformReadiness.report], so both this screen and the
     * local-network row reflect what the platform now ACTUALLY reports rather
     * than what this callback assumed a dialog dismissal meant - the same
     * reasoning the battery and notification permissions already use.
     *
     * Asking on a phone that does not gate it would be a request for a
     * permission the platform has never heard of, which resolves as a denial
     * and would leave an unfixable warning on the Checks screen. It is only
     * ever launched behind [LocalNetworkPermission.required], and the row
     * itself draws no button otherwise.
     */
    private val localNetworkPermission = registerForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { permissionTick.intValue += 1 }

    /**
     * Set once this process has asked for the notification permission, so the
     * prompt does not reappear on every recomposition or rotation.
     *
     * This exists because the ask used to live in one place only: a button on
     * the Checks screen. Anyone who never opened that screen was never asked,
     * and with the permission denied NOT ONE approval is announced — while the
     * service keeps running and nothing on the phone looks broken. That is the
     * worst shape a failure can take for rule 4, and `ApprovalNotifier.silenced`
     * was counting the casualties with nothing displaying the count.
     */
    private var askedForNotifications = false

    /**
     * Asked the first time the microphone button is held, never at launch.
     *
     * A permission dialog on first run, before the app has shown what it is
     * for, is the one most people refuse — and the refusal is sticky.
     *
     * This used to add "granting it starts the capture immediately, so the
     * hold that asked is the hold that records". That is no longer true and
     * should not be made true again. The dialog takes window focus, which
     * tears down [VoiceButton]'s `pointerInput`; its `finally` then fires
     * `onRelease`/`onCancel`, and both now clear this callback (see
     * [releaseVoice]). So the grant finds nothing to invoke and the first
     * hold records nothing — the owner presses again, and that press both
     * opens and closes the microphone. Starting a capture whose gesture has
     * already ended is the bug that fix exists to prevent.
     */
    private var micGrantedCallback: (() -> Unit)? = null

    private val micPermission = registerForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { granted ->
        permissionTick.intValue += 1
        if (granted) micGrantedCallback?.invoke()
        micGrantedCallback = null
    }

    /** Set once this process has asked for the LIVE microphone, so "don't ask again" is told apart. */
    private var liveMicAsked = false

    /**
     * The Live card's own microphone ask (LM-3A). Its answer only re-reads what
     * the platform really reports - it NEVER starts Live, and it never claims a
     * grant (the owner presses Start again; the same rule as the talk button).
     */
    private val liveMicPermission = registerForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) {
        permissionTick.intValue += 1
        liveMicAsked = true
        refreshLiveMicBlocked()
    }

    /**
     * Reads the microphone permission FRESH and tells the Live card what to
     * say (LM-3A). Called when the Live screen opens, after the ask, and on
     * resume - so coming back from Android's app settings page clears the
     * banner only once the platform really says the permission is held.
     */
    private fun refreshLiveMicBlocked() {
        val granted = com.jarvis.client.platform.PlatformReadiness.micGranted(this)
        JarvisRuntime.liveMicBlockedSet(
            if (granted) {
                null
            } else {
                com.jarvis.client.voice.LiveMicGate.decide(
                    granted = false,
                    rationale = shouldShowRequestPermissionRationale(
                        Manifest.permission.RECORD_AUDIO,
                    ),
                    askedBefore = liveMicAsked,
                )
            },
        )
    }

    /**
     * Opens THIS app's Android settings page (LM-3A) - the only route when the
     * owner answered "don't ask again" and the system will not re-prompt. False
     * when no settings app would take it (said on the card by the PC's words
     * never being needed: the sentence stays, and the phone simply does nothing).
     */
    private fun openAppPermissionSettings(): Boolean {
        val intent = Intent(
            Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
            Uri.fromParts("package", packageName, null),
        )
        return runCatching { startActivity(intent) }.isSuccess
    }

    /** The system's own role-request dialog. Its result is a plain "did the
     *  owner pick us" - the readiness screen re-reads RoleManager itself on
     *  the next tick rather than trusting this callback's own resultCode,
     *  the same reasoning battery exemption and notifications already use:
     *  what actually happened is whatever the platform now reports, not
     *  whatever this Activity assumes a dialog dismissal meant. */
    private val assistantRolePermission = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult(),
    ) {
        permissionTick.intValue += 1
        // A role request that comes back without the role is not always the
        // owner saying no: the phone may have refused to open a screen at all
        // (see [assistantRoleNote]). Say so, and point at the route that does
        // work, rather than leaving the tap silent.
        if (!PlatformReadiness.assistantRoleHeld(this)) {
            assistantRoleNote.value = ASSISTANT_ROLE_NOT_DONE
        }
    }

    /**
     * Android's own screen-sharing question for "Watch with me" on this phone
     * (the owner's decision of 2026-09-28): asked EVERY time, by Android, never
     * by Atlas. Only a yes starts [ScreenWatchService]; anything else says so
     * and starts nothing.
     */
    private val screenShare = registerForActivityResult(
        ActivityResultContracts.StartActivityForResult(),
    ) { result ->
        permissionTick.intValue += 1
        val data = result.data
        if (result.resultCode == RESULT_OK && data != null) {
            com.jarvis.client.service.ScreenWatchService.start(this, result.resultCode, data)
        } else {
            JarvisRuntime.setNotice("Screen sharing was not allowed, so Atlas is not watching.")
        }
    }

    /**
     * "Watch this phone with me": the owner's own tap. Asks Android's question
     * only when the Security switch is on and Usage access is on (without it
     * Atlas cannot tell which app is in front, so it would look at nothing);
     * otherwise says which one is missing. No card, like Focus: the sign is
     * the safeguard.
     */
    private fun startPhoneWatch() {
        if (!JarvisRuntime.settings.security.value.screenRead) {
            JarvisRuntime.setNotice(com.jarvis.client.net.ScreenWatch.NEEDS_READ_ON)
            return
        }
        if (!com.jarvis.client.service.ScreenWatchService.usageAccessGranted(this)) {
            JarvisRuntime.setNotice(com.jarvis.client.net.ScreenWatch.NEEDS_USAGE)
            return
        }
        // The notification IS the sign while another app is in front: it never
        // starts if that sign could not be seen.
        if (!com.jarvis.client.service.ScreenWatchService.signVisible(this)) {
            JarvisRuntime.setNotice(com.jarvis.client.net.ScreenWatch.NEEDS_NOTIFICATIONS)
            return
        }
        if (com.jarvis.client.net.ScreenWatch.state.value.on) return
        val manager = getSystemService(android.media.projection.MediaProjectionManager::class.java) ?: return
        runCatching { screenShare.launch(manager.createScreenCaptureIntent()) }
            .onFailure { JarvisRuntime.setNotice("Android would not ask to share the screen, so Atlas is not watching.") }
    }

    /** Android's own Usage access screen, where the owner turns Atlas's switch on. */
    private fun openUsageAccess() {
        runCatching { startActivity(Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS)) }
            .onFailure { runCatching { startActivity(Intent(Settings.ACTION_SETTINGS)) } }
    }

    /**
     * A photo to send with the next question, made small enough for the PC,
     * or null. In memory only - never saved, never in a Bundle (a rotation
     * drops it; the owner picks it again). See [ChatPicture].
     */
    private val picture = mutableStateOf<ChatPicture.Ready?>(null)

    /** True while a picked photo is being decoded and shrunk. */
    private val pictureBusy = mutableStateOf(false)

    /**
     * "Photo to reminder" ([PhotoReminder]): what the PC found in the
     * attached picture, on screen only. In memory, never in a Bundle; Close
     * drops it and the words read from the picture with it.
     */
    private val photoScan = mutableStateOf<PhotoReminder.Scan?>(null)

    /** True while the PC reads the attached picture. */
    private val photoFinding = mutableStateOf(false)

    /**
     * "Find a date in it" under the attached picture: the same picture that
     * would go with a question - already shrunk, in memory only - is sent to
     * the PC, which PROPOSES a reminder. Nothing is set up here.
     */
    private fun findDateInPicture() {
        val pic = picture.value ?: return
        if (photoFinding.value) return
        photoFinding.value = true
        lifecycleScope.launch {
            when (val out = JarvisRuntime.scanPhotoForDate(pic.dataUri)) {
                is PhotoReminder.Outcome.Ok -> photoScan.value = out.scan
                is PhotoReminder.Outcome.Failed -> JarvisRuntime.setNotice(out.why)
            }
            photoFinding.value = false
        }
    }

    /**
     * An audio file picked for a new custom voice (VoicesScreen), read into
     * memory and checked ([CustomVoices.picked]), or null. Never copied to
     * the app's storage, never in a Bundle: a rotation drops it.
     */
    private val pickedVoiceFile = mutableStateOf<CustomVoices.Picked?>(null)

    /**
     * The system's file picker, for one audio file. Like the photo picker it
     * asks for no storage permission: the owner chooses one file and the app
     * may read that one, once.
     */
    private val pickVoiceFile = registerForActivityResult(
        ActivityResultContracts.OpenDocument(),
    ) { uri ->
        if (uri == null) return@registerForActivityResult
        lifecycleScope.launch {
            pickedVoiceFile.value = withContext(Dispatchers.IO) { readVoiceFile(uri) }
        }
    }

    /** At most one byte over the PC's limit is read - enough to say "too big". */
    private fun readVoiceFile(uri: Uri): CustomVoices.Picked {
        val limit = CustomVoices.Limits().maxClipBytes
        val bytes = runCatching {
            contentResolver.openInputStream(uri)?.use { input ->
                val out = java.io.ByteArrayOutputStream()
                val buf = ByteArray(64 * 1024)
                while (out.size() <= limit) {
                    val n = input.read(buf)
                    if (n < 0) break
                    out.write(buf, 0, n)
                }
                out.toByteArray()
            }
        }.getOrNull() ?: return CustomVoices.Picked(ByteArray(0), null, "That file could not be read.")
        return CustomVoices.picked(bytes, limit)
    }

    /**
     * A document to send with the next question ([AttachFile]), or null. In
     * memory only - never saved, never in a Bundle (a rotation drops it; the
     * owner picks it again), never logged.
     */
    private val attachedFile = mutableStateOf<AttachFile.Ready?>(null)

    /** True while a picked document is being read into memory. */
    private val attachBusy = mutableStateOf(false)

    /**
     * The ONE "Attach a file" row's picker (2026-10-29; the only way to send a
     * document, a RECORDING (2026-11-18) OR a photo since 2026-11-01, when the
     * owner asked for the Photo row to go: "ATTach a file on my Android phone
     * will bring up the option to add a photo").
     *
     * It is the same `ActivityResultContracts.OpenDocument()` the custom-voice
     * WAV uses, with no storage permission (the owner chooses one file and the
     * app may read that one, once). The filter comes from [AttachFile.MIME_TYPES]
     * - the documents `my_files` reads and the recordings `jarvis_media_read`
     * reads, plus an image type wildcard only while the PC's Pictures feature
     * works - and nothing the PC has no reader for, so a 400 MB video cannot be
     * picked only to be refused.
     *
     * A photo the picker returns is routed BEFORE a byte is read: it goes down
     * the picture path ([attachPickedPicture] -> [PictureEncoder] -> [ChatPicture]),
     * never [readAttachFile]. The decision is the pure [AttachFile.goesToPicture].
     */
    private val pickAttachFile = registerForActivityResult(
        ActivityResultContracts.OpenDocument(),
    ) { uri ->
        if (uri == null) return@registerForActivityResult
        // The provider is asked about this pick OFF the main thread (2026-11-02):
        // a cloud or slow provider runs its query in the picker's callback, and
        // that callback is on the UI thread. lifecycleScope cancels this if the
        // activity is gone, so nothing posts back into a dead screen.
        lifecycleScope.launch {
            // ONE read of the provider's own name, stated size and type, used
            // for both the routing decision and the document read - the name
            // used to be queried twice (once here, once in readAttachFile).
            val info = withContext(Dispatchers.IO) { readPickInfo(uri) }
            if (AttachFile.goesToPicture(info.name, info.mime)) {
                attachPickedPicture(uri)
                return@launch
            }
            attachBusy.value = true
            when (val out = withContext(Dispatchers.IO) { readAttachFile(uri, info) }) {
                is AttachFile.Picked.Ok -> attachedFile.value = out.file
                is AttachFile.Picked.Refused -> JarvisRuntime.setNotice(out.why)
            }
            attachBusy.value = false
        }
    }

    /**
     * What the provider says about one pick, before a byte is read: its own
     * name for the file, the size it states (or -1 when it states none), and
     * its MIME type. One query, one `getType`, off the main thread.
     */
    private class PickInfo(val name: String?, val stated: Long, val mime: String?)

    /**
     * The provider's own name, stated size and type for one pick, read WITHOUT
     * opening the file. This is all the routing decision needs
     * ([AttachFile.goesToPicture]) and all the document read's refusals need
     * before the bytes are touched, so the provider is asked exactly once.
     *
     * A provider is not obliged to answer: a failed query leaves the name and
     * size unknown, and the pick is still decided by its bytes and its
     * extension - a query that cannot answer is not a refusal by itself.
     */
    private fun readPickInfo(uri: Uri): PickInfo {
        var name: String? = null
        var stated = -1L
        runCatching {
            contentResolver.query(
                uri,
                arrayOf(android.provider.OpenableColumns.DISPLAY_NAME, android.provider.OpenableColumns.SIZE),
                null, null, null,
            )?.use { c ->
                // By NAME, not by position: a provider is not obliged to hand
                // the columns back in the order they were asked for.
                val nameAt = c.getColumnIndex(android.provider.OpenableColumns.DISPLAY_NAME)
                val sizeAt = c.getColumnIndex(android.provider.OpenableColumns.SIZE)
                if (c.moveToFirst()) {
                    name = if (nameAt >= 0 && !c.isNull(nameAt)) c.getString(nameAt) else null
                    stated = if (sizeAt >= 0 && !c.isNull(sizeAt)) c.getLong(sizeAt) else -1L
                }
            }
        }
        val mime = runCatching { contentResolver.getType(uri) }.getOrNull()
        return PickInfo(name, stated, mime)
    }

    /**
     * A photo picked through the one "Attach a file" row.
     *
     * It goes down the PICTURE path - [attachPicture] -> [PictureEncoder] ->
     * [ChatPicture] - so it gets the same vision model and the same
     * black-boxed secrets the Photo row always did, and it is never read as a
     * document. The Photo row's own gate is kept here, asked after the pick
     * instead of before it: a PC whose Pictures feature is off is refused in
     * plain words ([AttachFile.photoNeedsPictures]) rather than having its
     * photo's bytes read as a file.
     *
     * The switch is ASKED AGAIN before it is trusted (2026-11-02): the cached
     * flow is whatever the last read said, and the owner may just have turned
     * Pictures on (or off) in Brain. A read that fails is not "on": the
     * refusal then carries the PC's own reason, the same shape the shared
     * picture uses ([ChatPicture.sharedRefusal]). The send checks again too
     * ([JarvisRuntime.pictureBlocker]), so this is the early, plain-words half.
     */
    private suspend fun attachPickedPicture(uri: Uri) {
        // No PC, or out of reach, and a model here can look at photos: keep it
        // for the phone's own answer. The PC's Pictures switch does not apply.
        if (JarvisRuntime.photosAnsweredHere()) {
            attachPicture(uri)
            return
        }
        if (JarvisRuntime.phoneOnlyNow()) {
            JarvisRuntime.setNotice(com.jarvis.client.localai.PhonePhotos.NEED_MODEL)
            return
        }
        JarvisRuntime.refreshSecondCard()
        val read = JarvisRuntime.secondCard.value
        if (!SecondCard.picturesTaken(read)) {
            JarvisRuntime.setNotice(
                AttachFile.photoNeedsPictures(ChatPicture.notWorkingWhy(read)),
            )
            return
        }
        attachPicture(uri)
    }

    /**
     * One document, read once, into memory: the name and kind already read for
     * the routing decision ([PickInfo]), then at most one byte over
     * [AttachFile.MAX_BYTES] - the same "one byte over" the WAV picker uses,
     * so a 40 MB file is refused with its real size in the sentence instead of
     * being read in full. Nothing is copied anywhere: the bytes live in the
     * returned [AttachFile.Ready] and nowhere else.
     */
    private fun readAttachFile(uri: Uri, info: PickInfo): AttachFile.Picked {
        val name = info.name
        // A kind this app does not read is refused before a byte is read.
        if (AttachFile.kindFor(name, info.mime) == null) {
            return AttachFile.Picked.Refused(AttachFile.wrongKind(AttachFile.shownName(name)))
        }
        // The provider's own size, when it states one: a 40 MB file is refused
        // with the real number in the sentence and nothing is read.
        if (info.stated > AttachFile.MAX_BYTES) return AttachFile.Picked.Refused(AttachFile.tooBig(info.stated))
        val limit = AttachFile.MAX_BYTES
        val bytes = runCatching {
            contentResolver.openInputStream(uri)?.use { input ->
                val out = java.io.ByteArrayOutputStream()
                val buf = ByteArray(64 * 1024)
                while (out.size() <= limit) {
                    val n = input.read(buf)
                    if (n < 0) break
                    out.write(buf, 0, n)
                }
                out.toByteArray()
            }
        }.getOrNull() ?: return AttachFile.Picked.Refused(AttachFile.UNREADABLE)
        return AttachFile.picked(bytes, name, info.mime)
    }

    /**
     * One document or recording from another app's Share menu (2026-12-24),
     * read exactly as a pick from "Attach a file" is - same kinds, same size
     * cap, same chip - and NOT sent: the owner types a question and taps Send.
     * A photo that arrives this way takes the picture path, as a pick does.
     *
     * Runs in `lifecycleScope`, not in the effect that calls it: clearing
     * [sharedFile] restarts that effect, which would cancel the read.
     */
    private fun attachSharedFile(uri: Uri) {
        lifecycleScope.launch {
            val info = withContext(Dispatchers.IO) { readPickInfo(uri) }
            if (AttachFile.goesToPicture(info.name, info.mime)) {
                attachPickedPicture(uri)
                return@launch
            }
            attachBusy.value = true
            when (val out = withContext(Dispatchers.IO) { readAttachFile(uri, info) }) {
                is AttachFile.Picked.Ok -> attachedFile.value = out.file
                is AttachFile.Picked.Refused -> JarvisRuntime.setNotice(SharedFile.refused(out.why))
            }
            attachBusy.value = false
        }
    }

    // ------------------------------------- phone upload (2026-11-05) ---------
    // Two doors on Settings' Folders row: "Send a file from your phone" and
    // "Bring in a Notion export". Both use the same `OpenDocument()` picker as
    // the attach row (no storage permission: the owner chooses one file, and
    // the app may read that one, twice - once to measure it, once to send it).
    // Neither reads the file into memory: `JarvisRuntime` streams it in 1 MiB
    // chunks. Since 2026-11-13 the first door takes ANY file type and the PC
    // stores it as a plain file; a photo takes this door as a plain copy and
    // never the chat picture path.

    /** The listed folder the next picked file goes into, or null. */
    private val sendDocumentInto = mutableStateOf<String?>(null)

    /** The vault id the next picked Notion `.zip` goes into, or null. */
    private val notionVaultId = mutableStateOf<String?>(null)

    /**
     * "Send a file from your phone": ANY files, offered with the wildcard MIME
     * filter ([AttachFile.SEND_FILE_MIME_TYPES] - never the chat picture path),
     * and SEVERAL at once since 2026-11-23 (the owner's "I should be able to
     * send as many files of different kinds as I want to my PC"). The folder
     * was chosen one tap earlier, from the PC's own list, and every file of the
     * pick goes into that one folder - one whole transfer after another, each
     * with its own card on the PC.
     *
     * The PC stores the bytes as plain files under the names the picks have and
     * never opens, runs, parses, indexes or shows them to a model on this path,
     * so there is no client-side type list and no Pictures feature needed. A
     * photo picked here is NOT routed to [AttachFile.goesToPicture] or
     * [ChatPicture]: it is a file copy on this door (2026-11-13).
     *
     * The provider's name, size and type are read first for EVERY pick, and a
     * pick is refused in plain words BEFORE a byte leaves the phone
     * ([Upload.refusal]); the rest of the batch still goes. A file past the
     * 2 GiB cap is refused by the measure pass without being read in full. The
     * server's own sentence is shown verbatim when the PC refuses at `begin` or
     * `finish`.
     */
    private val pickSendDocuments = registerForActivityResult(
        ActivityResultContracts.OpenMultipleDocuments(),
    ) { uris ->
        val into = sendDocumentInto.value ?: return@registerForActivityResult
        sendDocumentInto.value = null
        if (uris.isEmpty()) return@registerForActivityResult
        lifecycleScope.launch {
            val queue = ArrayList<Upload.Queued>(uris.size)
            var skipped = 0
            var firstSkip: String? = null
            for (uri in uris) {
                val info = withContext(Dispatchers.IO) { readPickInfo(uri) }
                val refusal = Upload.refusal(info.name, info.mime, info.stated, Upload.Purpose.DOCUMENT)
                if (refusal != null) {
                    skipped += 1
                    if (firstSkip == null) firstSkip = refusal
                    continue
                }
                queue.add(
                    Upload.Queued(AttachFile.shownName(info.name), info.mime) { openPicked(uri) },
                )
            }
            JarvisRuntime.startSendDocuments(into, queue, skipped, firstSkip)
        }
    }

    /**
     * "Bring in a Notion export": `.zip` only. Both types are offered because
     * Android providers commonly report `application/octet-stream` for a zip;
     * [Upload.refusal] decides by the NAME, the same name-first rule
     * [AttachFile.kindFor] uses. The owner exports from Notion himself - there
     * is no Notion login or token anywhere in this app.
     */
    private val pickNotionZip = registerForActivityResult(
        ActivityResultContracts.OpenDocument(),
    ) { uri ->
        val vault = notionVaultId.value ?: return@registerForActivityResult
        notionVaultId.value = null
        if (uri == null) return@registerForActivityResult
        lifecycleScope.launch {
            val info = withContext(Dispatchers.IO) { readPickInfo(uri) }
            val refusal = Upload.refusal(info.name, info.mime, info.stated, Upload.Purpose.NOTION)
            if (refusal != null) {
                JarvisRuntime.setNotice(refusal)
                return@launch
            }
            JarvisRuntime.startNotionUpload(
                vault = vault,
                name = AttachFile.shownName(info.name),
                mime = info.mime,
                open = { openPicked(uri) },
            )
        }
    }

    /** The chosen provider file, opened fresh for each of the two passes. Never kept. */
    private fun openPicked(uri: Uri): java.io.InputStream? =
        runCatching { contentResolver.openInputStream(uri) }.getOrNull()

    // ------------------------------------- phone settings backup (2026-11-13) --
    // "Phone settings backup" on Settings: ONE password-locked file holding
    // THIS phone's settings only (data/SettingsBackup.kt - the pairing token's
    // own file is deliberately not on its list). Both doors use Android's own
    // document picker: CreateDocument to choose where to save, OpenDocument to
    // choose what to restore. The preferences are not touched until the whole
    // file has authenticated, so a wrong password or a damaged file leaves the
    // phone exactly as it was.

    /** The password from the plate's dialog, waiting for the picker; cleared after use. */
    private val phoneBackupPassword = mutableStateOf<CharArray?>(null)

    /** The one sentence the last save/restore produced, and whether it is bad news. */
    private val phoneBackupLine = mutableStateOf<String?>(null)
    private val phoneBackupLineIsWarning = mutableStateOf(false)
    private val phoneBackupBusy = mutableStateOf(false)

    private val createPhoneBackup = registerForActivityResult(
        ActivityResultContracts.CreateDocument("application/octet-stream"),
    ) { uri ->
        val password = phoneBackupPassword.value
        phoneBackupPassword.value = null
        if (uri == null || password == null) {
            password?.fill('\u0000')
            return@registerForActivityResult
        }
        lifecycleScope.launch {
            phoneBackupBusy.value = true
            try {
                val outcome = withContext(Dispatchers.IO) {
                    runCatching {
                        val out = contentResolver.openOutputStream(uri)
                            ?: error("the chosen place could not be written")
                        out.use { SettingsBackupStore.save(this@MainActivity, password, it) }
                    }
                }
                outcome.fold(
                    onSuccess = { line ->
                        phoneBackupLine.value = line
                        phoneBackupLineIsWarning.value = false
                    },
                    onFailure = { failure ->
                        phoneBackupLine.value = if (failure is NothingToBackUpException) {
                            SettingsBackup.NOTHING_TO_BACK_UP
                        } else {
                            SettingsBackup.SAVE_FAILED
                        }
                        phoneBackupLineIsWarning.value = true
                    },
                )
            } finally {
                password.fill('\u0000')
                phoneBackupBusy.value = false
            }
        }
    }

    private val openPhoneBackup = registerForActivityResult(
        ActivityResultContracts.OpenDocument(),
    ) { uri ->
        val password = phoneBackupPassword.value
        phoneBackupPassword.value = null
        if (uri == null || password == null) {
            password?.fill('\u0000')
            return@registerForActivityResult
        }
        lifecycleScope.launch {
            phoneBackupBusy.value = true
            try {
                val restored = withContext(Dispatchers.IO) {
                    runCatching {
                        val input = contentResolver.openInputStream(uri)
                            ?: error("the chosen file could not be read")
                        input.use { SettingsBackupStore.restore(this@MainActivity, password, it) }
                    }.getOrElse {
                        SettingsBackupStore.Restored.Refused(SettingsBackup.DAMAGED)
                    }
                }
                when (restored) {
                    is SettingsBackupStore.Restored.Done -> {
                        JarvisRuntime.settings.reloadSecurity()
                        phoneBackupLine.value = restored.line
                        phoneBackupLineIsWarning.value = false
                    }
                    is SettingsBackupStore.Restored.Refused -> {
                        phoneBackupLine.value = restored.words
                        phoneBackupLineIsWarning.value = true
                    }
                }
            } finally {
                password.fill('\u0000')
                phoneBackupBusy.value = false
            }
        }
    }

    /**
     * Reads one photo - picked, or shared from another app - and makes it
     * small enough for the PC ([PictureEncoder]). The same path for both, so
     * the same size limits hold for both.
     */
    private fun attachPicture(uri: Uri) {
        pictureBusy.value = true
        lifecycleScope.launch {
            when (val out = PictureEncoder.encode(this@MainActivity, uri)) {
                is PictureEncoder.Outcome.Ok -> picture.value = out.picture
                is PictureEncoder.Outcome.Failed -> JarvisRuntime.setNotice(out.why)
            }
            pictureBusy.value = false
        }
    }

    /**
     * One Boolean, and nothing the owner typed: whether the Quick note sheet
     * was open. The note's words are `rememberSaveable` inside the sheet (Compose
     * saves those into this same Bundle), so writing this flag is what lets the
     * restored sheet come back with them (2026-11-02). Without it a rotation
     * closed the sheet and the note went with it.
     */
    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        outState.putBoolean(STATE_QUICK_NOTE_OPEN, quickNoteOpen.value)
    }

    /**
     * A send that failed puts back what it was carrying.
     *
     * The strip goes as the bytes leave (so nobody reads "attached" over an
     * answer that is already arriving), and the bytes are held nowhere else -
     * [AttachFile] and [ChatPicture] promise never to write, keep or log them.
     * So a send that comes back with no answer and the chat's own error on
     * screen (offline, a stale link, the PC refusing, an oversize body) puts
     * the file and the picture back under the composer; otherwise the owner's
     * only copy is gone and nothing but the error is left.
     *
     * Stop is NOT a failure: the answer is null there too, but the chat puts
     * no error on screen because the bytes were already on their way. Putting
     * them back would invite a second copy of a file the PC already read
     * ([StagedLine.comesBack] is that rule, and is tested apart from this).
     *
     * A slot is only filled while it is still empty: a file the owner picked
     * during the failing send is theirs, not this one's.
     */
    private fun putBackUnsent(answer: String?, doc: AttachFile.Ready?, pic: ChatPicture.Ready?) {
        if (!StagedLine.comesBack(answer, JarvisRuntime.chat.error.value != null)) return
        if (doc != null && attachedFile.value == null) attachedFile.value = doc
        if (pic != null && picture.value == null) picture.value = pic
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // An NFC tag that opened Atlas reads as the app's own action from here on.
        intent?.let { setIntent(fromNfcTag(it, announce = savedInstanceState == null)) }
        // The app is dark whatever the phone is set to. The automatic bar style
        // drew black icons on it, and a white strip at the bottom, on a phone in
        // light mode (field test, 2026-12-22).
        enableEdgeToEdge(
            statusBarStyle = SystemBarStyle.dark(android.graphics.Color.TRANSPARENT),
            navigationBarStyle = SystemBarStyle.dark(android.graphics.Color.TRANSPARENT),
        )
        // Restored BEFORE the first composition, so the sheet is composed on
        // the first frame and its `rememberSaveable` note text is found again.
        quickNoteOpen.value = savedInstanceState?.getBoolean(STATE_QUICK_NOTE_OPEN) == true

        // Caught rather than allowed to kill the activity. Everything the
        // runtime builds — the Keystore, the preferences, the HTTP client —
        // can fail on a device in a way it cannot here, and "the app closed"
        // is the least useful thing it could say about that.
        runCatching { JarvisRuntime.initialize(this) }
            .onFailure { startupError.value = it.stackTraceToString() }

        lastCrash.value = CrashLog.read(this)
        // The body tap and Review only focus a card and are harmless to
        // re-read from a rebuilt activity.
        readApprovalIntent(intent)
        // `fresh`: a rotation rebuilds this activity from the SAME launch
        // intent - a Live start (the tile, "Resume") or a share into Live
        // must not happen again then.
        readShareIntent(intent, fresh = savedInstanceState == null)
        readVoiceIntent(intent)
        readLiveIntent(intent, fresh = savedInstanceState == null)
        readHandoffIntent(intent)
        readUpdatePhoneIntent(intent, fresh = savedInstanceState == null)
        readQuickNoteIntent(intent)
        readBriefingIntent(intent)
        readWorkIntent(intent)
        readCalendarIntent(intent)
        if (savedInstanceState == null) readWidgetTapIntent(intent)
        // Only on a fresh start: a rotation hands back the SAME launch intent,
        // and must not start a look's two minutes again.
        if (savedInstanceState == null) readLookIntent(intent)
        // Only on a fresh start. A rotation (or a restore after Android
        // reclaimed the process) builds this activity again from the SAME
        // launch intent, and the other readers above only navigate, so
        // re-reading them is harmless - but this one sends a question, and
        // must not ask it again every time the phone turns.
        if (savedInstanceState == null) readShortcutQuestionIntent(intent)
        // Only on a fresh start: a rotation (or Android rebuilding the app)
        // hands the same intent back, and must not open the microphone again
        // after the owner has switched listening off.
        if (savedInstanceState == null) readResumeListeningIntent(intent)
        readTileSettingsIntent(intent)

        // The start-up animation: only when Atlas is opened from its icon, once
        // a run - never in the way of a share, a widget tap or a shortcut.
        if (savedInstanceState == null && !startupPlayed &&
            intent?.hasCategory(Intent.CATEGORY_LAUNCHER) == true
        ) {
            startupPending.value = true
        }
        startupPlayed = true

        setContent { App() }

        // Ask AFTER setContent, so there is a decor view to vote through on
        // API 35+. A high-refresh panel renders an app at 60 until it asks,
        // so every carefully paced frame in the reactor was landing on half
        // the vsyncs the hardware had available.
        DisplayRate.request(this, window.peekDecorView())
        // The owner's own screen-refresh-rate pick, restored before the window
        // is asked for anything (data/ScreenRate.kt). `request` above only
        // READS the panel's modes and rate for the picker; this is what
        // actually asks for the owner's choice, and it reads back what the
        // panel did with it - the pick may be refused (ColorOS ignores a
        // window's request outright), and when it is, the plate says so rather
        // than leaving the owner believing it worked.
        DisplayRate.setChosenHz(JarvisRuntime.appearance.screenRate.value)
        DisplayRate.applyChosen(this, window.peekDecorView())
    }

    /**
     * `launchMode="singleTask"`, so a second tap on a notification re-delivers
     * the intent here rather than creating an activity. Without this override
     * the extra was read once, at cold start, and every later tap opened the
     * app on whatever screen it was last on — which for a decision request is
     * the same as the notification not being tappable.
     */
    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        val incoming = fromNfcTag(intent)
        setIntent(incoming)
        readApprovalIntent(incoming)
        readShareIntent(incoming)
        readVoiceIntent(incoming)
        readLiveIntent(incoming)
        readHandoffIntent(incoming)
        readUpdatePhoneIntent(incoming)
        readQuickNoteIntent(incoming)
        readBriefingIntent(incoming)
        readWorkIntent(incoming)
        readCalendarIntent(incoming)
        readWidgetTapIntent(incoming)
        readLookIntent(incoming)
        readShortcutQuestionIntent(incoming)
        readResumeListeningIntent(incoming)
        readTileSettingsIntent(incoming)
    }

    /**
     * An NFC tag holding `atlas://do/<name>` ([AtlasTriggers]), turned into the
     * app's own action for that name - the same one a shortcut or the widget
     * sends, and never one that needs this app's proof, so Live only opens its
     * screen. Any other intent comes back unchanged. A tag Atlas does not know
     * becomes a plain open of the app, with one line saying nothing happened.
     * Nothing else is read from the tag.
     */
    private fun fromNfcTag(intent: Intent, announce: Boolean = true): Intent {
        if (intent.action != android.nfc.NfcAdapter.ACTION_NDEF_DISCOVERED) return intent
        val replay = intent.flags and Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY
        val action = AtlasTriggers.actionFor(intent.dataString)
        if (action == null) {
            if (announce && replay == 0) {
                runCatching { android.widget.Toast.makeText(this, AtlasTriggers.UNKNOWN, android.widget.Toast.LENGTH_LONG).show() }
            }
            return Intent(this, MainActivity::class.java).addFlags(replay)
        }
        return Intent(this, MainActivity::class.java).setAction(action).addFlags(replay)
    }

    /**
     * The assistant gesture's hand-off ([com.jarvis.client.assistant.
     * JarvisVoiceInteractionSession]): the look (or the reason for none) is
     * already in [ScreenLook] / the notice line; this only takes the owner to
     * Home, where the chip is. `singleTask`, so the `onNewIntent` half is
     * needed too.
     */
    private fun readLookIntent(intent: Intent?) {
        if (intent?.action != ACTION_OPEN_LOOK) return
        // Reopened from Recents, Android replays the intent that first opened
        // the task: that is not a new look.
        if ((intent.flags and Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY) != 0) return
        openLookRequested.value = true
    }

    /**
     * The restart notice ([com.jarvis.client.data.WakeResume]). Only a flag:
     * listening starts in App(), after App lock, never from here.
     */
    private fun readResumeListeningIntent(intent: Intent?) {
        if (intent?.action != ACTION_RESUME_LISTENING) return
        // Reopened from Recents, Android replays the intent that first
        // opened the task: that is not a new tap.
        if ((intent.flags and Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY) != 0) return
        resumeListeningRequestedAt.value = android.os.SystemClock.elapsedRealtime()
    }

    /** An empty Quick Settings tile slot: open Settings at the tile section. */
    private fun readTileSettingsIntent(intent: Intent?) {
        if (intent?.action != ACTION_OPEN_TILE_SETTINGS) return
        openTileSettingsRequested.value = true
    }

    /**
     * The "your morning briefing is ready" notification: open Mind, where the
     * briefing is. `singleTask`, so the `onNewIntent` half is needed too.
     */
    private fun readBriefingIntent(intent: Intent?) {
        if (intent?.action != ACTION_OPEN_BRIEFING) return
        openBriefingRequested.value = true
    }

    /**
     * A finished background job's notification was tapped: open the Work pane,
     * where the result already is. The notice carried the job's label and its
     * state and nothing else - no result, no params - so this is navigation,
     * not a delivery. `singleTask`, so the `onNewIntent` half is needed too,
     * same as [readBriefingIntent].
     */
    private fun readWorkIntent(intent: Intent?) {
        if (intent?.action != ACTION_OPEN_WORK) return
        openWorkRequested.value = true
    }

    /**
     * The calendar widget's tap: open the Calendar screen - or, while the
     * feature is off, Settings at its own row, which is the one thing that
     * fixes what the widget just said (design decision D5). `singleTask`, so
     * the `onNewIntent` half is needed too, same as [readBriefingIntent].
     *
     * Two actions and one reader, rather than a flag on the intent: the widget
     * knows which sentence it drew, and the screen that opens must be the one
     * that matches it.
     */
    private fun readWidgetTapIntent(intent: Intent?) {
        when (intent?.action) {
            ACTION_OPEN_HOME, ACTION_OPEN_HABITS, ACTION_OPEN_WIDGETS -> widgetTapRequested.value = intent.action
        }
    }

    private fun readCalendarIntent(intent: Intent?) {
        when (intent?.action) {
            ACTION_OPEN_CALENDAR -> openCalendarRequested.value = true
            ACTION_OPEN_CALENDAR_SETTINGS -> openCalendarSettingsRequested.value = true
        }
    }

    /**
     * The "Brief me now" and "What did I miss?" app-icon shortcuts
     * (res/xml/shortcuts.xml, [AppShortcuts]): Home, asking that sentence.
     * `singleTask`, so the `onNewIntent` half is needed too.
     */
    private fun readShortcutQuestionIntent(intent: Intent?) {
        val question = AppShortcuts.questionFor(intent?.action) ?: return
        shortcutQuestion.value = question
    }

    /**
     * The home-screen widget's Note button: open the app on Home with the
     * quick-note field open. `singleTask`, so the `onNewIntent` half is
     * needed too, same as [readVoiceIntent].
     */
    private fun readQuickNoteIntent(intent: Intent?) {
        if (intent?.action != ACTION_QUICK_NOTE) return
        quickNoteOpen.value = true
    }

    /**
     * The approval-notification intents, read. Each one only focuses a card.
     *
     * [ApprovalNotifier.ACTION_OPEN_APPROVAL] is the notification's body tap
     * and its Review in Atlas button. Since 2026-12-13 (the owner's choice)
     * there is no Approve on a notification: every approval opens the card
     * first, and the card's own Approve - with its fingerprint and signed
     * path - is the only way to give one. [InternalLaunch.OLD_APPROVE_ACTION]
     * is what an older build's Approve carried; a stale one still in the
     * drawer after an update is read exactly like Review, so it opens the card
     * and approves nothing. Neither needs proof, because neither decides.
     */
    private fun readApprovalIntent(intent: Intent?) {
        if (intent == null) return
        when (intent.action) {
            ApprovalNotifier.ACTION_OPEN_APPROVAL,
            InternalLaunch.OLD_APPROVE_ACTION,
            -> focusApproval.value = intent.getStringExtra(ApprovalNotifier.EXTRA_APPROVAL_ID).orEmpty()
        }
    }

    /**
     * `singleTask`, so a second tap on the widget's Mic action while the app
     * is already open re-delivers here rather than starting a new instance -
     * same reason [readApprovalIntent] needs the `onNewIntent` half too.
     */
    private fun readVoiceIntent(intent: Intent?) {
        if (intent?.action != ACTION_START_VOICE) return
        startVoiceRequested.value = true
    }

    /**
     * The Atlas Live notification: its screen (behind the app lock, as
     * ever). The Quick Settings tile and the "Resume" notification also
     * start Live - the owner's own tap - once the app is unlocked.
     */
    private fun readLiveIntent(intent: Intent?, fresh: Boolean = true) {
        // MainActivity is exported, so any app can send these actions. START
        // and RESUME need this app's own proof (InternalLaunch); without it
        // they only open the Live screen, where the owner presses Start.
        val what = InternalLaunch.decide(
            intent?.action,
            intent?.getStringExtra(InternalLaunch.EXTRA_PROOF),
            InternalLaunch.token(this),
            fresh,
        )
        when (what) {
            InternalLaunch.Launch.OPEN_LIVE_SCREEN -> openLiveRequested.value = true
            InternalLaunch.Launch.HEADSET_PRESS -> {
                openLiveRequested.value = true
                // Decided at the press: locked now means never, not "after
                // you unlock". Reopening from Recents replays the old intent.
                val replay = (intent?.flags ?: 0) and Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY
                if (replay == 0 && headsetMayStart()) headsetStartRequested.value = true
            }
            InternalLaunch.Launch.START_LIVE -> startLiveRequested.value = "start"
            InternalLaunch.Launch.RESUME_LIVE -> startLiveRequested.value = "resume"
            else -> Unit
        }
    }

    /** voice/HeadsetStart.kt's rule, read from this phone now. */
    private fun headsetMayStart(): Boolean {
        val security = JarvisRuntime.settings.security.value
        val keyguard = getSystemService(android.app.KeyguardManager::class.java)
        val devices = runCatching {
            getSystemService(android.media.AudioManager::class.java)
                .availableCommunicationDevices.map { it.type }
        }.getOrDefault(emptyList())
        return com.jarvis.client.voice.HeadsetStart.mayStart(
            settingOn = security.headsetStartsLive,
            phoneLocked = keyguard?.let { it.isKeyguardLocked || it.isDeviceLocked },
            appWouldLock = lockSession.wouldLock(android.os.SystemClock.elapsedRealtime(), security),
            deviceTypes = devices,
        )
    }

    /** The "a website needs you" alert: the Solve it here screen (behind the app lock, as ever). Needs this app's own proof. */
    private fun readHandoffIntent(intent: Intent?) {
        val what = InternalLaunch.decide(
            intent?.action,
            intent?.getStringExtra(InternalLaunch.EXTRA_PROOF),
            InternalLaunch.token(this),
            true,
        )
        if (what != InternalLaunch.Launch.OPEN_HANDOFF) return
        openHandoffRequested.value = true
    }

    /** The "Update Atlas on this phone?" notification. Needs this app's own proof; never replayed by a rotation. */
    private fun readUpdatePhoneIntent(intent: Intent?, fresh: Boolean = true) {
        val what = InternalLaunch.decide(
            intent?.action,
            intent?.getStringExtra(InternalLaunch.EXTRA_PROOF),
            InternalLaunch.token(this),
            fresh,
        )
        if (what == InternalLaunch.Launch.UPDATE_PHONE) updatePhoneRequested.value = true
    }

    /**
     * `singleTask`, so a second share while the app is already open re-delivers
     * here rather than starting a new instance - same reason [readApprovalIntent]
     * needs the `onNewIntent` half too.
     */
    private fun readShareIntent(intent: Intent?, fresh: Boolean = true) {
        if (readRewriteIntent(intent, fresh)) return
        if (intent?.action != Intent.ACTION_SEND) return
        // "Talk about this in Live": the same share, through the second
        // entry (activity-alias ShareToLive). Text only; held for the Live
        // screen, never sent on its own.
        if (intent.component?.className?.endsWith(SHARE_TO_LIVE) == true) {
            val text = intent.getStringExtra(Intent.EXTRA_TEXT)?.trim()
            if (fresh && !text.isNullOrEmpty()) liveSharedText.value = text
            else if (fresh && intent.hasExtra(Intent.EXTRA_STREAM)) {
                JarvisRuntime.setNotice(SharedFile.LIVE_TAKES_WORDS)
            }
            return
        }
        // A shared .txt file is "text/plain" too, but carries a stream.
        val stream = intent.getParcelableExtra(Intent.EXTRA_STREAM, Uri::class.java)
        if (intent.type == "text/plain" && stream == null) {
            val text = intent.getStringExtra(Intent.EXTRA_TEXT)?.trim()
            // Not on a rotation, or the held chip doubles (audit M2).
            if (fresh && !text.isNullOrEmpty()) sharedText.value = text
            return
        }
        // One photo, document or recording; its words become the Shared text chip.
        if (stream == null) return
        // Not on a rotation (M2), nor a replay from Recents.
        if (!fresh) return
        if (intent.flags and Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY != 0) return
        intent.getStringExtra(Intent.EXTRA_TEXT)?.trim()?.takeIf { it.isNotEmpty() }
            ?.let { sharedText.value = it }
        if (!SharedFile.mayOpen(stream.scheme, stream.authority, packageName)) {
            JarvisRuntime.setNotice(SharedFile.NOT_OPENED)
            return
        }
        if (ChatPicture.isSharedImage(intent.type)) sharedPicture.value = stream else sharedFile.value = stream
    }

    /**
     * "Rewrite with Atlas" from another app's text menu (2026-12-12): the
     * selected words are held like a share, and nothing is sent here. True
     * when the intent was that menu's, so [readShareIntent] stops there.
     */
    private fun readRewriteIntent(intent: Intent?, fresh: Boolean): Boolean {
        if (intent?.action == com.jarvis.client.net.RewriteText.ACTION) {
            val text = com.jarvis.client.net.RewriteText.take(
                intent.getCharSequenceExtra(com.jarvis.client.net.RewriteText.EXTRA),
            )
            if (fresh && text != null) processText.value = text
            return true
        }
        return false
    }

    /**
     * Today, as a plain `YYYY-MM-DD` - what "not now" on the sleep offer
     * actually promises to remember, and for how long. See `sleepOfferDismissedOn`
     * below: the old `Boolean` this replaces made a dismissal permanent, because
     * `rememberSaveable` survives exactly the kind of process death - the OS
     * reclaiming a backgrounded app under memory pressure - that this offer is
     * ABOUT. A user who dismissed it once could open the app two days later,
     * have Android hand back the saved `true` from before, and never see the
     * offer again until they cleared app data. Recomputed on each call rather
     * than cached: a value fixed at first composition would miss the day
     * actually rolling over while the app sits open past midnight.
     */
    private fun todayLocal(): String = java.time.LocalDate.now().toString()

    /**
     * The "hey Atlas" switches, for Settings, Voice. They used to sit on
     * Platform checks (settings audit, 2026-09-30, "move them and add a jump
     * list"): a desktop with the same list keeps them in Settings, Voice, and a
     * check is something to read, not a place to change how Atlas listens.
     * Everything here is what that branch already did - the same calls, the same
     * approval card for turning the desktop's switch on, the same "off is at once".
     */
    @Composable
    private fun VoiceSwitches() {
        val voice = JarvisRuntime.voice
        val voiceStatus by voice.status.collectAsState()
        val wakeWord by voice.wakeWord.collectAsState()
        val phoneListening by WakeWordService.state.collectAsState()
        val interruptChoice by JarvisRuntime.settings.interrupt.collectAsState()
        val bargeStyleChoice by JarvisRuntime.settings.liveBargeStyle.collectAsState()
        val oneMomentOn by JarvisRuntime.settings.oneMoment.collectAsState()
        val wakeAwayOn by JarvisRuntime.settings.wakeAway.collectAsState()
        val quickStopOn by JarvisRuntime.settings.quickStop.collectAsState()
        val heardSoundOn by JarvisRuntime.settings.heardSound.collectAsState()
        val keepReadingOn by JarvisRuntime.settings.keepReading.collectAsState()
        val tidySpeechOn by JarvisRuntime.settings.tidySpeech.collectAsState()
        val tidyVoice by JarvisRuntime.voice.status.collectAsState()
        val hapticLevelNow by JarvisRuntime.settings.hapticLevel.collectAsState()
        // "Mic button while Atlas is busy" - the PC's one choice.
        val micPressNow by JarvisRuntime.settings.micPress.collectAsState()
        // The owner's own setting of 2026-11-05, this phone's and off by
        // default: may a mic-press question on an unlocked phone read out an
        // answer that uses what Atlas remembers? (voice.MemoryAloud.)
        val memoryAloudOn by JarvisRuntime.settings.readMemoriesAloud.collectAsState()
        // THE ONE VOICE-CHECK SETTING (2026-11-03): the rule is the PC's
        // (jarvis_live.voice_check_needed); this reads its answer over the
        // existing Live route, so the switch shows the PC's value and never a
        // guess. null = the PC has not answered.
        val voiceCheckOn by JarvisRuntime.voiceCheck.collectAsState()
        val voiceCheckNotice by JarvisRuntime.voiceCheckNotice.collectAsState()
        // Asked once: whether this phone has an echo canceller at all. It
        // decides the barge-in default.
        val echoCanceller = remember {
            runCatching { AcousticEchoCanceler.isAvailable() }.getOrDefault(false)
        }
        var wakeBusy by remember { mutableStateOf(false) }
        var wakeNotice by remember { mutableStateOf<String?>(null) }
        // Why the restart notice could not start listening (data/WakeResume.kt):
        // shown once, under the switch.
        LaunchedEffect(resumeListeningNotice.value) {
            resumeListeningNotice.value?.let {
                wakeNotice = it
                resumeListeningNotice.value = null
            }
        }
        // The desktop's switch went off (from here, the desktop, or a restart):
        // this phone stops too. The listener also checks for itself every few
        // minutes.
        LaunchedEffect(wakeWord) {
            if (wakeWord == WakeWord.OFF && WakeWordService.state.value.on) {
                WakeWordService.stop(this@MainActivity)
            }
        }
        // Asked on arrival: a stale answer is the wrong thing to be reassured by.
        LaunchedEffect(Unit) { voice.refreshStatus() }
        // The one voice-check setting: read the PC's answer when the card is
        // shown. A read only - nothing is changed by opening Settings.
        LaunchedEffect(Unit) { JarvisRuntime.voiceCheckRead() }
        val liveUntrainedOn by JarvisRuntime.liveUntrained.collectAsState()
        val liveUntrainedNotice by JarvisRuntime.liveUntrainedNotice.collectAsState()
        LaunchedEffect(Unit) { JarvisRuntime.liveUntrainedRead() }

        WakeWordSwitchesCard(
            state = wakeWord,
            busy = wakeBusy,
            notice = wakeNotice,
            onTurnOff = {
                if (!wakeBusy) {
                    wakeBusy = true
                    wakeNotice = null
                    // This phone first: off must never wait on the network to
                    // close a microphone.
                    WakeWordService.stop(this@MainActivity)
                    lifecycleScope.launch {
                        wakeNotice = voice.setWakeWord(false)
                        wakeBusy = false
                    }
                }
            },
            onRecheck = {
                if (!wakeBusy) {
                    wakeBusy = true
                    lifecycleScope.launch {
                        voice.refreshStatus()
                        wakeBusy = false
                    }
                }
            },
            // Raises the approval card; turns nothing on.
            onTurnOn = {
                if (!wakeBusy) {
                    wakeBusy = true
                    wakeNotice = null
                    lifecycleScope.launch {
                        wakeNotice = voice.setWakeWord(true)
                        wakeBusy = false
                    }
                }
            },
            pending = voiceStatus.listening.wakeWordPending,
            phone = phoneListening,
            onPhone = { on ->
                if (on) {
                    wakeNotice = startPhoneListening()
                } else {
                    WakeWordService.stop(this@MainActivity)
                }
            },
            interrupt = interruptChoice,
            bargeInEchoCanceller = echoCanceller,
            // A setting on this phone only: it changes when the phone listens,
            // never what the desktop allows.
            onInterrupt = { v -> JarvisRuntime.settings.setInterrupt(v) },
            // Also this phone's own: pause at once or lower the voice when
            // someone talks over Atlas in Live (LiveRules.BARGE_STYLE).
            bargeStyle = bargeStyleChoice,
            onBargeStyle = { v -> JarvisRuntime.settings.setLiveBargeStyle(v) },
            // Also this phone's own: whether "One moment." is played when a tool
            // starts during a spoken question.
            oneMoment = oneMomentOn,
            onOneMoment = { on -> JarvisRuntime.settings.setOneMoment(on) },
            // And whether the "I heard you" sound plays.
            heardSound = heardSoundOn,
            onHeardSound = { on -> JarvisRuntime.settings.setHeardSound(on) },
            // Offered only when the PC can tidy.
            tidySpeech = tidySpeechOn.takeIf { tidyVoice.dictate.tidy },
            onTidySpeech = { on -> JarvisRuntime.settings.setTidySpeech(on) },
            keepReading = keepReadingOn,
            onKeepReading = { on -> JarvisRuntime.settings.setKeepReading(on) },
            hapticLevel = hapticLevelNow,
            onHapticLevel = { lvl ->
                JarvisRuntime.settings.setHapticLevel(lvl)
                com.jarvis.client.ui.Haptics.play(com.jarvis.client.ui.HapticCue.APPROVED)
            },
            // The owner's 2026-11-13 switch: while Atlas is speaking, a press
            // of the microphone stops the reply and starts listening. ON by
            // default, and this phone's alone - the words still go to the PC's
            // own voice route exactly as before.
            micPress = micPressNow,
            onMicPress = { JarvisRuntime.setMicPress(it) },
            // The owner's 2026-11-05 setting: read out an answer that uses
            // what Atlas remembers, on this phone's own mic press, while it
            // was unlocked. Off by default and this phone's alone - nothing
            // is sent to the PC to change.
            memoryAloud = memoryAloudOn,
            onMemoryAloud = { on -> JarvisRuntime.settings.setReadMemoriesAloud(on) },
            // The owner's 2026-11-03 switch. Asked on arrival like the wake
            // word's own state: a stale answer would show the wrong thing.
            voiceCheck = voiceCheckOn,
            onVoiceCheck = { on -> lifecycleScope.launch { JarvisRuntime.setVoiceCheck(on) } },
            voiceCheckNotice = voiceCheckNotice,
            untrained = liveUntrainedOn,
            onUntrained = { on -> lifecycleScope.launch { JarvisRuntime.setLiveUntrained(on) } },
            untrainedNotice = liveUntrainedNotice,
            // "Listen while my PC is off" (2026-12-13): this phone's own switch.
            wakeAway = wakeAwayOn,
            onWakeAway = { on -> JarvisRuntime.settings.setWakeAway(on) },
            wakeLastOn = remember(voiceStatus, wakeAwayOn) { JarvisRuntime.settings.wakeLastOn },
            // Quick phrase "Stop" for a ringing alarm (2026-12-15): off by default.
            quickStop = quickStopOn,
            onQuickStop = { on -> JarvisRuntime.settings.setQuickStop(on) },
        )
        // Call recording (2026-11-04), beside the other voice settings: the one
        // place to arm and disarm it, and the line that says what it is doing.
        // It reads its own state from CallRecordNow, so nothing has to be
        // threaded through Settings to reach it.
        CallRecordCard()
        // Unknown callers (2026-12-12): off by default, phone only, and it
        // never answers, rejects or records a call (UnknownCallersPlate.kt).
        UnknownCallersCard()
    }

    @Composable
    private fun App() {
        // Before anything else, and before touching the runtime: if startup
        // failed, everything below this would fail with it.
        startupError.value?.let { trace ->
            CrashScreen(
                title = "Atlas could not start",
                detail = trace,
                onDismiss = { finish() },
                // It closes the app, so it says so. "Continue" here promised
                // an app that was not going to appear.
                dismissLabel = "Close app",
            )
            return
        }
        if (!JarvisRuntime.isInitialized) {
            CrashScreen(
                title = "Atlas could not start",
                detail = "The runtime reported that it never initialised, and did not say why.",
                onDismiss = { finish() },
                dismissLabel = "Close app",
            )
            return
        }
        lastCrash.value?.let { trace ->
            CrashScreen(
                // A hang and a crash mean different things - "it froze
                // mid-sentence" against "it closed" - and both arrive through
                // this one note, so its first line picks the title.
                title = if (trace.startsWith(CrashLog.HANG_PREFIX)) {
                    "Atlas stopped responding"
                } else {
                    "Atlas stopped unexpectedly"
                },
                detail = trace,
                onDismiss = {
                    CrashLog.clear(this@MainActivity)
                    lastCrash.value = null
                },
            )
            return
        }

        val scope = rememberCoroutineScope()
        // Both live in the runtime now: the voice loop drives chat from
        // outside any activity, and a `remember` does not survive a rotation —
        // so a turn in flight used to lose its reply when the phone turned.
        val chat = JarvisRuntime.chat
        val voice = JarvisRuntime.voice
        val appearance = JarvisRuntime.appearance

        val nav = rememberNavState()
        NavBackHandler(nav)

        // Saveable, unlike before: a rotation on the checks screen used to be
        // able to bounce a paired device back to pairing, because this was the
        // one flag of the three that was not saved.
        var paired by rememberSaveable { mutableStateOf(JarvisRuntime.isPaired()) }
        // Pairing AGAIN, with a desktop already paired. `paired` stays true the
        // whole time: the saved desktop and token are still the ones in use,
        // and remain so unless the new ones connect (see onPair below). Before
        // this existed `paired` could only ever become true, so once paired the
        // pairing screen was unreachable - while the app's own BadToken message
        // told the owner to "paste it again". Saveable for the same reason
        // `paired` is: a rotation must not drop the owner out of the screen
        // they are typing into.
        var repairing by rememberSaveable { mutableStateOf(false) }
        // "Just this phone" (2026-12-26, offline/PhoneOnly.kt): the owner's
        // choice on the first screen, and whether its set-up was finished.
        // Being paired always wins over both (PhoneOnly.mode).
        var phoneOnlyChosen by rememberSaveable { mutableStateOf(JarvisRuntime.phoneOnlyChosen()) }
        var phoneOnlySetUp by rememberSaveable { mutableStateOf(JarvisRuntime.phoneOnlySetUpDone()) }
        // "Connect to my PC" was tapped on the first screen (or the "needs a
        // PC" page): today's pairing screen, until it connects or Back.
        var choosePairing by rememberSaveable { mutableStateOf(false) }
        // The address being typed on the pairing screen, held here rather than
        // inside it. The screen leaves composition when the owner opens Platform
        // checks or Help, and it used to take the typed address with it; Checks
        // then judged the saved one, usually blank. Only ever written to
        // settings by onPair, as before. Not a secret - the token is not here.
        var pairingHost by rememberSaveable { mutableStateOf(JarvisRuntime.settings.host.value) }
        // M10: "Unpair & clear the token" bumps the runtime's tick. The token
        // and address are gone, so bring the pairing screen back rather than
        // leaving the owner on a Home screen pointing at nothing.
        val unpairedTick by JarvisRuntime.unpairedTick.collectAsState()
        LaunchedEffect(unpairedTick) {
            if (unpairedTick > 0) {
                paired = false
                repairing = false
                pairingHost = ""
                nav.resetTo(Screen.HOME)
            }
        }
        // Set once the pairing screen has been brought back for the current
        // token refusal, so "Keep current desktop" is not overruled a moment
        // later by the same refusal. Cleared when the refusal clears.
        var tokenRefusalHandled by rememberSaveable { mutableStateOf(false) }
        // Deliberately NOT saveable, unlike `paired` above - see
        // [pairingBusy] for why it lives outside the composition instead.
        var busy by pairingBusy
        // The file the owner asked to send to the PC; null when the box is shut.
        var sendToPc by rememberSaveable { mutableStateOf<String?>(null) }
        sendToPc?.let { asked ->
            com.jarvis.client.ui.screens.SendToPcDialog(asked) { sendToPc = null }
        }
        var draft by rememberSaveable { mutableStateOf(JarvisRuntime.settings.savedDraft) }
        // Whether the draft counts as pasted into: one edit put more than 40
        // characters in, since the box was last empty (Provenance.pastedAfter).
        // Sent as the question's `provenance` - chat history, JARVIS-API.md
        // section 18. Saveable alongside the draft it describes.
        var draftPasted by rememberSaveable { mutableStateOf(false) }
        // Whether the prompt coach wrote or added to the words in the box.
        var draftCoached by rememberSaveable { mutableStateOf(false) }
        LaunchedEffect(draft, draftPasted) {
            JarvisRuntime.settings.savedDraft = if (draftPasted) "" else draft
        }
        // Text shared from another app, held apart from the draft as the
        // "Shared text" chip above the box, and sent as its OWN message,
        // tagged "shared", right before the owner's typed one (section 18).
        // It used to be appended into the draft, where it became - to the
        // PC - the owner's own words.
        var sharedHeld by rememberSaveable { mutableStateOf<String?>(null) }

        // A share from another app's share sheet arrives as an Intent extra,
        // not through the runtime, so it is picked up here rather than sent
        // on its own — the owner still decides when and whether to send it.
        // Joined to any share already held, so a share never eats another,
        // and never touches what is being typed.
        LaunchedEffect(sharedText.value) {
            val text = sharedText.value ?: return@LaunchedEffect
            sharedHeld = Provenance.joinShared(sharedHeld, text)
            sharedText.value = null
            nav.resetTo(Screen.HOME)
        }

        // "Ask Atlas about this" on the change log: the question goes in the
        // box, after anything already typed there. The owner taps Send.
        val asked by JarvisRuntime.askInChat.collectAsState()
        LaunchedEffect(asked) {
            val words = asked ?: return@LaunchedEffect
            draft = listOf(draft.trim(), words).filter { it.isNotEmpty() }.joinToString(" ")
            JarvisRuntime.askInChat.value = null
            nav.resetTo(Screen.HOME)
        }

        // "Ask Atlas about this" on a reply pasted onto a shared copy: it
        // arrives as an attached file. The owner types the question.
        val replyFile by JarvisRuntime.shareAttach.collectAsState()
        LaunchedEffect(replyFile) {
            val file = replyFile ?: return@LaunchedEffect
            attachedFile.value = file
            JarvisRuntime.shareAttach.value = null
            nav.resetTo(Screen.HOME)
        }

        // "Rewrite with Atlas": the same Shared text chip, plus a suggested
        // question in the box when the box is empty. The owner still taps Send.
        LaunchedEffect(processText.value) {
            val text = processText.value ?: return@LaunchedEffect
            sharedHeld = Provenance.joinShared(sharedHeld, text)
            draft = com.jarvis.client.net.RewriteText.draftFor(draft)
            processText.value = null
            nav.resetTo(Screen.HOME)
        }

        // A photo shared from another app: attached under the Photo button's
        // own rule, asked fresh - only while the PC says Pictures works - or
        // refused in words, never dropped silently. Nothing is sent here; the
        // owner still types the question and taps Send, which checks again.
        LaunchedEffect(sharedPicture.value) {
            val uri = sharedPicture.value ?: return@LaunchedEffect
            sharedPicture.value = null
            nav.resetTo(Screen.HOME)
            // Its own coroutine: clearing sharedPicture above restarts this
            // effect, which would cancel the question to the PC half way.
            lifecycleScope.launch {
                JarvisRuntime.refreshSecondCard()
                val refusal = ChatPicture.sharedRefusal(JarvisRuntime.secondCard.value)
                if (refusal != null) JarvisRuntime.setNotice(refusal) else attachPicture(uri)
            }
        }

        // A document or recording shared from another app: held under the
        // chat box like a picked one, or refused in words. Nothing is sent.
        LaunchedEffect(sharedFile.value) {
            val uri = sharedFile.value ?: return@LaunchedEffect
            sharedFile.value = null
            nav.resetTo(Screen.HOME)
            attachSharedFile(uri)
        }

        var memoryDecideBusyId by remember { mutableStateOf<Long?>(null) }
        // The daily overnight-tidy card, cached the first time it is seen.
        // See BrainScreen.kt's own doc comment on `sleepOffer`: the server
        // marks the day's offer as made the moment a read asking for it
        // (sleep_offer=1) arrives, so a second read - which refreshBrain() triggers
        // after every OTHER memory write - would otherwise make the card
        // vanish before the owner had a chance to read it. `dismissed` is a
        // separate flag from clearing the cache, so a later recomposition
        // reading the same still-cached server data cannot re-adopt an offer
        // just turned down.
        //
        // `sleepOfferDismissedOn` is still rememberSaveable, like `paired`
        // above, so a rotation can't resurrect a card the owner deliberately
        // turned down - but it is now set ONLY on a durable answer: a local
        // dismiss, or a write that actually came back. A write still in flight
        // is held in `sleepOfferAnswering`, which is plain `remember` on
        // purpose, because the rollback that clears it runs in `scope.launch`
        // and dies with the composition. Rotating mid-write used to save
        // `dismissed = true` while cancelling both the request and its
        // rollback: the setting was never written and the card was gone until
        // tomorrow. The suppressing flag and the work it belongs to now share
        // a lifetime, so a rotation re-offers the card instead of eating it.
        // `cachedSleepOffer` used to be plain `remember`, on the grounds that a
        // raw JsonObject isn't Bundle-saveable. That was the whole of finding 5
        // in the first Android audit: the suppression flag is saveable and the
        // payload was not, so after a process death the payload was gone, the
        // restart's read returned no offer (the PC marks the day as made when it
        // SERVES one), and the card could not appear again that day. A Saver
        // carries the offer's own JSON text across that boundary and gives it
        // back as the same object, so the payload now has the lifetime its
        // suppression flag already had.
        val sleepOfferSaver = remember {
            Saver<JsonObject?, String>(
                save = { it?.toString().orEmpty() },
                restore = { text ->
                    text.takeIf { it.isNotBlank() }?.let {
                        runCatching { JarvisJson.parseToJsonElement(it).jsonObject }.getOrNull()
                    }
                },
            )
        }
        var cachedSleepOffer by rememberSaveable(stateSaver = sleepOfferSaver) {
            mutableStateOf<JsonObject?>(null)
        }
        // A date string, not a bare Boolean - "not now" means not now, not
        // forever. See [todayLocal]'s own doc comment for the bug a plain
        // Boolean had: rememberSaveable outlives the exact process death
        // this offer exists to survive, so a dismissal from two nights ago
        // read back as "still dismissed" on a night the server had raised a
        // brand new offer.
        var sleepOfferDismissedOn by rememberSaveable { mutableStateOf<String?>(null) }
        val sleepOfferDismissedToday = sleepOfferDismissedOn == todayLocal()
        /** A write is in flight - suppress re-adoption, but never across a rotation. */
        var sleepOfferAnswering by remember { mutableStateOf(false) }
        var sleepOfferBusy by remember { mutableStateOf(false) }

        val tick = permissionTick.intValue
        // The one-time "Background restart" offer (walk-through C9): while it
        // waits and Android has not already allowed it. `tick` moves on every
        // return to the app, so coming back from Android's own dialog with it
        // allowed takes the line away.
        val keepAlivePending by JarvisRuntime.settings.keepAliveOfferPending.collectAsState()
        val keepAliveOfferShown = remember(tick, keepAlivePending) {
            keepAlivePending && !PlatformReadiness.batteryExempt(this@MainActivity)
        }
        val chrome by appearance.chrome.collectAsState()
        val followSystem by appearance.followSystem.collectAsState()
        val faceId by appearance.faceId.collectAsState()
        val bindings by appearance.bindings.collectAsState()
        val faceSize by appearance.faceSize.collectAsState()
        // The palette the faces paint with (OKLCH redo or classic): this phone only.
        val paletteScheme by appearance.paletteScheme.collectAsState()
        // The Galaxy's look (2026-10-28): shared with the desktop, unlike
        // faceSize above - it is the same key in the same appearance document.
        val galaxy by appearance.galaxy.collectAsState()
        // Everything else about how this phone looks, as one record - see
        // AppearanceStore.look. Read below by the theme, Home and Appearance.
        val look by appearance.look.collectAsState()
        // The dark theme Follow the system returns to at dusk (custom-8).
        val preferredDark by appearance.preferredDark.collectAsState()
        // The face editor's quality, frame rate, speed, Auto adjust and
        // Battery saver. Phone-only - see AppearanceStore.faceTuning.
        val faceTuning by appearance.faceTuning.collectAsState()
        // The SCREEN's refresh rate the owner picked, or null for "follow the
        // phone" (data/ScreenRate.kt, ScreenRatePlate.kt). A different setting
        // from faceTuning above - that one is how often the animal is DRAWN,
        // this one is what the PANEL is asked to run at - and ScreenRate.kt's
        // own doc says why the two must never be merged. Phone-only.
        val screenRate by appearance.screenRate.collectAsState()
        val screenRates by DisplayRate.modes.collectAsState()
        val screenPanelHz by DisplayRate.panelHz.collectAsState()
        val screenRateNote by DisplayRate.pickNote.collectAsState()
        val screenRateChecked by DisplayRate.pickChecked.collectAsState()
        // "Keep the animal still", shared with the desktop since 2026-09-28
        // (kept on the PC): the PC's value once heard, else - or until this
        // phone's old "on" has reached the PC - this phone's own old switch.
        val animalShared by appearance.animal.collectAsState()
        val animalMigrated by appearance.animalMigrated.collectAsState()
        val stillAnimal = com.jarvis.client.net.AnimalOptions.effectiveStill(
            animalShared, look.stillAnimal, animalMigrated,
        )

        // Android's own Battery Saver, and how hot the phone is, for the face
        // editor's Battery saver (which turns itself on while Android's is on)
        // and Auto adjust (which lowers its ceiling when the phone is hot).
        // Listened for, so the face changes the moment either does.
        var phoneSaver by remember { mutableStateOf(false) }
        var phoneHeat by remember { mutableIntStateOf(0) }
        DisposableEffect(Unit) {
            FaceQuality.battery = { PowerWatch.battery(applicationContext) }
            val stop = PowerWatch.watch(this@MainActivity) { saver, heat ->
                phoneSaver = saver
                phoneHeat = heat
            }
            onDispose { stop() }
        }
        // A read-aloud CARRIES ON when this screen leaves the owner's sight
        // (2026-11-15, his own words: "when i move out of the jarvis android app
        // ... it should continue the read outloud ... right now it stops it",
        // and his answer that a locked phone keeps going too). This replaces the
        // ruling of 2026-10-27, which stopped a read immediately, privacy first:
        // ReadAloudService keeps the process awake for the rest of the read, and
        // Stop talking - in the shade, in the app, or said aloud - ends it.
        // Nothing here STARTS a read, so the start-time refusals (a locked
        // phone, App lock, a stale link) are exactly as they were.
        DisposableEffect(Unit) {
            val activity = this@MainActivity
            val observer = androidx.lifecycle.LifecycleEventObserver { _, event ->
                when (event) {
                    androidx.lifecycle.Lifecycle.Event.ON_STOP -> {
                        // The read is NOT stopped here any more: ON_STOP fires
                        // for HOME, another app, PiP and the keyguard, and the
                        // owner asked for the voice to carry on through all of
                        // them. ReadAloudService holds the process awake; Stop
                        // talking is how it ends.
                        // The one-off "Read it aloud anyway" action (the owner's
                        // decision of 2026-11-06) is drawn only while the phone
                        // was unlocked at the last live check. Whatever stopped
                        // this screen - the keyguard, HOME, another app - that
                        // is not a moment to offer it; ON_START asks again.
                        JarvisRuntime.refreshReadAloudUnlocked()
                    }
                    androidx.lifecycle.Lifecycle.Event.ON_START ->
                        JarvisRuntime.refreshReadAloudUnlocked()
                    else -> Unit
                }
            }
            activity.lifecycle.addObserver(observer)
            onDispose { activity.lifecycle.removeObserver(observer) }        }
        // Everything FaceView draws with comes through here: the one live
        // budget, FaceQuality, re-resolved whenever a setting or the phone's
        // state changes. Nothing here reaches the desktop. A SideEffect, not a
        // LaunchedEffect, so it lands before the next frame is drawn rather
        // than a frame or two after it - and it is a cheap comparison when
        // nothing changed.
        SideEffect { FaceQuality.configure(faceTuning, phoneSaver, phoneHeat) }
        // Ask again when Battery Saver or heat changes: 60 while saving, and
        // back to the pick afterwards.
        LaunchedEffect(phoneSaver, phoneHeat) {
            DisplayRate.applyChosen(this@MainActivity, window.peekDecorView())
        }

        // The lock and fingerprint settings, and the lock clock. `lockTick`
        // is read here so that every change to the clock recomposes.
        val security by JarvisRuntime.settings.security.collectAsState()
        // True only while the pairing screen shows the typed token in plain
        // letters. Plain `remember`: never saved, starts hidden.
        var pairingKeyShown by remember { mutableStateOf(false) }
        val lockVersion = lockTick.intValue
        val locked = remember(lockVersion, security) { lockSession.locked(security) }
        val privateHidden = remember(lockVersion, security) { lockSession.privateHidden(security) }
        // The runtime reads no chat history for "Move it here" while the lists are
        // hidden (the second chat audit, phone C12): the desktop refuses in Rust.
        SideEffect { JarvisRuntime.privateListsHidden = privateHidden }
        // While App lock or "Hide memory lists and chat history" is on, Atlas
        // cannot be screenshotted, screen-recorded or cast, and its
        // recent-apps picture is blank rather than a snapshot of what the
        // lock hides (SecurityRules.blockScreenCapture; apps security audit
        // L5). Compose dialogs and popups inherit FLAG_SECURE from this
        // window (their securePolicy defaults to Inherit). Both are undone
        // the moment both settings are off.
        // And while the pairing token is shown in plain letters on the
        // pairing screen ("Show token"): set by PairingScreen, and back to
        // false the moment it is hidden or the screen goes.
        // And while "Solve it here" shows a picture of the PC's browser
        // window (it is never saved, so it must not be screenshotted either).
        val handoffShown = nav.current == Screen.HANDOFF
        // The exit fade: `AnimatedContent` keeps DRAWING the outgoing screen for
        // this long after `nav.current` has already changed (ui/Nav.kt), so the
        // capture flag must outlast it - see below (the 2026-10-24 round-2
        // audit, L2).
        val exitFadeMs = com.jarvis.client.platform.AnimationClock.stretched(
            LocalMotion.current.enterMs.toLong(),
        )
        // And while an approval card shows the picture of a web form Atlas
        // filled in (FormReview; the card raises this before it asks for it).
        val formPictureShown = com.jarvis.client.net.FormReview.shown.collectAsState().value > 0
        // And while a backup's ONE-TIME RECOVERY CODE is drawn on the screen
        // (BackupPlate's RecoveryCodeDialog raises this; privacy audit P-3,
        // 2026-10-27). The code is shown once, Atlas keeps no copy, and it is
        // the whole key to a backup - so a screenshot, a cast or the
        // recent-apps picture must not be able to take it.
        val backupCodeShown = com.jarvis.client.net.Backup.codeShown.collectAsState().value > 0
        LaunchedEffect(
            security.appLock, security.privateLists, security.allowCapture, pairingKeyShown, handoffShown,
            formPictureShown, backupCodeShown,
        ) {
            val secure = SecurityRules.blockScreenCapture(
                security,
                keyShown = pairingKeyShown,
                handoffShown = handoffShown,
                formPictureShown = formPictureShown,
                codeShown = backupCodeShown,
            )
            if (secure) {
                // Set at once: nothing private waits for a fade to be protected.
                setRecentsScreenshotEnabled(false)
                window.addFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE)
            } else {
                // CLEARED LATE, and that is the fix. Leaving "Solve it here"
                // flips `nav.current` the moment Back is pressed, but the old
                // screen (holding a frame of the PC's browser) is still drawn
                // through the exit fade. Clearing with it left that frame
                // capturable for ~200 ms; a new secure value cancels this
                // effect, so waiting here cannot leave the window unprotected.
                delay(exitFadeMs.toLong() + 20L)
                setRecentsScreenshotEnabled(true)
                window.clearFlags(android.view.WindowManager.LayoutParams.FLAG_SECURE)
            }
        }

        // "Floating Atlas" (data/FloatingAvatar.kt, JARVIS-API §56): the
        // Overlay path is a foreground service, kept in step with the
        // setting and the permission itself here, at the top of App() -
        // like `security` above, rather than nested under Screen.SETTINGS -
        // because the whole point of an overlay is that it outlives whatever
        // screen is on top. `tick` is `permissionTick` (read further up):
        // "draw over other apps" can be revoked in Android's own Settings at
        // any time, and this is what notices that on return.
        val floatingAvatar by JarvisRuntime.settings.floatingAvatar.collectAsState()
        // Settings -> Quick Settings tiles (data/QuickTiles.kt): this phone only.
        val quickTiles by JarvisRuntime.settings.quickTiles.collectAsState()
        // "A new conversation starts after ..." (the audit of 2026-10-08):
        // Settings, this phone only - one of ChatHistory.IDLE_NEW_CHOICES' five
        // ids, 30 minutes (the default) unless the owner chose another.
        val idleNewChoice by JarvisRuntime.settings.idleNewChoice.collectAsState()
        // "Hang out on my screen" (data/HangOut.kt) uses the same window; the
        // service itself decides what is in it and when it steps aside.
        val hangClosed by JarvisRuntime.settings.hangClosed.collectAsState()
        val hanging = remember(animalShared) {
            com.jarvis.client.face.FaceExtras.of(animalShared?.extras)?.on("hang") == true
        }
        LaunchedEffect(floatingAvatar, hanging, hangClosed, tick) {
            // The figure or the small window on the way out, never both.
            applyPipParams(pipLayoutNow())
            if ((floatingAvatar == FloatingAvatarMode.OVERLAY || (hanging && !hangClosed)) &&
                Settings.canDrawOverlays(this@MainActivity)
            ) {
                AvatarOverlayService.start(this@MainActivity)
            } else {
                AvatarOverlayService.stop(this@MainActivity)
            }
        }

        // "A newer version is available": asked when the app opens (at most
        // every six hours) and once a day while it stays open. Never while
        // "Check for new versions" is off. See UpdateCheck.
        val updateState by JarvisRuntime.updates.state.collectAsState()
        // The Download button's own state (2026-10-11).
        val updateDownload by JarvisRuntime.updates.download.collectAsState()
        val updateChecking by JarvisRuntime.updates.checking.collectAsState()
        val updateScope = rememberCoroutineScope()
        val updateChecks by JarvisRuntime.settings.updateChecks.collectAsState()
        LaunchedEffect(updateChecks) {
            if (!updateChecks) return@LaunchedEffect
            JarvisRuntime.updates.checkIfDue(onStart = true)
            while (true) {
                delay(UPDATE_RECHECK_MS)
                JarvisRuntime.updates.checkIfDue(onStart = false)
            }
        }

        val link by JarvisRuntime.link.collectAsState()
        val linkDetail by JarvisRuntime.linkDetail.collectAsState()
        // "Tailscale (or Meshnet) is off on this phone", under a link that is
        // down, when Android says no VPN is up and the saved address needs
        // one (LinkWords.vpnOffLine). A hint only; it decides nothing.
        val vpnUp by JarvisRuntime.vpnUp.collectAsState()
        val savedHost by JarvisRuntime.settings.host.collectAsState()
        // The phone's own pinned chat messages (the owner's request of
        // 2026-10-27: "a pin message button that pins the message and remembers
        // it and can be found easily in a new menu"). A private
        // SharedPreferences file, read once per host and written through on
        // every change - no route, nothing sent to the PC. Re-read when the
        // paired PC changes, because the store refuses another PC's list.
        val pinStore = remember { com.jarvis.client.data.PinnedChatStore(this@MainActivity) }
        // A MutableState held in a `val`, not a `by remember(key)`: the actions
        // below are built once inside `remember { HomeActions(...) }`, so a
        // lambda can only ever capture the state OBJECT. A keyed delegate would
        // hand a fresh object to the screen while the old one kept taking the
        // writes, and a pin would land nowhere.
        val pinnedMessages = remember {
            mutableStateOf(pinStore.load(JarvisRuntime.settings.host.value))
        }
        // Re-read when the paired PC changes: the store refuses another PC's list.
        LaunchedEffect(savedHost) { pinnedMessages.value = pinStore.load(savedHost) }
        // Pinned messages kept ON THE PC (docs/JARVIS-API.md section 18.8; the
        // owner's ask of 2026-12-15: one list of pins from every chat, the same
        // on the desktop). The phone's own list above stays for what the PC
        // cannot keep - a cloud answer, or a PC without the route - and its
        // pins are moved to the PC once, when the PC can take them. Held in a
        // `val` MutableState for the same reason as `pinnedMessages`.
        val pcPins = remember { mutableStateOf<com.jarvis.client.net.MessagePins.Listing?>(null) }
        val pinsMoved = remember { mutableStateOf(false) }
        suspend fun readPcPins() {
            val got = JarvisRuntime.messagePins() ?: return
            pcPins.value = got
            if (!got.available || got.hidden || pinsMoved.value) return
            // Move the phone's own pins (each from a chat the PC keeps) to the
            // PC, by their words. One that the PC does not keep stays here.
            pinsMoved.value = true
            var rest = pinnedMessages.value
            var moved = 0
            for (p in pinnedMessages.value.filter { it.chatId.isNotEmpty() }) {
                val r = JarvisRuntime.pinMessage(p.chatId, true, text = p.text)
                when {
                    r.ok -> {
                        rest = com.jarvis.client.data.ChatPins.unpin(rest, p.key)
                        moved++
                    }
                    r.code == "not_kept" || r.code == "not_found" || r.code == "bad_request" -> Unit
                    // A full list, an older PC, a link that dropped: stop, and
                    // try again on a later read (the pins are all still here).
                    else -> {
                        if (r.code != "full") pinsMoved.value = false
                        break
                    }
                }
            }
            if (moved > 0) {
                pinnedMessages.value = rest
                pinStore.save(rest, savedHost)
                JarvisRuntime.messagePins()?.let { pcPins.value = it }
            }
        }
        // The phone-only pin (2026-10-27), for what the PC cannot keep: written
        // to the private preference file, and said in the app's own notice. The
        // cap refuses rather than dropping an older pin.
        fun pinHere(chatId: String, chatLabel: String, text: String) {
            val next = com.jarvis.client.data.ChatPins.pin(
                pinnedMessages.value,
                chatId,
                chatLabel,
                text,
                System.currentTimeMillis(),
            )
            if (next !== pinnedMessages.value) {
                pinnedMessages.value = next
                pinStore.save(next, savedHost)
                JarvisRuntime.setNotice(com.jarvis.client.data.ChatPins.PIN_DONE_PHONE)
            } else if (com.jarvis.client.data.ChatPins.full(pinnedMessages.value)) {
                JarvisRuntime.setNotice(com.jarvis.client.data.ChatPins.full())
            }
        }
        fun unpinHere(key: String) {
            val next = com.jarvis.client.data.ChatPins.unpin(pinnedMessages.value, key)
            if (next !== pinnedMessages.value) {
                pinnedMessages.value = next
                pinStore.save(next, savedHost)
                JarvisRuntime.setNotice(com.jarvis.client.data.ChatPins.UNPIN_DONE)
            }
        }
        // Read on pairing, when the link comes up, and whenever Home, History
        // or the Pinned list is shown, so a pin made on the desktop shows here.
        LaunchedEffect(savedHost) {
            pcPins.value = null
            pinsMoved.value = false
        }
        LaunchedEffect(savedHost, link, nav.current) {
            val here = nav.current
            if (link == LinkState.CONNECTED &&
                (here == Screen.HOME || here == Screen.HISTORY || here == Screen.PINS)
            ) {
                readPcPins()
            }
        }
        // "Open chat" on a PC pin: the turn History should scroll to.
        var historyOpenTurn by rememberSaveable { mutableStateOf<Int?>(null) }
        // "Open chat" on a pinned message: the one conversation History should
        // open when it next appears. Consumed by HistoryScreen and cleared, so
        // a later visit lands on the list as always.
        var historyOpenChat by rememberSaveable { mutableStateOf<String?>(null) }
        val vpnLine = LinkWords.vpnOffLine(savedHost, link, vpnUp)
        val stale by JarvisRuntime.stale.collectAsState()
        val activity by JarvisRuntime.activity.collectAsState()
        val faceState by JarvisRuntime.face.collectAsState()
        // Picture-in-picture (2026-10-30, docs/PIP-DESIGN.md): the mode the
        // owner chose, what the window shows of the chat, and whether a Live
        // session is running (a running one takes the window over, §2.4).
        val pipMode by JarvisRuntime.settings.pipMode.collectAsState()
        val pipAnswer by JarvisRuntime.chat.reply.collectAsState()
        val pipThread by JarvisRuntime.chat.thread.collectAsState()
        val pipLiveStatus by JarvisRuntime.liveStatus.collectAsState()
        val faceOffline by JarvisRuntime.faceOffline.collectAsState()
        val faceFocusQuiet by JarvisRuntime.faceFocusQuiet.collectAsState()
        val faceSerious by JarvisRuntime.faceSerious.collectAsState()
        val power by JarvisRuntime.power.collectAsState()
        val lockdown by JarvisRuntime.lockdown.collectAsState()
        val modesView by JarvisRuntime.modes.collectAsState()
        // A mode with the Simple screen: Simple Home while it is on (net/Modes.kt).
        val modeActivation = modesView?.active?.let { "${it.name}@${it.at}" }.orEmpty()
        LaunchedEffect(modeActivation, modesView?.active?.layout, modesView == null) {
            val view = modesView ?: return@LaunchedEffect
            appearance.stepModeHome(modeActivation, view.active?.layout.orEmpty())
        }
        val trusted by JarvisRuntime.trusted.collectAsState()

        // "Photo to reminder": the PC's proposal for the attached picture.
        // Nothing is set up until one of its buttons is tapped; the add is
        // held on a stale link here and in the runtime. Never over App
        // lock's lock screen: nothing behind it is shown.
        photoScan.value?.takeIf { !locked }?.let { scan ->
            PhotoReminderDialog(
                scan = scan,
                canAct = link == LinkState.CONNECTED && !stale,
                onAdd = { what, date, time -> JarvisRuntime.addPhotoReminder(what, date, time) },
                onClose = { photoScan.value = null },
            )
        }
        val status by JarvisRuntime.status.collectAsState()
        val version by JarvisRuntime.version.collectAsState()
        // The lane the PC's chat uses, and the one action the standing model
        // line offers (the owner's decision of 2026-10-13). Collected here and
        // carried in HomeState, like every other value the screen draws.
        val modelLane by JarvisRuntime.modelLane.collectAsState()
        val laneStartingNow by JarvisRuntime.laneStarting.collectAsState()
        val laneFailureNow by JarvisRuntime.laneFailure.collectAsState()
        // And the switch beside that line (the owner's decision of 2026-10-14:
        // "Also restart the lane automatically when it dies"): the only place
        // the owner can say that a lane he stopped on purpose was stopped on
        // purpose, since a dead process cannot say so itself.
        val laneAutoBusyNow by JarvisRuntime.laneAutoBusy.collectAsState()
        val laneAutoFailureNow by JarvisRuntime.laneAutoFailure.collectAsState()
        // The fixed "Needs your OK" line's REAL height, in pixels - measured
        // from the drawn line below, never typed in (2026-10-28; Gemini's F4).
        // The line draws the PC's own card title, so it is two lines of text on
        // a narrow phone and three when several cards wait: a hand-picked
        // reserve would be too small exactly when it matters. Settings reads
        // it through [BottomReserve] and keeps that much room under its last
        // card, so "Unpair & clear the token" - the control the line used to
        // cover - can be scrolled clear of it. Zero until the line is first
        // drawn, which reserves nothing and changes no layout.
        var waitingLinePx by remember { mutableIntStateOf(0) }
        val pending by JarvisRuntime.pending.collectAsState()
        val answerStepRows by JarvisRuntime.answerSteps.collectAsState()
        val jobCardShown by JarvisRuntime.jobCard.collectAsState()
        // The floating "Atlas needs you" card (net/NeedsYouCard.kt): the cards
        // the owner closed with its X. Forgotten once they stop waiting, so a
        // card that arrives later always shows.
        var needsYouClosed by remember { mutableStateOf(emptySet<String>()) }
        LaunchedEffect(pending) {
            val live = pending.map { it.id }.toSet()
            if (!live.containsAll(needsYouClosed)) needsYouClosed = needsYouClosed.intersect(live)
        }
        // DEF-022 (fixed 2026-10-31): what a card's line under the buttons may
        // promise. For a RISKY card the signed-approval state decides between
        // the fingerprint prompt and the offer notice, so it is read here and
        // carried in HomeState. One read, only while Home is the screen AND a
        // card that can take the signed path is actually waiting (rare); it is
        // re-read when Home is entered or the queue changes, so turning signed
        // approvals on or off in Settings is never shown stale. Null - not
        // asked, the read failed, or not paired - is the prompt case, which is
        // what the PLAIN path really does.
        var signedApprovals by remember {
            mutableStateOf<com.jarvis.client.net.SignedApproval.State?>(null)
        }
        LaunchedEffect(nav.current, pending, security, link) {
            val riskyWaiting = nav.current == Screen.HOME && link == LinkState.CONNECTED &&
                pending.any {
                    !it.alwaysChecked && !it.needsChoice &&
                        com.jarvis.client.data.SecurityRules.riskyByToday(it)
                }
            signedApprovals =
                if (riskyWaiting) JarvisRuntime.signedApprovalRead()?.state else null
        }
        // Collected here, and carried in HomeState below, for two reasons.
        //
        // The plain one: the approve and deny buttons must grey out while a
        // decision is in flight, or a second tap sends the same decision twice
        // and asks for a fingerprint twice.
        //
        // The load-bearing one: `blockerFor` calls decisionBlocker(), which
        // reads `_deciding.value` / `_stale.value` / `_link.value` off the
        // MutableStateFlows directly. Reading `.value` on a flow inside
        // composition is NOT a snapshot read and subscribes to nothing, so on
        // its own that answer would never be recomputed. It works only because
        // `stale`, `link` and now `deciding` are collected here and live in
        // HomeState: a change in any of them rebuilds the state and re-runs
        // `blockerFor`. Do not delete these fields for looking unread - they
        // ARE the subscription.
        val deciding by JarvisRuntime.deciding.collectAsState()
        val attention by JarvisRuntime.attention.collectAsState()
        val notice by JarvisRuntime.notice.collectAsState()
        val versionNotice by JarvisRuntime.versionNotice.collectAsState()
        // Whether the last POST of the shared face/colours landed - null until
        // one is tried. The Appearance screen's own paragraph says whether the
        // desktop has them (finding A1), and a flow rather than `.value`
        // because the send finishes after the frame that drew the claim.
        val appearanceSent by JarvisRuntime.appearanceSent.collectAsState()
        // The failure behind the notice, in plain words, with its fix button
        // and scrubbed Details - only while the notice on screen IS it.
        val noticeProblem by JarvisRuntime.problem.collectAsState()
        val shownProblem = noticeProblem?.takeIf { notice != null && it.text == notice }
        val digest by JarvisRuntime.digest.collectAsState()
        val jobs by JarvisRuntime.jobs.collectAsState()
        val pastApprovals by JarvisRuntime.pastApprovals.collectAsState()
        // How each Inbox list's last read came back, so the screen can tell
        // "nothing waiting" apart from "could not read" (screens-3).
        val inboxRead by JarvisRuntime.inboxRead.collectAsState()
        val brain by JarvisRuntime.brain.collectAsState()
        val models by JarvisRuntime.models.collectAsState()
        // The phone's own last successful `GET /api/models` read, held on
        // disk so Brain -> Model has something to show, clearly marked as
        // old, when [models] above is null because the live read failed
        // (docs/OFFLINE-MODELS-DESIGN-2026-09-27.md).
        val modelsCache by JarvisRuntime.modelsCache.collectAsState()
        val activityDetail by JarvisRuntime.activityDetail.collectAsState()
        var modelBusy by remember { mutableStateOf(false) }
        // The second graphics card: what the PC last said, which switch has a
        // request out, and what that request came back with - held like the
        // wake word's busy/notice pair, for the same reason.
        val secondCard by JarvisRuntime.secondCard.collectAsState()
        val noteTargets by JarvisRuntime.noteTargetsKnown.collectAsState()
        var secondCardBusy by remember { mutableStateOf<String?>(null) }
        var secondCardNotice by remember { mutableStateOf<String?>(null) }
        // Held here rather than in JarvisRuntime: a one-shot read the Brain
        // screen asks for, thrown away the moment a different date is asked
        // for - not app state anything else reads.
        var memoryAsOfResult by remember { mutableStateOf<JsonObject?>(null) }
        var memoryAsOfBusy by remember { mutableStateOf(false) }
        val absent by JarvisRuntime.absent.collectAsState()
        val streaming by chat.streaming.collectAsState()
        val followUps by JarvisRuntime.followUps.state.collectAsState()
        val pcWait by JarvisRuntime.pcWait.state.collectAsState()
        val phoneOffer by JarvisRuntime.phoneOffer.collectAsState()
        val voicePhase by voice.phase.collectAsState()
        // What the "hey Atlas" listener is doing, for the picture-in-picture
        // window's one word (2026-11-02): a wake-word turn has no CAPTURING
        // phase - the service records the sentence before the desktop is asked -
        // so the window cannot tell "he is talking to me" from the phase alone.
        // Collected here, read only by `PipWords.working` below and only while
        // the window is up; nothing starts or stops the listener from it.
        val wakeListenState by WakeWordService.state.collectAsState()
        val voiceStatus by voice.status.collectAsState()
        // The stricter voice check, from the same status read.
        val voiceStrict by voice.strict.collectAsState()
        val transcript by voice.transcript.collectAsState()
        val voiceNotice by voice.notice.collectAsState()
        val micPressNow by JarvisRuntime.settings.micPress.collectAsState()
        val queueRecording by voice.queueRecording.collectAsState()
        // Held as State and read only inside drawBehind — a microphone
        // delivers ~50 levels a second and this must not recompose anything.
        val micLevelState = voice.micLevel.collectAsState()
        val micLevel = remember { derivedStateOf { micLevelState.value ?: 0f } }
        // Kept nullable all the way to the face: null is "no voice is playing",
        // which is what makes the face fall back to its own envelope, and 0f is
        // "a voice is playing and is silent", which does not.
        val speechLevel = voice.speaker.level.collectAsState()
        // The voice at the moment being heard, for the face's frame loop -
        // a plain function it calls each frame, not state: nothing recomposes.
        val speechMouth = remember(voice) { voice.speaker::mouthNow }

        // Collected, not read. `chat.reply` is a StateFlow, and reading
        // `.value` in a composable is not a snapshot read — so nothing
        // subscribed and no chunk ever invalidated anything. The reply sat at
        // "…" for the whole generation and appeared all at once when the stream
        // closed, which is the exact opposite of what a chunked body is for.
        //
        // Held as State and read inside Reply's own scope, so the subscription
        // lands there: a token recomposes the reply and nothing else, which is
        // what the lambda was reaching for in the first place.
        val replyState = chat.reply.collectAsState()
        // The owner's last question, for Home's "You" line above the reply.
        // In memory only - ChatSession never writes it to disk.
        val lastQuestion by chat.question.collectAsState()
        // The answer's id (`turn_id`) and the owner's mark on it, for the
        // Right / Wrong buttons under the answer. Ids only, memory only.
        val answerTurnId by chat.turnId.collectAsState()
        // The spending table's id under that answer (an id only; the table is
        // fetched and held in memory by the screen that draws it).
        val answerTableId by chat.tableId.collectAsState()
        // The picture card's id under that answer (an id only).
        val answerVisualId by chat.visualId.collectAsState()
        // The changes that answer made, for its Undo button (receipt ids only;
        // whether each can still be undone is read by the screen).
        val answerUndoIds by chat.undoIds.collectAsState()
        // When the answer on screen finished (ms since the epoch, memory only).
        // The per-answer menu shows it as its first, read-only line - the
        // desktop HUD's own line in the same place (2026-11-01).
        val answerAt by chat.answerAt.collectAsState()
        // The conversation the next question carries (ChatHistory). Only its
        // size is shown; memory only, like the question itself.
        val conversation by chat.history.collectAsState()
        // What Home shows of the conversation (the whole thread, the chat
        // audit 2026-09-28), and its one quiet line. Memory only.
        val thread by chat.thread.collectAsState()
        val chatNote by chat.chatNote.collectAsState()
        // "How full is this chat" (2026-12-13, net/ChatFullness.kt): the PC's
        // switch, ON until the PC says exactly false. Read by the
        // LaunchedEffect beside the prompt coach's.
        var chatFullnessOn by remember { mutableStateOf(true) }
        var chatFullnessLimit by remember { mutableStateOf(com.jarvis.client.net.ChatFullness.DEFAULT_EXCHANGES) }
        // "Pick up where we left off" (2026-12-12): the last chat, offered in
        // one line while Home's chat is still empty. Read again whenever the
        // chat becomes empty, the link comes back or the touch is switched;
        // "Not now" remembers that one chat so it is not offered again.
        var pickUp by remember { mutableStateOf<com.jarvis.client.net.PickUp.Offer?>(null) }
        var pickUpSkipped by rememberSaveable { mutableStateOf<String?>(null) }
        val chatEmpty = lastQuestion == null && conversation.isEmpty()
        val pickUpMannerTick by JarvisRuntime.mannerTick.collectAsState()
        LaunchedEffect(chatEmpty, link, pickUpSkipped, pickUpMannerTick) {
            pickUp = if (chatEmpty && link == LinkState.CONNECTED) {
                runCatching { JarvisRuntime.pickUpOffer(pickUpSkipped) }.getOrNull()
            } else {
                null
            }
        }
        // The prompt coach's switch, as the PC last had it - the words of the
        // chat bar's "Coach this" button and of its two send buttons
        // ([com.jarvis.client.net.PromptCoach]). Null is "not read yet", which
        // draws nothing, the same as off. Read by the LaunchedEffect below.
        var promptCoach by remember { mutableStateOf<PromptCoach.View?>(null) }
        // Whether this conversation read outside text, and whether the chat is a
        // game (the PC made it temporary) - both from the chat, memory only.
        val readOutsideChat by chat.readOutside.collectAsState()
        val gameChat by chat.game.collectAsState()
        // The chat has gone quiet for 30 minutes: re-read every 30 seconds
        // while there is a conversation, so the line under the reply is true
        // without waiting for the next redraw (the second chat audit, phone C1).
        val idleQuiet by produceState(false, conversation.size) {
            while (true) {
                value = chat.idleNow()
                delay(30_000)
            }
        }
        // Did the question on screen get an answer? Read as a boolean so a
        // streamed word does not redraw the screen.
        val answeredNow by remember { derivedStateOf { replyState.value.isNotBlank() } }
        // What a turn is waiting on ("Waiting for your approval…"), and the
        // one line under a finished answer (cut short / from a cloud model).
        val chatWaiting by chat.waiting.collectAsState()
        val answerNote by chat.answerNote.collectAsState()
        // A temporary chat, and the facts the answer on screen used (ids
        // only) - docs/JARVIS-API.md sections 18.1 and 4, 2026-09-25.
        val temporaryChat by chat.temporary.collectAsState()
        // A project chat (net/ChatProject.kt): the marker above the box names it.
        val projectChat by chat.project.collectAsState()
        // A project Atlas OFFERS because the words named it (net/ProjectOffer.kt).
        val projectOffer by chat.projectOffer.collectAsState()
        // A reminder Atlas OFFERS for a typed promise (net/PromiseOffer.kt).
        val promiseOffer by JarvisRuntime.promiseOffer.collectAsState()
        // "Think about this one" (the owner's decision of 2026-10-11): the
        // owner asked Atlas to think about the NEXT question. Collected here
        // so the key beside the chat box lights while it is on, and goes out
        // by itself as that question goes - ChatSession.send clears it.
        val thinkOnce by chat.thinkOnce.collectAsState()
        val lastThought by chat.lastThought.collectAsState()
        val usedIds by chat.usedIds.collectAsState()
        // Topic controls (2026-09-30): how many facts the owner's topic settings kept out
        // of the answer on screen - a count only ([com.jarvis.client.net.Topics]).
        val topicsLeftOut by chat.topicsLeftOut.collectAsState()
        // The crisis help line (jarvis_wellbeing.py, 2026-09-27): whether
        // the answer on screen is shown as a calm, plain panel.
        val crisisAnswer by chat.crisis.collectAsState()
        // "A cloud model could give this one a second look."
        // (jarvis_router.choose()'s gate "offer", docs/JARVIS-API.md,
        // "`offer` in `X-Jarvis-Route`") - the lane named on the answer on
        // screen's route, or null.
        val cloudOffer by chat.cloudOffer.collectAsState()
        val cloudCard by chat.cloudCard.collectAsState()
        val answerChoices by chat.choices.collectAsState()
        val answerButtons by chat.answerButtons.collectAsState()
        val answerEmoji by chat.emoji.collectAsState()
        val answerUsage by chat.answerUsage.collectAsState()
        // "Inbox tidy by voice" (2026-09-28; docs/JARVIS-API.md section 95):
        // the newest tidy still open to Undo, as the PC last said - its
        // minutes run down on the runtime's clock, and an Undo whose ten
        // minutes are up is gone even while the link is down.
        val inboxTidyHeld by JarvisRuntime.inboxTidy.collectAsState()
        val inboxTidyClock by JarvisRuntime.inboxTidyClock.collectAsState()
        val inboxTidyBusy by JarvisRuntime.inboxTidyBusy.collectAsState()
        // The chip for a look at this phone's screen, held for the next
        // question ("Looked at: Chrome screen · words only"), or null. Only
        // the app's name and how it was read - never the words themselves.
        val lookLine by com.jarvis.client.net.ScreenLook.line.collectAsState()
        // The same look sorted, for "Show what Atlas sees" under that chip.
        val lookSeen by com.jarvis.client.net.ScreenLook.seen.collectAsState()
        // The PC's "Watch with me", said on this phone too. "Watching ended"
        // is not shown here (endedAgo is past its display time): it is a
        // notice for the screen being watched, and the sign just goes away.
        // ...and this phone's own Watch session: its sign counts its minutes
        // down, so it is re-read every 20 seconds while it is on.
        val phoneWatch by com.jarvis.client.net.ScreenWatch.state.collectAsState()
        val phoneWatchTick by produceState(0L, phoneWatch.on) {
            if (!phoneWatch.on) return@produceState
            while (true) {
                value = System.nanoTime()
                delay(20_000)
            }
        }
        val phoneWatchSign = remember(phoneWatch, phoneWatchTick) {
            com.jarvis.client.net.ScreenWatch.sign(s = phoneWatch)
        }
        val watchAlong by JarvisRuntime.watchAlong.collectAsState()
        val screenWatch by JarvisRuntime.screenWatch.collectAsState()
        val watchSign = remember(screenWatch, link) {
            com.jarvis.client.net.ScreenRules.sign(
                screenWatch,
                stale = link != LinkState.CONNECTED,
                endedAgo = com.jarvis.client.net.ScreenRules.ENDED_SHOW_S,
            ).takeIf { it.show }
        }
        // "Open <a settings section>" by voice or chat
        // (jarvis_settings_registry.py, docs/JARVIS-API.md section 58.1):
        // jump to Settings, at the section the answer named. Pure
        // navigation - SettingsScreen's own `initialSection` does the
        // scrolling; nothing here changes a setting.
        //
        // Bug audit 2026-09-27, finding #4: a `LaunchedEffect` reruns every
        // time it first enters a fresh composition, not only when its key
        // changes - and nothing used to clear `chat.openSettings` once it
        // had been acted on, so a rotation (or any other activity rebuild)
        // saw the same target again and jumped back into Settings on its
        // own. Treated as a one-time request instead: the target is copied
        // into `pendingSection` (kept across a rebuild by
        // `rememberSaveable`, just long enough for `SettingsScreen` to
        // scroll once) and immediately consumed on the `ChatSession` side,
        // so a fresh composition with the same underlying answer sees null
        // and does nothing.
        //
        // Phone walk-through, 2026-09-27: not every section lives on the
        // phone's Settings screen. "Open help", "connection", "morning
        // briefing", "about" or "Atlas's voices" all used to land at the top
        // of Settings, which has none of them. OpenPlace now decides, per
        // section id, the phone's own screen and the item on it - or, for a
        // place only the PC app has (keyboard shortcuts, accounts, ...), a
        // plain notice saying so instead of a screen without it.
        //
        // `pendingSectionScreen` names the ONE screen the section is for, and
        // only that screen is handed it: during the fade between screens the
        // old and the new one are both composed, and a screen that was not
        // the target would otherwise "consume" the section first.
        val openSettingsTarget by chat.openSettings.collectAsState()
        var pendingSection by rememberSaveable { mutableStateOf<String?>(null) }
        var pendingSectionScreen by rememberSaveable { mutableStateOf<String?>(null) }
        fun sectionFor(screen: Screen): String? =
            if (pendingSectionScreen == screen.name) pendingSection else null
        val sectionConsumed: () -> Unit = {
            pendingSection = null
            pendingSectionScreen = null
        }
        LaunchedEffect(openSettingsTarget) {
            val target = openSettingsTarget ?: return@LaunchedEffect
            // "Show me Nana's story as a book": the Story desk opens on that person's book.
            if (target.startsWith(com.jarvis.client.net.StoryDesk.BOOK_PLACE)) {
                JarvisRuntime.story.askedBook.value = target.removePrefix(com.jarvis.client.net.StoryDesk.BOOK_PLACE)
                nav.go(Screen.STORY)
                chat.consumeOpenSettings()
                return@LaunchedEffect
            }
            when (val where = OpenPlace.whereFor(target)) {
                is OpenPlace.Where.Go -> {
                    // A link to a menu the owner hid ("Show or hide menus") opens it for THIS visit
                    // only, before the screen is drawn; the screen ends the visit when it is left.
                    com.jarvis.client.ui.MenuPlaces.menuFor(where.screen.name, where.section)
                        ?.let { JarvisRuntime.menus.showForVisit(it) }
                    pendingSection = where.section
                    pendingSectionScreen = where.screen.name
                    nav.go(where.screen)
                }
                is OpenPlace.Where.OnPc -> JarvisRuntime.setNotice(where.notice)
            }
            chat.consumeOpenSettings()
        }
        // "Search my screenshots for ..." typed or said on this phone: the
        // screen takes the words from ScreenshotAsks itself.
        val screenshotsAsked by com.jarvis.client.screenshots.ScreenshotAsks.pending.collectAsState()
        LaunchedEffect(screenshotsAsked) {
            if (screenshotsAsked != null && nav.current != Screen.SCREENSHOTS) nav.go(Screen.SCREENSHOTS)
        }
        // "Hide the finance menu" by voice or chat (X-Jarvis-Route `menu_visibility`,
        // docs/JARVIS-API.md section 109.2): per device, so the PC changed nothing and this phone
        // applies it to its own list - once, then it is consumed, like face_tuning below. Hiding
        // only tidies: no card, nothing turned off. A menu this phone does not have, and a
        // never-hideable one, are ignored (MenuLogic); the answer already said what was done.
        val menuChangeTarget by chat.menuChange.collectAsState()
        LaunchedEffect(menuChangeTarget) {
            val change = menuChangeTarget ?: return@LaunchedEffect
            if (change.action == MenuLogic.ACTION_EDIT) {
                JarvisRuntime.menus.setEditing(true)
                nav.go(Screen.SETTINGS)
            } else {
                JarvisRuntime.menus.apply(change.action, change.target)
            }
            chat.consumeMenuChange()
        }
        // "Close that", "go back", "scroll down", "type ...", "press ..."
        // (X-Jarvis-Route `screen_control`): this app's own screens only, never
        // while the link is stale or something else is asking on top.
        val screenWish by chat.screenActions.collectAsState()
        LaunchedEffect(screenWish) {
            val actions = screenWish
            if (actions.isEmpty()) return@LaunchedEffect
            chat.consumeScreenActions()
            // Atlas was away when they came: too late to move the screen now.
            if (!ScreenAction.stillWanted(chat.screenActionsAtMs, System.nanoTime() / 1_000_000)) {
                return@LaunchedEffect
            }
            val said = actions.map { what ->
                when {
                    JarvisRuntime.stale.value || JarvisRuntime.link.value != LinkState.CONNECTED ->
                        "Not done: Atlas has lost the live link to the PC, so it is not touching the screen."
                    locked -> "Not done: Atlas is locked."
                    !window.decorView.hasWindowFocus() ->
                        "Not done: something else is asking on top of the screen."
                    what.action == "close" || what.action == "back" -> {
                        val named = when (what.name) {
                            "settings" -> Screen.SETTINGS
                            "brain" -> Screen.BRAIN
                            else -> null
                        }
                        when {
                            what.name.isNotEmpty() && nav.current != named -> "That is not open."
                            nav.canGoBack || onBackPressedDispatcher.hasEnabledCallbacks() -> {
                                onBackPressedDispatcher.onBackPressed()
                                if (what.action == "close") "Closed it." else "Went back."
                            }
                            else -> "You are already on the first screen."
                        }
                    }
                    else -> ScreenControl.perform(window.decorView, what)
                }
            }
            JarvisRuntime.setNotice(said.joinToString(" "))
        }
        // "Allow screenshots" / "block screenshots again" (X-Jarvis-Route
        // `screenshots`, ScreenshotRoute): applied to this phone's own Security
        // setting through changeSecurity, so allowing is a loosening and asks the
        // fingerprint or PIN first (never silent, never skipped); blocking is
        // instant. A notice says what happened either way. Consumed once.
        val screenshotWish by chat.screenshotChange.collectAsState()
        LaunchedEffect(screenshotWish) {
            val allow = screenshotWish ?: return@LaunchedEffect
            chat.consumeScreenshotChange()
            val now = currentSecurity()
            if (now.allowCapture == allow) {
                JarvisRuntime.setNotice(
                    if (allow) "Screenshots are already allowed." else "Screenshots are already blocked.",
                )
            } else {
                changeSecurity(now.copy(allowCapture = allow))
            }
        }
        // "Scroll and read without asking" going ON, from its switch or the
        // owner's words (FreeScrollGate): a loosening, so this phone's own
        // fingerprint or PIN check comes first, as for Security above.
        val freeScrollWish by JarvisRuntime.freeScrollAsked.collectAsState()
        LaunchedEffect(freeScrollWish) {
            val ask = freeScrollWish ?: return@LaunchedEffect
            if (!JarvisRuntime.takeFreeScrollAsk(ask)) return@LaunchedEffect
            ownerCheck(
                title = com.jarvis.client.data.ScreenAsk.FREE_CHECK_TITLE,
                subtitle = com.jarvis.client.data.ScreenAsk.FREE_CHECK_DETAIL,
                method = currentSecurity().method,
                whatStays = com.jarvis.client.data.ScreenAsk.FREE_CHECK_STAYS,
                onStop = { say -> say?.let { JarvisRuntime.setNotice(it) } },
            ) { JarvisRuntime.freeScrollConfirmed(this@MainActivity, ask) }
        }
        // "Turn off the app lock", "switch to the light theme", "turn on picture
        // in picture" by chat or Live (X-Jarvis-Route `app_setting`,
        // AppSettingRoute, 2026-12-12): this phone's own settings, applied the
        // same way its Settings screen applies them. Security goes through
        // changeSecurity, so a loosening (App lock off, Hide memory lists off,
        // swipe to decide on) asks the fingerprint or PIN first and nothing
        // changes if the owner cancels. A theme named here is a deliberate pick,
        // so it stops following the system, exactly like the theme picker. The
        // PC's answer already says what changed and how to undo it; a notice
        // appears only when nothing could change. Consumed once.
        val appSettingWish by chat.appSettingChange.collectAsState()
        LaunchedEffect(appSettingWish) {
            val change = appSettingWish ?: return@LaunchedEffect
            chat.consumeAppSettingChange()
            val on = change.value == "on"
            val settings = JarvisRuntime.settings
            val already = com.jarvis.client.net.AppSettingRoute.alreadyLine(change)
            when (change.key) {
                "heard_sound" ->
                    if (settings.heardSound.value == on) JarvisRuntime.setNotice(already)
                    else settings.setHeardSound(on)
                "tidy_speech" ->
                    if (settings.tidySpeech.value == on) JarvisRuntime.setNotice(already)
                    else settings.setTidySpeech(on)
                "keep_reading" ->
                    if (settings.keepReading.value == on) JarvisRuntime.setNotice(already)
                    else settings.setKeepReading(on)
                "follow_system" ->
                    if (appearance.followSystem.value == on) JarvisRuntime.setNotice(already)
                    else appearance.setFollowSystem(on)
                "theme" -> {
                    val route = com.jarvis.client.net.AppSettingRoute
                    val nowId = appearance.chrome.value.id
                    val following = appearance.followSystem.value
                    val undo = change.value == "previous"
                    val before = route.themeBefore
                    val refusal = if (undo) route.themeUndoRefusal(before, nowId, following) else null
                    val want = Themes.byId(if (undo) before?.themeId ?: nowId else change.value)
                    if (refusal != null) {
                        JarvisRuntime.setNotice(refusal)
                    } else if (!undo && nowId == want.id && !following) {
                        route.themeBefore = null
                        JarvisRuntime.setNotice(already)
                    } else if (nowId == want.id || appearance.setTheme(want)) {
                        appearance.setFollowSystem(undo && before?.follow == true)
                        route.themeBefore =
                            if (undo) null
                            else com.jarvis.client.net.AppSettingRoute.ThemeBefore(nowId, following, want.id)
                    } else {
                        JarvisRuntime.setNotice("One theme change at a time — give it a moment, then ask again.")
                    }
                }
                // The floating "Atlas needs you" card (2026-12-19): a choice
                // in the Look record, the same save the Appearance switch makes.
                // Dots on the tabs row and thumbs under answers (2026-12-19).
                "tabs_position" -> {
                    val nowLook = appearance.look.value
                    val bottom = change.value == "bottom"
                    if (nowLook.tabsAtBottom == bottom) JarvisRuntime.setNotice(already)
                    else appearance.setLook(nowLook.copy(tabsAtBottom = bottom))
                }
                "tab_dots" -> {
                    val nowLook = appearance.look.value
                    if (nowLook.tabDots == on) JarvisRuntime.setNotice(already)
                    else appearance.setLook(nowLook.copy(tabDots = on))
                }
                // Simple Home (2026-12-26, ui/screens/SimpleHome.kt).
                "simple_home" -> {
                    val nowLook = appearance.look.value
                    if (nowLook.simpleHome == on) JarvisRuntime.setNotice(already)
                    else appearance.setLook(nowLook.copy(simpleHome = on))
                }
                "answer_thumbs" -> {
                    val nowLook = appearance.look.value
                    if (nowLook.answerThumbs == on) JarvisRuntime.setNotice(already)
                    else appearance.setLook(nowLook.copy(answerThumbs = on))
                }
                "job_card" -> {
                    val nowLook = appearance.look.value
                    if (nowLook.jobCard == on) JarvisRuntime.setNotice(already)
                    else appearance.setLook(nowLook.copy(jobCard = on))
                }
                "visual_extras" -> {
                    val nowLook = appearance.look.value
                    val glassed = when {
                        !on -> nowLook.withGlass(com.jarvis.client.ui.theme.GlassChoice.OFF)
                        nowLook.glassChoice == com.jarvis.client.ui.theme.GlassChoice.OFF ->
                            nowLook.withGlass(com.jarvis.client.ui.theme.GlassChoice.FROSTED)
                        else -> nowLook
                    }
                    val wantLook = glassed.copy(
                        tabDots = on,
                        jobCard = on,
                    )
                    if (nowLook == wantLook) JarvisRuntime.setNotice(already)
                    else appearance.setLook(wantLook)
                }
                "task_board" -> {
                    val nowLook = appearance.look.value
                    if (nowLook.taskBoard == on) JarvisRuntime.setNotice(already)
                    else appearance.setLook(nowLook.copy(taskBoard = on))
                }
                "answer_steps" -> {
                    val nowLook = appearance.look.value
                    if (nowLook.answerSteps == on) JarvisRuntime.setNotice(already)
                    else appearance.setLook(nowLook.copy(answerSteps = on))
                }
                "answer_usage" -> {
                    val nowLook = appearance.look.value
                    if (nowLook.answerUsage == on) JarvisRuntime.setNotice(already)
                    else appearance.setLook(nowLook.copy(answerUsage = on))
                }
                "needs_you_card" -> {
                    val nowLook = appearance.look.value
                    if (nowLook.needsYouCard == on) JarvisRuntime.setNotice(already)
                    else appearance.setLook(nowLook.copy(needsYouCard = on))
                }
                // A Quick Settings tile's job (2026-12-24): the same save the
                // Quick Settings tiles screen makes. "none" empties the slot.
                "quick_tile_1", "quick_tile_2", "quick_tile_3" -> {
                    val slot = change.key.removePrefix("quick_tile_").toInt() - 1
                    val want = com.jarvis.client.data.TileAction.fromWire(change.value)
                    if (settings.quickTiles.value.getOrNull(slot) == want) JarvisRuntime.setNotice(already)
                    else settings.setQuickTile(slot, want)
                }
                // The one "Glass" choice and its "How see-through" slider.
                // "Aurora Glass" and "Liquid Glass" are still their own words
                // in chat: on picks that choice, off drops back to Frosted.
                "aurora_glass", "liquid_glass" -> {
                    val nowLook = appearance.look.value
                    val named = if (change.key == "liquid_glass") {
                        com.jarvis.client.ui.theme.GlassChoice.LIQUID
                    } else {
                        com.jarvis.client.ui.theme.GlassChoice.AURORA
                    }
                    val wantLook = when (change.value) {
                        "on" -> nowLook.withGlass(named)
                        "off" ->
                            if (nowLook.glassChoice == named) {
                                nowLook.withGlass(com.jarvis.client.ui.theme.GlassChoice.FROSTED)
                            } else {
                                nowLook
                            }
                        else -> nowLook.withGlass(named).withSeeThrough(
                            com.jarvis.client.ui.theme.LiquidGlass.step(
                                nowLook.liquidClear, change.value == "more",
                            ),
                        )
                    }
                    if (nowLook == wantLook) JarvisRuntime.setNotice(already)
                    else appearance.setLook(wantLook)
                }
                // A paint choice in the Look record, the same save the
                // Appearance buttons make.
                "glass" -> {
                    val nowLook = appearance.look.value
                    val off = com.jarvis.client.ui.theme.GlassChoice.OFF
                    // "On" keeps the glass already picked; a strength keeps it too.
                    val shown = if (nowLook.glassChoice == off) {
                        nowLook.withGlass(com.jarvis.client.ui.theme.GlassChoice.FROSTED)
                    } else {
                        nowLook
                    }
                    val picked = com.jarvis.client.ui.theme.GlassChoice.entries
                        .firstOrNull { it.id == change.value }
                    val wantLook = when {
                        picked != null -> nowLook.withGlass(picked)
                        change.value == "on" -> shown
                        change.value == "more" || change.value == "less" -> shown.withSeeThrough(
                            com.jarvis.client.ui.theme.LiquidGlass.step(
                                nowLook.liquidClear, change.value == "more",
                            ),
                        )
                        else -> shown.withSeeThrough(
                            com.jarvis.client.data.GlassLevel.byId(change.value).seeThrough,
                        )
                    }
                    if (nowLook == wantLook) JarvisRuntime.setNotice(already)
                    else appearance.setLook(wantLook)
                }
                // How switches move (2026-12-20): the same save the Appearance
                // buttons make.
                // The one Motion setting (2026-12-21).
                "motion" -> {
                    val nowLook = appearance.look.value
                    val want = nowLook.motionChoice.copy(
                        style = com.jarvis.client.ui.theme.MotionStyle.byId(change.value),
                    )
                    if (nowLook.motionChoice == want) JarvisRuntime.setNotice(already)
                    else appearance.setLook(nowLook.copy(motionChoice = want))
                }
                "animation_speed" -> {
                    val nowLook = appearance.look.value
                    val now = nowLook.motionChoice.speed
                    val speed = when (change.value) {
                        "faster" -> now.step(1)
                        "slower" -> now.step(-1)
                        else -> com.jarvis.client.ui.theme.AnimationSpeed.byId(change.value)
                    }
                    if (speed == now) JarvisRuntime.setNotice(already)
                    else appearance.setLook(nowLook.copy(motionChoice = nowLook.motionChoice.copy(speed = speed)))
                }
                "animation_theme_colours" -> {
                    val nowLook = appearance.look.value
                    val want = nowLook.motionChoice.copy(themeColours = change.value == "on")
                    if (want == nowLook.motionChoice) JarvisRuntime.setNotice(already)
                    else appearance.setLook(nowLook.copy(motionChoice = want))
                }
                "startup_animation" -> {
                    val nowLook = appearance.look.value
                    val want = com.jarvis.client.ui.theme.StartupStyle.byId(change.value)
                    if (nowLook.startupAnimation == want) JarvisRuntime.setNotice(already)
                    else appearance.setLook(nowLook.copy(startupAnimation = want))
                }
                "startup_colour" -> {
                    val nowLook = appearance.look.value
                    val want = com.jarvis.client.ui.theme.StartupColour.byId(change.value)
                    if (nowLook.startupColour == want) JarvisRuntime.setNotice(already)
                    else appearance.setLook(nowLook.copy(startupColour = want))
                }
                "startup_speed" -> {
                    val nowLook = appearance.look.value
                    val want = com.jarvis.client.ui.theme.StartupStyle.chosenSpeed(
                        change.value, nowLook.startupSpeed, nowLook.startupAnimation,
                    )
                    if (want != null) {
                        if (want == nowLook.startupSpeed) JarvisRuntime.setNotice(already)
                        else appearance.setLook(nowLook.copy(startupSpeed = want))
                    }
                }
                "animation_rate" -> {
                    val want = if (change.value == "60") {
                        com.jarvis.client.data.ScreenRate.SAVER_HZ
                    } else {
                        com.jarvis.client.data.ScreenRate.FULL
                    }
                    if (appearance.screenRate.value == want) {
                        JarvisRuntime.setNotice(already)
                    } else {
                        appearance.setScreenRate(want)
                        DisplayRate.setChosenHz(want)
                        DisplayRate.applyChosen(this@MainActivity, window.peekDecorView())
                    }
                }
                "motion_faces", "motion_switches", "motion_pages", "motion_cards",
                "motion_hourglass", "motion_checkmark", "motion_plane",
                "motion_fill", "motion_padlock", "motion_moon" -> {
                    val nowLook = appearance.look.value
                    val area = com.jarvis.client.ui.theme.MotionArea.byId(change.key.removePrefix("motion_"))
                    val want = area?.let { nowLook.motionChoice.withArea(it, change.value == "on") }
                    if (want == null || nowLook.motionChoice == want) JarvisRuntime.setNotice(already)
                    else appearance.setLook(nowLook.copy(motionChoice = want))
                }
                "toggle_style" -> {
                    val want = com.jarvis.client.data.SwitchStylePref.byId(change.value)
                    val nowLook = appearance.look.value
                    if (nowLook.toggleStyle == want) JarvisRuntime.setNotice(already)
                    else appearance.setLook(nowLook.copy(toggleStyle = want))
                }
                // The Overlay's small floating icon (2026-12-16). Turning it on
                // needs Android's "draw over other apps" once; without it the
                // setting is still saved, and the notice says where to allow it.
                "floating_bubble", "floating_icon" -> {
                    val now = settings.floatingAvatar.value
                    when {
                        on && now == FloatingAvatarMode.OVERLAY &&
                            Settings.canDrawOverlays(this@MainActivity) -> JarvisRuntime.setNotice(already)
                        on -> {
                            settings.setFloatingAvatar(FloatingAvatarMode.OVERLAY)
                            if (!Settings.canDrawOverlays(this@MainActivity)) {
                                JarvisRuntime.setNotice(com.jarvis.client.net.AppSettingRoute.FLOATING_ICON_NEEDS_OVERLAY)
                            }
                        }
                        now != FloatingAvatarMode.OVERLAY -> JarvisRuntime.setNotice(already)
                        else -> settings.setFloatingAvatar(FloatingAvatarMode.OFF)
                    }
                }
                "floating_size" -> {
                    val now = settings.floatingIconSize.value
                    val want = FloatingIconSize.forChat(change.value, now)
                    when {
                        want == null || want == now -> JarvisRuntime.setNotice(already)
                        else -> {
                            settings.setFloatingIconSize(want)
                            if (settings.floatingAvatar.value != FloatingAvatarMode.OVERLAY) {
                                JarvisRuntime.setNotice(com.jarvis.client.net.AppSettingRoute.FLOATING_SIZE_SAVED_ONLY)
                            }
                        }
                    }
                }
                // Text size (2026-12-22): the same save the Appearance buttons make.
                "text_size" -> {
                    val nowLook = appearance.look.value
                    val next = com.jarvis.client.net.AppSettingRoute.nextTextScale(change.value, nowLook.textScale)
                    if (next == null) JarvisRuntime.setNotice(already)
                    else appearance.setLook(nowLook.copy(textScale = next))
                }
                // Font (2026-12-22): the same save the Appearance buttons make.
                "text_font" -> {
                    val nowLook = appearance.look.value
                    val next = com.jarvis.client.data.FontPref.byId(change.value)
                    if (next == nowLook.textFont) JarvisRuntime.setNotice(already)
                    else appearance.setLook(nowLook.copy(textFont = next))
                }
                // This phone's own media volume (2026-12-22), asked for in the
                // owner's words. Android draws its usual volume slider.
                "phone_volume" -> runCatching {
                    val am = getSystemService(android.media.AudioManager::class.java)
                    val stream = android.media.AudioManager.STREAM_MUSIC
                    val show = android.media.AudioManager.FLAG_SHOW_UI
                    when (change.value) {
                        "up", "down" -> repeat(2) {
                            am.adjustStreamVolume(
                                stream,
                                if (change.value == "up") android.media.AudioManager.ADJUST_RAISE
                                else android.media.AudioManager.ADJUST_LOWER,
                                show,
                            )
                        }
                        "mute" -> am.adjustStreamVolume(stream, android.media.AudioManager.ADJUST_MUTE, show)
                        "unmute" -> am.adjustStreamVolume(stream, android.media.AudioManager.ADJUST_UNMUTE, show)
                        else -> am.setStreamVolume(
                            stream,
                            Math.round(am.getStreamMaxVolume(stream) * change.value.toInt() / 100f),
                            show,
                        )
                    }
                }.onFailure {
                    JarvisRuntime.setNotice(com.jarvis.client.net.AppSettingRoute.VOLUME_REFUSED)
                }
                "pip" -> {
                    val want = PipMode.entries.firstOrNull { it.wire == change.value }
                    when {
                        want == null -> Unit
                        settings.pipMode.value == want -> JarvisRuntime.setNotice(already)
                        else -> settings.setPipMode(want)
                    }
                }
                "app_lock", "private_lists", "swipe_to_decide" -> {
                    val now = currentSecurity()
                    val next = when (change.key) {
                        "app_lock" -> now.copy(appLock = on)
                        "private_lists" -> now.copy(privateLists = on)
                        else -> now.copy(swipeDecides = on)
                    }
                    if (next == now) JarvisRuntime.setNotice(already) else changeSecurity(next)
                }
                // "Set the Atlas lock to a PIN" (2026-12-26). Every change asks
                // for the current lock first, and a new PIN or pattern is typed
                // on this phone, never in chat (changeSecurity).
                "unlock_method" -> {
                    val now = currentSecurity()
                    val want = com.jarvis.client.net.AppSettingRoute.unlockMethod(change.value)
                    when (want) {
                        null -> Unit
                        now.method -> JarvisRuntime.setNotice(already)
                        else -> changeSecurity(now.copy(method = want, atlasFingerprint = false))
                    }
                }
                // "Set the power button to Atlas Live". A choice that opens the
                // microphone when it did not before asks first (changeSecurity).
                "assistant_call" -> {
                    val now = currentSecurity()
                    val want = com.jarvis.client.voice.WayAction.fromWire(change.value, now.assistantAction)
                    if (want == now.assistantAction) JarvisRuntime.setNotice(already)
                    else changeSecurity(now.copy(assistantAction = want))
                }
                // The phone's own voice, look and update settings (2026-12-20,
                // the settings review): each through the same setter its
                // Settings row calls. None of them touches security.
                "interrupt" ->
                    if (settings.interrupt.value == change.value) JarvisRuntime.setNotice(already)
                    else settings.setInterrupt(change.value)
                "idle_ping" ->
                    if (settings.idlePing.value == change.value) JarvisRuntime.setNotice(already)
                    else settings.setIdlePing(change.value)
                "battery_mode" ->
                    if (settings.batteryMode.value == change.value) JarvisRuntime.setNotice(already)
                    else settings.setBatteryMode(change.value)
                "offline_retry" ->
                    if (settings.offlineRetry.value == change.value) JarvisRuntime.setNotice(already)
                    else settings.setOfflineRetry(change.value)
                "battery_notice" ->
                    if (settings.batteryNotice.value == on) JarvisRuntime.setNotice(already)
                    else settings.setBatteryNotice(on)
                "battery_update_check" ->
                    if (settings.batteryUpdateCheck.value == on) JarvisRuntime.setNotice(already)
                    else settings.setBatteryUpdateCheck(on)
                "battery_pause_wake" ->
                    if (settings.batteryPauseWake.value == on) JarvisRuntime.setNotice(already)
                    else settings.setBatteryPauseWake(on)
                "free_ai_memory" ->
                    if (settings.freeAiMemory.value == on) JarvisRuntime.setNotice(already)
                    else settings.setFreeAiMemory(on)
                "download_resume" ->
                    if (settings.downloadResume.value == on) JarvisRuntime.setNotice(already)
                    else settings.setDownloadResume(on)
                "live_talk_over" ->
                    if (settings.liveBargeStyle.value == change.value) JarvisRuntime.setNotice(already)
                    else settings.setLiveBargeStyle(change.value)
                "haptics" -> {
                    val want = com.jarvis.client.ui.HapticLevel.from(change.value)
                    if (settings.hapticLevel.value == want) JarvisRuntime.setNotice(already)
                    else settings.setHapticLevel(want)
                }
                "activity_panel" -> {
                    val want = com.jarvis.client.data.ActivityPanelMode.fromWire(change.value)
                    if (settings.activityPanel.value == want) JarvisRuntime.setNotice(already)
                    else settings.setActivityPanel(want)
                }
                "idle_new" ->
                    if (settings.idleNewChoice.value == change.value) JarvisRuntime.setNotice(already)
                    else settings.setIdleNewChoice(change.value)
                "wake_away" ->
                    if (settings.wakeAway.value == on) JarvisRuntime.setNotice(already)
                    else settings.setWakeAway(on)
                "quick_stop" ->
                    if (settings.quickStop.value == on) JarvisRuntime.setNotice(already)
                    else settings.setQuickStop(on)
                "update_checks" ->
                    if (settings.updateChecks.value == on) JarvisRuntime.setNotice(already)
                    else settings.setUpdateChecks(on)
                "live_look" -> {
                    val want = com.jarvis.client.ui.LiveLook.parse(change.value)
                    com.jarvis.client.data.LiveLookStore.load(this@MainActivity)
                    if (com.jarvis.client.data.LiveLookStore.look.value == want) JarvisRuntime.setNotice(already)
                    else com.jarvis.client.data.LiveLookStore.save(this@MainActivity, want)
                }
            }
        }
        // "Make the animal sharper" by voice or chat (X-Jarvis-Route
        // `face_tuning`, 2026-09-28): per device, so the PC changed nothing
        // and this phone applies it to its own face settings - once, then it
        // is consumed, like openSettings above. Said on screen only when
        // nothing could change ("already Maximum"); the answer itself already
        // says what was done.
        val faceTuningTarget by chat.faceTuningChange.collectAsState()
        LaunchedEffect(faceTuningTarget) {
            val change = faceTuningTarget ?: return@LaunchedEffect
            com.jarvis.client.face.FaceTuningAsked.apply(change)
        }
        // "Label my chat about the boiler as Home" (X-Jarvis-Route
        // `open_brain: "history"` with `file_under` and `history_q`,
        // docs/CHAT-TAGS-DESIGN.md section 10): open History with the search
        // filled in and a banner, and file NOTHING until the owner taps a
        // chat. Kept as two plain values so a rotation keeps the banner.
        val fileUnderTarget by chat.fileUnder.collectAsState()
        var filingTag by rememberSaveable { mutableStateOf<Int?>(null) }
        var filingQuery by rememberSaveable { mutableStateOf("") }
        LaunchedEffect(fileUnderTarget) {
            val target = fileUnderTarget ?: return@LaunchedEffect
            filingTag = target.tagId
            filingQuery = target.query
            nav.go(Screen.HISTORY)
            chat.consumeFileUnder()
        }
        // "Switch off my work topic" (X-Jarvis-Route `open_brain: "topics"` with
        // `topic_id`, docs/TOPIC-CONTROLS-DESIGN.md C4): Brain is opened at Topics by
        // the `open_settings` path above (OpenPlace, "topics"); the topic id goes to
        // the plate, which shows the four-choice picker and changes NOTHING until the
        // owner taps Change.
        val topicPickTarget by chat.topicPick.collectAsState()
        LaunchedEffect(topicPickTarget) {
            val target = topicPickTarget ?: return@LaunchedEffect
            JarvisRuntime.requestTopicPick(target)
            chat.consumeTopicPick()
        }
        // An empty Quick Settings tile slot was tapped: the same one-time
        // scroll, to "Quick Settings tiles".
        LaunchedEffect(openTileSettingsRequested.value) {
            if (!openTileSettingsRequested.value) return@LaunchedEffect
            openTileSettingsRequested.value = false
            JarvisRuntime.menus.showForVisit("settings.quick-tiles")
            pendingSection = QUICK_TILES_SECTION
            pendingSectionScreen = Screen.SETTINGS.name
            nav.resetTo(Screen.HOME)
            nav.go(Screen.SETTINGS)
        }
        val answerMark by JarvisRuntime.answerMark.collectAsState()

        val face = remember(faceId) { Faces.byId(faceId) }
        val idleColour = bindings.of(FaceState.IDLE).tint ?: com.jarvis.client.face.Palette.ICE_3

        // A chat failure used to be written to a StateFlow that nothing
        // collected, so a send that failed looked exactly like a send that was
        // still thinking — for ever.
        // The PC gone for a while: what was said about it while it was there
        // is out of date (field test, offline phone, 2026-12-29). The wait is
        // so a two-second reconnect takes nothing down.
        LaunchedEffect(Unit) {
            JarvisRuntime.link.collectLatest { now ->
                if (now == LinkState.CONNECTED) return@collectLatest
                delay(10_000)
                JarvisRuntime.phoneSync.pcLost()
                val timeout = com.jarvis.client.net.PlainErrors.shown("timeout", "").text
                val shown = JarvisRuntime.notice.value
                if (shown == timeout) {
                    JarvisRuntime.setProblem(com.jarvis.client.net.PlainErrors.shown("pc_unreachable", ""))
                }
            }
        }

        LaunchedEffect(chat) {
            // The chat error this collector last put on Home. Field test
            // 2026-12-18, finding 15: "Atlas took too long to answer... restart
            // Ollama" stayed on Home for a long stretch while the PC answered
            // later questions fine, because the chat clears its own error when
            // the next question starts and this collector skipped that null.
            // Now the null takes that same line back down - only if it is
            // still the one on Home, never another notice that replaced it.
            var shownByChat: String? = null
            chat.error.collectLatest {
                if (it == null) {
                    shownByChat?.let { old -> JarvisRuntime.clearNoticeIf(old) }
                    shownByChat = null
                    return@collectLatest
                }
                shownByChat = it
                // In plain words, with its fix button and Details, when the
                // chat put it that way (it always does now); else as it is.
                var p = chat.problem.value
                // With no link, "took too long, a card may be waiting" is wrong:
                // the PC simply can't be reached (the owner's phone, 2026-12-28).
                if (p != null && p.text == it &&
                    JarvisRuntime.link.value != LinkState.CONNECTED &&
                    p.text == com.jarvis.client.net.PlainErrors.shown("timeout", "").text
                ) {
                    p = com.jarvis.client.net.PlainErrors.shown("pc_unreachable", "", p.details)
                    shownByChat = p.text
                    JarvisRuntime.setProblem(p)
                    return@collectLatest
                }
                if (p != null && p.text == it) JarvisRuntime.setProblem(p) else JarvisRuntime.setNotice(it)
            }
        }

        // "Screen's full rate" (ScreenRate.FULL, the default): the fast rate
        // while something moves - a touch, or an animation holding it - and
        // for DisplayRate.SETTLE_MS after.
        LaunchedEffect(Unit) {
            combine(DisplayRate.holds, DisplayRate.touches) { held, touch -> held to touch }
                .collectLatest { (held, _) ->
                    DisplayRate.setMoving(this@MainActivity, window.peekDecorView(), true)
                    if (held == 0) {
                        delay(DisplayRate.SETTLE_MS)
                        DisplayRate.setMoving(this@MainActivity, window.peekDecorView(), false)
                    }
                }
        }

        // The panel is asked for its fastest rate only while the face is on
        // screen AND in a state that uses it - see DisplayRate.wantsHigh for
        // the whole rule. It used to follow the face's state alone, so reading
        // the Inbox during a long THINKING task held a 120 Hz panel at 120 for
        // a screen of still text, and ERROR held it until someone fixed the
        // error. Home is where the face is the thing being looked at;
        // Appearance's small preview does not need 120 Hz.
        //
        // A loop rather than a single call, but only while the answer can
        // still change on its own: THINKING drops the high rate after its
        // first seconds, and battery saver or heat can arrive at any time.
        // In every other state the loop exits after one pass.
        // Live now draws the same face, as the largest thing on its screen (the
        // owner, 2026-10-13), so it counts as "the face is on screen" too.
        // Without this, the Live screen's THINKING and SPEAKING reactor - the
        // two states that ask for every frame the display gives - would run at
        // IDLE's 30 while a 120 Hz panel was sitting there.
        val faceOnScreen = paired && !repairing &&
            (nav.current == Screen.HOME || nav.current == Screen.LIVE)
        // The face editor's Frame rate choice (and Battery saver) decide how
        // hard the panel is asked: see FaceBudget.smoothFor.
        val smooth = FaceBudget.smoothFor(faceTuning, phoneSaver)
        LaunchedEffect(faceState, faceOnScreen, smooth) {
            val enteredAt = SystemClock.elapsedRealtime()
            while (true) {
                val high = DisplayRate.wantsHigh(
                    state = faceState,
                    faceOnScreen = faceOnScreen,
                    msInState = SystemClock.elapsedRealtime() - enteredAt,
                    constrained = DisplayRate.constrained(this@MainActivity),
                    pref = smooth,
                )
                DisplayRate.setHigh(this@MainActivity, window.peekDecorView(), high)
                if (!DisplayRate.couldWantHigh(faceState, faceOnScreen, smooth)) break
                delay(RATE_RECHECK_MS)
            }
        }

        // When the desktop refuses the token, go back to the pairing screen
        // rather than leaving the owner on Home with an error that says "paste
        // it again" and nowhere to paste it.
        //
        // Two places report a refusal, and neither is a typed signal this file
        // can read: the stream's `linkDetail` (EventStream.kt writes exactly
        // "Token refused" for a 401/403) and a request's notice (JarvisRuntime
        // turns ApiError.BadToken into the sentence noticeFor returns). Both
        // are matched as the strings they are. If either wording changes this
        // stops firing - it fails towards "stays on Home", never towards
        // unpairing, because nothing here clears the saved token.
        val badTokenNotice = remember { JarvisRuntime.noticeFor(ApiError.BadToken) }
        // When the PC said WHY it refused the key (docs/PAIRING-DESIGN.md
        // section 5.3 - removed on the PC, or the old shared key retired),
        // the notice is that sentence instead (JarvisRuntime.describe), so it
        // is matched too, and the pairing screen shows it.
        val keyRefusalReason by com.jarvis.client.net.KeyRefusal.reason.collectAsState()
        val refusedWords = com.jarvis.client.net.KeyRefusal.words(keyRefusalReason) ?: badTokenNotice
        val tokenRefused = paired &&
            (linkDetail == TOKEN_REFUSED_DETAIL || notice == badTokenNotice ||
                com.jarvis.client.net.KeyRefusal.isWords(notice))
        LaunchedEffect(tokenRefused) {
            if (!tokenRefused) {
                tokenRefusalHandled = false
                return@LaunchedEffect
            }
            if (tokenRefusalHandled || repairing) return@LaunchedEffect
            tokenRefusalHandled = true
            pairingHost = JarvisRuntime.settings.host.value
            repairing = true
            nav.resetTo(Screen.HOME)
        }

        LaunchedEffect(brain.memory) {
            val offer = (brain.memory?.get("setup") as? JsonObject)
                ?.get("sleep_time_offer") as? JsonObject
            if (offer != null && cachedSleepOffer == null &&
                !sleepOfferDismissedToday && !sleepOfferAnswering
            ) {
                cachedSleepOffer = offer
            }
        }

        // "Follow the system" defers rather than fires.
        //
        // It can trigger at dusk, on an ambient-light change or when the OS
        // flips, and a ground that changes mid-approval is exactly the "is it
        // telling me something?" ambiguity the waiting clock exists to remove.
        // It also overlaps the 300ms state crossfade with the 500ms theme one,
        // which compounds two luminance ramps the flash governor cannot see.
        val systemDark = systemPrefersDark()
        val resting = faceState == FaceState.IDLE ||
            faceState == FaceState.STANDBY ||
            faceState == FaceState.BANKED
        // `chrome` is a key, not merely read inside. Without it, picking a
        // light theme by hand while following a dark system changed `chrome`
        // and nothing else, so this effect never re-ran: the app sat light
        // under a switch still claiming it followed the system. Keying on it
        // makes that divergence itself the trigger. It cannot spin: the
        // effect's own write restarts it exactly once, and the restarted pass
        // finds `want.id == chrome.id` and does nothing. The `while` below is
        // untouched - a refused theme change does not alter `chrome`, so the
        // dwell window is still waited out by the loop, not by a restart.
        //
        // `preferredDark` is a key too: picking a different "theme for dark
        // mode" while the phone is already dark should apply it now, not at
        // the next dusk. It used to be worked out from the current theme,
        // which is Daylight all day while following, so dusk always brought
        // back Reactor whatever the owner had picked (custom-8).
        LaunchedEffect(followSystem, systemDark, resting, chrome, preferredDark) {
            if (!followSystem || !resting) return@LaunchedEffect
            val want = Themes.forSystem(systemDark, preferredDark = preferredDark)
            // Retried, not dropped. `setTheme` refuses inside the dwell window
            // and returns false; that answer was discarded, and since none of
            // this effect's keys change again the theme simply stayed wrong
            // until something else happened to move it.
            while (want.id != chrome.id && !appearance.setTheme(want)) {
                delay(THEME_RETRY_MS)
            }
        }

        // Asked once per connection, before the button is offered. §4.1 says to
        // call it before offering a microphone at all, and the refusing
        // defaults mean a failure hides the button rather than showing one
        // that posts audio into a 404.
        LaunchedEffect(link, paired, version) {
            // Gated on the capability before the call, not just on the answer.
            // §2 says a capability reporting false means hide the UI for it —
            // asking a backend without a voice path for its voice status is the
            // request-that-404s that rule exists to prevent.
            if (paired && link == LinkState.CONNECTED && JarvisRuntime.can("voice")) {
                voice.refreshStatus()
            }
        }

        // The prompt coach's switch, read for the chat bar's "Coach this"
        // button (docs/PROMPT-COACH-DESIGN.md, docs/JARVIS-API.md section 119).
        // Off - the default - it draws nothing at all, so this read is what
        // decides whether the button exists; a PC with no coach route is
        // remembered as `routeKnown = false` so the bar can say so in the
        // desktop's own words instead of offering a button that would 404.
        //
        // Re-read when `version` moves as well as when the link comes back: a
        // PC that has just had apply-patches.ps1 run on it still reports the
        // same link, and the route appears with the new version.
        // "Show how full the chat is" (2026-12-13): only an answer that says
        // off turns the line off; a blip or an older PC leaves it as it was.
        LaunchedEffect(link, paired, version) {
            if (!paired || link != LinkState.CONNECTED) return@LaunchedEffect
            val r = JarvisRuntime.chatFullness()
            if (r is ApiResult.Ok) {
                chatFullnessOn = com.jarvis.client.net.ChatFullness.switchOn(r.value)
                chatFullnessLimit = com.jarvis.client.net.ChatFullness.limit(r.value)
            }
        }

        LaunchedEffect(link, paired, version) {
            if (!paired || link != LinkState.CONNECTED) return@LaunchedEffect
            when (val r = JarvisRuntime.promptCoach()) {
                is ApiResult.Ok -> PromptCoach.parse(r.value)?.let { promptCoach = it }
                is ApiResult.Failed ->
                    if (PromptCoach.missing(r.error)) promptCoach = PromptCoach.absentView()
                // Any other failure leaves whatever was last read alone: a
                // blip must not take a working button away.
            }
        }

        // Asked once per process, the first time there is somewhere to talk
        // to — not at launch.
        //
        // On the pairing screen there is nothing to announce yet, and a
        // permission dialog before an app has shown what it is for is the one
        // people refuse out of hand. Once pairing succeeds the app has
        // approvals to announce, which is the entire reason it wants this.
        //
        // Re-asking on the next cold launch is deliberate and self-limiting:
        // Android stops showing the dialog after the second refusal and just
        // returns "denied" instantly, so this is at most two real prompts ever.
        // The Checks screen still has its own button for anyone who got that
        // far and wants to change their mind.
        //
        // minSdk is 33, so POST_NOTIFICATIONS exists on every device that can
        // install this app — no version guard needed here.
        // "Just this phone" has reminders too, so it asks once set-up is done.
        val alone = !paired && phoneOnlyChosen && phoneOnlySetUp
        LaunchedEffect(paired, alone) {
            if ((!paired && !alone) || askedForNotifications) return@LaunchedEffect
            if (PlatformReadiness.notificationsGranted(this@MainActivity)) return@LaunchedEffect
            askedForNotifications = true
            notificationPermission.launch(Manifest.permission.POST_NOTIFICATIONS)
        }

        // A notification tap goes straight home, so the card is where the
        // finger already is - and the id now travels into HomeState, so the
        // list scrolls to that card and outlines it. It used to be cleared
        // right here, one line after being set, which is why nothing ever read
        // it: the tap navigated home and left you a list to hunt through.
        LaunchedEffect(focusApproval.value, locked) {
            val id = focusApproval.value ?: return@LaunchedEffect
            // Behind the app lock, the card is kept until the owner unlocks,
            // rather than scrolled to and dropped while nobody can see it.
            if (locked) return@LaunchedEffect
            // A tap on an approval notification means "show me that card", and
            // the pairing screen would hide it. The desktop in use is the saved
            // one either way, so leaving re-pairing loses nothing but typing.
            repairing = false
            nav.resetTo(Screen.HOME)
            JarvisRuntime.refreshPending()
            // Held long enough to scroll to and be noticed, then dropped. A
            // highlight that never cleared would also mean a second tap on the
            // SAME notification changed no key here, ran nothing, and scrolled
            // nowhere.
            delay(FOCUS_HOLD_MS)
            if (focusApproval.value == id) focusApproval.value = null
        }

        // Opens Home ready to talk. It does NOT call beginVoice(), and that is
        // the whole point of this block.
        //
        // It used to. The widget's Mic tile fires ACTION_START_VOICE, which
        // lands here, which called beginVoice() -> VoiceSession.begin(). But
        // `begin` opens the microphone and hands `Recorder.record` a
        // `stopWhen = { turn.releaseRequested }`, and `releaseRequested` is
        // set by exactly two callers - `release()` and `cancel()` - both wired
        // solely to [VoiceButton]'s press-and-hold gesture. A tap on a home
        // screen tile has no gesture to end, so nothing ever set it: the
        // recorder ran to `maxSamples` (the desktop's own cap, clamped to
        // 1-120s in Recorder) and `deliver()` then UPLOADED whatever the room
        // had said for up to two minutes. A phone tapped in a pocket recorded
        // and sent the pocket.
        //
        // That also falsified this app's loudest promise, in VoiceButton's own
        // KDoc: "while the button is down the microphone is open, and when it
        // is not, it is not. There is no state in which the app is listening
        // and the owner has to remember that it is." There was exactly such a
        // state, and it was reachable in one tap from the home screen.
        //
        // So the tile now does what it can honestly do: bring the app up on
        // Home, where the mic button is under the thumb. Opening the mic still
        // takes a deliberate hold, which is the only gesture that also carries
        // its own release.
        LaunchedEffect(startVoiceRequested.value) {
            if (!startVoiceRequested.value) return@LaunchedEffect
            startVoiceRequested.value = false
            nav.resetTo(Screen.HOME)
        }

        LaunchedEffect(openLiveRequested.value) {
            if (!openLiveRequested.value) return@LaunchedEffect
            openLiveRequested.value = false
            nav.go(Screen.LIVE)
        }

        // The Live tile, or "Live ended - Resume": the Live screen, and Live
        // starts - the owner's own tap - but only once the app is unlocked
        // (keyed on `locked`, like focusApproval): behind App lock nothing
        // starts. Held on a stale link like the Live button (liveStart).
        LaunchedEffect(startLiveRequested.value, locked) {
            val how = startLiveRequested.value ?: return@LaunchedEffect
            nav.go(Screen.LIVE)
            if (locked) return@LaunchedEffect
            startLiveRequested.value = null
            // In the runtime's own scope: clearing the request above restarts
            // this effect, which would cut a start off half-way.
            if (!JarvisRuntime.liveOnHere()) JarvisRuntime.liveStartSoon(resume = how == "resume")
        }

        // A headset press with the switch on: start Live, no tap. The link may
        // still be coming up if the press started the app, so it gets a few
        // seconds; then everything is checked again, with the app in front.
        LaunchedEffect(headsetStartRequested.value) {
            if (!headsetStartRequested.value) return@LaunchedEffect
            headsetStartRequested.value = false
            // The activity's scope: clearing the request above cancels this effect.
            lifecycleScope.launch {
                kotlinx.coroutines.withTimeoutOrNull(RESUME_LINK_WAIT_MS) {
                    JarvisRuntime.link.first { it == LinkState.CONNECTED }
                }
                if (!lifecycle.currentState.isAtLeast(androidx.lifecycle.Lifecycle.State.STARTED)) return@launch
                if (!headsetMayStart() || !JarvisRuntime.isPaired() || JarvisRuntime.liveOnHere()) return@launch
                val why = JarvisRuntime.actionBlocker()
                if (why != null) JarvisRuntime.liveNotice(why) else JarvisRuntime.liveStartSoon()
            }
        }

        // "Talk about this in Live": the shared text waits on the Live
        // screen as a "Shared text" chip. Live does NOT start by itself (see
        // below), and nothing is sent until the owner taps Send there.
        var liveSharedHeld by rememberSaveable { mutableStateOf<String?>(null) }
        LaunchedEffect(liveSharedText.value) {
            val text = liveSharedText.value ?: return@LaunchedEffect
            liveSharedHeld = Provenance.joinShared(liveSharedHeld, text)
            liveSharedText.value = null
            // The 2026-10-20 Android audit (Area 10C): MainActivity is
            // exported, and the ShareToLive alias is a public share target, so
            // another app can send this share. It must NOT open the microphone
            // by itself - that is a sensitive action from an untrusted Intent.
            // It only opens the Live screen with the text held; the owner
            // presses Start themselves, exactly like the OPEN_LIVE action.
            nav.go(Screen.LIVE)
        }

        // "Solve it here" tapped on a Brain plate.
        val handoffOpen by JarvisRuntime.handoffOpen.collectAsState()
        LaunchedEffect(handoffOpen) {
            if (!handoffOpen) return@LaunchedEffect
            JarvisRuntime.handoffOpened()
            nav.go(Screen.HANDOFF)
        }

        // "Solve it here": the alert was tapped.
        LaunchedEffect(openHandoffRequested.value) {
            if (!openHandoffRequested.value) return@LaunchedEffect
            openHandoffRequested.value = false
            nav.go(Screen.HANDOFF)
        }

        // "Update this phone", asked on the PC and tapped here: Home, where the
        // chat shows the progress. Waits for the app lock, like Live.
        LaunchedEffect(updatePhoneRequested.value, locked) {
            if (!updatePhoneRequested.value || locked) return@LaunchedEffect
            updatePhoneRequested.value = false
            nav.resetTo(Screen.HOME)
            JarvisRuntime.startPhoneUpdate("update my phone")
        }

        // The widget's Note button: Home, with the quick-note field open.
        LaunchedEffect(quickNoteOpen.value) {
            if (quickNoteOpen.value) nav.resetTo(Screen.HOME)
        }

        // The briefing notification: Mind, where the briefing is (Back goes
        // Home). Behind the app lock the lock screen still comes first.
        LaunchedEffect(openBriefingRequested.value) {
            if (!openBriefingRequested.value) return@LaunchedEffect
            openBriefingRequested.value = false
            // The briefing itself, not the top of the page.
            pendingSection = "briefing"
            pendingSectionScreen = Screen.BRAIN.name
            nav.resetTo(Screen.HOME)
            nav.go(Screen.BRAIN)
        }

        // A finished job's notification: the Work pane, where the result is.
        // The notice itself said only the label and the state, so this takes
        // him to the answer rather than rendering it in a place the OS stores.
        LaunchedEffect(openWorkRequested.value) {
            if (!openWorkRequested.value) return@LaunchedEffect
            openWorkRequested.value = false
            nav.resetTo(Screen.HOME)
            nav.go(Screen.INBOX)
        }

        // Every other widget tap: Home, or the Brain card the widget was about.
        val widgetTapKeyboard = androidx.compose.ui.platform.LocalSoftwareKeyboardController.current
        val widgetTapFocus = androidx.compose.ui.platform.LocalFocusManager.current
        LaunchedEffect(widgetTapRequested.value) {
            val what = widgetTapRequested.value ?: return@LaunchedEffect
            widgetTapRequested.value = null
            nav.resetTo(Screen.HOME)
            val card = when (what) {
                ACTION_OPEN_HABITS -> "habits"
                ACTION_OPEN_WIDGETS -> "widgets"
                else -> return@LaunchedEffect
            }
            // A widget tap is for reading, so no keyboard comes with it.
            widgetTapFocus.clearFocus(force = true)
            widgetTapKeyboard?.hide()
            // A card the owner hid opens for this visit only.
            com.jarvis.client.ui.MenuPlaces.menuFor(Screen.BRAIN.name, card)
                ?.let { JarvisRuntime.menus.showForVisit(it) }
            pendingSection = card
            pendingSectionScreen = Screen.BRAIN.name
            nav.go(Screen.BRAIN)
        }

        // The calendar widget's tap: the Calendar screen itself (Back goes
        // Home). Consumed once, so a second visit from Home does not bounce
        // back here.
        LaunchedEffect(openCalendarRequested.value) {
            if (!openCalendarRequested.value) return@LaunchedEffect
            openCalendarRequested.value = false
            nav.resetTo(Screen.HOME)
            nav.go(Screen.CALENDAR)
        }

        // The same tap while the feature is off: Settings at the calendar's own
        // row, because that switch is the one thing that fixes it. The row is
        // handed to Settings the way every other "open <section>" is.
        LaunchedEffect(openCalendarSettingsRequested.value) {
            if (!openCalendarSettingsRequested.value) return@LaunchedEffect
            openCalendarSettingsRequested.value = false
            pendingSection = "calendar"
            pendingSectionScreen = Screen.SETTINGS.name
            nav.resetTo(Screen.HOME)
            nav.go(Screen.SETTINGS)
        }

        // "Look at this" from the assistant gesture: Home, where the chip
        // ("Looked at: Chrome screen · words only") is - and the look's two
        // minutes of follow-up questions start only once the app is unlocked
        // (keyed on `locked`, like focusApproval): behind App lock the chip is
        // not shown, and a look nobody unlocked for is dropped after a minute
        // by ScreenLook itself. Nothing is sent from here.
        LaunchedEffect(openLookRequested.value, locked) {
            if (!openLookRequested.value) return@LaunchedEffect
            nav.resetTo(Screen.HOME)
            if (locked) return@LaunchedEffect
            openLookRequested.value = false
            com.jarvis.client.net.ScreenLook.shown()
        }

        // The "Brief me now" and "What did I miss?" app-icon shortcuts
        // (AppShortcuts): Home, with the fixed sentence asked as a typed
        // question through `chat.send` - the composer's own path, so the
        // answer appears where every answer does. Both are read-only
        // sentences the PC answers without the AI model.
        //
        // Behind the app lock nothing is sent until it is unlocked (keyed on
        // `locked`, like focusApproval above): the answer is the owner's
        // private briefing. A phone that is not paired, or is re-pairing,
        // sends nothing - there is no desktop to ask yet, and the pairing
        // screen is what Home shows. The send runs on `scope`, not in this
        // effect: clearing `shortcutQuestion` changes this effect's key, and
        // that would cancel a send made in here halfway through its answer.
        LaunchedEffect(shortcutQuestion.value, locked) {
            val question = shortcutQuestion.value ?: return@LaunchedEffect
            if (locked) return@LaunchedEffect
            shortcutQuestion.value = null
            nav.resetTo(Screen.HOME)
            if (paired && !repairing) {
                scope.launch { JarvisRuntime.sendTypedChat(question, provenance = Provenance.TYPED) }
            }
        }

        // The restart notice ("Hey Atlas" is off since the phone restarted,
        // data/WakeResume.kt): start listening from here - the app in front,
        // from the owner's tap, the only way Android allows the microphone.
        // Keyed on `locked`: with App lock on, nothing happens until the
        // owner has unlocked Atlas. The link may still be coming up after a
        // restart, so it is given a few seconds, and the desktop's wake-word
        // switch is read fresh - the same checks as the Checks switch.
        // A tap left behind App lock and unlocked much later is dropped: the
        // microphone opens only close to the owner's own tap.
        LaunchedEffect(resumeListeningRequestedAt.value, locked) {
            val at = resumeListeningRequestedAt.value ?: return@LaunchedEffect
            if (locked) return@LaunchedEffect
            resumeListeningRequestedAt.value = null
            if (android.os.SystemClock.elapsedRealtime() - at > RESUME_REQUEST_FRESH_MS) return@LaunchedEffect
            if (!JarvisRuntime.isPaired()) return@LaunchedEffect
            // On the activity's own scope, not this effect's: clearing the
            // request above changes this effect's key, which would cancel it
            // half way through the wait below.
            lifecycleScope.launch {
                kotlinx.coroutines.withTimeoutOrNull(RESUME_LINK_WAIT_MS) {
                    JarvisRuntime.link.first { it == LinkState.CONNECTED }
                }
                JarvisRuntime.voice.refreshStatus()
                val why = startPhoneListening()
                if (why == null) {
                    JarvisRuntime.setNotice(com.jarvis.client.data.WakeResume.BACK_ON)
                } else {
                    // Settings, Voice, where the switch is (moved there from
                    // Checks, 2026-09-30), with the reason under it.
                    resumeListeningNotice.value = why
                    pendingSection = "voice"
                    pendingSectionScreen = Screen.SETTINGS.name
                    nav.resetTo(Screen.HOME)
                    nav.go(Screen.SETTINGS)
                }
            }
        }

        JarvisTheme(
            chrome = chrome,
            idleColor = idleColour,
            compact = look.compact,
            sharp = look.sharp,
            textScale = look.textScale,
            easyFont = look.textFont == com.jarvis.client.data.FontPref.EASY,
            // Mapped by name: the store keeps its own enum so a stored choice
            // survives a rename in the theme code, and the two are kept in
            // step by having the same three names.
            edges = PlateEdges.valueOf(look.edges.name),
            transitions = look.transitions,
            switchStyle = com.jarvis.client.ui.theme.SwitchStyle.valueOf(look.toggleStyle.name),
            motionChoice = look.motionChoice,
            liquid = com.jarvis.client.ui.theme.Liquid(look.liquid, look.liquidClear, bend = look.clearGlass),
        ) {
            // Android's own splash stays a plain background while Atlas's
            // animation is on (themes.xml), so there is never a second splash.
            LaunchedEffect(look.startupAnimation) {
                splashScreen.setSplashScreenTheme(
                    if (look.startupAnimation == com.jarvis.client.ui.theme.StartupStyle.OFF) {
                        R.style.Theme_Jarvis_IconSplash
                    } else {
                        R.style.Theme_Jarvis
                    },
                )
            }
            val root = Modifier
                .fillMaxSize()
                // The theme's faded colour, not `chrome` from outside the
                // theme: `chrome` is where a theme change is going, and it
                // jumps there at once, so the page behind every screen would
                // cut while everything drawn on it faded.
                .background(LocalChrome.current.surface0)
                // The system bars UNION the display cutout (2026-10-09,
                // Android 15 / targetSdk 35+).
                //
                // `WindowInsets.systemBars` is statusBars + navigationBars +
                // captionBar and has never included `displayCutout`. That was
                // survivable while the cutout was on the top edge and the
                // status bar (which IS in systemBars) happened to be at least
                // as deep. Android 15 changed the default: for an app
                // targeting 35+, `layoutInDisplayCutoutMode` is
                // LAYOUT_IN_DISPLAY_CUTOUT_MODE_ALWAYS for a non-floating
                // window, so the platform lays this window under the cutout and
                // leaves the inset to the app - the same hand-over
                // `enableEdgeToEdge` already made for the bars and the keyboard.
                //
                // Checked on the real phone (f0a5b32b, Android 15, API 35):
                // `dumpsys window` reports
                // `layoutInDisplayCutoutMode=always` and
                // `EDGE_TO_EDGE_ENFORCED` for
                // com.jarvis.client/.MainActivity, and its frame is the whole
                // display. That phone's notch is 107px / 35.7dp deep. In
                // portrait the status bar is also 107px, so systemBars alone
                // covered it and nothing looked wrong - which is exactly why
                // this went unnoticed. Rotated to landscape the notch becomes a
                // 35.7dp strip down one SIDE edge and the status bar is a strip
                // along the top: nothing in systemBars covers it, so the first
                // ~36dp of every full-width row (the Brain plates, Settings,
                // History) sat under the camera.
                //
                // `union`, not two `windowInsetsPadding` calls in a row: each
                // one consumes the insets it applies, and the cutout is a
                // different type from the bars, so a second call would ADD the
                // full cutout depth under a status bar that already covers it -
                // 71dp of dead space at the top in portrait. `union` takes the
                // larger of the two per side, so portrait is byte-for-byte
                // unchanged and landscape gains the strip it was missing.
                .windowInsetsPadding(
                    WindowInsets.systemBars.union(WindowInsets.displayCutout),
                )
                // The keyboard inset, on the root so every screen gets it
                // (UI audit 2026-10-05, finding A2). `enableEdgeToEdge` means
                // this app owns the IME inset, and the root only asked for the
                // system bars - so on 11 of 14 screens the keyboard covered
                // the field being typed into: every Brain plate, the support
                // form, pairing's address and token. Three screens had added
                // `imePadding` for themselves (Home, Live, Handoff), which is
                // how the gap was found; one inset on the root covers those
                // too, and a screen never repeats another screen's inset.
                .imePadding()
                // A tablet or a turned phone: keep the content a comfortable
                // width in the middle instead of stretching every row.
                .wrapContentWidth(Alignment.CenterHorizontally)
                .widthIn(max = com.jarvis.client.net.ScreenFit.CONTENT_MAX_DP.dp)
            // Calm motion for the face: the owner's Motion choice, or the
            // phone's own "remove animations", read from the same flag the
            // theme's Motion already reads. Only ever slows the face.
            val calmMotion = look.motion.calmFace(LocalMotion.current.reduced) ||
                look.motionChoice.faceCalm(LocalMotion.current.reduced)

            // ---- PICTURE-IN-PICTURE (2026-10-30, docs/PIP-DESIGN.md §3) ----
            // What the little window draws, decided purely from the setting,
            // whether Live runs, and the two privacy states (§6.1) - so the
            // truth table lives in one tested function and not in this tree.
            val pipLayout = PipLayout.fromState(
                mode = pipMode,
                liveRunning = com.jarvis.client.voice.LiveRules.onHere(pipLiveStatus),
                privateHidden = privateHidden,
                appLock = locked,
            )
            // The face the app already draws, built once and handed to BOTH the
            // PiP window and the Live screen: one source for the faces, never a
            // second implementation (docs/CRITTERS.md).
            val faceHolder = com.jarvis.client.ui.screens.LiveFace(
                state = faceState,
                face = face,
                bindings = bindings,
                offline = faceOffline,
                focusQuiet = faceFocusQuiet,
                serious = faceSerious,
                notches = attention.pending,
                glow = chrome.postScale * look.glow,
                calmMotion = calmMotion,
                stillAnimal = stillAnimal,
                micLevel = micLevel,
                speechLevel = speechLevel,
                speechMouth = speechMouth,
            )
            // The system parameters follow the layout on EVERY composition, not
            // only while the window is up: Android enters the window by itself
            // (setAutoEnterEnabled) the moment the owner swipes home, so the
            // aspect ratio and the one Expand action must already be right.
            LaunchedEffect(pipLayout, pipNow.value) {
                applyPipParams(pipLayout)
            }

            // While Android shows this activity in a PiP window, the window
            // draws THE PIP LAYOUT instead of whatever screen is current - no
            // Settings page, no History list, no card. The app lock does NOT
            // short-circuit here: the window says "Hidden while Atlas is
            // locked." itself (§4, §9.1) instead of mirroring the lock screen,
            // and the real screen (and its fingerprint ask) comes back the
            // moment the window expands.
            // Atlas's own PIN or pattern screen, over whatever is shown - the
            // lock screen included. Nothing is drawn until it is asked for.
            if (!pipNow.value) com.jarvis.client.ui.approval.AtlasLockHost()

            if (pipNow.value) {
                com.jarvis.client.ui.PipWindow(
                    layout = pipLayout,
                    face = faceHolder,
                    answer = pipAnswer,
                    thread = pipThread,
                    // The ONE word a running voice turn may show (2026-11-02):
                    // the owner can say "hey Atlas" at the small window and
                    // this is how he sees it heard him. Null when nothing is
                    // happening, so the resting window stays the face alone.
                    // Drawn only in the layouts with room for it
                    // (`PipLayout.turnWordShown`); the hidden one never has it.
                    word = PipWords.working(voicePhase, wakeListenState),
                )
                return@JarvisTheme
            }

            // The app lock outranks everything, pairing included: nothing
            // behind it is composed. Approving from the notification or the
            // widget was never possible, and Deny there needs no unlock -
            // refusing is never gated.
            if (locked) {
                // Back leaves Atlas rather than walking a back stack nobody
                // can see. Composed after NavBackHandler, so it wins.
                BackHandler(onBack = { moveTaskToBack(true) })
                LockedScreen(
                    detail = SecurityRules.lockedDetail(security),
                    message = lockMessage.value,
                    busy = ownerCheckBusy.value,
                    onUnlock = ::unlockApp,
                    modifier = root,
                )
                // Asked once as the lock screen appears. A dismissed prompt
                // is an answer: it is not asked again until Unlock is tapped.
                LaunchedEffect(Unit) { unlockApp() }
                return@JarvisTheme
            }

            // "Just this phone" (2026-12-26, offline/PhoneOnly.kt). Being paired
            // always wins; a phone that had a desktop saved (a lost or refused
            // key) goes straight to pairing, as before, and never quietly
            // becomes "just this phone".
            val phoneOnlyMode = com.jarvis.client.offline.PhoneOnly.mode(paired, phoneOnlyChosen) ==
                com.jarvis.client.offline.PhoneOnly.Mode.JUST_THIS_PHONE
            // A photo attached now would be looked at by this phone's model
            // (localai/PhonePhotos.kt). Asked again when the link, the Local AI
            // switch or the screen changes: a model may have just arrived.
            val localAiChanges = com.jarvis.client.localai.LocalAiSettings.changes.collectAsState().value
            val phonePhotos = remember(link, phoneOnlyMode, localAiChanges, nav.current) {
                JarvisRuntime.photosAnsweredHere()
            }
            val pairingExempt = nav.current == Screen.CHECKS || nav.current == Screen.FAQ ||
                nav.current == Screen.HELP ||
                nav.current == Screen.SECURITY || nav.current == Screen.SETTINGS
            val hadDesktop = JarvisRuntime.settings.host.value.isNotBlank()
            if (!paired && (choosePairing || (phoneOnlyMode && repairing))) {
                // Back from today's pairing screen returns to where the owner chose it.
                BackHandler { choosePairing = false; repairing = false }
            }
            if (!paired && !repairing && !phoneOnlyChosen && !choosePairing && !hadDesktop && !pairingExempt) {
                com.jarvis.client.ui.screens.WelcomeScreen(
                    onConnect = { choosePairing = true },
                    onThisPhone = {
                        JarvisRuntime.choosePhoneOnly(true)
                        phoneOnlyChosen = true
                        nav.resetTo(Screen.HOME)
                    },
                    onOpenHelp = { nav.go(Screen.HELP) },
                    modifier = root,
                )
                return@JarvisTheme
            }
            if (phoneOnlyMode && !repairing && !choosePairing && !phoneOnlySetUp) {
                com.jarvis.client.ui.screens.PhoneOnlySetUpScreen(
                    onDone = {
                        // Offline goes on at the end of set-up (the design's
                        // starting position for a phone with no PC).
                        // A download the person started during set-up carries on.
                        val downloading = com.jarvis.client.offline.PhoneOfflineAndroid
                            .setOnKeepingDownloads(this@MainActivity)
                        JarvisRuntime.phoneOnlySetUpDone(true)
                        phoneOnlySetUp = true
                        JarvisRuntime.setNotice(com.jarvis.client.offline.PhoneOnlyWords.offlineNowOn(downloading))
                        nav.resetTo(Screen.HOME)
                    },
                    modifier = root,
                )
                return@JarvisTheme
            }
            if (phoneOnlyMode && !repairing && !choosePairing &&
                nav.current.reach() == com.jarvis.client.ui.Reach.NEEDS_PC
            ) {
                com.jarvis.client.ui.screens.NeedsPcScreen(
                    onConnect = { choosePairing = true },
                    onBack = { nav.resetTo(Screen.HOME) },
                    onWhatWorks = { nav.resetTo(Screen.HOME); nav.go(Screen.PHONE_CAN) },
                    modifier = root,
                )
                return@JarvisTheme
            }

            // Pairing outranks the stack: there is nothing to show until there
            // is somewhere to talk to. A few screens are the exception. Checks,
            // because "why can I not connect" has to be answerable from here.
            // Help, because its first question is "Do I need Tailscale?", and
            // that is asked before pairing, not after.
            //
            // `repairing` shows this same screen to a phone that IS paired, so
            // the owner can change the desktop or the token.
            // Security too: it is opened from Checks, and its settings are
            // this phone's own, so there is no reason to pair first.
            // Settings joins them for the same reason (ease-of-use audit row
            // 16, 2026-09-27): its own Security link must stay reachable
            // mid-pair, same as Checks's. Its voice and Appearance links stay
            // null/absent until paired, exactly as they already are on Checks.
            if ((!paired || repairing) && (!phoneOnlyMode || repairing || choosePairing) &&
                nav.current != Screen.CHECKS && nav.current != Screen.FAQ &&
                nav.current != Screen.HELP &&
                nav.current != Screen.SECURITY && nav.current != Screen.SETTINGS
            ) {
                val replacing = paired
                // Leaves re-pairing and keeps the desktop in use. A "refused
                // that token" notice left over from an attempt made here is
                // dropped with it: the old token was put back, and on Home the
                // sentence would read as being about that one. If the old token
                // really is refused, the stream still says so in the status.
                //
                // Ignored while an attempt is in flight. During it the NEW
                // address and token are the saved ones, so leaving then would
                // put Home's Approve and Deny on an unchecked desktop - and if
                // the attempt then connected, "Keep current desktop" would have
                // ended by keeping the new one. The button is greyed out for
                // the same stretch; system back is swallowed rather than
                // passed on. The attempt is bounded by the short call timeout.
                val leaveRepair: () -> Unit = {
                    if (!busy) {
                        repairing = false
                        if (notice == badTokenNotice || com.jarvis.client.net.KeyRefusal.isWords(notice)) {
                            JarvisRuntime.clearNotice()
                        }
                    }
                }
                if (replacing) {
                    // System back does the same as the on-screen button.
                    // Composed after NavBackHandler, so it takes the press first.
                    BackHandler(onBack = leaveRepair)
                }
                // Saves an address and a key, shakes hands with them, and puts
                // the old ones back if that fails - for a typed token and for
                // the key the PC hands over after QR-code pairing alike
                // (docs/PAIRING-DESIGN.md section 7.2: never lock the owner out).
                val pairWith: (String, String) -> Unit = { host, token ->
                    busy = true
                    scope.launch {
                        // M11 defence in depth: the screen already requires a
                        // freshly typed token when the address changes, but a
                        // caller must never hand the stored device key to a
                        // changed host. Refuse before anything is written.
                        if (replacing && token.isBlank() &&
                            !com.jarvis.client.data.PairingKey.sameDesktop(JarvisRuntime.settings.host.value, host)
                        ) {
                            busy = false
                            JarvisRuntime.setNotice(com.jarvis.client.data.PairingKey.FRESH_TOKEN_REQUIRED)
                            return@launch
                        }
                        // Only filled in when re-pairing. Held in this
                        // coroutine and nowhere else, never logged, and
                        // dropped when it ends. `oldToken` stays empty when
                        // no new token was typed - then the stored one is
                        // never touched, so there is nothing to put back.
                        var oldHost = ""
                        var oldToken = ""
                        // `wrote`: the new address may already be saved, so
                        // there is something to undo. `connected`: the new
                        // pair answered and is being kept.
                        var wrote = false
                        var connected = false
                        JarvisRuntime.pairingNow = true
                        try {
                            // Off the main thread. `setToken` generates a
                            // hardware-backed AES key on first pair, which is
                            // a TEE/StrongBox round trip — several hundred
                            // milliseconds to a couple of seconds, blocking
                            // the UI so hard that the button could not even
                            // repaint into its own busy state, and an ANR
                            // candidate on a slow device.
                            withContext(Dispatchers.IO) {
                                if (replacing) {
                                    oldHost = JarvisRuntime.settings.host.value
                                    if (token.isNotBlank()) oldToken = JarvisRuntime.tokens.token()
                                }
                                wrote = true
                                JarvisRuntime.settings.setHost(host)
                                if (token.isNotBlank()) JarvisRuntime.tokens.setToken(token)
                            }
                            val result = JarvisRuntime.handshake()
                            if (result is ApiResult.Ok) {
                                connected = true
                                // Another address: what waited for the old one
                                // is held for the owner's tap.
                                JarvisRuntime.pcWait.bind(JarvisRuntime.settings.host.value)
                                JarvisRuntime.phoneSync.bind(JarvisRuntime.settings.host.value)
                                JarvisRuntime.pairingNow = false
                                busy = false
                                paired = true
                                // A PC was added: Atlas becomes the full one. The
                                // phone's notes and models stay where they are.
                                choosePairing = false
                                if (phoneOnlyChosen) {
                                    JarvisRuntime.choosePhoneOnly(false)
                                    phoneOnlyChosen = false
                                }
                                // The first pairing on this phone queues the
                                // one-time "Background restart" offer on Home
                                // (walk-through C9). Offered, never asked for
                                // by a dialog, and never again after.
                                if (!replacing) {
                                    JarvisRuntime.settings.queueKeepAliveOffer()
                                    // M12: App lock defaults ON at first setup,
                                    // for a phone that can actually check. An
                                    // already-paired phone (replacing) is left
                                    // alone, and lockTurnedOn() keeps a session
                                    // that was already open from relocking.
                                    val current = JarvisRuntime.settings.security.value
                                    val check = com.jarvis.client.ui.approval.BiometricGate
                                        .availability(this@MainActivity, current.method)
                                    val canCheck =
                                        check == com.jarvis.client.data.CheckAvailability.READY ||
                                            check == com.jarvis.client.data.CheckAvailability.NOT_NOW
                                    val next = com.jarvis.client.data.SecurityRules
                                        .setupDefault(current, canCheck, alreadyPaired = false)
                                    if (next != current) {
                                        JarvisRuntime.settings.setSecurity(next)
                                        lockSession.lockTurnedOn()
                                        JarvisRuntime.setNotice(
                                            com.jarvis.client.data.SecurityRules.SETUP_LOCK_ON,
                                        )
                                    } else if (!current.appLock) {
                                        JarvisRuntime.setNotice(
                                            com.jarvis.client.data.SecurityRules.SETUP_LOCK_OFF,
                                        )
                                    }
                                }
                                repairing = false
                                pairingHost = JarvisRuntime.settings.host.value
                                // The stream lives in the service, not here:
                                // a backgrounded activity's connection is
                                // suspended within about a minute, which is
                                // exactly how approvals silently stop
                                // arriving.
                                EventService.start(this@MainActivity)
                                if (replacing) {
                                    // The running stream is still talking
                                    // to the old desktop, or retrying the old
                                    // token. Replaced the same way Home's
                                    // Retry does it, so it picks up the new
                                    // address and token now rather than at
                                    // its next backoff.
                                    JarvisRuntime.startStream(force = true)
                                    scope.launch { JarvisRuntime.refreshAll() }
                                }
                                // Picks up whatever face the owner's other
                                // device already chose, the moment there is
                                // somewhere to ask. A no-op, silently, on a
                                // backend without the capability.
                                JarvisRuntime.refreshAppearance()
                                // And the PC's OWN voice choice (2026-11-02).
                                // A reset phone, or a fresh install, holds no
                                // voice of its own and no cached copy: the PC's
                                // `voices/state.json` is the only record, so it
                                // is read the moment there is a link. Without
                                // this the Voices screen and Atlas Live stayed
                                // on "Asking your PC..." (and Live said the
                                // built-in line) until the owner opened
                                // Settings -> Voice, which read as "it forgot
                                // what I changed it to". A read only: it changes
                                // nothing on the PC.
                                JarvisRuntime.refreshCustomVoices()
                            }
                        } finally {
                            // A re-pair that did not connect changes
                            // nothing: the desktop and token that were in
                            // use go back. A typo must never be what
                            // unpairs a phone that was working. The
                            // handshake's own notice stays up to say why.
                            //
                            // In `finally`, and NonCancellable, because this
                            // coroutine dies with the composition: a
                            // rotation mid-handshake used to cancel it
                            // before the put-back ran, leaving the new,
                            // unchecked pair saved and in use - the
                            // opposite of what the re-pair screen promises.
                            //
                            // `oldToken` is empty when it could not be read
                            // (the Keystore is briefly unavailable) - then
                            // there is nothing to restore, and clearing the
                            // new one would unpair the phone outright, so
                            // the new one is left.
                            if (replacing && wrote && !connected) {
                                withContext(NonCancellable + Dispatchers.IO) {
                                    JarvisRuntime.settings.setHost(oldHost)
                                    if (oldToken.isNotEmpty()) JarvisRuntime.tokens.setToken(oldToken)
                                }
                            }
                            // After the put-back, so nothing is sent to an
                            // address that did not answer.
                            JarvisRuntime.pairingNow = false
                            // Only after the put-back: re-enabling Connect
                            // first would let a second tap read the failed
                            // address as the "old" one to restore.
                            if (!connected) busy = false
                        }
                    }
                }
                PairingScreen(
                    onKeyShownChange = { pairingKeyShown = it },
                    initialHost = pairingHost,
                    hasToken = JarvisRuntime.tokens.hasToken(),
                    // What the stored token belongs to; the screen needs it to
                    // refuse a blank field after the address is edited (M11).
                    savedHost = if (replacing) JarvisRuntime.settings.host.value else "",
                    busy = busy,
                    // Brought back by a refusal the stream reported, there may be
                    // no notice yet - so say why the screen appeared. The same
                    // for a saved address off the owner's own networks
                    // (OwnNetwork): it is never used, so the app opens here,
                    // and this sentence is the reason.
                    notice = notice ?: JarvisRuntime.settings.baseProblem()
                        ?: if (tokenRefused) refusedWords else null,
                    // QR-code pairing (docs/PAIRING-DESIGN.md section 7.2): offered
                    // before anything is paired, and when the PC says it has
                    // it - or has not said (a refused key cannot even read
                    // the version, and that is exactly when it is needed).
                    offerCodePairing = !replacing || JarvisRuntime.version.value == null ||
                        JarvisRuntime.can("pairing"),
                    onDeviceKey = pairWith,
                    onPair = pairWith,
                    onOpenReadiness = { nav.go(Screen.CHECKS) },
                    modifier = root,
                    onHostChange = { pairingHost = it },
                    onOpenHelp = { nav.go(Screen.HELP) },
                    onCancel = if (replacing) leaveRepair else null,
                )
                return@JarvisTheme
            }

            // The live activity panel (ui/ActivityPanelView.kt): a small pill in
            // its own row above the screen while Atlas works, and the panel it
            // opens. Opening a card from it is the same path as the waiting line.
            com.jarvis.client.ui.PcDownFrame(paired && !phoneOnlyMode, this@MainActivity) {
            com.jarvis.client.ui.ActivityPanelHost(
                pending = pending,
                onOpenCard = { id ->
                    nav.resetTo(Screen.HOME)
                    focusApproval.value = id
                    scope.launch { JarvisRuntime.refreshPending() }
                },
            ) {
            // A short fade between screens (screens-13), or an instant cut when
            // the owner turned transitions off or the phone asks for less
            // motion. Each screen draws from `screen`, not `nav.current`:
            // during the fade the old and the new screen are both on the glass.
            NavScreens(nav, transitions = look.transitions) { screen ->
                // "Open the card" is drawn OVER this screen (below), so it takes
                // no room from it. What it covers is worked out here, from its
                // own measured height, and handed to the scrollable screens that
                // keep room for it - Settings, whose last card is Devices with
                // "Unpair & clear the token" on it (2026-10-28).
                val waitingLineShown = screen != Screen.HOME && pending.isNotEmpty()
                val waitingLineDp = with(LocalDensity.current) { waitingLinePx.toDp() }
                val settingsBottomReserve =
                    if (waitingLineShown) BottomReserve.forBanner(waitingLineDp.value).dp else 0.dp
                when (screen) {
                    Screen.CHECKS -> {
                        val host by JarvisRuntime.settings.host.collectAsState()
                        // Before pairing, or while re-pairing, the address to judge
                        // is the one being typed, not the saved one: that is the
                        // question the owner came here to ask.
                        val judgedHost = if (!paired || repairing) pairingHost else host
                        // `pending` is a key because the Notifications item reports
                        // how many approvals are currently going unannounced, and
                        // that number moves with the pending list. Without it the
                        // report would be cached from whenever the permission last
                        // changed and quietly go stale.
                        val items = remember(tick, judgedHost, pending) {
                            PlatformReadiness.report(
                                this@MainActivity,
                                judgedHost,
                            )
                        }
                        val wakeWord by voice.wakeWord.collectAsState()
                        val voiceAnswered by voice.answered.collectAsState()
                        val phoneListening by WakeWordService.state.collectAsState()
                        // The desktop's switch went off (from here, the
                        // desktop, or a restart): this phone stops too. The
                        // listener also checks for itself every few minutes.
                        LaunchedEffect(wakeWord) {
                            if (wakeWord == WakeWord.OFF && WakeWordService.state.value.on) {
                                WakeWordService.stop(this@MainActivity)
                            }
                        }
                        // Asked on arrival, because this screen is where someone
                        // goes to find out what is listening, and a stale answer is
                        // the wrong thing to be reassured by.
                        LaunchedEffect(Unit) { voice.refreshStatus() }

                        ReadinessScreen(
                            items = items,
                            onRequestNotifications = {
                                // One helper, one screen: the same Android page the
                                // Settings row ("Notifications from Atlas") opens,
                                // because Android owns the per-kind switches. The
                                // permission prompt stays as the fallback, for a
                                // phone where even that page cannot be opened.
                                val explainFirst = Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
                                    shouldShowRequestPermissionRationale(
                                        Manifest.permission.POST_NOTIFICATIONS,
                                    )
                                if (explainFirst) {
                                    notificationPermission.launch(Manifest.permission.POST_NOTIFICATIONS)
                                } else if (!openAppNotificationSettings()) {
                                    notificationPermission.launch(Manifest.permission.POST_NOTIFICATIONS)
                                }
                            },
                            onRequestBatteryExemption = ::requestBatteryExemption,
                            // Only ever offered in the WARN state, which the row
                            // itself reaches only when the platform gates local
                            // network access at all (LocalNetworkPermission).
                            onRequestLocalNetwork = if (LocalNetworkPermission.required()) {
                                { localNetworkPermission.launch(LocalNetworkPermission.PERMISSION) }
                            } else {
                                null
                            },
                            // The card used to read exactly the same before and
                            // after this tap, so an owner who tapped twice could
                            // not tell the first tap worked (device tour,
                            // 2026-10-09). The note below is the line that
                            // changes, and it names where the real answer shows.
                            onStartService = {
                                EventService.start(this@MainActivity)
                                linkStartNote.value = if (paired) {
                                    "Asked Android to start the link. The Connection card " +
                                        "above says whether your desktop has answered."
                                } else {
                                    "Asked Android to start the link. This phone is not paired " +
                                        "yet, so there is nothing for it to reach."
                                }
                            },
                            onBack = { if (!nav.back()) nav.resetTo(Screen.HOME) },
                            // remember(tick), like `items` above: both of these
                            // are RoleManager binder calls, and unkeyed they ran
                            // on every recomposition of this branch - which
                            // recomposes on link, activity and pending changes.
                            // `tick` is what already drives the permission
                            // re-read, so keying on it keeps the answer as fresh
                            // as every other check on this screen.
                            //
                            // Shown whenever the role is NOT held, not only when
                            // the role also claims to be available: on the
                            // owner's phone that claim is true while the request
                            // itself is refused, and hiding the button there
                            // would hide the only way to the explanation. The
                            // card's own words still say which case it is.
                            onRequestAssistantRole = remember(tick) {
                                if (!PlatformReadiness.assistantRoleHeld(this@MainActivity)) {
                                    { requestAssistantRole() }
                                } else {
                                    null
                                }
                            },
                            onOpenAssistantSettings = ::openAssistantSettings,
                            assistantRoleNote = assistantRoleNote.value,
                            linkStartNote = linkStartNote.value,
                            wakeWord = wakeWord,
                            wakeWordPending = voiceStatus.listening.wakeWordPending,
                            phoneListening = phoneListening,
                            // The switches (turn "hey Atlas" on or off, Listen on
                            // this phone, interrupting, "One moment", the "I heard
                            // you" sound) moved to Settings, Voice, with the other
                            // voice settings (settings audit, 2026-09-30); Checks
                            // keeps the status and this button.
                            onOpenVoiceSettings = {
                                pendingSection = "voice"
                                pendingSectionScreen = Screen.SETTINGS.name
                                nav.go(Screen.SETTINGS)
                            },
                            modifier = root,
                            // The saved host, not the typed one: this card is about
                            // the link that is actually running.
                            connection = ConnectionInfo(
                                host = host,
                                paired = paired,
                                link = link,
                                stale = stale,
                                detail = linkDetail,
                                vpnLine = vpnLine,
                            ),
                            // The same call as Home's Retry, `force` and all - see
                            // the comment on onReconnect in HomeActions below.
                            onReconnect = {
                                EventService.start(this@MainActivity)
                                JarvisRuntime.startStream(force = true)
                                scope.launch { JarvisRuntime.refreshAll() }
                            },
                            onChangeDesktop = if (paired) {
                                {
                                    // Filled in with the saved address, unless a
                                    // re-pair is already under way - then the
                                    // address being typed is kept.
                                    if (!repairing) pairingHost = host
                                    repairing = true
                                    nav.resetTo(Screen.HOME)
                                }
                            } else {
                                null
                            },
                            // "Train my voice". Only once paired: the clips go
                            // to the desktop, so there has to be one.
                            voiceStatus = voiceStatus,
                            voiceAnswered = voiceAnswered,
                            onTrainVoice = if (paired) {
                                { nav.go(Screen.VOICE) }
                            } else {
                                null
                            },
                            // The stricter check's settings and test, and custom
                            // voices: both are the PC's, so only once paired.
                            voiceStrict = voiceStrict,
                            onVoiceCheck = if (paired) {
                                { nav.go(Screen.VOICE_CHECK) }
                            } else {
                                null
                            },
                            onVoices = if (paired) {
                                { nav.go(Screen.VOICES) }
                            } else {
                                null
                            },
                            // Lock and fingerprint (SecurityScreen). On this
                            // phone only; nothing here reaches the desktop.
                            securitySummary = SecurityRules.summary(security),
                            onOpenSecurity = { nav.go(Screen.SECURITY) },
                            // "Check for new versions", and the one place a
                            // failed check is mentioned.
                            update = updateState,
                            updateChecks = updateChecks,
                            onUpdateChecks = { on ->
                                JarvisRuntime.settings.setUpdateChecks(on)
                                if (!on) JarvisRuntime.updates.cleared()
                            },
                            onOpenRelease = ::openReleasePage,
                            // The update download and install (the owner's
                            // request of 2026-10-11; the sha256/size manifest
                            // added 2026-11-13). Download fetches the published
                            // APK, checks it against the manifest CI publishes
                            // beside it AND against its certificate; Install
                            // hands a file that passed BOTH to Android's own
                            // installer, which asks the owner once to allow
                            // installs from Atlas.
                            updateDownload = updateDownload,
                            onDownloadUpdate = {
                                updateScope.launch {
                                    JarvisRuntime.updates.download(this@MainActivity)
                                }
                            },
                            onInstallUpdate = {
                                if (!JarvisRuntime.updates.install(this@MainActivity)) {
                                    JarvisRuntime.setNotice(
                                        "There is nothing verified to install yet. Download it first.",
                                    )
                                }
                            },
                            updateChecking = updateChecking,
                            onCheckUpdate = {
                                updateScope.launch { JarvisRuntime.updates.checkNow() }
                            },
                            // The phone's own Settings screen (ease-of-use
                            // audit row 16, 2026-09-27).
                            onOpenSettings = { nav.go(Screen.SETTINGS) },
                            // "Open connection" / "open updates" by voice or
                            // chat (OpenPlace).
                            initialSection = sectionFor(Screen.CHECKS),
                            onSectionConsumed = sectionConsumed,
                        )
                    }

                    Screen.VOICE -> {
                        val voiceAnswered by voice.answered.collectAsState()
                        // Asked on arrival: the card says whether Atlas knows
                        // the owner's voice, and a stale answer would mislead.
                        LaunchedEffect(Unit) { voice.refreshStatus() }
                        val voiceSent by JarvisRuntime.voiceSent.collectAsState()
                        VoiceTrainingScreen(
                            status = voiceStatus,
                            strict = voiceStrict,
                            answered = voiceAnswered,
                            // Keyed on `link` and `stale`, which are collected
                            // above: actionBlocker() reads the runtime's flows
                            // directly, and that alone subscribes to nothing.
                            linkBlocker = remember(link, stale) { JarvisRuntime.actionBlocker() },
                            sentPlan = voiceSent,
                            record = { stop, onLevel -> voice.recordTrainingClip(stop, onLevel) },
                            sendRound = { plan, index, clips -> JarvisRuntime.sendVoiceRound(plan, index, clips) },
                            cancelRounds = { JarvisRuntime.cancelVoiceRounds() },
                            checkOthers = { clips -> JarvisRuntime.checkVoiceWithSomeoneElse(clips) },
                            proposeThreshold = { value -> JarvisRuntime.proposeVoiceThreshold(value) },
                            clearTraining = { JarvisRuntime.clearVoiceTraining() },
                            onRefresh = { voice.refreshStatus() },
                            onAskMicrophone = {
                                // Never starts a recording on the grant - the
                                // owner taps Record again, the same rule as
                                // the talk button (see micGrantedCallback).
                                micGrantedCallback = null
                                micPermission.launch(Manifest.permission.RECORD_AUDIO)
                            },
                            onBack = { nav.back() },
                            modifier = root,
                        )
                    }

                    Screen.VOICE_CHECK -> {
                        val voiceAnswered by voice.answered.collectAsState()
                        // Asked on arrival: the settings shown must be the
                        // PC's, not an old read.
                        LaunchedEffect(Unit) { voice.refreshStatus() }
                        VoiceCheckScreen(
                            status = voiceStatus,
                            strict = voiceStrict,
                            answered = voiceAnswered,
                            linkBlocker = remember(link, stale) { JarvisRuntime.actionBlocker() },
                            setSetting = { setting, value -> JarvisRuntime.setVoiceSetting(setting, value) },
                            record = { stop, onLevel -> voice.recordTrainingClip(stop, onLevel) },
                            measure = { clips, seconds, condition -> JarvisRuntime.measureVoice(clips, seconds, condition) },
                            onRefresh = { voice.refreshStatus() },
                            onAskMicrophone = {
                                micGrantedCallback = null
                                micPermission.launch(Manifest.permission.RECORD_AUDIO)
                            },
                            onBack = { nav.back() },
                            modifier = root,
                        )
                    }

                    Screen.VOICES -> {
                        val voicesRead by JarvisRuntime.customVoices.collectAsState()
                        val voicesNote by JarvisRuntime.customVoiceNote.collectAsState()
                        LaunchedEffect(Unit) { JarvisRuntime.refreshCustomVoices() }
                        VoicesScreen(
                            read = voicesRead,
                            note = voicesNote,
                            linkBlocker = remember(link, stale) { JarvisRuntime.actionBlocker() },
                            picked = pickedVoiceFile.value,
                            record = { stop, onLevel -> voice.recordTrainingClip(stop, onLevel) },
                            add = { name, clip, words -> JarvisRuntime.addCustomVoice(name, clip, words) },
                            switchTo = { id -> JarvisRuntime.switchCustomVoice(id) },
                            delete = { id -> JarvisRuntime.deleteCustomVoice(id) },
                            setBetter = { on -> JarvisRuntime.setBetterVoice(on) },
                            setSpeed = { id -> JarvisRuntime.setVoiceSpeed(id) },
                            setSpeaker = { id -> JarvisRuntime.setVoiceSpeaker(id) },
                            setMine = { id -> JarvisRuntime.setMyVoice(id) },
                            setFace = { on -> JarvisRuntime.setVoiceFace(on) },
                            answerFaceOffer = { f, use -> JarvisRuntime.answerFaceVoiceOffer(f, use) },
                            setAnimal = { json -> JarvisRuntime.setVoiceAnimal(json) },
                            tryAnimal = { face, name, playing ->
                                JarvisRuntime.voice.tryAnimalVoice(face, name, playing)
                            },
                            hearVoice = { id, label, playing ->
                                JarvisRuntime.hearVoice(id, label, playing)
                            },
                            // Any audio type: the file is checked for being a WAV
                            // once read, and says so plainly when it is not.
                            onPickFile = { pickVoiceFile.launch(arrayOf("audio/*")) },
                            onClearPicked = { pickedVoiceFile.value = null },
                            onRefresh = { JarvisRuntime.refreshCustomVoices() },
                            onDismissNote = { JarvisRuntime.clearCustomVoiceNote() },
                            onAskMicrophone = {
                                micGrantedCallback = null
                                micPermission.launch(Manifest.permission.RECORD_AUDIO)
                            },
                            onBack = {
                                JarvisRuntime.clearCustomVoiceNote()
                                nav.back()
                            },
                            modifier = root,
                        )
                    }

                    Screen.INBOX -> {
                        LaunchedEffect(Unit) { JarvisRuntime.refreshInbox() }
                        InboxScreen(
                            link = link,
                            stale = stale,
                            attention = attention,
                            digest = digest,
                            jobs = jobs,
                            // The cards waiting for OK, from the one list Home's
                            // "N waiting" line and the "Open the card" line use -
                            // not Attention.pending (queued things to be told).
                            pendingCards = pending.size,
                            pastApprovals = pastApprovals,
                            // "Past approvals" (ui/screens/ApprovalsScreen.kt):
                            // the rows moved to their own screen, reachable from
                            // here - the approvals audit of 2026-09-30 found
                            // this list was "only reachable via Inbox", and its
                            // own screen is what lets it hide under "Hide memory
                            // lists and chat history" like the other history
                            // surfaces.
                            onOpenApprovals = { nav.go(Screen.APPROVALS) },
                            onOpenTasks = { nav.go(Screen.TASKS) },
                            onOpenApproval = { id ->
                                // Carries the id now. It used to be dropped, so a
                                // digest row with three approvals waiting took you
                                // to a list and left you to find the right one.
                                nav.resetTo(Screen.HOME)
                                focusApproval.value = id
                                scope.launch { JarvisRuntime.refreshPending() }
                            },
                            onCancelJob = { scope.launch { JarvisRuntime.cancelJob(it) } },
                            onMarkSeen = { scope.launch { JarvisRuntime.markDigestSeen() } },
                            onBack = { nav.back() },
                            modifier = root,
                            read = inboxRead,
                            // A Cancel, mute or Mark read that failed used
                            // to say so only on Home, where nobody was looking.
                            notice = notice,
                            onDismissNotice = { JarvisRuntime.clearNotice() },
                            onRetry = { scope.launch { JarvisRuntime.refreshInbox() } },
                            board = look.taskBoard,
                        )
                    }

                    Screen.TASKS -> {
                        com.jarvis.client.ui.screens.TasksScreen(
                            link = link,
                            stale = stale,
                            activity = activity,
                            notice = notice,
                            onDismissNotice = { JarvisRuntime.clearNotice() },
                            onOpenApprovals = { nav.go(Screen.APPROVALS) },
                            onBack = { nav.back() },
                            modifier = root,
                            privateHidden = privateHidden,
                            onShowPrivate = ::showPrivateLists,
                            showPrivateBusy = ownerCheckBusy.value,
                        )
                    }

                    Screen.APPROVALS -> {
                        // "Past approvals" - read-only (the owner's decision of
                        // 2026-09-27). The screen reads the list itself, when it
                        // opens, when Show confirms and on Refresh, so it fetches
                        // the one list it draws rather than the Inbox's four.
                        // Nothing here decides a card: there is no approve, deny,
                        // cancel, clear or re-open anywhere on it.
                        ApprovalsScreen(
                            link = link,
                            stale = stale,
                            items = pastApprovals,
                            read = inboxRead.activity,
                            fetchedAtMs = inboxRead.fetchedAtMs,
                            refreshing = inboxRead.refreshing,
                            onRead = { scope.launch { JarvisRuntime.refreshPastApprovals() } },
                            notice = notice,
                            onDismissNotice = { JarvisRuntime.clearNotice() },
                            onBack = { nav.back() },
                            modifier = root,
                            privateHidden = privateHidden,
                            onShowPrivate = ::showPrivateLists,
                            showPrivateBusy = ownerCheckBusy.value,
                        )
                    }

                    Screen.BRAIN -> {
                        LaunchedEffect(Unit) { JarvisRuntime.refreshBrain() }
                        BrainScreen(
                            link = link,
                            stale = stale,
                            activity = activity,
                            power = power,
                            status = status,
                            version = version,
                            attention = attention,
                            brain = brain,
                            onRefresh = { scope.launch { JarvisRuntime.refreshBrain() } },
                            onBack = { nav.back() },
                            // The Attention card's own re-read, after a mute or
                            // a change to "Speak up" / "Brief at": one route,
                            // not the dozen refreshBrain probes.
                            onRefreshAttention = { scope.launch { JarvisRuntime.refreshAttention() } },
                            // The mute switch now lives on Brain (the audit of
                            // 2026-11-15): it moved here from the Inbox, which
                            // keeps only the count, so one setting has one home.
                            onSetMuted = { m -> scope.launch { JarvisRuntime.setMuted(m) } },
                            memoryDecideBusyId = memoryDecideBusyId,
                            onDecideMemory = { id, accept ->
                                if (memoryDecideBusyId == null) {
                                    memoryDecideBusyId = id
                                    scope.launch {
                                        JarvisRuntime.decideMemory(id, accept)
                                        memoryDecideBusyId = null
                                    }
                                }
                            },
                            onKeepBothMemory = { id ->
                                if (memoryDecideBusyId == null) {
                                    memoryDecideBusyId = id
                                    scope.launch {
                                        JarvisRuntime.keepBothMemory(id)
                                        memoryDecideBusyId = null
                                    }
                                }
                            },
                            sleepOffer = cachedSleepOffer,
                            sleepOfferBusy = sleepOfferBusy,
                            onSleepTimeAction = { enabled, remind ->
                                if (!sleepOfferBusy) {
                                    val answered = cachedSleepOffer
                                    sleepOfferBusy = true
                                    // Suppressed BEFORE the write, not after: a
                                    // successful setSleepTime() calls
                                    // refreshBrain() internally before it returns,
                                    // and that recomposition has to see the flag
                                    // already set or the LaunchedEffect above
                                    // re-adopts the very offer this click is
                                    // answering, from whatever brain.memory still
                                    // holds. Rolled back below on failure, so a
                                    // network hiccup never costs the owner their
                                    // only way to act on this until tomorrow. It
                                    // is `answering` and not `dismissed` that is
                                    // set here, so a rotation that cancels this
                                    // coroutine cannot leave the offer suppressed
                                    // by a rollback that will never run.
                                    cachedSleepOffer = null
                                    sleepOfferAnswering = true
                                    scope.launch {
                                        val result = JarvisRuntime.setSleepTime(enabled, remind)
                                        sleepOfferBusy = false
                                        sleepOfferAnswering = false
                                        if (result is ApiResult.Ok) {
                                            // Durable: the answer reached the
                                            // desktop, so now it is safe to let it
                                            // survive a rotation. Dated, not just
                                            // true - a fresh offer tomorrow is a
                                            // different question, not the one just
                                            // answered.
                                            sleepOfferDismissedOn = todayLocal()
                                        } else {
                                            cachedSleepOffer = answered
                                        }
                                    }
                                }
                            },
                            onDismissSleepOffer = {
                                cachedSleepOffer = null
                                sleepOfferDismissedOn = todayLocal()
                                // A real answer since 2026-09-25: the PC keeps
                                // the offer quiet for a day, then a week, then
                                // a month (jarvis_backoff.py). Dismissed here
                                // whether or not that reaches the PC.
                                scope.launch { JarvisRuntime.sleepNotNow() }
                            },
                            notice = notice,
                            onDismissNotice = { JarvisRuntime.clearNotice() },
                            models = models,
                            modelsCache = modelsCache,
                            modelBusy = modelBusy,
                            onSwitchModel = { ref ->
                                if (!modelBusy) {
                                    modelBusy = true
                                    scope.launch {
                                        JarvisRuntime.switchModel(ref)
                                        modelBusy = false
                                    }
                                }
                            },
                            onRollbackModel = {
                                if (!modelBusy) {
                                    modelBusy = true
                                    scope.launch {
                                        JarvisRuntime.rollbackModel()
                                        modelBusy = false
                                    }
                                }
                            },
                            onInstallModel = { ref ->
                                if (!modelBusy) {
                                    modelBusy = true
                                    scope.launch {
                                        JarvisRuntime.installModel(ref)
                                        modelBusy = false
                                    }
                                }
                            },
                            memoryAsOf = memoryAsOfResult,
                            memoryAsOfBusy = memoryAsOfBusy,
                            onQueryMemoryAsOf = { epochSeconds ->
                                if (!memoryAsOfBusy) {
                                    memoryAsOfBusy = true
                                    scope.launch {
                                        val result = JarvisRuntime.memoryAsOf(epochSeconds)
                                        // Cleared on a failure too: the plate does not
                                        // print the date, so an earlier date's answer
                                        // left on screen would read as this one's.
                                        memoryAsOfResult = if (result is ApiResult.Ok) result.value else null
                                        memoryAsOfBusy = false
                                    }
                                }
                            },
                            modifier = root,
                            // "Open the card →" after Use or Install: the same path
                            // as Inbox's onOpenApproval. It only opens Home on the
                            // card - approving it is still a deliberate tap there.
                            onOpenApprovals = { id ->
                                nav.resetTo(Screen.HOME)
                                if (id != null) focusApproval.value = id
                                scope.launch { JarvisRuntime.refreshPending() }
                            },
                            // backend/power-mode.patch: Active / Quiet / Standby.
                            onSetPower = { mode -> scope.launch { JarvisRuntime.setPower(mode) } },
                            // backend/second-card.patch: one switch at a time.
                            // ON raises a card and turns nothing on; the plate
                            // shows what the PC reports afterwards.
                            secondCard = secondCard,
                            secondCardBusy = secondCardBusy,
                            secondCardNotice = secondCardNotice,
                            onSetSecondCard = { feature, enabled ->
                                if (secondCardBusy == null) {
                                    secondCardBusy = feature
                                    secondCardNotice = null
                                    scope.launch {
                                        try {
                                            secondCardNotice = JarvisRuntime.setSecondCard(feature, enabled)
                                        } finally {
                                            secondCardBusy = null
                                        }
                                    }
                                }
                            },
                            // A third graphics card (2026-09-28): moving a
                            // switch onto it, or off. Marked busy the same
                            // way as onSetSecondCard, under SecondCard.THIRD
                            // rather than a feature id - there is no single
                            // switch this request is about.
                            onSetThirdCard = { assign ->
                                if (secondCardBusy == null) {
                                    secondCardBusy = SecondCard.THIRD
                                    secondCardNotice = null
                                    scope.launch {
                                        try {
                                            secondCardNotice = JarvisRuntime.setThirdCard(assign)
                                        } finally {
                                            secondCardBusy = null
                                        }
                                    }
                                }
                            },
                            // "Everyday chat runs on" (2026-10-05): pinning
                            // everyday chat to one card, or going back to
                            // leaving it to Ollama. Marked busy under
                            // SecondCard.CHAT_CARD, the same way onSetThirdCard
                            // uses SecondCard.THIRD - there is no single switch
                            // this request is about.
                            onSetChatCard = { action, card ->
                                if (secondCardBusy == null) {
                                    secondCardBusy = SecondCard.CHAT_CARD
                                    secondCardNotice = null
                                    scope.launch {
                                        try {
                                            secondCardNotice = JarvisRuntime.setChatCard(action, card)
                                        } finally {
                                            secondCardBusy = null
                                        }
                                    }
                                }
                            },
                            // "When to suggest the bigger model" (2026-09-27):
                            // no card either way, so this only ever re-reads
                            // the plate afterwards - never touches approvals.
                            onSetSecondCardSuggest = { signal, enabled ->
                                if (secondCardBusy == null) {
                                    secondCardBusy = signal
                                    secondCardNotice = null
                                    scope.launch {
                                        try {
                                            secondCardNotice =
                                                JarvisRuntime.setSecondCardSuggest(signal, enabled)
                                        } finally {
                                            secondCardBusy = null
                                        }
                                    }
                                }
                            },
                            onRecheckSecondCard = {
                                if (secondCardBusy == null) {
                                    secondCardBusy = ""
                                    scope.launch {
                                        try {
                                            JarvisRuntime.refreshSecondCard()
                                        } finally {
                                            secondCardBusy = null
                                        }
                                    }
                                }
                            },
                            // Security's "Hide memory lists and chat history": hidden until
                            // Show is confirmed, and hidden again whenever the
                            // app would lock again.
                            privateHidden = privateHidden,
                            onShowPrivate = ::showPrivateLists,
                            showPrivateBusy = ownerCheckBusy.value,
                            // Chat history on the PC (docs/JARVIS-API.md
                            // section 18): its own screen, opened from here.
                            onOpenHistory = { nav.go(Screen.HISTORY) },
                            // The phone's own Settings screen (ease-of-use
                            // audit row 16, 2026-09-27), where the old
                            // "Settings" group moved to.
                            onOpenSettings = { nav.go(Screen.SETTINGS) },
                            // "Everything Atlas can do" (docs/FEATURES-LIST-
                            // DESIGN.md, the owner's request of 2026-10-08):
                            // its own read-only screen, opened from the row
                            // beside Tutorials.
                            onOpenFeatures = { nav.go(Screen.FEATURES) },
                            onOpenStories = { nav.go(Screen.STORY) },
                            // "Open the morning briefing", "hardware", ... by
                            // voice or chat (OpenPlace).
                            initialSection = sectionFor(Screen.BRAIN),
                            onSectionConsumed = sectionConsumed,
                            // "3 hidden - Show" at the bottom of Brain: Settings, at the
                            // "Show or hide menus" list.
                            onOpenMenuList = {
                                pendingSection = "menu-visibility"
                                pendingSectionScreen = Screen.SETTINGS.name
                                nav.go(Screen.SETTINGS)
                            },
                            // "Atlas Calendar" (the owner's ask of 2026-10-29):
                            // the row beside Coming up opens the calendar screen.
                            onOpenCalendar = { nav.go(Screen.CALENDAR) },
                            // "Benchmark choices" (2026-12-16): the sentence
                            // goes in the chat box and Home opens, the same as
                            // Reminders' "Help with this". Nothing is sent.
                            onBenchInChat = { words ->
                                draftPasted = false
                                draftCoached = false
                                draft = words
                                nav.resetTo(Screen.HOME)
                            },
                        )
                    }

                    // "Just this phone": History is the phone's own saved chats.
                    Screen.HISTORY -> if (phoneOnlyMode) com.jarvis.client.ui.screens.PhoneChatsScreen(
                        onBack = { nav.back() },
                        modifier = root,
                        privateHidden = privateHidden,
                        onShowPrivate = ::showPrivateLists,
                        showPrivateBusy = ownerCheckBusy.value,
                    ) else HistoryScreen(
                        // Privacy's "Chat history" lands on the switch.
                        initialSection = sectionFor(Screen.HISTORY),
                        onSectionConsumed = sectionConsumed,
                        // Only turning the switch ON waits for this - rule 4.
                        canAct = link == LinkState.CONNECTED && !stale,
                        onBack = { nav.back() },
                        // "New chat" on History: exactly what Home's New
                        // conversation and the idle timer do - a new
                        // conversation on the phone, no route and no request.
                        // Home is where the box is, so go there.
                        onNewChat = {
                            chat.newConversationSaid()
                            nav.resetTo(Screen.HOME)
                        },
                        // "Pinned" in History's own header (moved there from the
                        // More menu, the owner's choice of 2026-10-30): the same
                        // PinnedScreen one tap away, not a copy of it.
                        onOpenPins = { nav.go(Screen.PINS) },
                        // "Needs input": carry that chat on, then send the owner's
                        // answer as typed words. It approves nothing.
                        onAnswerNeedsInput = { id, words ->
                            JarvisRuntime.continueChat(id).also { why ->
                                if (why == null) {
                                    nav.resetTo(Screen.HOME)
                                    scope.launch { chat.pickAnswerButton(words) }
                                }
                            }
                        },
                        // "Hide memory lists and chat history" hides the conversations too.
                        privateHidden = privateHidden,
                        onShowPrivate = ::showPrivateLists,
                        showPrivateBusy = ownerCheckBusy.value,
                        // An incognito or cloud branch (section 18.12): Home takes
                        // it over. A cloud branch only fills the box; nothing is sent.
                        onBranch = { mode, got ->
                            val cloud = mode == com.jarvis.client.net.ChatBranch.CLOUD
                            val why = if (cloud && draft.isNotBlank()) {
                                com.jarvis.client.net.ChatBranch.BOX_BUSY
                            } else {
                                JarvisRuntime.openBranch(mode, got)
                            }
                            if (why == null) {
                                if (cloud) {
                                    draft = got.text
                                    // Copied words are never learned as typed ones.
                                    draftPasted = true
                                    draftCoached = false
                                }
                                nav.resetTo(Screen.HOME)
                            }
                            why
                        },
                        // "Continue this chat" (the owner's decision,
                        // 2026-09-28): Home carries it on, and says so.
                        onContinue = { id ->
                            JarvisRuntime.continueChat(id).also { why ->
                                if (why == null) {
                                    nav.resetTo(Screen.HOME)
                                }
                            }
                        },
                        // "Forget a time frame…" at the top of History: the
                        // Brain's plate, as "forget what you learned last
                        // week" opens it (OpenPlace).
                        onOpenForgetRange = {
                            JarvisRuntime.menus.showForVisit("brain.history.forget-range")
                            pendingSection = "forget-range"
                            pendingSectionScreen = Screen.BRAIN.name
                            nav.go(Screen.BRAIN)
                        },
                        // "Tap the chat to file it under Home."
                        fileUnder = filingTag?.let { com.jarvis.client.net.ChatTags.FileUnder(it, filingQuery) },
                        onFileUnderDone = {
                            filingTag = null
                            filingQuery = ""
                        },
                        // "Open chat" from a pinned message (the owner's
                        // request of 2026-10-27): open THAT conversation rather
                        // than the list. Consumed once, so a later visit is a
                        // normal one.
                        openChatId = historyOpenChat,
                        openChatTurn = historyOpenTurn,
                        onOpenChatDone = { historyOpenChat = null },
                        onOpenTurnDone = { historyOpenTurn = null },
                        // A pin or unpin in an opened chat: the list is read
                        // again, so Home and the Pinned list agree with it.
                        onPinsChanged = { scope.launch { readPcPins() } },
                        modifier = root,
                    )

                    // "Pinned messages" (the owner's request of 2026-10-27).
                    // Read-only apart from Unpin, which is a local edit; "Open
                    // chat" goes through History's own read. "Hide memory lists
                    // and chat history" is the same guard History uses.
                    Screen.SCREENSHOTS -> com.jarvis.client.ui.screens.ScreenshotsScreen(
                        onBack = { nav.back() },
                        modifier = root,
                        privateHidden = privateHidden,
                        onShowPrivate = ::showPrivateLists,
                        showPrivateBusy = ownerCheckBusy.value,
                    )

                    Screen.PINS -> com.jarvis.client.ui.screens.PinnedScreen(
                        pins = pinnedMessages.value,
                        pcPins = pcPins.value,
                        canAct = link == LinkState.CONNECTED && !stale,
                        onUnpinPc = { pin ->
                            scope.launch {
                                val r = JarvisRuntime.pinMessage(pin.chatId, false, idx = pin.idx)
                                JarvisRuntime.setNotice(r.said)
                                readPcPins()
                            }
                        },
                        onOpenPcPin = { pin ->
                            historyOpenChat = pin.chatId
                            historyOpenTurn = pin.idx
                            nav.go(Screen.HISTORY)
                        },
                        onUnpin = { key ->
                            val next = com.jarvis.client.data.ChatPins.unpin(pinnedMessages.value, key)
                            if (next !== pinnedMessages.value) {
                                pinnedMessages.value = next
                                pinStore.save(next, savedHost)
                            }
                        },
                        onOpenChat = { id ->
                            historyOpenChat = id
                            nav.go(Screen.HISTORY)
                        },
                        onBack = { nav.back() },
                        modifier = root,
                        privateHidden = privateHidden,
                        onShowPrivate = ::showPrivateLists,
                        showPrivateBusy = ownerCheckBusy.value,
                    )

                    // "Atlas Calendar" (the owner's ask of 2026-10-29): the month
                    // grid, the selected day's list and the add/edit sheet
                    // (CalendarPlate.kt, JARVIS-API section 163). A title is the
                    // owner's own words, so "Hide memory lists and chat history"
                    // hides them exactly as it hides a reminder's; the writes are
                    // held on a stale link by JarvisRuntime itself, and `canAct`
                    // here only decides whether the buttons are offered.
                    Screen.CALENDAR -> com.jarvis.client.ui.screens.CalendarScreen(
                        canAct = link == LinkState.CONNECTED && !stale,
                        privateHidden = privateHidden,
                        modifier = root,
                        onBack = { nav.back() },
                        onOpenSettings = {
                            pendingSection = "calendar"
                            pendingSectionScreen = Screen.SETTINGS.name
                            nav.go(Screen.SETTINGS)
                        },
                    )

                    // "Reminders" (the owner's ask of 2026-11-02): the phone's
                    // own screen for the reminders, with the "Daily to-do list"
                    // inside it, instead of a jump into Brain's Coming up plate
                    // (which stays exactly where it was). It reads the ONE
                    // scheduler route Coming up reads and writes through the
                    // scheduler's own two doors, so `canAct` here only decides
                    // whether the buttons are offered - JarvisRuntime holds each
                    // write on a stale link itself, and nothing on this screen
                    // raises or answers an approval card.
                    Screen.REMINDERS -> com.jarvis.client.ui.screens.RemindersScreen(
                        canAct = link == LinkState.CONNECTED && !stale,
                        privateHidden = privateHidden,
                        showPrivateBusy = ownerCheckBusy.value,
                        onShowPrivate = ::showPrivateLists,
                        onBack = { nav.back() },
                        // "Help with this" (2026-12-02): the item's words go in
                        // the chat box and Home opens. Nothing is sent.
                        onHelp = { words ->
                            draftPasted = false
                            draftCoached = false
                            draft = words
                            nav.resetTo(Screen.HOME)
                        },
                        onOpenCalendar = { nav.go(Screen.CALENDAR) },
                        askedTab = sectionFor(Screen.REMINDERS),
                        onAskedTabShown = sectionConsumed,
                        modifier = root,
                    )

                    // "Local AI" (2026-11-13): a small GGUF model running on THIS
                    // PHONE, with no PC and no internet. Reached from Home's More
                    // menu; the screen's own switch ships OFF and its engine is
                    // created inside its Load tap, so opening this screen starts
                    // nothing and sends nothing. No route, no permission, no
                    // approval card - and no desktop counterpart on purpose
                    // (docs/ARCHITECTURE.md section 8).
                    Screen.LOCAL_AI -> com.jarvis.client.localai.LocalAiScreen(
                        onBack = { nav.back() },
                        ownerCheck = { then, stopped ->
                            ownerCheck(
                                title = "Send chat to the cloud first",
                                method = currentSecurity().method,
                                whatStays = "The cloud setting stays as it was",
                                onStop = stopped,
                                then = then,
                            )
                        },
                        modifier = root,
                        privateHidden = privateHidden,
                        onShowPrivate = ::showPrivateLists,
                        showPrivateBusy = ownerCheckBusy.value,
                    )

                    // "Edit HUD" (2026-11-02): the phone's own editor for what
                    // its Home screen shows - the four sections, the five
                    // read-only built-in arrangements, the owner's copies and
                    // the layout's JSON. Reached from Settings' "Home screen"
                    // row, and from nowhere else: the editor is a settings
                    // screen, not a second Home.
                    //
                    // It takes no `canAct`, no `stale` and no `paired`: a
                    // layout is a display preference stored on THIS phone, it
                    // sends nothing to the PC, and it raises no approval card
                    // (docs/ARCHITECTURE.md section 8). `Done` is the one write
                    // (`MenuPrefs.saveLayout`); a phone with no desktop can
                    // arrange its Home screen.
                    Screen.EDIT_HUD -> com.jarvis.client.ui.screens.EditHudScreen(
                        onBack = { nav.back() },
                        modifier = root,
                    )

                    Screen.PHONE_CAN -> com.jarvis.client.ui.screens.PhoneCanScreen(
                        onBack = { nav.back() },
                        onOpenLocalAi = { nav.go(Screen.LOCAL_AI) },
                        onOpenMyDay = { nav.go(Screen.MY_DAY) },
                        onOpenHowYouLike = { nav.go(Screen.HOW_YOU_LIKE) },
                        onOpenChecks = { nav.go(Screen.CHECKS) },
                        modifier = root,
                    )

                    Screen.HOW_YOU_LIKE -> com.jarvis.client.ui.screens.HowYouLikeScreen(
                        onBack = { nav.back() },
                        onOpenLocalAi = { nav.go(Screen.LOCAL_AI) },
                        onOpenHomeScreen = { nav.go(Screen.EDIT_HUD) },
                        onOpenSecurity = { nav.go(Screen.SECURITY) },
                        modifier = root,
                    )

                    Screen.MY_DAY -> com.jarvis.client.ui.screens.MyDayScreen(
                        onBack = { nav.back() },
                        modifier = root,
                    )

                    Screen.LIVE -> com.jarvis.client.ui.screens.LiveScreen(
                        memoryHidden = privateHidden,
                        onBack = { nav.back() },
                        // "Show the card": the cards are on Home. Back comes
                        // back to Live (the review's C7: it reset the stack).
                        //
                        // Field test 2026-12-18, finding 7: it used to be only
                        // `nav.go(Screen.HOME)`, with no card picked and no
                        // re-read, so over a weak link Home showed the list it
                        // had before the card was raised - no Approve, no
                        // Deny. Now it re-reads the cards and scrolls to the
                        // newest, the same path the activity panel's "Open
                        // the card" takes; Back still comes back to Live.
                        onOpenCards = {
                            nav.go(Screen.HOME)
                            focusApproval.value = pending.lastOrNull()?.id
                            scope.launch {
                                JarvisRuntime.refreshPending()
                                if (focusApproval.value == null) {
                                    focusApproval.value = JarvisRuntime.pending.value.lastOrNull()?.id
                                }
                            }
                        },
                        // "Atlas Live didn't start: it needs your voice
                        // trained first - Settings, then Train my voice."
                        onTrainVoice = { nav.go(Screen.VOICE) },
                        // "Live settings" (2026-12-14): Settings at Atlas Live's
                        // own section (the owner's "2b"). That row is always
                        // drawn - it has no menu to hide it - so nothing needs
                        // showing for the visit; back comes back to Live.
                        onOpenLiveSettings = {
                            pendingSection = "live"
                            pendingSectionScreen = Screen.SETTINGS.name
                            nav.go(Screen.SETTINGS)
                        },
                        // The face the owner asked for on 2026-10-13 ("when i
                        // start jarvis live, i dont see the face of jarvis ...
                        // should be the largest part of my phone screen").
                        // Every value is the one Home hands FaceView, so the
                        // two screens draw the same face - and since 2026-10-30
                        // it is the ONE holder built above, shared with the
                        // picture-in-picture window rather than built twice.
                        face = faceHolder,
                        // "Talk about this in Live": held here until Send.
                        shared = liveSharedHeld,
                        onDropShared = { liveSharedHeld = null },
                        // Keeps Live's buttons above the "Open the card" line.
                        bottomReserve = settingsBottomReserve,
                        // LM-3A: the microphone is checked every time the card
                        // opens and on return from Android's settings; the card
                        // draws the sentence and its two buttons, and never
                        // starts Live on a grant.
                        onCheckPermission = ::refreshLiveMicBlocked,
                        onAskLiveMicrophone = {
                            liveMicAsked = true
                            liveMicPermission.launch(Manifest.permission.RECORD_AUDIO)
                        },
                        onOpenAppPermissionSettings = { openAppPermissionSettings() },
                        modifier = root,
                    )

                    Screen.STORY -> com.jarvis.client.ui.screens.StoryScreen(
                        canAct = link == LinkState.CONNECTED && !stale,
                        privateHidden = privateHidden,
                        showPrivateBusy = ownerCheckBusy.value,
                        onShowPrivate = ::showPrivateLists,
                        onBack = { nav.back() },
                        modifier = root,
                    )

                    Screen.HANDOFF -> com.jarvis.client.ui.screens.HandoffScreen(
                        onBack = { nav.back() },
                        modifier = root,
                    )

                    Screen.HELP -> com.jarvis.client.ui.screens.HelpScreen(
                        onBack = { nav.back() },
                        linkWord = when (link) {
                            com.jarvis.client.LinkState.CONNECTED -> "Connected"
                            com.jarvis.client.LinkState.RECONNECTING -> "Reconnecting"
                            com.jarvis.client.LinkState.OFFLINE -> "Not connected"
                        },
                        onOpen = { row ->
                            val screen = row.screen
                            if (screen != null) {
                                com.jarvis.client.ui.MenuPlaces.menuFor(screen.name, row.section)
                                    ?.let { JarvisRuntime.menus.showForVisit(it) }
                                pendingSection = row.section
                                pendingSectionScreen = screen.name
                                nav.go(screen)
                            }
                        },
                        paired = paired,
                        onOpenFeatures = { nav.go(Screen.FEATURES) },
                        onOpenFaq = { nav.go(Screen.FAQ) },
                        modifier = root,
                    )

                    Screen.FAQ -> FaqScreen(
                        onBack = { nav.back() },
                        modifier = root,
                        // "Open about" by voice or chat (OpenPlace).
                        initialSection = sectionFor(Screen.FAQ),
                        onSectionConsumed = sectionConsumed,
                        // Find moved out of Home's status line and into Help
                        // (the owner's ask of 2026-10-25). Harmless when
                        // unpaired, and deliberately still shown there: Help
                        // is one of the screens reachable BEFORE pairing
                        // (2093's exemption list), while Find is not - so the
                        // row is only offered when this phone could reach it,
                        // instead of opening the pairing screen over it.
                        onOpenFind = if (paired) ({ nav.go(Screen.FIND) }) else null,
                    )

                    // "Everything Atlas can do" (docs/FEATURES-LIST-DESIGN.md,
                    // the owner's request of 2026-10-08): every feature, in
                    // plain words, read from this app's own copy of
                    // features/features.json. Read-only, no card, no request to
                    // the PC.
                    Screen.MODES -> com.jarvis.client.ui.screens.ModesScreen(
                        onBack = { nav.back() },
                        canAct = link == LinkState.CONNECTED && !stale,
                        modifier = root,
                    )

                    Screen.FEATURES -> FeaturesScreen(
                        onBack = { nav.back() },
                        onOpenMake = { nav.go(Screen.MAKE) },
                        modifier = root,
                    )

                    Screen.PRIVACY -> com.jarvis.client.ui.screens.PrivacyScreen(
                        onBack = { nav.back() },
                        // The same road "open <a place>" takes: a section the
                        // owner hid is shown for this visit only.
                        onOpen = { row ->
                            com.jarvis.client.ui.MenuPlaces.menuFor(row.screen.name, row.section)
                                ?.let { JarvisRuntime.menus.showForVisit(it) }
                            pendingSection = row.section
                            pendingSectionScreen = row.screen.name
                            nav.go(row.screen)
                        },
                        modifier = root,
                    )

                    // "Make your own" (the owner's ask, 2026-12-27). Its one
                    // button puts a sentence in the chat box, unsent, the same
                    // way "Ask Atlas about this" does.
                    Screen.MAKE -> com.jarvis.client.ui.screens.MakeScreen(
                        onBack = { nav.back() },
                        onUse = { JarvisRuntime.askInChat.value = it },
                        modifier = root,
                    )

                    // "Find anything" (ui/screens/FindScreen.kt; the parity
                    // audit of 2026-10-10, gap 8): the typed search over every
                    // place in the app, opened from the Find row inside Help
                    // since 2026-10-25 (it used to be on Home's status line).
                    // It navigates and does nothing else.
                    Screen.FIND -> com.jarvis.client.ui.screens.FindScreen(
                        // The two hiding rules, read the same way the screens
                        // read them: what "Show or hide menus" hides, and the
                        // memory lists and chat history while that switch is on.
                        menus = com.jarvis.client.JarvisRuntime.menus.view.collectAsState().value,
                        privateHidden = privateHidden,
                        onOpen = { row ->
                            // The same one-time scroll "open <a place>" by voice
                            // uses (OpenPlace, above). Deliberately NOT
                            // `menus.showForVisit`: a hidden menu is never in a
                            // result, so finding something can never un-hide it.
                            pendingSection = row.section
                            pendingSectionScreen = row.screen.name
                            nav.go(row.screen)
                        },
                        onOpenHistory = { nav.go(Screen.HISTORY) },
                        onOpenBrain = { nav.go(Screen.BRAIN) },
                        searchMine = if (phoneOnlyMode) {
                            null
                        } else {
                            { words, deep, days ->
                                com.jarvis.client.JarvisRuntime.findMyStuff(words, deep, days, privateHidden)
                            }
                        },
                        onBack = { nav.back() },
                        modifier = root,
                    )

                    Screen.SECURITY -> {
                        // Asked again on every visit and every change, so the
                        // "no screen lock" warning follows the phone's own
                        // settings. A cheap system call.
                        val availability = remember(tick, security) {
                            BiometricGate.availability(this@MainActivity, security.method)
                        }
                        SecurityScreen(
                            security = security,
                            availability = availability,
                            onChange = ::changeSecurity,
                            onChangeOwnLock = ::changeOwnLock,
                            onOpenLockSettings = ::openLockSettings,
                            onBack = {
                                securityNotice.value = null
                                nav.back()
                            },
                            busy = ownerCheckBusy.value,
                            notice = securityNotice.value,
                            onDismissNotice = { securityNotice.value = null },
                            modifier = root,
                            initialSection = sectionFor(Screen.SECURITY),
                            onSectionConsumed = sectionConsumed,
                        )
                    }

                    Screen.SETTINGS -> SettingsScreen(
                        link = link,
                        stale = stale,
                        onBack = { nav.back() },
                        modifier = root,
                        // "File from your PC" (2026-10-31, docs/JARVIS-API.md
                        // section 172) is the one Settings row that draws the
                        // owner's own file names, so it gets the same
                        // hidden-lists state the Brain's plates do: while it is
                        // on, no name is asked for or shown.
                        onRequestAssistantRole = { requestAssistantRole() },
                        onOpenAssistantSettings = ::openAssistantSettings,
                        assistantRoleNote = assistantRoleNote.value,
                        privateHidden = privateHidden,
                        // "Phone settings backup" (2026-11-13, the copy-over
                        // wave): this phone's OWN settings, sealed into one
                        // password-locked file. The pickers are this
                        // Activity's; the plate collects the password and
                        // draws the one result sentence.
                        backupLine = phoneBackupLine.value,
                        backupLineIsWarning = phoneBackupLineIsWarning.value,
                        backupBusy = phoneBackupBusy.value,
                        onSavePhoneBackup = { password ->
                            phoneBackupLine.value = null
                            phoneBackupPassword.value = password
                            createPhoneBackup.launch(SettingsBackup.SUGGESTED_FILE_NAME)
                        },
                        onRestorePhoneBackup = { password ->
                            phoneBackupLine.value = null
                            phoneBackupPassword.value = password
                            openPhoneBackup.launch(arrayOf("*/*"))
                        },
                        // Room under the last card for the fixed "Needs your
                        // OK" line, which is drawn over this screen and used to
                        // sit on top of Devices' "Unpair & clear the token" at
                        // max scroll (2026-10-28). Zero when no card is waiting.
                        bottomReserve = settingsBottomReserve,
                        initialSection = sectionFor(Screen.SETTINGS),
                        // Bug audit 2026-09-27, finding #4: cleared once the
                        // screen has scrolled to it (or found no row for
                        // it), so a later manual visit to Settings does not
                        // scroll anywhere on its own.
                        onSectionConsumed = sectionConsumed,
                        // "Pair with your PC" in Settings, Devices (2026-10-28):
                        // the same two lines "Platform checks" already runs for
                        // its "Change desktop or token" button, so there is ONE
                        // definition of how re-pairing starts. It is offered
                        // whether or not this phone is paired: when it is not,
                        // the pairing screen is already what the app shows, and
                        // this simply leaves Settings for it.
                        //
                        // The saved address is filled in unless a re-pair is
                        // already under way, exactly as on Platform checks -
                        // otherwise a half-typed address would be thrown away.
                        // `resetTo`, not `go`: Back must not walk into a
                        // Settings screen the pairing flow has already left.
                        onPairWithPc = {
                            if (!repairing) pairingHost = JarvisRuntime.settings.host.value
                            repairing = true
                            nav.resetTo(Screen.HOME)
                        },
                        // Picture mode's button to the Looking at your screen
                        // switch, which is on the Security screen.
                        onOpenLookSwitch = {
                            pendingSection = "look"
                            pendingSectionScreen = Screen.SECURITY.name
                            nav.go(Screen.SECURITY)
                        },
                        // The Settings search box's "not in Settings" rows
                        // (2026-11-02): the owner typed "presets" there and
                        // nothing came up, because the nine focus presets are
                        // drawn inside the Brain's Hardware plate. The row says
                        // so and this opens that plate - the same one-time
                        // section scroll the Find box uses (Screen.FIND,
                        // below), and no new route: the place comes from
                        // SettingsSearch.elsewhereTarget, which is
                        // FindAnything's own table of where each menu really
                        // opens.
                        onOpenElsewhere = { entry ->
                            SettingsSearch.elsewhereTarget(entry)?.let { (screen, section) ->
                                pendingSection = section
                                pendingSectionScreen = screen.name
                                nav.go(screen)
                            }
                        },
                        // The "hey Atlas" switches, moved here from Platform
                        // checks (settings audit 2026-09-30): they need a
                        // desktop, so only once paired.
                        voiceSwitches = if (paired) {
                            { VoiceSwitches() }
                        } else {
                            null
                        },
                        // Same three ternaries as Screen.CHECKS above: null
                        // until this phone is paired.
                        onTrainVoice = if (paired) {
                            { nav.go(Screen.VOICE) }
                        } else {
                            null
                        },
                        onVoiceCheck = if (paired) {
                            { nav.go(Screen.VOICE_CHECK) }
                        } else {
                            null
                        },
                        onVoices = if (paired) {
                            { nav.go(Screen.VOICES) }
                        } else {
                            null
                        },
                        securitySummary = SecurityRules.summary(security),
                        onOpenSecurity = { nav.go(Screen.SECURITY) },
                        onOpenScreenshots = { nav.go(Screen.SCREENSHOTS) },
                        onOpenFaceStudio = { nav.go(Screen.FACE_STUDIO) },
                        onOpenAppearance = if (paired || phoneOnlyMode) {
                            { nav.go(Screen.APPEARANCE) }
                        } else {
                            null
                        },
                        // "Home screen" (2026-11-02; the owner's words: "add
                        // building the real editor to the queue"): the phone's
                        // own Edit HUD. Never null and never `paired`-gated,
                        // unlike the three above it: the layout is stored on
                        // THIS phone, it sends nothing to the PC, and it raises
                        // no approval card - a display preference, the same
                        // class as the theme. A phone with no desktop still has
                        // a Home screen to arrange.
                        onOpenEditHud = { nav.go(Screen.EDIT_HUD) },
                        // The phone-only screens (2026-12-27). My day stays
                        // reachable after a PC is added while it holds anything,
                        // so its reminders can still be seen and deleted.
                        onOpenPhoneCan = if (phoneOnlyMode) ({ nav.go(Screen.PHONE_CAN) }) else null,
                        onOpenHowYouLike = if (phoneOnlyMode) ({ nav.go(Screen.HOW_YOU_LIKE) }) else null,
                        onOpenMyDay = if (phoneOnlyMode ||
                            com.jarvis.client.offline.MyDayAndroid.book(this@MainActivity).data() !=
                            com.jarvis.client.offline.MyDay.Data()
                        ) {
                            { nav.go(Screen.MY_DAY) }
                        } else {
                            null
                        },
                        // "Send a file from your phone" and "Bring in a Notion
                        // export", on the Folders row (the owner's ask of
                        // 2026-11-05; any file type joined the first door on
                        // 2026-11-13, photos joined it as plain file copies,
                        // and SEVERAL files at once joined it on 2026-11-23).
                        // The folder, or the vault, was chosen on that row one
                        // tap earlier from the PC's own lists; these only open
                        // the system picker and hand each URI's stream to the
                        // runtime. Nothing is copied, and a pick that is too
                        // big is refused before a byte is read.
                        onSendDocument = { path ->
                            sendDocumentInto.value = path
                            pickSendDocuments.launch(AttachFile.SEND_FILE_MIME_TYPES)
                        },
                        onPickNotionZip = { vault ->
                            notionVaultId.value = vault
                            pickNotionZip.launch(
                                arrayOf("application/zip", "application/octet-stream"),
                            )
                        },
                        floatingAvatar = floatingAvatar,
                        onFloatingAvatarChange = { JarvisRuntime.settings.setFloatingAvatar(it) },
                        // "Picture-in-picture" (2026-10-30, docs/PIP-DESIGN.md):
                        // its own row under Floating Atlas, saved on this phone
                        // only. `App()` above draws the window from the same
                        // setting, so this row is the one place it is changed.
                        pipMode = pipMode,
                        onPipModeChange = { JarvisRuntime.settings.setPipMode(it) },
                        overlayGranted = remember(tick) {
                            Settings.canDrawOverlays(this@MainActivity)
                        },
                        onRequestOverlay = ::requestOverlayPermission,
                        notificationAccessGranted = remember(tick) {
                            NotificationManagerCompat.getEnabledListenerPackages(this@MainActivity)
                                .contains(packageName)
                        },
                        onOpenNotificationAccess = ::openNotificationAccessSettings,
                        // "Notifications from Atlas" (the owner's decision of
                        // 2026-10-09; SettingsScreen.kt's "jarvis-notify" row):
                        // Android's own per-app notification screen, where this
                        // phone's per-kind switches really are.
                        onOpenNotificationSettings = { openAppNotificationSettings() },
                        quickTiles = quickTiles,
                        onQuickTileChange = { slot, action ->
                            JarvisRuntime.settings.setQuickTile(slot, action)
                        },
                        // "A new conversation starts after ..." (Settings, this
                        // phone only; data/ClientSettings.kt): one tap sets it,
                        // no card and no request - the PC serves no route for it.
                        idleNewChoice = idleNewChoice,
                        onIdleNewChoiceChange = { JarvisRuntime.settings.setIdleNewChoice(it) },
                        // "Screen refresh rate" (2026-10-09): the PANEL's rate
                        // while Atlas is on screen. Saved on this phone only.
                        // Picking asks the panel for it there and then and reads
                        // back what actually happened, so a refused request is
                        // never left looking like it worked. This is NOT the
                        // face editor's Frame rate (faceTuning above, on the
                        // Appearance screen): that one is how often the animal is
                        // DRAWN; see data/ScreenRate.kt for why they must never
                        // be merged.
                        screenRate = screenRate,
                        screenRates = screenRates,
                        screenPanelHz = screenPanelHz,
                        screenRateNote = screenRateNote,
                        screenRateChecked = screenRateChecked,
                        onScreenRateChange = { hz ->
                            appearance.setScreenRate(hz)
                            DisplayRate.setChosenHz(hz)
                            DisplayRate.applyChosen(this@MainActivity, window.peekDecorView())
                        },
                        onScreenRateRecheck = {
                            DisplayRate.readBack(this@MainActivity)
                        },
                    )

                    Screen.FACE_STUDIO -> com.jarvis.client.ui.screens.FaceStudioScreen(
                        face = face,
                        bindings = bindings,
                        glow = chrome.postScale * look.glow,
                        calmMotion = calmMotion,
                        stillMotion = stillAnimal,
                        onPickFace = {
                            appearance.setFace(it.id)
                            scope.launch {
                                JarvisRuntime.pushAppearance()
                                JarvisRuntime.refreshCustomVoices()
                            }
                        },
                        onOpenColours = { nav.go(Screen.APPEARANCE) },
                        onBack = { nav.back() },
                        modifier = root,
                        faceVoiceOffer = {
                            FaceVoiceOfferFromPc(linkBlocker = remember(link, stale) { JarvisRuntime.actionBlocker() })
                        },
                    )

                    Screen.APPEARANCE -> AppearanceScreen(
                        onOpenFaceStudio = { nav.go(Screen.FACE_STUDIO) },
                        current = chrome,
                        followSystem = followSystem,
                        face = face,
                        bindings = bindings,
                        onPickTheme = {
                            // Picking a theme by hand turns following OFF, and that
                            // is half of one fix rather than a preference.
                            //
                            // The audit found that following silently stopped
                            // working after a manual pick: the effect that applies
                            // the system's choice did not re-run on a theme change,
                            // so the app sat on the hand-picked theme while the
                            // switch still claimed to follow a system set the other
                            // way. Adding `chrome` to that effect's keys makes the
                            // switch honest again — but on its own it makes the
                            // manual pick futile instead, because the effect now
                            // immediately snaps the theme back, which is a worse
                            // answer than the bug was.
                            //
                            // Both halves together are the behaviour that is
                            // actually coherent: a deliberate pick wins AND the
                            // switch tells the truth about what it is doing.
                            //
                            // Only when the change was accepted. A pick refused by
                            // the photosensitivity dwell governor did not change
                            // the theme, so it must not change the switch either.
                            if (appearance.setTheme(it)) {
                                appearance.setFollowSystem(false)
                            } else {
                                JarvisRuntime.setNotice("One theme change at a time — give it a moment.")
                            }
                        },
                        onFollowSystem = appearance::setFollowSystem,
                        // Each pushes the shared document afterward - a no-op,
                        // silently, on a backend without the `appearance`
                        // capability. The theme itself is never pushed; only the
                        // face and its bindings are the shared vocabulary.
                        onPickFace = {
                            appearance.setFace(it.id)
                            scope.launch {
                                JarvisRuntime.pushAppearance()
                                // An animal picked for the first time: the PC
                                // may now ask "Use its own voice?" - read it.
                                JarvisRuntime.refreshCustomVoices()
                            }
                        },
                        // Randomise and Reset do NOT push straight away any more.
                        // The screen offers ten seconds of Undo, and the desktop
                        // is sent the colours once that window closes - through
                        // onBindingsSettled below - so a roll the owner undid
                        // never reaches the desktop at all (custom-10).
                        onRandomise = { appearance.randomise() },
                        onResetBindings = { appearance.resetBindings() },
                        // Not pushed: the face's size on Home is this phone's
                        // taste, not part of the vocabulary shared with the desktop.
                        faceSize = faceSize,
                        onPickFaceSize = appearance::setFaceSize,
                        // Not pushed either: each device keeps its own palette.
                        paletteScheme = paletteScheme,
                        onPickPaletteScheme = appearance::setPaletteScheme,
                        onBack = { nav.back() },
                        notice = notice,
                        onDismissNotice = { JarvisRuntime.clearNotice() },
                        modifier = root,
                        look = look,
                        onLookChange = appearance::setLook,
                        preferredDark = preferredDark,
                        // Sets the dark theme and leaves Follow the system on,
                        // unlike a normal theme pick, which turns it off.
                        onPickDarkTheme = appearance::setPreferredDark,
                        // Both halves, not just the capability: the screen's
                        // own words follow whether the last send actually
                        // landed (UI audit 2026-10-05, finding A1). `capable`
                        // alone used to make it claim a send that a dead link
                        // had dropped on the floor.
                        sharedStatus = AppearanceShared.statusOf(
                            capability = version?.can("appearance") == true,
                            sendOk = appearanceSent,
                        ),
                        // The Galaxy's look, on the same push the face uses: a
                        // look picked here is what the PC's Galaxy draws, and a
                        // look picked there arrives on the `appearance` event
                        // (`JarvisRuntime.refreshAppearance` -> `applySyncDocument`).
                        galaxy = galaxy,
                        onPickGalaxy = {
                            appearance.setGalaxy(it)
                            scope.launch { JarvisRuntime.pushAppearance() }
                        },
                        onUndoBindings = { appearance.setBindings(it) },
                        // The approval look: the same bindings the colour
                        // editor writes, pushed at once like a face pick, so the
                        // PC's face changes too.
                        onPickApprovalLook = {
                            appearance.setBindings(
                                com.jarvis.client.face.ApprovalLook.apply(appearance.bindings.value, it),
                            )
                            scope.launch { JarvisRuntime.pushAppearance() }
                        },
                        // On the runtime's scope, not a composition one: this can
                        // fire from the screen's onDispose as it leaves, and on a
                        // rotation every composition scope is being cancelled at
                        // that same moment.
                        onBindingsSettled = { JarvisRuntime.pushAppearanceDetached() },
                        // The face editor. Pattern and colour edit the shared
                        // state colours (pushed once editing settles, through
                        // onBindingsSettled above); everything else in it is
                        // this phone's own and never leaves it.
                        onEditBinding = appearance::setBinding,
                        faceTuning = faceTuning,
                        onFaceTuningChange = appearance::setFaceTuning,
                        phoneBatterySaver = phoneSaver,
                        // "Animal options" (2026-09-28): the shared Still the
                        // preview wears, and the way to the animal's voice.
                        stillAnimal = stillAnimal,
                        onOpenVoices = if (paired) {
                            { nav.go(Screen.VOICES) }
                        } else {
                            null
                        },
                        // Still pictures, one per face, instead of name-only chips.
                        faceTile = { f, selected, onClick ->
                            FaceSpecimen(face = f, bindings = bindings, isSelected = selected, onClick = onClick)
                        },
                        faceVoiceOffer = {
                            FaceVoiceOfferFromPc(linkBlocker = remember(link, stale) { JarvisRuntime.actionBlocker() })
                        },
                    )

                    Screen.HOME -> HomeScreen(
                        state = HomeState(
                            link = link,
                            linkDetail = linkDetail,
                            phoneOnly = phoneOnlyMode,
                            phonePhotos = phonePhotos,
                            phoneFallbackReady = run {
                                // Read so Home redraws when the switch changes from a chat
                                // sentence ("turn on the phone's model", 2026-12-12).
                                com.jarvis.client.localai.LocalAiSettings.changes.collectAsState().value
                                com.jarvis.client.localai.LocalAiSettings(
                                    com.jarvis.client.localai.SharedPrefsLocalAiFlags(this@MainActivity),
                                ).enabled
                            },
                            phoneHearsAway = run {
                                com.jarvis.client.offline.speech.PhoneSpeechSettings.changes.collectAsState().value
                                com.jarvis.client.offline.speech.PhoneSpeechRules.micWithoutLink(
                                    JarvisRuntime.phoneSpeechSettings(this@MainActivity).engine,
                                )
                            },
                            vpnLine = if (phoneOnlyMode) null else vpnLine,
                            stale = stale,
                            activity = activity,
                            faceState = faceState,
                            faceOffline = faceOffline,
                            faceFocusQuiet = faceFocusQuiet,
                            faceSerious = faceSerious,
                            power = power,
                            status = status,
                            // The lane the PC's chat uses, the one action beside
                            // the standing model line (the owner's decision of
                            // 2026-10-13), and what Atlas did about a dead lane
                            // by itself with the switch that turns that off
                            // (2026-10-14). Read on the same beat as
                            // `/api/status`; see JarvisRuntime.
                            modelLane = modelLane,
                            laneStarting = laneStartingNow,
                            laneFailure = laneFailureNow,
                            laneAutoBusy = laneAutoBusyNow,
                            laneAutoFailure = laneAutoFailureNow,
                            pending = pending,
                            attention = attention,
                            notice = notice,
                            versionNotice = versionNotice,
                            streaming = streaming,
                            followUps = followUps,
                            pcWait = pcWait,
                            phoneOffer = phoneOffer,
                            pcWaitKeepOn = run {
                                // Read so Home redraws when the switch changes (offline/PcWait.kt).
                                com.jarvis.client.offline.PcWaitSettings.changes.collectAsState().value
                                JarvisRuntime.pcWaitSettings(this@MainActivity).keep
                            },
                            face = face,
                            bindings = bindings,
                            voicePhase = voicePhase,
                            micPress = micPressNow,
                            queueRecording = queueRecording,
                            voiceOffered = voiceStatus.canPushToTalk,
                            // Read here rather than in HomeScreen so the one
                            // reader of the permission is the recorder itself.
                            // `tick` (permissionTick, above) already recomposes
                            // this whole block when a grant or a refusal lands.
                            micAllowed = JarvisRuntime.voice.recorder.hasPermission(),
                            transcript = transcript,
                            voiceNotice = voiceNotice,
                            approvalsOff = "approvals" in absent,
                            deciding = deciding,
                            focusApproval = focusApproval.value,
                            activityDetail = activityDetail,
                            faceSize = faceSize,
                            faceFraction = look.faceFraction,
                            navAlwaysShown = look.navAlwaysShown,
                            tabsAtBottom = look.tabsAtBottom,
                            simpleHome = look.simpleHome,
                            // Dots on the tabs row and thumbs under answers (2026-12-19).
                            tabDots = com.jarvis.client.ui.TabDots.dotted(
                                enabled = look.tabDots,
                                pendingCards = pending.size,
                                attention = attention.pending,
                                liveOn = com.jarvis.client.voice.LiveRules.onHere(pipLiveStatus, "phone") ||
                                    com.jarvis.client.voice.LiveRules.onHere(pipLiveStatus, "desktop"),
                            ),
                            answerThumbs = look.answerThumbs,
                            jobCard = if (look.jobCard) jobCardShown else null,
                            usageLine = if (look.answerUsage) {
                                answerUsage?.let { com.jarvis.client.net.AnswerUsage.text(it) }.orEmpty()
                            } else {
                                ""
                            },
                            answerSteps = if (look.answerSteps) {
                                com.jarvis.client.net.AnswerSteps.lines(answerStepRows)
                            } else {
                                emptyList()
                            },
                            makeRoomForApprovals = look.makeRoomForApprovals,
                            shrinkWhileTyping = look.shrinkWhileTyping,
                            followReply = look.followReply,
                            tapFaceOpensMind = look.tapFaceOpensMind,
                            glow = look.glow,
                            calmMotion = calmMotion,
                            stillAnimal = stillAnimal,
                            lastUserText = lastQuestion,
                            answerFeedback = Feedback.viewFor(answerTurnId, answerMark),
                            // The per-message menu's pin half (the owner's
                            // request of 2026-10-27). `chatId` is the kept chat
                            // this answer belongs to, so a pin can open that
                            // chat in History later; `pinnedKeys` is every pin
                            // this phone holds, ids only, so the row knows
                            // whether to say "Pin" or "Unpin". A temporary chat
                            // - or a game the PC made temporary - may not be
                            // pinned at all, and `pinsAllowed` says so.
                            chatId = JarvisRuntime.homeKeptChatId(),
                            // The phone's own keys, and the PC's fingerprints
                            // of its pins (section 18.8), so an answer pinned
                            // on either side reads "Unpin message".
                            pinnedKeys = pinnedMessages.value.map { it.key }.toSet() +
                                (pcPins.value?.matchKeys ?: emptySet()),
                            pinsFull = pcPins.value?.let { it.available && it.full }
                                ?: com.jarvis.client.data.ChatPins.full(pinnedMessages.value),
                            pinsAllowed = !temporaryChat && !gameChat,
                            conversationTurns = conversation.size,
                            // The pairs above the one on screen.
                            thread = com.jarvis.client.net.ChatHistory.threadBefore(
                                thread, lastQuestion, streaming, answered = answeredNow,
                            ),
                            chatNote = chatNote,
                            chatFullness = com.jarvis.client.net.ChatFullness.view(conversation, chatFullnessOn, chatFullnessLimit).line,
                            freshSummary = com.jarvis.client.net.ChatFullness.view(conversation, chatFullnessOn, chatFullnessLimit).button &&
                                !streaming && !temporaryChat,
                            pickUp = pickUp,
                            readOutside = readOutsideChat,
                            idleNextLine = if (idleQuiet && !streaming) {
                                if (temporaryChat || gameChat) {
                                    com.jarvis.client.net.ChatHistory.IDLE_NEXT_LINE_TEMPORARY
                                } else {
                                    com.jarvis.client.net.ChatHistory.IDLE_NEXT_LINE
                                }
                            } else {
                                null
                            },
                            chatWaiting = chatWaiting,
                            answerNote = answerNote,
                            quickNoteOpen = quickNoteOpen.value,
                            // The second card's Pictures feature, or the PC
                            // reading the words in a picture (2026-09-26), as
                            // the PC last reported it. The send asks again first.
                            pictureOffered = SecondCard.picturesTaken(secondCard) || phonePhotos,
                            // Reading phone notifications (2026-09-28): only
                            // offered once the setting is on AND something
                            // has actually been captured - a button that
                            // would attach nothing is not an offer.
                            notificationsAttachable = remember(tick) {
                                JarvisRuntime.phoneNotificationsAllowed() &&
                                    com.jarvis.client.data.CapturedNotifications(this@MainActivity)
                                        .sharedText() != null
                            },
                            pictureLine = picture.value?.let {
                                if (phonePhotos) {
                                    com.jarvis.client.localai.PhonePhotos.ATTACHED_LINE
                                } else {
                                    ChatPicture.attachedLine(it, wordsOnly = !SecondCard.visionAvailable(secondCard))
                                }
                            },
                            // A document waiting to go with the next question:
                            // its name and size in words, never its bytes
                            // (net/AttachFile). Read on the PC within that turn.
                            attachLine = attachedFile.value?.let { AttachFile.attachedLine(it) },
                            attachBusy = attachBusy.value,
                            sharedLine = sharedHeld?.let { Provenance.sharedLine(it) },
                            lookLine = lookLine,
                            lookSeen = lookSeen,
                            watchSign = watchSign,
                            watchAlong = watchAlong?.takeIf { it.busy },
                            phoneWatchOffered = security.screenRead,
                            phoneWatchSign = phoneWatchSign,
                            usageAccess = remember(tick) {
                                com.jarvis.client.service.ScreenWatchService.usageAccessGranted(this@MainActivity)
                            },
                            pictureBusy = pictureBusy.value,
                            photoFinding = photoFinding.value,
                            noteTargets = noteTargets,
                            updateLine = updateState.newerLine.takeIf { updateChecks },
                            keepAliveOffer = PlatformReadiness.BACKGROUND_RESTART_NOT_ALLOWED
                                .takeIf { keepAliveOfferShown },
                            temporary = temporaryChat,
                            projectChat = projectChat?.name,
                            projectOffer = projectOffer?.name,
                            promiseOffer = promiseOffer?.question,
                            // "Think about this one" (the owner's decision of
                            // 2026-10-11): the key beside the chat box asks
                            // Atlas to think about the next question, and
                            // nothing else. Memory only, never stored, and it
                            // goes out by itself as that question is sent
                            // (ChatSession.send). The key is offered only when
                            // this PC says it understands the field, so it can
                            // never be a key that does nothing.
                            thinkOnce = thinkOnce,
                            thinkOffered = version?.can(com.jarvis.client.net.Thinking.CAPABILITY) == true,
                            thinkAgain = !lastThought &&
                                version?.can(com.jarvis.client.net.Thinking.CAPABILITY) == true,
                            usedIds = usedIds,
                            topicsLeftOut = topicsLeftOut,
                            answerTurnId = answerTurnId,
                            // When that answer finished, for the per-answer
                            // menu's first, read-only line (the desktop HUD's
                            // own line in the same place).
                            answerAtMs = answerAt,
                            answerTableId = answerTableId,
                            answerVisualId = answerVisualId,
                            answerUndoIds = answerUndoIds,
                            crisisAnswer = crisisAnswer,
                            cloudOffer = cloudOffer,
                            cloudCard = cloudCard,
                            choices = answerChoices,
                            answerButtons = answerButtons,
                            answerEmoji = answerEmoji,
                            inboxTidy = inboxTidyHeld?.let { held ->
                                com.jarvis.client.net.InboxTidy.strip(
                                    com.jarvis.client.net.InboxTidy.aged(
                                        held.status,
                                        inboxTidyClock - held.atMs,
                                    ),
                                    locked = privateHidden,
                                    stale = stale || link != LinkState.CONNECTED,
                                )
                            },
                            inboxTidyBusy = inboxTidyBusy,
                            memoryHidden = privateHidden,
                            swipeDecides = security.swipeDecides,
                            // The same settings, for the one line a card draws
                            // about what its Approve will ask (the owner's
                            // ruling of 2026-10-30; SecurityRules.approveCheckWords).
                            security = security,
                            // ...and the signed-approval state, so a risky
                            // card whose approve can only offer to turn signing
                            // on says that instead (DEF-022).
                            signedApprovals = signedApprovals,
                            showPrivateBusy = ownerCheckBusy.value,
                            noticeProblem = shownProblem,
                            lockdown = lockdown,
                            modeChip = modesView?.let { com.jarvis.client.net.Modes.chipWords(it) },
                            modeColour = modesView?.active?.colour ?: "grey",
                            trusted = trusted,
                            promptCoach = promptCoach,
                        ),
                        // A lambda, so a streamed token redraws the reply and
                        // nothing else. Passing the string rebuilt HomeState on
                        // every chunk and recomposed the bar, the list and the
                        // composer while the face drew at 60fps on the same thread.
                        reply = { replyState.value },
                        // Same treatment as `reply`, for the same reason. `draft`
                        // was read here while building HomeState, so one keystroke
                        // invalidated App(), rebuilt the whole state and recomposed
                        // the link bar, the face block, every visible approval card
                        // and the reply - on the thread already drawing the reactor
                        // at 120fps. As a lambda the snapshot read happens inside
                        // the composer, and a keystroke recomposes the composer
                        // alone.
                        draft = { draft },
                        micLevel = micLevel,
                        speechLevel = speechLevel,
                        speechMouth = speechMouth,
                        actions = remember {
                            HomeActions(
                                onDraftChange = {
                                    draftPasted = Provenance.pastedAfter(draftPasted, draft, it)
                                    draftCoached = Provenance.coachedAfter(draftCoached, draft, it)
                                    draft = it
                                },
                                onCoachDraft = { words ->
                                    // Read BEFORE the box changes: what was there,
                                    // and what the coach was shown of the chat.
                                    val tag = Provenance.coachedTag(
                                        Provenance.forComposer(draftPasted, draftCoached && draft.isNotEmpty()),
                                        chat.thread.value.takeLast(PromptCoach.MAX_TURNS)
                                            .flatMap { ex -> ex.asked.map { it.provenance } },
                                    )
                                    draftPasted = tag == Provenance.PASTED
                                    draftCoached = tag == Provenance.SUGGESTION
                                    draft = words
                                },
                                onDropShared = { sharedHeld = null },
                                // The standing model line's ONE action
                                // (2026-10-13): ask the PC to run its own
                                // Windows task for the lane the chat uses, then
                                // watch that lane until it answers. Nothing is
                                // cleared here - the warning goes only when the
                                // lane really answers (JarvisRuntime).
                                onStartModelLane = {
                                    scope.launch { JarvisRuntime.startModelLane() }
                                },
                                // And the switch beside it (2026-10-14): turn
                                // the PC's automatic restarting of a dead lane
                                // off, or back on. Immediate both ways and no
                                // card - it only decides what Atlas does about
                                // a lane that is already down, and a dead
                                // process cannot say whether it crashed or was
                                // stopped on purpose.
                                onSetLaneAuto = { on ->
                                    scope.launch { JarvisRuntime.setLaneAuto(on) }
                                },
                                onForgetLook = { com.jarvis.client.net.ScreenLook.drop() },
                                onStopWatching = { JarvisRuntime.stopScreenWatch() },
                                onStartPhoneWatch = { startPhoneWatch() },
                                onStopPhoneWatch = { com.jarvis.client.net.ScreenWatch.requestStop() },
                                onOpenUsageAccess = { openUsageAccess() },
                                onSend = {
                                    val text = draft
                                    val pic = picture.value
                                    // The document attached to THIS question, if
                                    // one is. Its bytes are held by this local
                                    // only: they are read on the PC within the
                                    // turn, never kept here, and dropped with it.
                                    val doc = attachedFile.value
                                    // Where the words came from, and any shared
                                    // text held beside them - both read NOW,
                                    // as the question goes (section 18).
                                    val tag = Provenance.forComposer(draftPasted, draftCoached)
                                    val shared = sharedHeld
                                    // `#log`, `#obs`, `#joplin` ... at the start
                                    // files the rest as a note instead of asking
                                    // Atlas, as on the desktop. An attached
                                    // picture stays for the next question. The
                                    // words stay in the box unless the desktop
                                    // took the note. A note files the typed
                                    // words only; shared text stays in its chip
                                    // for the next question.
                                    val note = NoteCapture.prefixed(text)
                                    // "Turn on/off hands-free" (the owner's
                                    // request, 2026-11-04): the ONE sentence this
                                    // phone answers itself. It is checked before
                                    // every other branch, including a note, and
                                    // answered from the PC's own state - the
                                    // words are `Handsfree.command`'s, the same
                                    // parser Atlas Live uses, so the two
                                    // surfaces cannot drift. Nothing is sent to
                                    // the model for it.
                                    val handsfree = com.jarvis.client.net.Handsfree.command(text)
                                    // "Send a file to my PC": the phone's own
                                    // to answer, since the PC cannot search it.
                                    val toPc = if (pic == null && doc == null && shared == null) {
                                        com.jarvis.client.net.PhoneFiles.command(text)
                                    } else {
                                        null
                                    }
                                    if (toPc != null) {
                                        sendToPc = toPc.query
                                        draft = ""
                                        draftPasted = false
                                        draftCoached = false
                                    } else if (handsfree != null) {
                                        scope.launch {
                                            JarvisRuntime.setNotice(
                                                JarvisRuntime.handsfreeCommand(handsfree),
                                            )
                                            // The words stay in the box if they
                                            // changed under us while the PC was
                                            // answering - the same rule the note
                                            // branch follows.
                                            if (draft == text) {
                                                draft = ""
                                                draftPasted = false
                                                draftCoached = false
                                            }
                                        }
                                    } else if (note != null) {
                                        scope.launch {
                                            if (JarvisRuntime.fileChatNote(note) && draft == text) {
                                                draft = ""
                                                draftPasted = false
                                                draftCoached = false
                                            }
                                        }
                                    } else if (pic == null && doc == null && shared == null &&
                                        JarvisRuntime.phoneModelTyped(text)
                                    ) {
                                        // "Help me choose a model for my phone",
                                        // "test my phone model": answered in the
                                        // chat by this phone, never sent to the
                                        // PC (phonemodel/PhoneModelChat.kt).
                                        draft = ""
                                        draftPasted = false
                                        draftCoached = false
                                    } else if (pic == null) {
                                        draft = ""
                                        draftPasted = false
                                        draftCoached = false
                                        sharedHeld = null
                                        // The chip goes as the bytes leave: a
                                        // name left behind would look attached
                                        // to the NEXT question, and the file is
                                        // not re-sent (nothing about it is kept).
                                        attachedFile.value = null
                                        scope.launch {
                                            val answer = JarvisRuntime.sendTypedChat(
                                                text, provenance = tag, shared = shared, attachment = doc,
                                            )
                                            // A failure here is the owner's
                                            // file, back under the box - and
                                            // the chat's error is already on
                                            // screen (chat.error, collected
                                            // above). Stop puts nothing back.
                                            putBackUnsent(answer, doc, null)
                                        }
                                    } else {
                                        // With a picture, the PC is asked first
                                        // whether Pictures still works; if not,
                                        // nothing is sent and the draft, the
                                        // shared text and the picture stay where
                                        // they are.
                                        scope.launch {
                                            val why = JarvisRuntime.pictureBlocker()
                                            if (why != null) {
                                                JarvisRuntime.setNotice(why)
                                            } else {
                                                draft = ""
                                                draftPasted = false
                                                draftCoached = false
                                                if (sharedHeld == shared) sharedHeld = null
                                                picture.value = null
                                                attachedFile.value = null
                                                val answer = JarvisRuntime.sendTypedChat(
                                                    text, picture = pic.dataUri, provenance = tag,
                                                    shared = shared, attachment = doc,
                                                )
                                                // Both rode in that one request:
                                                // a failure gives both back.
                                                putBackUnsent(answer, doc, pic)
                                            }
                                        }
                                    }
                                },
                                // Typed while Atlas is answering: the words wait in
                                // the visible list and go out one at a time after
                                // an answer FINISHES (net/FollowUpQueue.kt). Plain
                                // typed words only; a photo, file, shared text, a
                                // note or a hands-free command is not queued.
                                onQueueFollowUp = {
                                    val text = draft
                                    val plain = picture.value == null && attachedFile.value == null &&
                                        sharedHeld == null &&
                                        NoteCapture.prefixed(text) == null &&
                                        com.jarvis.client.net.Handsfree.command(text) == null
                                    // While a PLAN TASK is running, waiting could mean
                                    // minutes - so the words go now, as a side question
                                    // on their own request, and the task's answer is
                                    // never cut off (net/SideQuestions.kt). With no task
                                    // running, or one side question already out, they
                                    // wait in line as before.
                                    // A sentence about this phone's model is
                                    // answered here at once, never queued for
                                    // the PC (phonemodel/PhoneModelChat.kt).
                                    val mine = plain && JarvisRuntime.phoneModelTyped(text)
                                    val aside = !mine && plain &&
                                        text.trim().length <= com.jarvis.client.net.FollowUpQueue.MAX_CHARS &&
                                        com.jarvis.client.net.SideQuestions.shouldAskOnTheSide(
                                            streaming = JarvisRuntime.chat.streaming.value,
                                            taskRunning = JarvisRuntime.taskProgress.value.taskRunning,
                                            sideInFlight = JarvisRuntime.sideQuestions.inFlight(),
                                        ) &&
                                        JarvisRuntime.askOnTheSide(text, Provenance.forComposer(draftPasted, draftCoached))
                                    if (mine || aside) {
                                        draft = ""
                                        draftPasted = false
                                        draftCoached = false
                                    } else if (!plain) {
                                        JarvisRuntime.setNotice(com.jarvis.client.net.FollowUpQueue.ONLY_WORDS)
                                    } else {
                                        when (JarvisRuntime.followUps.add(text, Provenance.forComposer(draftPasted, draftCoached))) {
                                            com.jarvis.client.net.FollowUpQueue.Add.ADDED -> {
                                                draft = ""
                                                draftPasted = false
                                                draftCoached = false
                                                JarvisRuntime.kickFollowUps()
                                            }
                                            com.jarvis.client.net.FollowUpQueue.Add.FULL ->
                                                JarvisRuntime.setNotice(com.jarvis.client.net.FollowUpQueue.FULL)
                                            com.jarvis.client.net.FollowUpQueue.Add.TOO_LONG ->
                                                JarvisRuntime.setNotice(com.jarvis.client.net.FollowUpQueue.TOO_LONG)
                                            com.jarvis.client.net.FollowUpQueue.Add.EMPTY -> Unit
                                        }
                                    }
                                },
                                onEditMine = { words ->
                                    // A new message under the same rules; the old one stays. A
                                    // half-typed message is never overwritten.
                                    if (draft.isBlank()) {
                                        val from = chat.thread.value.lastOrNull { it.question == words }
                                            ?.asked?.lastOrNull()?.provenance
                                        draft = words
                                        draftCoached = from == Provenance.SUGGESTION
                                        draftPasted = !draftCoached &&
                                            from != Provenance.TYPED && from != Provenance.VOICE
                                    } else {
                                        android.widget.Toast.makeText(
                                            this@MainActivity, "Clear the box first.", android.widget.Toast.LENGTH_SHORT,
                                        ).show()
                                    }
                                },
                                onReplyTo = { part ->
                                    draft = com.jarvis.client.net.ReplyQuote.draft(part, draft)
                                    // Quoted words are Atlas's, never learned as typed ones.
                                    draftPasted = true
                                },
                                onEditQueued = { id ->
                                    // Only into an empty box: a half-typed message is never overwritten.
                                    if (draft.isBlank()) {
                                        JarvisRuntime.followUps.remove(id)?.let {
                                            draft = it.text
                                            draftPasted = it.provenance == Provenance.PASTED
                                            draftCoached = it.provenance == Provenance.SUGGESTION
                                        }
                                    }
                                },
                                onRemoveQueued = { id -> JarvisRuntime.followUps.remove(id) },
                                onSendNextQueued = { JarvisRuntime.resumeFollowUps() },
                                onSendNowQueued = { id -> JarvisRuntime.sendFollowUpNow(id) },
                                onSendKept = { id -> JarvisRuntime.kickPcWait(id) },
                                onRemoveKept = { id -> JarvisRuntime.removeKept(id) },
                                onConfirmPhoneOffer = { JarvisRuntime.confirmPhoneOffer() },
                                onDeclinePhoneOffer = { JarvisRuntime.declinePhoneOffer() },
                                onRemovePicture = { picture.value = null },
                                // ONE row for a document OR a photo (the
                                // owner's ask of 2026-11-01: the Photo row
                                // went, and Attach a file offers both). The
                                // Boolean is the old Photo row's gate, read
                                // from the composed state: with it false the
                                // picker offers no images at all. Nothing is
                                // sent by choosing something.
                                onAttachFile = { withPictures ->
                                    // While this phone is the one that would look
                                    // at a photo, only photos: a file needs the PC.
                                    pickAttachFile.launch(
                                        if (phonePhotos) arrayOf("image/*") else AttachFile.mimeTypes(withPictures),
                                    )
                                },
                                onRemoveAttach = { attachedFile.value = null },
                                // Fills the SAME shared-text chip the Share
                                // sheet already uses - the owner still
                                // presses Send. Never sent, learned, or read
                                // by anything until they do.
                                onAttachNotifications = {
                                    com.jarvis.client.data.CapturedNotifications(this@MainActivity)
                                        .sharedText()
                                        ?.let { sharedHeld = Provenance.joinShared(sharedHeld, it) }
                                },
                                onFindDateInPicture = ::findDateInPicture,
                                onInterrupt = {
                                    // The owner's Stop also calls off a "Send now" not yet gone.
                                    JarvisRuntime.followUps.dropJump()
                                    chat.cancel()
                                },
                                // Said on Home, and read out by TalkBack (the chat audit).
                                onNewConversation = {
                                    // A fresh conversation takes its waiting messages with it.
                                    JarvisRuntime.followUps.clear()
                                    // ...and its side questions leave the screen too.
                                    JarvisRuntime.sideQuestions.clear()
                                    chat.newConversationSaid()
                                },
                                onEarlierChats = { nav.go(Screen.HISTORY) },
                                onDismissChatNote = { chat.dismissChatNote() },
                                onFreshSummary = { scope.launch { chat.startFreshWithSummary() } },
                                // "Pick up": the same route as History's
                                // "Continue this chat"; a reason not to is
                                // said in the notice line.
                                onPickUp = { id ->
                                    pickUp = null
                                    scope.launch {
                                        JarvisRuntime.continueChat(id)?.let { JarvisRuntime.setNotice(it) }
                                    }
                                },
                                onDismissPickUp = {
                                    pickUpSkipped = pickUp?.id
                                    pickUp = null
                                },
                                // A temporary chat: no card and no hold - it only
                                // makes Atlas stricter. A PC without it says so.
                                onAcceptProjectOffer = { JarvisRuntime.acceptProjectOffer() },
                                onDeclineProjectOffer = { JarvisRuntime.declineProjectOffer() },
                                onAcceptPromiseOffer = { JarvisRuntime.acceptPromiseOffer() },
                                onDeclinePromiseOffer = { JarvisRuntime.declinePromiseOffer() },
                                onToggleTemporary = {
                                    JarvisRuntime.setTemporaryChat(!chat.temporary.value)
                                        ?.takeIf { it == com.jarvis.client.net.TemporaryChat.UNAVAILABLE }
                                        ?.let { JarvisRuntime.setNotice(it) }
                                },
                                // "Think about this one" (2026-10-11): one
                                // question at a time, and nothing sent - it
                                // only lights the key, and the question that
                                // follows carries `"think": true` to the PC.
                                onToggleThinkOnce = { chat.setThinkOnce(!chat.thinkOnce.value) },
                                // "Used 2 memories": the words read by id, Forget
                                // on one fact after the confirm, held on a stale link.
                                onLoadUsed = { ids -> JarvisRuntime.memoryUsed(ids) },
                                onForgetUsed = { id -> JarvisRuntime.forgetAutoFact(id) },
                                onFeedbackUsed = { id, kind -> JarvisRuntime.memoryFeedback(id, kind) },
                                onSaveTestDraft = { turnId, question, answer ->
                                    JarvisRuntime.saveTestDraft(turnId, question, answer)
                                },
                                onLoadSources = { tid -> JarvisRuntime.chatSources(tid) },
                                // "3 recalled · 2 near" (the owner's decision of
                                // 2026-10-08, "Just the number"): counts only,
                                // and the runtime sends nothing at all unless the
                                // PC's handshake says it has the count-only read.
                                onLoadRetrieveCount = { q -> JarvisRuntime.retrieveCount(q) },
                                onLoadSpendingTable = { tid -> JarvisRuntime.spendingTable(tid) },
                                // The picture card under an answer, and saving it.
                                onLoadVisual = { vid -> JarvisRuntime.visualCard(vid) },
                                onExportVisual = { card, format -> JarvisRuntime.exportVisual(card, format) },
                                // Undo under the answer: a read, then a request
                                // for the PC's own approval card - never its answer.
                                onReadUndo = { ids -> JarvisRuntime.undoChangeRead(ids) },
                                onUndoChange = { id -> JarvisRuntime.undoChangeUndo(id) },
                                onShowPrivate = ::showPrivateLists,
                                // A fingerprint instead of a tap for anything that
                                // leaves the machine, cannot be undone, or arrived
                                // with a rush latch on it. The phone is the surface
                                // most likely to be handed to someone or left
                                // unlocked, and this is the class of action where
                                // "whoever is holding it" and "the owner" need to
                                // be different answers.
                                onApprove = { item ->
                                    scope.launch { approveItem(item) }
                                },
                                onDeny = { item -> JarvisRuntime.decideDetached(item, approve = false) },
                                // Approve and Deny hand in the card's own
                                // `onReset` so a decision that never left the
                                // phone un-sticks it (Android audit
                                // 2026-10-08: Deny took the callback and never
                                // called it, and the approve path's plain
                                // branch answered `true` the moment the POST
                                // was dispatched - so a refused approve froze
                                // Approve, Deny and the swipe just as a
                                // refused deny did). Both go through the one
                                // shared function below, and for the same
                                // reason: [ApprovalCard] greys both buttons
                                // and the swipe out the instant a decision is
                                // sent, and only this closure clears that
                                // again.
                                //
                                // The wait for the answer runs on the
                                // runtime's own scope - a screen going away
                                // mid-decision must not cancel a POST already
                                // on its way, which is exactly why
                                // decideDetached exists, and it is also what
                                // keeps a half-sent approval from being
                                // dropped by a rotation - and the card's
                                // reset comes back to this screen's scope,
                                // because that closure writes Compose state.
                                //
                                // The `onApprove`/`onDeny` fallbacks above are
                                // the cards that hand in no onReset at all;
                                // Home always hands one in, so both of its
                                // paths come through here. They are left as
                                // they were: there is no flag for them to
                                // un-stick.
                                onApproveWithReset = { item, onReset ->
                                    decideAndReset(item, approve = true, onReset = onReset, scope = scope)
                                },
                                onDenyWithReset = { item, onReset ->
                                    decideAndReset(item, approve = false, onReset = onReset, scope = scope)
                                },
                                onReconnect = {
                                    // `force = true`, and only because a person
                                    // asked. startStream() returns early whenever
                                    // its job is still "active" - which a half-open
                                    // socket is, right up until OkHttp's 90 second
                                    // read timeout recycles it. So the one control
                                    // offered for a dead link did nothing at all
                                    // for up to a minute and a half, while every
                                    // approval stayed refused for being stale.
                                    // Automatic callers keep the unforced path, so
                                    // nothing else can storm the desktop with
                                    // reconnects.
                                    EventService.start(this@MainActivity)
                                    JarvisRuntime.startStream(force = true)
                                    scope.launch { JarvisRuntime.refreshAll() }
                                },
                                onDismissNotice = { JarvisRuntime.clearNotice() },
                                onDismissVersionNotice = { JarvisRuntime.dismissVersionNotice() },
                                // With no PC the status line opens what this
                                // phone can do, which links on to Checks.
                                onOpenChecks = { nav.go(if (phoneOnlyMode) Screen.PHONE_CAN else Screen.CHECKS) },
                                onOpenInbox = { nav.go(Screen.INBOX) },
                                onOpenBrain = { nav.go(Screen.BRAIN) },
                                // "Choose a model" (PlainErrors.MODELS). The
                                // notice is right: the model Atlas uses is not
                                // installed. The button was not: it opened the
                                // Brain at its first section, and the Models
                                // plate - which already holds both allowed
                                // halves, the models the PC HAS ("Use", which
                                // raises a switch card) and a box to TYPE the
                                // name of one it has not got ("Install", which
                                // raises an install card, and no download until
                                // it is approved) - sits at the bottom of the
                                // "Atlas on your PC" heading, behind its own
                                // menu. So it lands on the plate, the same way
                                // "open the galaxy" lands on the Galaxy: the
                                // section is named for this screen only, and the
                                // menu is shown for this visit if the owner had
                                // hidden it.
                                //
                                // Browsing stays OFF (the owner's standing
                                // decision of 2026-09-20): there is no list of
                                // what could be installed and no search - only
                                // the PC's own models, and a name typed by hand.
                                onOpenModelChoices = {
                                    com.jarvis.client.ui.MenuPlaces
                                        .menuFor(Screen.BRAIN.name, "models")
                                        ?.let { JarvisRuntime.menus.showForVisit(it) }
                                    pendingSection = "models"
                                    pendingSectionScreen = Screen.BRAIN.name
                                    nav.go(Screen.BRAIN)
                                },
                                // "Atlas Presets" (the owner's ask of
                                // 2026-10-25: the presets control belongs
                                // inside the More menu). It opens the Brain's
                                // Hardware plate, where FocusPresetsSection is
                                // drawn - the same destination OpenPlace
                                // already gives "open focus presets"
                                // (`Where.Go(Screen.BRAIN, "hardware")`), so
                                // nothing new is read and no route is added.
                                onOpenPresets = {
                                    com.jarvis.client.ui.MenuPlaces
                                        .menuFor(Screen.BRAIN.name, "hardware")
                                        ?.let { JarvisRuntime.menus.showForVisit(it) }
                                    pendingSection = "hardware"
                                    pendingSectionScreen = Screen.BRAIN.name
                                    nav.go(Screen.BRAIN)
                                },
                                // The Galaxy, one tap from Home (the owner's
                                // request of 2026-10-11). It opens the Brain's
                                // own "people-and-things" plate - the phone's
                                // Galaxy - exactly the way "open the galaxy"
                                // does, so the plate's own "Hide memory lists
                                // and chat history" guard decides what is
                                // shown. Nothing new is read and no route is
                                // added.
                                onOpenGalaxy = {
                                    pendingSection = "people-and-things"
                                    pendingSectionScreen = Screen.BRAIN.name
                                    nav.go(Screen.BRAIN)
                                },
                                // Reminders, where Appearance's button was until
                                // 2026-11-02 (the owner: Appearance only in
                                // Settings, a Reminders button in its place).
                                //
                                // Since the owner's second ask the same day -
                                // "I want a custom reminders screen on the jarvis
                                // Android app. right now when I open it it just
                                // takes me to a subsection of the brain that has
                                // reminders. I also want another option within
                                // the reminders that includes a daily to-do
                                // list" - the button opens the phone's OWN
                                // Reminders screen (Screen.REMINDERS,
                                // ui/screens/RemindersScreen.kt) instead of
                                // jumping to Brain -> Coming up. That plate is
                                // unchanged and still reachable ("open coming
                                // up", Find anything's own row, and the Brain's
                                // Work section), and it is still the way into the
                                // named lists, the standby schedule and a file
                                // from the PC. Nothing new is read and no route
                                // is added: the new screen reads the same
                                // `GET /api/schedule`.
                                onOpenReminders = { nav.go(Screen.REMINDERS) },
                                // Local AI (2026-11-13): the phone's own
                                // on-device model screen. It adds no route and
                                // no card, and the screen ships behind a switch
                                // that is OFF - opening it starts nothing.
                                onOpenLocalAi = { nav.go(Screen.LOCAL_AI) },
                                // Settings from Home's own row (2026-10-08).
                                // Appearance is Settings-only on the phone since
                                // 2026-11-02: its own row in Settings still opens
                                // that screen (the `onOpenAppearance` further up
                                // is the SETTINGS screen's callback, not Home's),
                                // and Home has no Appearance button any more.
                                onOpenSettings = { nav.go(Screen.SETTINGS) },
                                onOpenFaq = { nav.go(Screen.HELP) },
                                onOpenPrivacy = { nav.go(Screen.PRIVACY) },
                                // A card on the owner's Home HUD (2026-11-02).
                                // The layout says WHICH cards are on Home and in
                                // what order; where one opens is the card's own
                                // business, and `hudCardPlace` answers it from
                                // the same catalogue `MenuPlaces` gives the
                                // finder. A card with no place (or a safety
                                // surface drawn as an action) opens nothing here
                                // rather than guessing at a screen.
                                onOpenHudCard = { cardId: String ->
                                    // "Waiting for your yes" with a card waiting
                                    // goes to that card, not to the read-only
                                    // list of past ones (2026-12-30).
                                    val waitingCard = com.jarvis.client.ui.screens.hudCardFocus(
                                        cardId, JarvisRuntime.pending.value.map { it.id },
                                    )
                                    if (waitingCard != null) {
                                        nav.resetTo(Screen.HOME)
                                        focusApproval.value = waitingCard
                                        scope.launch { JarvisRuntime.refreshPending() }
                                    }
                                    val place = com.jarvis.client.ui.screens.hudCardPlace(cardId)
                                    if (waitingCard == null && place != null) {
                                        val section = place.second
                                        if (section != null) {
                                            pendingSection = section
                                            pendingSectionScreen = place.first.name
                                        }
                                        nav.go(place.first)
                                    }
                                },
                                // Atlas Live (ui/screens/LiveScreen.kt).
                                onOpenLive = { nav.go(Screen.LIVE) },
                                // "Try again" under a failed question: the same
                                // words, tag and shared text, asked again - and
                                // with the file or picture that question carried.
                                // Those bytes are held nowhere else (AttachFile),
                                // so a retry that dropped them would ask about a
                                // file the PC never got.
                                onRetryQuestion = {
                                    JarvisRuntime.clearNotice()
                                    val doc = attachedFile.value
                                    val pic = picture.value
                                    if (doc != null) attachedFile.value = null
                                    if (pic != null) picture.value = null
                                    scope.launch {
                                        val started = chat.retryLast(
                                            attachment = doc,
                                            picture = pic?.dataUri,
                                        )
                                        // It never started (nothing left to ask
                                        // again) or it failed: neither was sent,
                                        // so both come back. Stop puts nothing
                                        // back - the bytes had already gone.
                                        if (!started || chat.error.value != null) {
                                            if (doc != null && attachedFile.value == null) {
                                                attachedFile.value = doc
                                            }
                                            if (pic != null && picture.value == null) {
                                                picture.value = pic
                                            }
                                        }
                                    }
                                },
                                blockerFor = { item: PendingItem ->
                                    JarvisRuntime.decisionBlocker(item, approve = true)
                                },
                                // The other direction: a stale link holds Approve and
                                // never Deny (2026-10-17, page 7's "refusing is never
                                // held"). Keeping its other arms (expired, duplicate,
                                // no-longer-pending) is what refuses a late deny.
                                denyBlockerFor = { item: PendingItem ->
                                    JarvisRuntime.decisionBlocker(item, approve = false)
                                },
                                onVoiceBegin = ::beginVoice,
                                onVoiceHoldStarted = ::holdVoice,
                                onVoiceRelease = ::releaseVoice,
                                onVoiceCancel = ::cancelVoice,
                                onDismissVoiceNotice = { JarvisRuntime.voice.clearNotice() },
                                // AUTONOMY-PROPOSALS.md §3b/§3d, served by the
                                // desktop's backend/task-control.patch: see
                                // JarvisRuntime's own doc comments on each.
                                onAmend = { id, note -> JarvisRuntime.amendPending(id, note) },
                                // The blank-cheque guard's only action: a card
                                // with no readable detail draws Refresh where
                                // Approve would be (net/CardDetail). This is the
                                // same read the beat makes - it approves and
                                // refuses nothing.
                                onRefreshPending = { scope.launch { JarvisRuntime.refreshPending() } },
                                onPauseTask = { JarvisRuntime.pauseTask() },
                                onResumeTask = { JarvisRuntime.resumeTask() },
                                onStopTask = { JarvisRuntime.stopTask() },
                                // The desktop's Alt+Shift+X, as a button:
                                // this phone's speech, then POST /api/stop_all.
                                onStopEverything = { JarvisRuntime.stopEverything() },
                                onPcMedia = { JarvisRuntime.pcMedia() },
                                onPcMediaControl = { action -> JarvisRuntime.pcMediaControl(action) },
                                onInjectTaskNote = { note -> JarvisRuntime.injectTaskNote(note) },
                                // Saved only when the owner's own drag (or a
                                // screen reader's Bigger/Smaller) finishes - never
                                // Home's temporary shrink for an approval or the
                                // keyboard, which would overwrite their layout.
                                onFaceFractionCommitted = appearance::setFaceFraction,
                                // One answer, one mark. The runtime refuses on a
                                // stale link and works out set / change / take back.
                                onMarkAnswer = { turnId, mark ->
                                    JarvisRuntime.markAnswerDetached(turnId, mark)
                                },
                                // Pin ONE message on this phone (the owner's
                                // request of 2026-10-27). Local only: the row
                                // goes into the private preference file, the
                                // screen is redrawn from the new list, and
                                // Home says it happened in the app's own
                                // notice. Nothing is sent to the PC, and the
                                // cap refuses rather than dropping an older pin
                                // (the menu says so in words).
                                onPinMessage = { chatId, chatLabel, text ->
                                    // On the PC first (section 18.8), when it can
                                    // keep pins and this chat is kept there: one
                                    // list on both apps. What the PC cannot keep
                                    // (a cloud answer, an older PC) is kept on
                                    // this phone, as before.
                                    val pc = pcPins.value
                                    if (chatId.isNotEmpty() && pc != null && pc.available && !pc.hidden) {
                                        scope.launch {
                                            val r = JarvisRuntime.pinMessage(chatId, true, text = text)
                                            if (r.ok) {
                                                JarvisRuntime.setNotice(r.said)
                                                readPcPins()
                                            } else if (r.code == "not_kept" || r.code == "old_pc") {
                                                pinHere(chatId, chatLabel, text)
                                            } else {
                                                JarvisRuntime.setNotice(r.said)
                                            }
                                        }
                                    } else {
                                        pinHere(chatId, chatLabel, text)
                                    }
                                },
                                onUnpinMessage = { key ->
                                    // A key from the PC's list is unpinned there,
                                    // by the turn number the list gave.
                                    val pcPin = com.jarvis.client.net.MessagePins.pinFor(pcPins.value, key)
                                    if (pcPin != null) {
                                        scope.launch {
                                            val r = JarvisRuntime.pinMessage(pcPin.chatId, false, idx = pcPin.idx)
                                            JarvisRuntime.setNotice(r.said)
                                            readPcPins()
                                        }
                                    } else {
                                        unpinHere(key)
                                    }
                                },
                                // "Open pins" left Home's actions with the list
                                // itself (2026-10-30): History's header owns the
                                // one Pinned action now.
                                // "Try the cloud model": a genuinely new
                                // turn, the same shape as onSend below, so
                                // it runs on this composable's own scope
                                // rather than the runtime's - a rotation
                                // mid-answer already cancels an ordinary
                                // question the same way.
                                onTryCloud = { scope.launch { chat.tryCloudForLast() } },
                                // "Send it, and yes for this session" (2026-12-19).
                                onTryCloudSession = { kind -> scope.launch { chat.tryCloudForSession(kind) } },
                                onThinkAgain = { scope.launch { chat.thinkAgainForLast() } },
                                onPickChoice = { id -> scope.launch { chat.pickChoice(id) } },
                                onChoicesExpired = { chat.dismissChoices() },
                                onAnswerButton = { words -> scope.launch { chat.pickAnswerButton(words) } },
                                onAnswerButtonsExpired = { chat.dismissAnswerButtons() },
                                onReact = { emoji -> scope.launch { chat.react(emoji) } },
                                onDismissCloudOffer = { chat.dismissCloudOffer() },
                                // "Inbox tidy by voice": Undo, one tap, no
                                // card. Held on a stale link in the runtime.
                                onInboxUndo = { JarvisRuntime.inboxTidyUndoDetached() },
                                // backend/note-capture.patch. The runtime reports
                                // how it ended, in the desktop's own words.
                                onFileNote = { target, text ->
                                    JarvisRuntime.fileNote(target, text) is ApiResult.Ok
                                },
                                // Only the note apps the desktop says are set up.
                                onLoadNoteTargets = { JarvisRuntime.noteTargets() },
                                onQuickNoteOpenChange = { open -> quickNoteOpen.value = open },
                                // Home's "Update" stays in the app: This app
                                // on Platform checks has Download and Install.
                                onOpenModes = { nav.go(Screen.MODES) },
                                onOpenUpdate = {
                                    pendingSection = "this-app"
                                    pendingSectionScreen = Screen.CHECKS.name
                                    nav.go(Screen.CHECKS)
                                },
                                onOpenLockSettings = ::openLockSettings,
                                // The owner's one tap (design §11): the key is made
                                // here, the PC raises its own card.
                                onTurnOnSignedApprovals = {
                                    scope.launch { JarvisRuntime.setNotice(JarvisRuntime.turnOnSignedApprovals()) }
                                },
                                onKeepLinkAlive = {
                                    JarvisRuntime.settings.answerKeepAliveOffer()
                                    requestBatteryExemption()
                                },
                                onDismissKeepAlive = { JarvisRuntime.settings.answerKeepAliveOffer() },
                                onSetSimpleHome = { on ->
                                    val nowLook = appearance.look.value
                                    if (nowLook.simpleHome != on) appearance.setLook(nowLook.copy(simpleHome = on))
                                },
                            )
                        },
                        modifier = root,
                    )
                }
                // "Open the card" (CardWaitingLine): on every screen but Home
                // while a card waits - one a button on this screen raised, or
                // any other. It only opens Home on that card; approving there
                // is still a deliberate tap. An empty Box lets touches through
                // to the screen underneath.
                if (waitingLineShown) {
                    Box(
                        Modifier
                            .fillMaxSize()
                            .windowInsetsPadding(WindowInsets.systemBars)
                            // The gap the line keeps from the screen's edges is
                            // [BottomReserve.EDGE_DP] and not a second 12 here:
                            // the screens that keep room for the line add that
                            // same gap to their own bottom padding, and two
                            // literals would drift apart and overlap again.
                            .padding(BottomReserve.EDGE_DP.dp),
                        // The floating needs-you card sits in the corner, as
                        // Claude Duet's does; the line spans the bottom.
                        contentAlignment = if (look.needsYouCard) Alignment.BottomEnd else Alignment.BottomCenter,
                    ) {
                        // The line measures ITSELF so Settings can reserve the
                        // room it really needs. The extra Box is the measurement
                        // point: CardWaitingLine pads itself AFTER the modifier
                        // it is handed, so `modifier = Modifier.onSizeChanged`
                        // would report the text without its padding.
                        Box(Modifier.onSizeChanged { waitingLinePx = it.height }) {
                            val openCard: (String) -> Unit = { id ->
                                nav.resetTo(Screen.HOME)
                                focusApproval.value = id
                                scope.launch { JarvisRuntime.refreshPending() }
                            }
                            if (look.needsYouCard) {
                                // The floating card takes the line's place while
                                // it is on. Answer is the line's own action: it
                                // opens the card on Home and decides nothing.
                                val cards = remember(pending) { com.jarvis.client.net.NeedsYouCard.items(pending) }
                                com.jarvis.client.ui.approval.NeedsYouCardView(
                                    items = com.jarvis.client.net.NeedsYouCard.open(cards, needsYouClosed),
                                    onAnswer = openCard,
                                    onClose = { ids -> needsYouClosed = needsYouClosed + ids },
                                )
                            } else {
                                CardWaitingLine(
                                    pending = pending,
                                    onOpen = openCard,
                                )
                            }
                        }
                    }
                }
            }
            // The face out of its box ("Freedom to roam"): a picture over the
            // screen that lets every touch through. A waiting card sends it home.
            com.jarvis.client.ui.parts.FaceLifeLayer(
                screen = nav.current,
                face = face,
                state = faceState,
                serious = faceSerious || pending.isNotEmpty(),
                offline = faceOffline,
                still = stillAnimal,
                reduced = calmMotion,
            )
            }
            }
            val pcDown by com.jarvis.client.offline.PcDown.now.collectAsState()
            if (pcDown.card && paired && !phoneOnlyMode) {
                com.jarvis.client.ui.PcDownCard(
                    reason = com.jarvis.client.offline.PcDownWords.why(linkDetail, LinkWords.statusLine(linkDetail)),
                    vpnLine = vpnLine,
                    keepOn = run {
                        com.jarvis.client.offline.PcWaitSettings.changes.collectAsState().value
                        JarvisRuntime.pcWaitSettings(this@MainActivity).keep
                    },
                    phoneModelOn = run {
                        com.jarvis.client.localai.LocalAiSettings.changes.collectAsState().value
                        com.jarvis.client.localai.LocalAiSettings(
                            com.jarvis.client.localai.SharedPrefsLocalAiFlags(this@MainActivity),
                        ).enabled
                    },
                    onKeep = { JarvisRuntime.pcWaitSettings(this@MainActivity).keep = true },
                    onSetUpPhone = {
                        com.jarvis.client.offline.PcDown.closeCard()
                        nav.go(Screen.LOCAL_AI)
                    },
                    onRetry = {
                        EventService.start(this@MainActivity)
                        JarvisRuntime.startStream(force = true)
                        scope.launch { JarvisRuntime.refreshAll() }
                    },
                )
            }
            // "Connect my Gmail": the PC's card, typed here (2026-12-23).
            com.jarvis.client.ui.screens.ConnectAccountHost(
                save = { card, typed -> signedConnectSave(card, typed) },
            )
            // The paper plane and the opening padlock, over whatever is shown;
            // it takes no touches (ui/parts/StatusArt.kt).
            // Not on Atlas Live, where the face fills the screen.
            if (!pipNow.value && nav.current != Screen.LIVE) com.jarvis.client.ui.parts.StatusMomentHost()
            // What changed in the last update, once (2026-12-27). Never over a
            // waiting approval card. Not reached while the app is locked.
            com.jarvis.client.ui.screens.UsageHistoryNoticeHost(wait = pending.isNotEmpty())
            com.jarvis.client.ui.screens.WhatsNewPopupHost(wait = pending.isNotEmpty())
            // Last, so it lies over everything while it plays (under a second).
            if (startupPending.value) {
                val motionNow = LocalMotion.current
                val style = look.startupAnimation
                if (style == com.jarvis.client.ui.theme.StartupStyle.OFF || motionNow.reduced ||
                    com.jarvis.client.ui.theme.MotionArea.PAGES in motionNow.held || pipNow.value
                ) {
                    startupPending.value = false
                } else {
                    val speed = com.jarvis.client.ui.theme.StartupStyle.speed(look.startupSpeed, style)
                    // Ready: the first screen has something real on it - the
                    // PC's first status, or a screen that needs none (the lock,
                    // pairing, "Just this phone").
                    val firstStatus by JarvisRuntime.status.collectAsState()
                    val ready = !paired || locked || firstStatus != null
                    com.jarvis.client.ui.StartupAnimation(style, speed, look.startupColour, ready) {
                        startupPending.value = false
                    }
                }
            }
        }
    }

    /**
     * "Listen on this phone" on the Checks screen. Starts [WakeWordService]
     * only when the desktop's wake word is on and both permissions are held;
     * otherwise asks for what is missing and says so. Never starts listening
     * on a permission grant - the owner taps again, the same rule as the
     * talk button (see [micGrantedCallback]).
     *
     * @return null when listening was started, or the sentence to show.
     */
    private fun startPhoneListening(): String? {
        val voice = JarvisRuntime.voice
        val st = JarvisRuntime.settings
        WakeRules.mayStart(voice.answered.value, voice.status.value, st.wakeAway.value, st.wakeLastOn)
            ?.let { return it }
        if (!voice.recorder.hasPermission()) {
            micGrantedCallback = null
            micPermission.launch(Manifest.permission.RECORD_AUDIO)
            return "Allow the microphone, then tap Listen on this phone again."
        }
        if (
            Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) !=
            android.content.pm.PackageManager.PERMISSION_GRANTED
        ) {
            // Atlas listens only with a notification saying it is.
            notificationPermission.launch(Manifest.permission.POST_NOTIFICATIONS)
            return "Allow notifications first - Atlas only listens with a notification " +
                "showing that it is. Then tap Listen on this phone again."
        }
        WakeWordService.start(this)
        return null
    }

    /**
     * Opens the microphone, asking for permission first if it has not been
     * granted — and then starting the capture, so the hold that triggered the
     * dialog is not wasted.
     *
     * THE UNLOCK STATE IS READ HERE, ONCE (the owner's setting of 2026-11-05:
     * "read them aloud on my unlocked phone"). `DeviceSecure.isLocked` answers
     * "was the phone locked at the moment of the press", and that answer is
     * carried with THIS question - never re-read when the answer arrives, so a
     * phone that locks while Atlas thinks does not lose the permission he gave
     * by pressing. When permission has to be asked first, the state is still
     * read at the press and handed to the capture when it really starts: the
     * press is the act, the dialog is only Android asking.
     */
    private fun beginVoice() {
        val voice = JarvisRuntime.voice
        // `isLocked` fails as LOCKED: a phone that cannot say stays silent.
        val unlockedAtPress = !DeviceSecure.isLocked(this)
        if (voice.recorder.hasPermission()) {
            voice.begin(unlockedAtPress = unlockedAtPress)
            return
        }
        micGrantedCallback = { voice.begin(unlockedAtPress = unlockedAtPress) }
        micPermission.launch(Manifest.permission.RECORD_AUDIO)
    }

    /**
     * [VoiceButton]'s `onHoldStarted`: the press has become a HOLD and the
     * finger is still down (the owner's report, 2026-11-06).
     *
     * Marks the turn [beginVoice] started so the capture loop keeps a pause
     * from ending a held sentence and sending it while he is still speaking -
     * [VoiceSession.holdStarted] and `voice/HoldEndRule.kt` are the rest.
     * Nothing to do about the permission dialog here: when it is still open
     * there is no turn yet, and `holdStarted()` on the previous (finished)
     * turn is read by nothing. Only a first press on a fresh install can land
     * in that window, and it falls back to tap behaviour for that one clip.
     */
    private fun holdVoice() {
        JarvisRuntime.voice.holdStarted()
    }

    /**
     * [VoiceButton]'s `onVoiceRelease`/`onVoiceCancel`, not
     * `JarvisRuntime.voice.release()`/`.cancel()` directly.
     *
     * On a FIRST hold, `beginVoice()` above only launches the permission
     * dialog and returns - `voice.begin()` runs later, from
     * [micGrantedCallback], once the async result comes back. A finger that
     * lifts (or slides to cancel) before that result arrives calls
     * `voice.release()`/`.cancel()` while `VoiceSession.current` is still
     * null, which is a no-op: there is no turn yet to stop. `micGrantedCallback`
     * then fires anyway the moment permission lands, opening the microphone
     * for a gesture that already ended, with nothing left able to close it
     * before the recorder's own 30-second cap. Dropping the callback here -
     * on the SAME main-thread event queue as the permission result, so
     * whichever of the two actually happens first is what deterministically
     * wins - is what closes that: either this runs first and the grant
     * callback finds nothing to invoke, or the grant already ran and set
     * `current`, in which case `release`/`cancel` below finds a real turn
     * and stops it exactly as it always did.
     */
    private fun releaseVoice() {
        micGrantedCallback = null
        JarvisRuntime.voice.release()
    }

    private fun cancelVoice() {
        micGrantedCallback = null
        JarvisRuntime.voice.cancel()
    }

    /**
     * @return true when the decision may proceed.
     *
     * Which approvals ask, and what each outcome means, is
     * [SecurityRules.approvalNeedsCheck] and [SecurityRules.afterApprovalCheck],
     * from the owner's Security settings. A *dismissed* prompt refuses, a
     * check that could not be shown just now holds the decision and says so,
     * and a phone that cannot check at all - no screen lock - refuses, with
     * a notice that says how to fix it and a button that opens Android's
     * screen-lock settings (the owner's "no lock, no risky approval",
     * 2026-09-25; it used to let a risky approval through unchecked).
     */
    private suspend fun confirmed(item: PendingItem): Boolean {
        val s = currentSecurity()
        if (!SecurityRules.approvalNeedsCheck(s, item)) return true
        val outcome = withOwnerCheck { BiometricGate.confirm(this, item, s.method) }
        return when (val verdict = SecurityRules.afterApprovalCheck(s, outcome)) {
            SecurityRules.Verdict.Go -> true
            is SecurityRules.Verdict.Stop -> {
                verdict.say?.let { JarvisRuntime.setNotice(it) }
                false
            }
        }
    }

    /**
     * Approve [item], answering whether the decision actually went out - see
     * [decideAndReset], which is what reads this.
     *
     * Which way it goes is [SignedApproval.pathFor]: a risky
     * card on a paired phone with signed approvals on is signed with the
     * fingerprint or PIN (docs/PAIRING-DESIGN.md §11); a paired phone
     * without them is offered the one button that turns them on; everything
     * else - a card that is not risky, the old shared key, a PC that does
     * not know signed approvals, or a PC that could not be read - takes
     * today's way, and the PC says `no_approval_key` if it needed one.
     *
     * A SMALL card in the default mode is the one card that is risky and still
     * takes today's way: its signature would need the very fingerprint the
     * owner asked not to give for it ([SecurityRules.approveTakesSignedPath]),
     * and the PC's own rule exempts the same card from the signature.
     *
     * Both branches await their POST, because its answer is what the card
     * needs. Nothing here approves anything by itself: the gates in [confirmed] and [signedApprove] come first, and a
     * decision is only ever sent after the owner's own answer.
     */
    private suspend fun approveItem(item: PendingItem): Boolean {
        // A SMALL card in the default mode is approved by the card alone (the
        // owner's request of 2026-11-01), and a signature can only be made
        // after a fingerprint - so it goes the plain way, and the PC accepts
        // that because it reads the same rule (jarvis_owner_check.is_small).
        // Every other risky card keeps today's signed path.
        val signed = SecurityRules.approveTakesSignedPath(currentSecurity(), item)
        // needsChoice cards are refused in decide() with their own words.
        val read = if (signed && !item.needsChoice) JarvisRuntime.signedApprovalRead() else null
        return when (val path = SignedApproval.pathFor(signed, read?.state)) {
            SignedApproval.Path.PLAIN -> {
                if (confirmed(item)) {
                    // Awaited, not dispatched and answered `true`: a POST the
                    // PC did not take has to come back as "not sent" or the
                    // card keeps the `decided` flag the tap set - the same
                    // freeze the Deny path had (Android audit 2026-10-08).
                    var sent = JarvisRuntime.decide(item, approve = true) is ApiResult.Ok
                    // The owner made this action stricter on the PC: it wants
                    // the fingerprint signature, so ask for it and send again.
                    if (!sent && ApprovalRefusal.takeSignatureWanted()) {
                        val again = JarvisRuntime.signedApprovalRead()
                        val next = SignedApproval.pathFor(true, again?.state)
                        if (next == SignedApproval.Path.SIGNED) {
                            sent = signedApprove(item, again?.device)
                        } else {
                            SignedApproval.noticeFor(next)?.let { JarvisRuntime.setNotice(it) }
                        }
                    }
                    sent
                } else {
                    false
                }
            }
            SignedApproval.Path.SIGNED -> signedApprove(item, read?.device)
            SignedApproval.Path.OFFER,
            SignedApproval.Path.OFFER_AGAIN,
            SignedApproval.Path.WAITING,
            -> {
                SignedApproval.noticeFor(path)?.let { JarvisRuntime.setNotice(it) }
                false
            }
        }
    }

    /**
     * Saving a connect card (2026-12-23): the same signature a risky approval
     * needs, over the card's own words, then the typed values go to the PC.
     */
    private suspend fun signedConnectSave(
        card: com.jarvis.client.net.ConnectAccount.Card,
        typed: Map<String, String>,
    ): Pair<String, Boolean> {
        val read = JarvisRuntime.signedApprovalRead()
        val path = SignedApproval.pathFor(true, read?.state)
        val device = read?.device
        if (path != SignedApproval.Path.SIGNED || device == null) {
            val words = SignedApproval.noticeFor(path) ?: SignedApproval.OFFER_WORDS
            return "$words Turn it on in Settings, Devices." to false
        }
        val (challenge, why) = JarvisRuntime.connectChallenge(card)
        if (challenge == null) return why to false
        val key = try {
            ApprovalKey.newSignature()
        } catch (e: KeyPermanentlyInvalidatedException) {
            return SignedApproval.OFFER_AGAIN_WORDS to false
        } catch (e: Exception) {
            return SignedApproval.SIGN_FAILED to false
        }
        val s = currentSecurity()
        var result: BiometricGate.Signed? = null
        val outcome = withOwnerCheck {
            val signed = BiometricGate.sign(this, card.item(), s.method, key)
            result = signed
            signed.outcome
        }
        when (val verdict = SecurityRules.afterApprovalCheck(s, outcome)) {
            SecurityRules.Verdict.Go -> Unit
            is SecurityRules.Verdict.Stop -> return (verdict.say ?: "Not saved.") to false
        }
        val unlocked = result?.signature ?: return SignedApproval.SIGN_FAILED to false
        val der = try {
            unlocked.update(
                SignedApproval.signedMessage(
                    card.id,
                    com.jarvis.client.net.ConnectAccount.SIGN_ACTION,
                    challenge.nonce,
                    card.wordsSha256(),
                ),
            )
            unlocked.sign()
        } catch (e: java.security.GeneralSecurityException) {
            return SignedApproval.SIGN_FAILED to false
        }
        return JarvisRuntime.connectSave(
            card,
            typed,
            SignedApproval.Signature(device, challenge.nonce, SignedApproval.b64url(der)),
        )
    }

    /**
     * The signed way: a nonce from the PC, the words checked against what this
     * phone showed, the fingerprint prompt with the approval key, the signature.
     * Nothing here is logged.
     */
    private suspend fun signedApprove(item: PendingItem, device: String?): Boolean {
        if (device == null) {
            JarvisRuntime.setNotice(SignedApproval.OFFER_WORDS)
            return false
        }
        val challenge = JarvisRuntime.beginSignedApproval(item) ?: return false
        val key = try {
            ApprovalKey.newSignature()
        } catch (e: KeyPermanentlyInvalidatedException) {
            JarvisRuntime.setNotice(SignedApproval.OFFER_AGAIN_WORDS)
            return false
        } catch (e: Exception) {
            JarvisRuntime.setNotice(SignedApproval.SIGN_FAILED)
            return false
        }
        val s = currentSecurity()
        var result: BiometricGate.Signed? = null
        val outcome = withOwnerCheck {
            val signed = BiometricGate.sign(this, item, s.method, key)
            result = signed
            signed.outcome
        }
        when (val verdict = SecurityRules.afterApprovalCheck(s, outcome)) {
            SecurityRules.Verdict.Go -> Unit
            is SecurityRules.Verdict.Stop -> {
                verdict.say?.let { JarvisRuntime.setNotice(it) }
                return false
            }
        }
        val unlocked = result?.signature
        if (unlocked == null) {
            JarvisRuntime.setNotice(SignedApproval.SIGN_FAILED)
            return false
        }
        val der = try {
            unlocked.update(
                SignedApproval.signedMessage(
                    item.id,
                    item.action.orEmpty(),
                    challenge.nonce,
                    SignedApproval.wordsSha256(item),
                ),
            )
            unlocked.sign()
        } catch (e: java.security.GeneralSecurityException) {
            JarvisRuntime.setNotice(SignedApproval.SIGN_FAILED)
            return false
        }
        // Awaited, like the plain way: a refusal, or the first of two yeses,
        // has to leave the card able to be pressed again.
        return JarvisRuntime.decide(
            item,
            approve = true,
            signature = SignedApproval.Signature(device, challenge.nonce, SignedApproval.b64url(der)),
        ) is ApiResult.Ok
    }

    /**
     * Both card decisions, the one shape (Android audit 2026-10-08).
     *
     * [ApprovalCard] sets its own `decided` flag the instant either button or
     * the swipe is used, greys both buttons out, and only the `onReset` it
     * hands in clears that again. So the answer to "did this decision actually
     * leave the phone?" is the whole point of this function, and a branch that
     * cannot answer it leaves the card undecidable for the rest of its life -
     * until the owner leaves Home and comes back.
     *
     * [approveItem] and [denyItem] are awaited, never dispatched and forgotten:
     * their answers are the real outcome. Where a POST is sent, `decideDetached`
     * is not the right tool here for the same reason it was introduced - a
     * screen going away while the answer is outstanding. Launching the whole
     * decision on the runtime's scope means a rotation during the round trip
     * cannot cancel a POST already on its way, and the answer is always
     * collected; only the card's reset comes back to this screen's scope,
     * because that closure writes Compose state.
     *
     * Reset means "not sent", never "sent and refused" - rule 4. A [false]
     * answer here is a stale link, an expired card, one already on its way, a
     * cancelled fingerprint, a PC still waiting for a signature, or a POST the
     * PC refused. None of those was a decision, so the card comes back and the
     * owner may answer again; nothing is approved, retried or reported as
     * approved by clearing that flag. The refusal's own sentence is shown by
     * the call that refused ([JarvisRuntime.decide] and the security gates in
     * [confirmed]).
     *
     * A throw from either helper is "not sent" too. Nothing was approved on
     * that path and the card's own flag is the only thing left set, so
     * unlocking it is the safe direction - a decision that failed must never
     * look like one that was taken, and it must not leave the card dead
     * either.
     *
     * [scope] - the screen's own scope, the one `App()` makes with
     * `rememberCoroutineScope()` - has to be handed in (2026-10-08). Deny's
     * original body sat inside that composable, where `scope` was simply a
     * local; moving both bodies here into a plain member function left the
     * reset's `scope.launch` with nothing named `scope` to resolve to, and
     * that - not the fix's shape - is what CI refused to compile. It is a
     * parameter rather than a second scope of this function's own because the
     * reset writes Compose state that belongs to that screen: a fresh scope
     * would outlive the composition it is resetting. Deliberately the last
     * parameter, so both call sites still read
     * `decideAndReset(item, approve = ..., onReset = onReset, scope = scope)`.
     */
    private fun decideAndReset(
        item: PendingItem,
        approve: Boolean,
        onReset: () -> Unit,
        scope: CoroutineScope,
    ) {
        JarvisRuntime.launchDetached {
            val sent = try {
                if (approve) approveItem(item) else denyItem(item)
            } catch (e: Exception) {
                // Covers the runtime's scope being cancelled (the process
                // itself) as well as a bug: either way, say "not sent" and let
                // the card unlock instead of leaving the flag latched.
                false
            }
            if (!sent) scope.launch { onReset() }
        }
    }

    /**
     * Deny [item], answering whether the decision actually went out.
     *
     * [JarvisRuntime.decide] is awaited rather than [JarvisRuntime.decideDetached]
     * handed the job, because its answer is the whole point: [ApprovalCard]
     * greys both buttons and the swipe out the moment a decision is sent, and
     * only the `onReset` it passes in clears that again - see [decideAndReset],
     * which both decisions now go through. [approveItem]'s own refusals (a
     * cancelled fingerprint, a signed approval the PC is still waiting for)
     * return false for the same reason; a deny had no equivalent, so anything
     * `decide` refused before sending - a stale link, an expired card, one
     * already on its way, the PC unreachable - left the card undecidable for
     * the rest of its life (Android audit 2026-10-08).
     *
     * A deny carries no signature and no option to choose, so nothing is
     * prepared first here, unlike [approveItem].
     */
    private suspend fun denyItem(item: PendingItem): Boolean =
        JarvisRuntime.decide(item, approve = false) is ApiResult.Ok

    private fun currentSecurity(): Security = JarvisRuntime.settings.security.value

    /**
     * Runs one fingerprint or PIN check with the lock clock told about it:
     * Android's PIN screen takes Atlas out of sight, and that must not
     * count as being away ([LockSession.endCheck]).
     */
    private suspend fun withOwnerCheck(check: suspend () -> CheckOutcome): CheckOutcome {
        dropStaleFingerprint()
        lockSession.beginCheck()
        var outcome = CheckOutcome.CANCELLED
        try {
            outcome = check()
            return outcome
        } finally {
            lockSession.endCheck(outcome, SystemClock.elapsedRealtime(), currentSecurity())
            lockTick.intValue += 1
        }
    }

    /**
     * One check that is not an approval - Unlock, Show, or a loosened
     * setting - with the owner's current method. [then] runs on a confirmed
     * check; anything else ends with [onStop]'s sentence (null when the
     * owner simply dismissed it).
     */
    private fun ownerCheck(
        title: String,
        method: CheckMethod,
        whatStays: String,
        onStop: (String?) -> Unit,
        subtitle: String = "Confirm it is you.",
        then: () -> Unit,
    ) {
        if (ownerCheckBusy.value) return
        ownerCheckBusy.value = true
        lifecycleScope.launch {
            try {
                val outcome = withOwnerCheck {
                    BiometricGate.check(this@MainActivity, title, subtitle, method)
                }
                when (val verdict = SecurityRules.afterOwnerCheck(method, outcome, whatStays)) {
                    SecurityRules.Verdict.Go -> then()
                    is SecurityRules.Verdict.Stop -> onStop(verdict.say)
                }
                lockTick.intValue += 1
            } finally {
                ownerCheckBusy.value = false
            }
        }
    }

    private fun unlockApp() {
        ownerCheck(
            title = "Open Atlas",
            method = currentSecurity().method,
            whatStays = "Atlas stays locked",
            onStop = { lockMessage.value = it },
        ) {
            lockSession.unlock()
            lockMessage.value = null
        }
    }

    private fun showPrivateLists() {
        ownerCheck(
            title = "Show memory lists",
            method = currentSecurity().method,
            whatStays = "the lists stay hidden",
            onStop = { say -> say?.let { JarvisRuntime.setNotice(it) } },
        ) { lockSession.showPrivate() }
    }

    /**
     * Every Security change comes through here. Tightening is saved at once,
     * unless it would lock the owner out ([SecurityRules.refuseTightening]).
     * Loosening waits for a check with the method in force NOW - the
     * stricter one, when the method itself is what is being loosened. So does
     * any change to the lock itself ([SecurityRules.lockChanged]), and a new
     * Atlas PIN or pattern is chosen only after that check ([saveLock]).
     */
    private fun changeSecurity(to: Security) {
        val from = currentSecurity()
        if (to == from || ownerCheckBusy.value) return
        securityNotice.value = null
        val lockChanged = SecurityRules.lockChanged(from, to)
        if (lockChanged || !SecurityRules.loosens(from, to)) {
            val refused = SecurityRules.refuseTightening(to, BiometricGate.availability(this, to.method))
            if (refused != null) {
                securityNotice.value = refused
                return
            }
        }
        if (lockChanged) {
            ownerCheck(
                title = "Change your lock",
                method = from.method,
                whatStays = "nothing was changed",
                onStop = { securityNotice.value = it },
            ) {
                lifecycleScope.launch { saveLock(from, to) }
            }
            return
        }
        if (!SecurityRules.loosens(from, to)) {
            // The owner is the one holding the phone: turning the lock on
            // does not lock them out of the screen they are on.
            if (to.appLock && !from.appLock) lockSession.lockTurnedOn()
            JarvisRuntime.settings.setSecurity(to)
            lockTick.intValue += 1
            if (from.allowCapture && !to.allowCapture) {
                JarvisRuntime.setNotice("Screenshots are blocked again while the lock is on.")
            }
            return
        }
        ownerCheck(
            title = "Loosen security",
            method = from.method,
            whatStays = "nothing was changed",
            onStop = { securityNotice.value = it },
        ) {
            // Only if nothing else changed them while the prompt was up.
            if (currentSecurity() == from) {
                JarvisRuntime.settings.setSecurity(to)
                if (to.allowCapture && !from.allowCapture) {
                    JarvisRuntime.setNotice(
                        "Screenshots are allowed. Say \"block screenshots again\" to undo.",
                    )
                }
            }
        }
    }

    /**
     * A change to the lock itself, after the current lock was passed. A new
     * Atlas PIN or pattern is typed twice and saved before the setting points
     * at it; backing out changes nothing. Only the two lock fields are written,
     * so nothing changed elsewhere meanwhile is put back.
     */
    private suspend fun saveLock(from: Security, to: Security, newSecret: Boolean = false) {
        val store = AtlasLockStore(this)
        val own = to.method.ownLock
        var fingerprint = own != null && to.atlasFingerprint
        if (own != null && (newSecret || from.method != to.method)) {
            val chosen = AtlasLockPrompt.create(own)
            if (chosen == null) {
                securityNotice.value = "Nothing was changed."
                return
            }
            val saved = withContext(Dispatchers.Default) { store.save(own, chosen.secret) }
            if (!saved) {
                securityNotice.value = "That ${own.word} could not be saved, so nothing was changed."
                return
            }
            fingerprint = chosen.fingerprintToo
        }
        if (fingerprint && !store.armFingerprint()) {
            fingerprint = false
            securityNotice.value = AtlasLock.FINGERPRINT_NOT_ON
        }
        if (!fingerprint) store.disarmFingerprint()
        JarvisRuntime.settings.setSecurity(
            currentSecurity().copy(method = to.method, atlasFingerprint = fingerprint),
        )
        if (own == null) store.clear()
        lockTick.intValue += 1
    }

    /** "Change Atlas PIN" (or pattern) in Security: the current one first. */
    private fun changeOwnLock() {
        val now = currentSecurity()
        if (now.method.ownLock == null || ownerCheckBusy.value) return
        securityNotice.value = null
        ownerCheck(
            title = "Change your lock",
            method = now.method,
            whatStays = "nothing was changed",
            onStop = { securityNotice.value = it },
        ) {
            lifecycleScope.launch { saveLock(now, now, newSecret = true) }
        }
    }

    /**
     * A fingerprint added or removed since the owner allowed it with Atlas's
     * own lock: it stops counting, and Atlas says so once.
     */
    private fun dropStaleFingerprint() {
        val s = currentSecurity()
        if (s.method.ownLock == null || !s.atlasFingerprint) return
        if (AtlasLockStore(this).fingerprintSignature() != null) return
        JarvisRuntime.settings.setSecurity(s.copy(atlasFingerprint = false))
        JarvisRuntime.setNotice(AtlasLock.FINGERPRINT_CHANGED)
    }

    /**
     * Atlas came back into sight. The lock clock decides whether that
     * was long enough away to lock again ([LockSession.returned]).
     */
    override fun onStart() {
        super.onStart()
        com.jarvis.client.ui.Haptics.appVisible = true
        JarvisRuntime.setInSight(true)
        FaceQuality.used(SystemClock.uptimeMillis())
        if (JarvisRuntime.isInitialized) {
            JarvisRuntime.voice.appReturned()
            lockSession.returned(SystemClock.elapsedRealtime(), currentSecurity())
            lockTick.intValue += 1
        }
    }

    /** Any touch or key anywhere in Atlas: the face is not alone ([com.jarvis.client.face.FaceEase]). */
    override fun onUserInteraction() {
        super.onUserInteraction()
        FaceQuality.used(SystemClock.uptimeMillis())
    }

    /** A drag or a fling is motion: every touch keeps the fast screen rate a little longer. */
    override fun dispatchTouchEvent(ev: MotionEvent): Boolean {
        DisplayRate.touched()
        return super.dispatchTouchEvent(ev)
    }

    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        DisplayRate.touched()
        return super.dispatchKeyEvent(event)
    }

    override fun onStop() {
        super.onStop()
        com.jarvis.client.ui.Haptics.appVisible = false
        // A rotation is not "away" for the Home-only reads either.
        if (!isChangingConfigurations) JarvisRuntime.setInSight(false)
        // A rotation stops and restarts the activity. That is not "away".
        if (!isChangingConfigurations) lockSession.left(SystemClock.elapsedRealtime())
        // Leaving Atlas closes its own PIN screen, as Android closes its prompt.
        if (!isChangingConfigurations) com.jarvis.client.ui.approval.AtlasLockPrompt.cancel()
    }

    override fun onResume() {
        super.onResume()
        permissionTick.intValue += 1
        // LM-3A: the owner may just have come back from Android's app settings
        // page. Read the microphone afresh so a granted one clears the Live
        // card's banner (and a revoked one, Android 17, raises it again).
        refreshLiveMicBlocked()
        // The rate can change under us — battery saver, brightness, heat — and
        // nothing reports why, so re-read rather than trust the request.
        DisplayRate.refresh(this)
        // ...and read back what the panel did with the owner's own pick, so the
        // "Screen refresh rate" row shows the truth after the phone has been in
        // someone else's hands (the phone's own display settings, battery
        // saver). It also re-sends the request, because a mode picked earlier
        // can have been dropped while the app was away.
        DisplayRate.setChosenHz(JarvisRuntime.appearance.screenRate.value)
        DisplayRate.applyChosen(this, window.peekDecorView())
        if (JarvisRuntime.isInitialized) dropStaleFingerprint()
        if (JarvisRuntime.isPaired()) {
            // Cheap, and safe to call on resume — the doc says so explicitly.
            lifecycleScope.launch { JarvisRuntime.refreshStatus() }
            JarvisRuntime.resumeHandsfree()
            // Battery both ways: tell the PC how full this phone is. A number
            // and charging or not; quiet if the PC says no.
            lifecycleScope.launch { JarvisRuntime.reportBattery(this@MainActivity) }
            // The approval queue is the one list the PC settles on its own
            // while the phone was away. Since 2026-10-28 the gate runs its
            // expiry sweep on every read (`jarvis_gate._expire_overdue`), so
            // a card whose deadline passed while Atlas sat in the background
            // is simply no longer in the answer — but the list on screen is a
            // copy, and nothing told it to re-read. That left the owner
            // reopening Atlas onto the same expired cards, with nothing on
            // the card and nothing on the screen to clear them ("there is
            // approval cards that are expired, how do I clear them easily
            // from my android phone", 2026-10-28). A read: it approves,
            // denies and clears nothing.
            lifecycleScope.launch { JarvisRuntime.refreshPending() }
            // Coming back to a link that is "Catching up…" reconnects at
            // once, the same forced reconnect as Home's Retry (phone
            // walk-through, 2026-09-27). After the phone slept the socket is
            // often half-dead, and nothing used to replace it until a 90
            // second read timeout noticed - so the owner opened Atlas to an
            // approval they could not act on and no sign anything was being
            // done. Only for that state (LinkWords.reconnectOnReturn): the
            // stream is already running in this process, so no service start
            // is needed, and after the forced restart the link reads
            // "reconnecting", so returning from a permission prompt a moment
            // later does not force a second one. Approves nothing; acting
            // stays blocked until the link is trusted (rule 4).
            if (JarvisRuntime.isInitialized &&
                LinkWords.reconnectOnReturn(
                    link = JarvisRuntime.link.value,
                    stale = JarvisRuntime.stale.value,
                    reason = JarvisRuntime.linkDetail.value,
                )
            ) {
                JarvisRuntime.startStream(force = true)
            }
        }
        // Picture-in-picture (2026-10-30, docs/PIP-DESIGN.md §3): the window's
        // parameters are re-armed on every resume. The setting or the Live
        // session may have changed while another screen was in front, and
        // auto-enter must stop the moment the owner picks Off - the escape from
        // a window he did not mean to get (§8's own risk note). Reads state and
        // sets the window's own parameters; it neither opens the app nor
        // enters PiP.
        syncPipPresence()
        if (JarvisRuntime.isInitialized) {
            runCatching { setPictureInPictureParams(buildPipParams(pipLayoutNow())) }
        }
    }

    // ------------------------------------------------------------------
    //   Picture-in-picture (2026-10-30, docs/PIP-DESIGN.md)
    // ------------------------------------------------------------------

    /**
     * Android has entered or left the picture-in-picture window (§3).
     *
     * While it is up the app draws the PiP layout instead of its current screen
     * (`App()` reads [pipNow]); leaving it puts the real screen back, on the
     * same screen it left - this activity is `singleTask` and nothing here
     * navigates. [PipPresence] is set for one reason: the Floating Atlas
     * overlay hides its own window while this one is up and shows it again when
     * it ends (§2.2) - it yields rather than stopping, so the setting is never
     * touched.
     */
    override fun onPictureInPictureModeChanged(
        isInPictureInPictureMode: Boolean,
        newConfig: Configuration,
    ) {
        super.onPictureInPictureModeChanged(isInPictureInPictureMode, newConfig)
        pipNow.value = isInPictureInPictureMode
        PipPresence.setUp(isInPictureInPictureMode)
        // The aspect ratio can change with the layout (mode 2 is taller; a
        // running Live session takes the window over, §2.4), and Android asks
        // for the new parameters the moment the window is up.
        if (JarvisRuntime.isInitialized) {
            runCatching { setPictureInPictureParams(buildPipParams(pipLayoutNow())) }
        }
    }

    /**
     * Below Android 12 the window is reached from here, because auto-enter does
     * not exist yet; from Android 12 up `setAutoEnterEnabled(true)` in
     * [buildPipParams] already drops the app into the window when the owner
     * swipes home, which is the Maps behaviour he asked for.
     *
     * **This branch cannot run on any phone this build supports**: `minSdk` is
     * 33, so every supported phone is Android 13+. It is written down rather
     * than assumed, exactly as `docs/PIP-DESIGN.md` §3 says - the sentence in
     * that document is about a fallback nobody should need, and a fallback
     * nobody can reach is only honest if the code says so.
     */
    override fun onUserLeaveHint() {
        super.onUserLeaveHint()
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.S &&
            Build.VERSION.SDK_INT >= Build.VERSION_CODES.O &&
            !pipNow.value &&
            JarvisRuntime.isInitialized &&
            JarvisRuntime.settings.pipMode.value != PipMode.OFF &&
            !figureTakesOver()
        ) {
            runCatching {
                enterPictureInPictureMode(buildPipParams(pipLayoutNow()))
            }
        }
    }

    /** The layout the window would draw right now, from the same pure rule. */
    private fun pipLayoutNow(): PipLayout = PipLayout.fromState(
        mode = if (JarvisRuntime.isInitialized) JarvisRuntime.settings.pipMode.value else PipMode.OFF,
        liveRunning = JarvisRuntime.isInitialized && JarvisRuntime.liveOnHere(),
        privateHidden = lockSession.privateHidden(currentSecurity()),
        appLock = lockSession.locked(currentSecurity()),
    )

    /** One place that sets both the presence flag the overlay reads and the parameters. */
    private fun syncPipPresence() {
        PipPresence.setUp(isInPictureInPictureMode)
    }

    /**
     * THE PiP PARAMETERS, and the ONLY place they are built.
     *
     * EXACTLY ONE ACTION, and it is [PipWords.EXPAND] (§9.4): the window's one
     * job on a tap is to bring the real app back. There is deliberately no
     * Approve, no Deny, no Forget, no Send and no "keep this fact" - a PiP
     * window is glanceable, Android can move or cover it, and a decision in it
     * would be one accidental tap away from acting (§5). `PipTest` reads this
     * function's source and fails the build if a second action ever appears
     * here, which is the whole reason it is one small function.
     *
     * The aspect ratio is the layout's own: modes 1 and 3 are about 16:9, mode
     * 2 is taller (9:16) because it is a short list (§3).
     *
     * AUTO-ENTER IS KEYED ON THE STORED MODE, never on the layout. That split
     * is the F-13 fix (2026-10-31): the layout also answers the privacy
     * question, so `layout != PipLayout.OFF` armed auto-enter for an Off mode
     * whenever "Hide memory lists and chat history" was on (the layout was
     * HIDDEN), and a window appeared after Home and after a fresh start. The
     * setting decides whether a window may exist; the layout only decides what
     * it draws - and [PipLayout.HIDDEN] must stay enterable when the mode IS on
     * (design §7 step 9: the locked window says its one sentence).
     */
    private fun buildPipParams(layout: PipLayout): PictureInPictureParams {
        val expand = RemoteAction(
            Icon.createWithResource(this, R.drawable.ic_notification),
            PipWords.EXPAND,
            PipWords.EXPAND,
            PendingIntent.getActivity(
                this,
                0,
                Intent(this, MainActivity::class.java)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
                PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE,
            ),
        )
        // The ONE thing that may arm the window: the owner's setting, read at
        // the moment the parameters are built. Never a layout, and never a
        // default (F-13: a default is how an Off mode armed itself).
        val enterable = JarvisRuntime.isInitialized &&
            JarvisRuntime.settings.pipMode.value != PipMode.OFF && !figureTakesOver()
        return PictureInPictureParams.Builder()
            .setAspectRatio(Rational(layout.aspectW, layout.aspectH))
            .setActions(listOf(expand))
            .setAutoEnterEnabled(enterable)
            .build()
    }

    /** "Hang out on my screen" shows the figure instead of the small window ([HangOut]). */
    private fun figureTakesOver(): Boolean {
        if (!JarvisRuntime.isInitialized) return false
        val extras = com.jarvis.client.face.FaceExtras.of(JarvisRuntime.appearance.animal.value?.extras)
            ?: com.jarvis.client.face.ExtrasNow.doc
        return com.jarvis.client.data.HangOut.replacesSmallWindow(
            wanted = com.jarvis.client.data.HangOut.wanted(
                extras, JarvisRuntime.settings.hangClosed.value, System.currentTimeMillis(),
            ),
            mayDrawOverApps = Settings.canDrawOverlays(this),
            hasFace = com.jarvis.client.face.LooseFace.now() != null,
        )
    }

    /** Applies [buildPipParams] for [layout] and never lets a stale window throw. */
    private fun applyPipParams(layout: PipLayout) {
        runCatching { setPictureInPictureParams(buildPipParams(layout)) }
    }

    /**
     * Android's own screen-lock settings, from the notice that a risky
     * approval was refused because this phone has no screen lock. The
     * general Security page if this phone has no such screen.
     */
    private fun openLockSettings() {
        runCatching { startActivity(Intent(Settings.ACTION_SECURITY_SETTINGS)) }.onFailure {
            runCatching { startActivity(Intent(Settings.ACTION_SETTINGS)) }
        }
    }

    /**
     * The client-latest release page, in the phone's own browser. The
     * address is fixed in [UpdateCheck.RELEASE_PAGE], never taken from
     * GitHub's answer. Nothing is downloaded here: installing stays the
     * owner's own step, as it always was.
     */
    private fun openReleasePage() {
        runCatching { startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(UpdateCheck.RELEASE_PAGE))) }
            .onFailure { JarvisRuntime.setNotice("No browser on this phone could open the release page.") }
    }

    /**
     * "Draw over other apps" for the Overlay path of "Floating Atlas"
     * ([FloatingAvatarSection]'s own explanation is shown first, always -
     * this is only ever called from its button). Android's own screen, with
     * its own warning about this permission; never granted silently, and
     * the `LaunchedEffect(floatingAvatar, tick)` above keeps reading the
     * real answer either way.
     */
    private fun requestOverlayPermission() {
        val intent = Intent(
            Settings.ACTION_MANAGE_OVERLAY_PERMISSION,
            Uri.parse("package:$packageName"),
        )
        runCatching { startActivity(intent) }.onFailure {
            runCatching { startActivity(Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION)) }
        }
    }

    /**
     * Android's own "Notification access" screen
     * (`Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS`), for "reading
     * phone notifications". `PhoneNotificationsPlate.kt`'s own explanation
     * of what this OS-level access actually grants is shown BEFORE this is
     * ever called, always - it is unusually broad (every notification, on
     * every app, once granted), unlike an ordinary runtime permission
     * dialog, and there is no direct way to grant it: only this screen,
     * only the owner's own tap. `notificationAccessGranted` keeps reading
     * the real answer either way, the same pattern `overlayGranted` above
     * already follows.
     */
    private fun openNotificationAccessSettings() {
        runCatching { startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS)) }
            .onFailure { runCatching { startActivity(Intent(Settings.ACTION_SETTINGS)) } }
    }

    /**
     * Android's own per-app notification screen, under Atlas's own entry -
     * where this phone's per-kind switches really are, because the app's
     * channels (alarm, schedule, approval, handoff) are Android's own
     * ([com.jarvis.client.service.ScheduleNotifier], `ApprovalNotifier`,
     * `HandoffNotifier`).
     *
     * The owner's decision of 2026-10-09 was to point at this screen from
     * Settings ("Notifications from Atlas") rather than build a second copy
     * of the PC's Notifications card, which would then have to agree with
     * Android's own settings and could drift. This phone's own screen for it
     * was seen working in the device tour of the same day ("Allow
     * notifications" opened Atlas's page in Android's Settings).
     *
     * @return whether a screen actually opened, so the caller on Platform
     *   checks can fall back to the permission prompt when this phone has
     *   neither screen.
     */
    private fun openAppNotificationSettings(): Boolean {
        val intent = Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
            .putExtra(Settings.EXTRA_APP_PACKAGE, packageName)
        if (runCatching { startActivity(intent) }.isSuccess) return true
        return runCatching { startActivity(Intent(Settings.ACTION_SETTINGS)) }.isSuccess
    }

    /**
     * Opens the platform's own exemption dialog. Never granted silently, and the
     * readiness screen keeps reporting the real state either way.
     */
    private fun requestBatteryExemption() {
        val intent = Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS)
            .setData(Uri.parse("package:$packageName"))
        runCatching { startActivity(intent) }.onFailure {
            runCatching {
                startActivity(Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS))
            }
        }
    }

    /**
     * Opens the system's own "make Atlas the assistant app" dialog, and says
     * what happened when it will not.
     *
     * `RoleManager.createRequestRoleIntent` is the only way onto this dialog -
     * there is no direct grant, and there should not be one: choosing the
     * assistant app is the owner's decision, made in the system's own UI,
     * the same as every other role request on the platform.
     *
     * It used to return silently on both failure paths, so the button looked
     * dead while the card said the owner needed the role (device tour,
     * 2026-10-09). Both paths report now, and
     * [openAssistantSettings] is the second route the card offers beside it,
     * because that is the one that works on a phone which refuses the request.
     */
    private fun requestAssistantRole() {
        val rm = getSystemService(RoleManager::class.java)
        val available = rm != null &&
            runCatching { rm.isRoleAvailable(RoleManager.ROLE_ASSISTANT) }.getOrDefault(false)
        if (!available) {
            assistantRoleNote.value = "This phone's Android does not offer Atlas the " +
                "assistant role, so there is nothing to ask it for. Tap Open Android's " +
                "assistant settings to see whether it can be picked there."
            return
        }
        val intent = rm!!.createRequestRoleIntent(RoleManager.ROLE_ASSISTANT)
        if (!runCatching { assistantRolePermission.launch(intent) }.isSuccess) {
            assistantRoleNote.value = ASSISTANT_ROLE_NOT_DONE
        }
    }

    /**
     * Android's own screen for choosing the assistant app - the route that
     * worked on the owner's phone when the role request did not (measured
     * 2026-10-09: `ACTION_VOICE_INPUT_SETTINGS` resolves to ColorOS's
     * `Settings$ManageAssistActivity` there, which is where the assistant app
     * is picked). Falls back to the default-apps list and then to Settings
     * itself, so the button always opens something rather than nothing - the
     * same runCatching ladder [requestBatteryExemption] uses.
     */
    private fun openAssistantSettings() {
        runCatching { startActivity(Intent(Settings.ACTION_VOICE_INPUT_SETTINGS)) }
            .onFailure {
                runCatching { startActivity(Intent(Settings.ACTION_MANAGE_DEFAULT_APPS_SETTINGS)) }
                    .onFailure { runCatching { startActivity(Intent(Settings.ACTION_SETTINGS)) } }
            }
    }

    companion object {
        /**
         * Saved-instance-state key for the Quick note sheet's open flag - see
         * [onSaveInstanceState]. Namespaced like the actions below, and it
         * carries no note text: only whether the sheet is open.
         */
        /** Once a run of the app: a second window or a return does not replay it. */
        private var startupPlayed = false

        private const val STATE_QUICK_NOTE_OPEN = "com.jarvis.client.state.QUICK_NOTE_OPEN"

        /** Fired by [com.jarvis.client.widget.QuickLinkWidget]'s Mic action. */
        const val ACTION_START_VOICE = "com.jarvis.client.action.START_VOICE"

        /** Fired by [com.jarvis.client.widget.QuickLinkWidget]'s Note action. */
        const val ACTION_QUICK_NOTE = "com.jarvis.client.action.QUICK_NOTE"

        /** Fired by the "your morning briefing is ready" notification ([com.jarvis.client.service.ScheduleNotifier]). */
        const val ACTION_OPEN_BRIEFING = "com.jarvis.client.action.OPEN_BRIEFING"

        /**
         * Fired by a finished background job's notification
         * ([com.jarvis.client.service.ScheduleNotifier.postJobDone]): open the
         * Work pane, where the result is. Navigation only - the notification
         * carried the job's label and state and never its words, and nothing
         * here collects, answers or approves anything.
         */
        const val ACTION_OPEN_WORK = "com.jarvis.client.action.OPEN_WORK"

        /**
         * Fired by the calendar widget's tap ([com.jarvis.client.widget.CalendarWidget]):
         * open the Calendar screen.
         */
        const val ACTION_OPEN_CALENDAR = "com.jarvis.client.action.OPEN_CALENDAR"

        /** Home-screen widget taps (widget/WidgetTaps.kt): navigation only. */
        const val ACTION_OPEN_HOME = "com.jarvis.client.action.OPEN_HOME"
        const val ACTION_OPEN_HABITS = "com.jarvis.client.action.OPEN_HABITS"
        const val ACTION_OPEN_WIDGETS = "com.jarvis.client.action.OPEN_WIDGETS"

        /**
         * Fired by the calendar widget's tap while the feature is switched off:
         * open Settings at the calendar's own row, which is the one control that
         * turns it back on (design decision D5).
         */
        const val ACTION_OPEN_CALENDAR_SETTINGS = "com.jarvis.client.action.OPEN_CALENDAR_SETTINGS"

        /** Fired by the Atlas Live notification ([com.jarvis.client.service.LiveService]). */
        const val ACTION_OPEN_LIVE = "com.jarvis.client.action.OPEN_LIVE"

        /** The assistant gesture looked at the screen: open Home. See [readLookIntent]. */
        const val ACTION_OPEN_LOOK = "com.jarvis.client.action.OPEN_LOOK"

        /**
         * The "\"Hey Atlas\" is off since the phone restarted" notification's
         * tap ([com.jarvis.client.service.WakeResumeNotifier]): start "Listen
         * on this phone" from here, once App lock (if on) has been passed.
         */
        const val ACTION_RESUME_LISTENING = "com.jarvis.client.action.RESUME_LISTENING"

        /** An empty Quick Settings tile slot's tap: Settings, at "Quick Settings tiles". */
        const val ACTION_OPEN_TILE_SETTINGS = "com.jarvis.client.action.OPEN_TILE_SETTINGS"

        /** Fired by the Atlas Live tile ([com.jarvis.client.service.LiveTileService]): start Live. */
        const val ACTION_START_LIVE = "com.jarvis.client.action.START_LIVE"

        /** Fired by "Live ended - Resume" ([com.jarvis.client.service.LiveService.showResume]). */
        const val ACTION_RESUME_LIVE = "com.jarvis.client.action.RESUME_LIVE"

        /** Fired by the "a website needs you" alert ([com.jarvis.client.service.HandoffNotifier]). */
        const val ACTION_OPEN_HANDOFF = "com.jarvis.client.action.OPEN_HANDOFF"

        /** A tap on "Update Atlas on this phone?" ([com.jarvis.client.service.PhoneUpdateNotifier]). */
        const val ACTION_UPDATE_PHONE = "com.jarvis.client.action.UPDATE_PHONE"

        /** The activity-alias the "Talk about this in Live" share entry opens this activity as. */
        const val SHARE_TO_LIVE = ".ShareToLive"
    }
}

/**
 * Whether a pairing attempt is in flight. Read and written as `busy` in
 * `App()`'s pairing branch.
 *
 * Neither saveable nor `remember`ed, on purpose. `busy` is cleared in
 * exactly one place: the `finally` of the handshake coroutine, which runs in
 * `rememberCoroutineScope()` and is cancelled with the composition.
 *
 * Saveable was tried first and was wrong: a rotation mid-pair killed the
 * coroutine while a saved `busy = true` came back with the new one, and
 * Connect stayed disabled behind a spinner until a force-stop.
 *
 * `remember` was wrong the other way. A cancelled attempt does not stop at
 * once: the network call already under way finishes first (up to the short
 * call timeout), and only then does the `finally` put the old desktop and
 * token back. A remembered flag came back `false` with the new composition,
 * so for that stretch Connect and "Keep current desktop" were live again
 * while the new, unchecked pair was still the saved one.
 *
 * Here the flag has the same lifetime as the work that clears it: both live
 * as long as the process, and the `finally` always runs. If the process dies,
 * the work is gone and the flag starts `false` again.
 */
private val pairingBusy = mutableStateOf(false)

/**
 * What the Digital assistant card says when Android did not hand the role
 * over. Deliberately true of both shapes of "no": the owner declining the
 * system's own dialog, and a phone that refuses to show one at all. It names
 * the second button in the same card, which is the route that works on the
 * owner's handset.
 */
private const val ASSISTANT_ROLE_NOT_DONE =
    "Android has not made Atlas your assistant. Use Open Android's assistant " +
        "settings and pick Atlas there."

/**
 * The app lock's clock ([LockSession]): whether Atlas is unlocked and
 * whether Mind's memory lists are showing. Process-wide for the same reason
 * as [pairingBusy]: a rotation builds a new activity and must neither unlock
 * nor relock. Never saved - a new process always starts locked when the
 * app lock is on.
 */
private val lockSession = LockSession()

/**
 * Would App lock lock Atlas now? Atlas Live on this phone ends then
 * (JarvisRuntime's Live watcher; docs/LIVE-DESIGN.md): the owner may talk
 * with the Live screen away from them, but not past the point the app would
 * ask for the fingerprint or PIN again. Changes nothing.
 */
internal fun appLockWouldLock(nowMs: Long, security: com.jarvis.client.data.Security): Boolean =
    lockSession.wouldLock(nowMs, security)

/** How long the restart notice's tap waits for the link before asking the desktop anyway. */
private const val RESUME_LINK_WAIT_MS = 8_000L

/** How long after tapping the restart notice listening may still start (App lock in between). */
private const val RESUME_REQUEST_FRESH_MS = 2 * 60 * 1000L

/** SettingsScreen's key for "Quick Settings tiles" (its SETTINGS_ITEM_INDEX). */
private const val QUICK_TILES_SECTION = "quick-tiles"

/** How often, while the app stays open, the once-a-day update check is looked at. */
private const val UPDATE_RECHECK_MS = 60 * 60 * 1000L

/** How long to wait before re-offering a theme the dwell window refused. */
private const val THEME_RETRY_MS = 600L

/**
 * How often the refresh-rate choice is re-checked while it can still change on
 * its own (THINKING's time limit, battery saver, heat). Slow enough to cost
 * nothing, quick enough that battery saver lets go of 120 Hz within moments.
 */
private const val RATE_RECHECK_MS = 2_000L

/**
 * The stream's reason for a 401/403, exactly as `net/EventStream.kt` writes it.
 * Matched as a string because that is all `linkDetail` carries.
 */
private const val TOKEN_REFUSED_DETAIL = "Token refused"

/**
 * How long a notification-focused approval stays marked on the home list.
 *
 * Long enough to land on, short enough that tapping the same notification
 * again re-runs the scroll rather than finding the id already set.
 */
private const val FOCUS_HOLD_MS = 8_000L
