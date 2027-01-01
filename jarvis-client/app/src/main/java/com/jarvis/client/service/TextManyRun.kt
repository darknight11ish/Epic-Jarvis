package com.jarvis.client.service

import android.content.Context
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.LinkState
import com.jarvis.client.data.TextManyUsed
import com.jarvis.client.net.SmsDispatch
import com.jarvis.client.net.SmsSend
import com.jarvis.client.net.TextMany
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch

/**
 * The one list waiting to be approved, and the sends after the yes. In memory
 * only: the names and numbers are gone when the process ends.
 */
object TextManyRun {

    enum class Outcome { WAITING, SENDING, SENT, FAILED, NOT_SENT }

    data class Line(val person: TextMany.Person, val outcome: Outcome, val why: String = "")

    data class State(
        val request: TextMany.Request,
        val people: List<TextMany.Person>,
        val leftOut: List<TextMany.LeftOut>,
        /** Empty until the yes; then one line per ticked person. */
        val lines: List<Line> = emptyList(),
        val sending: Boolean = false,
        val finished: Boolean = false,
        val note: String = "",
    ) {
        val waiting: Boolean get() = !sending && !finished
    }

    private val _state = MutableStateFlow<State?>(null)
    val state: StateFlow<State?> = _state.asStateFlow()

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)

    @Volatile
    private var stop = false

    /** A new list replaces one still waiting; never one that is being sent. */
    fun offer(next: State): Boolean {
        if (_state.value?.sending == true) return false
        _state.value = next
        return true
    }

    /** "Don't send": the list is thrown away and the PC is told. */
    fun decline(context: Context) {
        val s = _state.value ?: return
        if (!s.waiting) return
        // Marked used, so a replayed event cannot bring a refused list back.
        TextManyUsed(context).mark(s.request.id)
        _state.value = null
        reply(s.request.id, TextMany.RECEIPT_REFUSED, TextMany.DECLINED)
    }

    fun stop() {
        stop = true
    }

    /**
     * Sends to [chosen] (indexes into the shown list), after the fingerprint or
     * PIN check. One list, once: the id is marked used BEFORE the first send.
     */
    fun start(context: Context, chosen: Set<Int>) {
        val s = _state.value ?: return
        if (!s.waiting || chosen.isEmpty()) return
        val used = TextManyUsed(context)
        if (used.used(s.request.id) ||
            TextMany.expired(s.request, System.currentTimeMillis() / 1000.0)
        ) {
            _state.value = s.copy(finished = true, note = TextMany.EXPIRED)
            return
        }
        used.mark(s.request.id)
        stop = false
        val lines = s.people.filterIndexed { i, _ -> i in chosen }.map { Line(it, Outcome.WAITING) }
        _state.value = s.copy(lines = lines, sending = true)
        val app = context.applicationContext
        scope.launch { send(app, s.request, lines.map { it.person }) }
    }

    private suspend fun send(app: Context, request: TextMany.Request, people: List<TextMany.Person>) {
        var why = ""
        var halted = false
        for ((i, person) in people.withIndex()) {
            val linked = JarvisRuntime.link.value == LinkState.CONNECTED && !JarvisRuntime.stale.value
            if (stop || !linked) {
                why = if (stop) TextMany.STOPPED else TextMany.LINK_LOST
                halted = true
                break
            }
            mark(i, Outcome.SENDING)
            val sent = SmsDispatch.send(app, person.number, request.text)
            if (sent.ok) mark(i, Outcome.SENT) else mark(i, Outcome.FAILED, SmsSend.sendFailure(sent.code))
            if (i < people.lastIndex) delay(TextMany.PAUSE_MS)
        }
        _state.update { s ->
            s?.copy(
                lines = s.lines.map {
                    if (it.outcome == Outcome.WAITING) it.copy(outcome = Outcome.NOT_SENT, why = why) else it
                },
                sending = false,
                finished = true,
                note = if (halted) why else "",
            )
        }
        val lines = _state.value?.lines.orEmpty()
        JarvisRuntime.textManyReply(
            TextMany.replyBody(
                request.id,
                TextMany.RECEIPT_DONE,
                why = why,
                sent = lines.count { it.outcome == Outcome.SENT },
                failed = lines.count { it.outcome == Outcome.FAILED },
                stopped = lines.count { it.outcome == Outcome.NOT_SENT },
            ),
        )
    }

    private fun mark(index: Int, outcome: Outcome, why: String = "") {
        _state.update { s ->
            s?.copy(lines = s.lines.mapIndexed { i, l -> if (i == index) l.copy(outcome = outcome, why = why) else l })
        }
    }

    private fun reply(id: String, receipt: String, why: String) {
        JarvisRuntime.textManyReply(TextMany.replyBody(id, receipt, why = why))
    }
}
