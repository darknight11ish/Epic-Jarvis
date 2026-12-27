package com.jarvis.client.cloud

import com.jarvis.client.localai.LocalAiFlagStore
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** The free cloud backup's rules (cloud/PhoneCloud.kt), on a plain JVM. */
class PhoneCloudTest {

    private class MapFlags : LocalAiFlagStore {
        val values = mutableMapOf<String, Boolean>()
        override fun readBoolean(key: String, fallback: Boolean) = values[key] ?: fallback
        override fun writeBoolean(key: String, value: Boolean) { values[key] = value }
    }

    private val open = CloudState(enabled = true, pcLockdown = false, incognito = false, granted = true)

    private fun source(name: String) = File("src/main/java/com/jarvis/client/cloud/$name").readText()

    @Test
    fun offUntilTheOwnerTurnsItOnAndThePhoneAnswersFirstByDefault() {
        val s = PhoneCloudSettings(MapFlags())
        assertFalse(s.enabled)
        assertFalse(s.cloudFirst)
        assertFalse(s.firstAsked)
        s.setEnabled(true)
        assertTrue(s.enabled)
        s.setCloudFirst(true)
        assertTrue(s.cloudFirst)
        assertTrue(s.firstAsked)
    }

    @Test
    fun neverDeepSeekAndEveryRouteIsHttpsOnItsOwnHost() {
        assertEquals(listOf("groq", "cerebras", "openrouter"), CloudRoutes.ALL.map { it.id })
        for (r in CloudRoutes.ALL) {
            assertTrue(CloudNever.allowed(r))
            assertTrue(r.url.startsWith("https://${r.host}/"))
            assertFalse(r.host.contains("deepseek", ignoreCase = true))
        }
        val bad = CloudRoutes.GROQ.copy(id = "x", model = "deepseek-chat")
        assertFalse(CloudNever.allowed(bad))
        // GitHub Models was retired by GitHub on 2026-07-30.
        assertFalse(CloudRoutes.ALL.any { it.host.contains("github") })
    }

    @Test
    fun privateQuestionsStayOnThePhone() {
        assertEquals("email", CloudPrivacy.reason("Did Sam answer my email?"))
        assertEquals("passwords", CloudPrivacy.reason("what's my wifi password"))
        assertEquals("what Atlas remembers", CloudPrivacy.reason("What do you remember about my trip?"))
        assertEquals("files", CloudPrivacy.reason("summarise the PDF I saved"))
        assertEquals("an email address", CloudPrivacy.reason("write to bob@example.com"))
        assertEquals("a long number", CloudPrivacy.reason("is 4111 1111 1111 1111 valid"))
        assertEquals("your calendar", CloudPrivacy.reason("What's on my calendar tomorrow?"))
        assertNull(CloudPrivacy.reason("How long should I boil an egg?"))
        assertNull(CloudPrivacy.reason("What is the capital of Peru?"))
    }

    @Test
    fun theTopicsThePcKeepsStayOnThePhoneToo() {
        for (q in listOf(
            "I am pregnant, what should I eat?",
            "My boss keeps shouting at me",
            "I feel so lonely lately",
            "How do I cope with anxiety?",
            "I can't afford the rent this month",
            "I got fired yesterday",
            "Is ibuprofen ok with sertraline?",
            "I was arrested last year",
        )) {
            assertTrue(q, CloudPrivacy.reason(q) != null)
        }
        for (q in listOf("How does a heat pump work?", "What is technical debt?", "How long do cats live?")) {
            assertNull(q, CloudPrivacy.reason(q))
        }
    }

    @Test
    fun aRequestToKeepItHereIsObeyed() {
        for (q in listOf(
            "Don't use the cloud for this. Why is the sky blue?",
            "Keep this local: why is the sky blue?",
            "Why is the sky blue? No cloud please.",
            "Explain tides without using the cloud.",
            "Please don't send it to the cloud, explain tides",
        )) {
            assertTrue(q, CloudKeepLocal.asked(q))
            assertFalse(q, PhoneCloudPolicy.offer(true, true, false, false, q, true, false, false))
            val verdict = CloudPermit.check(CloudRoutes.GROQ, q, open)
            assertTrue(q, verdict is CloudPermit.Verdict.Refused)
        }
        for (q in listOf(
            "How do I use the cloud for backups?",
            "How do I build an app that works without the cloud?",
            "Why don't you use the cloud?",
            "Keep it simple.",
        )) {
            assertFalse(q, CloudKeepLocal.asked(q))
        }
    }

    @Test
    fun thePcsOfflineModeStopsTheFreeCloud() {
        val q = "How tall is Everest?"
        assertFalse(PhoneCloudPolicy.offer(true, true, false, false, q, true, false, false, pcOffline = true))
        assertTrue(
            CloudPermit.check(CloudRoutes.GROQ, q, open.copy(pcOffline = true)) is CloudPermit.Verdict.Refused,
        )
    }

    @Test
    fun theCardShowsEveryWordThatWouldBeSent() {
        val long = "Why is the sky blue? " + "and then some more words ".repeat(40) + "the very end"
        assertTrue(CloudWords.ask(long, CloudRoutes.GROQ).contains("the very end"))
    }

    @Test
    fun theCardIsOfferedOnlyWhenEveryRuleHolds() {
        val q = "How tall is Everest?"
        assertTrue(PhoneCloudPolicy.offer(true, true, false, false, q, true, false, false))
        assertFalse(PhoneCloudPolicy.offer(false, true, false, false, q, true, false, false))
        assertFalse(PhoneCloudPolicy.offer(true, false, false, false, q, true, false, false))
        assertFalse(PhoneCloudPolicy.offer(true, true, true, false, q, true, false, false))
        assertFalse(PhoneCloudPolicy.offer(true, true, false, true, q, true, false, false))
        assertFalse(PhoneCloudPolicy.offer(true, true, false, false, q, false, false, false))
        assertFalse(PhoneCloudPolicy.offer(true, true, false, false, "read my emails", true, false, false))
    }

    @Test
    fun onlyTheQuestionAndOneFixedLineAreSent() {
        val body = Json.parseToJsonElement(CloudRequest.body(CloudRoutes.GROQ, "Why is the sky blue?")).jsonObject
        assertEquals(setOf("model", "messages", "max_tokens", "temperature", "stream"), body.keys)
        val msgs = body["messages"] as JsonArray
        assertEquals(2, msgs.size)
        assertEquals(CloudRequest.SYSTEM, (msgs[0] as JsonObject)["content"]!!.jsonPrimitive.content)
        assertEquals("Why is the sky blue?", (msgs[1] as JsonObject)["content"]!!.jsonPrimitive.content)
        val long = "a".repeat(5_000)
        val cut = Json.parseToJsonElement(CloudRequest.body(CloudRoutes.GROQ, long)).jsonObject
        assertEquals(CloudRequest.MAX_QUESTION_CHARS, ((cut["messages"] as JsonArray)[1] as JsonObject)["content"]!!.jsonPrimitive.content.length)
    }

    @Test
    fun theReplyIsReadOrRefusedNeverGuessed() {
        assertEquals("Blue light scatters.", CloudRequest.parse("""{"choices":[{"message":{"role":"assistant","content":" Blue light scatters. "}}]}"""))
        assertNull(CloudRequest.parse("""{"choices":[]}"""))
        assertNull(CloudRequest.parse("""{"error":{"message":"nope"}}"""))
        assertNull(CloudRequest.parse("not json"))
    }

    @Test
    fun aSessionYesLastsTwoHoursAndOnceGrantsNothingLasting() {
        var now = 1_000L
        val g = CloudGrant { now }
        assertFalse(g.active)
        g.answer(CloudGrant.Answer.ONCE)
        assertFalse(g.active)
        g.answer(CloudGrant.Answer.SESSION)
        assertTrue(g.active)
        now += CloudGrant.SESSION_MILLIS - 1
        assertTrue(g.active)
        now += 1
        assertFalse(g.active)
        g.answer(CloudGrant.Answer.SESSION)
        g.end()
        assertFalse(g.active)
        g.answer(CloudGrant.Answer.SESSION)
        g.answer(CloudGrant.Answer.NO)
        assertFalse(g.active)
    }

    @Test
    fun servicesAreTriedInOrderAndRestAMinuteAfterTooMany() = runBlocking {
        var now = 0L
        val roster = CloudRoster { now }
        val tried = mutableListOf<String>()
        val backup = PhoneCloudBackup(roster, { true }, { open }) { permit ->
            val route = permit.route
            tried += route.id
            when (route.id) {
                "groq" -> CloudOutcome.TooMany
                "cerebras" -> CloudOutcome.KeyRefused
                else -> CloudOutcome.Answered("ok")
            }
        }
        val first = backup.answer("What is a lemur?")
        assertEquals(listOf("groq", "cerebras", "openrouter"), tried)
        assertTrue(first is PhoneCloudBackup.Result.Answered && first.route.id == "openrouter")
        tried.clear()
        backup.answer("What is a lemur?")
        assertEquals("groq rests, cerebras's key was refused", listOf("openrouter"), tried)
        now += CloudRoster.REST_MILLIS
        roster.keySaved("cerebras")
        tried.clear()
        backup.answer("What is a lemur?")
        assertEquals(listOf("groq", "cerebras", "openrouter"), tried)
    }

    @Test
    fun aServiceWithNoKeyIsNeverTriedAndAPrivateQuestionIsNeverSent() = runBlocking {
        val tried = mutableListOf<String>()
        val backup = PhoneCloudBackup(CloudRoster { 0L }, { it.id == "cerebras" }, { open }) { permit ->
            tried += permit.route.id; CloudOutcome.Failed("down")
        }
        val r = backup.answer("What is a lemur?")
        assertEquals(listOf("cerebras"), tried)
        assertEquals(PhoneCloudBackup.Result.NoAnswer(CloudWords.ALL_FAILED), r)
        tried.clear()
        val p = backup.answer("check my inbox")
        assertTrue(tried.isEmpty())
        assertEquals(PhoneCloudBackup.Result.NoAnswer(CloudWords.stays("email")), p)
        val none = PhoneCloudBackup(CloudRoster { 0L }, { false }, { open }) { CloudOutcome.Answered("x") }
        assertEquals(PhoneCloudBackup.Result.NoAnswer(CloudWords.NONE_READY), none.answer("hello there"))
    }

    @Test
    fun everyAnswerSaysWhereItCameFrom() {
        val line = CloudWords.answered(CloudRoutes.CEREBRAS)
        assertTrue(line.contains("Cerebras"))
        assertTrue(line.contains("Not private"))
        assertTrue(line.contains("PC can't be reached"))
    }

    @Test
    fun chatAndLiveCanTurnItOnAndOff() {
        assertEquals(CloudBackupCommand.Change.ON, CloudBackupCommand.command("Turn on the free cloud."))
        assertEquals(CloudBackupCommand.Change.OFF, CloudBackupCommand.command("turn off cloud backup"))
        assertEquals(CloudBackupCommand.Change.ASK, CloudBackupCommand.command("Is the free cloud on?"))
        assertNull(CloudBackupCommand.command("turn on the free cloud and tell me a joke"))
        assertNull(CloudBackupCommand.command(""))
    }

    @Test
    fun theKeyGoesOnlyToItsOwnServiceAndNothingOfAtlasGoesWithIt() {
        val client = source("PhoneCloudClient.kt")
        assertTrue(client.contains(".followRedirects(false)"))
        assertTrue(client.contains(".followSslRedirects(false)"))
        assertTrue(client.contains("addNetworkInterceptor(ownHostOnly)"))
        assertTrue(client.contains("url.scheme != \"https\""))
        for (word in listOf("TokenStore", "X-Jarvis-Client", "Log.", "println", "HttpLoggingInterceptor")) {
            assertFalse("PhoneCloudClient must contain no $word", client.contains(word))
        }
        val store = source("CloudKeyStore.kt")
        assertTrue(store.contains("AndroidKeyStore"))
        assertTrue(store.contains("AES/GCM/NoPadding"))
        assertFalse(store.contains("Log."))
    }

    @Test
    fun theRuntimeAsksBeforeEverySendAndSendsNoHistory() {
        val runtime = File("src/main/java/com/jarvis/client/JarvisRuntime.kt").readText()
        val start = runtime.indexOf("private fun cloudMayOffer")
        val end = runtime.indexOf("/** Frees the fallback's model")
        val cloud = runtime.substring(start, end)
        // The only send is PhoneCloudAndroid.answer(app, question, ...): the question alone,
        // with the Incognito and offline-mode readings the one check needs.
        assertEquals(1, Regex("PhoneCloudAndroid\\.answer\\(").findAll(cloud).count())
        assertTrue(cloud.contains("PhoneCloudAndroid.answer(app, question, chat.temporary.value, settings.pcOfflineSeen)"))
        assertFalse(cloud.contains("history"))
        assertFalse(cloud.contains("KeyFacts"))
        // Without a session yes, the card goes up and nothing is sent.
        assertTrue(cloud.contains("if (cloud.sessionGranted)"))
        assertTrue(cloud.contains("cloud.showCard("))
    }

    @Test
    fun theOneCheckRefusesUnlessEverythingAllows() {
        val q = "How tall is Everest?"
        fun allowed(s: CloudState, question: String = q, route: CloudRoute = CloudRoutes.GROQ) =
            CloudPermit.check(route, question, s) is CloudPermit.Verdict.Allowed
        assertTrue(allowed(open))
        assertFalse(allowed(open.copy(enabled = false)))
        assertFalse(allowed(open.copy(pcLockdown = true)))
        assertFalse(allowed(open.copy(incognito = true)))
        assertFalse(allowed(open.copy(granted = false)))
        assertFalse(allowed(open, "check my inbox"))
        assertFalse("a made-up route", allowed(open, q, CloudRoutes.GROQ.copy(host = "example.com")))
        assertFalse(PhoneCloudPolicy.offer(true, true, false, false, q, true, true, false))
        assertFalse(PhoneCloudPolicy.offer(true, true, false, false, q, true, false, true))
    }

    @Test
    fun aRefusedCheckSendsNothing() = runBlocking {
        var sent = 0
        val backup = PhoneCloudBackup(CloudRoster { 0L }, { true }, { open.copy(pcLockdown = true) }) {
            sent++
            CloudOutcome.Answered("x")
        }
        assertEquals(PhoneCloudBackup.Result.NoAnswer(CloudWords.LOCKDOWN), backup.answer("What is a lemur?"))
        assertEquals(0, sent)
    }

    @Test
    fun sendOnceCoversOnlyThoseWordsAndOnlyOnce() {
        val g = CloudGrant { 0L }
        assertFalse(g.allows("a"))
        g.answer(CloudGrant.Answer.ONCE, "a")
        assertTrue(g.allows("a"))
        assertFalse(g.allows("b"))
        g.spend()
        assertFalse(g.allows("a"))
    }

    @Test
    fun aNameOrContactDetailIsAskedAboutEvenWithASessionYes() {
        val g = CloudGrant { 0L }
        g.answer(CloudGrant.Answer.SESSION)
        assertTrue(g.allows("why is the sky blue"))
        assertFalse(g.allows("why is my tenant Priya late"))
        assertFalse(g.allows("call 425-555-0142 back"))
        g.answer(CloudGrant.Answer.ONCE, "why is my tenant Priya late")
        assertTrue(g.allows("why is my tenant Priya late"))
        assertFalse(CloudPrivate.found("how do I read a CSV in Windows"))
        assertTrue(CloudPrivate.found("write to Dr. Patel"))
    }

    @Test
    fun aWordOnTheNeverSendListIsNeverSent() {
        val route = CloudRoutes.ALL.first()
        fun check(q: String, never: List<String>?) =
            CloudPermit.check(route, q, open.copy(neverSend = never))
        assertTrue(check("tell me about project falcon", listOf("Project Falcon")) is CloudPermit.Verdict.Refused)
        assertTrue(check("say the same thing", listOf("Sam")) is CloudPermit.Verdict.Allowed)
        assertTrue(check("why is the sky blue", null) is CloudPermit.Verdict.Refused)
    }

    @Test
    fun onlyAPermitReachesTheNetwork() {
        val client = source("PhoneCloudClient.kt")
        assertTrue(client.contains("suspend fun send(permit: CloudPermit)"))
        assertTrue(source("PhoneCloud.kt").contains("class CloudPermit private constructor("))
    }
}
