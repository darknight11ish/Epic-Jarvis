package com.jarvis.client.ui.screens

import androidx.compose.ui.semantics.selected
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.selection.toggleable
import androidx.compose.material3.Checkbox
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.net.ApiError
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.AutoLearn
import com.jarvis.client.net.KeptQuiet
import com.jarvis.client.net.LearningRow
import com.jarvis.client.net.MemoryErase
import com.jarvis.client.net.MemoryProfile
import com.jarvis.client.net.MemoryShared
import com.jarvis.client.ui.parts.Gap
import com.jarvis.client.ui.parts.Pill
import com.jarvis.client.ui.parts.Plate
import com.jarvis.client.ui.parts.Quiet
import com.jarvis.client.ui.parts.Section
import com.jarvis.client.ui.parts.liveStatus
import com.jarvis.client.ui.theme.LocalChrome
import kotlinx.coroutines.launch
import java.time.LocalDate
import java.time.ZoneId

/**
 * The automatic-learning switches ([AutoLearn], docs/JARVIS-API.md
 * section 19), drawn inside "What Atlas remembers" under the learning
 * switch, where the desktop puts them too (Brain -> Memory). The third one
 * (2026-11-02, "Save facts even when Atlas had to reword them") is the same
 * shape: off by default, ON is one approval card, OFF is immediate.
 *
 * Turning any of them ON raises one approval card on the PC and reads
 * "Waiting for your approval" while that card is in the queue - found by its
 * action, so a card raised on the desktop counts too. ON is greyed while the link is
 * down or stale, and the runtime refuses it again ([JarvisRuntime.setAutoLearn]).
 * OFF always goes - including while an ON card waits, which withdraws that
 * card ([JarvisRuntime.autoWithdrawn]). Never a second ON while one waits,
 * and nothing before the PC has said which way a switch is.
 *
 * @param learningOn the background learning switch above these, which
 *   "Learn automatically" depends on.
 * @param refresh goes up when the plate's own Refresh is pressed.
 */
@Composable
internal fun AutoLearnSwitches(canAct: Boolean, learningOn: Boolean?, refresh: Int) {
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    var reads by remember { mutableIntStateOf(0) }
    var status by remember { mutableStateOf<AutoLearn.Status?>(null) }
    var unsupported by remember { mutableStateOf(false) }
    var readError by remember { mutableStateOf<String?>(null) }
    var busy by remember { mutableStateOf<AutoLearn.Which?>(null) }
    var said by remember { mutableStateOf<String?>(null) }

    val queue by JarvisRuntime.pending.collectAsState()
    val withdrawn by JarvisRuntime.autoWithdrawn.collectAsState()
    val cards = queue.map { it.id to it.action }
    // A card leaving the queue (approved, denied or expired) reads the
    // switches again, so the lines say what really happened. One entry per
    // switch, so the third (2026-11-02) needed no second pair of flags.
    val waitingNow = AutoLearn.Which.entries
        .filter { AutoLearn.cardWaiting(cards, it, withdrawn) }
        .toSet()
    var seen by remember { mutableStateOf(emptySet<AutoLearn.Which>()) }
    LaunchedEffect(waitingNow) {
        val left = seen.any { it !in waitingNow }
        seen = waitingNow
        if (left) reads += 1
    }
    LaunchedEffect(reads, refresh) {
        when (val r = JarvisRuntime.autoLearnSettings()) {
            is ApiResult.Ok -> {
                status = AutoLearn.status(r.value)
                unsupported = false
                readError = null
            }
            is ApiResult.Failed -> {
                // The list's answer carries the two switches too, so they can
                // still say which way they are.
                when (val l = JarvisRuntime.autoFacts(limit = 1)) {
                    is ApiResult.Ok -> {
                        status = AutoLearn.statusFromList(l.value)
                        unsupported = false
                        readError = null
                    }
                    is ApiResult.Failed -> {
                        unsupported = r.error == ApiError.NotFound && l.error == ApiError.NotFound
                        readError = if (unsupported) null else
                            AutoLearn.readFailure(r.error) ?: JarvisRuntime.noticeFor(r.error)
                    }
                }
            }
        }
    }

    if (unsupported) {
        Text(
            "Your PC's Atlas does not have automatic learning yet.",
            style = MaterialTheme.typography.bodySmall,
            color = chrome.textLo,
        )
        return
    }
    for (which in AutoLearn.Which.entries) {
        val cardInQueue = which in waitingNow
        val switch = AutoLearn.switchState(status, which, cardInQueue)
        // ONE READ, ONE ROW (the 2026-11-18 settings audit): the tick, the
        // enabled rule and the sentence come from LearningRow, so a "Couldn't
        // tell" line can never sit beside a switch drawn as a definite off -
        // UNKNOWN is checked = null and draws no switch at all.
        val row = LearningRow.auto(
            which = which,
            switch = switch,
            learningOn = learningOn,
            autoOn = status?.auto,
            canAct = canAct,
            busy = busy != null,
        )
        Gap(8)
        SwitchRow(
            title = which.title,
            detail = which.under,
            checked = row.checked,
            enabled = row.enabled,
            onChange = { want ->
                // Never a second ON while one waits.
                if (AutoLearn.mayPress(switch, want)) {
                    busy = which
                    said = null
                    scope.launch {
                        try {
                            said = JarvisRuntime.setAutoLearn(which, want)
                        } finally {
                            busy = null
                            reads += 1
                        }
                    }
                }
            },
        )
        Text(
            if (busy == which) "Asking your PC…" else row.words,
            style = MaterialTheme.typography.bodySmall,
            color = if (switch == AutoLearn.Switch.WAITING) chrome.warnInk else chrome.textMid,
        )
        AutoLearn.lastLine(status?.last(which), switch)?.let {
            Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
        }
        AutoLearn.lastDetail(status?.last(which), switch)?.let {
            Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
        }
        // The PC's own words when its settings file is damaged (both
        // switches then read off) - under "Learn automatically", once.
        if (which == AutoLearn.Which.AUTO) {
            AutoLearn.whyLine(status)?.let {
                Text(it, style = MaterialTheme.typography.bodySmall, color = chrome.warnInk)
            }
        }
    }
    readError?.let {
        Text("Couldn't read these switches: $it", style = MaterialTheme.typography.labelSmall,
            color = chrome.warnInk)
    }
    said?.let {
        Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid,
            modifier = Modifier.liveStatus())
    }
}

/**
 * "Saved automatically" on Mind - every fact Atlas saved without a card,
 * newest first, with "Load older", a small "said aloud" mark for voice, and
 * a Forget on each. Forget asks first ([AutoLearn.FORGET_CONFIRM], one
 * wording for both apps), and is held while the link is down or stale, like
 * the desktop's. Beside it, "Erase the words" (the owner's decision,
 * 2026-09-24; [MemoryErase]): the fact's words wiped from the PC for good,
 * its dates kept - asked first in both apps' words, held the same way. One
 * line under the title says History's Delete does not forget a fact
 * ([AutoLearn.HISTORY_NOTE]). First on each row, Pin or Unpin ("Always keep
 * in mind", [MemoryProfile], 2026-09-24): no confirm - the owner's own tap,
 * which Unpin takes back - held on a stale link like the other two, and
 * shown only once the PC has said which facts are pinned
 * ([JarvisRuntime.pinnedIds]).
 *
 * Read from the PC when Mind shows it, on Refresh, after a Forget, and on
 * every `memory_saved` event ([JarvisRuntime.autoTick]) - a read again keeps
 * the older pages "Load older" brought in ([AutoLearn.refreshed]). Nothing
 * of it is kept on the phone.
 *
 * "Hide memory lists and chat history" (Security) replaces it with
 * [HiddenSection] until Show is confirmed, like Mind's other memory lists.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun SavedAutomaticallySection(
    canAct: Boolean,
    privateHidden: Boolean,
    showPrivateBusy: Boolean,
    onShowPrivate: () -> Unit,
    /** Brings Brain's Topics into view (the link on "N facts kept, hidden"); null draws no link. */
    onOpenTopics: (() -> Unit)? = null,
) {
    if (privateHidden) {
        HiddenSection(AutoLearn.TITLE, busy = showPrivateBusy, onShow = onShowPrivate)
        return
    }
    val chrome = LocalChrome.current
    val scope = rememberCoroutineScope()
    val zone = remember { ZoneId.systemDefault() }
    val today = LocalDate.now(zone)
    val tick by JarvisRuntime.autoTick.collectAsState()
    var reads by remember { mutableIntStateOf(0) }
    var facts by remember { mutableStateOf<List<AutoLearn.Fact>?>(null) }
    var mayHaveOlder by remember { mutableStateOf(false) }
    var readError by remember { mutableStateOf<String?>(null) }
    var loadingOlder by remember { mutableStateOf(false) }
    var confirmId by remember { mutableStateOf<Long?>(null) }
    var confirmEraseId by remember { mutableStateOf<Long?>(null) }
    // "Also delete the chat it came from" (the owner's decision, 2026-09-27):
    // a checkbox on the erase confirm, reset to unchecked each time a new
    // fact's confirm opens.
    var alsoDeleteChat by remember { mutableStateOf(false) }
    // Which chat the fact being erased came from (GET /api/memory/fact-chat,
    // the chat audit 2026-09-28): the checkbox names it; with none on record
    // there is nothing to offer; a PC that cannot say asks as before.
    // Null while it is being read.
    var eraseChat by remember { mutableStateOf<Pair<Boolean, com.jarvis.client.net.ChatLog.FactChat?>?>(null) }
    LaunchedEffect(confirmEraseId) {
        eraseChat = null
        val id = confirmEraseId ?: return@LaunchedEffect
        eraseChat = JarvisRuntime.factChat(id)
    }
    // How many OTHER facts the chat taught: deleting the chat forgets none of them.
    var otherFacts by remember { mutableStateOf(0) }
    LaunchedEffect(confirmEraseId, eraseChat) {
        otherFacts = 0
        val id = confirmEraseId ?: return@LaunchedEffect
        val chatId = eraseChat?.second?.id ?: return@LaunchedEffect
        val got = JarvisRuntime.chatFacts(chatId)
        if (got.available) {
            otherFacts = if (got.hiddenCount > 0) (got.hiddenCount - 1).coerceAtLeast(0) else got.facts.count { it.id != id }
        }
    }
    var busyId by remember { mutableStateOf<Long?>(null) }
    // The optional All / Facts / Preferences filter; All unless picked.
    var kind by rememberSaveable { mutableStateOf("All") }
    // Which of the four the busy row is doing, for its label.
    var erasing by remember { mutableStateOf(false) }
    var pinning by remember { mutableStateOf(false) }
    var sharing by remember { mutableStateOf(false) }
    // 2026-12-13: "Bring it up again" on a fact kept quiet.
    var unquieting by remember { mutableStateOf(false) }
    // 2026-12-22: "Undo" on a correction Atlas made at once.
    var undoing by remember { mutableStateOf(false) }
    // "Always keep in mind": which facts are pinned, as the PC last said.
    val pinned by JarvisRuntime.pinnedIds.collectAsState()
    val profileTick by JarvisRuntime.profileTick.collectAsState()
    // "Between us": which facts are tagged, as the PC last said.
    val shared by JarvisRuntime.sharedIds.collectAsState()
    val sharedTick by JarvisRuntime.sharedTick.collectAsState()
    var said by remember { mutableStateOf<String?>(null) }
    // "Learn automatically", as the list's own answer says it: the empty
    // list says so when it is off.
    var autoOn by remember { mutableStateOf<Boolean?>(null) }
    // Topic controls (docs/JARVIS-API.md section 107): facts of an Off topic the PC
    // left out of this list, and the topic list to tag "Learn, but don't use" facts.
    var topicsHidden by remember { mutableIntStateOf(0) }
    var topicView by remember { mutableStateOf<com.jarvis.client.net.Topics.View?>(null) }
    val anyTopic = facts?.any { it.topic != null } == true
    LaunchedEffect(anyTopic, reads, tick) {
        topicView = if (!anyTopic) null else {
            (JarvisRuntime.topicsRead(com.jarvis.client.net.Topics.TOPICS_PATH) as? ApiResult.Ok)
                ?.let { com.jarvis.client.net.Topics.view(it.value.body) }
        }
    }

    // Read here as well as in its own section: that one may be off screen
    // (not composed), and these rows still need to say Pin or Unpin.
    LaunchedEffect(reads, profileTick) {
        JarvisRuntime.memoryProfile()
    }
    // Same reasoning, for "Between us" and its toggle on this list's rows.
    LaunchedEffect(reads, sharedTick) {
        JarvisRuntime.memoryShared()
    }

    LaunchedEffect(reads, tick) {
        when (val r = JarvisRuntime.autoFacts()) {
            is ApiResult.Ok -> {
                val page = AutoLearn.page(r.value)
                // Pages already brought in by "Load older" stay (the
                // desktop's refreshRows): a new fact must not cost them.
                val (rows, more) = AutoLearn.refreshed(facts, page, mayHaveOlder)
                facts = rows
                mayHaveOlder = more
                autoOn = page.status.auto
                topicsHidden = page.topicsHidden
                readError = null
            }
            is ApiResult.Failed -> readError = AutoLearn.listFailure(r.error) ?: JarvisRuntime.noticeFor(r.error)
        }
    }

    // The names each fact is about (the desktop's "About:" line). Read with the
    // list; a PC that cannot say leaves the lines out.
    var names by remember { mutableStateOf<List<com.jarvis.client.net.Entities.Entity>>(emptyList()) }
    LaunchedEffect(reads, tick) {
        names = (JarvisRuntime.memoryEntities() as? ApiResult.Ok)
            ?.let { com.jarvis.client.net.Entities.parse(it.value) }.orEmpty()
    }
    val namesByFact = remember(names) { com.jarvis.client.net.Entities.byFact(names) }
    var openName by remember { mutableStateOf<String?>(null) }
    names.firstOrNull { it.id == openName }?.let { entity ->
        AboutNameDialog(entity, names, onClose = { openName = null }, onChanged = { reads += 1 })
    }

    Section(AutoLearn.TITLE, trailing = { Quiet("Refresh", onClick = { reads += 1 }) }) {
        Plate {
            val shown = facts
            val err = readError
            Text(AutoLearn.HISTORY_NOTE, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            Text(AutoLearn.FORGET_ERASE_NOTE, style = MaterialTheme.typography.labelSmall, color = chrome.textLo)
            Gap(6)
            if (topicsHidden > 0) {
                Text(
                    com.jarvis.client.net.Topics.keptHiddenLine(topicsHidden),
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textMid,
                )
                if (onOpenTopics != null) {
                    Quiet(com.jarvis.client.net.Topics.w("title"), onClick = onOpenTopics)
                }
                Gap(6)
            }
            when {
                shown == null -> Text(
                    if (err != null) "Couldn't read what was saved: $err" else "Reading…",
                    style = MaterialTheme.typography.bodySmall,
                    color = if (err != null) chrome.warnInk else chrome.textLo,
                )
                shown.isEmpty() -> Text(AutoLearn.emptyLine(autoOn), style = MaterialTheme.typography.bodySmall,
                    color = chrome.textMid)
            }
            if (shown != null && err != null) {
                Text("Couldn't read it again: $err", style = MaterialTheme.typography.labelSmall,
                    color = chrome.warnInk)
            }
            said?.let {
                Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid,
                    modifier = Modifier.liveStatus())
            }
            if (!shown.isNullOrEmpty() && !canAct) {
                Text(
                    "Not connected to the desktop, so Pin, Forget and Erase wait until the link is back.",
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textLo,
                )
            }
            val marked = shown.orEmpty().any { it.preference != null }
            if (marked) {
                FlowRow(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    listOf("All", "Facts", "Preferences").forEach { choice ->
                        Quiet(
                            if (choice == kind) "● $choice" else choice,
                            modifier = Modifier.semantics { selected = choice == kind },
                            onClick = { kind = choice },
                        )
                    }
                }
            }
            shown.orEmpty().filter {
                !marked || kind == "All" || (it.preference == true) == (kind == "Preferences")
            }.forEach { fact ->
                Gap(10)
                Column(Modifier.fillMaxWidth()) {
                    Text(fact.text, style = MaterialTheme.typography.bodyMedium, color = chrome.textHi)
                    Row(
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Text(AutoLearn.rowLine(fact, zone, today), style = MaterialTheme.typography.labelSmall,
                            color = chrome.textLo)
                        if (fact.aloud) Pill(AutoLearn.VOICE_MARK)
                        // 2026-11-02: saved under "Save facts even when Atlas
                        // had to reword them" - the words are Atlas's.
                        if (fact.reworded) {
                            Pill(AutoLearn.REWORDED_MARK, modifier = Modifier.semantics {
                                contentDescription = AutoLearn.REWORDED_NOTE
                            })
                        }
                        // "not used in answers": its topic is "Learn, but don't use".
                        com.jarvis.client.net.Topics.notUsedTag(fact.topic, topicView)?.let { Pill(it) }
                        // 2026-12-13: "Don't bring this up" was tapped on it.
                        if (fact.quiet) {
                            Pill(KeptQuiet.MARK, modifier = Modifier.semantics {
                                contentDescription = KeptQuiet.MARK_NOTE
                            })
                        }
                    }
                    namesByFact[fact.id]?.let { linked ->
                        FlowRow(verticalArrangement = Arrangement.Center) {
                            Text(com.jarvis.client.net.Entities.LINKED_LABEL,
                                style = MaterialTheme.typography.labelSmall, color = chrome.textLo,
                                modifier = Modifier.align(Alignment.CenterVertically))
                            linked.forEach { e ->
                                Quiet(
                                    e.name,
                                    modifier = Modifier.semantics {
                                        contentDescription = com.jarvis.client.net.Entities.aboutTitle(e.name)
                                    },
                                    onClick = { openName = e.id },
                                )
                            }
                        }
                    }
                    // 2026-12-13: the owner's own words, when the PC kept them.
                    KeptQuiet.saidLine(fact)?.let {
                        Text(it, style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                    }
                    // 2026-12-22: a correction made at once says what it was, with Undo.
                    fact.replaced?.let { was ->
                        Text(com.jarvis.client.net.MemoryFeedback.replacedLine(was),
                            style = MaterialTheme.typography.labelSmall, color = chrome.textMid)
                        if (was.undo) {
                            Quiet(
                                com.jarvis.client.net.MemoryFeedback.UNDO_LABEL,
                                enabled = canAct && busyId == null,
                                onClick = {
                                    confirmId = null
                                    confirmEraseId = null
                                    busyId = fact.id
                                    undoing = true
                                    said = null
                                    scope.launch {
                                        try {
                                            val (done, sentence) = JarvisRuntime.memoryFeedback(
                                                fact.id, com.jarvis.client.net.MemoryFeedback.UNDO_CORRECTION,
                                            )
                                            if (done) {
                                                facts = facts?.filterNot { it.id == fact.id }
                                                reads += 1
                                            }
                                            said = sentence
                                        } finally {
                                            busyId = null
                                            undoing = false
                                        }
                                    }
                                },
                            )
                        }
                    }
                    if (confirmId == fact.id) {
                        Text(AutoLearn.FORGET_CONFIRM, style = MaterialTheme.typography.bodySmall,
                            color = chrome.warnInk)
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Quiet(
                                "Yes, forget it",
                                color = chrome.badInk,
                                enabled = canAct && busyId == null,
                                onClick = {
                                    confirmId = null
                                    busyId = fact.id
                                    said = null
                                    scope.launch {
                                        try {
                                            val (gone, sentence) = JarvisRuntime.forgetAutoFact(fact.id)
                                            if (gone) facts = facts?.filterNot { it.id == fact.id }
                                            said = sentence
                                        } finally {
                                            busyId = null
                                        }
                                    }
                                },
                            )
                            Quiet("Keep it", onClick = { confirmId = null })
                        }
                    } else if (confirmEraseId == fact.id) {
                        Text(MemoryErase.CONFIRM, style = MaterialTheme.typography.bodySmall,
                            color = chrome.warnInk)
                        // "Also delete the chat it came from" (the owner's
                        // decision, 2026-09-27): off by default, on this one
                        // fact's confirm only. Since the chat audit
                        // (2026-09-28) it names the chat - its title and
                        // when - and is not offered when none is on record.
                        // The whole row is one checkbox for TalkBack.
                        val known = eraseChat
                        val named = known?.second
                        val zone = ZoneId.systemDefault()
                        if (known == null || !known.first || named != null) {
                            Row(
                                Modifier
                                    .fillMaxWidth()
                                    .toggleable(
                                        value = alsoDeleteChat,
                                        role = Role.Checkbox,
                                        onValueChange = { alsoDeleteChat = it },
                                    ),
                                verticalAlignment = Alignment.CenterVertically,
                            ) {
                                Checkbox(checked = alsoDeleteChat, onCheckedChange = null)
                                Text(
                                    if (named != null) {
                                        MemoryErase.chatNamed(
                                            named.title,
                                            named.updated?.let {
                                                com.jarvis.client.net.ChatLog.whenLine(it, zone, LocalDate.now(zone))
                                            },
                                        )
                                    } else {
                                        MemoryErase.ALSO_CHAT_LABEL
                                    },
                                    style = MaterialTheme.typography.bodySmall,
                                    color = chrome.textMid,
                                    modifier = Modifier.weight(1f),
                                )
                            }
                            if (named != null) {
                                Text(
                                    MemoryErase.chatStays(otherFacts, named.kind),
                                    style = MaterialTheme.typography.bodySmall,
                                    color = chrome.textMid,
                                )
                            }
                        }
                        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            Quiet(
                                MemoryErase.YES,
                                color = chrome.badInk,
                                enabled = canAct && busyId == null,
                                onClick = {
                                    confirmEraseId = null
                                    busyId = fact.id
                                    erasing = true
                                    said = null
                                    val chatNow = eraseChat
                                    val alsoChat = alsoDeleteChat &&
                                        (chatNow == null || !chatNow.first || chatNow.second != null)
                                    scope.launch {
                                        try {
                                            val (gone, sentence) = JarvisRuntime.eraseAutoFact(
                                                fact.id,
                                                alsoChat,
                                                chatId = chatNow?.second?.id,
                                                // The PC said no chat is on record: said so after.
                                                noChatOnRecord = chatNow != null && chatNow.first &&
                                                    chatNow.second == null,
                                            )
                                            if (gone) facts = facts?.filterNot { it.id == fact.id }
                                            said = sentence
                                        } finally {
                                            busyId = null
                                            erasing = false
                                            alsoDeleteChat = false
                                        }
                                    }
                                },
                            )
                            Quiet("Keep it", onClick = { confirmEraseId = null; alsoDeleteChat = false })
                        }
                    } else {
                        // Up to four buttons: they wrap rather than squeeze off the screen.
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            pinned?.let { ids ->
                                val on = fact.id in ids
                                Quiet(
                                    when {
                                        busyId == fact.id && pinning ->
                                            if (on) MemoryProfile.UNPINNING else MemoryProfile.PINNING
                                        on -> MemoryProfile.UNPIN
                                        else -> MemoryProfile.PIN
                                    },
                                    enabled = canAct && busyId == null,
                                    onClick = {
                                        confirmId = null
                                        confirmEraseId = null
                                        busyId = fact.id
                                        pinning = true
                                        said = null
                                        scope.launch {
                                            try {
                                                said = JarvisRuntime.pinFact(fact.id, pinned = !on).second
                                            } finally {
                                                busyId = null
                                                pinning = false
                                            }
                                        }
                                    },
                                )
                            }
                            shared?.let { ids ->
                                val on = fact.id in ids
                                Quiet(
                                    when {
                                        busyId == fact.id && sharing ->
                                            if (on) MemoryShared.UNSHARING else MemoryShared.SHARING
                                        on -> MemoryShared.UNSHARE
                                        else -> MemoryShared.SHARE
                                    },
                                    enabled = canAct && busyId == null,
                                    onClick = {
                                        confirmId = null
                                        confirmEraseId = null
                                        busyId = fact.id
                                        sharing = true
                                        said = null
                                        scope.launch {
                                            try {
                                                said = JarvisRuntime.setShared(fact.id, shared = !on).second
                                            } finally {
                                                busyId = null
                                                sharing = false
                                            }
                                        }
                                    },
                                )
                            }
                            fact.preference?.let { isPreference ->
                                Quiet(
                                    if (isPreference) "Move to Facts" else "Move to Preferences",
                                    enabled = canAct && busyId == null,
                                    onClick = {
                                        busyId = fact.id
                                        said = null
                                        scope.launch {
                                            try {
                                                val (done, sentence) = JarvisRuntime.memoryFeedback(
                                                    fact.id, com.jarvis.client.net.MemoryFeedback.PREFERENCE,
                                                    on = !isPreference,
                                                )
                                                if (done) {
                                                    facts = facts?.map {
                                                        if (it.id == fact.id) it.copy(preference = !isPreference) else it
                                                    }
                                                }
                                                said = sentence
                                            } finally {
                                                busyId = null
                                            }
                                        }
                                    },
                                )
                            }
                            if (fact.quiet) {
                                Quiet(
                                    KeptQuiet.UNQUIET_LABEL,
                                    enabled = canAct && busyId == null,
                                    onClick = {
                                        confirmId = null
                                        confirmEraseId = null
                                        busyId = fact.id
                                        unquieting = true
                                        said = null
                                        scope.launch {
                                            try {
                                                val (done, sentence) = JarvisRuntime.memoryFeedback(
                                                    fact.id, com.jarvis.client.net.MemoryFeedback.QUIET, on = false,
                                                )
                                                if (done) {
                                                    facts = facts?.map {
                                                        if (it.id == fact.id) it.copy(quiet = false) else it
                                                    }
                                                }
                                                said = sentence
                                            } finally {
                                                busyId = null
                                                unquieting = false
                                            }
                                        }
                                    },
                                )
                            }
                            Quiet(
                                if (busyId == fact.id && !erasing && !pinning && !sharing && !unquieting &&
                                    !undoing
                                ) {
                                    "Forgetting…"
                                } else {
                                    "Forget"
                                },
                                color = chrome.badInk,
                                enabled = canAct && busyId == null,
                                onClick = { confirmEraseId = null; confirmId = fact.id },
                            )
                            Quiet(
                                if (busyId == fact.id && erasing) MemoryErase.BUSY else MemoryErase.LABEL,
                                color = chrome.badInk,
                                enabled = canAct && busyId == null,
                                onClick = { confirmId = null; alsoDeleteChat = false; confirmEraseId = fact.id },
                            )
                        }
                    }
                }
            }
            if (shown != null && mayHaveOlder && shown.isNotEmpty()) {
                Gap(6)
                Quiet(
                    if (loadingOlder) "Loading…" else "Load older",
                    enabled = !loadingOlder,
                    onClick = {
                        val before = AutoLearn.olderThan(shown)
                        if (before == null) {
                            mayHaveOlder = false
                        } else {
                            loadingOlder = true
                            scope.launch {
                                try {
                                    when (val r = JarvisRuntime.autoFacts(before)) {
                                        is ApiResult.Ok -> {
                                            val page = AutoLearn.page(r.value)
                                            val had = facts.orEmpty()
                                            val next = AutoLearn.append(had, page.facts)
                                            facts = next
                                            // No progress means no more to load.
                                            mayHaveOlder = page.mayHaveOlder && next.size > had.size
                                            readError = null
                                        }
                                        is ApiResult.Failed -> readError =
                                            AutoLearn.listFailure(r.error) ?: JarvisRuntime.noticeFor(r.error)
                                    }
                                } finally {
                                    loadingOlder = false
                                }
                            }
                        }
                    },
                )
            }
        }
    }
}
