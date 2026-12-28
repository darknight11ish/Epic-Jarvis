package com.jarvis.client.net

import android.os.SystemClock
import android.util.Log
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.channels.awaitClose
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.buffer
import kotlinx.coroutines.flow.callbackFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import okhttp3.Call
import okhttp3.Request
import okhttp3.Response
import java.util.concurrent.atomic.AtomicReference
import kotlin.coroutines.coroutineContext
import kotlin.math.min

/**
 * The one Server-Sent Events stream, and the thing that replaces all polling.
 *
 * Hand-parsed rather than pulled from okhttp-sse. The frame format is
 * line-oriented text and the parser below is thirty lines; the library would be
 * a dependency for that, and it hides the two things this client has to get
 * exactly right — the `id:` bookkeeping that survives a process restart, and
 * the keepalive gap that means a dead connection the socket has not noticed.
 */
class EventStream(
    private val api: JarvisApi,
    /** The keepalive seconds to ask for on the next connection ([LinkPace]). */
    private val pace: () -> Int = { LinkPace.USUAL },
    /** The longest wait between tries right now ([BatteryRules.retryCapMs]). */
    private val retryCap: () -> Long = { 30_000L },
    /** Waits before the next try; the app cuts a long wait short when it is opened. */
    private val waitFor: suspend (Long) -> Unit = { delay(it) },
) {

    /** What the current connection asked for, and what the PC agreed to. */
    @Volatile var askedPace: Int = LinkPace.USUAL
        private set
    @Volatile var agreedPace: Int = LinkPace.USUAL
        private set

    sealed interface Signal {
        /** The stream is open and the server has answered. */
        data class Open(val hello: HelloPayload?) : Signal

        data class Event(val event: SseEvent) : Signal

        /**
         * A `: keepalive` comment. Carries nothing and means everything: it is
         * the only proof a quiet connection is still alive, and the staleness
         * watchdog exists to count the time since the last one.
         */
        data object Alive : Signal

        /**
         * Not connected. [attempt] counts consecutive failures so the UI can
         * distinguish a blip from a desktop that is genuinely gone.
         */
        data class Down(val reason: String, val attempt: Int) : Signal
    }

    /**
     * Runs until cancelled, reconnecting with backoff. Emits [Signal.Open] on
     * every successful connect, so a caller that re-fetches state on open gets
     * it right after a reconnect as well as on first launch.
     *
     * @param lastEventId the resume point, or null to start from the live edge.
     * @param onResumePoint called with each event id as it arrives, so the
     *   caller can persist it. Called from the stream thread; keep it cheap.
     */
    fun connect(
        lastEventId: String?,
        onResumePoint: (String) -> Unit,
    ): Flow<Signal> = callbackFlow {
        var resumeFrom = lastEventId
        var attempt = 0
        var retryMs = DEFAULT_RETRY_MS

        // Held so a cancellation can shut the socket. `SseParser.parse` is a
        // blocking readLine loop with no cancellation check, so cancelling this
        // flow did not stop it: the coroutine stayed parked on the socket until
        // the server next wrote. A stop-then-start inside that window passed
        // the `isActive` guard upstream and opened a SECOND live /api/events
        // connection, with both writing `lastEventId` — so the persisted resume
        // point could go backwards.
        //
        // The close has to come from a coroutine that is NOT the one parked on
        // the socket, and that is what was missing. `awaitClose` below sits
        // after the reconnect loop, and the loop only ends when `isActive` is
        // read at the top — which cannot happen until the blocking read returns
        // on its own. So the close that was meant to unblock the read was
        // reachable only after the read had already unblocked, and by then the
        // `finally` had cleared the handle. It was a no-op in every path.
        //
        // A child coroutine is cancelled the instant its parent is, whatever
        // the parent is doing, so this one is not parked on anything and can do
        // the close that makes the read throw.
        //
        // What is held is the CALL, not the Response, and it is registered
        // BEFORE execute() rather than after. Two separate reasons, both of
        // which cost a real failure:
        //
        // 1. `execute()` returns when the response HEADERS arrive; the body can
        //    stay open for an hour after that. Registering the Response after
        //    it returned left a window in which a connection was live and
        //    nothing could reach it. Cancelling inside that window closed
        //    nothing and the read stayed parked until the server next wrote —
        //    which is exactly the case this whole mechanism exists to stop, and
        //    which the emulator test hit: `takeRequest` returns the instant the
        //    request lands, so a cancel right after it falls inside the window
        //    almost every time. Registering the Call first closes the window:
        //    a Call can be cancelled before, during or after execute(), and a
        //    cancel that lands early just makes execute() throw at once.
        //
        // 2. `Response.close()` closes the body stream; it does not promise
        //    anything about a read already blocked on it from another thread.
        //    `Call.cancel()` does — it is the one OkHttp operation documented
        //    as safe from any thread, and it fails the in-flight read.
        //
        // The Response is still closed in the loop's `finally`, which is what
        // releases the connection back to the pool on a normal end.
        //
        // And it is started UNDISPATCHED, so it is already inside its `try`
        // before the loop below opens anything (DEF-087). Started the default
        // way it was only QUEUED on Dispatchers.IO, and a coroutine cancelled
        // before its first dispatch never runs its body at all - so on a busy
        // CI runner, where the pool had not got to it by the time the
        // collector was cancelled, the `finally` never ran, nothing cancelled
        // the Call, and the read stayed parked for as long as the server held
        // the body. That is the twice-seen "cancelling left the stream
        // coroutine running" flake, and it was a real gap, not just a slow
        // test: a phone under load could hit it too.
        val live = AtomicReference<Call?>(null)
        launch(Dispatchers.IO, start = CoroutineStart.UNDISPATCHED) {
            try {
                awaitCancellation()
            } finally {
                runCatching { live.getAndSet(null)?.cancel() }
            }
        }

        while (coroutineContext.isActive) {
            val base = api.baseUrl()
            if (base == null) {
                // A saved address off the owner's own networks is never
                // connected to (OwnNetwork); the link says why instead.
                trySend(Signal.Down(api.baseProblem() ?: "No desktop address set", attempt))
                delay(RETRY_NO_HOST_MS)
                continue
            }

            var response: Response? = null
            val asking = pace()
            askedPace = asking
            agreedPace = LinkPace.USUAL
            try {
                val req = with(api) {
                    Request.Builder()
                        .url(base + "/api/events")
                        .get()
                        .authed()
                        .header("Accept", "text/event-stream")
                        // Resume by header; ?since= is the documented
                        // alternative and this is the one the doc leads with.
                        .apply { resumeFrom?.let { header("Last-Event-ID", it) } }
                        .apply { if (asking > LinkPace.USUAL) header(LinkPace.HEADER, asking.toString()) }
                        .build()
                }
                val client = if (asking <= LinkPace.USUAL) api.streamClient else api.streamClient.newBuilder()
                    .readTimeout(LinkPace.readSeconds(asking), java.util.concurrent.TimeUnit.SECONDS)
                    .build()
                val call = client.newCall(req)
                // Before execute(), not after: see the note on `live` above.
                live.set(call)
                response = call.execute()

                if (!response.isSuccessful) {
                    val reason = when (response.code) {
                        401, 403 -> "Token refused"
                        404 -> "This server has no event stream"
                        else -> "Server said ${response.code}"
                    }
                    attempt += 1
                    trySend(Signal.Down(reason, attempt))
                    response.close()
                    waitFor(BatteryRules.offlineWaitMs(backoff(attempt, retryMs), attempt, retryCap()))
                    continue
                }

                val body = response.body ?: run {
                    attempt += 1
                    trySend(Signal.Down("Empty response", attempt))
                    response.close()
                    waitFor(BatteryRules.offlineWaitMs(backoff(attempt, retryMs), attempt, retryCap()))
                    continue
                }

                attempt = 0
                agreedPace = response.header(LinkPace.HEADER)?.toIntOrNull()
                    ?.coerceIn(LinkPace.USUAL, asking) ?: LinkPace.USUAL
                val openedAt = SystemClock.elapsedRealtime()

                // Open is announced on CONNECT, not on the first frame.
                //
                // It used to be emitted from inside the frame callback, so a
                // desktop that had nothing to say announced nothing: at 3am, on
                // an idle machine sending only keepalives, `onOpen` never ran,
                // the link stayed RECONNECTING over a healthy socket, `_stale`
                // was never cleared and every approval button was refused —
                // for as long as the desktop stayed quiet.
                trySend(Signal.Open(null))

                body.charStream().buffered().use { reader ->
                    SseParser.parse(
                        reader,
                        onAlive = { trySend(Signal.Alive) },
                        // A `retry:` no longer has to ride on a frame that also
                        // carried data. The parser used to dispatch a synthetic
                        // event for a lone `retry:` line purely so the value
                        // arrived here; now it reports it directly, and the
                        // clamp is the same one applied below and for the same
                        // reasons.
                        onRetry = { retryMs = it.coerceIn(MIN_RETRY_MS, MAX_BACKOFF_MS) },
                    ) { event ->
                        // Clamped. `retry` comes straight off the wire and was
                        // used unchecked: 0 removed the backoff entirely, a
                        // negative walked `delay` backwards, and a huge value
                        // overflowed Long when shifted and came out negative —
                        // so a field meant to SLOW reconnection produced the
                        // fastest possible loop.
                        event.retryMs?.let { retryMs = it.coerceIn(MIN_RETRY_MS, MAX_BACKOFF_MS) }
                        if (event.kind == "hello") {
                            val hello = event.data?.let {
                                runCatching {
                                    JarvisJson.decodeFromJsonElement(
                                        HelloPayload.serializer(), it,
                                    )
                                }.getOrNull()
                            }
                            // `hello.retryMs` is honoured, not just parsed.
                            //
                            // It was read off the wire and dropped: only the
                            // SSE `retry:` field fed the backoff, so a desktop
                            // that announces its pacing once, in its hello
                            // frame — which is where this server puts it — was
                            // reconnected against at this client's own guess
                            // instead. Clamped exactly like `retry:`, because
                            // it is the same untrusted number: 0 would remove
                            // the backoff and a huge value would overflow the
                            // shift in [backoff] into a negative delay.
                            hello?.retryMs?.let {
                                retryMs = it.coerceIn(MIN_RETRY_MS, MAX_BACKOFF_MS)
                            }
                            trySend(Signal.Open(hello))
                        }
                        // The resume point advances only for frames the
                        // collector actually accepted. The buffer below is
                        // unbounded now, so a full buffer no longer drops
                        // frames; `trySend` can still fail once the flow is
                        // closed, and advancing the id past a frame nobody
                        // took would make it unrecoverable on every future
                        // resume.
                        if (trySend(Signal.Event(event)).isSuccess) {
                            event.id?.let { id ->
                                resumeFrom = id
                                onResumePoint(id)
                            }
                        }
                    }
                }

                // The body ended. The server closes the stream after about an
                // hour by design, so a long-lived one is normal and reconnects
                // at once. A SHORT one is not: a proxy or a misconfigured
                // desktop answering 200 with an empty body would end the body
                // immediately, and with no backoff and `attempt` pinned at 0
                // this was an unbounded tight loop issuing hundreds of requests
                // a second from a phone, for ever, while the UI cheerfully said
                // "reconnecting".
                val lived = SystemClock.elapsedRealtime() - openedAt
                if (lived < MIN_HEALTHY_STREAM_MS) {
                    attempt += 1
                    trySend(Signal.Down("Stream ended after ${lived}ms", attempt))
                    waitFor(BatteryRules.offlineWaitMs(backoff(attempt, retryMs), attempt, retryCap()))
                } else {
                    trySend(Signal.Down("Stream ended", 0))
                }
            } catch (ce: CancellationException) {
                throw ce
            } catch (t: Throwable) {
                attempt += 1
                Log.w(TAG, "event stream failed", t)
                // The app's own sentence, never the platform's. This reason is
                // what Home's status line prints word for word while the link
                // is down (`JarvisRuntime.linkDetail`), and OkHttp's own text
                // for a failed dial carries the address and both ports - the
                // owner's Home screen showed exactly that (feature sweep,
                // 2026-10-10). The exception itself is in the log line above,
                // where a bug report can still find it.
                trySend(Signal.Down(PlainErrors.networkSays(t), attempt))
                waitFor(BatteryRules.offlineWaitMs(backoff(attempt, retryMs), attempt, retryCap()))
            } finally {
                runCatching { response?.close() }
                live.set(null)
            }
        }

        awaitClose { runCatching { live.getAndSet(null)?.cancel() } }
    }
        // UNLIMITED, not the default 64: a long replay after time offline hands
        // over hundreds of events while the collector spends an HTTP round trip
        // on each, so the 64-deep buffer filled, `trySend` dropped frames, and an
        // `approval` event lost that way was never re-read - its card only
        // showed up at the next event or reconnect (bug audit 2026-09-29).
        // Events are a few hundred bytes each, so holding them all is cheap.
        .buffer(Channel.UNLIMITED)

    /** Saturating, so a large `retry` cannot overflow into a negative delay. */
    private fun backoff(attempt: Int, retryMs: Long): Long {
        val base = retryMs.coerceIn(MIN_RETRY_MS, MAX_BACKOFF_MS)
        val shift = min(attempt - 1, 5).coerceAtLeast(0)
        val scaled = if (base > MAX_BACKOFF_MS shr shift) MAX_BACKOFF_MS else base shl shift
        return min(scaled, MAX_BACKOFF_MS)
    }

    private companion object {
        const val TAG = "JarvisSSE"
        const val DEFAULT_RETRY_MS = 3_000L
        const val MAX_BACKOFF_MS = 30_000L

        /** Floor for a server-supplied `retry`, so it cannot remove the backoff. */
        const val MIN_RETRY_MS = 500L

        /**
         * Below this, a stream that ended is treated as a failure rather than
         * the server's routine hourly recycle.
         */
        const val MIN_HEALTHY_STREAM_MS = 10_000L
        const val RETRY_NO_HOST_MS = 5_000L
    }
}
