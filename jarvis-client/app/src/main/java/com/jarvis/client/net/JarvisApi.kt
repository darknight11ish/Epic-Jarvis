package com.jarvis.client.net

import com.jarvis.client.BuildConfig
import android.util.Log
import com.jarvis.client.call.CallRecordRules
import com.jarvis.client.data.AppControl
import com.jarvis.client.data.ClientSettings
import com.jarvis.client.data.TokenStore
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.KSerializer
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.builtins.serializer
import okhttp3.Call
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import java.util.concurrent.TimeUnit

/** What went wrong, in terms the UI can say out loud rather than a stack trace. */
sealed interface ApiError {
    /**
     * No host, or nothing listening there. [network] is the failure's kind
     * in the plain-words contract's terms ("refused", "connect_timeout",
     * "unknown_host", "read_timeout", ... - PlainErrors.networkKind), or
     * "not_paired" when no address is saved; "" when [detail] is this app's
     * own sentence (a blocker), shown as it is.
     */
    data class Unreachable(val detail: String, val network: String = "") : ApiError

    /** 401/403. The token is wrong or missing — the one failure worth naming precisely. */
    data object BadToken : ApiError

    /** 409 on approve/deny: the item was decided elsewhere. Routine, not an error. */
    data object AlreadyHandled : ApiError

    /** The endpoint is not on this server. Usually means a capability is off. */
    data object NotFound : ApiError

    /**
     * The route answered, and said the subsystem behind it is not running —
     * gating switched off, no job runner, no ledger. Distinct from an empty
     * list on purpose: "there is no approval queue here" and "the approval
     * queue is empty" are different sentences and only one of them is
     * reassuring.
     */
    data object NotAvailable : ApiError

    data class Server(val code: Int, val body: String) : ApiError
    data class Malformed(val detail: String) : ApiError
}

sealed interface ApiResult<out T> {
    data class Ok<T>(val value: T) : ApiResult<T>
    data class Failed(val error: ApiError) : ApiResult<Nothing>
}

inline fun <T> ApiResult<T>.onOk(block: (T) -> Unit): ApiResult<T> {
    if (this is ApiResult.Ok) block(value)
    return this
}

/**
 * Turns a wire shape into the shape the app wants, leaving failures untouched.
 * The two are not always the same class — see [AttentionResponse].
 */
inline fun <T, R> ApiResult<T>.map(block: (T) -> R): ApiResult<R> = when (this) {
    is ApiResult.Ok -> ApiResult.Ok(block(value))
    is ApiResult.Failed -> this
}

/**
 * Finds the list in the body, without requiring a particular key.
 *
 * This was wrong, and wrong in the way that matters most. The doc shows
 * `/api/pending` as a bare array in one place and wrapped in another, so the
 * client accepted both and guessed `items` for the wrapper. The server does
 * neither: reading `jarvis_hud.py`, `/api/pending` answers
 * `{"available": true, "pending": [...], "history": [...]}`, and four of the
 * five list routes use a different key each — `pending`, `digest`, `shelf`,
 * `jobs`. Only `/api/initiative`, which this client does not read as a list,
 * uses `items`.
 *
 * So approvals would have arrived and the phone would have said nothing was
 * waiting. That is the single worst way to be wrong about this endpoint and it
 * would have looked exactly like a quiet backend.
 *
 * The fix is not a better guess. A bare array still works; otherwise the
 * preferred keys are tried in order and, failing those, the object's single
 * array-valued property is used — **only when there is exactly one**.
 *
 * That last clause is load-bearing and was missing. `/api/pending` answers
 * `{"available", "pending", "history"}`, and a server that omits an empty
 * `pending` leaves `history` as the first array the scan meets. It decodes
 * cleanly, because `PendingItem` needs only an `id`, so the phone would show
 * items *already decided* as waiting for a decision, and approving one would
 * post a verdict on a request closed days ago. That is worse than the bug this
 * function was written to fix: the original produced an empty list, which is
 * visibly wrong; this produced a full and plausible one.
 *
 * Top-level and internal so a test can reach it. The reason this shipped is
 * that the guess lived inside a class needing a Context and a socket, so
 * nothing cheap could ever have contradicted it.
 */
/**
 * Keys whose array is, by name, a record of things already dealt with.
 *
 * The positional fallback exists so a route that renames its key degrades to
 * working rather than to empty. These names say the opposite: they are not the
 * route's list under a new name, they are a different list that happens to be
 * the only one present. Guessing here is worse than failing, because every list
 * model in this file defaults its fields and so decodes whatever it is handed.
 */
private val ALREADY_HANDLED_KEYS =
    setOf("history", "archive", "archived", "done", "completed", "handled", "past")

internal fun <T> parseListBody(
    text: String,
    serializer: KSerializer<T>,
    unwrap: List<String>,
): ApiResult<T> {
    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }.getOrNull()

    // Checked BEFORE the direct decode, not after.
    //
    // `available: false` means the subsystem behind the route is not running —
    // gating switched off, no job runner. That is not an empty list and must
    // not read as one: "there is no approval queue here" and "the approval
    // queue is empty" are different sentences, and only one is reassuring.
    //
    // It used to be checked only if the direct decode had already failed. Every
    // non-list model defaults every field, so the direct decode never fails for
    // them and the check was dead code: `/api/attention` answering
    // `{"available": false}` decoded to an all-zero budget and the UI read
    // "0 of 0 spoken interruptions left today" — the one thing ApiModels says
    // it must never say by accident.
    if ((obj?.get("available") as? JsonPrimitive)?.booleanOrNull == false) {
        return ApiResult.Failed(ApiError.NotAvailable)
    }

    val direct = runCatching { JarvisJson.decodeFromString(serializer, text) }
    if (direct.isSuccess) return ApiResult.Ok(direct.getOrThrow())

    if (obj != null) {
        for (key in unwrap) {
            val named = obj[key] ?: continue
            val nested = runCatching { JarvisJson.decodeFromJsonElement(serializer, named) }
            if (nested.isSuccess) return ApiResult.Ok(nested.getOrThrow())
        }
        // The positional fallback, and only when it cannot be ambiguous. With
        // two arrays present there is no principled way to choose, and choosing
        // wrong here means showing the wrong list as if it were the right one.
        //
        // "Unambiguous" is not the same as "the only array". A body carrying
        // just `history` has exactly one array and is still the wrong answer:
        // `PendingItem` needs only an id, so a list of already-decided requests
        // decodes cleanly and is indistinguishable downstream from a live
        // queue. The owner would be shown items settled days ago as if they
        // were waiting, and approving one would post a verdict on a closed
        // request. Counting the arrays caught the two-array case and let this
        // one straight through.
        //
        // A route whose list genuinely is called `history` names it in its own
        // `unwrap` list, and the loop above takes it before this is reached.
        val arrays = obj.entries.filter { it.value is JsonArray }
        val only = arrays.singleOrNull()
        if (only != null && only.key.lowercase() !in ALREADY_HANDLED_KEYS) {
            val nested = runCatching { JarvisJson.decodeFromJsonElement(serializer, only.value) }
            if (nested.isSuccess) return ApiResult.Ok(nested.getOrThrow())
        }
    }
    return ApiResult.Failed(
        ApiError.Malformed(direct.exceptionOrNull()?.message ?: "unrecognised response"),
    )
}

/**
 * What [JarvisApi] needs to know about where the PC is: the address to send to,
 * and the one plain sentence that says why there is no address.
 *
 * This is a two-function seam rather than a wider one because these two
 * functions are the whole of what the client asks - measured by grepping every
 * `settings.` use in this file. [com.jarvis.client.data.ClientSettings] is the
 * app's answer, read from what the owner saved; the phone's contract tests
 * answer with a string they hold in memory, which is what lets the wire
 * contract be proven on a plain computer instead of on an emulator.
 */
interface HostSource {
    fun baseUrl(): String?
    fun baseProblem(): String?
}

/**
 * What [JarvisApi] needs in order to authenticate: the pairing token, or the
 * empty string when there is none.
 *
 * [com.jarvis.client.data.TokenStore] is the app's answer, decrypted from the
 * Android Keystore; a contract test answers with the string it was given. The
 * Keystore itself is still tested, on a device, by `TokenStoreTest`.
 */
interface TokenSource {
    fun token(): String
}

/**
 * The REST half of the contract. The SSE half is [EventStream].
 *
 * One OkHttp client for both, so the connection pool and the tailnet route are
 * shared. Read timeout is deliberately generous on the streaming paths and
 * normal elsewhere.
 */
class JarvisApi(
    private val settings: HostSource,
    private val tokens: TokenSource,
) {

    val client: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(10, TimeUnit.SECONDS)
        .writeTimeout(15, TimeUnit.SECONDS)
        // A READ timeout, not a call timeout, and never zero again.
        //
        // Zero meant "wait for ever between bytes", and this client serves the
        // three slow POSTs — /api/chat, /api/voice/utterance, /api/voice/say.
        // A desktop that accepts the POST and then wedges (Whisper stuck, TTS
        // hung, Wi-Fi gone half-open so no FIN ever arrives) left the call
        // parked for the life of the process: an IO thread and a socket pinned,
        // and `ChatSession._streaming` stuck true, so the composer showed
        // "Stop" for ever with nothing to stop.
        //
        // It must be a read timeout because a read timeout measures SILENCE,
        // not duration. A chat reply that takes four minutes to write is
        // perfectly normal and a `callTimeout` — which bounds the whole call,
        // body included — would cut it off mid-sentence. This clock instead
        // restarts on every byte delivered, so a stream that is still producing
        // text is never killed and one that has gone quiet fails and unwinds.
        //
        // 120s is deliberately generous: a local model loading weights from
        // disk, or CPU Whisper chewing on a long utterance, can genuinely say
        // nothing for a minute before the first byte. Two full minutes of
        // silence is a wedge, not slowness.
        //
        // A chat turn waiting on an approval card can hold for three minutes
        // (the gate's own timeout) before a word is written. That no longer
        // trips this: the desktop sends a keepalive line every 10 seconds of
        // silence (`backend/chat-stream.patch`), and each one restarts this
        // clock. On a desktop without that patch it still would.
        //
        // /api/events is NOT covered by this: [streamClient] overrides it with
        // the tighter keepalive-based 90s, and [shortCall] overrides it too.
        .readTimeout(120, TimeUnit.SECONDS)
        .retryOnConnectionFailure(true)
        // Never follow a redirect (apps security audit L1). Every request
        // here carries X-Jarvis-Token, and a followed redirect would carry it
        // to wherever it pointed: OkHttp strips only Authorization when a
        // redirect changes host. The desktop's clients refuse redirects too,
        // and so does UpdateChecker. A 3xx from the PC now comes back as the
        // failure it is. [streamClient] and [shortCall] inherit both.
        .followRedirects(false)
        .followSslRedirects(false)
        // Straight to the PC, never through the phone's HTTP proxy (audit
        // L2). The link is plain HTTP inside Tailscale or NordVPN Meshnet,
        // so a proxy set in the Wi-Fi settings, or installed by a work
        // profile, would see the token in the clear. The desktop's clients
        // use no proxy either (`.no_proxy()`).
        .proxy(java.net.Proxy.NO_PROXY)
        // Why a key was refused (docs/PAIRING-DESIGN.md §5.3): a 401 may
        // carry `"key": "device_removed"` or `"shared_retired"`, which
        // [KeyRefusal] keeps - the reason word only, never the body - so the
        // places that already say "your PC did not accept this phone's key"
        // can say which. Every request made WITH a key that is answered
        // without a 401 clears it. [streamClient] and [shortCall] inherit
        // this, so the event stream's refusal is read too. The two no-key
        // pairing routes carry no key and are left alone.
        .addInterceptor { chain ->
            val response = chain.proceed(chain.request())
            if (chain.request().header(TOKEN_HEADER) != null) {
                if (response.code == 401) {
                    KeyRefusal.note(runCatching { response.peekBody(2_048L).string() }.getOrNull())
                } else {
                    KeyRefusal.clear()
                }
            }
            response
        }
        .build()

    /**
     * The client `/api/events` is read on. Everything else about it is [client].
     *
     * A stream with no read timeout cannot fail. That is fine while the peer is
     * alive and fatal when it is not: a phone that loses its radio mid-stream
     * leaves TCP half-open, no FIN ever arrives, and the blocking read parks for
     * ever. The watchdog upstream notices the silence and latches the link
     * stale, which refuses every approval — but nothing tears the socket down,
     * so no reconnect is attempted, and the only thing that clears staleness is
     * a frame that can no longer arrive. The link was condemned until the app
     * was reopened, and the phone reported "Not connected" while sitting on a
     * socket it believed was fine.
     *
     * 90s is four missed keepalives at the server's ~20s cadence, so a desktop
     * with nothing to say is never mistaken for a dead one, while a genuinely
     * dead socket now fails its read, reconnects through the normal backoff,
     * and clears itself. This 90s is deliberately not applied to [client]:
     * `/api/chat` streams for as long as a reply takes, with a keepalive only
     * every 10s of silence (and none at all from a desktop without
     * chat-stream.patch), so it gets the looser 120s silence limit set above.
     */
    val streamClient: OkHttpClient = client.newBuilder()
        .readTimeout(90, TimeUnit.SECONDS)
        .build()

    /**
     * One sentence's sound from the PC ([say]). Bounded as a WHOLE call (field
     * test 2026-12-18, finding 4): on a weak link one hung request held the
     * phone in "talking" for over a minute, and Live drops what it hears
     * while talking. 75 s outlasts the PC's own 60 s wait for the better
     * voice before it falls back to the processor voice; a sentence that
     * fails is skipped and the reply carries on.
     */
    private val sayClient: OkHttpClient = client.newBuilder()
        .callTimeout(75, TimeUnit.SECONDS)
        .build()

    private val shortCall: OkHttpClient = client.newBuilder()
        .readTimeout(15, TimeUnit.SECONDS)
        .callTimeout(20, TimeUnit.SECONDS)
        .build()

    /** "Coach this" is one model call on the PC, which can take a minute or two. */
    internal val coachCall: OkHttpClient = client.newBuilder()
        .readTimeout(PromptCoach.WAIT_SECONDS, TimeUnit.SECONDS)
        .callTimeout(PromptCoach.WAIT_SECONDS, TimeUnit.SECONDS)
        .build()

    /**
     * The preset apply POST waits for the owner's ONE approval card. The
     * backend's default approval timeout is 900 s, so the call must outlast it
     * by a comfortable margin: 1,200 s, not the 20 s [shortCall] gives every
     * ordinary request. Otherwise the app reports a network failure while the
     * owner is still reading the card.
     */
    private val applyCall: OkHttpClient = client.newBuilder()
        .readTimeout(1_200, TimeUnit.SECONDS)
        .callTimeout(1_200, TimeUnit.SECONDS)
        .build()

    /**
     * A POST that can raise an approval card and WAIT for the owner's answer.
     *
     * The PC writes its HTTP answer only when the approval gate returns, and the
     * gate waits up to `APPROVAL_TIMEOUT` (900 s by default), so these calls
     * must outlast it by a comfortable margin - the same 1,200 s [applyCall]
     * gives the preset apply. Reads and writes that never wait keep [shortCall]
     * (the 2026-10-24 round-2 audit, M1: the phone used to report "Atlas took
     * too long to answer." after 15 s while the card was still up, and then the
     * change landed anyway).
     */
    private val cardCall: OkHttpClient = client.newBuilder()
        .readTimeout(1_200, TimeUnit.SECONDS)
        .callTimeout(1_200, TimeUnit.SECONDS)
        .build()

    /**
     * The ONE long request that makes a picture, used for BOTH requests the
     * phone sends ([Pictures.CONFIRM_TIMEOUT_S], docs/JARVIS-API.md 129.4b).
     *
     * The CONFIRM waits for the whole swap: the PC sets the everyday chat
     * aside, draws, makes the drawing program let go of its models and loads
     * the chat back, and answers only when all of that is done. Measured on
     * this PC: 500.1 s wall clock for the phone path.
     *
     * The FIRST request needs the same long budget, because it is not always
     * the quick 409 question. When the everyday chat is NOT holding the card
     * (the chat is unloaded, or the PC is on way C), the PC draws inside that
     * first request - `jarvis_pictures.py`'s `handshake_plan` answers needs=False
     * and `_draw_now` draws, measured at 381-383 s on this PC. The old 300 s
     * write client cut that at five minutes, so the PC finished the picture and
     * the phone had already thrown the answer away.
     *
     * A READ timeout, not a call timeout, is the right clock here: it measures
     * SILENCE and restarts on every byte, so the PC thinking for minutes is
     * never cut off. No call timeout is set, because it would bound the whole
     * request a second time and a real draw plus the swap and warm-back can
     * take twenty-eight minutes on the PC's own worst-case bound (1,680 s).
     */
    private val makeCall: OkHttpClient = client.newBuilder()
        .readTimeout(Pictures.CONFIRM_TIMEOUT_S, TimeUnit.SECONDS)
        .writeTimeout(30, TimeUnit.SECONDS)
        .build()

    /**
     * The upload calls (2026-11-05, [Upload]): one body is up to 1 MiB of raw
     * bytes, about 1.4 MB of base64 and JSON, and the PC may be writing the
     * slice to disk while it answers. The ordinary 15-20 s windows are too
     * tight on a slow private-network link, and a cut-off chunk would look like
     * a refusal; 120 s a window and 180 s for the whole call is generous
     * without letting a dead link hang the screen for minutes.
     *
     * No call timeout on [makeCall]'s own reason would apply here: these routes
     * do not think for minutes, they copy bytes.
     */
    private val uploadHttp: OkHttpClient = client.newBuilder()
        .readTimeout(120, TimeUnit.SECONDS)
        .writeTimeout(120, TimeUnit.SECONDS)
        .callTimeout(180, TimeUnit.SECONDS)
        .build()

    /**
     * "Back up now" ([backupPrepare]). With one recovery code set up the PC
     * writes the backup, and copies it to every extra place, before it answers.
     * That can outlast [shortCall]'s 20 s, and a cut-off answer would look like
     * a failure for a backup that landed.
     */
    private val backupCall: OkHttpClient = client.newBuilder()
        .readTimeout(300, TimeUnit.SECONDS)
        .callTimeout(300, TimeUnit.SECONDS)
        .build()

    fun baseUrl(): String? = settings.baseUrl()

    /** Why the saved address is refused (off the owner's own networks), or null. */
    fun baseProblem(): String? = settings.baseProblem()

    /**
     * Why a request has no address to go to. A saved address off the owner's
     * own networks ([com.jarvis.client.data.OwnNetwork]) is never used, and
     * says so in its own sentence - shown as it is, the way PlainErrors shows
     * this app's own words - rather than "not paired", which would be untrue.
     * With nothing saved at all, [network] says how to classify it.
     */
    private fun noAddress(network: String = PlainErrors.NOT_PAIRED): ApiError =
        baseProblem()?.let { ApiError.Unreachable(it) }
            ?: ApiError.Unreachable("No desktop address set", network)

    /**
     * Every request carries the token. `X-Jarvis-Client` rides along too: the
     * server's origin check requires it on a request with no `Origin`, and a
     * native client sends none. It is *not* authentication — §1 says so
     * plainly, and it proves nothing coming from an app with no CORS — but
     * without it the server answers 403 before it ever looks at the token.
     *
     * `X-Jarvis-Surface: phone` is the one header that tells the server WHICH
     * app is asking, so its answers can name the phone's own routes (the owner's
     * requirement of 2026-10-31). It is additive: `X-Jarvis-Client` stays
     * exactly as it is, because the server's origin and cloud-escalation rules
     * read that one. It is not a secret and grants nothing — it only chooses
     * words — and the PC sends its own `desktop` value the same way.
     *
     * `X-Jarvis-Device` is the other half of the same idea (2026-11-15, "be
     * more phone specific in the answers"): [DeviceFacts] says WHICH phone, so
     * the answer can be sized to it. Sent only once the Application has read
     * the facts, and never when they are empty — a request without it is
     * word-for-word the request this app sent before it existed.
     */
    fun Request.Builder.authed(): Request.Builder = apply {
        header(TOKEN_HEADER, headerSafe(tokens.token()))
        header(CLIENT_HEADER, CLIENT_VALUE)
        header(SURFACE_HEADER, SURFACE_VALUE)
        val device = DeviceFacts.headerValue()
        if (device.isNotEmpty()) header(DEVICE_HEADER, device)
        val face = DeviceFacts.face
        if (face.isNotEmpty()) header(FACE_HEADER, face)
        header("Accept", "application/json")
    }

    private fun url(path: String): String? = baseUrl()?.let { it + path }

    // ------------------------------------------------------------ reads ----

    suspend fun version(): ApiResult<VersionInfo> =
        get("/api/version", VersionInfo.serializer())

    /**
     * `POST /api/match` ([VersionMatch]): which of this phone's addresses the PC
     * does not serve. A PC too old to know the route answers
     * [ApiError.NotFound], which also means older.
     */
    suspend fun versionMatch(phoneOlder: Boolean): ApiResult<JsonObject> =
        postForJob(VersionMatch.PATH, VersionMatch.body(BuildConfig.PHONE_ROUTES.toList(), phoneOlder))

    suspend fun status(): ApiResult<StatusInfo> =
        get("/api/status", StatusInfo.serializer())

    /**
     * The lane the PC's chat uses, and whether "Start the local model" would
     * really do anything (backend/model-lanes.patch; [ModelLane]). A read: it
     * starts nothing, and it asks the lane one question on the PC.
     *
     * A PC whose backend is older than this answers 404, which is a failure
     * here and NOT a lane that is down: the standing line keeps its own rule
     * (only the PC's `ollama` field is a verdict - [com.jarvis.client
     * .ModelWords]), and the button is simply not offered.
     */
    suspend fun modelLane(): ApiResult<ModelLaneInfo> =
        get(ModelLane.PATH, ModelLaneInfo.serializer())

    /**
     * Ask the PC to start the lane that is down - the ONE action.
     *
     * The body is empty on purpose ([ModelLane.startBody]): the PC starts the
     * lane it is pointed at, so no tap can name another lane and nothing can
     * start both at once. The answer is an acknowledgement, never a claim the
     * lane is up - a caller reads [modelLane] until it settles.
     *
     * A 409 (refused) and a 502 (the PC would not start its own task) both
     * carry the PC's own plain sentence, and both are answers rather than
     * transport errors: they are returned with that sentence intact.
     */
    suspend fun startModelLane(): ApiResult<ModelLaneInfo> =
        postJsonFor(ModelLane.START_PATH)

    /**
     * Say whether the PC restarts a dead model lane by itself - the owner's own
     * switch (`ModelLane.AUTO_PATH`, the owner's decision of 2026-10-14).
     *
     * The body is `{"on": true|false}` and NOTHING else ([ModelLane.autoBody]):
     * it is one fact about the lane the chat is on, so no tap can aim it at
     * another lane or at both. Both directions are immediate and neither raises
     * a card - OFF only narrows what Atlas does, and ON is the same action the
     * Start button beside it takes in the same second.
     *
     * A 500 (the PC could not write the file) carries the PC's own plain
     * sentence and is an answer, not a transport error: the switch is left
     * exactly as it was, and [ModelLane.clearsWarning] is unaffected.
     */
    suspend fun setModelLaneAuto(on: Boolean): ApiResult<ModelLaneInfo> =
        postJsonFor(ModelLane.AUTO_PATH, ModelLane.autoBody(on))

    suspend fun pending(): ApiResult<List<PendingItem>> = pendingRead().map { it.items }

    /**
     * `/api/pending`, row by row: the list is found as raw JSON, then each row
     * is read on its own (see [decodePendingRows]), so one row in an
     * unexpected shape costs that row - counted in [PendingRead.skipped] -
     * rather than the whole queue.
     */
    suspend fun pendingRead(): ApiResult<PendingRead> =
        get("/api/pending", ListSerializer(JsonElement.serializer()), PENDING_KEYS)
            .map { decodePendingRows(it) }

    /**
     * Past approvals - "Activity" (ease-of-use audit, 2026-09-27, row 11):
     * the SAME `/api/pending` response's `history` array, asked for BY NAME
     * rather than found by the positional fallback [parseListBody] uses for
     * `pending` - the exact thing [ALREADY_HANDLED_KEYS] exists to refuse
     * when a caller has not named the key it wants. This one has.
     *
     * Read-only, and never merged into [pending]: a decided card and a
     * waiting one must never share a list (see [ALREADY_HANDLED_KEYS]'s own
     * comment for why that specific mistake is worse than an empty queue).
     */
    suspend fun gateHistoryRead(): ApiResult<GateHistoryRead> =
        get("/api/pending", ListSerializer(JsonElement.serializer()), listOf("history"))
            .map { decodeGateHistoryRows(it) }

    suspend fun attention(): ApiResult<Attention> =
        get("/api/attention", AttentionResponse.serializer()).map { it.flatten() }

    suspend fun digest(): ApiResult<List<DigestItem>> =
        get("/api/digest", ListSerializer(DigestItem.serializer()), DIGEST_KEYS)

    suspend fun jobs(): ApiResult<List<JobRecord>> =
        get("/api/jobs", ListSerializer(JobRecord.serializer()), JOB_KEYS)

    /**
     * `GET /api/jobs`, the WHOLE body: the rows, the pending grants and whether
     * the one heartbeat is running ([Jobs.Feed]).
     *
     * The Inbox's cancellation list still reads [jobs] (rows only) because that
     * is all it needs. This read is the Work pane's, which cannot answer a
     * parked job from its rows alone: the grants arrive in the same body, by
     * job id, and `ticking` is what tells the pane a job started now would
     * actually run (docs/JARVIS-API.md section 169.3).
     *
     * A read: never held on a stale link, and it claims nothing.
     */
    suspend fun jobsFeed(): ApiResult<Jobs.Feed> =
        get("/api/jobs", Jobs.Feed.serializer())

    /**
     * `POST /api/jobs {"kind","text","needs":[]}` - start ONE background job
     * from the owner's own words ([Jobs.startBody]).
     *
     * The body carries an EMPTY capability list on purpose, exactly like the
     * desktop's form: this is not a capability picker, so the job begins with
     * nothing frozen and parks on its first need. It approves nothing, widens
     * nothing and creates at most one row - the route refuses a kind this PC
     * has not registered, rather than queueing a job that cannot run.
     *
     * The PC's own refusal body is returned as it wrote it (`ok: false` plus a
     * sentence), via [postExplained]: those sentences are what the owner acts
     * on (`Jobs.startSaid`).
     */
    suspend fun createJob(kind: String, text: String): ApiResult<JsonObject> =
        postExplained(Jobs.PATH, Jobs.startBody(kind, text))

    /**
     * `POST /api/jobs/answer {"id","approved"}` - answer the ONE grant a parked
     * job is waiting on ([Jobs.answerBody]).
     *
     * One job, one grant, one use: the server spends it at the handler's next
     * `require()`, a second tap is a 409, and a No stops that job at once and
     * leaves no rule behind. There is no list form and no "allow all" - the
     * whole permission model is one card per action.
     */
    suspend fun answerJob(id: String, approved: Boolean): ApiResult<JsonObject> =
        postExplained(Jobs.ANSWER_PATH, Jobs.answerBody(id, approved))

    // ----------------------------------------------------------- models ----

    /**
     * Which models the desktop has and which is running. Read only where the
     * handshake reports the `models` capability; the shape is the one the
     * desktop's own Brain pane reads, see [ModelsInfo].
     *
     * Through [probe], not a typed decode - [ModelsInfo] is deliberately a
     * plain class built by [ModelsInfo.from] from the raw object, for the
     * reason its own doc comment gives.
     */
    suspend fun models(): ApiResult<ModelsInfo> =
        when (val result = probe("/api/models")) {
            is ApiResult.Ok -> ApiResult.Ok(ModelsInfo.from(result.value))
            is ApiResult.Failed -> result
        }

    /**
     * `POST /api/models/switch {"ref": ...}` - the body the desktop's
     * `brain_model` command sends, copied rather than guessed. Tier `ask` on
     * the server, so success means "a decision card was raised".
     */
    suspend fun switchModel(ref: String): ApiResult<Unit> =
        postCard("/api/models/switch", """{"ref":${quote(ref)}}""")

    /** `GET /api/models/disk` - each installed model's size on the PC. */
    suspend fun modelDisk(): ApiResult<JsonObject> = probe(ModelDisk.DISK_PATH)

    /**
     * `POST /api/models/remove {"refs": [...]}` - raises ONE `remove_model`
     * card; a success means the card is up, not that anything was removed.
     */
    suspend fun removeModel(ref: String): ApiResult<Unit> =
        postCard(ModelDisk.REMOVE_PATH, """{"refs":[${quote(ref)}]}""")

    /** `POST /api/models/rollback {}` - tier `auto`, never waits. */
    suspend fun rollbackModel(): ApiResult<Unit> = postJson("/api/models/rollback", "{}")

    /**
     * `POST /api/models/install {"ref": ...}` - same body shape as
     * [switchModel], same `brain_model` command on the desktop side, same
     * tier `ask`: a 2xx means a decision card was raised, not that anything
     * downloaded. The owner types `ref` in, the same as at a terminal or in
     * `ollama pull <ref>` - there is still no on-phone BROWSING of what is
     * installable, only of what already is (`models()`, above). CLAUDE.md's
     * 2026-09-20 amendment is the record of this being allowed; see it for
     * why a typed name and not a catalogue.
     */
    suspend fun installModel(ref: String): ApiResult<Unit> =
        postCard("/api/models/install", """{"ref":${quote(ref)}}""")

    // ------------------------------------------------- autonomy proposals --

    /**
     * A note sent before the first decision on a proposal -
     * `docs/AUTONOMY-PROPOSALS.md` §3b. This is NOT a decision and approves
     * nothing. The desktop keeps the note with the card (the card itself
     * does not change) and hands it to the model together with the owner's
     * answer, whichever answer that is.
     *
     * Served by the desktop's `backend/task-control.patch`. A 404 means that
     * patch is not applied there, and [JarvisRuntime] says so; a 409 means
     * the card is no longer waiting.
     */
    suspend fun amend(id: String, note: String): ApiResult<Unit> {
        val encodedId = java.net.URLEncoder.encode(id, "UTF-8")
        return postJson("/api/pending/$encodedId/amend", """{"note":${quote(note)}}""")
    }

    /**
     * Pause, resume, stop, or add a note to whatever Atlas is currently
     * running - `docs/AUTONOMY-PROPOSALS.md` §3d. None of the four names a
     * task id: the project's own rule (one human decision, one bounded
     * plan) means there is never more than one thing running that could
     * need one, the same reasoning the desktop's own client code gives for
     * its matching, argument-free calls.
     *
     * Served by the desktop's `backend/task-control.patch`, under exactly
     * these names. Stop and Pause need no approval card; Resume raises one
     * listing the steps that are left and runs nothing until it is
     * approved. A 409 means there was nothing to act on (nothing running or
     * paused); a 404 means the patch is not applied - see [TaskControl].
     */
    suspend fun pauseTask(): ApiResult<Unit> = postJson("/api/task/pause", "{}")

    suspend fun resumeTask(): ApiResult<Unit> = postJson("/api/task/resume", "{}")

    suspend fun stopTask(): ApiResult<Unit> = postJson("/api/task/stop", "{}")

    /** The same route, naming ONE mini agent: only that one stops ([MiniAgents.stopBody]). */
    suspend fun stopMiniAgent(n: Int): ApiResult<Unit> = postJson("/api/task/stop", MiniAgents.stopBody(n))

    /**
     * The owner's "yes for this session" on a cloud offer (2026-12-19,
     * `backend/jarvis_cloud_kinds.py`, JARVIS-API "Cloud help by kind"): ONE
     * conversation id and ONE of the two kinds [CloudOffer.SESSION_KINDS]. The
     * PC keeps it 120 minutes for that conversation and kind; every privacy
     * gate still runs on every turn. No card: it is the owner's own tap.
     */
    suspend fun cloudSessionYes(conversationId: String, kind: String): ApiResult<Unit> =
        postJson(
            CloudOffer.SESSION_PATH,
            JsonObject(
                mapOf(
                    "conversation_id" to JsonPrimitive(conversationId),
                    "kind" to JsonPrimitive(kind),
                ),
            ).toString(),
        )

    /**
     * "Stop everything" - `backend/jarvis_stop_all.py`. The PC's answer is
     * `{"ok", "stopped": [sentences], "problems", "message"}`; see
     * [StopEverything]. Never a card, never gated on a stale link.
     * [body] is `{}` for Stop everything, or
     * [com.jarvis.client.voice.SpokenStop.BODY] for the smaller stop a
     * spoken "stop" asks for (2026-12-15).
     */
    suspend fun stopEverything(body: String = "{}"): ApiResult<JsonObject> =
        withContext(Dispatchers.IO) {
            val target = url("/api/stop_all") ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = body.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    when {
                        resp.isSuccessful -> ApiResult.Ok(obj ?: JsonObject(emptyMap()))
                        resp.code == 401 || resp.code == 403 -> ApiResult.Failed(ApiError.BadToken)
                        resp.code == 404 -> ApiResult.Failed(ApiError.NotFound)
                        else -> ApiResult.Failed(ApiError.Server(resp.code, text.take(200)))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    suspend fun injectTaskNote(note: String): ApiResult<Unit> =
        postJson("/api/task/note", """{"note":${quote(note)}}""")

    // ------------------------------------------------------------ update ----
    // "Update Atlas" (docs/JARVIS-API.md section 226; shapes in [PhoneUpdate]):
    // the phone reads the PC's update state and ASKS for the update. The ask
    // raises ONE approval card on the PC; this call never starts an update.

    /** `GET /api/update/status` - versions, phase, and whether asking is allowed. */
    suspend fun updateStatus(): ApiResult<JsonObject> = probe(PhoneUpdate.STATUS_PATH)

    // ------------------------------------------------------- model status ----
    // "Loaded now" and "Measured results" (docs/JARVIS-API.md 160.1 and 160.2;
    // shapes in [ModelStatus]). Two reads the PC allows a paired phone since
    // 2026-12-12; neither changes anything, and neither is a model catalogue.

    /** `GET /api/models/resources` - what is loaded on the PC right now. */
    suspend fun modelResources(): ApiResult<JsonObject> = probe(ModelStatus.RESOURCES_PATH)

    /** `GET /api/models/measured` - the benchmark results already stored on the PC. */
    suspend fun modelMeasured(): ApiResult<JsonObject> = probe(ModelStatus.MEASURED_PATH)

    /**
     * One of the three model-advisor POSTs a paired phone may make since
     * 2026-12-12 ([PresetAdvice]): the preset suggestions, the owner's opinion
     * on them, or a benchmark of a model the PC already has. A benchmark can
     * take minutes (the PC's own cap is 540 s), so all three ride [cardCall],
     * which outlasts it. The raw answer is kept so the PC's own refusal words
     * (a 409 "not installed", a 503 with no graphics card) reach the screen.
     */
    suspend fun presetAdvice(path: String, json: String): PresetAdvice.Reply = withContext(Dispatchers.IO) {
        val target = url(path) ?: return@withContext PresetAdvice.Reply(0, null)
        val req = Request.Builder()
            .post(json.toRequestBody("application/json".toMediaType()))
            .url(target)
            .authed()
            .build()
        runCatching {
            cardCall.newCall(req).execute().use { resp ->
                val text = resp.body?.string().orEmpty()
                val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }.getOrNull()
                PresetAdvice.Reply(resp.code, obj)
            }
        }.getOrElse { PresetAdvice.Reply(0, null) }
    }

    /**
     * `POST /api/update/request` - ask for the update. The body is fixed and
     * empty ([PhoneUpdate.REQUEST_BODY]); the PC answers 202 `pending` while its
     * card is up, or 409 with its own sentence. Both are ANSWERS, so they come
     * back through [postExplained].
     */
    suspend fun updateRequest(): ApiResult<JsonObject> =
        postExplained(PhoneUpdate.REQUEST_PATH, PhoneUpdate.REQUEST_BODY)

    /** `POST /api/update/setting` - [PhoneUpdate.choiceBody] or the stop-trimming body. */
    suspend fun updateSetting(body: String): ApiResult<JsonObject> =
        postExplained(PhoneUpdate.SETTING_PATH, body)


    // ------------------------------------------------------------ notes ----

    /**
     * Files the owner's own words in Logseq, Joplin or Obsidian - [NoteCapture]. The
     * answer is the desktop's job record, 200 when finished and 202 while an
     * approval card waits. A refusal the desktop explained (no Logseq
     * folder, no Joplin token, "you said no") also comes back as a job, with
     * `state: "not_filed"` and the reason, so the phone can show that
     * sentence rather than a status code.
     */
    suspend fun captureNote(target: String, text: String): ApiResult<JsonObject> {
        val body = NoteCapture.body(target, text)
            ?: return ApiResult.Failed(ApiError.Malformed("the note is empty"))
        return postForJob(NoteCapture.PATH, body)
    }

    /** How a note filed with [captureNote] ended. Never carries its text. */
    suspend fun noteStatus(id: String): ApiResult<JsonObject> = probe(NoteCapture.statusPath(id))

    /**
     * Which note apps the desktop is set up for: the same path with no id,
     * answering `{"ok": true, "targets": [...]}` - names only. Read it with
     * [NoteCapture.targets].
     */
    suspend fun noteTargets(): ApiResult<JsonObject> = probe(NoteCapture.PATH)

    // ------------------------------------------------------------- wiki ----

    /**
     * The wiki builder's documents and whether it can run - [Wiki.read].
     * Names, states and reasons only: the phone never reads a page.
     */
    suspend fun wiki(): ApiResult<JsonObject> = probe(Wiki.PATH)

    /**
     * "Add to wiki" for one document in the desktop's `Jarvis Wiki/Sources`.
     * Answers the job (202, `state: "reading"`), or a refusal the desktop
     * explained (`state: "refused"` with `error`) - both as [ApiResult.Ok],
     * for [Wiki.describe]. Nothing is written until the card it raises is
     * approved.
     */
    suspend fun wikiIngest(source: String): ApiResult<JsonObject> {
        val body = Wiki.body(source)
            ?: return ApiResult.Failed(ApiError.Malformed("no document named"))
        return postForJob(Wiki.INGEST_PATH, body)
    }

    /** How one "Add to wiki" is going. Never carries a page's text. */
    suspend fun wikiJob(id: String): ApiResult<JsonObject> = probe(Wiki.statusPath(id))

    // --------------------------------------------------------- protection ----
    // "Protected from Atlas" (2026-10-31; the contract is
    // .dsh-scratch/PROTECTED-ITEMS-2026-10-31/CONTRACT.md, the shapes are
    // [Protected]): the PC's owner-editable list of folders, files and programs
    // Atlas may not touch. The phone may LIST it and ASK for one entry to be
    // removed. Adding happens on the PC (its own pickers) or through a chat
    // request, which raises a card - there is no phone add route and no phone
    // file browser, by the contract.

    /** `GET /api/protection` - the entries, the two modes and the PC's own words. */
    suspend fun protection(): ApiResult<JsonObject> = probe(Protected.PATH)

    /**
     * Ask the PC to remove one protected entry. Removal is LOOSENING, so the
     * PC always raises ONE approval card and answers `waiting` (202); the entry
     * stays until the owner approves it. A refusal the PC explained (unknown
     * id, bad body) is its own sentence, through [postExplained].
     */
    suspend fun protectionRemove(id: String): ApiResult<JsonObject> {
        val body = Protected.removeBody(id)
            ?: return ApiResult.Failed(ApiError.Malformed("no entry named"))
        return postExplained(Protected.REMOVE_PATH, body)
    }


    // ------------------------------------------------------------ notes ----
    // The notes editor's four routes (docs/JARVIS-API.md; the contract is
    // .dsh-scratch/NOTES-EDITOR-2026-10-31/CONTRACT.md and the shapes live in
    // [Notes]). Every one of them is a READ of the PC's answer that may also be
    // the PC's plain refusal (`{"ok": false, "error": ...}`), including on a
    // 4xx/503 - so they go through [getExplained], not [probe], which would
    // throw the sentence away.

    /**
     * Every `.md`/`.txt` note in the owner's Obsidian vault, newest first.
     * NEVER note text - `GET /api/notes/list` carries paths, titles, sizes and
     * mtimes only. [query] is the search text ([Notes.listPath] bounds it).
     */
    suspend fun notesList(query: String): ApiResult<JsonObject> = getExplained(Notes.listPath(query))

    /** One note's text and the sha256 the edit must start from. */
    suspend fun notesRead(path: String): ApiResult<JsonObject> = getExplained(Notes.readPath(path))

    // ------------------------------------------------------ share a copy ----
    // See [ShareCopy] for the shapes and rules; these only carry them. Atlas
    // sends nothing: the PC only writes the words and keeps pasted replies.

    suspend fun sharePreview(kind: ShareCopy.Kind, id: String): ApiResult<JsonObject> =
        postExplained(ShareCopy.PREVIEW_PATH, ShareCopy.body(kind, id))

    suspend fun shareReplies(kind: ShareCopy.Kind, id: String): ApiResult<JsonObject> =
        getExplained(ShareCopy.repliesPath(kind, id))

    suspend fun shareReplyAdd(kind: ShareCopy.Kind, id: String, from: String, text: String):
        ApiResult<JsonObject> =
        postExplained(ShareCopy.REPLIES_PATH, ShareCopy.addBody(kind, id, from, text))

    suspend fun shareReplyDelete(replyId: String): ApiResult<JsonObject> =
        postExplained(ShareCopy.DELETE_PATH, ShareCopy.deleteBody(replyId))

    /**
     * Save one note's text. The desktop raises ONE `edit_vault_note` approval
     * card and answers `waiting` (202); the write happens only after the owner
     * approves. A stale `expected_sha256` answers `conflict` and writes
     * nothing - both are answers, for [Notes.describe]. Nothing here approves.
     */
    suspend fun notesSave(path: String, text: String, expectedSha256: String): ApiResult<JsonObject> {
        val body = Notes.saveBody(path, text, expectedSha256)
            ?: return ApiResult.Failed(ApiError.Malformed("no note named"))
        return postExplained(Notes.SAVE_PATH, body)
    }

    /** How one save is going: `waiting` / `saved` / `denied` / `failed`. */
    suspend fun notesSaveStatus(id: String): ApiResult<JsonObject> =
        getExplained(Notes.statusPath(id))

    /** Rename ONE note (section 170.10): raises the PC's one card, answers `waiting`. */
    suspend fun notesRename(path: String, title: String): ApiResult<JsonObject> {
        val body = Notes.renameBody(path, title)
            ?: return ApiResult.Failed(ApiError.Malformed("no note or no usable name"))
        return postExplained(Notes.RENAME_PATH, body)
    }

    /** Move ONE note into a vault folder (section 170.10): one card, `waiting`. */
    suspend fun notesMove(path: String, folder: String, createFolder: Boolean): ApiResult<JsonObject> {
        val body = Notes.moveBody(path, folder, createFolder)
            ?: return ApiResult.Failed(ApiError.Malformed("no note or no folder named"))
        return postExplained(Notes.MOVE_PATH, body)
    }

    /** How one rename or move is going: `waiting` / `saved` / `denied` / `failed`. */
    suspend fun notesChangeStatus(id: String): ApiResult<JsonObject> =
        getExplained(Notes.changeStatusPath(id))

    // ------------------------------------------------------------ watch ----

    /** `GET /api/watch` - the topics being watched ([Watch.read]). */
    suspend fun watch(): ApiResult<JsonObject> = probe(Watch.PATH)

    /** `GET /api/watch/report` - what is new. A peek: reading it marks nothing read. */
    suspend fun watchReport(): ApiResult<JsonObject> = probe(Watch.REPORT_PATH)

    /** Watch a topic. [body] is [Watch.addBody]'s. */
    suspend fun watchAdd(body: String): ApiResult<DesktopWrite.Outcome> = postWrite(Watch.ADD_PATH, body)

    /** Forget a topic and everything remembered about it. */
    suspend fun watchRemove(name: String): ApiResult<DesktopWrite.Outcome> =
        postWrite(Watch.REMOVE_PATH, Watch.removeBody(name))

    /** Mark everything new as read - the consume, where [watchReport] is the peek. */
    suspend fun watchSeen(): ApiResult<DesktopWrite.Outcome> = postWrite(Watch.SEEN_PATH, Watch.SEEN_BODY)

    // ----------------------------------------------------------- skills ----

    /**
     * Removes one skill: `{"name": ..., "remove": true}`, as the desktop sends
     * it. Removal only - there is no route that installs a skill, because
     * installing runs the scanner and the gate on the PC.
     */
    suspend fun removeSkill(name: String): ApiResult<DesktopWrite.Outcome> =
        postWrite(Skills.DECIDE_PATH, Skills.removeBody(name))

    /**
     * Turns one skill off or back on: `{"name": ..., "on": ...}` to
     * `POST /api/skills/state`, as the desktop's Skills card does. Never sends
     * `remove` - a turned-off skill's parked copy is deleted on the PC alone.
     */
    suspend fun setSkillOn(name: String, on: Boolean): ApiResult<DesktopWrite.Outcome> =
        postWrite(Skills.STATE_PATH, Skills.stateBody(name, on))

    // -------------------------------------------------- lock private files ----

    /** `GET /api/lock`: the PC's six private files and where each stands. A read. */
    suspend fun lockView(): ApiResult<JsonObject> = probe(LockSettings.PATH)

    /**
     * ASKS the PC to lock or unlock one file: `{"file": ..., "change": ...}`. The PC
     * raises ONE approval card (answer 202, waiting) and changes nothing without a yes.
     */
    suspend fun requestLockChange(file: String, change: String): ApiResult<DesktopWrite.Outcome> =
        postWrite(LockSettings.PATH, LockSettings.body(file, change))

    // ---------------------------------------------------- the Roadmap ----

    /** `GET /api/roadmap`: every idea, by status. A read. */
    suspend fun roadmapView(): ApiResult<JsonObject> = probe(Roadmap.PATH)

    /** `GET /api/roadmap/status`: what is built and tested. A read. */
    suspend fun testingStatus(): ApiResult<JsonObject> = probe(Roadmap.STATUS_PATH)

    /** `GET /api/roadmap/file`: one picture or document of one idea. A read. */
    suspend fun roadmapFile(slug: String, name: String): ApiResult<JsonObject> =
        probe(Roadmap.filePath(slug, name))

    // ---------------------------------------------------- Atlas's trash bin ----

    /** `GET /api/trash`: what is in Atlas's trash, the keep times, whether a card waits. A read. */
    suspend fun trashView(): ApiResult<JsonObject> = probe(TrashSettings.PATH)

    /**
     * ONE change to the trash, with a body built by [TrashSettings] only. Restore
     * and a longer keep time happen at once; deleting for good, emptying and a
     * shorter keep time raise ONE approval card (answer 202, waiting).
     */
    suspend fun trashChange(body: String): ApiResult<DesktopWrite.Outcome> =
        postWrite(TrashSettings.PATH, body)

    // ------------------------------------------ check-ins you write yourself ----

    /** `GET /api/checkin-list`: the list, the switch and how often. A read. */
    suspend fun checkinListView(): ApiResult<JsonObject> = probe(CheckinList.PATH)

    /**
     * ONE change to the check-in list ([CheckinList]'s bodies). Turning it ON raises
     * ONE approval card on the PC (answer 202, waiting); every other change is at once.
     */
    suspend fun changeCheckinList(body: String): ApiResult<DesktopWrite.Outcome> =
        postWrite(CheckinList.PATH, body)

    /** The learning switch - see [MemoryCounts]. ON answers 202 waiting while a card is up. */
    suspend fun setLearning(on: Boolean): ApiResult<DesktopWrite.Outcome> =
        postWrite(MemoryCounts.LEARNING_WRITE_PATH, MemoryCounts.learningBody(on))

    // ------------------------------------------------ automatic learning ----
    // docs/JARVIS-API.md section 19 (2026-09-24). See [AutoLearn] for the
    // shapes, the words and the rules; these only carry them.

    /** `GET /api/memory/learning`: the two automatic-learning switches and their cards. */
    suspend fun autoLearnSettings(): ApiResult<JsonObject> = probeKeeping503(AutoLearn.SETTINGS_PATH)

    /**
     * One switch. ON answers 202 waiting while its approval card is up; OFF is
     * immediate, and withdraws an ON card still waiting.
     */
    suspend fun setAutoLearn(which: AutoLearn.Which, on: Boolean): ApiResult<DesktopWrite.Outcome> =
        postWrite(which.path, AutoLearn.enabledBody(on))

    /** `GET /api/memory/auto`: one page of the facts saved without a card, newest first. */
    suspend fun autoFacts(before: Double? = null, limit: Int = AutoLearn.PAGE): ApiResult<JsonObject> =
        probeKeeping503(AutoLearn.listPath(before, limit))

    /** `GET /api/memory/auto?quiet=1` (2026-12-13): every fact kept quiet ([KeptQuiet]). */
    suspend fun quietFacts(): ApiResult<JsonObject> = probeKeeping503(KeptQuiet.PATH)

    /**
     * `GET /api/memory/fault` - the ONE learning-fault banner (2026-11-09,
     * docs/JARVIS-API.md section 213). A read: it carries the PC's own
     * sentence, a count and times, never a fact's words.
     */
    suspend fun memoryFault(): ApiResult<JsonObject> = probe(MemoryFault.PATH)

    /**
     * `POST /api/memory/fault/retry` - "Retry now". It re-runs the PC's own
     * batch check: it approves nothing, saves nothing and decides no
     * proposal. 200 even when the check still fails (the PC's `outcome` says
     * so), so the answer object is the thing to read.
     */
    suspend fun retryMemoryFault(): ApiResult<JsonObject> =
        postObject(MemoryFault.RETRY_PATH, "{}")

    // ------------------------------------------------- smartwatch notifications ----
    // docs/JARVIS-API.md; see [WatchNotify] for the shapes and words.

    /** `GET /api/notifications/watch`: `{"enabled", "waiting", "last", "why"}`. */
    suspend fun watchNotifySettings(): ApiResult<JsonObject> = probe(WatchNotify.PATH)

    /**
     * The switch. ON answers 202 waiting while its approval card is up; OFF
     * is immediate, and withdraws an ON card still waiting.
     */
    suspend fun setWatchNotify(on: Boolean): ApiResult<DesktopWrite.Outcome> =
        postWrite(WatchNotify.PATH, WatchNotify.enabledBody(on))

    // ------------------------------------------------- picture mode for the screen ----
    // docs/JARVIS-API.md section 96.1; see [ScreenPicture] for the shapes and
    // words. Decided on the PC like every other approval-card switch here.

    /** `GET /api/screen/picture`: `{"enabled", "waiting", "line", "measured_words", "install_line", ...}`. */
    suspend fun screenPictureSettings(): ApiResult<JsonObject> = probe(ScreenPicture.PATH)

    /**
     * The switch. ON answers 202 waiting while its approval card is up; OFF is
     * immediate, and withdraws an ON card still waiting.
     */
    suspend fun setScreenPicture(on: Boolean): ApiResult<DesktopWrite.Outcome> =
        postWrite(ScreenPicture.PATH, ScreenPicture.enabledBody(on))

    // ------------------------------------------------- the headless browser ----
    // docs/JARVIS-API.md section 97; see [BrowserEngine] for the shapes and
    // words. Decided on the PC like every other approval-card switch here.

    /** `GET /api/browser/engine`: `{"obscura", "waiting", "mode", "line", "status_line", "install_line", ...}`. */
    suspend fun browserEngineSettings(): ApiResult<JsonObject> = probe(BrowserEngine.PATH)

    /**
     * The switch. ON answers 202 waiting while its approval card is up; OFF is
     * immediate, and withdraws an ON card still waiting.
     */
    suspend fun setBrowserEngine(on: Boolean): ApiResult<DesktopWrite.Outcome> =
        postWrite(BrowserEngine.PATH, BrowserEngine.enabledBody(on))

    /**
     * Which browser Atlas uses by default. At once, no card. Nothing but a
     * body [BrowserEngine.modeBody] made is sent.
     */
    suspend fun setBrowserEngineMode(body: String): ApiResult<DesktopWrite.Outcome> =
        postWrite(BrowserEngine.PATH, body)

    // ------------------------------------------------- the data sandbox ----
    // docs/JARVIS-API.md section 142; see [SandboxExec] for the shapes and
    // words. Decided on the PC like every other approval-card switch here.

    /** `GET /api/sandbox`: `{"enabled", "waiting", "line", "status", "why", "last"}`. */
    suspend fun sandboxExecSettings(): ApiResult<JsonObject> = probe(SandboxExec.PATH)

    /**
     * The switch. ON answers 202 waiting while its approval card is up; OFF is
     * immediate, and withdraws an ON card still waiting.
     */
    suspend fun setSandboxExec(on: Boolean): ApiResult<DesktopWrite.Outcome> =
        postWrite(SandboxExec.PATH, SandboxExec.enabledBody(on))

    // ------------------------------------------------- pairing and devices ----
    // docs/PAIRING-DESIGN.md §6.2 and §6.4.

    /**
     * One of the two pairing routes that take NO key (`/api/pair/claim`,
     * `/api/pair/collect`): the phone has none yet, and the sums in the body
     * are what prove it may ask. Sent to [base] - the PC named by the QR code
     * or the typed name, never the saved address - and deliberately not
     * [authed]: no `X-Jarvis-Token`. It still sends `X-Jarvis-Client: hud`,
     * which the PC's origin check requires of every request. Status 0 means
     * nothing answered. Nothing about the request or its answer is logged.
     */
    suspend fun pairPost(base: String, path: String, json: String): Pair<Int, JsonObject?> =
        withContext(Dispatchers.IO) {
            if (path != Pairing.CLAIM_PATH && path != Pairing.COLLECT_PATH) return@withContext 0 to null
            val target = runCatching { (base.trimEnd('/') + path).toHttpUrlOrNull() }.getOrNull()
                ?: return@withContext 0 to null
            val req = Request.Builder()
                .url(target)
                .post(json.toRequestBody("application/json".toMediaType()))
                .header(CLIENT_HEADER, CLIENT_VALUE)
                .header(SURFACE_HEADER, SURFACE_VALUE)
                .header("Accept", "application/json")
                .build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    resp.code to runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }.getOrNull()
                }
            }.getOrElse { 0 to null }
        }

    /** `GET /api/devices`: every device with its own key, and the old shared key's state. */
    suspend fun devices(): ApiResult<JsonObject> = probe(Devices.PATH)

    /**
     * `POST /api/devices/remove`, `/api/devices/label` or `/api/devices/shared`:
     * the status and the body come back together ([Devices.removeSaid],
     * [Devices.labelSaid], [Devices.retireSaid]), so the PC's reason is shown.
     * A 401 is a refused key.
     *
     * The allowed routes are [Devices.POST_PATHS] and nothing else, so a route
     * that is added to the app cannot be forgotten here - which is exactly what
     * happened to the label route, and what this check reads (see that list).
     */
    suspend fun devicesPost(path: String, json: String): ApiResult<Pair<Int, JsonObject?>> =
        withContext(Dispatchers.IO) {
            if (path !in Devices.POST_PATHS) {
                return@withContext ApiResult.Failed(ApiError.Malformed("not a devices route"))
            }
            val target = url(path) ?: return@withContext ApiResult.Failed(noAddress())
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }.getOrNull()
                    if (resp.code == 401) ApiResult.Failed(ApiError.BadToken) else ApiResult.Ok(resp.code to obj)
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    // ------------------------------------------------- reading phone notifications ----
    // docs/JARVIS-API.md §61; see [PhoneNotifications] for the shapes and
    // words. This switch is decided on the PC, the same as every other one
    // here, even though only this phone ever acts on it (ARCHITECTURE §8).

    /** `GET /api/notifications/phone`: `{"enabled", "waiting", "last", "why"}`. */
    suspend fun phoneNotificationsSettings(): ApiResult<JsonObject> = probe(PhoneNotifications.PATH)

    /**
     * Whether the PC is watching its own screen ("Watch with me",
     * docs/JARVIS-API.md section 62): `{on, state, left_s, ...}` and never a
     * word from the screen. Read to show the sign on this phone too.
     */
    suspend fun screenWatch(): ApiResult<JsonObject> = probe(ScreenRules.PATH)

    /**
     * Ends the PC's watching. The one thing the phone may send to that route:
     * a stop is accepted from anywhere, while starting or asking is refused
     * unless the request comes from the PC itself. Never a card.
     */
    suspend fun stopScreenWatch(): ApiResult<Unit> = postJson(ScreenRules.PATH, ScreenRules.STOP_BODY)

    /**
     * The switch. ON answers 202 waiting while its approval card is up; OFF
     * is immediate, and withdraws an ON card still waiting.
     */
    suspend fun setPhoneNotifications(on: Boolean): ApiResult<DesktopWrite.Outcome> =
        postWrite(PhoneNotifications.PATH, PhoneNotifications.enabledBody(on))

    /**
     * [probe], except that a 503 keeps its body: `ApiError.Server(503, body)`
     * instead of [ApiError.NotAvailable], so the PC's own `error` ("automatic
     * learning is not installed on this PC, ...") reaches the owner
     * ([AutoLearn.readFailure]). Only the automatic-learning reads use it;
     * every other route's 503 is unchanged.
     */
    private suspend fun probeKeeping503(path: String): ApiResult<JsonObject> = withContext(Dispatchers.IO) {
        val target = url(path) ?: return@withContext ApiResult.Failed(
            noAddress(),
        )
        val req = Request.Builder().url(target).get().authed().build()
        runCatching {
            shortCall.newCall(req).execute().use {
                if (it.code == 503) {
                    return@use ApiResult.Failed(ApiError.Server(503, it.body?.string().orEmpty().take(2000)))
                }
                if (!it.isSuccessful) return@use ApiResult.Failed(errorFor(it))
                val text = it.body?.string().orEmpty()
                runCatching {
                    when (val el = JarvisJson.parseToJsonElement(text)) {
                        is JsonObject -> ApiResult.Ok(el)
                        else -> ApiResult.Failed(ApiError.Malformed("not a JSON object"))
                    }
                }.getOrElse { ApiResult.Failed(ApiError.Malformed(it.message ?: "bad json")) }
            }
        }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
    }

    /**
     * `POST /api/memory/forget`: ONE fact, retired rather than deleted. The
     * same route as the desktop's Forget; the phone sends no `valid_to`
     * ("stopped being true just now", the usual case). A 404 - no such fact -
     * comes back as [ApiError.NotFound].
     */
    suspend fun forgetFact(id: Long): ApiResult<JsonObject> =
        postForJob(AutoLearn.FORGET_PATH, AutoLearn.forgetBody(id))

    /** `POST /api/memory/edit`: ONE fact reworded, the desktop's "Reword". */
    suspend fun editFact(id: Long, text: String): ApiResult<JsonObject> =
        postForJob(AutoLearn.EDIT_PATH, AutoLearn.editBody(id, text))

    /**
     * `POST /api/memory/erase`: "Erase the words" of ONE fact - its words
     * wiped from the PC for good, its dates kept (the owner's decision,
     * 2026-09-24). `alsoDeleteConversation` (2026-09-27): "Also delete the
     * chat it came from" - off unless the owner checks the box. The status
     * and body come back whole ([MemoryErase.Reply]):
     * a 404 that says "no such fact" and a 404 from a PC without the route
     * must read differently, and [postForJob] would make both [ApiError.NotFound].
     * [MemoryErase.said] reads it.
     */
    suspend fun eraseFact(id: Long, alsoDeleteConversation: Boolean = false): ApiResult<MemoryErase.Reply> =
        withContext(Dispatchers.IO) {
            val target = url(MemoryErase.PATH) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = MemoryErase.body(id, alsoDeleteConversation)
                .toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    if (resp.code == 401 || resp.code == 403) {
                        ApiResult.Failed(ApiError.BadToken)
                    } else {
                        ApiResult.Ok(MemoryErase.Reply(resp.code, obj))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * `GET /api/memory/profile`: "Always keep in mind" - the facts the owner
     * pinned, and how many of the list's characters they use
     * ([MemoryProfile.parse]). A 404 or 501 is a PC without the list
     * ([MemoryProfile.missing]).
     */
    suspend fun memoryProfile(): ApiResult<JsonObject> = probe(MemoryProfile.PATH)

    /**
     * `GET /api/memory/shared`: "Between us" - the facts the owner tagged
     * as a shared joke or nickname ([MemoryShared.parse]). A 404 or 501 is
     * a PC without the list ([MemoryShared.missing]).
     */
    suspend fun memoryShared(): ApiResult<JsonObject> = probe(MemoryShared.PATH)

    /**
     * `GET /api/memory/entities`: "People and things" - the names saved facts
     * are linked to, with the fact ids behind each and no words
     * ([Entities.parse]). The words come from [memoryUsed]. A read.
     */
    suspend fun memoryEntities(): ApiResult<JsonObject> = probe(Entities.PATH)

    /**
     * `GET /api/people/dossier?name=`: one person's read-only dossier
     * ([PeopleDossier]), opened by tapping their name in People and things
     * (LM-4; JARVIS-API section 143). The word `name` is the PC's own name
     * for them and is %-encoded here. A read.
     */
    suspend fun peopleDossier(name: String): ApiResult<JsonObject> =
        probe(PeopleDossier.path(name))

    /**
     * `GET /api/schedule`: "Coming up" - the timers, alarms, reminders and
     * the to-do list ([Schedule.parse]). A 404 or 501 is a PC without the
     * scheduler ([Schedule.missing]). A read.
     */
    suspend fun schedule(): ApiResult<JsonObject> = probe(Schedule.PATH)

    /** GET /api/schedule/upcoming: the PC's ONE Coming-up grouping (PR-S2). A read. */
    suspend fun scheduleUpcoming(): ApiResult<JsonObject> = probe(Upcoming.PATH)

    /**
     * `GET /api/schedule?id=`: ONE job, also one that went off in the last
     * day - how a notification gets its words, since the `schedule` event
     * carries the id and the kind only ([Schedule.parseOne]). A read.
     */
    suspend fun scheduleJob(id: String): ApiResult<JsonObject> {
        if (!Schedule.validId(id)) return ApiResult.Failed(ApiError.Malformed("not a job id"))
        return probe(Schedule.PATH + "?id=" + id)
    }

    /**
     * `GET /api/calendar?days=N`: Atlas's OWN calendar - the events kept on
     * the PC beside `schedule.db`, not the phone's calendar provider and not a
     * Google account ([Calendar.parse]). A 404 or 501 is a PC without it
     * ([Calendar.missing]). A read, so it is never held on a stale link.
     */
    suspend fun calendar(days: Int): ApiResult<JsonObject> {
        val n = days.coerceIn(1, Calendar.MAX_DAYS)
        return probe(Calendar.PATH + "?days=" + n)
    }

    /**
     * `GET /api/briefing`: the latest morning briefing, the briefing jobs and
     * what a briefing includes ([Briefing.parse]). A 404 or 501 is a PC
     * without it ([Briefing.missing]). A read.
     */
    suspend fun briefing(): ApiResult<JsonObject> = probe(Briefing.PATH)

    /**
     * Reminder offers for a promise in chat ([PromiseOffer], 2026-12-13).
     * `POST /api/promise` with `{"text"}` asks about one typed line (a read
     * on the PC), with `{"answer"}` is the owner's tap, with `{"on"}` is the
     * switch; `GET` reads the switch.
     */
    suspend fun promise(body: String): ApiResult<JsonObject> = postObject(PromiseOffer.PATH, body)

    suspend fun promiseStatus(): ApiResult<JsonObject> = probe(PromiseOffer.PATH)

    /** `GET /api/loose-ends` ([LooseEnds], 2026-12-24). A read. */
    suspend fun looseEnds(): ApiResult<JsonObject> = probe(LooseEnds.PATH)

    /**
     * `POST /api/loose-ends`. A 409 "are you sure?" keeps its body, so the
     * screen can ask and send the change again.
     */
    suspend fun changeLooseEnds(json: String): ApiResult<JsonObject> = withContext(Dispatchers.IO) {
        val target = url(LooseEnds.PATH) ?: return@withContext ApiResult.Failed(noAddress())
        val body = json.toRequestBody("application/json".toMediaType())
        val req = Request.Builder().url(target).post(body).authed().build()
        runCatching {
            shortCall.newCall(req).execute().use {
                if (!it.isSuccessful && it.code != 409) return@use ApiResult.Failed(errorFor(it))
                val answer = JarvisJson.parseToJsonElement(it.body?.string().orEmpty()) as? JsonObject
                if (answer != null && (it.code != 409 || LooseEnds.needsConfirm(answer))) {
                    ApiResult.Ok(answer)
                } else {
                    ApiResult.Failed(ApiError.Malformed("not an answer this app knows"))
                }
            }
        }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
    }

    /**
     * When Atlas speaks up by itself ([Offers], 2026-12-24). `POST /api/offers`
     * with `{"pause"}` asks, after an answer, whether there is one thing to
     * bring up; with `{"claim"}` whether the phone's own project offer may show;
     * with `{"questions"}` or `{"ideas"}` it is the switch. `GET` reads them.
     */
    suspend fun offers(body: String): ApiResult<JsonObject> = postObject(Offers.PATH, body)

    suspend fun offersStatus(): ApiResult<JsonObject> = probe(Offers.PATH)

    /**
     * `GET /api/ui/commands?device=phone`: the screen-layout commands chat has
     * left for THIS phone ([ChatLayout.parseCommands]). A read; a PC without
     * the route answers a failure, which the caller ignores.
     */
    suspend fun uiCommands(): ApiResult<JsonObject> = probe(ChatLayout.COMMANDS_PATH)

    /** `POST /api/ui/commands/result`: the phone's one answer to a command. */
    suspend fun uiCommandAnswer(json: String): ApiResult<Unit> = postJson(ChatLayout.RESULT_PATH, json)

    /**
     * `GET /api/today/cockpit` - the Today board (GTD-2, 2026-10-18; the one
     * real phone gap the 2026-10-31 parity audit named, ported that day;
     * docs/JARVIS-API.md section 82.7, shapes in [Today]). A READ, so never
     * held on a stale link. [hidden] asks the PC to withhold every word: the
     * board sends `?hidden=1` while the private lists are hidden or App lock
     * is on, and the PC answers with a board and no sections at all.
     * [probeKeeping503] keeps a 503's own sentence (`{"available": false,
     * "why": ...}`), which the board shows in the PC's words.
     */
    suspend fun todayCockpit(hidden: Boolean): ApiResult<JsonObject> =
        probeKeeping503(Today.cockpitPath(hidden))

    /**
     * `POST /api/today/cockpit {"enabled": ...}` - the board's own said-I'd-do
     * switch. OFF is immediate; ON is 202 while ONE `change_own_config`
     * approval card waits, and nothing is read until a person approves it.
     * The answer's own `message` / `waiting` / `enabled` are [Today.switchSaid].
     */
    suspend fun setTodayUnspoken(enabled: Boolean): ApiResult<JsonObject> =
        postExplained(Today.COCKPIT_PATH, Today.unspokenBody(enabled))

    /**
     * `POST /api/briefing/senders`: "Show who new emails are from". OFF is
     * done at once; ON is 202 while ONE approval card waits on the PC.
     */
    suspend fun setBriefingSenders(on: Boolean): ApiResult<DesktopWrite.Outcome> =
        postWrite(Briefing.SENDERS_PATH, Briefing.sendersBody(on))

    /** Windows gets 30 seconds to read the words in one picture (backend jarvis_ocr.TIMEOUT_S). */
    private val photoCall: OkHttpClient by lazy {
        client.newBuilder()
            .readTimeout(45, TimeUnit.SECONDS)
            .callTimeout(50, TimeUnit.SECONDS)
            .build()
    }

    /**
     * `POST /api/photo/scan` ("Photo to reminder", JARVIS-API.md section 83):
     * the PC reads the dates in one picture and PROPOSES a reminder
     * ([PhotoReminder.parse] reads the answer). It sets nothing up, so it is
     * not held on a stale link, like every read. The body is
     * [PhotoReminder.scanBody]'s: a `data:image/` picture only.
     */
    suspend fun photoScan(json: String): ApiResult<Pair<Int, JsonObject?>> = withContext(Dispatchers.IO) {
        val target = url(PhotoReminder.SCAN_PATH) ?: return@withContext ApiResult.Failed(noAddress())
        val body = json.toRequestBody("application/json".toMediaType())
        val req = Request.Builder().url(target).post(body).authed().build()
        runCatching {
            photoCall.newCall(req).execute().use { resp ->
                val text = resp.body?.string().orEmpty()
                val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }.getOrNull()
                if (resp.code == 401 || resp.code == 403) {
                    ApiResult.Failed(ApiError.BadToken)
                } else {
                    ApiResult.Ok(resp.code to obj)
                }
            }
        }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
    }

    /** A widget preview waits for the PC's AI model: it gets 150 seconds there. */
    private val widgetDraftCall: OkHttpClient by lazy {
        client.newBuilder()
            .readTimeout(170, TimeUnit.SECONDS)
            .callTimeout(175, TimeUnit.SECONDS)
            .build()
    }

    /** `GET /api/widgets` - the saved widgets, the previews and the menu ([JarvisWidgets]). A read. */
    suspend fun widgets(): ApiResult<JsonObject> = probe(JarvisWidgets.LIST_PATH)

    /**
     * `GET /api/widgets/show?id=` - one widget, filled in now on the PC. A read.
     *
     * Since 2026-11-14 a PREVIEW id ("d...") is read the same way: the PC
     * fills a draft from the same readers and saves nothing, so Brain ->
     * Widgets can draw a real live preview instead of a list of sentences.
     * No new route and no new request type - [JarvisWidgets.showableId].
     */
    suspend fun widgetShow(id: String): ApiResult<JsonObject> {
        if (!JarvisWidgets.showableId(id)) return ApiResult.Failed(ApiError.Malformed("not a widget id"))
        return probe(JarvisWidgets.SHOW_PATH + "?id=" + id)
    }

    /**
     * One of the widget POSTs ([JarvisWidgets.POST_PATHS]) - anything else is
     * refused here, before anything is sent. The answer's status and body
     * come back together, so the PC's own sentence is shown for a refusal.
     */
    suspend fun widgetPost(path: String, json: String): ApiResult<Pair<Int, JsonObject?>> =
        withContext(Dispatchers.IO) {
            if (path !in JarvisWidgets.POST_PATHS) {
                return@withContext ApiResult.Failed(ApiError.Malformed("not a widget route"))
            }
            val target = url(path) ?: return@withContext ApiResult.Failed(noAddress())
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            val caller = if (path == JarvisWidgets.DRAFT_PATH) widgetDraftCall else shortCall
            runCatching {
                caller.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }.getOrNull()
                    if (resp.code == 401 || resp.code == 403) {
                        ApiResult.Failed(ApiError.BadToken)
                    } else {
                        ApiResult.Ok(resp.code to obj)
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /** `GET /api/notification-styles` - the saved styles, the previews and what is live. A read. */
    suspend fun notificationStyles(): ApiResult<JsonObject> = probe(NotificationStyle.LIST_PATH)

    /**
     * One of the notification-style POSTs ([NotificationStyle.POST_PATHS]) -
     * anything else is refused here, before anything is sent. The answer's
     * status and body come back together, so the PC's own sentence is shown
     * for a refusal.
     */
    suspend fun notificationStylePost(path: String, json: String): ApiResult<Pair<Int, JsonObject?>> =
        withContext(Dispatchers.IO) {
            if (path !in NotificationStyle.POST_PATHS) {
                return@withContext ApiResult.Failed(ApiError.Malformed("not a notification-style route"))
            }
            val target = url(path) ?: return@withContext ApiResult.Failed(noAddress())
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            val caller = if (path == NotificationStyle.DRAFT_PATH) widgetDraftCall else shortCall
            runCatching {
                caller.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }.getOrNull()
                    if (resp.code == 401 || resp.code == 403) {
                        ApiResult.Failed(ApiError.BadToken)
                    } else {
                        ApiResult.Ok(resp.code to obj)
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /** "Brief me now" can wait for a slow calendar or mail server: the PC gives them 25 seconds. */
    private val briefingCall: OkHttpClient by lazy {
        client.newBuilder()
            .readTimeout(45, TimeUnit.SECONDS)
            .callTimeout(50, TimeUnit.SECONDS)
            .build()
    }

    /**
     * `POST /api/briefing/now`: put one together now ([Briefing.parse] reads
     * the answer). It only READS on the PC - no card, nothing changes - so
     * it is not held on a stale link, like every read.
     */
    suspend fun briefingNow(missed: Boolean = false): ApiResult<JsonObject> = withContext(Dispatchers.IO) {
        val target = url(Briefing.NOW_PATH) ?: return@withContext ApiResult.Failed(
            noAddress(),
        )
        // {"missed": true}: "What did I miss?" (2026-09-25) - the same route.
        val body = if (missed) Briefing.MISSED_BODY else "{}"
        val req = Request.Builder().url(target)
            .post(body.toRequestBody("application/json".toMediaType())).authed().build()
        runCatching {
            briefingCall.newCall(req).execute().use {
                if (!it.isSuccessful) return@use ApiResult.Failed(errorFor(it))
                val text = it.body?.string().orEmpty()
                runCatching {
                    when (val el = JarvisJson.parseToJsonElement(text)) {
                        is JsonObject -> ApiResult.Ok(el)
                        else -> ApiResult.Failed(ApiError.Malformed("not a JSON object"))
                    }
                }.getOrElse { ApiResult.Failed(ApiError.Malformed(it.message ?: "bad json")) }
            }
        }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
    }

    /**
     * `POST /api/schedule/act` (ONE job: pause, resume, delete, done) or
     * `POST /api/schedule/add` (one to-do item). The status and body come
     * back whole ([Schedule.Reply]), like [pinFact]: a 404 that says "no such
     * job" and a 404 from a PC without the route must read differently.
     */
    suspend fun scheduleWrite(path: String, json: String): ApiResult<Schedule.Reply> =
        withContext(Dispatchers.IO) {
            if (path != Schedule.ACT_PATH && path != Schedule.ADD_PATH) {
                return@withContext ApiResult.Failed(ApiError.Malformed("not a schedule route"))
            }
            val target = url(path) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    if (resp.code == 401 || resp.code == 403) {
                        ApiResult.Failed(ApiError.BadToken)
                    } else {
                        ApiResult.Ok(Schedule.Reply(resp.code, obj))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * `POST /api/calendar/add`, `/act` or `/settings`: ONE event at a time, or
     * the PC's own ON/OFF switch. The status and body come back whole
     * ([Calendar.Reply]), like [scheduleWrite], because a 404 that says
     * "no such event" and a 404 from a PC without the route must read
     * differently, and because a 409 (a full store) has its own sentence.
     */
    suspend fun calendarWrite(path: String, json: String): ApiResult<Calendar.Reply> =
        withContext(Dispatchers.IO) {
            if (path != Calendar.ADD_PATH && path != Calendar.ACT_PATH &&
                path != Calendar.SETTINGS_PATH
            ) {
                return@withContext ApiResult.Failed(ApiError.Malformed("not a calendar route"))
            }
            val target = url(path) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    if (resp.code == 401 || resp.code == 403) {
                        ApiResult.Failed(ApiError.BadToken)
                    } else {
                        ApiResult.Ok(Calendar.Reply(resp.code, obj))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * `GET /api/goals`: every goal, draft or active or stopped ([Goals.parse]).
     * A 404 or 501 is a PC without Goals ([Goals.missing]). A read.
     */
    suspend fun goals(): ApiResult<JsonObject> = probe(Goals.PATH)

    /** `GET /api/goals/<id>`: one goal ([Goals.parseOne]). A read. */
    suspend fun goal(id: String): ApiResult<JsonObject> {
        if (!Goals.validId(id)) return ApiResult.Failed(ApiError.Malformed("not a goal id"))
        return probe("${Goals.PATH}/$id")
    }

    /**
     * `POST /api/goals` (a new draft), `.../accept`, `.../step` or
     * `.../stop`. The status and body come back whole ([Goals.Reply]), like
     * [scheduleWrite]: a 404 that says "no such goal" and a 404 from a PC
     * without Goals at all must read differently ([Goals.createdSaid] /
     * [Goals.acceptedSaid] / [Goals.changedSaid]).
     */
    suspend fun goalsWrite(path: String, json: String): ApiResult<Goals.Reply> =
        withContext(Dispatchers.IO) {
            val target = url(path) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    if (resp.code == 401 || resp.code == 403) {
                        ApiResult.Failed(ApiError.BadToken)
                    } else {
                        ApiResult.Ok(Goals.Reply(resp.code, obj))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * `GET /api/habits` and `GET /api/mood` ([LifeLog.parseHabits] /
     * [LifeLog.parseMood]). A 404 or 501 is a PC without them ([LifeLog.missing]).
     * Reads. Their writes go through [goalsWrite]: it only POSTs a path and a JSON
     * body and hands back the status and body whole, which is all they need.
     */
    suspend fun habits(): ApiResult<JsonObject> = probe(LifeLog.HABITS_PATH)

    suspend fun mood(): ApiResult<JsonObject> = probe(LifeLog.MOOD_PATH)

    /**
     * `GET /api/trackers` ([Trackers.parse]): every tracker, its newest entries
     * and this month's plain sum. A 404 or 501 is a PC without the route
     * ([LifeLog.missing]). A read; its one write goes through [goalsWrite].
     */
    suspend fun trackers(): ApiResult<JsonObject> = probe(Trackers.PATH)

    /**
     * `GET /api/workout/profile` ([Workout.parse]): the owner's own training
     * style and the coach's settings. A 404 or 501 is a PC without the coach
     * ([Workout.missing]). A read; its writes go through [goalsWrite].
     */
    suspend fun workout(): ApiResult<JsonObject> = probe(Workout.PROFILE_PATH)

    /** `GET /api/workout/log?days=7` ([Workout.parseLog]): the logged entries, newest first. A read. */
    suspend fun workoutLog(): ApiResult<JsonObject> = probe(Workout.logPath())

    /** `GET /api/workout/progress?days=90` ([Workout.parseProgress]): bests and history. A read. */
    suspend fun workoutProgress(): ApiResult<JsonObject> = probe(Workout.progressPath())

    /** `GET /api/workout/ideas` ([Workout.parseIdeas]): ideas for next time. A read. */
    suspend fun workoutIdeas(): ApiResult<JsonObject> = probe(Workout.IDEAS_PATH)

    /** `GET /api/habits/<id>?days=365` - one habit with a year of ticks. */
    suspend fun habitDays(id: String): ApiResult<JsonObject> = probe(LifeLog.habitDaysPath(id))

    /**
     * The quiz calls wait for the PC's local model (writing questions,
     * marking an answer), so they get the long client's time. Lazy, like the
     * other longer clients here.
     */
    private val quizCallClient: OkHttpClient by lazy {
        client.newBuilder()
            .readTimeout(120, TimeUnit.SECONDS)
            .callTimeout(130, TimeUnit.SECONDS)
            .build()
    }

    /**
     * Every "Quiz me on a text" call (`/api/quiz`, docs/STUDY-FROM-TEXT-DESIGN.md
     * section 11): [json] null makes it a GET, otherwise a POST. The status and
     * body come back whole ([Quiz.Reply]) because the PC's error CODE (not the
     * status alone) says what went wrong. The pasted text and the answers are
     * in the request body only - never in a URL, never logged.
     */
    /** `POST /api/phone-sync`: what the phone did while the PC was away (offline/PhoneSync.kt). */
    suspend fun phoneSync(json: String): ApiResult<Quiz.Reply> =
        quizCall(com.jarvis.client.offline.PhoneSyncRules.PATH, json)

    suspend fun quizCall(path: String, json: String?): ApiResult<Quiz.Reply> =
        withContext(Dispatchers.IO) {
            val target = url(path) ?: return@withContext ApiResult.Failed(noAddress())
            val builder = Request.Builder().url(target)
            if (json == null) {
                builder.get()
            } else {
                builder.post(json.toRequestBody("application/json".toMediaType()))
            }
            val req = builder.authed().build()
            runCatching {
                quizCallClient.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    if (resp.code == 401 || resp.code == 403) {
                        ApiResult.Failed(ApiError.BadToken)
                    } else {
                        ApiResult.Ok(Quiz.Reply(resp.code, obj))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * Every "My study decks" call (`/api/decks...`, `/api/review...`;
     * docs/QUIZ-DECKS-DESIGN.md, contract C4): [json] null makes it a GET,
     * otherwise a POST. The status and body come back whole ([Decks.Reply])
     * because the PC's error code and its own `message` are what the screen
     * shows. Card words travel in the request body only - never in a URL,
     * never logged. Reviewing calls no model, so the short client is enough.
     */
    suspend fun decksCall(path: String, json: String?): ApiResult<Decks.Reply> =
        withContext(Dispatchers.IO) {
            val target = url(path) ?: return@withContext ApiResult.Failed(noAddress())
            val builder = Request.Builder().url(target)
            if (json == null) {
                builder.get()
            } else {
                builder.post(json.toRequestBody("application/json".toMediaType()))
            }
            val req = builder.authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    if (resp.code == 401 || resp.code == 403) {
                        ApiResult.Failed(ApiError.BadToken)
                    } else {
                        ApiResult.Ok(Decks.Reply(resp.code, obj))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * `GET /api/memory/used?ids=`: the words of the few facts an answer used
     * (its `X-Jarvis-Route` names them by id only), or that automatic
     * learning just saved (the `memory_saved` event's ids) - the owner's
     * decision of 2026-09-25. [MemoryUsed.parse] reads it. A read.
     */
    suspend fun memoryUsed(ids: List<Long>): ApiResult<JsonObject> {
        val path = MemoryUsed.path(ids)
            ?: return ApiResult.Failed(ApiError.Malformed("no fact ids to read"))
        return probe(path)
    }

    /**
     * `GET /api/chat/sources?turn_id=`: this answer's own reading-tool
     * receipts (a note, a wiki page, a web result, a file - by reference
     * only) and its quote check - feasibility I42/I132, the same `turn_id`
     * [Feedback] and [MemoryUsed] already use. [ChatSources.parse] reads
     * it. A read.
     */
    suspend fun chatSources(turnId: String?): ApiResult<JsonObject> {
        val path = ChatSources.path(turnId)
            ?: return ApiResult.Failed(ApiError.Malformed("no answer id to read"))
        return probe(path)
    }

    /**
     * `GET /api/retrieve?q=...&count=1`: how many things the PC's own search
     * reached for, and how many were near misses - **counts only, never the
     * matched words** (the owner's decision of 2026-10-08, "Just the
     * number"; docs/RETRIEVE-PORT-BRIEF.md option B;
     * [RetrieveCount]). `count=1` is what makes the reply carry no `text`,
     * no id and no kind at all. A read, and never sent at all unless the PC
     * says it has the count-only read ([RetrieveCount.CAPABILITY]), because
     * an older PC would answer with the words themselves.
     */
    suspend fun retrieveCount(question: String?): ApiResult<JsonObject> {
        val path = RetrieveCount.path(question)
            ?: return ApiResult.Failed(ApiError.Malformed("no question to count for"))
        return probe(path)
    }

    /**
     * `GET /api/chat/table?id=` - the spending table a chat answer announced
     * with `: jarvis-table <id>` in its stream (docs/JARVIS-API.md section
     * 100.2). `X-Jarvis-Token` and `X-Jarvis-Client: hud` ride along like on
     * every request ([authed]); the token is never logged. The id is checked
     * to be exactly 32 lowercase hex characters before it goes into the URL
     * ([Spending.tablePath]). A read. A 404 is "gone"
     * ([Spending.gone]): the PC keeps a table two hours, in memory only.
     */
    /** `GET /api/chat/visual?id=` - the card an answer announced ([VisualChat]). A read. */
    suspend fun chatVisual(id: String?): ApiResult<JsonObject> {
        val path = VisualChat.cardPath(id)
            ?: return ApiResult.Failed(ApiError.Malformed("no card id to read"))
        return probe(path)
    }

    /**
     * `POST /api/chat/visual/export` - the PC writes the words of a file from
     * the card sent back. It changes nothing on the PC, so it is not held on a
     * stale link.
     */
    suspend fun exportVisual(json: String): ApiResult<JsonObject> = withContext(Dispatchers.IO) {
        val target = url(VisualChat.EXPORT_PATH) ?: return@withContext ApiResult.Failed(noAddress())
        val body = json.toRequestBody("application/json".toMediaType())
        val req = Request.Builder().url(target).post(body).authed().build()
        runCatching {
            shortCall.newCall(req).execute().use { resp ->
                if (!resp.isSuccessful) return@use ApiResult.Failed(errorFor(resp))
                val obj = runCatching {
                    JarvisJson.parseToJsonElement(resp.body?.string().orEmpty()) as? JsonObject
                }.getOrNull()
                if (obj == null) ApiResult.Failed(ApiError.Malformed("bad json")) else ApiResult.Ok(obj)
            }
        }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
    }

    suspend fun chatTable(id: String?): ApiResult<JsonObject> {
        val path = Spending.tablePath(id)
            ?: return ApiResult.Failed(ApiError.Malformed("no table id to read"))
        return probe(path)
    }

    /**
     * `GET /api/spending` - the bank layouts, categories and waiting files,
     * read-only on the phone ([Spending.parseView]). Any device may read it. A read.
     */
    suspend fun spending(): ApiResult<JsonObject> = probe(Spending.VIEW_PATH)

    /**
     * `GET /api/retirement/defaults` - the Retirement what-if form: fields,
     * limits, units, the made-up default figures and the PC's words
     * ([Retirement.parseDefaults]). Any device may read it. A read.
     */
    suspend fun retirementDefaults(): ApiResult<JsonObject> = probe("/api/retirement/defaults")

    /** A run can take up to 30 seconds on the PC (its own cap), so this waits a little longer. */
    private val retirementClient: OkHttpClient by lazy {
        client.newBuilder()
            .readTimeout(40, TimeUnit.SECONDS)
            .callTimeout(45, TimeUnit.SECONDS)
            .build()
    }

    /**
     * `POST /api/retirement/run` - the typed boxes ([Retirement.requestBody])
     * in, the status and JSON body back whole ([Retirement.Reply]) because the
     * PC's error code and its own message say what to show. `X-Jarvis-Client:
     * hud` and the token ride along like on every request ([authed]); the
     * body is the owner's money and is never logged or kept.
     */
    suspend fun retirementRun(json: String): ApiResult<Retirement.Reply> =
        withContext(Dispatchers.IO) {
            val target = url("/api/retirement/run") ?: return@withContext ApiResult.Failed(noAddress())
            val req = Request.Builder().url(target)
                .post(json.toRequestBody("application/json".toMediaType())).authed().build()
            runCatching {
                retirementClient.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }.getOrNull()
                    if (resp.code == 401 || resp.code == 403) {
                        ApiResult.Failed(ApiError.BadToken)
                    } else {
                        ApiResult.Ok(Retirement.Reply(resp.code, obj))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * `POST /api/memory/profile`: pin or unpin ONE fact (the owner's
     * decision, 2026-09-24). The status and body come back whole
     * ([MemoryProfile.Reply]), like [eraseFact]: a 404 that says "no such
     * fact" and a 404 from a PC without the route must read differently, and
     * a 409 carries the PC's own sentence. [MemoryProfile.said] reads it.
     */
    suspend fun pinFact(id: Long, pinned: Boolean): ApiResult<MemoryProfile.Reply> =
        withContext(Dispatchers.IO) {
            val target = url(MemoryProfile.PATH) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = MemoryProfile.body(id, pinned).toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    if (resp.code == 401 || resp.code == 403) {
                        ApiResult.Failed(ApiError.BadToken)
                    } else {
                        ApiResult.Ok(MemoryProfile.Reply(resp.code, obj))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * "Forget a time frame" (docs/JARVIS-API.md section 64): a read (`json`
     * null, a GET - the status or the list for some days) or ONE change (a
     * POST of `json` - "Forget these", which makes the PC raise ONE card, or
     * Undo). The path comes from [ForgetRange] and nothing outside
     * `/api/memory/forget_range` is sent. The status and body come back
     * whole ([ForgetRange.Reply]): a 404 the PC sent itself and a 404 from a
     * PC without the routes read differently.
     */
    suspend fun forgetRangeCall(path: String, json: String?): ApiResult<ForgetRange.Reply> =
        withContext(Dispatchers.IO) {
            if (path != ForgetRange.PATH && !path.startsWith(ForgetRange.PATH + "/")) {
                return@withContext ApiResult.Failed(ApiError.Malformed("not a forget-range route"))
            }
            val target = url(path) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val builder = Request.Builder().url(target)
            if (json == null) {
                builder.get()
            } else {
                builder.post(json.toRequestBody("application/json".toMediaType()))
            }
            val req = builder.authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    if (resp.code == 401 || resp.code == 403) {
                        ApiResult.Failed(ApiError.BadToken)
                    } else {
                        ApiResult.Ok(ForgetRange.Reply(resp.code, obj))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * Topic controls (docs/JARVIS-API.md section 107): a read (`json` null,
     * a GET - the list, a preview, a review batch, "Show them") or ONE change
     * (a POST of `json`). The path comes from [Topics] and nothing outside
     * `/api/topics` is sent. The status and body come back whole
     * ([Topics.Reply]): a 202 (a card was raised), a 404 the PC sent itself
     * ("that topic is not there any more") and a 404 from a PC without the
     * routes all read differently. Carries the pairing token and
     * `X-Jarvis-Client: hud` like every call ([authed]); neither is logged.
     */
    suspend fun topicsCall(path: String, json: String?): ApiResult<Topics.Reply> =
        withContext(Dispatchers.IO) {
            if (path != Topics.TOPICS_PATH && !path.startsWith(Topics.TOPICS_PATH + "/") &&
                !path.startsWith(Topics.TOPICS_PATH + "?")
            ) {
                return@withContext ApiResult.Failed(ApiError.Malformed("not a topics route"))
            }
            val target = url(path) ?: return@withContext ApiResult.Failed(noAddress())
            val builder = Request.Builder().url(target)
            if (json == null) {
                builder.get()
            } else {
                builder.post(json.toRequestBody("application/json".toMediaType()))
            }
            val req = builder.authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }.getOrNull()
                    if (resp.code == 401 || resp.code == 403) {
                        ApiResult.Failed(ApiError.BadToken)
                    } else {
                        ApiResult.Ok(Topics.Reply(resp.code, obj))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * "Inbox tidy by voice" (docs/JARVIS-API.md section 95): the status (a
     * GET of [InboxTidy.PATH] - counts and the PC's own words, never a sender
     * or a subject) or Undo (a POST of an empty object to
     * [InboxTidy.UNDO_PATH], no card). Nothing else is sent: the tidy itself
     * is asked for in chat, and the PC raises the one approval card. The
     * status and body come back whole ([InboxTidy.Reply]): a 404 the PC sent
     * itself and a 404 from a PC without the routes read differently.
     */
    suspend fun inboxTidyCall(undo: Boolean): ApiResult<InboxTidy.Reply> =
        withContext(Dispatchers.IO) {
            val target = url(if (undo) InboxTidy.UNDO_PATH else InboxTidy.PATH)
                ?: return@withContext ApiResult.Failed(noAddress())
            val builder = Request.Builder().url(target)
            if (undo) {
                builder.post("{}".toRequestBody("application/json".toMediaType()))
            } else {
                builder.get()
            }
            val req = builder.authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    if (resp.code == 401 || resp.code == 403) {
                        ApiResult.Failed(ApiError.BadToken)
                    } else {
                        ApiResult.Ok(InboxTidy.Reply(resp.code, obj))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * The Undo button under an answer ([UndoChange], 2026-12-13): a read of
     * the receipts that answer named (`GET /api/receipts?ids=`), or ONE ask
     * to put one back (`POST /api/receipts/<id>/undo`), which makes the PC
     * raise its ONE `undo_action` approval card - this approves nothing. The
     * path comes from [UndoChange.readPath] or [UndoChange.undoPath], and
     * nothing outside `/api/receipts` is sent. The status and body come back
     * whole: a 404 from a PC without the routes and the PC's own "no receipt
     * with that id" read differently.
     */
    suspend fun receiptsCall(path: String, post: Boolean): ApiResult<UndoChange.Reply> =
        withContext(Dispatchers.IO) {
            if (!path.startsWith(UndoChange.LIST_PATH)) {
                return@withContext ApiResult.Failed(ApiError.Malformed("not a receipts route"))
            }
            val target = url(path) ?: return@withContext ApiResult.Failed(noAddress())
            val builder = Request.Builder().url(target)
            if (post) {
                builder.post("{}".toRequestBody("application/json".toMediaType()))
            } else {
                builder.get()
            }
            val req = builder.authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    if (resp.code == 401 || resp.code == 403) {
                        ApiResult.Failed(ApiError.BadToken)
                    } else {
                        ApiResult.Ok(UndoChange.Reply(resp.code, obj))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * Projects (docs/JARVIS-API.md section 88): a read (`json` null, a GET)
     * or ONE change (a POST of `json`). The path comes from [Projects] -
     * [Projects.PATH], [Projects.projectPath], [Projects.benchPath] or
     * [Projects.writePath] - and nothing outside `/api/projects` is sent.
     * The status and body come back whole ([Projects.Reply]): a 404 that
     * says "no such project" and a 404 from a PC without Projects read
     * differently, and a 403 that carries `pc_only` is the PC saying "on the
     * PC only", not a bad token.
     */
    suspend fun projectsCall(path: String, json: String?): ApiResult<Projects.Reply> =
        withContext(Dispatchers.IO) {
            if (path != Projects.PATH && !path.startsWith(Projects.PATH + "/")) {
                return@withContext ApiResult.Failed(ApiError.Malformed("not a projects route"))
            }
            val target = url(path) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val builder = Request.Builder().url(target)
            if (json == null) {
                builder.get()
            } else {
                builder.post(json.toRequestBody("application/json".toMediaType()))
            }
            val req = builder.authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    val pcOnly = (obj?.get("pc_only") as? JsonPrimitive)?.booleanOrNull == true
                    if (resp.code == 401 || (resp.code == 403 && !pcOnly)) {
                        ApiResult.Failed(ApiError.BadToken)
                    } else {
                        ApiResult.Ok(Projects.Reply(resp.code, obj))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * The activity heatmap (docs/JARVIS-API.md section 105.1): a GET of
     * `/api/progress/activity`, [weeks] kept to 4..26. The status and body come
     * back whole ([Progress.Reply]) - a 404 from a PC without the route means
     * "draw nothing". A read; nothing is kept.
     */
    suspend fun progressActivity(weeks: Int): ApiResult<Progress.Reply> =
        progressCall("/api/progress/activity?weeks=" + weeks.coerceIn(4, 26), null)

    /** The balance chart and its picker (section 105.2): a GET of `/api/progress/balance`. */
    suspend fun progressBalance(): ApiResult<Progress.Reply> =
        progressCall("/api/progress/balance", null)

    /**
     * Replaces the balance chart's areas (section 105.3): a POST of
     * `/api/progress/balance` with [Progress.saveBody]. No card. A refusal comes
     * back as a 400 whose sentence is shown as sent.
     */
    suspend fun progressBalanceSave(json: String): ApiResult<Progress.Reply> =
        progressCall("/api/progress/balance", json)

    private suspend fun progressCall(path: String, json: String?): ApiResult<Progress.Reply> =
        withContext(Dispatchers.IO) {
            val target = url(path) ?: return@withContext ApiResult.Failed(noAddress())
            val builder = Request.Builder().url(target)
            if (json == null) {
                builder.get()
            } else {
                builder.post(json.toRequestBody("application/json".toMediaType()))
            }
            val req = builder.authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }.getOrNull()
                    if (resp.code == 401 || resp.code == 403) {
                        ApiResult.Failed(ApiError.BadToken)
                    } else {
                        ApiResult.Ok(Progress.Reply(resp.code, obj))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * The picture gallery (docs/JARVIS-API.md section 129): a GET of
     * `/api/pictures`. A 404 from a PC without the route draws nothing at all
     * ([Pictures.Reply.MISSING]); a body saying `hidden` is the PC telling the
     * phone that the private lists are hidden, and not one prompt is in it.
     * A read; nothing is kept.
     */
    suspend fun pictures(): ApiResult<Pictures.Reply> =
        picturesCall("/api/pictures", null).let { result ->
            when (result) {
                is ApiResult.Ok -> ApiResult.Ok(Pictures.readReply(result.value.first, result.value.second))
                is ApiResult.Failed -> result
            }
        }

    /**
     * ONE picture's PNG bytes: a GET of `/api/pictures/file?id=<id>`. The id
     * is checked by [Pictures.filePath] before this is called, so the phone can
     * never ask the PC for another path. The picture is decoded from base64 and
     * never written to disk by this layer - the plate hands it to the phone's
     * own Pictures collection.
     */
    suspend fun pictureBytes(id: String): ApiResult<ByteArray> {
        val path = Pictures.filePath(id) ?: return ApiResult.Failed(ApiError.NotFound)
        return when (val r = picturesCall(path, null)) {
            is ApiResult.Ok -> {
                val bytes = Pictures.pngBytes(r.value.second)
                if (bytes == null || bytes.isEmpty()) {
                    ApiResult.Failed(ApiError.Malformed(Pictures.WORDS.getValue("unreadable")))
                } else {
                    ApiResult.Ok(bytes)
                }
            }
            is ApiResult.Failed -> r
        }
    }

    // ------------------------------------------- send a file to the phone ----
    // The owner's ask of 2026-10-31 and Gemini's Q7 slice (docs/JARVIS-API.md
    // section 172; the shapes and the PC's sentences live in [SendFile]). Both
    // are READS of the PC: this phone never approves a file and never names a
    // path - the card was raised and answered on the PC, and the routes take
    // an id. Since 2026-11-14 a download is ONE SLICE PER REQUEST (`offset`,
    // `length`), so the 2 GiB cap is a loop of 1 MiB answers rather than one
    // impossible answer.

    /**
     * `GET /api/docker/containers`: `{"docker", "services", "words", "why"}` -
     * the containers on Atlas's OWN list (`backend/jarvis_docker.py`'s
     * `SERVICES`), their state, and the PC's own sentences for the screen. A
     * read: it starts nothing and changes nothing (docs/DOCKER-INTEGRATION-DESIGN.md).
     */
    suspend fun dockerContainers(): ApiResult<JsonObject> = probe(Docker.PATH_LIST)

    /**
     * One start or stop. A start answers 202 waiting while its approval card is
     * up; a stop only ever makes Atlas do less, so it is immediate. Nothing but
     * a body [Docker.body] made is sent.
     */
    suspend fun setDockerService(body: String): ApiResult<DesktopWrite.Outcome> =
        postWrite(Docker.PATH_SERVICE, body)

    /**
     * ONE call whose status AND body come back whole, so a route that answers a
     * refusal with its own sentence keeps it: a 404 for a file whose ten minutes
     * passed, a 409 for a file that changed, a 416 for an offset past the end -
     * each is the PC's words, not a bare code. 401/403 is the one failure named
     * precisely. The same reading as [picturesCall], for the file routes.
     *
     * [call] is the client: the list and the receipt use [shortCall], while one
     * download slice (1 MiB over Tailscale or Meshnet) uses [client]'s looser
     * read timeout - [shortCall]'s 20 s whole-call bound would cut a slow but
     * healthy slice. [json] turns the same call into a POST with that body
     * (the receipt); null is a GET.
     */
    private suspend fun filesCall(
        path: String,
        call: OkHttpClient = shortCall,
        json: String? = null,
    ): ApiResult<Pair<Int, JsonObject?>> =
        withContext(Dispatchers.IO) {
            val target = url(path) ?: return@withContext ApiResult.Failed(noAddress())
            val req = Request.Builder().url(target)
                .apply {
                    if (json == null) {
                        get()
                    } else {
                        post(json.toRequestBody("application/json".toMediaType()))
                    }
                }
                .authed().build()
            runCatching {
                call.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching {
                        JarvisJson.parseToJsonElement(text) as? JsonObject
                    }.getOrNull()
                    if (resp.code == 401 || resp.code == 403) {
                        ApiResult.Failed(ApiError.BadToken)
                    } else {
                        ApiResult.Ok(resp.code to obj)
                    }
                }
            }.getOrElse {
                ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it)))
            }
        }

    /** `GET /api/files/send` - the files the owner approved for this phone. */
    suspend fun sendFiles(): ApiResult<SendFile.ListReply> =
        when (val r = filesCall(SendFile.LIST_PATH)) {
            is ApiResult.Ok -> ApiResult.Ok(SendFile.readList(r.value.first, r.value.second))
            is ApiResult.Failed -> r
        }

    /**
     * `GET /api/files/download?id=&offset=&length=` - ONE slice of ONE approved
     * file. The id, the offset and the length are checked against the PC's own
     * shape first ([SendFile.downloadPath]), so this can never ask for a path
     * and can never ask for more than one slice. The slice is decoded and its
     * own sha256 checked here ([SendFile.readChunk]); the bytes are handed up,
     * this layer writes nothing to disk.
     */
    suspend fun downloadChunk(id: String, offset: Long, length: Int): ApiResult<SendFile.Chunk> {
        val path = SendFile.downloadPath(id, offset, length)
            ?: return ApiResult.Failed(ApiError.NotFound)
        return when (val r = filesCall(path, client)) {
            is ApiResult.Ok -> ApiResult.Ok(SendFile.readChunk(r.value.first, r.value.second))
            is ApiResult.Failed -> r
        }
    }

    /**
     * `POST /api/files/ack {"id": …}` - the phone's receipt for ONE file whose
     * whole-file SHA-256 has already matched (Gemini's Q1, 2026-11-14). It
     * consumes the PC's id at once instead of leaving it to the PC's 60-second
     * grace.
     *
     * The id is checked against the PC's own shape first ([SendFile.ackBody]),
     * so a filename or a path is never put on the wire, and the receipt rides
     * the same [filesCall] as the list: token + origin, 401/403 named as a bad
     * pairing token, and the PC's status and body kept. A 404 (a PC older than
     * the route), a 409 (sent before the last piece) and a 5xx all read as
     * [SendFile.Ack.Ignored] rather than an error: the caller is not told, the
     * grace expires the id anyway, and the verified file is already on the
     * phone.
     */
    suspend fun ackFile(id: String): ApiResult<SendFile.Ack> {
        val body = SendFile.ackBody(id) ?: return ApiResult.Failed(ApiError.NotFound)
        return when (val r = filesCall(SendFile.ACK_PATH, json = body)) {
            is ApiResult.Ok -> ApiResult.Ok(SendFile.readAck(r.value.first, r.value.second))
            is ApiResult.Failed -> r
        }
    }

    /**
     * Draws one picture (section 129): a POST of `/api/pictures` with the words
     * the owner typed. No card. A refusal comes back as its own status and
     * sentence - "nothing is set up yet", "start it on this PC" or "the switch
     * is off" - and the caller shows that sentence as sent.
     *
     * TWO REQUESTS WHEN THE CARD HAS TO BE FREED (the final contract, added
     * 2026-10-25). The FIRST request answers **409 `needs: "free_card"`** and
     * moves nothing: the PC is asking whether it may set the everyday chat
     * aside. The owner's own tap sends the same words plus `free_card: true`
     * ([Pictures.confirmBody]); no other request can carry that key. BOTH
     * requests run on [makeCall]: the first one is the draw itself whenever
     * the everyday chat is not holding the card.
     *
     * The answer is read by [Pictures.readMake] and handed up whole, because a
     * 409 question, a 409 "still drawing", a 403 `pc_only` from an older PC
     * and an ordinary refusal are four different things to the screen - and
     * none of them is a bad pairing token. A 401 always is, and a 403 that is
     * NOT `pc_only` (a cross-origin refusal) keeps its old reading.
     */
    suspend fun makePicture(body: String): ApiResult<PicturesAnswer> =
        when (val result = picturesCall(Pictures.PATH, body)) {
            is ApiResult.Ok -> ApiResult.Ok(Pictures.readMake(result.value.first, result.value.second))
            is ApiResult.Failed -> result
        }

    /**
     * The one shape all three picture calls share. `(status, body)` comes back
     * whole, because a 404 that means "this PC has no pictures route" and a 503
     * carrying the PC's own plain sentence must read differently - and because a
     * 403 that carries `pc_only` is the PC saying "on the PC only" (the same
     * reading [projectsCall] gives it), not a bad pairing token.
     *
     * A GET keeps the short budget. Every POST is a draw (or the 409 question
     * before one), so it runs on [makeCall]: the first request is the whole
     * draw whenever the everyday chat is not holding the card.
     */
    private suspend fun picturesCall(
        path: String,
        json: String?,
    ): ApiResult<Pair<Int, JsonObject?>> = withContext(Dispatchers.IO) {
        val target = url(path) ?: return@withContext ApiResult.Failed(noAddress())
        val builder = Request.Builder().url(target)
        if (json == null) {
            builder.get()
        } else {
            builder.post(json.toRequestBody("application/json".toMediaType()))
        }
        val req = builder.authed().build()
        runCatching {
            // A GET is quick. EVERY POST is a draw - either the confirm that
            // waits for the whole swap, or the first request, which draws when
            // the everyday chat is not holding the card - so both get the long
            // client (about 380 s for a real draw on this PC).
            val call = if (json == null) shortCall else makeCall
            call.newCall(req).execute().use { resp ->
                val text = resp.body?.string().orEmpty()
                val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }.getOrNull()
                if (resp.code == 401 || (resp.code == 403 && !Pictures.isPcOnly(obj))) {
                    ApiResult.Failed(ApiError.BadToken)
                } else {
                    ApiResult.Ok(resp.code to obj)
                }
            }
        }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
    }

    /**
     * `POST /api/memory/shared`: tag or untag ONE fact "Between us" (the
     * owner's decision, 2026-09-27). The status and body come back whole
     * ([MemoryShared.Reply]), like [pinFact]: a 404 that says "no such
     * fact" and a 404 from a PC without the route must read differently, and     * a 409 carries the PC's own sentence. [MemoryShared.said] reads it.
     */
    suspend fun setShared(id: Long, shared: Boolean): ApiResult<MemoryShared.Reply> =
        withContext(Dispatchers.IO) {
            val target = url(MemoryShared.PATH) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = MemoryShared.body(id, shared).toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    if (resp.code == 401 || resp.code == 403) {
                        ApiResult.Failed(ApiError.BadToken)
                    } else {
                        ApiResult.Ok(MemoryShared.Reply(resp.code, obj))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * `GET /api/about`: the "About you" card (the owner's choice, 2026-12-06):
     * its lines, a waiting draft, the switch and the weekly check
     * ([AboutCard.parse]). A 404 or 501 is a PC without the card
     * ([AboutCard.missing]).
     */
    suspend fun aboutCard(): ApiResult<JsonObject> = probe(AboutCard.PATH)

    /**
     * `POST /api/about`: ONE action on the card. The body is built by
     * [AboutCard.body]; the answer is kept whole ([MemoryShared.Reply]) so a
     * 409 "did not apply" and a 404 from a PC without the route read
     * differently ([AboutCard.said]).
     */
    suspend fun aboutAct(json: String): ApiResult<MemoryShared.Reply> =
        withContext(Dispatchers.IO) {
            val target = url(AboutCard.PATH) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    if (resp.code == 401 || resp.code == 403) {
                        ApiResult.Failed(ApiError.BadToken)
                    } else {
                        ApiResult.Ok(MemoryShared.Reply(resp.code, obj))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * `POST /api/feedback/test-draft`: the owner's yes to "save this question
     * as a test" on an answer already marked wrong (2026-12-08). The body is
     * built by [TestDraft.body]; the PC keeps a draft in its own feedback
     * file, never in memory.
     */
    suspend fun saveTestDraft(json: String): ApiResult<MemoryShared.Reply> =
        withContext(Dispatchers.IO) {
            val target = url(TestDraft.PATH) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    if (resp.code == 401 || resp.code == 403) {
                        ApiResult.Failed(ApiError.BadToken)
                    } else {
                        ApiResult.Ok(MemoryShared.Reply(resp.code, obj))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * `POST /api/memory/feedback`: ONE tap on ONE fact - Wrong, Not relevant
     * here or Don't bring this up (the owner's choice, 2026-12-06). The body
     * is built by [MemoryFeedback.body]; null (a kind or question that is
     * not allowed) sends nothing.
     */
    suspend fun memoryFeedback(json: String): ApiResult<MemoryShared.Reply> =
        withContext(Dispatchers.IO) {
            val target = url(MemoryFeedback.PATH) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    if (resp.code == 401 || resp.code == 403) {
                        ApiResult.Failed(ApiError.BadToken)
                    } else {
                        ApiResult.Ok(MemoryShared.Reply(resp.code, obj))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * A POST whose answer's shape is not written down - read by
     * [DesktopWrite.classify], which uses no field it has not seen the
     * server's other routes use.
     */
    private suspend fun postWrite(path: String, json: String): ApiResult<DesktopWrite.Outcome> =
        withContext(Dispatchers.IO) {
            val target = url(path) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    DesktopWrite.classify(resp.code, obj)
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * One POST whose answer is the PC's own record, whatever its status code -
     * used by [startModelLane], where 202 ("starting"), 200 ("already
     * answering"), 409 (refused) and 502 ("the PC would not start its task")
     * all carry a body the owner is meant to read.
     *
     * An answered refusal is an ANSWER, not a transport error: turning it into
     * one would lose the sentence saying why, and the app would show a generic
     * failure over a perfectly good explanation.
     */
    private suspend fun postJsonFor(path: String, json: String = "{}"): ApiResult<ModelLaneInfo> =
        withContext(Dispatchers.IO) {
            val target = url(path) ?: return@withContext ApiResult.Failed(noAddress())
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    val info = obj?.let {
                        runCatching {
                            JarvisJson.decodeFromJsonElement(ModelLaneInfo.serializer(), it)
                        }.getOrNull()
                    }
                    when {
                        // Any answered status with the route's own record: the
                        // state and the sentence are both in it.
                        info != null -> ApiResult.Ok(info)
                        resp.code == 401 || resp.code == 403 -> ApiResult.Failed(ApiError.BadToken)
                        resp.code == 404 -> ApiResult.Failed(ApiError.NotFound)
                        resp.isSuccessful -> ApiResult.Failed(ApiError.Malformed("not a lane record"))
                        else -> ApiResult.Failed(ApiError.Server(resp.code, text.take(200)))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    private suspend fun postForJob(path: String, json: String): ApiResult<JsonObject> =
        withContext(Dispatchers.IO) {
            val target = url(path) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    when {
                        resp.isSuccessful && obj != null -> ApiResult.Ok(obj)
                        resp.isSuccessful -> ApiResult.Failed(ApiError.Malformed("not a job record"))
                        // An explained refusal is an answer, not a transport error.
                        obj != null && obj.containsKey("state") -> ApiResult.Ok(obj)
                        resp.code == 401 || resp.code == 403 -> ApiResult.Failed(ApiError.BadToken)
                        resp.code == 404 -> ApiResult.Failed(ApiError.NotFound)
                        resp.code == 503 -> ApiResult.Failed(ApiError.NotAvailable)
                        else -> ApiResult.Failed(ApiError.Server(resp.code, text.take(200)))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * A POST whose answer is an ANSWER either way - `{"ok": true, ...}` or
     * `{"ok": false, "error": "<plain words>"}` - rather than a job record or
     * a status code to be translated. [postForJob] cannot be used for this:
     * its "an explained refusal is an answer" branch keys on `state`, which a
     * job record carries and this shape does not, so a 403 or a 409 would
     * arrive at the screen as a bare number - and the whole point of these
     * routes' refusals is the sentence in them.
     *
     * Used by the phone's two BACKUP calls ([Backup.PREPARE_PATH] and
     * [Backup.COMMIT_PATH], `jarvis_backup.py`): the PC's own words are what
     * the screen shows, exactly as it does for every other card and refusal in
     * this app. [http] is the short client unless the PC works before it
     * answers.
     */
    private suspend fun postExplained(
        path: String,
        json: String,
        http: OkHttpClient = shortCall,
    ): ApiResult<JsonObject> =
        withContext(Dispatchers.IO) {
            val target = url(path) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                http.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    when {
                        obj != null && obj.containsKey("ok") -> ApiResult.Ok(obj)
                        resp.isSuccessful && obj != null -> ApiResult.Ok(obj)
                        resp.code == 401 || resp.code == 403 -> ApiResult.Failed(ApiError.BadToken)
                        resp.code == 404 -> ApiResult.Failed(ApiError.NotFound)
                        resp.code == 503 -> ApiResult.Failed(ApiError.NotAvailable)
                        else -> ApiResult.Failed(ApiError.Server(resp.code, text.take(200)))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * A GET whose answer is an ANSWER either way - `{"ok": true, ...}` or
     * `{"ok": false, "error": "<plain words>"}` - rather than a shape or a
     * status code to be translated. The mirror of [postExplained], for the
     * reads that can carry a refusal with a sentence: the notes routes answer
     * 400/404/413/503 that way, and `probe`/`errorFor` would reduce them to a
     * bare number. An object with `ok` in it is passed on AS IT IS, whatever
     * the status code; anything else is the ordinary failure mapping.
     *
     * Used by the notes editor's three GETs ([notesList], [notesRead],
     * [notesSaveStatus]); nothing else should reach for it without the same
     * reason, because its "any status with ok is an answer" rule is exactly
     * what the two callers above want and would be wrong for a route whose
     * 404 means "this desktop is too old".
     */
    private suspend fun getExplained(path: String): ApiResult<JsonObject> =
        withContext(Dispatchers.IO) {
            val target = url(path) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val req = Request.Builder().url(target).get().authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    when {
                        obj != null && obj.containsKey("ok") -> ApiResult.Ok(obj)
                        resp.isSuccessful && obj != null -> ApiResult.Ok(obj)
                        resp.code == 401 || resp.code == 403 -> ApiResult.Failed(ApiError.BadToken)
                        resp.code == 404 -> ApiResult.Failed(ApiError.NotFound)
                        resp.code == 503 -> ApiResult.Failed(ApiError.NotAvailable)
                        else -> ApiResult.Failed(ApiError.Server(resp.code, text.take(200)))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    // ----------------------------------------------------- chat history ----
    // docs/JARVIS-API.md section 18 (2026-09-24). See [ChatLog] for the
    // shapes, the words and the rules; these only carry them.

    /**
     * `GET /api/history`: the switch and one page of conversations, newest
     * first. [archived] true asks for the archived chats only (`&archived=1`,
     * the owner's request of 2026-10-29); the live list never includes them.
     */
    suspend fun history(
        before: Long? = null,
        kind: String? = null,
        tag: String? = null,
        archived: Boolean = false,
    ): ApiResult<JsonObject> = probe(ChatLog.listPath(before, kind = kind, tag = tag, archived = archived))

    /**
     * `GET /api/history/tags` (docs/CHAT-TAGS-DESIGN.md section 10): the
     * owner's tags with a count each. A read; a PC without tags answers 404,
     * which comes back as [ApiError.NotFound].
     */
    suspend fun historyTags(): ApiResult<JsonObject> = probe("/api/history/tags")

    /**
     * `POST /api/history/tags` (add, rename, style, move, delete) or
     * `POST /api/history/tag` (file one chat): the status and body come back
     * whole, so a refusal ({"ok": false, "error", "message"}) reaches the
     * owner as the PC wrote it. [path] is one of the two, nothing else is
     * sent. A 404 without `ok` in the body is a PC without the routes.
     */
    suspend fun tagsPost(path: String, json: String): ApiResult<Pair<Int, JsonObject?>> =
        withContext(Dispatchers.IO) {
            if (path != ChatTags.TAGS_PATH && path != ChatTags.TAG_PATH) {
                return@withContext ApiResult.Failed(ApiError.Malformed("not a tags route"))
            }
            val target = url(path) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }.getOrNull()
                    when {
                        resp.code == 401 || resp.code == 403 -> ApiResult.Failed(ApiError.BadToken)
                        resp.code == 404 && obj?.containsKey("ok") != true -> ApiResult.Failed(ApiError.NotFound)
                        obj != null -> ApiResult.Ok(resp.code to obj)
                        resp.isSuccessful -> ApiResult.Ok(resp.code to null)
                        resp.code == 503 -> ApiResult.Failed(ApiError.NotAvailable)
                        else -> ApiResult.Failed(ApiError.Server(resp.code, ""))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * `POST /api/history/fork` (docs/JARVIS-API.md section 110): [json] is
     * [ChatFork.body], exactly `{"id", "upto"}`. The status and body come back
     * whole, so a refusal ({"ok": false, "error", "message"}) reaches the owner
     * as the PC wrote it. Sent with the pairing token and `X-Jarvis-Client:
     * hud` like every call ([authed]); the token is never logged. A 404
     * without `ok` in the body is a PC without the route.
     */
    suspend fun forkPost(json: String): ApiResult<Pair<Int, JsonObject?>> =
        withContext(Dispatchers.IO) {
            val target = url("/api/history/fork") ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }.getOrNull()
                    when {
                        resp.code == 401 || resp.code == 403 -> ApiResult.Failed(ApiError.BadToken)
                        resp.code == 404 && obj?.containsKey("ok") != true -> ApiResult.Failed(ApiError.NotFound)
                        obj != null -> ApiResult.Ok(resp.code to obj)
                        resp.isSuccessful -> ApiResult.Ok(resp.code to null)
                        resp.code == 503 -> ApiResult.Failed(ApiError.NotAvailable)
                        else -> ApiResult.Failed(ApiError.Server(resp.code, ""))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * `POST /api/history/mark` ("New section here", docs/JARVIS-API.md section
     * 106): [json] is [ChatMark.body], exactly `{"id", "idx", "on"}`. The
     * status and body come back whole so a refusal reaches the owner as the PC
     * wrote it. Same shape and rules as [forkPost]; the token is never logged.
     */
    suspend fun markPost(json: String): ApiResult<Pair<Int, JsonObject?>> = historyWrite(ChatMark.MARK_PATH, json)

    /**
     * `GET /api/history/tags/suggest` (section 104): a read of the "Suggest
     * tags overnight" switch. Never held on a stale link. A 404 is a PC
     * without the route.
     */
    suspend fun tagSuggestState(): ApiResult<JsonObject> = probe(TagSuggest.PATH)

    /** `POST /api/history/tags/suggest`: [json] is [TagSuggest.body], exactly `{"enabled": bool}`. */
    suspend fun tagSuggestPost(json: String): ApiResult<Pair<Int, JsonObject?>> = historyWrite(TagSuggest.PATH, json)

    /**
     * `POST /api/history/pin` (the shared contract, 2026-10-27): [json] is
     * [ChatLog.pinBody], exactly `{"id", "pinned"}`. The status and body come
     * back whole so the PC's own sentence reaches the owner; only ids this
     * phone checked as real are sent. Same rules as [forkPost] - the pairing
     * token and `X-Jarvis-Client: hud`, and the token is never logged.
     */
    suspend fun historyPin(json: String): ApiResult<Pair<Int, JsonObject?>> = historyWrite(ChatLog.PIN_PATH, json)

    /**
     * `POST /api/history/archive` (the owner's request of 2026-10-29): [json] is
     * [ChatLog.archiveBody], exactly `{"id", "archived"}`. Reversible, so no
     * confirm and no approval card; the status and body come back whole so the
     * PC's own sentence reaches the owner. Same rules as [historyPin] - the
     * pairing token and `X-Jarvis-Client: hud`, and the token is never logged.
     */
    suspend fun historyArchive(json: String): ApiResult<Pair<Int, JsonObject?>> =
        historyWrite(ChatLog.ARCHIVE_PATH, json)

    /**
     * `GET /api/history/message-pins` (docs/JARVIS-API.md section 18.8): every
     * pinned message, from every chat, newest pin first. A read, never held on
     * a stale link. A 404 or 501 is a PC without the route.
     */
    suspend fun messagePins(): ApiResult<JsonObject> = probe(MessagePins.LIST_PATH)

    /**
     * `POST /api/history/message-pin` (section 18.8): [json] is
     * [MessagePins.byNumber] or [MessagePins.byWords]. The status and body come
     * back whole so the PC's own sentence reaches the owner. Same rules as
     * [historyPin]; the token is never logged.
     */
    suspend fun messagePinPost(json: String): ApiResult<Pair<Int, JsonObject?>> =
        historyWrite(MessagePins.PIN_PATH, json)

    /**
     * `POST /api/conversations/rename` (2026-12-12): [json] is
     * [ChatLog.renameBody], exactly `{"id", "title"}`. No card - it changes
     * only the chat's name. Same rules as [historyPin] - the pairing token and
     * `X-Jarvis-Client: hud`, and the token is never logged.
     */
    suspend fun historyRename(json: String): ApiResult<Pair<Int, JsonObject?>> =
        historyWrite(ChatLog.RENAME_PATH, json)

    /** `POST /api/conversations/merge` and `/unmerge` (JARVIS-API section 18.10). */
    suspend fun historyMerge(json: String): ApiResult<Pair<Int, JsonObject?>> =
        historyWrite(ChatLog.MERGE_PATH, json)

    suspend fun historyUnmerge(json: String): ApiResult<Pair<Int, JsonObject?>> =
        historyWrite(ChatLog.UNMERGE_PATH, json)

    /** Branch, merge back and undo (section 18.12). A merge-back summary waits
     *  for the PC's model, so these may take longer than other writes. */
    suspend fun branchWrite(path: String, json: String): ApiResult<Pair<Int, JsonObject?>> =
        historyWrite(path, json, shortCall.newBuilder()
            .callTimeout(180, java.util.concurrent.TimeUnit.SECONDS)
            .readTimeout(180, java.util.concurrent.TimeUnit.SECONDS).build())

    /**
     * `GET /api/conversations/deleted` (2026-12-13): the chats still inside
     * the undo window, newest first, and `undo_minutes`. A read; it changes
     * nothing. Same rules as every History call - the pairing token and
     * `X-Jarvis-Client: hud`, and the token is never logged.
     */
    suspend fun historyDeleted(): ApiResult<JsonObject> = probe(ChatLog.DELETED_PATH)

    /**
     * `POST /api/conversations/restore` (2026-12-13): [json] is
     * [ChatLog.restoreBody], exactly `{"id"}`. It brings one deleted chat back
     * while its undo window is open. No card: it only undoes a delete.
     */
    suspend fun historyRestore(json: String): ApiResult<Pair<Int, JsonObject?>> =
        historyWrite(ChatLog.RESTORE_PATH, json)

    /** One JSON POST to a History route, the answer whole (status and body), like [forkPost]. */
    private suspend fun historyWrite(
        path: String,
        json: String,
        client: okhttp3.OkHttpClient = shortCall,
    ): ApiResult<Pair<Int, JsonObject?>> =
        withContext(Dispatchers.IO) {
            val target = url(path) ?: return@withContext ApiResult.Failed(noAddress())
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                client.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }.getOrNull()
                    when {
                        resp.code == 401 || resp.code == 403 -> ApiResult.Failed(ApiError.BadToken)
                        resp.code == 404 && obj?.containsKey("ok") != true -> ApiResult.Failed(ApiError.NotFound)
                        obj != null -> ApiResult.Ok(resp.code to obj)
                        resp.isSuccessful -> ApiResult.Ok(resp.code to null)
                        resp.code == 503 -> ApiResult.Failed(ApiError.NotAvailable)
                        else -> ApiResult.Failed(ApiError.Server(resp.code, ""))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * `GET /api/memory/fact-chat?id=` (the chat audit, 2026-09-28): which chat
     * a fact came from - its title and when - so "Also delete the chat it
     * came from" names it first. A read; it deletes nothing.
     */
    suspend fun factChat(path: String): ApiResult<JsonObject> = probe(path)

    /** `GET /api/history/conversation`: one conversation, read-only. 404 when it is gone. */
    suspend fun historyConversation(id: String): ApiResult<JsonObject> = probe(ChatLog.conversationPath(id))

    /**
     * `GET /api/history/search` (section 71): the kept conversations whose
     * words hold every search word, with a snippet each. The PC opens each
     * kept turn in memory for this one search and keeps nothing; neither
     * does this. [path] is [ChatLog.searchPath]'s.
     */
    suspend fun historySearch(path: String): ApiResult<JsonObject> = probe(path)

    /**
     * `GET /api/memory/conversation-facts` (section 79, 2026-09-28): the facts
     * still in use ONE conversation taught, for History's Delete to offer
     * forgetting them. A read; nothing is forgotten here. [path] is
     * [ChatLog.factsPath]'s.
     */
    suspend fun conversationFacts(path: String): ApiResult<JsonObject> = probe(path)

    /**
     * `POST /api/conversations/clear`: ONE conversation - its exact id in the
     * body, never a list and never "all". The carded route
     * (docs/JARVIS-API.md 184.6): phase one raises ONE `conversation_clear`
     * approval card and answers 202 `{"waiting": true}`, which is NOT a delete
     * and must not be read as one ([ChatLog.deleteReply]).
     *
     * The answer comes back whole (status and body) because the status is the
     * half that says `waiting`, and because the two 404s are different
     * answers: a 404 with no `ok` in the body is a PC without this route (an
     * older backend, [ApiError.NotFound] - NOT "already gone"), while a 404
     * that explains itself in `ok: false` is the route saying the conversation
     * is already gone.
     */
    suspend fun deleteHistory(id: String, forget: List<Long> = emptyList()): ApiResult<Pair<Int, JsonObject?>> =
        historyWrite(ChatLog.CLEAR_PATH, ChatLog.deleteBody(id, forget))

    /** The switch. ON answers 202 waiting while its approval card is up; OFF is immediate. */
    suspend fun setHistory(on: Boolean): ApiResult<DesktopWrite.Outcome> =
        postWrite(ChatLog.SETTINGS_PATH, ChatLog.enabledBody(on))

    /** How long conversations are kept. The whole answer comes back: it says how many went. */
    suspend fun setHistoryKeepDays(body: String): ApiResult<JsonObject> =
        postForJob(ChatLog.SETTINGS_PATH, body)

    /** The undo window for deleting a chat (`{"undo_minutes"}`, 2026-12-13). No card. */
    suspend fun setHistoryUndoMinutes(body: String): ApiResult<JsonObject> =
        postForJob(ChatLog.SETTINGS_PATH, body)

    // ------------------------------------------------------------ power ----

    /**
     * Active, Quiet or Standby - the desktop's `POST /api/power`
     * (`backend/power-mode.patch`). The desktop decides through its approval
     * gate as `power_manage`; the answer carries its own sentence in
     * `message`, and `waiting: true` while a card is up. The mode shown on
     * screen still comes from `/api/status` and the `power` event, never
     * from this call.
     */
    suspend fun setPower(mode: String): ApiResult<JsonObject> =
        postForJob("/api/power", "{\"mode\":${quote(mode)}}")

    // ------------------------------------------------------ second card ----

    /**
     * `GET /api/second-card` - what the PC found and each switch's state
     * ([SecondCard.parse]). A 404 is an older backend and a 503 a module that
     * did not load; [SecondCard.readOf] turns both into sentences.
     */
    suspend fun secondCard(): ApiResult<JsonObject> = probe(SecondCard.PATH)

    /**
     * One second-card switch on or off. ON raises one approval card on the PC
     * and changes nothing until it is approved; OFF is immediate. So a success
     * never means "it is on" - re-read [secondCard] for that. See
     * [SecondCard.classifyPost] for which answers come back as sentences.
     */
    suspend fun setSecondCard(feature: String, enabled: Boolean): ApiResult<JsonObject> =
        withContext(Dispatchers.IO) {
            val target = url(SecondCard.PATH) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = SecondCard.postBody(feature, enabled)
                .toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    SecondCard.classifyPost(resp.code, obj)
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * "Everyday chat runs on" (2026-10-05): pin everyday chat to one graphics
     * card, or go back to leaving it to Ollama. Pinning one card raises ONE
     * approval card (`chat_card_pin`) and changes nothing until it is
     * approved; [SecondCard.CHAT_LEAVE] is immediate, because it only takes
     * the pin away. See [SecondCard.classifyPost] for which answers come back
     * as sentences.
     */
    suspend fun setChatCard(action: String, card: String?): ApiResult<JsonObject> =
        withContext(Dispatchers.IO) {
            val target = url(SecondCard.PATH) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = SecondCard.postChatCardBody(action, card)
                .toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    SecondCard.classifyPost(resp.code, obj)
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * Moving one of the second card's own switches onto a third, capable
     * graphics card, or moving it back off (2026-09-28). Assigning a
     * feature id raises one approval card and changes nothing until it is
     * approved; `assign = null` unassigns at once. See
     * [SecondCard.classifyPost] for which answers come back as sentences.
     */
    suspend fun setThirdCard(assign: String?): ApiResult<JsonObject> =
        withContext(Dispatchers.IO) {
            val target = url(SecondCard.PATH) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = SecondCard.postThirdBody(assign)
                .toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    SecondCard.classifyPost(resp.code, obj)
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * "When to suggest the bigger model" - one signal on or off. NO approval
     * card either way (see [SecondCard.Suggest]'s own doc): re-read
     * [secondCard] to show the new state, the same as [setSecondCard].
     */
    suspend fun setSecondCardSuggest(signal: String, enabled: Boolean): ApiResult<JsonObject> =
        withContext(Dispatchers.IO) {
            val target = url(SecondCard.SUGGEST_PATH) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = SecondCard.postSuggestBody(signal, enabled)
                .toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    SecondCard.classifyPost(resp.code, obj)
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    // --------------------------------------------------------- hardware ----

    /**
     * `GET /api/search` - web search's six providers with the PC's own "why
     * use this one" lines, which is chosen, and its settings ([WebSearch.parse]).
     * A read. A 404 is an older backend ([WebSearch.missing]).
     */
    suspend fun webSearch(): ApiResult<JsonObject> = probe(WebSearch.PATH)

    /**
     * `GET /api/prompt/coach` - the prompt coach's switch, in the PC's own
     * words ([PromptCoach.parse]): whether it is on, its label and its detail
     * paragraph, and the two sentences the "Coach this" bar will use ("Send
     * mine", "Send the suggestion"), which this screen does not show yet. A
     * read. A 404 is an older backend ([PromptCoach.missing]).
     */
    suspend fun promptCoach(): ApiResult<JsonObject> = probe(PromptCoach.PATH)

    /**
     * `GET /api/search-everywhere` - which of the four places one "search
     * everywhere for ..." looks in ([SearchEverywhere.parse]). A read. A 404 is
     * an older backend ([SearchEverywhere.missing]).
     */
    suspend fun searchEverywhere(): ApiResult<JsonObject> = probe(SearchEverywhere.PATH)

    /**
     * `POST /api/find`: "Search my stuff". A read whose words travel in a body.
     * A deeper search opens files on the PC, so it gets the longer client.
     */
    suspend fun findMyStuff(json: String): ApiResult<JsonObject> = withContext(Dispatchers.IO) {
        val target = url(UnifiedSearch.PATH) ?: return@withContext ApiResult.Failed(noAddress())
        val body = json.toRequestBody("application/json".toMediaType())
        val req = Request.Builder().url(target).post(body).authed().build()
        runCatching {
            client.newCall(req).execute().use { resp ->
                val obj = runCatching {
                    JarvisJson.parseToJsonElement(resp.body?.string().orEmpty()) as? JsonObject
                }.getOrNull()
                when {
                    resp.isSuccessful && obj != null -> ApiResult.Ok(obj)
                    else -> ApiResult.Failed(errorFor(resp))
                }
            }
        }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
    }

    /** `GET /api/find`: whether old chats are found by meaning. */
    suspend fun findSettings(): ApiResult<JsonObject> = probe(UnifiedSearch.PATH)

    /** `POST /api/find/settings`: that one switch. */
    suspend fun setChatsByMeaning(on: Boolean): ApiResult<JsonObject> =
        postExplained(UnifiedSearch.SETTINGS_PATH, UnifiedSearch.settingBody(on))

    /**
     * `POST /api/search-everywhere {"source", "on"}` - ONE place on or off
     * ([SearchEverywhere.changeBody]). At once both ways, no card on the PC.
     * Held on a stale link by the runtime.
     */
    suspend fun setSearchEverywhere(source: String, on: Boolean): ApiResult<DesktopWrite.Outcome> =
        postWrite(SearchEverywhere.PATH, SearchEverywhere.changeBody(source, on))

    /**
     * `GET /api/reading` - what Atlas reads in the background on the PC, and
     * when ([ReadingNew.parse]). A read. A 404 is an older backend
     * ([ReadingNew.missing]).
     */
    suspend fun reading(): ApiResult<JsonObject> = probe(ReadingNew.PATH)

    /**
     * `POST /api/reading` - ONE change, built by [ReadingNew]. No card on the
     * PC. Held on a stale link by the runtime.
     */
    suspend fun changeReading(body: String): ApiResult<DesktopWrite.Outcome> =
        postWrite(ReadingNew.PATH, body)

    /** `GET /api/chat-notes` or `/api/email-notes` - a source's notes ([ReadingNew.parseNotes]). A read. */
    suspend fun sourceNotes(path: String): ApiResult<JsonObject> = probe(path)

    /** `POST` to the same path - ONE change to one note. Held on a stale link by the runtime. */
    suspend fun changeSourceNote(path: String, body: String): ApiResult<DesktopWrite.Outcome> =
        postWrite(path, body)

    /**
     * `GET /api/routines` - the saved routines and the "Run routines by name"
     * switch ([Routines.parse]). A read. A 404 is an older backend
     * ([Routines.missing]).
     */
    suspend fun routines(): ApiResult<JsonObject> = probe(Routines.PATH)

    /**
     * `POST /api/routines` - the switch ([Routines.enabledBody]) or ONE delete
     * ([Routines.deleteBody]). At once, no card on the PC. Held on a stale
     * link by the runtime.
     */
    suspend fun setRoutines(body: String): ApiResult<DesktopWrite.Outcome> =
        postWrite(Routines.PATH, body)

    /**
     * `GET /api/chat-fullness` - the "Show how full the chat is" switch
     * ([ChatFullness.switchOn]). A read. A 404 is an older backend
     * ([ChatFullness.missing]).
     */
    suspend fun chatFullness(): ApiResult<JsonObject> = probe(ChatFullness.PATH)

    /** `GET /api/voice-stats` - "How Atlas is doing", totals only ([VoiceStats]). */
    suspend fun voiceStats(): ApiResult<JsonObject> = probe(VoiceStats.PATH)

    /** `POST /api/voice-stats/delete` - the whole timing history. Held on a stale link by the runtime. */
    suspend fun deleteVoiceStats(): ApiResult<DesktopWrite.Outcome> = postWrite(VoiceStats.DELETE_PATH, "{}")

    /** `POST /api/voice-stats/recording` - off at once; on raises a card on the PC. */
    suspend fun setVoiceRecording(enabled: Boolean): ApiResult<DesktopWrite.Outcome> =
        postWrite(VoiceStats.RECORDING_PATH, VoiceStats.recordingBody(enabled))

    /**
     * `POST /api/voice-stats/phone` - the milliseconds of the Live answer this
     * phone just played ([VoiceStats.phoneBody]). The PC keeps them only for a
     * turn it allowed into its history; an older PC answers 404, ignored.
     */
    suspend fun voiceTiming(body: String): ApiResult<DesktopWrite.Outcome> = postWrite(VoiceStats.PHONE_PATH, body)

    /**
     * `POST /api/chat-fullness` - the switch ([ChatFullness.enabledBody]). At
     * once, no card on the PC. Held on a stale link by the runtime.
     */
    suspend fun setChatFullness(body: String): ApiResult<DesktopWrite.Outcome> =
        postWrite(ChatFullness.PATH, body)

    /**
     * `POST /api/prompt/coach/setting {"enabled": bool}` - the prompt coach
     * switch ([PromptCoach.enabledBody]). Either direction is at once and
     * raises no card on the PC: this reads only words the chat is about to
     * send to the same local model, acts on nothing and opens no way out of
     * the PC. Held on a stale link by the runtime.
     */
    suspend fun setPromptCoach(on: Boolean): ApiResult<DesktopWrite.Outcome> =
        postWrite(PromptCoach.SETTING_PATH, PromptCoach.enabledBody(on))

    /**
     * `POST /api/prompt/coach/setting {"key", "value"}` - ONE of the four
     * settings beside the switch ([PromptCoach.choiceBody], the owner's answers
     * of 2026-10-09). The same route and the same rules as the switch: at once,
     * no card either way, for the same reason - none of the four opens a way
     * out of the PC, takes an action, or changes what the coach may read.
     *
     * A key or a value the PC does not have is its own 409 sentence, which
     * [com.jarvis.client.net.PromptCoach.saidChoice] shows as it came.
     */
    suspend fun setPromptCoachChoice(key: String, value: String): ApiResult<DesktopWrite.Outcome> =
        postWrite(PromptCoach.SETTING_PATH, PromptCoach.choiceBody(key, value))

    /**
     * `POST /api/prompt/coach {"text", "history"}` - "Coach this"
     * ([PromptCoach.coachBody]): the words in the box and the last few turns,
     * answered with a critique. This SENDs nothing; the owner still presses
     * "Send mine" or "Send the suggestion" ([PromptCoach.SEND_MINE], [Read]).
     *
     * A read in the only sense that matters here - it acts on nothing and
     * raises no card - but its refusals are ANSWERS, not transport failures:
     * `jarvis_prompt_coach.handle_post` answers 409 with its own sentence
     * ("That is too short to coach...", "The prompt coach is switched off.")
     * and 503 for a PC without the module. So the status and body come back
     * whole ([PromptCoach.Reply]) for [PromptCoach.classify] to word, exactly
     * as [focusWrite] hands [Focus.said] its 409. 401/403 is the one case that
     * is not an answer: that is [ApiError.BadToken], and the runtime words it.
     */
    suspend fun coach(text: String, history: List<PromptCoach.Turn>): ApiResult<PromptCoach.Reply> =
        withContext(Dispatchers.IO) {
            val target = url(PromptCoach.PATH) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = PromptCoach.coachBody(text, history)
                .toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                coachCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    if (resp.code == 401 || resp.code == 403) {
                        ApiResult.Failed(ApiError.BadToken)
                    } else {
                        ApiResult.Ok(PromptCoach.Reply(resp.code, obj))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * `GET /api/reach` - "What Atlas can reach": every way Atlas can reach
     * something outside itself, written by the PC from its settings
     * ([Reach.parse]). A read. A 404 is an older backend ([Reach.missing]).
     */
    suspend fun reach(): ApiResult<JsonObject> = probe(Reach.PATH)

    /**
     * `GET /api/backup/status` - "Backups" on the phone ([Backup.Status]): the
     * folder's last segment, how many are kept, when the last one was made and
     * whether the newest file is complete. Read-only, any paired device, and it
     * carries no recovery code. A read; a 404 is an older backend
     * ([Backup.missing]).
     */
    suspend fun backupStatus(): ApiResult<JsonObject> = probe(Backup.STATUS_PATH)

    /**
     * `POST /api/backup/prepare {}` - ask the PC for a backup. WRITES NOTHING
     * on the PC; the answer carries this run's one-time recovery code, which
     * [BackupPlate] shows and the owner must keep before anything is written.
     * With one recovery code set up the PC makes the backup in this call and
     * sends no code ([Backup.Asked.Done]), hence [backupCall].
     * See [Backup.prepareBody].
     */
    suspend fun backupPrepare(): ApiResult<JsonObject> =
        postExplained(Backup.PREPARE_PATH, Backup.prepareBody(), backupCall)

    /**
     * `POST /api/backup/commit {"id","code"}` - say the code is kept. THIS is
     * the call that writes the file, on the PC. Since the owner's 2026-10-24
     * one-tap decision the phone that minted the run may make it; the PC binds
     * the finish to that device, or to itself, and refuses another paired
     * device holding the same code. The write still happens on the PC's disk
     * by the PC's backend. See [Backup.commitBody].
     */
    suspend fun backupCommit(id: String, code: String): ApiResult<JsonObject> =
        postExplained(Backup.COMMIT_PATH, Backup.commitBody(id, code))

    /**
     * `GET /api/backup` - the PC's own view, used by the phone only for the
     * one line it has always supported ("Last backup: ..."). The folder's
     * state is read from [backupStatus]. A read. A 404 is an older backend
     * ([Backup.missing]).
     */
    suspend fun backup(): ApiResult<JsonObject> = probe(Backup.PATH)

    /**
     * `GET /api/asks_first` - "What asks first": every action and whether it
     * asks, in the PC's words ([AsksFirst.parse]). A read. A 404 is an older
     * backend ([AsksFirst.missing]).
     */
    suspend fun asksFirst(): ApiResult<JsonObject> = probe(AsksFirst.PATH)

    /**
     * `POST /api/asks_first/tier {"action", "ask": true}` - make ONE action of
     * the short safe list ask first. At once, no card. The phone sends only
     * this direction: loosening is the PC's alone ([AsksFirst]).
     */
    suspend fun makeAskFirst(action: String): ApiResult<DesktopWrite.Outcome> {
        val body = AsksFirst.stricterBody(action)
            ?: return ApiResult.Failed(ApiError.Unreachable("That cannot be changed from the phone."))
        return postWrite(AsksFirst.TIER_PATH, body)
    }

    /**
     * `POST /api/asks_first/tier {"action", "choice"}` - "Allow, ask or block"
     * ([ActionRules], 2026-12-19). "block" and a plain "ask" are done at once;
     * "allow" and unblocking are 202 while ONE approval card waits, which this
     * phone approves with its own fingerprint or PIN.
     */
    suspend fun setActionRule(action: String, choice: String): ApiResult<DesktopWrite.Outcome> {
        val body = ActionRules.body(action, choice)
            ?: return ApiResult.Failed(ApiError.Unreachable("That cannot be changed from the phone."))
        return postWrite(AsksFirst.TIER_PATH, body)
    }

    /**
     * `POST /api/asks_first/lights {"enabled"}` - "Lights, plugs and fans
     * without a card". OFF is done at once; ON is 202 while ONE approval card
     * waits on the PC.
     */
    suspend fun setLightsWithoutCard(on: Boolean): ApiResult<DesktopWrite.Outcome> =
        postWrite(AsksFirst.LIGHTS_PATH, AsksFirst.lightsBody(on))

    /**
     * `POST /api/asks_first/tier {"action": "lockdown", "ask": true}` - turn
     * Lockdown ON (2026-09-28). At once, no card. The phone never sends the
     * other direction: turning it off is the PC's alone ([AsksFirst]).
     */
    suspend fun lockdownOn(): ApiResult<DesktopWrite.Outcome> =
        postWrite(AsksFirst.TIER_PATH, AsksFirst.lockdownBody())

    /**
     * `POST /api/asks_first/tier {"action": "offline", "ask": on}` - offline
     * mode on (at once) or off (one approval card).
     */
    suspend fun setOffline(on: Boolean): ApiResult<DesktopWrite.Outcome> =
        postWrite(AsksFirst.TIER_PATH, AsksFirst.offlineBody(on))

    /**
     * `POST /api/asks_first/tier {"action": "browser_read_named", "mode": "ask"}`
     * - "Reading a website you named" back to "Always ask" (2026-12-12). At
     * once, no card. The phone never sends a looser choice ([AsksFirst]).
     */
    suspend fun browserAlwaysAsk(): ApiResult<DesktopWrite.Outcome> =
        postWrite(AsksFirst.TIER_PATH, AsksFirst.browserAskBody())

    /**
     * `POST /api/asks_first/tier {"action": "browser_read_named", "mode"}` -
     * one of the two looser choices (2026-12-20): the PC raises ONE
     * always-checked card, approved here with the phone's own fingerprint or
     * PIN. Only a body [AsksFirst.browserModeBody] made is sent.
     */
    suspend fun browserMode(body: String): ApiResult<DesktopWrite.Outcome> =
        postWrite(AsksFirst.TIER_PATH, body)

    /**
     * `POST /api/asks_first/tier {"action": "app_notes", "mode" | "forget"}`
     * (2026-12-13). "offer", "off" and Forget are at once, no card; "auto"
     * raises ONE always-checked card (2026-12-20). Only a body
     * [AsksFirst.appNotesModeBody] or [AsksFirst.appNotesForgetBody] made is sent.
     */
    suspend fun appNotesWrite(body: String): ApiResult<DesktopWrite.Outcome> =
        postWrite(AsksFirst.TIER_PATH, body)

    /**
     * `POST /api/asks_first/tools {"tool": "github_mode", "enabled": false}` -
     * FULL GITHUB MODE OFF (2026-11-25), the same route the desktop's own tool
     * switches use. The phone sends ONLY this direction: turning the mode on is
     * ONE card plus Windows Hello on the PC, which refuses it from here
     * ([AsksFirst.githubModeOffBody]). OFF is instant and raises no card.
     */
    suspend fun turnOffGithubMode(): ApiResult<DesktopWrite.Outcome> =
        postWrite(AsksFirst.TOOLS_PATH, AsksFirst.githubModeOffBody())

    /**
     * One GitHub shortcut row (2026-12-26), on the same tool route. Only a body
     * [AsksFirst.githubPrefBody] made is sent: off, or the plain-words switch.
     */
    suspend fun githubPrefWrite(body: String): ApiResult<DesktopWrite.Outcome> =
        postWrite(AsksFirst.TOOLS_PATH, body)

    /**
     * File history (2026-12-12, [FileHistory]; docs/JARVIS-API.md section
     * 140): one READ of the guardian's snapshots or one diff, the status and
     * body kept raw so an older PC's `not_this_pc` refusal reads as "update the
     * PC" and not as a bad key. [query] comes from [FileHistory] only.
     */
    suspend fun fileHistoryRead(path: String, query: String): FileHistory.Reply =
        guardianCall(Request.Builder().get(), path + query, shortCall)

    /**
     * `POST /api/guardian/restore {"path","sha_before"}` - "Put this version
     * back". The PC raises the EXISTING `undo_action` card and answers only
     * once a person has said yes or no (or the card timed out), so this rides
     * [cardCall], which outlasts the card's own wait. Sending it approves
     * nothing.
     */
    suspend fun fileHistoryRestore(json: String): FileHistory.Reply =
        guardianCall(
            Request.Builder().post(json.toRequestBody("application/json".toMediaType())),
            FileHistory.RESTORE_PATH,
            cardCall,
        )

    private suspend fun guardianCall(
        builder: Request.Builder,
        pathAndQuery: String,
        call: OkHttpClient,
    ): FileHistory.Reply = withContext(Dispatchers.IO) {
        val target = url(pathAndQuery) ?: return@withContext FileHistory.Reply(0, null)
        val req = builder.url(target).authed().build()
        runCatching {
            call.newCall(req).execute().use { resp ->
                val text = resp.body?.string().orEmpty()
                val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }.getOrNull()
                FileHistory.Reply(resp.code, obj)
            }
        }.getOrElse { FileHistory.Reply(0, null) }
    }

    /** `GET /api/media` - what is playing on the PC, in its own sentence ([PcMedia]). */
    suspend fun pcMedia(): ApiResult<JsonObject> = probeKeeping503(PcMedia.PATH)

    /**
     * `GET /api/media-index` - "Searchable recordings and videos": the switch,
     * the counts and the PC's disclosure (docs/JARVIS-API.md section 149).
     * Read-only; the PC refuses this phone's POST, so there is no write here.
     */
    suspend fun mediaIndex(): ApiResult<JsonObject> = probe(MediaIndex.PATH)

    /**
     * `POST /api/media/control {"action"}` - ONE of play, pause, next,
     * previous ([PcMedia]). No card. The PC answers its own sentence on a
     * 200 and on a 503 ("Nothing seems to be playing right now."), so both
     * come back as [ApiResult.Ok] with that body; anything else fails.
     */
    suspend fun pcMediaControl(action: String): ApiResult<JsonObject> =
        withContext(Dispatchers.IO) {
            val json = PcMedia.body(action)
                ?: return@withContext ApiResult.Failed(ApiError.Unreachable("That is not a media button."))
            val target = url(PcMedia.CONTROL_PATH) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    when {
                        (resp.isSuccessful || resp.code == 503) && PcMedia.said(obj) != null ->
                            ApiResult.Ok(obj!!)
                        resp.code == 401 || resp.code == 403 -> ApiResult.Failed(ApiError.BadToken)
                        resp.code == 404 -> ApiResult.Failed(ApiError.NotFound)
                        else -> ApiResult.Failed(ApiError.Server(resp.code, text.take(200)))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * `GET /api/email/sending` - whether sending email is set up, from which
     * address and through which server, in the PC's own words
     * ([EmailSending.parse]). A read; never the password. A 404 or 503 is a
     * PC without it ([EmailSending.missing]).
     */
    suspend fun emailSending(): ApiResult<JsonObject> = probe(EmailSending.PATH)

    /**
     * `GET /api/folders` - "Folders Atlas may look in": the list, in the PC's
     * own words ([Folders.parse]). A read. A 404 is a PC without it
     * ([Folders.missing]).
     */
    suspend fun folders(): ApiResult<JsonObject> = probe(Folders.PATH)

    /**
     * `POST /api/folders/remove {"path"}` - take ONE folder off the list. At
     * once, no card. The phone never adds one: that is the PC's alone.
     */
    suspend fun removeFolder(path: String): ApiResult<DesktopWrite.Outcome> =
        postWrite(Folders.REMOVE_PATH, Folders.removeBody(path))

    // ---------------------------------------------- phone upload (2026-11-05) ---
    // The owner's ask: send a document, or a Notion export .zip, from the phone
    // into a folder Atlas already looks in, exactly as a desktop upload is
    // processed. The three routes are the PC's ([Upload]'s own doc says what
    // each does); the phone only carries the bytes.

    /**
     * `POST /api/upload/begin`: the name, size, type, sha256, purpose and the
     * chosen listed folder. For a document this is where the PC raises its ONE
     * approval card, before a byte is written.
     */
    suspend fun uploadBegin(json: String): ApiResult<Pair<Int, JsonObject?>> =
        uploadCall(Upload.BEGIN_PATH, json)

    /**
     * `POST /api/upload/chunk`: ONE 1 MiB slice. A 409 carrying `waiting` is
     * the card, not a failure - [Upload.send] pauses and posts the same slice
     * again.
     */
    suspend fun uploadChunk(json: String): ApiResult<Pair<Int, JsonObject?>> =
        uploadCall(Upload.CHUNK_PATH, json)

    /** `POST /api/upload/finish`: the id alone. Only here does a document become a file. */
    suspend fun uploadFinish(json: String): ApiResult<Pair<Int, JsonObject?>> =
        uploadCall(Upload.FINISH_PATH, json)

    /**
     * `GET /api/notion/vaults` - the Obsidian vaults the PC already has and
     * has checked ([NotionImport.parseVaults]). A read; a 404 is a PC without
     * the phone routes.
     */
    suspend fun notionVaults(): ApiResult<JsonObject> = probe(NotionImport.VAULTS_PATH)

    /**
     * `POST /api/notion/phone-import`: `{upload, vault}` is the dry run;
     * `{upload, vault, digest}` is the import, which waits on the PC's ONE
     * `import_notion_export` card - so this call gets [applyCall]'s window, the
     * same one every other card-deciding call uses (the PC's approval timeout
     * is 900 s).
     */
    suspend fun notionPhoneImport(json: String): ApiResult<Pair<Int, JsonObject?>> =
        uploadCall(NotionImport.IMPORT_PATH, json, applyCall)

    /**
     * One POST whose STATUS matters as much as its body: the upload routes
     * answer 202 (a card is up), 409 (still waiting), 403 `denied`, 410
     * (expired) and 413 (too big), and every one of those carries a sentence
     * the screen shows. `(status, body)` comes back whole, the same shape
     * [picturesCall] returns.
     *
     * A 403 with NO answer in its body is the pairing/origin refusal and stays
     * [ApiError.BadToken]; a 403 that says `denied` or `ok: false` is the
     * owner's no, which is an ANSWER and is read by [Upload].
     */
    private suspend fun uploadCall(
        path: String,
        json: String,
        call: OkHttpClient = uploadHttp,
    ): ApiResult<Pair<Int, JsonObject?>> = withContext(Dispatchers.IO) {
        val target = url(path) ?: return@withContext ApiResult.Failed(noAddress())
        val body = json.toRequestBody("application/json".toMediaType())
        val req = Request.Builder().url(target).post(body).authed().build()
        runCatching {
            call.newCall(req).execute().use { resp ->
                val text = resp.body?.string().orEmpty()
                val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                    .getOrNull()
                if (resp.code == 401 || (resp.code == 403 && !answers(obj))) {
                    ApiResult.Failed(ApiError.BadToken)
                } else {
                    ApiResult.Ok(resp.code to obj)
                }
            }
        }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
    }

    /** Does this body carry the PC's own answer, rather than a bare refusal? */
    private fun answers(body: JsonObject?): Boolean =
        body != null && (body.containsKey("ok") || body.containsKey("denied") ||
            body.containsKey("said") || body.containsKey("reason") || body.containsKey("error"))

    /**
     * `GET /api/focus`: the focus session - its countdown, booleans and counts
     * and the last report card ([Focus.parse]). Never what was in front on
     * the PC: the PC does not send it. A read.
     */
    suspend fun focus(): ApiResult<JsonObject> = probe(Focus.PATH)

    /**
     * `POST /api/focus/start` or `/api/focus/act`, with a body made by
     * [Focus.startBody] or [Focus.actBody]. Any other path is refused here,
     * before anything is sent. The status and body come back whole
     * ([Focus.Reply]): a 409 carries the PC's own sentence.
     */
    suspend fun focusWrite(path: String, json: String): ApiResult<Focus.Reply> =
        withContext(Dispatchers.IO) {
            if (path != Focus.START_PATH && path != Focus.ACT_PATH) {
                return@withContext ApiResult.Failed(ApiError.Malformed("not a focus route"))
            }
            val target = url(path) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    if (resp.code == 401 || resp.code == 403) {
                        ApiResult.Failed(ApiError.BadToken)
                    } else {
                        ApiResult.Ok(Focus.Reply(resp.code, obj))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * `GET /api/voice/live`: the Atlas Live session - fixed words and
     * numbers only, never anything said ([com.jarvis.client.voice.LiveRules]).
     * A read: never held.
     */
    suspend fun liveStatus(): ApiResult<JsonObject> = probe(LIVE_PATH)

    /**
     * `POST /api/voice/live` with a body made by
     * [com.jarvis.client.voice.LiveRules] (`startBody`, `stopBody`...). The
     * code and body come back whole: a 409 carries the PC's own sentence
     * ("Atlas Live needs your voice trained first...").
     */
    suspend fun liveWrite(json: String): ApiResult<Pair<Int, JsonObject?>> =
        withContext(Dispatchers.IO) {
            val target = url(LIVE_PATH) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    when (resp.code) {
                        401, 403 -> ApiResult.Failed(ApiError.BadToken)
                        404 -> ApiResult.Failed(ApiError.NotFound)
                        else -> ApiResult.Ok(resp.code to obj)
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * `GET /api/chatbot/status`, for the conversation [id] names or, with
     * none, the latest one still going ([Chatbot.parse]) - and likewise the
     * comparison [compare] names ("Ask several and compare"). A read.
     */
    suspend fun chatbotStatus(id: String?, compare: String? = null): ApiResult<JsonObject> =
        probe(
            when {
                compare != null && Chatbot.validCompareId(compare) ->
                    "${Chatbot.STATUS_PATH}?compare=$compare"
                id != null && Chatbot.validId(id) -> "${Chatbot.STATUS_PATH}?id=$id"
                else -> Chatbot.STATUS_PATH
            },
        )

    /**
     * `GET /api/chatbot/money` - every API service's monthly money limit, what
     * is spent, what is left, and its model's price with where that number came
     * from and when it was set, in the PC's own words
     * (`backend/jarvis_chatbot_limits.py`'s `view()`, JARVIS-API section 122;
     * [Money] reads the answer). A read: never held on a stale link, and
     * nothing on this route changes a limit - the phone sends no body here.
     *
     * Through [probeKeeping503], because this route's 503 is a refusal with its
     * own words, not "that subsystem is off":
     *
     * ```
     * 503  {"ok": false, "available": false, "error": "money_unreadable",
     *       "message": <the PC's own words>}
     * ```
     *
     * The PC's money file is there but unreadable, so it refuses rather than
     * reading as "nothing spent" ([AutoLearn.pcError]'s reasoning, a different
     * body field: this one carries `message`). [Money.readFailure] turns it into
     * the sentence the plate draws, so a blank never stands in for a refusal.
     */
    suspend fun chatbotMoney(): ApiResult<JsonObject> = probeKeeping503(Money.PATH)

    /**
     * `POST /api/chatbot/start`, `/stop`, `/limits`, `/compare/start` or
     * `/compare/stop`, with a body made by [Chatbot.startBody],
     * [Chatbot.stopBody], [Chatbot.limitsBody], [Chatbot.compareBody] or
     * [Chatbot.compareStopBody]. Any
     * other path is refused here, before anything is sent. The status and
     * body come back whole ([Chatbot.Reply]): a 400 or 409 carries the PC's
     * own sentence (why a goal cannot be sent, another conversation going).
     */
    suspend fun chatbotWrite(path: String, json: String): ApiResult<Chatbot.Reply> =
        withContext(Dispatchers.IO) {
            if (path !in Chatbot.WRITE_PATHS) {
                return@withContext ApiResult.Failed(ApiError.Malformed("not a chatbot route"))
            }
            val target = url(path) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    if (resp.code == 401 || resp.code == 403) {
                        ApiResult.Failed(ApiError.BadToken)
                    } else {
                        ApiResult.Ok(Chatbot.Reply(resp.code, obj))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * `GET /api/chatbot/status?support=`, for the support chat [id] names or,
     * with none, the latest one still going ([Support.parse]). A read.
     */
    suspend fun supportStatus(id: String?): ApiResult<JsonObject> =
        probe(if (id != null && Support.validId(id)) "${Support.STATUS_PATH}?support=$id" else Support.STATUS_PATH)

    /**
     * `POST /api/chatbot/support/start`, `/stop`, `/takeover` or `/answer`,
     * with a body made by [Support.startBody], [Support.idBody] or
     * [Support.answerBody]. Any other path is refused here, before anything
     * is sent. The status and body come back whole ([Chatbot.Reply]): a 400
     * or 409 carries the PC's own sentence.
     */
    suspend fun supportWrite(path: String, json: String): ApiResult<Chatbot.Reply> {
        if (path !in Support.WRITE_PATHS) {
            return ApiResult.Failed(ApiError.Malformed("not a support chat route"))
        }
        return rawPost(path, json)
    }

    /**
     * "Solve it here" (JARVIS-API §87.8): `POST /api/chatbot/handoff/start`,
     * `/input` or `/end`, with a body made by [Handoff.startBody],
     * [Handoff.tapBody] and the rest, or [Handoff.endBody]. Any other path is
     * refused here, before anything is sent. The status and body come back
     * whole: a 410 says the hand-off ended, and why.
     */
    suspend fun handoffWrite(path: String, json: String): ApiResult<Chatbot.Reply> {
        if (path !in Handoff.WRITE_PATHS) {
            return ApiResult.Failed(ApiError.Malformed("not a hand-off route"))
        }
        return rawPost(path, json)
    }

    /**
     * `GET /api/chatbot/handoff/preview` - ONE picture of a waiting captcha,
     * for the "a website needs you" alert. Never written anywhere.
     */
    suspend fun handoffPreview(o: Handoff.Offer): ApiResult<Chatbot.Reply> =
        withContext(Dispatchers.IO) {
            val query = Handoff.previewQuery(o)
                ?: return@withContext ApiResult.Failed(ApiError.Malformed("not a hand-off"))
            val target = url("${Handoff.PREVIEW_PATH}?$query")
                ?: return@withContext ApiResult.Failed(noAddress())
            val req = Request.Builder().url(target).get().authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    when (resp.code) {
                        401, 403 -> ApiResult.Failed(ApiError.BadToken)
                        404 -> ApiResult.Failed(ApiError.NotFound)
                        else -> ApiResult.Ok(Chatbot.Reply(resp.code, obj))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * `GET /api/chatbot/handoff/frame?h=` - ONE picture of the paused browser
     * window, as the PC's JSON (a base64 JPEG). Held in memory by the screen
     * that asked, never written anywhere. The status and body come back whole
     * (a 429 "too soon", a 410 "ended").
     */
    suspend fun handoffFrame(h: String): ApiResult<Chatbot.Reply> =
        withContext(Dispatchers.IO) {
            if (!Handoff.validHid(h)) {
                return@withContext ApiResult.Failed(ApiError.Malformed("not a hand-off"))
            }
            val target = url("${Handoff.FRAME_PATH}?h=$h") ?: return@withContext ApiResult.Failed(noAddress())
            val req = Request.Builder().url(target).get().authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    when (resp.code) {
                        401, 403 -> ApiResult.Failed(ApiError.BadToken)
                        404 -> ApiResult.Failed(ApiError.NotFound)
                        else -> ApiResult.Ok(Chatbot.Reply(resp.code, obj))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    // ------------------------------ the hand-off's own setting --------------
    // How long "Solve it here" stays on offer (the owner's decision of
    // 2026-10-08; docs/JARVIS-API.md section 87.8; backend/jarvis_handoff_mode.py;
    // see [Handoff]). Decided on the PC like every other approval-card switch
    // here: "Stop early" is the default, "Keep offering it" is ONE card on the
    // PC with Windows Hello.

    /**
     * `GET /api/chatbot/handoff_mode`: `{"mode", "modes", "default", "words",
     * "patient", "waiting", "last", "idle_s", "ceiling_s", ...}`. A read.
     */
    suspend fun handoffModeSettings(): ApiResult<JsonObject> = probe(HandoffMode.PATH)

    /** `GET /api/tutor-settings` (the Teaching choices). A read. */
    suspend fun tutorSettings(): ApiResult<JsonObject> = probe(TutorSettings.PATH)

    /** ONE Teaching choice: a body [TutorSettings.body] made, never anything else. */
    suspend fun setTutorSettings(body: String): ApiResult<DesktopWrite.Outcome> =
        postWrite(TutorSettings.PATH, body)

    /** `GET /api/answer-buttons` (the answer button choices). A read. */
    suspend fun answerButtonsSettings(): ApiResult<JsonObject> = probe(AnswerButtonsSettings.PATH)

    /** `GET /api/needs-input`: the chats Atlas is waiting on ([NeedsInput]). A read. */
    suspend fun needsInput(): ApiResult<JsonObject> = probe(NeedsInput.PATH)

    /** `GET /api/outside-log?days=7`: what left the PC ([OutsideLog]). A read. */
    suspend fun outsideLog(): ApiResult<JsonObject> = probe(OutsideLog.PATH + "?days=7")

    /** ONE answer button choice: a body [AnswerButtonsSettings.body] made, never anything else. */
    suspend fun setAnswerButtonsSettings(body: String): ApiResult<DesktopWrite.Outcome> =
        postWrite(AnswerButtonsSettings.PATH, body)

    /** `GET /api/coaching` (the push dial and the pause). A read. */
    suspend fun coaching(): ApiResult<JsonObject> = probe(Coaching.PATH)

    /** ONE coaching change: a body [Coaching] made, never anything else. */
    suspend fun setCoaching(body: String): ApiResult<DesktopWrite.Outcome> =
        postWrite(Coaching.PATH, body)

    /**
     * The choice. "Keep offering it" answers 202 waiting while its approval
     * card is up; "Stop early" is immediate, and withdraws a card still
     * waiting. Nothing but a body [HandoffMode.body] made is sent.
     */
    suspend fun setHandoffMode(body: String): ApiResult<DesktopWrite.Outcome> =
        postWrite(HandoffMode.PATH, body)

    /**
     * What a captcha does about the browser window it is blocking
     * ([HandoffFront]; the owner's decision of 2026-10-09: "1 by default with
     * the option for 2 in the settings of Atlas"). Decided on the PC like every
     * other approval-card switch here: "Leave it where it is" is the default,
     * "Bring it to the front" is ONE card on the PC with Windows Hello.
     */

    /**
     * `GET /api/chatbot/handoff_front`: `{"mode", "modes", "default", "words",
     * "brings_to_front", "waiting", "last", ...}`. A read.
     */
    suspend fun handoffFrontSettings(): ApiResult<JsonObject> = probe(HandoffFront.PATH)

    /**
     * The choice. "Bring it to the front" answers 202 waiting while its approval
     * card is up; "Leave it where it is" is immediate, and withdraws a card
     * still waiting. Nothing but a body [HandoffFront.body] made is sent.
     */
    suspend fun setHandoffFront(body: String): ApiResult<DesktopWrite.Outcome> =
        postWrite(HandoffFront.PATH, body)

    /**
     * `GET /api/form-review/picture?id=` - the screenshot of a web form Atlas
     * filled in, for the card that asks to submit it (FormReview). A read: not
     * held on a stale link. The token and the base64 are never logged. A 404
     * (the card is decided or gone) comes back as [ApiError.NotFound].
     */
    suspend fun formPicture(id: String): ApiResult<Chatbot.Reply> =
        withContext(Dispatchers.IO) {
            val path = FormReview.pathFor(id)
                ?: return@withContext ApiResult.Failed(ApiError.Malformed("not a form picture"))
            val target = url(path) ?: return@withContext ApiResult.Failed(noAddress())
            val req = Request.Builder().url(target).get().authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    when (resp.code) {
                        401, 403 -> ApiResult.Failed(ApiError.BadToken)
                        404 -> ApiResult.Failed(ApiError.NotFound)
                        else -> ApiResult.Ok(Chatbot.Reply(resp.code, obj))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /** One POST whose status and body come back whole - for [supportWrite]. */
    private suspend fun rawPost(path: String, json: String): ApiResult<Chatbot.Reply> =
        withContext(Dispatchers.IO) {
            val target = url(path) ?: return@withContext ApiResult.Failed(noAddress())
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    if (resp.code == 401 || resp.code == 403) {
                        ApiResult.Failed(ApiError.BadToken)
                    } else {
                        ApiResult.Ok(Chatbot.Reply(resp.code, obj))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /** A test search waits for the provider (up to 15 seconds on the PC). */
    private val webSearchTestCall: OkHttpClient by lazy {
        client.newBuilder()
            .readTimeout(40, TimeUnit.SECONDS)
            .callTimeout(45, TimeUnit.SECONDS)
            .build()
    }

    /**
     * One of web search's two POSTs: ONE setting ([WebSearch.SETTINGS_PATH],
     * a body made by [WebSearch.providerBody], [WebSearch.addressBody],
     * [WebSearch.askBody] or [WebSearch.enabledBody]) or a test search ([WebSearch.TEST_PATH]). Anything
     * else is refused here, before anything is sent - there is no route for a
     * key, and this phone never sends one (CLAUDE.md rule 3).
     */
    suspend fun webSearchPost(path: String, json: String): ApiResult<JsonObject> =
        withContext(Dispatchers.IO) {
            if (path != WebSearch.SETTINGS_PATH && path != WebSearch.TEST_PATH) {
                return@withContext ApiResult.Failed(ApiError.Malformed("not a web search route"))
            }
            val target = url(path) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            val caller = if (path == WebSearch.TEST_PATH) webSearchTestCall else shortCall
            runCatching {
                caller.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    WebSearch.classifyPost(resp.code, obj)
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * `GET /api/manner` - "How Atlas talks": warm and brief, or plain, with
     * the PC's own words for both ([Manner.parse]). A read.
     */
    suspend fun manner(): ApiResult<JsonObject> = probe(Manner.PATH)

    // ------------------------------------------------- anti-slop filter ----
    // "Anti-Slop filter" (2026-10-28, jarvis_antislop.py; JARVIS-API section
    // 159). The master switch and the During/After mode, under "How Atlas
    // talks". No approval card either way: it changes only the wording of an
    // answer. `probe` reads; the POST carries ONE change and the PC sends its
    // whole state back, so the screen paints the PC's answer rather than its
    // own optimism. The bodies come from [Antislop], which AntislopTest pins.

    /** `GET /api/antislop` - the switch and the mode, in the PC's own shape. */
    suspend fun antislop(): ApiResult<JsonObject> = probe(Antislop.PATH)

    /**
     * `POST /api/antislop` with ONE change ([Antislop.enabledBody] or
     * [Antislop.modeBody]). Nothing but a body one of those made is sent.
     */
    suspend fun antislopPost(json: String): ApiResult<JsonObject> =
        withContext(Dispatchers.IO) {
            val target = url(Antislop.PATH) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    WebSearch.classifyPost(resp.code, obj)
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    // "Smart memory" (2026-12-13, jarvis_smart_memory.py): five yes/no
    // switches under Settings -> Learning. No card either way. `probe` reads;
    // the POST carries ONE switch ([SmartMemory.body]) and the PC sends its
    // whole state back with its own sentence.

    // Atlas Live's cloud and speak-up options (2026-12-19, jarvis_live_cloud.py):
    // four settings under Settings -> Live. `probe` reads; the POST carries ONE
    // change ([LiveCloud.body]) and rides [cardCall], because a change toward
    // more cloud waits on the PC's approval card.

    /** `GET /api/live/cloud` - the four settings, in the PC's own words. */
    suspend fun liveCloud(): ApiResult<JsonObject> = probe(LiveCloud.PATH)

    /** `POST /api/live/cloud` with ONE change made by [LiveCloud.body]. */
    suspend fun liveCloudPost(json: String): ApiResult<JsonObject> =
        withContext(Dispatchers.IO) {
            val target = url(LiveCloud.PATH) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                cardCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    WebSearch.classifyPost(resp.code, obj)
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /** `GET /api/memory/smart` - the five switches, in the PC's own words. */
    suspend fun smartMemory(): ApiResult<JsonObject> = probe(SmartMemory.PATH)

    /** `GET /api/self_review` - the suggestions and the ways to start it. */
    suspend fun selfReview(): ApiResult<JsonObject> = probe(SelfReview.PATH)

    /** `POST /api/self_review` with ONE action made by a [SelfReview] body. */
    suspend fun selfReviewPost(json: String): ApiResult<JsonObject> =
        withContext(Dispatchers.IO) {
            val target = url(SelfReview.PATH) ?: return@withContext ApiResult.Failed(noAddress())
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    WebSearch.classifyPost(resp.code, obj)
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /** `POST /api/memory/smart` with ONE change made by [SmartMemory.body]. */
    suspend fun smartMemoryPost(json: String): ApiResult<JsonObject> =
        withContext(Dispatchers.IO) {
            val target = url(SmartMemory.PATH) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    WebSearch.classifyPost(resp.code, obj)
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * `POST /api/manner` with ONE change ([Manner.body]): at once, no card
     * either way - it changes only how answers are worded. Nothing but a
     * body [Manner.body] made is sent.
     */
    suspend fun confidence(): ApiResult<JsonObject> = probe(Confidence.PATH)

    /** `POST /api/answer-style {"confidence"}`: one change, no card. */
    suspend fun confidencePost(json: String): ApiResult<JsonObject> =
        withContext(Dispatchers.IO) {
            val target = url(Confidence.PATH) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    WebSearch.classifyPost(resp.code, obj)
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /** See [Manner]. */
    suspend fun mannerPost(json: String): ApiResult<JsonObject> =
        withContext(Dispatchers.IO) {
            val target = url(Manner.PATH) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    WebSearch.classifyPost(resp.code, obj)
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    // ------------------------------------------------- write like me ----
    // "Write like me" (jarvis_voiceprint.py; the PC's own loopback-only
    // route). The samples and the local ON/OFF switch. No approval card is
    // raised for any of these: they are local settings, so rule 4's stale-link
    // hold is the only holding that applies (it lives in JarvisRuntime).
    // `probe` reads; `postExplained` carries each write's answer -
    // `{"ok": true, ...}` or `{"ok": false, "message": "<plain words>"}` - as
    // the PC wrote it, so a refusal reaches the screen as a sentence. The
    // bodies come from [WriteLikeMe], which the JVM test pins.

    /** `GET /api/voiceprint` - the samples, the count and the switch's state. */
    suspend fun voiceprint(): ApiResult<JsonObject> = probe(WriteLikeMe.PATH)

    /** `POST /api/voiceprint/sample` - ONE piece of the owner's own writing. */
    suspend fun addVoiceprint(json: String): ApiResult<JsonObject> =
        postExplained(WriteLikeMe.SAMPLE_PATH, json)

    /** `POST /api/voiceprint/forget {"id", "confirm": true}` - ONE sample. */
    suspend fun forgetVoiceprint(json: String): ApiResult<JsonObject> =
        postExplained(WriteLikeMe.FORGET_PATH, json)

    /** `GET /api/voiceprint/training?type=` - the guided plan for one kind of writing. */
    suspend fun voiceprintTraining(kind: String): ApiResult<JsonObject> =
        probe(WriteLikeMe.trainingPath(kind))

    /**
     * ONE guided-training change on a route from [WriteLikeMe]'s own list: two
     * drafts, a pick, a score, an edit, a kind added or removed. The answer is
     * the PC's, `ok` or a plain-words `message`.
     */
    suspend fun voiceprintAction(path: String, json: String): ApiResult<JsonObject> =
        postExplained(path, json)

    /** `POST /api/voiceprint/enabled` - the local ON/OFF switch. */
    suspend fun setVoiceprintEnabled(json: String): ApiResult<JsonObject> =
        postExplained(WriteLikeMe.ENABLED_PATH, json)

    /**
     * `GET /api/thinking` - Per-model thinking levels (Section 5.5; [Thinking.parse]). A read.
     */
    suspend fun thinking(): ApiResult<JsonObject> = probe(Thinking.PATH)

    /**
     * `POST /api/thinking` with ONE change ([Thinking.bodyString]): at once, no card
     * either way.
     */
    suspend fun thinkingPost(json: String): ApiResult<JsonObject> =
        withContext(Dispatchers.IO) {
            val target = url(Thinking.PATH) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    WebSearch.classifyPost(resp.code, obj)
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    // ------------------------------------------ limits and frequencies ----

    /**
     * `GET /api/limits` - the limits and frequencies the owner can change
     * (`backend/jarvis_limits.py`, one table on the PC; [Limits.parse]). The PC
     * answers with the PHONE's own view (`jarvis_limits.view(app="phone")`), so
     * its own desktop-only rows never arrive; whatever does arrive is filtered
     * by `pc_only` again in [Limits.offered]. A read, so it is not held on a
     * stale link. A 404 means this PC's Atlas predates the limit table.
     */
    suspend fun limits(): ApiResult<JsonObject> = probe(Limits.PATH)

    /**
     * `POST /api/limits/settings` with ONE change ([Limits.body]): the row's key
     * and its new value. DOWN applies at once; UP is a loosening only on a row
     * whose PC entry says so, and then the PC puts ONE approval card to the
     * owner and writes nothing until it is answered - so a 2xx never means "it
     * is on" and [limits] is read again afterwards.
     *
     * The BODY comes back rather than a bare status, because the PC's own
     * sentence is the answer: `said` for a change (or a card now waiting), and
     * `error` for a refusal (400 "That has to be between 1 and 1000.", 403
     * "That can only be changed on the PC.", 409, 503 - all with a 200-shaped
     * body). [Limits.answer] reads it; this app never words one of its own.
     */
    suspend fun setLimit(json: String): ApiResult<JsonObject> =
        withContext(Dispatchers.IO) {
            val target = url(Limits.WRITE_PATH) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                cardCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    Limits.classifyPost(resp.code, obj)
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    // ---------------------------------------- the interruption budget ----

    /**
     * `POST /api/attention/settings` with ONE number ([AttentionSettings.body]):
     * how many times a day Atlas may speak up unasked, or the hour the morning
     * brief arrives. The route the PC's own Brain writes through
     * (`set_attention_limits`), reached here so the phone is not the one surface
     * that can only read them.
     *
     * No direction is sent. The NUMBER decides it on the PC, against the budget
     * already in force: DOWN and the hour apply at once, UP is a loosening and
     * the PC puts ONE approval card to the owner first and writes nothing until
     * it is answered - so a 2xx never means "it is on" and [attention] is read
     * again afterwards.
     *
     * The BODY comes back rather than a bare status, because the PC's own
     * sentence is the answer: `said` for a change (or for a card now waiting on
     * the PC), and `error` for a refusal (400 "That has to be a whole number
     * between 0 and 24.", 409 "You said no, so ...", 503 - all with a 200-shaped
     * body). [AttentionSettings.answer] reads it; this app never words one of its
     * own. A 404 means this PC has not run apply-patches.ps1 since the route
     * arrived.
     */
    suspend fun setAttentionLimit(json: String): ApiResult<JsonObject> =
        withContext(Dispatchers.IO) {
            val target = url(AttentionSettings.PATH) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                cardCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    AttentionSettings.classifyPost(resp.code, obj)
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * `GET /api/sky` - the sun, moon and weather behind the animal faces
     * ([SkySettings.parse]): whether they show, the town as the PC's list
     * names it and its position rounded to 0.1 degree, the weather now as
     * five numbers, and the PC's own words. A read; the PC reads the weather
     * (at most every 20 minutes) only while an app asks.
     */
    suspend fun sky(): ApiResult<JsonObject> = probe(SkySettings.PATH)

    /**
     * `POST /api/sky` with ONE change made by [SkySettings] (show on or off,
     * forget the town, a weather source) - never a town: that is typed on the
     * PC only. Open-Meteo ON approves nothing here: the PC raises ONE card.
     */
    suspend fun skyPost(json: String): ApiResult<JsonObject> =
        withContext(Dispatchers.IO) {
            val target = url(SkySettings.PATH) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    WebSearch.classifyPost(resp.code, obj)
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * `GET /api/animal` - "Keep the animal still" and the animal's behaviour
     * switches, shared with the desktop, with the PC's own words
     * ([AnimalOptions.parse]). A read. 404: an older PC.
     */
    suspend fun animal(): ApiResult<JsonObject> = probe(AnimalOptions.PATH)

    /**
     * `GET /api/card-prefs` - how much of an approval card is shown at first
     * ("Start short" with an "Explain more" control, or "Always show
     * everything"), with the PC's own words ([CardSummary.parse]). The setting
     * is the PC's, kept in card-prefs.json beside appearance.json, so this
     * phone and the desktop read one value. A read; 404 is an older PC, which
     * draws cards exactly as it always did.
     */
    suspend fun cardPrefs(): ApiResult<JsonObject> = probe(CardSummary.PATH)

    /**
     * `POST /api/card-prefs` with the one change made by [CardSummary.modeBody].
     * Cosmetic, so no approval card either way - the same route and the same
     * function the desktop's own switch calls.
     */
    suspend fun cardPrefsPost(json: String): ApiResult<JsonObject> =
        withContext(Dispatchers.IO) {
            val target = url(CardSummary.PATH) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    WebSearch.classifyPost(resp.code, obj)
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * `POST /api/animal` with ONE change made by [AnimalOptions.body]. No card
     * either way - these only change how the animal moves.
     */
    suspend fun animalPost(json: String): ApiResult<JsonObject> = facePost(AnimalOptions.PATH, json)

    /** `GET /api/face-extras` - the Face studio's options and words ([FaceStudio.parse]). A read. 404: an older PC. */
    suspend fun faceStudio(): ApiResult<JsonObject> = probe(FaceStudio.PATH)

    /** `POST /api/face-extras` with ONE change made by [FaceStudio.body]. No card: only how the face looks. */
    suspend fun faceStudioPost(json: String): ApiResult<JsonObject> = facePost(FaceStudio.PATH, json)

    private suspend fun facePost(path: String, json: String): ApiResult<JsonObject> =
        withContext(Dispatchers.IO) {
            val target = url(path) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    WebSearch.classifyPost(resp.code, obj)
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * `GET /api/hardware` - the cards, what runs now, the three setups the PC
     * worked out for its own cards ([Hardware.parse]). Reads only. A 404 is
     * an older backend and a 503 a module that did not load.
     */
    suspend fun hardware(): ApiResult<JsonObject> = probe(Hardware.PATH)

    /**
     * `GET /api/pc/help` (section 84) - five plain answers about the PC
     * ([PcHelp.parse]). Reads only. A 404 is an older backend, a 503 one
     * whose jarvis_pc_help.py did not load.
     */
    suspend fun pcHelp(): ApiResult<JsonObject> = probe(PcHelp.PATH)

    /**
     * `GET /api/tasks` (section 118) - the job list, counted only: ids,
     * states, step counts and tool names, never a task title or a step's text
     * ([Tasks.parse]). Reads only. A 404 is an older backend.
     */
    suspend fun tasks(): ApiResult<JsonObject> = probe(Tasks.PATH)

    /**
     * `POST /api/tasks/act` (section 118.3) - pause, resume, cancel or retry
     * one job. Approves nothing: every step of that job still raises its own
     * approval card when its turn comes. A 409 means the job was not in the
     * state the button assumed ([Tasks.NOT_IN_THAT_STATE]).
     */
    suspend fun taskAct(id: String, act: String): ApiResult<JsonObject> =
        postForJob(Tasks.ACT_PATH, Tasks.actBody(id, act))

    /**
     * `POST /api/tasks/input` (section 118.3) - the owner's answer to a
     * question a job stopped on. The only job-list request that carries the
     * owner's own words, and it carries them into the job list, never out of
     * the PC. A blank answer is not sent ([Tasks.inputBody] returns null).
     */
    suspend fun taskAnswer(id: String, answer: String): ApiResult<JsonObject> {
        val body = Tasks.inputBody(id, answer)
            ?: return ApiResult.Failed(ApiError.Malformed("the answer is empty"))
        return postForJob(Tasks.INPUT_PATH, body)
    }

    /**
     * `GET /api/tutorials` (section 114) - one catalogue for both apps and
     * where the owner has read to ([Tutorials.parse]). Reads only: a 404 is an
     * older backend, and nothing here is held on a stale link.
     */
    suspend fun tutorials(): ApiResult<JsonObject> = probe(Tutorials.PATH)

    /** `GET /api/faq` (section 114) - the questions and answers, in the PC's own order. */
    suspend fun faq(): ApiResult<JsonObject> = probe(Tutorials.FAQ_PATH)

    /**
     * `GET /api/recent-changes` (section 206) - "What's new in Atlas", the
     * PC's own record ([WhatsNew]). Reads only.
     */
    suspend fun recentChanges(): ApiResult<JsonObject> = probe(WhatsNew.PATH)

    /**
     * `POST /api/tutorials/progress` (section 114) - record where the owner has
     * read to. NO card and NOT held while the event stream is stale: it is the
     * owner marking their own reading and it acts on nothing.
     */
    suspend fun markTutorial(bodyJson: String): ApiResult<JsonObject> =
        postForJob(Tutorials.PROGRESS_PATH, bodyJson)

    /**
     * One of the hardware POSTs: choosing a setup ([Hardware.APPLY_PATH]),
     * measuring ([Hardware.MEASURE_PATH]), or ONE step of the chosen setup -
     * a route read from the PC's own answer, one of [Hardware.STEP_ROUTES]
     * ([Hardware.stepRequest]). Anything else is refused here, before
     * anything is sent. Each step raises its own approval card on the PC; a
     * success never means it is done - re-read [hardware] for that.
     */
    suspend fun hardwarePost(path: String, json: String): ApiResult<JsonObject> =
        withContext(Dispatchers.IO) {
            if (path != Hardware.APPLY_PATH && path != Hardware.MEASURE_PATH &&
                path !in Hardware.STEP_ROUTES
            ) {
                return@withContext ApiResult.Failed(ApiError.Malformed("not a hardware route"))
            }
            val target = url(path) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    Hardware.classifyPost(resp.code, obj)
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    // ------------------------------------------------------- work setups ----

    /**
     * `GET /api/work` - the five work setups for THIS PC's cards, each with
     * what it is for, which model goes on which card, what it costs and what it
     * is worse at ([WorkSetups.parse]). Reads only: the PC starts, loads and
     * changes nothing. A 404 means the backend predates `work.patch`.
     */
    suspend fun workSetups(): ApiResult<JsonObject> = probe(WorkSetups.PATH)

    /**
     * `GET /api/work` for the focus presets ([FocusPresets]): the same route
     * the work-setup contract uses, because the backend replaces that answer's
     * `presets[]` with the one contract both apps render. A 404/501 means the
     * backend predates the presets.
     */
    suspend fun focusPresets(): ApiResult<JsonObject> = probe(FocusPresets.PATH)

    /**
     * What the PC is working on right now (`GET /api/task`'s `now` list) and,
     * since 2026-12-15, what it finished lately (`history`). One read feeds
     * both the "a preset is loading" line ([PresetLoading]) and the task
     * progress ([TaskProgress]); a PC with no such route answers 404 and the
     * phone simply shows nothing.
     */
    suspend fun taskNow(): ApiResult<JsonObject> = probe(PresetLoading.PATH)

    /**
     * The ONE apply action the focus-preset contract names: a POST to the
     * route the CONTRACT supplies (never one invented here), with the
     * contract's body. A local preset that is not heavy applies at once (the
     * owner's own reversible pick); Coding, Medical and the Cloud row still
     * raise the PC's approval card.
     * [FocusPresets.replyLine] turns the answer into words. Only `/api/...`
     * routes are accepted, and the pairing routes are refused outright.
     */
    suspend fun focusPresetApply(path: String, json: String): ApiResult<Pair<Int, JsonObject?>> =
        withContext(Dispatchers.IO) {
            if (!path.startsWith("/api/") || path.startsWith("/api/pair/")) {
                return@withContext ApiResult.Failed(ApiError.Malformed("not an apply route"))
            }
            val target = url(path) ?: return@withContext ApiResult.Failed(noAddress())
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                applyCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }.getOrNull()
                    if (resp.code == 401) ApiResult.Failed(ApiError.BadToken)
                    else ApiResult.Ok(resp.code to obj)
                }
            }.getOrElse {
                ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it)))
            }
        }

    /**
     * Sets or clears the start-up preset ([StartupPreset]): `{"preset": id}`
     * raises the PC's ONE card and waits on it, so this rides the long client;
     * `{"clear": true}` is done at once. Returns (status, body); 0 when the PC
     * could not be reached.
     */
    suspend fun startupPreset(id: String?): Pair<Int, JsonObject?> = withContext(Dispatchers.IO) {
        val target = url(StartupPreset.PATH) ?: return@withContext 0 to null
        val req = Request.Builder()
            .post(StartupPreset.body(id).toString().toRequestBody("application/json".toMediaType()))
            .url(target)
            .authed()
            .build()
        runCatching {
            cardCall.newCall(req).execute().use { resp ->
                val text = resp.body?.string().orEmpty()
                resp.code to runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }.getOrNull()
            }
        }.getOrElse { 0 to null }
    }

    /**
     * The one work-setup POST: choosing a setup ([WorkSetups.CHOOSE_PATH]).
     * Anything else is refused here, before anything is sent - choosing
     * switches no model, and the switch a chosen setup may need is the existing
     * `/api/models/switch` card, posted through [hardwarePost] like every other
     * step. A success never means a model changed; re-read [workSetups].
     * The dead recommend route was removed from this client on 2026-10-22
     * (F11); the PC keeps `POST /api/work/choose` unified.
     */
    suspend fun workPost(path: String, json: String): ApiResult<JsonObject> =
        withContext(Dispatchers.IO) {
            if (path != WorkSetups.CHOOSE_PATH) {
                return@withContext ApiResult.Failed(ApiError.Malformed("not a work-setup route"))
            }
            val target = url(path) ?: return@withContext ApiResult.Failed(noAddress())
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    WorkSetups.classifyPost(resp.code, obj)
                }
            }.getOrElse {
                ApiResult.Failed(ApiError.Unreachable(it.readableMessage(),
                    PlainErrors.networkKind(it)))
            }
        }

    // --------------------------------------------------------- big model ----

    /**
     * `GET /api/big-model` - what the PC found for the big model (slow) and
     * each switch's state ([BigModel.parse]). Starts nothing on the PC. A 404
     * is an older backend and a 503 a module that did not load;
     * [BigModel.readOf] turns both into sentences.
     */
    suspend fun bigModel(): ApiResult<JsonObject> = probe(BigModel.PATH)

    /**
     * One big-model switch on or off: `{"switch": ..., "enabled": ...}`. ON
     * raises one approval card on the PC and changes nothing until it is
     * approved; OFF is immediate. So a success never means "it is on" -
     * re-read [bigModel] for that. [BigModel.classifyPost] says which answers
     * come back as sentences.
     */
    suspend fun setBigModel(switch: String, enabled: Boolean): ApiResult<JsonObject> =
        withContext(Dispatchers.IO) {
            val target = url(BigModel.PATH) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = BigModel.postBody(switch, enabled)
                .toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    BigModel.classifyPost(resp.code, obj)
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /** `GET /api/deep` - the deep questions and their answers, newest first ([BigModel.parseDeep]). */
    suspend fun deep(): ApiResult<JsonObject> = probe(BigModel.DEEP_PATH)

    /**
     * Queues one deep question. Answers 202 with the job, or a refusal the
     * PC explained (`state: "refused"` with `error`) - both as
     * [ApiResult.Ok], for [BigModel.askReply]. No approval card per
     * question: the switch was approved with one.
     */
    suspend fun deepAsk(question: String): ApiResult<JsonObject> {
        val body = BigModel.askBody(question)
            ?: return ApiResult.Failed(ApiError.Malformed("the question is empty"))
        return postForJob(BigModel.ASK_PATH, body)
    }

    // ------------------------------------------------------- appearance ----

    /**
     * `GET /api/appearance` - the face and bindings document the owner's
     * other device may have written, per `docs/APPEARANCE-API.md`. Through
     * [probe]: `{"available": false}` when the capability is not installed
     * reads the same way every other absent capability does here, and the
     * document's own fields (`face`, `bindings`, `updated`) belong to
     * [com.jarvis.client.data.AppearanceStore], not this layer.
     */
    suspend fun getAppearance(): ApiResult<JsonObject> = probe("/api/appearance")

    /**
     * `POST /api/appearance`. `bodyJson` is
     * [com.jarvis.client.data.AppearanceStore.toSyncDocument] already
     * serialised - this layer never builds the document itself, the same
     * boundary [probe]'s callers keep. The server owns `updated` and stamps
     * it on write, so the client never sends one.
     */
    suspend fun postAppearance(bodyJson: String): ApiResult<Unit> =
        postJson("/api/appearance", bodyJson)

    // ----------------------------------------------------------- writes ----

    /**
     * `POST /api/approve`. With a [signature] (a risky approval from a phone
     * that has signed approvals on, docs/PAIRING-DESIGN.md §11) the body
     * carries it. A 403 whose body names one of the three signature refusals
     * is kept in [ApprovalRefusal] for [com.jarvis.client.JarvisRuntime.decide]
     * to explain, so it is not taken for a refused key.
     */
    suspend fun approve(id: String, signature: SignedApproval.Signature? = null): ApiResult<Unit> =
        withContext(Dispatchers.IO) {
            ApprovalRefusal.clear()
            val target = url(SignedApproval.APPROVE_PATH) ?: return@withContext ApiResult.Failed(noAddress())
            val body = SignedApproval.approveBody(id, signature).toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use {
                    // 202 is a success status, and the first of two yeses
                    // answers with it: nothing has been approved yet.
                    val firstYes = it.code == 202 &&
                        SignedApproval.refusalIn(runCatching { it.peekBody(2_048L).string() }.getOrNull()) ==
                        SignedApproval.REFUSAL_SECOND_YES
                    if (firstYes) ApprovalRefusal.note(runCatching { it.peekBody(2_048L).string() }.getOrNull())
                    when {
                        firstYes -> ApiResult.Failed(ApiError.Unreachable(SignedApproval.FIRST_YES))
                        it.isSuccessful -> ApiResult.Ok(Unit)
                        it.code == 409 -> ApiResult.Failed(ApiError.AlreadyHandled)
                        else -> {
                            if (it.code == 403) {
                                ApprovalRefusal.note(runCatching { it.peekBody(2_048L).string() }.getOrNull())
                            }
                            ApiResult.Failed(errorFor(it))
                        }
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /** `GET /api/connect-account/pending`: the PC's waiting connect cards. No value is in them. */
    suspend fun connectCards(): ApiResult<JsonObject> = probeKeeping503(ConnectAccount.PENDING_PATH)

    /**
     * One POST to the connect card's routes, status and body together. The
     * save body carries what the owner typed, so neither it nor the answer is
     * ever logged.
     */
    suspend fun connectPost(path: String, json: String): ApiResult<Pair<Int, JsonObject?>> =
        withContext(Dispatchers.IO) {
            if (path != ConnectAccount.CHALLENGE_PATH && path != ConnectAccount.SAVE_PATH &&
                path != ConnectAccount.CANCEL_PATH
            ) {
                return@withContext ApiResult.Failed(ApiError.Malformed("not a connect route"))
            }
            val target = url(path) ?: return@withContext ApiResult.Failed(noAddress())
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            // The save runs one real test on the PC (up to about half a minute).
            val call = if (path == ConnectAccount.SAVE_PATH) {
                shortCall.newBuilder().readTimeout(60, TimeUnit.SECONDS).callTimeout(75, TimeUnit.SECONDS).build()
            } else {
                shortCall
            }
            runCatching {
                call.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }.getOrNull()
                    if (resp.code == 401) ApiResult.Failed(ApiError.BadToken) else ApiResult.Ok(resp.code to obj)
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * `POST /api/approve/challenge` or `/api/devices/approval-key`: the status
     * and the body come back together ([SignedApproval.challengeAnswer],
     * [SignedApproval.registerAnswer]). A 401 is a refused key. Neither the
     * request nor the answer is logged: a nonce and a public key are in them.
     */
    suspend fun approvalPost(path: String, json: String): ApiResult<Pair<Int, JsonObject?>> =
        withContext(Dispatchers.IO) {
            if (path != SignedApproval.KEY_PATH && path != SignedApproval.CHALLENGE_PATH) {
                return@withContext ApiResult.Failed(ApiError.Malformed("not a signed-approval route"))
            }
            val target = url(path) ?: return@withContext ApiResult.Failed(noAddress())
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }.getOrNull()
                    if (resp.code == 401) ApiResult.Failed(ApiError.BadToken) else ApiResult.Ok(resp.code to obj)
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * `POST /api/deny`. The body carries `"by"` as well as the id, so a denial
     * from this phone is recorded as this phone's - see [SignedApproval.BY],
     * and `SignedApproval.denyBody` for why the two bodies live together.
     */
    suspend fun deny(id: String): ApiResult<Unit> =
        postJson("/api/deny", SignedApproval.denyBody(id))

    /**
     * Keeps or discards ONE proposed fact from `/api/memory/pending` (the
     * same route [probe] reads that section from). One integer id, one
     * decision - the extractor fills this queue on its own and there is no
     * list form, matching the desktop's own `brain_memory_decide`: forgetting
     * is irreversible and a "keep all" would be an approve-all with another
     * name. This is the QUEUE, never the corpus - deciding a fact Atlas
     * proposed is not the memory graph the phone is not meant to hold.
     */
    suspend fun decideMemory(id: Long, accept: Boolean): ApiResult<Unit> =
        postJson("/api/memory/decide", """{"id":$id,"accept":$accept}""")

    /**
     * The third answer on a correction card, "Both are true": keep the new
     * fact AND keep the old one - nothing is retired (`memory-intake.patch`).
     * One PROPOSAL id, one decision, like [decideMemory]; no list form.
     *
     * The backend answers 409 for a card that has no old fact to keep (and
     * for a "stop using this fact?" card), which [postJson] reports as
     * [ApiError.AlreadyHandled]; 404 when the card was already decided. The
     * screen only offers this where the row's own `keep_both_ok` is true,
     * so on a backend without the route the button never appears.
     */
    suspend fun keepBothMemory(id: Long): ApiResult<Unit> =
        postJson(MemoryCards.KEEP_BOTH_PATH, MemoryCards.keepBothBody(id))

    /**
     * The owner's right/wrong mark on ONE answer - `POST /api/feedback/mark`
     * (`feedback.patch`). [AnswerMark.NONE] takes a mark back. One id per
     * call and no list form: the backend refuses a list, because a "mark
     * all" would move every fact's counter at once on one tap.
     *
     * A mark never changes memory. At most it makes the desktop queue ONE
     * "stop using this fact?" card, which the owner still has to answer.
     */
    suspend fun markAnswer(turnId: String, mark: AnswerMark): ApiResult<Unit> {
        val body = Feedback.markBody(turnId, mark)
            ?: return ApiResult.Failed(ApiError.Malformed("not an answer id"))
        return postJson(Feedback.MARK_PATH, body)
    }

    /** Your emoji reaction to one chat's latest answer ([ChatEmoji.body]). It
     *  decides nothing; the PC holds it for that chat's next turn only. */
    suspend fun emojiReaction(json: String): ApiResult<Unit> = postJson(ChatEmoji.PATH, json)

    /**
     * The Right/Wrong v2 mark - `POST /api/feedback/mark` with the owner's
     * reason and/or correction (`net/Feedback.kt`, Wave 10).
     *
     * [body] comes from [WrongFeedback.request], the ONE place a v2 body is
     * built, so the shape posted here cannot drift from the shape the unit
     * tests pin. The answer's `said` / `card_raised` are read with
     * [Feedback.receipt] and handed back for the sheet's receipt; a PC that
     * does not know the new fields answers an old body with no `said`, and
     * the sheet then says only what is known ([WrongFeedback.receiptWords]).
     *
     * Like [markAnswer], this goes on the SHORT client: a mark never blocks
     * on a card (the PC queues at most ONE card and answers immediately).
     */
    suspend fun markAnswerWithFeedback(body: String): ApiResult<MarkReceipt> =
        postObject(Feedback.MARK_PATH, body).map { Feedback.receipt(it) }

    /**
     * The PC's SAVED mark and why for ONE answer -
     * `GET /api/feedback/mark?turn_id=` (Wave 10 contract v2, Q2.1).
     *
     * Read-only and quiet: an older PC without the GET answers 404
     * ([ApiError.NotFound]) and a PC without `jarvis_feedback` answers 503
     * ([ApiError.NotAvailable]); both simply mean "nothing saved to re-show",
     * never an error wall. The body is read by [Feedback.markState].
     */
    suspend fun markState(turnId: String): ApiResult<AnswerMarkDetails> {
        val path = Feedback.markStatePath(turnId)
            ?: return ApiResult.Failed(ApiError.Malformed("not an answer id"))
        return probe(path).map { body ->
            Feedback.markState(body) ?: AnswerMarkDetails(turnId)
        }
    }

    /**
     * "What did I believe as of this moment?" - `GET /api/memory/facts?known_at=`,
     * the exact route the desktop's 2026-09-18 feature audit named for this
     * (§3, "Memory consolidation", P3). Read-only, and still not the memory
     * graph: a fact list for one point in time, never a browsable graph -
     * that stays desktop-only by the contract's own instruction. Through
     * [probe], like every other route this contract does not give a field
     * list for.
     */
    suspend fun memoryFacts(knownAtEpochSeconds: Long): ApiResult<JsonObject> =
        probe("/api/memory/facts?known_at=$knownAtEpochSeconds")

    /**
     * Answers the daily overnight-tidy card, and turns the tidy off again
     * (since 2026-09-28 it runs: review cards only, backend/jarvis_tidy.py) - see
     * `BrainSnapshot.memory`'s own `setup.sleep_time_offer`. Each of its
     * three actions sends exactly one field: "enable" [enabled], "stop
     * asking" [remind] false, and "not now" [notNow] (since 2026-09-25,
     * jarvis_backoff.py: the PC then keeps the offer quiet for a day, then
     * a week, then a month; an older PC answers it with nothing written).
     * The server reports a write that failed to persist as a non-2xx status,
     * same as every other write here, so no response body needs reading.
     */
    suspend fun setSleepTime(
        enabled: Boolean? = null,
        remind: Boolean? = null,
        notNow: Boolean = false,
    ): ApiResult<Unit> {
        val fields = buildList {
            enabled?.let { add(""""enabled":$it""") }
            remind?.let { add(""""remind":$it""") }
            if (notNow && enabled == null && remind == null) add(""""not_now":true""")
        }
        return postJson("/api/memory/sleep_time", "{${fields.joinToString(",")}}")
    }

    suspend fun cancelJob(id: String): ApiResult<Unit> = postId("/api/jobs/cancel", id)

    /**
     * Stops a message inside its send window. 409 once released — there is no
     * unsend after that, and a client that reported success anyway would be
     * telling exactly the lie this feature exists to avoid.
     *
     * The handle used to come from the undo shelf (`GET /api/undo`), which
     * was retired on 2026-12-13 because nothing on the PC filled it. No
     * `GET /api/holds` was invented for it (an earlier draft did, and it was
     * rightly removed), so nothing on the phone offers this today.
     */
    suspend fun cancelHold(handle: String): ApiResult<Unit> =
        postJson("/api/holds/cancel", """{"handle":${quote(handle)}}""")

    /** Mutes spoken interruptions until tomorrow. There is no "mute forever". */
    suspend fun mute(): ApiResult<Unit> = postJson("/api/attention/mute", "{}")

    suspend fun unmute(): ApiResult<Unit> = postJson("/api/attention/unmute", "{}")

    /**
     * Marks the brief read. Marking read is **not** approving anything in it —
     * the digest lists approvals and cannot decide them.
     */
    suspend fun digestSeen(ids: List<String>? = null): ApiResult<Unit> {
        val body = if (ids == null) "{}" else {
            """{"ids":[${ids.joinToString(",") { quote(it) }}]}"""
        }
        return postJson("/api/digest/seen", body)
    }

    private suspend fun postId(path: String, id: String): ApiResult<Unit> =
        postJson(path, """{"id":${quote(id)}}""")

    /** `GET /api/big-coder` (section 126) - the big coding model's switch, as the PC reports it ([BigCoder]). */
    suspend fun bigCoder(): ApiResult<JsonObject> = probe(BigCoder.PATH)

    /**
     * `POST /api/big-coder {"on"}` - ON raises ONE approval card on the PC and
     * answers once it is decided, so this rides [cardCall]; OFF is immediate.
     * The answer's body is kept whatever the status, because the PC's own
     * sentence ("Not turned on - ...") is what the screen says. Code 0 is no
     * answer at all.
     */
    suspend fun setBigCoder(on: Boolean): Pair<Int, JsonObject?> = withContext(Dispatchers.IO) {
        val target = url(BigCoder.PATH) ?: return@withContext 0 to null
        val req = Request.Builder()
            .post(BigCoder.body(on).toRequestBody("application/json".toMediaType()))
            .url(target)
            .authed()
            .build()
        runCatching {
            cardCall.newCall(req).execute().use { resp ->
                val text = resp.body?.string().orEmpty()
                resp.code to runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }.getOrNull()
            }
        }.getOrElse { 0 to null }
    }

    /** [postJson] on the long client: this POST can raise a card and wait for it. */
    private suspend fun postCard(path: String, json: String): ApiResult<Unit> =
        postJson(path, json, cardCall)

    private suspend fun postJson(path: String, json: String): ApiResult<Unit> =
        postJson(path, json, shortCall)

    private suspend fun postJson(path: String, json: String, call: OkHttpClient): ApiResult<Unit> =
        withContext(Dispatchers.IO) {
            val target = url(path) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                call.newCall(req).execute().use {
                    when {
                        it.isSuccessful -> ApiResult.Ok(Unit)
                        // Routine whenever the desktop and the phone are
                        // both open, so it is a named outcome rather than
                        // a generic failure the UI would render as red.
                        it.code == 409 -> ApiResult.Failed(ApiError.AlreadyHandled)
                        else -> ApiResult.Failed(errorFor(it))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * Reads a route whose *shape* the contract does not document.
     *
     * §4 lists `/api/compute`, `/api/memory/pending`, `/api/ledger`,
     * `/api/skills` and `/api/initiative` with one line of description each and
     * no field names — "GPU/VRAM plan", "Audit-chain status: entry count, last
     * verified point, anchors". Writing a data class against that would mean
     * inventing the keys, which is exactly the mistake that produced the other
     * client's protocol: it fails silently, as an empty panel that looks built.
     *
     * So these come back as raw JSON and the screen renders whatever keys are
     * actually there. It cannot be wrong about a field name because it does not
     * know any. When the contract grows the shapes, these become real models.
     */
    suspend fun probe(path: String): ApiResult<JsonObject> = withContext(Dispatchers.IO) {
        val target = url(path) ?: return@withContext ApiResult.Failed(
            noAddress(),
        )
        val req = Request.Builder().url(target).get().authed().build()
        runCatching {
            shortCall.newCall(req).execute().use {
                if (!it.isSuccessful) return@use ApiResult.Failed(errorFor(it))
                val text = it.body?.string().orEmpty()
                runCatching {
                    when (val el = JarvisJson.parseToJsonElement(text)) {
                        is JsonObject -> ApiResult.Ok(el)
                        // A bare array is still worth showing; wrap it so
                        // one renderer handles both.
                        else -> ApiResult.Ok(JsonObject(mapOf("items" to el)))
                    }
                }.getOrElse { ApiResult.Failed(ApiError.Malformed(it.message ?: "bad json")) }
            }
        }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
    }

    // ---------------------------------------------------- free up space ----

    /** `GET /api/storage/cleanup/plan` - a dry run; looking at every file can take a while. */
    suspend fun storagePlan(): ApiResult<JsonObject> = storageCall(FreeSpace.planPath(), null)

    /** `POST /api/storage/cleanup` - the ticked categories; the PC raises ONE card. */
    suspend fun storageClear(body: String): ApiResult<JsonObject> =
        storageCall(FreeSpace.APPLY_PATH, body)

    private suspend fun storageCall(path: String, json: String?): ApiResult<JsonObject> =
        withContext(Dispatchers.IO) {
            val target = url(path) ?: return@withContext ApiResult.Failed(noAddress())
            val builder = Request.Builder().url(target)
            if (json == null) builder.get()
            else builder.post(json.toRequestBody("application/json".toMediaType()))
            runCatching {
                client.newCall(builder.authed().build()).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }
                        .getOrNull()
                    when {
                        obj != null && (resp.isSuccessful || obj.containsKey("ok")) -> ApiResult.Ok(obj)
                        resp.code == 404 -> ApiResult.Failed(ApiError.NotFound)
                        else -> ApiResult.Failed(errorFor(resp))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    // -------------------------------------------- the setup questionnaire ----
    // JARVIS-API.md section 147. The reading and the READ-ONLY plan; there is
    // deliberately no apply call and no progress call on the phone
    // (ARCHITECTURE.md section 8): the apply works through the PC's existing
    // setters one at a time, waiting on each existing approval card, several of
    // those changes are PC-only, and where the owner is in the card is the
    // card's own state.

    /** `GET /api/setup` - the questions, the values, the progress and the PC's own counts. */
    suspend fun setupQuestionnaire(): ApiResult<JsonObject> = probe(SetupQuestionnaire.PATH)

    /** `POST /api/setup/plan {"answers": {...}}` - writes nothing on the PC. */
    suspend fun setupPlan(json: String): ApiResult<JsonObject> =
        postObject(SetupQuestionnaire.PLAN_PATH, json)

    /** `GET /api/welcome` - the welcome setup's reading (JARVIS-API section 275). */
    suspend fun welcome(): ApiResult<JsonObject> = probe(WelcomeSetup.PATH)

    /**
     * One welcome-setup POST. [path] is one of [WelcomeSetup]'s own route
     * constants and [json] one of its bodies; a confirm is only in a body
     * `WelcomeSetup.confirmedBody` built.
     */
    suspend fun welcomePost(path: String, json: String): ApiResult<JsonObject> =
        postObject(path, json)

    /**
     * One POST whose answer is a JSON object, passed on as it is.
     *
     * A 2xx that is not an object is wrapped the same way [probe] wraps a bare
     * array, so one renderer handles both; anything else is the PC's own
     * refusal ([errorFor]). No body field is invented: the caller hands in the
     * exact JSON, and the plan body comes from
     * `SetupQuestionnaire.planBody()`.
     */
    private suspend fun postObject(path: String, json: String): ApiResult<JsonObject> =
        withContext(Dispatchers.IO) {
            val target = url(path) ?: return@withContext ApiResult.Failed(noAddress())
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use {
                    if (!it.isSuccessful) return@use ApiResult.Failed(errorFor(it))
                    val text = it.body?.string().orEmpty()
                    runCatching {
                        when (val el = JarvisJson.parseToJsonElement(text)) {
                            is JsonObject -> ApiResult.Ok(el)
                            else -> ApiResult.Ok(JsonObject(mapOf("items" to el)))
                        }
                    }.getOrElse {
                        ApiResult.Failed(ApiError.Malformed(it.message ?: "bad json"))
                    }
                }
            }.getOrElse {
                ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it)))
            }
        }

    // ------------------------------------------------ call recording ----
    // The phone's half of the frozen contract of 2026-11-04 ([CallRecordWire]).
    // A recording is cut into pieces on this phone and posted one at a time;
    // the PC appends them in `seq` order, turns them into words, works out who
    // was speaking and writes ONE note in its Obsidian vault. The phone sends
    // no words and writes no note - it cannot even reach the vault.
    //
    // All three go through [postObject], so they carry the token,
    // `X-Jarvis-Client: hud` and `X-Jarvis-Surface: phone` like every other
    // request, and none of them logs it.

    /** `POST /api/call/recording/start` - the date and the audio's shape; answers the PC's session id. */
    suspend fun callRecordStart(startedAtMs: Long): ApiResult<JsonObject> =
        postObject(CallRecordRules.START_PATH, CallRecordWire.startBody(startedAtMs))

    /**
     * `POST /api/call/recording/chunk` - one base64 piece, at `seq`, for `session`.
     *
     * The SAME `seq` is retried when this fails, never the next number: the
     * PC's file is the order it receives them in, so skipping one would put a
     * hole in the middle of the audio that nothing later repairs.
     */
    suspend fun callRecordChunk(session: String, seq: Int, pcm: ByteArray): ApiResult<JsonObject> =
        postObject(CallRecordRules.CHUNK_PATH, CallRecordWire.chunkBody(session, seq, pcm))

    /** `POST /api/call/recording/finish` - the full length, an optional title, and the consent flag. */
    suspend fun callRecordFinish(session: String, durationSec: Long, title: String? = null): ApiResult<JsonObject> =
        postObject(CallRecordRules.FINISH_PATH, CallRecordWire.finishBody(session, durationSec, title))

    // ------------------------------------------------------------ voice ----

    /** The PC's "Mic button while Atlas is busy" choice (`GET /api/mic-press`). */
    suspend fun micPress(): ApiResult<String> =
        when (val r = probe("/api/mic-press")) {
            is ApiResult.Ok -> ApiResult.Ok(
                (r.value["mode"] as? kotlinx.serialization.json.JsonPrimitive)?.content.orEmpty(),
            )
            is ApiResult.Failed -> r
        }

    /** A tap on the phone's own Settings: no card (`POST /api/mic-press`). */
    suspend fun setMicPress(mode: String): ApiResult<Unit> =
        postJson("/api/mic-press", "{\"mode\":\"$mode\"}")

    /**
     * Call before offering a microphone button. §4.1.
     *
     * Returns the *refusing* defaults on any failure, so a backend that cannot
     * answer leaves the button hidden rather than showing one that posts audio
     * into a 404.
     */
    /** "Tidy up" one box's words ([TidyText]). Changes nothing on the PC. */
    suspend fun tidy(text: String, how: String?): ApiResult<Pair<Int, JsonObject?>> =
        postTold("/api/tidy", TidyText.body(text, how))

    /** Tap-to-fix's list, kept on the PC (docs/JARVIS-API.md). */
    suspend fun voiceFixes(): ApiResult<JsonObject> = probe("/api/voice/fixes")

    /** One change the owner tapped: the PC's status and its answer. */
    suspend fun voiceFix(body: JsonObject): ApiResult<Pair<Int, JsonObject?>> =
        postVoice("/api/voice/fixes", body.toString())

    suspend fun voiceStatus(): ApiResult<VoiceStatus> =
        voiceStatusRead().map { it.first }

    /**
     * `/api/voice/status`, read ONCE into both halves: the [VoiceStatus]
     * the talk button has always read, and the stricter voice check
     * ([VoiceStrict.View] - the two settings, training in rounds, the
     * repeat numbers), which is read field by field so that nothing in it
     * can hide the talk button. See [VoiceStrict.read].
     */
    suspend fun voiceStatusRead(): ApiResult<Pair<VoiceStatus, VoiceStrict.View>> =
        when (val r = probe("/api/voice/status")) {
            is ApiResult.Ok -> VoiceStrict.read(r.value)
            is ApiResult.Failed -> r
        }

    /**
     * `POST /api/voice/enroll` with a body built by [VoiceStrict] or
     * [com.jarvis.client.voice.VoiceRounds]: a training round, a cancel, a
     * setting or the guided test. Every explained answer comes back as an
     * [VoiceStrict.Answer] - the refusals are sentences for the owner.
     * Nothing here is logged: a round's body is the owner's voice.
     */
    suspend fun voiceEnroll(json: String): ApiResult<VoiceStrict.Answer> =
        uploadFailureInWords(json, postVoice("/api/voice/enroll", json))
            .map { (code, body) -> VoiceStrict.answer(code, body) }

    /**
     * A big request that never got an answer was not "Atlas took too long to
     * answer": the PC had not finished receiving it. Say that, and what to try.
     * Small requests keep the ordinary words.
     */
    private fun <T> uploadFailureInWords(json: String, r: ApiResult<T>): ApiResult<T> {
        val e = (r as? ApiResult.Failed)?.error as? ApiError.Unreachable ?: return r
        if (json.length < UPLOAD_NOTE_BYTES || e.network !in setOf("read_timeout", "dropped")) return r
        return ApiResult.Failed(ApiError.Unreachable(UPLOAD_STALLED, ""))
    }

    /** `GET /api/voice/voices` - custom voices. Loads nothing on the PC. */
    suspend fun customVoices(): ApiResult<JsonObject> = probe(CustomVoices.PATH)

    /**
     * One of the custom-voice POSTs ([CustomVoices.CREATE_PATH] and the
     * rest). A create carries a recording of up to 2.9 MB, so this is the
     * general client, not the short one - and its body is never logged.
     */
    suspend fun customVoicePost(path: String, json: String): ApiResult<CustomVoices.Answer> =
        postVoice(path, json).map { (code, body) -> CustomVoices.answer(code, body) }

    /**
     * "Try it" for one animal's voice ([CustomVoices.ANIMAL_TRY_PATH]): the
     * PC says one fixed line of its own in that voice and sends the WAV,
     * like `/api/voice/say`. A refusal (400/503 with `error`) is the PC's
     * own sentence; a 404 is a PC too old to have it. Nothing is logged.
     */
    suspend fun voiceAnimalTry(face: String): ApiResult<CustomVoices.Tried> =
        voiceSound(CustomVoices.ANIMAL_TRY_PATH, CustomVoices.animalTryBody(face))

    /**
     * "Hear it" for one built-in voice ([CustomVoices.SAMPLE_PATH]): the PC
     * says one fixed line of its own in that voice, by name, and sends the
     * WAV - exactly like [voiceAnimalTry], and it changes nothing on the PC.
     */
    suspend fun voiceSample(voice: String): ApiResult<CustomVoices.Tried> =
        voiceSound(CustomVoices.SAMPLE_PATH, CustomVoices.sampleBody(voice))

    /** The one request "Try it" and "Hear it" both make: a POST that answers a WAV or the PC's sentence. */
    private suspend fun voiceSound(path: String, json: String): ApiResult<CustomVoices.Tried> =
        withContext(Dispatchers.IO) {
            val target = url(path) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed()
                .header("Accept", "audio/wav")
                .build()
            runCatching {
                client.newCall(req).execute().use { resp ->
                    val type = resp.header("Content-Type").orEmpty()
                    when {
                        resp.code == 401 || resp.code == 403 -> ApiResult.Failed(ApiError.BadToken)
                        resp.isSuccessful && type.startsWith("audio/") -> {
                            val bytes = resp.body?.bytes()
                            if (bytes == null || bytes.isEmpty()) {
                                ApiResult.Ok(CustomVoices.Tried.Refused("Your PC sent no sound."))
                            } else {
                                ApiResult.Ok(CustomVoices.Tried.Sound(bytes))
                            }
                        }
                        else -> {
                            val text = resp.body?.string().orEmpty()
                            val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }.getOrNull()
                            val why = (obj?.get("error") as? JsonPrimitive)?.takeIf { it.isString }?.content.orEmpty()
                            when {
                                resp.code == 404 && obj?.containsKey("ok") != true -> ApiResult.Failed(ApiError.NotFound)
                                why.isNotBlank() -> ApiResult.Ok(CustomVoices.Tried.Refused(CustomVoices.sentence(why)))
                                else -> ApiResult.Failed(ApiError.Server(resp.code, ""))
                            }
                        }
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * A voice POST whose refusals carry the PC's own sentence: (status,
     * body) for any answer with a JSON object in it, so a 400/409/503 with
     * `error` reaches the owner as it was written. A 404 is "this PC has no
     * such route" unless the body is the voice module's own (`ok` in it -
     * "there is no voice with that id"). 401/403 stay failures: a bad token
     * is not the PC's sentence to relay.
     */
    private suspend fun postVoice(path: String, json: String): ApiResult<Pair<Int, JsonObject?>> =
        withContext(Dispatchers.IO) {
            val target = url(path) ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                // [uploadHttp], not [client]: these bodies carry recordings (up to
                // about 4 MB), and [client]'s 15 s write window is too tight for that
                // on a slow private-network link - the send failed with "took too
                // long to answer" before the PC had read a byte of it (2026-12-09).
                uploadHttp.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }.getOrNull()
                    when {
                        resp.code == 401 || resp.code == 403 -> ApiResult.Failed(ApiError.BadToken)
                        resp.code == 404 && obj?.containsKey("ok") != true -> ApiResult.Failed(ApiError.NotFound)
                        obj != null -> ApiResult.Ok(resp.code to obj)
                        resp.isSuccessful -> ApiResult.Ok(resp.code to null)
                        resp.code == 503 -> ApiResult.Failed(ApiError.NotAvailable)
                        else -> ApiResult.Failed(ApiError.Server(resp.code, ""))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * A hands-free POST whose REFUSALS are ordinary answers (docs/JARVIS-API.md
     * section 191.3 and 191.5): 403 is "the mode is off / the voice was not the
     * owner's / the enable card was declined", 409 is "no read-out, past the
     * window, the card is gone", and 503 is "a check could not run". Every one
     * of them carries the PC's own sentence in `say` (or `error`), written for
     * the owner, so the body is kept and the status is passed on.
     *
     * The two that stay failures are the two that are NOT about hands-free:
     * 401 is a bad token, and 404 is a PC that has never heard of the route -
     * neither is the desktop's sentence about an answer or a switch. A 2xx with
     * no JSON body is still an answer, with null.
     *
     * Uses the general [client]: the enable request waits for a person to
     * decide its card, and the answer route runs a voice check and a
     * transcription before it replies, so neither is a short call.
     */
    private suspend fun postTold(path: String, json: String): ApiResult<Pair<Int, JsonObject?>> =
        withContext(Dispatchers.IO) {
            val target = url(path) ?: return@withContext ApiResult.Failed(noAddress())
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                client.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching { JarvisJson.parseToJsonElement(text) as? JsonObject }.getOrNull()
                    when {
                        resp.code == 401 -> ApiResult.Failed(ApiError.BadToken)
                        resp.code == 404 && obj?.containsKey("ok") != true -> ApiResult.Failed(ApiError.NotFound)
                        obj != null -> ApiResult.Ok(resp.code to obj)
                        resp.isSuccessful -> ApiResult.Ok(resp.code to null)
                        else -> ApiResult.Failed(ApiError.Server(resp.code, ""))
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    /**
     * One complete utterance in, one verdict out.
     *
     * The only route on this server whose body is not JSON. The audio is
     * 16 kHz 16-bit mono PCM in a WAV container, resampled on this device
     * (Recorder.kt). That is the format the server asks for (`audio_in` in
     * /api/voice/status), and the desktop sends the same since 2026-09-24.
     * The server does still accept another rate or stereo: it averages the
     * channels and hands the real rate to its speech models, which resample.
     *
     * Uses the general [client], whose read timeout is the generous one rather
     * than [shortCall]'s 15s. Verification and transcription happen before the
     * response, and a few seconds of audio through a CPU Whisper is not a short
     * call. (This comment used to say "long-timeout client" while that client
     * had NO timeout at all — a stuck Whisper hung the call for ever.)
     */
    suspend fun utterance(
        wav: ByteArray,
        source: String = SOURCE_PUSH_TO_TALK,
        waitedMs: Long? = null,
    ): ApiResult<Heard> = withContext(Dispatchers.IO) {
        // mic=phone: the PC checks the clip against this phone's own voice
        // print when there is one (a PC older than 2026-09-24 ignores it).
        // waited_ms (docs/JARVIS-API.md section 17, 2): how long it had been
        // quiet when the clip was sent - a number for the PC's delay table,
        // ignored by a PC without voice-flow.patch.
        val waited = waitedMs?.let { "&waited_ms=${it.coerceIn(0L, 60_000L)}" }.orEmpty()
        val target = url("/api/voice/utterance?source=$source&mic=$MIC_PHONE$waited") ?: return@withContext ApiResult.Failed(
            noAddress(),
        )
        val body = wav.toRequestBody("audio/wav".toMediaType())
        val req = Request.Builder().url(target).post(body).authed().build()
        runCatching {
            client.newCall(req).execute().use {
                if (!it.isSuccessful) return@use ApiResult.Failed(errorFor(it))
                val text = it.body?.string().orEmpty()
                runCatching { JarvisJson.decodeFromString(Heard.serializer(), text) }
                    .fold(
                        { h -> ApiResult.Ok(h) },
                        { e -> ApiResult.Failed(ApiError.Malformed(e.message ?: "bad verdict")) },
                    )
            }
        }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
    }

    /**
     * Interrupting Atlas by talking (docs/JARVIS-API.md section 17, 1): about
     * two seconds of what the microphone heard over a reply, and ONE question
     * back - should Atlas stop? The PC never transcribes it. Send it only
     * while Atlas is speaking and [VoiceStatus.bargeInUsable] is true: an
     * older PC treats an unknown `source` as push-to-talk and would
     * transcribe the clip. Anything but a readable answer is "carry on"
     * ([com.jarvis.client.voice.BargeVerdict.FAILED]). The body is the
     * owner's voice, and is never logged.
     */
    suspend fun bargeIn(wav: ByteArray): com.jarvis.client.voice.BargeVerdict = withContext(Dispatchers.IO) {
        val failed = com.jarvis.client.voice.BargeVerdict.FAILED
        val target = url("/api/voice/utterance?source=$SOURCE_BARGE_IN&mic=$MIC_PHONE")
            ?: return@withContext failed
        val body = wav.toRequestBody("audio/wav".toMediaType())
        val req = Request.Builder().url(target).post(body).authed().build()
        runCatching {
            shortCall.newCall(req).execute().use {
                if (!it.isSuccessful) return@use failed
                val obj = runCatching {
                    JarvisJson.parseToJsonElement(it.body?.string().orEmpty()) as? JsonObject
                }.getOrNull()
                com.jarvis.client.voice.BargeVerdict.read(obj)
            }
        }.getOrElse { failed }
    }

    /**
     * The "One moment." clip (docs/JARVIS-API.md section 17, 3): a WAV in the
     * voice Atlas speaks in now. Fetched when `flow.moment.key` changes, and
     * kept. A 503 is the PC's "none right now" - a failure here, not an error
     * to show: the clip is a courtesy.
     */
    suspend fun voiceMoment(): ApiResult<ByteArray> = withContext(Dispatchers.IO) {
        val target = url("/api/voice/moment") ?: return@withContext ApiResult.Failed(
            noAddress(),
        )
        val req = Request.Builder().url(target).get().authed().header("Accept", "audio/wav").build()
        runCatching {
            shortCall.newCall(req).execute().use {
                if (!it.isSuccessful) return@use ApiResult.Failed(errorFor(it))
                val bytes = it.body?.bytes()
                if (bytes == null || bytes.isEmpty()) {
                    ApiResult.Failed(ApiError.NotAvailable)
                } else {
                    ApiResult.Ok(bytes)
                }
            }
        }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
    }

    /**
     * Text to speech on the desktop, or null when there is no engine there.
     *
     * A **503 is a legitimate answer**, not a failure: speaking text the client
     * already holds reveals nothing and skips no check, so this is the half of
     * the voice path that is allowed to be missing. Null means "use your own
     * voice", and the caller does.
     */
    suspend fun say(text: String, mine: Boolean = false): ApiResult<SaidAloud> = withContext(Dispatchers.IO) {
        // `mine`: one of the owner's own messages, in the voice for them.
        val target = (if (mine) url("/api/read-aloud/mine/say") else url("/api/voice/say"))
            ?: return@withContext ApiResult.Failed(noAddress())
        val body = """{"text":${quote(text)}}""".toRequestBody("application/json".toMediaType())
        val req = Request.Builder().url(target).post(body).authed()
            .header("Accept", "audio/wav")
            .build()
        runCatching {
            sayClient.newCall(req).execute().use {
                when {
                    it.code == 503 -> {
                        // The permission, read rather than assumed. Absent is
                        // false: this decides whether the owner's reply gets
                        // handed to whatever TTS engine the handset defaults
                        // to, and on a stock phone that engine is Google's.
                        val obj = runCatching {
                            JarvisJson.parseToJsonElement(it.body?.string().orEmpty()) as? JsonObject
                        }.getOrNull()
                        ApiResult.Ok(
                            SaidAloud.NoEngine(
                                fallbackOk = (obj?.get("client_fallback_ok") as? JsonPrimitive)
                                    ?.booleanOrNull ?: false,
                                reason = (obj?.get("reason") as? JsonPrimitive)?.contentOrNull,
                            ),
                        )
                    }
                    it.isSuccessful -> {
                        val bytes = it.body?.bytes()
                        // A 200 carrying no audio is a server fault, not a
                        // licence to synthesise locally.
                        if (bytes == null || bytes.isEmpty()) {
                            ApiResult.Ok(SaidAloud.NoEngine(fallbackOk = false, reason = null))
                        } else {
                            ApiResult.Ok(SaidAloud.Audio(bytes))
                        }
                    }
                    else -> ApiResult.Failed(errorFor(it))
                }
            }
        }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
    }

    /**
     * One of the owner's own messages with any password or code hidden, asked
     * of the PC BEFORE it is cut into pieces (`/api/read-aloud/mine/words`).
     * Without the PC there is no check, so there is no reading either.
     */
    suspend fun mineWords(text: String): ApiResult<String> {
        val target = url("/api/read-aloud/mine/words") ?: return ApiResult.Failed(noAddress())
        return postVoice("/api/read-aloud/mine/words", """{"text":${quote(text)}}""").let { r ->
            when (r) {
                is ApiResult.Failed -> r
                is ApiResult.Ok -> {
                    val (code, body) = r.value
                    val words = if (code == 200) {
                        (body?.get("text") as? JsonPrimitive)?.contentOrNull
                    } else {
                        null
                    }
                    if (words == null) {
                        ApiResult.Failed(ApiError.NotFound)
                    } else {
                        ApiResult.Ok(words)
                    }
                }
            }
        }
    }

    /**
     * Asks the desktop to turn the wake word on or off. ON raises an
     * approval card on the desktop and changes nothing until it is approved;
     * OFF is immediate (backend/jarvis_speech.py `set_wake_enabled`).
     *
     * Gated as a config change server-side, and **approval means approved, not
     * already live** — the value lives in the TOML. So a success here does not
     * mean the wake word is on; re-read [voiceStatus] for that.
     */
    suspend fun setWakeWord(enabled: Boolean): ApiResult<Unit> =
        postJson("/api/voice/wake", """{"enabled":$enabled}""")

    // ----------------------------------------------------------- hands-free ----
    // The owner's request of 2026-11-04. net/Handsfree.kt carries the whole
    // frozen contract, every line of plain words, and the honest degradation
    // against a PC that does not have the feature yet; this is only the wire.
    //
    // All four routes are the phone's half of one feature: the PC decides
    // (it is the one with the voice print and the transcription), the phone
    // reads out, listens and sends the text. `probe` is used for the read, and
    // [postTold] for the two POSTs because the frozen contract answers a
    // REFUSAL with 403 (the mode is off, the voice was not the owner's, the
    // enable card was declined) and puts the sentence in the body - which
    // `postVoice` would have turned into "bad token" and thrown away.

    /**
     * `GET /api/handsfree` - the state.
     *
     * A 404 is the honest "this PC does not have hands-free yet"
     * ([ApiError.NotFound]), and every surface says [Handsfree.NOT_HERE] for
     * it rather than drawing a switch that does nothing. Nothing here claims
     * the mode is on: [Handsfree.readOf] is what turns the body into that.
     */
    suspend fun handsfree(): ApiResult<kotlinx.serialization.json.JsonObject> = probe(Handsfree.PATH)

    /**
     * `POST /api/handsfree {"enabled": bool}` - the switch (section 191.3).
     *
     * The contract's shape: 200 {ok, enabled, changed, message} once the mode
     * is on (or already on), 403 when its own enable card was refused, 409 when
     * the settings file cannot be written, 503 when the gate cannot run. All of
     * those sentences are the PC's ([postTold]); a 404 is the honest "this PC
     * does not have hands-free yet" and is shown as [Handsfree.NOT_HERE].
     */
    suspend fun setHandsfree(enabled: Boolean): ApiResult<Handsfree.Enabled> =
        postTold(Handsfree.PATH, Handsfree.enabledBody(enabled))
            .map { (_, body) -> Handsfree.Enabled.of(body) }

    /**
     * `POST /api/handsfree/answer` - one recorded clip, base64 in JSON.
     *
     * The body is the owner's voice and is never logged. A refusal the PC
     * explains - and every documented refusal does, in `say` - comes back as
     * [Handsfree.Answer] with `ok = false` and the PC's own sentence, because
     * those words are written for the owner and are the most useful thing to
     * show. Only 401 (a bad token) and 404 (no such route) stay failures.
     */
    suspend fun answerHandsfree(cardId: String, wav: ByteArray): ApiResult<Handsfree.Answer> =
        postTold(Handsfree.ANSWER_PATH, Handsfree.answerBody(cardId, wav))
            .map { (_, body) -> Handsfree.answerOf(body) }

    /**
     * `POST /api/phone/result` - what happened to a `phone_command`.
     *
     * Sent for every command, including the ones this phone refused and the
     * ones it could not carry out at all: a PC that asked for a text and heard
     * nothing back would have no way to tell "not sent" from "still working".
     */
    /** What the PC keeps about reading texts (`GET /api/texts`): never a message. */
    suspend fun textsState(): ApiResult<JsonObject> = probe(PhoneTexts.PATH)

    /** This phone's answer to a `texts_request` (`POST /api/phone/texts`). */
    suspend fun textsAnswer(json: String): ApiResult<Unit> = postJson(PhoneTexts.ANSWER_PATH, json)

    suspend fun phoneResult(id: String, ok: Boolean, receipt: String, why: String): ApiResult<Unit> =
        postJson(Handsfree.RESULT_PATH, Handsfree.resultBody(id, ok, receipt, why))


    /**
     * "Train my voice": sends the owner's recorded clips to the desktop.
     *
     * A 202 means **a card was raised**, not that anything was learned - the
     * desktop enrols the voice only once that card is approved, and throws
     * the clips away either way. So this never reports "trained"; re-read
     * [voiceStatus] for that.
     *
     * A refusal the desktop explains (400 a bad clip, 409 a card already
     * waiting, 503 not installed) comes back as `Ok` with [VoiceTrainingReply.error]
     * set, because those sentences are written for the owner and are the
     * most useful thing to show. 401/403/404 stay failures: a bad token and
     * "this desktop has no such route" are not the desktop's words to relay.
     *
     * Uses the general [client]: a few megabytes over Tailscale is not a
     * short call. Nothing here is logged - the body is the owner's voice.
     */
    suspend fun enrollVoice(clips: List<ByteArray>, mic: String? = null): ApiResult<VoiceTrainingReply> =
        postTraining(enrollRequestBody(clips, mic = mic))

    /**
     * "Clear previous voice training" (2026-10-19): ONE more mode on the
     * SAME route and the SAME answer mapper as [enrollVoice] - no new route.
     * A 202 means a card was raised and nothing is deleted until it is
     * approved; a 200 with `cleared: false` means nothing was saved (no card);
     * a 409 means another voice card already waits. Those sentences are the
     * PC's own and are shown as they are - this never reports "cleared".
     */
    suspend fun clearVoiceTraining(): ApiResult<VoiceTrainingReply> =
        postTraining(com.jarvis.client.voice.VoiceTraining.CLEAR_BODY)

    /**
     * Proposes a new bar for the owner's voice on [mic] - the PC raises an
     * approval card and changes nothing until it is approved. The same
     * route and answer shape as [enrollVoice].
     */
    suspend fun proposeVoiceThreshold(value: Double, mic: String): ApiResult<VoiceTrainingReply> =
        postTraining(thresholdRequestBody(value, mic))

    /**
     * The "someone else" check: another person's clips, scored against the
     * owner's print on the PC and thrown away. Changes nothing, raises no
     * card. **Only after [VoiceTrainingState.calibrate]** - see its doc for
     * why an older PC must never be sent this.
     */
    suspend fun calibrateVoice(clips: List<ByteArray>, mic: String): ApiResult<VoiceCalibration> =
        withContext(Dispatchers.IO) {
            val target = url("/api/voice/enroll") ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = enrollRequestBody(clips, mic = mic, mode = "calibrate")
                .toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                client.newCall(req).execute().use {
                    when (it.code) {
                        401, 403, 404 -> ApiResult.Failed(errorFor(it))
                        else -> {
                            val text = it.body?.string().orEmpty()
                            val reply = runCatching {
                                JarvisJson.decodeFromString(VoiceCalibration.serializer(), text)
                            }.getOrNull()
                            when {
                                reply != null && (it.isSuccessful || reply.error.isNotBlank()) ->
                                    ApiResult.Ok(reply)
                                it.code == 503 -> ApiResult.Failed(ApiError.NotAvailable)
                                else -> ApiResult.Failed(ApiError.Server(it.code, ""))
                            }
                        }
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    private suspend fun postTraining(json: String): ApiResult<VoiceTrainingReply> =
        withContext(Dispatchers.IO) {
            val target = url("/api/voice/enroll") ?: return@withContext ApiResult.Failed(
                noAddress(),
            )
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                client.newCall(req).execute().use {
                    when (it.code) {
                        401, 403, 404 -> ApiResult.Failed(errorFor(it))
                        else -> {
                            val text = it.body?.string().orEmpty()
                            val reply = runCatching {
                                JarvisJson.decodeFromString(VoiceTrainingReply.serializer(), text)
                            }.getOrNull()
                            when {
                                reply != null && (it.isSuccessful || reply.error.isNotBlank()) ->
                                    ApiResult.Ok(reply)
                                it.isSuccessful ->
                                    ApiResult.Failed(ApiError.Malformed("unreadable training reply"))
                                it.code == 503 -> ApiResult.Failed(ApiError.NotAvailable)
                                else -> ApiResult.Failed(ApiError.Server(it.code, ""))
                            }
                        }
                    }
                }
            }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
        }

    // ------------------------------------------------------------- chat ----

    /**
     * Streams the reply as a chunked HTTP body — or as SSE; see
     * [ChatChunkParser]'s own doc for why both are real. The returned [Call]
     * is the interrupt: cancel it and generation stops.
     *
     * The body was `{"message": "<text>"}` here, and that was wrong - not a
     * simplification of the real shape, a different, unread one.
     * `jarvis-desktop/src-tauri/src/commands.rs:777-784` names the actual
     * contract, established against the real backend rather than guessed:
     * `jarvis_hud.py`'s `_build_payload` forwards only
     * `model / messages / stream / temperature / max_tokens` upstream, in the
     * OpenAI shape `/v1/chat/completions` expects. A bare `message` key is
     * not one of those, so the backend had nothing to read it as.
     *
     * `has_image` is true only with a [picture] - a photo the owner picked,
     * sent only while the PC's second-card Pictures feature works (see
     * [ChatPicture]). `auto` mirrors the desktop's own `true` - matched
     * rather than guessed, because the desktop side is the one already
     * confirmed against the backend.
     *
     * [history] is the conversation so far - earlier questions and the
     * answers to them, already trimmed to fit - sent ahead of [asking] so a
     * follow-up is understood. Only one user turn used to go, and every
     * follow-up started from nothing. See [ChatHistory] for what is kept,
     * how much, and why.
     *
     * [asking] is the new question's user message(s), each with where it
     * came from ([ChatHistory.asking]), and [conversationId] the chat it
     * belongs to - both for the PC's chat history (docs/JARVIS-API.md
     * section 18, 2026-09-24).
     */
    fun chatCall(
        asking: List<ChatHistory.UserTurn>,
        history: List<ChatHistory.Exchange> = emptyList(),
        picture: String? = null,
        conversationId: String? = null,
        interrupted: String? = null,
        temporary: Boolean = false,
        /** See [ChatHistory.requestBody]'s own doc on `private`. */
        private: Boolean = false,
        /** See [ChatHistory.requestBody]'s own doc on this same parameter. */
        cloudYes: Boolean = false,
        live: Boolean = false,
        /** The look at the phone's own screen this question carries ([ScreenLook]). */
        screen: ScreenLook.Attach? = null,
        /**
         * The owner asked Atlas to think about THIS one question
         * ([Thinking.ONE_SHOT]). Sent as `"think": true` on this request and
         * no other; see [ChatHistory.requestBody]'s own doc on the field.
         */
        think: Boolean = false,
        /**
         * A document the owner attached to THIS question ([AttachFile]): it
         * rides inside the newest user message as one `attachment` object and
         * `has_file: true` beside `has_image`. No new route, no upload, no
         * permission - the bytes travel in this body and the PC reads them
         * within this turn only.
         */
        file: AttachFile.Ready? = null,
        /** The project this chat belongs to ([ChatProject]); its id, or null. */
        project: String? = null,
        /** See [ChatHistory.requestBody]'s own doc on `localAnswer`. */
        localAnswer: String? = null,
    ): Call? {
        val target = url("/api/chat") ?: return null
        val body = ChatHistory.requestBody(
            history, asking, picture, conversationId,
            interrupted = interrupted, temporary = temporary, private = private,
            cloudYes = cloudYes, live = live,
            screen = screen, think = think, file = file, project = project,
            localAnswer = localAnswer,
        )
            .toRequestBody("application/json".toMediaType())
        val req = Request.Builder().url(target).post(body).authed().build()
        return client.newCall(req)
    }

    // ----------------------------------------------------------- plumbing --

    private suspend fun <T> get(
        path: String,
        serializer: KSerializer<T>,
        unwrap: List<String> = emptyList(),
    ): ApiResult<T> = withContext(Dispatchers.IO) {
        val target = url(path) ?: return@withContext ApiResult.Failed(
            noAddress(),
        )
        val req = Request.Builder().url(target).get().authed().build()
        runCatching {
            shortCall.newCall(req).execute().use {
                if (!it.isSuccessful) return@use ApiResult.Failed(errorFor(it))
                val text = it.body?.string().orEmpty()
                parse(text, serializer, unwrap)
            }
        }.getOrElse { ApiResult.Failed(ApiError.Unreachable(it.readableMessage(), PlainErrors.networkKind(it))) }
    }

    private fun <T> parse(
        text: String,
        serializer: KSerializer<T>,
        unwrap: List<String>,
    ): ApiResult<T> = parseListBody(text, serializer, unwrap)

    private fun errorFor(resp: Response): ApiError = when (resp.code) {
        401, 403 -> ApiError.BadToken
        404 -> ApiError.NotFound
        // 503 is "that subsystem is not installed", which is a different
        // sentence from "the desktop is broken" and has a different remedy.
        // The voice routes answer it whenever the speech module is absent -
        // which is always, today - and it read as "The desktop answered 503."
        // `say` never reaches here; it needs the body and handles 503 itself.
        503 -> ApiError.NotAvailable
        else -> ApiError.Server(resp.code, resp.body?.string().orEmpty().take(200))
    }

    // ------------------------------------------------ app control (S1) ----

    /**
     * `POST /api/app-control/run` - the phone's half of app control (the PC's
     * route, backend/app-control.patch, is the gate): it carries the owner's
     * allow-list, ONE proposed step and the masked screenshot-free snapshot,
     * and the PC answers with a run id after raising ONE approval card.
     *
     * The RAW status and body are returned on purpose: a 202 is the card
     * waiting, a 409 is "switched off / not on the list / refused", a 400 is a
     * malformed plan, and a 404 means the PC's backend is older than this
     * screen. Each carries its own plain sentence, and the caller shows it -
     * this client never invents a reason.
     */
    suspend fun appControlRun(json: String): Pair<Int, JsonObject?> =
        appControlPost(AppControl.RUN_PATH, json)

    /**
     * `POST /api/app-control/step` - ask for the ONE approved step (with a
     * fresh masked snapshot), report `done`/`failed`, or stop. Raw status and
     * body for the same reason as [appControlRun]; a 404 with "no such route"
     * means an older PC, not a run that vanished.
     */
    suspend fun appControlStep(json: String): Pair<Int, JsonObject?> =
        appControlPost(AppControl.STEP_PATH, json)

    /**
     * `POST /api/phone/close` (backend jarvis_close_apps.py): one change to the
     * close list, a close to ask for, or the phone collecting and reporting a
     * job. Raw status and body; status 0 means nothing answered. Turning it on
     * and adding wait for a card, so this uses the long client.
     */
    suspend fun closeApps(json: String): Pair<Int, JsonObject?> =
        withContext(Dispatchers.IO) {
            val target = url(com.jarvis.client.net.CloseApps.PATH) ?: return@withContext 0 to null
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                cardCall.newCall(req).execute().use { resp ->
                    val obj = runCatching {
                        JarvisJson.parseToJsonElement(resp.body?.string().orEmpty()) as? JsonObject
                    }.getOrNull()
                    resp.code to obj
                }
            }.getOrElse { 0 to null }
        }

    /**
     * `POST /api/app-control/plan` - the owner's words and the phone's masked
     * screen go to the PC's local model, which proposes ONE step. Raw status
     * and body for the same reason as [appControlRun]; a 404 with "no such
     * route" means an older PC that cannot plan yet.
     */
    suspend fun appControlPlan(json: String): Pair<Int, JsonObject?> =
        appControlPost(AppControl.PLAN_PATH, json)

    /**
     * The one transport both app-control routes use. Status 0 means nothing
     * answered. Nothing about the body is logged: it carries the screen's
     * words and the typed text.
     */
    private suspend fun appControlPost(path: String, json: String): Pair<Int, JsonObject?> =
        withContext(Dispatchers.IO) {
            val target = url(path) ?: return@withContext 0 to null
            val body = json.toRequestBody("application/json".toMediaType())
            val req = Request.Builder().url(target).post(body).authed().build()
            runCatching {
                shortCall.newCall(req).execute().use { resp ->
                    val text = resp.body?.string().orEmpty()
                    val obj = runCatching {
                        JarvisJson.parseToJsonElement(text) as? JsonObject
                    }.getOrNull()
                    resp.code to obj
                }
            }.getOrElse { 0 to null }
        }

    companion object {
        /** A request this big (characters, about bytes) that fails is an upload that did not finish. */
        const val UPLOAD_NOTE_BYTES = 200_000

        const val UPLOAD_STALLED =
            "The recordings did not finish reaching your PC. Sending this much at once is not " +
                "getting through, though the link is up. Nothing was changed. Try again; if it " +
                "keeps happening, update Atlas on your PC so it can take the recordings in " +
                "smaller pieces."

        private const val TAG = "JarvisApi"

        /**
         * The keys each list route actually uses, read from `jarvis_hud.py`
         * rather than from the prose. Tried in order; if none is present the
         * parser falls back to the first array in the object, so a route that
         * renames its key degrades to working rather than to empty.
         */
        val PENDING_KEYS = listOf("pending", "items")
        val DIGEST_KEYS = listOf("digest", "items", "entries")
        val JOB_KEYS = listOf("jobs", "items")

        const val SOURCE_PUSH_TO_TALK = "push_to_talk"

        /** Dictation into a text box (2026-12-10): words only, never a chat turn. */
        const val SOURCE_DICTATE = "dictate"
        /** Dictation with "Tidy what I say" on. Sent only when the PC says `dictate.tidy`. */
        const val SOURCE_DICTATE_POLISHED = "dictate_polished"
        const val SOURCE_WAKE_WORD = "wake_word"

        /** An Atlas Live clip (docs/LIVE-DESIGN.md): no wake word, the voice checked first as ever. */
        const val SOURCE_LIVE = "live"

        /**
         * "Start working early" (2026-12-14): the Live clip so far, sent while
         * the phone waits to be sure the owner has finished. The PC makes its
         * words and KEEPS them; the answer carries no words and nothing is
         * answered. Sent only when Live's status says `limits.early_start`.
         */
        const val SOURCE_LIVE_DRAFT = "live_draft"

        /** Atlas Live's one route: GET the session, POST start/stop/extend/resume/mute/unmute. */
        const val LIVE_PATH = "/api/voice/live"

        /** Interrupting by talking: "should Atlas stop?", never transcribed (section 17). */
        const val SOURCE_BARGE_IN = "barge_in"

        /** Which microphone this app's clips come from - there is one voice training for all of them. */
        const val MIC_PHONE = "phone"

        const val TOKEN_HEADER = "X-Jarvis-Token"
        const val CLIENT_HEADER = "X-Jarvis-Client"

        /**
         * Strips anything OkHttp will not accept in a header value.
         *
         * This exists for ONE reason, and it is the standing rule "never log
         * the token". `Headers.Builder` validates every value and, on a bad
         * character, throws an `IllegalArgumentException` whose message is
         * `Unexpected char 0x0a at 12 in X-Jarvis-Token value: <the value>` -
         * OkHttp only withholds the value for headers it knows are sensitive,
         * and its list is `Authorization`, `Cookie`, `Proxy-Authorization`,
         * `Set-Cookie`. `X-Jarvis-Token` is not on it, and OkHttp has no way
         * to know that it should be. So the whole token went into the
         * exception message - which this app then logs with `Log.w` and, in
         * `ChatSession`, puts on screen as the error text.
         *
         * Not hypothetical: `setToken` trims the ends, so a pasted trailing
         * newline is handled, but a token pasted with a line break INSIDE it,
         * or one carrying a curly quote or a zero-width space from a chat app,
         * reaches here intact and trips exactly this.
         *
         * Stripping rather than throwing. The stripped token is wrong, so the
         * desktop answers 401 and the owner sees "The desktop refused that
         * token." - which is both true and the right next step (re-pair). A
         * thrown exception here would instead surface as a crash, on a code
         * path that runs for every single request.
         *
         * The kept range is the printable ASCII OkHttp allows in a value,
         * minus the space: a pairing token has no spaces in it, and keeping
         * them would let an invisible-looking one through.
         */
        fun headerSafe(token: String): String {
            val safe = token.filter { it.code in 0x21..0x7E }
            if (safe.length != token.length) {
                // The LENGTHS, never the value, and never the characters that
                // were removed - a token is short enough that naming its bad
                // characters narrows it.
                Log.w(
                    TAG,
                    "the stored token has characters that cannot go in an HTTP header; " +
                        "sending it without them (${token.length} -> ${safe.length} chars). " +
                        "The desktop will refuse this - re-pair to fix it.",
                )
            }
            return safe
        }

        /**
         * The server compares this against the literal string "hud" for a
         * request with no Origin, and does it *before* it checks the token — so
         * a token-only native client is answered 403 by a check that, for us,
         * proves nothing. Sent to get past it, never relied on.
         */
        const val CLIENT_VALUE = "hud"

        /**
         * `X-Jarvis-Surface: phone` (2026-10-31, the owner's requirement that
         * Atlas knows which app he is talking from). Additive to
         * [CLIENT_HEADER], which the server's origin check still reads; this
         * one is not authentication and is never logged. The desktop sends
         * `desktop` from its Rust `jarvis_headers` and its HUD page; a request
         * with no header at all is "unknown" and behaves exactly as before.
         */
        const val SURFACE_HEADER = "X-Jarvis-Surface"

        /** The Android app's value for [SURFACE_HEADER]. */
        const val SURFACE_VALUE = "phone"

        /**
         * `X-Jarvis-Device` (2026-11-15, the owner's "be more phone specific in
         * the answers"): this phone's own facts as `key=value` pairs, built once
         * by [DeviceFacts]. [SURFACE_HEADER] says *a phone* is asking; this says
         * *which* phone, so the PC can name it and size the answer to it. It is
         * a description of a handset, never a credential, and absent entirely
         * until [DeviceFacts.initialise] has run.
         */
        const val DEVICE_HEADER = "X-Jarvis-Device"

        /** `X-Jarvis-Face` (2026-12-24): this phone's own face settings, [DeviceFacts.face]. */
        const val FACE_HEADER = "X-Jarvis-Face"

        /** JSON-quotes and escapes, so a message body cannot break out of its field. */
        fun quote(s: String): String = JarvisJson.encodeToString(String.serializer(), s)
    }
}

/**
 * A transport failure's own sentence, never the platform's
 * ([PlainErrors.networkSays]). Every call above hands this to
 * [ApiError.Unreachable] as its `detail`, so it is what sits behind the
 * notice's "Details" - and OkHttp's own message, which names the address it
 * dialled and both ports ("failed to connect to <host>/100.64.0.7 (port
 * 4719) from /100.124.30.77 (port 42892) after 10000ms"), never reaches a
 * screen at all. The failure's kind still travels beside it
 * ([PlainErrors.networkKind], the second argument every call passes), which is
 * what a bug report actually needs.
 */
private fun Throwable.readableMessage(): String = PlainErrors.networkSays(this)
