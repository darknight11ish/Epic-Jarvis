package com.jarvis.client

import com.jarvis.client.net.ApiError
import com.jarvis.client.net.AsksFirst
import com.jarvis.client.net.JarvisJson
import com.jarvis.client.net.PendingItem
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Mind's "What asks first" (the owner's decisions of 2026-09-26), read from
 * what the PC REALLY answers.
 *
 * `contract/asks-first-cases.json` is the real `GET /api/asks_first` answer
 * (jarvis_asks_first.view()), written by tools/gen_asks_first_cases.py -
 * byte for byte the file the desktop builds against.
 */
class AsksFirstTest {

    private val doc: JsonObject = run {
        val text = requireNotNull(javaClass.classLoader?.getResource("contract/asks-first-cases.json")) {
            "contract/asks-first-cases.json is missing - run tools/gen_asks_first_cases.py"
        }.readText()
        JarvisJson.parseToJsonElement(text) as JsonObject
    }
    private val cases = doc["cases"]!!.jsonObject
    private val words = doc["words"]!!.jsonObject

    private fun view(case: String): AsksFirst.View =
        requireNotNull(AsksFirst.parse(cases[case]!!.jsonObject)) { "$case did not parse" }

    private fun word(key: String) = words[key]!!.jsonPrimitive.content

    private fun row(v: AsksFirst.View, id: String) = v.groups.flatMap { it.rows }.first { it.id == id }

    @Test
    fun `the words are the PC's own`() {
        assertEquals(word("title"), AsksFirst.TITLE)
        assertEquals(word("detail"), AsksFirst.DETAIL)
        assertEquals(word("missing"), AsksFirst.MISSING)
        assertEquals(word("switch_label"), AsksFirst.SWITCH_LABEL)
        assertEquals(word("waiting"), AsksFirst.WAITING)
        assertEquals(word("phone_loosen"), AsksFirst.PHONE_LOOSEN)
        assertEquals(word("lights_label"), AsksFirst.LIGHTS_LABEL)
        assertEquals(word("lights_detail"), AsksFirst.LIGHTS_DETAIL)
        assertEquals(word("lights_waiting"), AsksFirst.LIGHTS_WAITING)
        assertEquals(doc["switchable"]!!.jsonArray.map { it.jsonPrimitive.content }, AsksFirst.SWITCHABLE)
    }

    @Test
    fun `every real view is read, every group and row in the PC's order`() {
        for (name in cases.keys) {
            val v = view(name)
            val raw = cases[name]!!.jsonObject["groups"]!!.jsonArray
            assertEquals(name, raw.map { it.jsonObject["title"]!!.jsonPrimitive.content }, v.groups.map { it.title })
            assertEquals(
                name,
                raw.flatMap { g -> g.jsonObject["rows"]!!.jsonArray.map { it.jsonObject["id"]!!.jsonPrimitive.content } },
                v.groups.flatMap { g -> g.rows.map { it.id } },
            )
            assertTrue(name, v.groups.flatMap { it.rows }.filter { it.switch != null }.all { it.action in AsksFirst.SWITCHABLE })
        }
    }

    @Test
    fun `the phone makes things stricter and never looser`() {
        val phone = view("phone_shipped")
        assertFalse(phone.canLoosen)
        val cal = row(phone, "calendar_read")
        val sw = requireNotNull(AsksFirst.switchView(cal, phone))
        assertFalse("shipped: it goes ahead without asking", sw.checked)
        assertTrue("turning it ON (stricter) is offered", sw.enabled)
        val strict = view("pc_stricter_lights_on")
        val cal2 = requireNotNull(AsksFirst.switchView(row(strict, "calendar_read"), strict))
        assertTrue(cal2.checked)
        assertFalse("once it asks, the phone cannot turn it off", cal2.enabled)
        assertTrue(AsksFirst.stricterBody("calendar_read")!!.contains("\"ask\":true"))
        assertNull("nothing off the list is ever sent", AsksFirst.stricterBody("send_email"))
        assertNull("sending email has no switch", AsksFirst.switchView(row(phone, "send_email"), phone))
        val note = row(view("phone_cards_waiting"), "calendar_read").note
        assertTrue("the row says where to loosen it", note.contains(AsksFirst.PHONE_LOOSEN))
    }

    @Test
    fun `a waiting card and the lights setting`() {
        val v = view("phone_cards_waiting")
        val sw = requireNotNull(AsksFirst.switchView(row(v, "calendar_read"), v))
        assertTrue(sw.checked)
        assertEquals(listOf(AsksFirst.WAITING), sw.lines)
        val lights = AsksFirst.lightsView(v.lights, live = true)
        assertTrue(lights.checked)
        assertEquals(listOf(AsksFirst.LIGHTS_WAITING), lights.lines)
        val off = AsksFirst.lightsView(view("pc_shipped").lights, live = false)
        assertFalse("ON is held on a stale link", off.canChange)
        val on = AsksFirst.lightsView(view("pc_stricter_lights_on").lights, live = false)
        assertTrue("OFF is never held", on.canChange)
        assertEquals("{\"enabled\":false}", AsksFirst.lightsBody(false))
    }

    @Test
    fun `a loosening card cannot be approved on the phone`() {
        val card = PendingItem(id = "r1", action = AsksFirst.LOOSEN_ACTION)
        assertTrue(card.alwaysChecked)
        assertFalse(PendingItem(id = "r2", action = "send_email").alwaysChecked)
        assertTrue(AsksFirst.APPROVE_ON_PC.contains("Deny still works"))
    }

    @Test
    fun `Lockdown - the PC's words, on from the phone, never off`() {
        assertEquals(word("lockdown_action"), AsksFirst.LOCKDOWN_ACTION)
        assertEquals(word("lockdown_label"), AsksFirst.LOCKDOWN_LABEL)
        assertEquals(word("lockdown_detail"), AsksFirst.LOCKDOWN_DETAIL)
        assertEquals(word("lockdown_on_says"), AsksFirst.LOCKDOWN_ON_SAYS)
        assertEquals(word("lockdown_off_says"), AsksFirst.LOCKDOWN_OFF_SAYS)
        assertEquals(word("lockdown_on_label"), AsksFirst.LOCKDOWN_ON_LABEL)
        assertEquals(word("lockdown_pc_only"), AsksFirst.LOCKDOWN_PC_ONLY)
        assertEquals(word("lockdown_waiting"), AsksFirst.LOCKDOWN_WAITING)
        val off = AsksFirst.lockdownView(view("phone_shipped").lockdown)
        assertTrue(off.show)
        assertFalse(off.on)
        assertTrue("off: the phone may turn it on", off.canTurnOn)
        assertEquals(listOf(AsksFirst.LOCKDOWN_OFF_SAYS), off.lines)
        val on = AsksFirst.lockdownView(view("phone_lockdown_on").lockdown)
        assertTrue(on.on)
        assertFalse("on: the phone can never turn it off", on.canTurnOn)
        assertEquals(AsksFirst.LOCKDOWN_ON_SAYS, on.lines.first())
        assertTrue(on.lines.contains(AsksFirst.LOCKDOWN_PC_ONLY))
        val waiting = AsksFirst.lockdownView(view("pc_lockdown_off_card_waiting").lockdown)
        assertTrue(waiting.lines.contains(AsksFirst.LOCKDOWN_WAITING))
        assertEquals("{\"action\":\"lockdown\",\"ask\":true}", AsksFirst.lockdownBody())
        // While it is on, a read asks first and the phone's switch cannot loosen it.
        val cal = row(view("phone_lockdown_on"), "calendar_read")
        assertEquals("Asks you first, every time", cal.says)
        assertEquals(AsksFirst.lockdownView(null), AsksFirst.LockdownView(false, false, emptyList(), false))
        assertEquals(true, AsksFirst.lockdownFrom(buildJsonObject { put("on", true) }))
        assertEquals(false, AsksFirst.lockdownFrom(buildJsonObject { put("on", false) }))
        assertNull(AsksFirst.lockdownFrom(null))
        assertNull(AsksFirst.lockdownFrom(buildJsonObject { put("on", "yes") }))
    }


    @Test
    fun `the switchable tools are read-only on the phone, in the PC's own groups and labels`() {
        val v = view("phone_shipped")
        val t = requireNotNull(v.tools) { "the phone's real view gained no tools payload" }
        val raw = cases["phone_shipped"]!!.jsonObject["tools"]!!.jsonObject
        assertEquals(word("tools_label"), t.label)
        assertEquals(word("tools_detail"), t.detail)
        assertEquals(word("tools_pc_only"), AsksFirst.TOOLS_PC_ONLY)
        assertFalse("the phone cannot enable tools - the PC is where they change", t.canEnable)
        val rawItems = raw["items"]!!.jsonArray.map { it.jsonObject }
        val rawIds = rawItems.map { it["id"]!!.jsonPrimitive.content }
        // 67 at 2026-11-10 (62 at 2026-11-09, 60 at 2026-11-05): the seven
        // on-demand GitHub tools, hands-free's send_text_message, the four
        // pack-manager tools and the approval-policy tool's own row all joined
        // the switchable list (48 since the owner's decision of 2026-11-04:
        // every tool the AI model can be offered is a switch, raw Tier C set and
        // everyday helpers included; 21 before that), wave 16's read-only PR
        // cockpit, carded merge and carded fix-and-push are the 63rd, 64th and
        // 65th, and wave 16E's local review packet and record check are the
        // 66th and 67th; the plan store's eight typed tools (2026-11-20, PM2)
        // are the 76th to the 83rd; cancel_scheduled was the 84th (2026-11-24,
        // the scheduling batch), and the three vault tools (2026-11-30, PR-N1:
        // vault_read, vault_write, vault_delete) are the 85th to the 87th.
        // quiz_me (2026-12-02, "quiz me" in chat and Atlas Live) is the 91st; send_message (2026-12-10) is the 92nd.
        // The phone still shows them read-only.
        // web_archive (2026-12-21) is the 93rd; calendar_write (2026-12-26) the 94th.
        // show_visual (2026-12-26, picture cards in chat) is the 95th.
        assertEquals("95 one-tool switches", 95, rawIds.size)
        for (id in listOf("shell_exec", "control_computer", "browser_control",
                "read_web_page", "connect_account", "rea_investigate", "android_app",
                "calculator", "propose_plan", "web_search",
                "github_list", "github_read_file", "github_ci_status",
                "github_comment", "github_open_issue", "github_rerun_workflow",
                "github_create_repo", "github_pr_scan", "github_merge_pr",
                "github_fix_and_push", "review_changes", "check_records")) {
            assertTrue("$id is switchable in the app since 2026-11-04", rawIds.contains(id))
        }
        for (id in listOf("approve_web_search_for_conversation", "stop_web_search_approval",
                "run_data_script", "product_check")) {
            assertFalse("$id has no switch of its own (its own switch decides it)",
                rawIds.contains(id))
        }
        assertEquals("every tool, in the PC's own order",
            rawIds, t.groups.flatMap { g -> g.rows.map { it.id } })
        assertEquals("the PC's seven group titles, in order",
            raw["groups"]!!.jsonArray.map { it.jsonObject["title"]!!.jsonPrimitive.content },
            t.groups.map { it.title })
        assertEquals("a label is the backend's human label, not the id",
            rawItems.first()["title"]!!.jsonPrimitive.content,
            t.groups.first().rows.first().title)
        val first = t.groups.first().rows.first()
        assertTrue(AsksFirst.toolState(first) == AsksFirst.TOOLS_OFF ||
            AsksFirst.toolState(first) == AsksFirst.TOOLS_ON ||
            AsksFirst.toolState(first) == AsksFirst.WAITING)
        // The same payload from the PC says the PC may change them.
        val pc = requireNotNull(view("pc_shipped").tools)
        assertTrue("from the PC the same payload is switchable", pc.canEnable)
    }

    @Test
    fun `the vault organizer is its own row and the not-a-switch note says what is left out`() {
        val t = requireNotNull(view("phone_shipped").tools)
        val vault = requireNotNull(t.vault) { "the vault organizer's own switch is missing" }
        assertEquals("Organize an Obsidian vault", vault.title)
        assertTrue("its own words explain what it does", vault.what.contains("tidy-up"))
        assertTrue("its state is in words", AsksFirst.vaultState(vault).isNotEmpty())
        val no = requireNotNull(t.notSwitchable) { "the not-a-switch list is missing" }
        assertEquals("7 tools have no switch of their own", 7, no.labels.size)
        assertTrue("... and full GitHub mode is one of them, with its own label",
            no.labels.any { it.first == AsksFirst.GITHUB_MODE }
                && no.labels.first { it.first == AsksFirst.GITHUB_MODE }.second
                    .contains("Full GitHub mode"))
        assertTrue("the note names the real switch for the sandbox", no.why.contains("Data sandbox"))
        assertTrue("... and says the web-search two ride with web search",
            no.why.contains("Web search"))
        assertTrue("... and names the product check's own settings-file line",
            no.why.contains("[product_check] enabled"))
        assertTrue("... and says cloud escalation rides with the settings card and its roof is the Presets row",
            no.why.contains("cloud escalation") &&
                no.why.contains("Presets menu's Cloud row"))
        assertEquals("the phone shows the PC's own sentence",
            word("tools_pc_only"), AsksFirst.TOOLS_PC_ONLY)
    }

    @Test
    fun `the phone's plate draws the tools read-only and writes nothing but the mode's OFF`() {
        val plate = java.io.File(
            "src/main/java/com/jarvis/client/ui/screens/AsksFirstPlate.kt"
        ).readText()
        assertTrue("no tool section drawn", plate.contains("v.tools?.let"))
        assertTrue("no plain PC-only sentence", plate.contains("AsksFirst.TOOLS_PC_ONLY"))
        assertTrue("no vault organizer row", plate.contains("t.vault?.let"))
        assertTrue("no not-a-switch note", plate.contains("AsksFirst.TOOLS_NOT_SWITCHABLE_TITLE"))
        val block = plate.substringAfter("v.tools?.let").substringBefore("(if (busy)")
        assertFalse("a switch was drawn inside the read-only tools block", block.contains("SwitchRow("))
        // FULL GITHUB MODE (2026-11-25) is the ONE write in this block: its OFF.
        // The mode's ON is never offered here, so the row can only take away.
        assertTrue("no GitHub mode row", block.contains("t.githubMode?.let"))
        assertTrue("no OFF control for the mode", block.contains("AsksFirst.GITHUB_MODE_OFF_LABEL"))
        val modeBlock = block.substringAfter("t.githubMode?.let").substringBefore("t.groups.forEach")
        assertTrue("the mode's OFF must be the one write",
            modeBlock.contains("JarvisRuntime.turnOffGithubMode"))
        assertFalse("the mode must never offer ON",
            modeBlock.contains("turnOnGithubMode") || modeBlock.contains("GITHUB_MODE_ON_LABEL"))
        assertTrue("the mode's words are the PC's own, never typed here",
            modeBlock.contains("AsksFirst.githubModeView"))
        val rest = block.replace(modeBlock, "")
        for (banned in listOf("JarvisRuntime.makeAskFirst", "JarvisRuntime.setLightsWithoutCard",
                              "JarvisRuntime.enableTool", "JarvisRuntime.setTool")) {
            assertFalse("the tools block must not write: $banned", rest.contains(banned))
        }
    }

    @Test
    fun `FULL GITHUB MODE is read, drawn read-only, and only OFF is offered`() {
        // The real answer the phone gets, with ONE key added by hand: the PC's
        // own `github_mode` object, the five-key contract (the object's name
        // plus on, can_enable, effect and where). The backend lane owns the
        // generated fixture, so this payload is built here, never regenerated.
        val mode = buildJsonObject {
            put("on", true)
            put("can_enable", false)
            put("effect", AsksFirst.GITHUB_MODE_EFFECT)
            put("where", AsksFirst.GITHUB_MODE_WHERE)
        }
        val root = cases["phone_shipped"]!!.jsonObject
        val realTools = root["tools"]!!.jsonObject
        val withMode = JsonObject(root + ("tools" to JsonObject(realTools + ("github_mode" to mode))))
        val t = requireNotNull(AsksFirst.parse(withMode)?.tools) { "the patched view did not parse" }
        val gm = requireNotNull(t.githubMode) { "the PC's github_mode object was not read" }
        assertTrue("the mode is on, as the PC says", gm.on)
        assertFalse("the phone may not turn it on", gm.canEnable)
        assertEquals(AsksFirst.GITHUB_MODE_EFFECT, gm.effect)
        assertEquals(AsksFirst.GITHUB_MODE_WHERE, gm.where)
        val mv = AsksFirst.githubModeView(gm)
        assertTrue("the row is drawn", mv.show)
        assertTrue("it carries the PC's effect", mv.lines.contains(gm.effect))
        assertTrue("it carries the PC's where", mv.lines.contains(gm.where))
        assertTrue("while it is on, OFF is offered", mv.canTurnOff)
        assertEquals(AsksFirst.GITHUB_MODE_ON, mv.state)
        // The one body the phone sends is OFF, it is the tools route, and it
        // names the mode the PC offered.
        assertEquals("/api/asks_first/tools", AsksFirst.TOOLS_PATH)
        assertEquals("""{"tool":"github_mode","enabled":false}""", AsksFirst.githubModeOffBody())
        assertFalse("the phone never sends ON",
            AsksFirst.githubModeOffBody().contains("\"enabled\":true"))
        // Off: the row says so truthfully and offers no control at all.
        val off = AsksFirst.githubModeView(gm.copy(on = false))
        assertTrue("off is still a row", off.show)
        assertFalse("nothing to turn off", off.canTurnOff)
        assertEquals(AsksFirst.GITHUB_MODE_OFF, off.state)
        // A PC older than the mode sends no object: no row, no control, and no
        // invented default. Built by REMOVING the key from the same real answer,
        // because the generated fixture now carries it (2026-11-25).
        val olderRoot = JsonObject(
            root + ("tools" to JsonObject(realTools.filterKeys { it != "github_mode" })))
        val older = requireNotNull(AsksFirst.parse(olderRoot)?.tools)
        assertNull("an older PC sends no github_mode", older.githubMode)
        val none = AsksFirst.githubModeView(older.githubMode)
        assertFalse("nothing is drawn", none.show)
        assertFalse("and no control is offered", none.canTurnOff)
        assertTrue("and no line is made up", none.lines.isEmpty())
        // A half-updated PC that sends the object without the two word keys
        // falls back to this app's own copy of the contract, never to a blank.
        val bare = buildJsonObject { put("on", false); put("can_enable", false) }
        val bareView = JsonObject(root + ("tools" to JsonObject(realTools + ("github_mode" to bare))))
        val bareMode = requireNotNull(
            AsksFirst.parse(bareView)?.tools?.githubMode,
        ) { "a mode object with no words was not read" }
        assertEquals(AsksFirst.GITHUB_MODE_EFFECT, bareMode.effect)
        assertEquals(AsksFirst.GITHUB_MODE_WHERE, bareMode.where)
    }

    @Test
    fun `reading a website you named - three choices, the looser two one card from the phone too`() {
        assertEquals(word("browser_action"), AsksFirst.BROWSER_ACTION)
        assertEquals(words["browser_modes"]!!.jsonArray.map { it.jsonPrimitive.content }, AsksFirst.BROWSER_MODES)
        assertEquals(word("browser_card"), AsksFirst.BROWSER_CARD)
        assertEquals(word("browser_locked"), AsksFirst.BROWSER_LOCKED)
        for (name in cases.keys) {
            val b = view(name).browser
            if (cases[name]!!.jsonObject["browser"] == null) continue
            requireNotNull(b) { "$name: the browser block did not parse" }
            assertEquals(name, AsksFirst.BROWSER_MODES, b.choices.map { it.id })
            assertTrue(name, b.choices.all { it.label.isNotEmpty() && it.pros.isNotEmpty() && it.cons.isNotEmpty() })
            val bv = AsksFirst.browserView(b)
            assertTrue(name, bv.show)
            assertTrue(name, (if (b.canLoosen) AsksFirst.BROWSER_CARD else AsksFirst.BROWSER_LOCKED) in bv.lines)
            assertTrue("$name: the current choice is never a button", bv.offers.none { it.id == b.mode && b.waiting.isEmpty() })
            if (!b.canLoosen) assertTrue("$name: Lockdown shuts the looser two", bv.offers.all { it.id == "ask" })
        }
        // A phone with Lockdown off is offered the looser two (the owner's pick, 2026-12-20).
        val open = AsksFirst.Browser("ask", false, "l", "d", "", listOf(
            AsksFirst.BrowserChoice("ask", "Always ask", "p", "c"),
            AsksFirst.BrowserChoice("app", "In the app", "p", "c"),
            AsksFirst.BrowserChoice("file", "File", "p", "c")), "", "", "", canLoosen = true)
        assertEquals(listOf("app", "file"), AsksFirst.browserView(open).offers.map { it.id })
        assertTrue(AsksFirst.browserView(open.copy(waiting = "Waiting")).offers.none { it.id != "ask" })
        assertEquals(listOf("ask"), AsksFirst.browserView(open.copy(mode = "app", canLoosen = false)).offers.map { it.id })
        val body = JarvisJson.parseToJsonElement(AsksFirst.browserAskBody()).jsonObject
        assertEquals(AsksFirst.BROWSER_ACTION, body["action"]!!.jsonPrimitive.content)
        assertEquals("ask", body["mode"]!!.jsonPrimitive.content)
        for (mode in AsksFirst.BROWSER_MODES) {
            val m = JarvisJson.parseToJsonElement(AsksFirst.browserModeBody(mode)!!).jsonObject
            assertEquals(mode, m["mode"]!!.jsonPrimitive.content)
        }
        assertEquals(null, AsksFirst.browserModeBody("always"))
        val plate = java.io.File("src/main/java/com/jarvis/client/ui/screens/AsksFirstPlate.kt").readText()
        assertTrue(plate.contains("JarvisRuntime.browserChoose"))
        // A looser choice is held on a stale link like every loosening.
        val runtime = java.io.File("src/main/java/com/jarvis/client/JarvisRuntime.kt").readText()
        val choose = runtime.substringAfter("suspend fun browserChoose(").substringBefore("\n    }\n")
        assertTrue("browserChoose checks the link first", choose.contains("actionBlocker()"))
    }

    @Test
    fun `app notes - three choices, auto one card from the phone too, Forget sent`() {
        assertEquals(word("app_notes_action"), AsksFirst.APP_NOTES_ACTION)
        assertEquals(words["app_notes_modes"]!!.jsonArray.map { it.jsonPrimitive.content }, AsksFirst.APP_NOTES_MODES)
        assertEquals(word("app_notes_card"), AsksFirst.APP_NOTES_CARD)
        assertEquals(word("app_notes_locked"), AsksFirst.APP_NOTES_LOCKED)
        for (name in cases.keys) {
            if (cases[name]!!.jsonObject["app_notes"] == null) continue
            val n = requireNotNull(view(name).appNotes) { "$name: the app-notes block did not parse" }
            assertEquals(name, AsksFirst.APP_NOTES_MODES, n.choices.map { it.id })
            val nv = AsksFirst.appNotesView(n)
            assertTrue(name, nv.show)
            assertTrue(name, (if (n.canLoosen) AsksFirst.APP_NOTES_CARD else AsksFirst.APP_NOTES_LOCKED) in nv.lines)
            if (!n.canLoosen) assertTrue("$name: Lockdown shuts auto", nv.offers.none { it.id == "auto" })
        }
        val choices = listOf(
            AsksFirst.BrowserChoice("offer", "Offer", "p", "c"),
            AsksFirst.BrowserChoice("auto", "Auto", "p", "c"),
            AsksFirst.BrowserChoice("off", "Off", "p", "c"))
        val open = AsksFirst.AppNotes("offer", "l", "d", "", choices, emptyList(), "", "", canLoosen = true)
        assertEquals(listOf("auto", "off"), AsksFirst.appNotesView(open).offers.map { it.id })
        assertEquals(listOf("off"), AsksFirst.appNotesView(open.copy(canLoosen = false)).offers.map { it.id })
        for (mode in AsksFirst.APP_NOTES_MODES) {
            val m = JarvisJson.parseToJsonElement(AsksFirst.appNotesModeBody(mode)!!).jsonObject
            assertEquals(AsksFirst.APP_NOTES_ACTION, m["action"]!!.jsonPrimitive.content)
            assertEquals(mode, m["mode"]!!.jsonPrimitive.content)
        }
        assertEquals(null, AsksFirst.appNotesModeBody("always"))
        val forget = JarvisJson.parseToJsonElement(AsksFirst.appNotesForgetBody("n_1")!!).jsonObject
        assertEquals("n_1", forget["forget"]!!.jsonPrimitive.content)
        assertEquals(null, AsksFirst.appNotesForgetBody("../x"))
        assertEquals(null, AsksFirst.appNotesForgetBody("a\"b"))
        val plate = java.io.File("src/main/java/com/jarvis/client/ui/screens/AsksFirstPlate.kt").readText()
        assertTrue(plate.contains("JarvisRuntime.appNotesChoose"))
        assertTrue("Forget asks first", plate.contains("AsksFirst.appNotesForgetAsk"))
        val runtime = java.io.File("src/main/java/com/jarvis/client/JarvisRuntime.kt").readText()
        val choose = runtime.substringAfter("suspend fun appNotesChoose(").substringBefore("\n    }\n")
        assertTrue("auto checks the link first", choose.contains("actionBlocker()"))
    }

    @Test
    fun `an older PC says so`() {
        assertNull(AsksFirst.parse(buildJsonObject { put("available", false) }))
        assertTrue(AsksFirst.missing(ApiError.NotFound))
        assertTrue(AsksFirst.missing(ApiError.NotAvailable))
    }

    @Test
    fun `the PC's level is read from the handshake or its event, and an unknown one asks more`() {
        fun level(name: String) = buildJsonObject { put("level", name) }
        assertEquals(true, AsksFirst.maximumFrom(level("maximum")))
        assertEquals(false, AsksFirst.maximumFrom(level("moderate")))
        assertEquals(false, AsksFirst.maximumFrom(level("minimal")))
        assertEquals(true, AsksFirst.maximumFrom(level("something newer")))
        assertNull(AsksFirst.maximumFrom(buildJsonObject {}))
        assertNull(AsksFirst.maximumFrom(null))
    }

    @Test
    fun `the security level is read, and only lowering waits for a live link`() {
        val now = requireNotNull(view("pc_level_maximum").level)
        assertEquals("maximum", now.level)
        assertEquals(AsksFirst.SECURITY_LEVELS, now.choices.map { it.id })
        assertEquals(listOf(true, true, false), now.choices.map { it.lower })
        assertEquals(listOf(true, true, false), now.choices.map { AsksFirst.levelCanPick(now, it, true) })
        assertEquals(listOf(false, false, false), now.choices.map { AsksFirst.levelCanPick(now, it, false) })
        val shipped = requireNotNull(view("pc_shipped").level)
        assertEquals(listOf(false, false, true), shipped.choices.map { AsksFirst.levelCanPick(shipped, it, false) })
        val waiting = requireNotNull(view("pc_level_lower_waiting").level)
        assertTrue(AsksFirst.levelLines(waiting).isNotEmpty())
        assertFalse(waiting.choices.any { AsksFirst.levelCanPick(waiting, it, true) })
        assertEquals("{\"action\":\"security_level\",\"level\":\"maximum\"}", AsksFirst.levelBody("maximum"))
        assertNull(AsksFirst.levelBody("off"))
    }
}
