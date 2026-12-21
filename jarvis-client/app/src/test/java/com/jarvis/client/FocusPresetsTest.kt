package com.jarvis.client

import com.jarvis.client.net.ApiError
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.FocusPresets
import com.jarvis.client.net.JarvisJson
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * The focus-presets contract (net/FocusPresets.kt), against the REAL generated
 * fixture `backend/fixtures/work_presets.json` (tools/gen_work_presets.py from
 * backend/jarvis_presets.py - never hand-edited). The merged answer carries the
 * ten rows plus `hardware`/`questionnaire`/`recommendations`, and the saved
 * `chosen` id when the PC has one; this test reads that whole shape.
 *
 * The list is deliberately generic: the owner added a fifth preset
 * (general_uncensored), and Agentic+Vision's model may change after a
 * measurement, so the parser must not hardcode a count or a model; the fixture
 * test still pins the ten rows the screens actually draw.
 */
class FocusPresetsTest {

    private fun repoFile(rel: String): File {
        var dir: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        while (dir != null) {
            val f = File(dir, rel)
            if (f.isFile) return f
            dir = dir.parentFile
        }
        error("$rel not found above ${System.getProperty("user.dir")}")
    }

    private val fixture: JsonObject by lazy {
        JarvisJson.parseToJsonElement(
            repoFile("backend/fixtures/work_presets.json").readText(),
        ) as JsonObject
    }

    private val view: FocusPresets.View by lazy {
        requireNotNull(FocusPresets.parse(fixture)) { "the generated fixture did not parse" }
    }

    /**
     * The documented live GET answer (jarvis_presets.live_status): the same
     * canonical rows plus `apply_route` on each apply action, `hardware` as the
     * detected block, top-level `questionnaire`, and chosen/active_lane/lane/
     * paths. The fixture stays canonical; this is what the PC answers until its
     * follow-up regenerates the fixture.
     *
     * The chosen/active values here are deliberately the MISMATCH the 2026-11-18
     * audit named: `chosen` is Coding (a preset on the pooled lane) while the
     * PC's chat is on the everyday lane - what a restart/reconcile leaves when
     * the chosen file could not be cleared. The tests below use the same data
     * for the agreeing case by changing only the lane.
     */
    private val live: FocusPresets.View by lazy {
        val hardware = fixture["hardware"] as JsonObject
        val rows = (fixture["presets"] as JsonArray).map { row ->
            val p = row as JsonObject
            val apply = p["apply"] as JsonObject
            JsonObject(
                p + ("apply" to JsonObject(apply + ("apply_route" to JsonPrimitive("/api/work/apply")))),
            )
        }
        requireNotNull(
            FocusPresets.parse(
                buildJsonObject {
                    put("found", "${rows.size} focus presets")
                    put("presets", JsonArray(rows))
                    put("hardware", hardware["detected"]!!)
                    put("questionnaire", hardware["questionnaire"]!!)
                    put("recommendations", fixture["recommendations"]!!)
                    put("chosen", "coding")
                    put("chosen_preset", "coding")
                    put("chosen_model", "qwen3-coder-30b-a3b-ud-q3-k-xl")
                    put("active_lane", buildJsonObject {
                        put("key", "main")
                        put("base_url", "http://127.0.0.1:11436")
                    })
                    put("lane", buildJsonObject {
                        put("key", "main")
                        put("base_url", "http://127.0.0.1:11436")
                        put("card", "RTX 2060")
                        put("words", "the everyday lane")
                        put("label", "RTX 2060 · the everyday lane")
                        put("ready", true)
                        put("why", "")
                    })
                    put("apply_path", "/api/work/apply")
                    put("switch_path", "/api/models/switch")
                    put("auto", false)
                },
            ),
        ) { "the documented live shape did not parse" }
    }

    @Test
    fun `the contract is one list, parsed generically - no id or count hardcoded`() {
        // At least the owner's named presets are present, in the PC's order.
        val ids = view.presets.map { it.id }
        assertTrue("General", "general" in ids)
        assertTrue("General Uncensored", "general_uncensored" in ids)
        assertTrue("Coding", "coding" in ids)
        assertTrue("Agentic+Vision", "agentic_vision" in ids)
        assertTrue("Fast", "fast" in ids)
        assertTrue("Pictures & Screens", "pictures" in ids)
        assertTrue("Long Documents", "documents" in ids)
        assertTrue("Medical Expert", "medical" in ids)
        // Retired on 2026-11-30 as copies of General and Documents & Notes.
        assertFalse("Reflective Coach", "reflect" in ids)
        assertFalse("Browser & Forms", "browser" in ids)
        assertEquals("the fixture's own order is kept", ids, view.presets.map { it.id })

        // A client never invents the list: one extra unknown preset parses too.
        val extra = buildJsonObject {
            put("presets", kotlinx.serialization.json.buildJsonArray {
                add(buildJsonObject {
                    put("id", "owner_added_one")
                    put("title", "Owner Added One")
                    put("lane", buildJsonObject { put("card", "Some card") })
                    put("apply", buildJsonObject { put("action", "Use this preset") })
                })
            })
        }
        val generic = requireNotNull(FocusPresets.parse(extra))
        assertEquals(listOf("owner_added_one"), generic.presets.map { it.id })
    }

    @Test
    fun `the merged answer carries every row and the hardware, questionnaire and recommendations blocks`() {
        // The chip and the plate render one row per preset; the merged contract
        // has exactly the owner's eight today.
        assertEquals(8, view.presets.size)

        val hardware = requireNotNull(view.hardware) { "hardware block missing" }
        assertTrue("detected" in hardware)
        assertTrue("questionnaire" in hardware)
        val q = requireNotNull(view.questionnaire) { "questionnaire missing" }
        assertEquals(
            listOf(
                "general", "general_uncensored", "coding", "agentic_vision", "fast",
                "pictures", "documents", "medical",
            ),
            (q["focus_choices"] as JsonArray).map { (it as JsonPrimitive).content },
        )
        assertEquals(
            listOf("speed", "quality", "long_context", "vision"),
            (q["priority_choices"] as JsonArray).map { (it as JsonPrimitive).content },
        )

        val rec = requireNotNull(view.recommendations) { "recommendations missing" }
        assertTrue((rec["basis"] as? JsonPrimitive)?.content?.isNotBlank() == true)
        val by = requireNotNull(rec["by_gpu_count"] as? JsonObject)
        assertEquals(setOf("1", "2", "3"), by.keys)
        for ((_, rows) in by) {
            val row = rows as JsonObject
            assertEquals(
                "each GPU count has one row per preset",
                view.presets.map { it.id }.toSet(),
                row.keys,
            )
        }

        // The GET answer adds the saved id; a contract without one still parses,
        // and the chip then honestly says no preset is chosen.
        val chosen = requireNotNull(
            FocusPresets.parse(
                buildJsonObject {
                    put("presets", fixture["presets"]!!)
                    put("chosen", "coding")
                },
            ),
        )
        assertEquals("coding", chosen.chosen)
        assertEquals(coding(), FocusPresets.chipLabel(chosen))
    }

    @Test
    fun `the live GET answer - hardware, questionnaire, chosen, active lane and paths - parses`() {
        assertEquals(8, live.presets.size)
        assertEquals("coding", live.chosen)
        // The live shape is the restart case, so the chip already says the
        // saved preset is not the one running (see the state test below).
        assertEquals(coding() + " (not running)", FocusPresets.chipLabel(live))
        assertEquals("main", live.activeLane!!.key)
        assertEquals("/api/work/apply", live.applyPath)
        assertEquals("/api/models/switch", live.switchPath)
        assertNotNull(live.detected)
        assertNotNull(live.questionnaire)
        assertNotNull(live.recommendations)
        for (p in live.presets) {
            assertEquals(p.id, FocusPresets.APPLY_PATH, FocusPresets.applyRoute(p))
            assertEquals(p.id, "{\"preset\":\"${p.id}\"}", FocusPresets.applyBody(p).toString())
        }
    }

    @Test
    fun `the live lane is read in both blocks - the pointer and the PC's own words`() {
        assertEquals("main", live.activeLane!!.key)
        assertEquals("http://127.0.0.1:11436", live.activeLane!!.baseUrl)
        val lane = requireNotNull(live.laneNow) { "the lane block was not read" }
        assertEquals("main", lane.key)
        assertEquals("RTX 2060", lane.card)
        assertEquals("the everyday lane", lane.words)
        assertEquals("RTX 2060 · the everyday lane", lane.label)
        assertTrue(lane.ready)
        // A PC that sends only `active_lane` (an older backend) is still read,
        // and its lane's words come from the contract's rows - never typed here.
        val older = requireNotNull(
            FocusPresets.parse(
                buildJsonObject {
                    put("presets", fixture["presets"]!!)
                    put("chosen", "fast")
                    put("active_lane", buildJsonObject {
                        put("key", "main")
                        put("base_url", "http://127.0.0.1:11436")
                    })
                },
            ),
        )
        assertEquals("main", older.activeLane!!.key)
        assertNull("no lane block, no invented lane", older.laneNow)
        assertEquals(
            "Your PC's chat is on RTX 2060 · the everyday lane now.",
            FocusPresets.runningLine(older),
        )
        // A lane key the PC does not name (or a missing block) is no sentence at
        // all: never "nothing is running", never a guess.
        assertNull(FocusPresets.runningLine(null))
        assertNull(
            FocusPresets.runningLine(
                FocusPresets.View(view.presets, chosen = null, found = null, switchPath = null),
            ),
        )
    }

    @Test
    fun `the Current mark follows the PC's live lane - the saved pick is never called running when it is not`() {
        // The documented live shape really is the restart/reconcile case:
        // Coding saved, chat on the everyday lane. Coding's own lane is pooled,
        // so it is NOT running and the row must not say Current.
        assertEquals("pooled", view.preset("coding")!!.lane.key)
        assertTrue("the live shape is the restart case", FocusPresets.chosenNotRunning(live))
        assertEquals(
            FocusPresets.CHOSEN_NOT_RUNNING,
            FocusPresets.rowMark(live, view.preset("coding")!!),
        )
        assertNull(
            "a row that was not picked never gets a mark",
            FocusPresets.rowMark(live, view.preset("fast")!!),
        )
        assertEquals(coding() + " (not running)", FocusPresets.chipLabel(live))
        assertEquals(
            "Coding is the preset you picked last, but your PC is not running it " +
                "now. Use Coding again to switch your PC back to it.",
            FocusPresets.chosenElsewhereLine(live),
        )
        assertEquals(
            "Your PC's chat is on RTX 2060 · the everyday lane now.",
            FocusPresets.runningLine(live),
        )

        // The agreeing case: the same PC saves Coding AND its chat is on the
        // pooled lane Coding names. Only then may the row say Current.
        val agrees = live.copy(
            activeLane = FocusPresets.ActiveLane("pooled", "http://127.0.0.1:11450"),
        )
        assertFalse(FocusPresets.chosenNotRunning(agrees))
        assertEquals(
            FocusPresets.CHOSEN,
            FocusPresets.rowMark(agrees, view.preset("coding")!!),
        )
        assertEquals(coding(), FocusPresets.chipLabel(agrees))
        assertNull(FocusPresets.chosenElsewhereLine(agrees))

        // Silence is not proof: a PC that sends no lane at all is NOT called a
        // mismatch, and the row keeps the plain Current mark.
        val silent = FocusPresets.View(
            view.presets,
            chosen = "coding",
            found = null,
            switchPath = null,
        )
        assertFalse(FocusPresets.chosenNotRunning(silent))
        assertEquals(
            FocusPresets.CHOSEN,
            FocusPresets.rowMark(silent, view.preset("coding")!!),
        )
        assertEquals(coding(), FocusPresets.chipLabel(silent))

        // A PC that has applied nothing yet says so in its own reason, never
        // "nothing is running" and never a lane it guessed.
        val notYet = live.copy(
            chosen = null,
            activeLane = FocusPresets.ActiveLane(null, "http://127.0.0.1:11436"),
            laneNow = FocusPresets.LaneNow(
                key = null,
                card = "",
                words = "",
                label = "",
                ready = false,
                why = "no preset has been applied on this PC yet",
            ),
        )
        assertNull(
            "no chosen row, no mark",
            FocusPresets.rowMark(notYet, view.preset("coding")!!),
        )
        assertEquals(FocusPresets.NO_CHOICE, FocusPresets.chipLabel(notYet))
        assertEquals(
            "Your PC says: no preset has been applied on this PC yet",
            FocusPresets.runningLine(notYet),
        )
    }

    @Test
    fun `the plate's sentence is the PC's rule - no card for every row it lists, Cloud the one carded row`() {
        val sentence = FocusPresets.HOW_PICKING_WORKS
        // The list draws exactly the contract's local rows; the Cloud row is not
        // one of them (the PC sends it separately as `cloud_preset`), so the
        // sentence may promise no card for every row here and name Cloud as the
        // one that still asks - the two halves the old sentence had backwards.
        assertEquals(8, view.presets.size)
        assertNull("the Cloud row is not in the drawn list", view.preset("cloud"))
        assertTrue("the sentence names the one carded row", sentence.contains("Cloud"))
        assertTrue(
            "... and says a local pick raises no card",
            sentence.contains("no approval card"),
        )
        for (p in view.presets) {
            assertFalse(
                "a client must never name the preset '${p.title}': that is how " +
                    "the old 'Coding and Medical raise one approval card' sentence drifted",
                sentence.contains(p.title),
            )
        }
        // The rule the sentence describes, with its proof in the PC's own suite:
        // every row in `presets[]` applies cardless on the route both apps call
        // (the heavy rows included since 2026-11-16), and Cloud is the one row
        // that still raises a card. If those tests are renamed away the sentence
        // has lost its evidence, and this fails rather than waiting for a drift.
        val suite = repoFile("backend/test_presets_owner_ui.py").readText()
        for (name in listOf(
            "t_route_applies_local_preset_with_no_card",
            "t_every_named_lane_preset_click_is_still_uncarded",
            "t_a_heavy_click_applies_uncarded_and_starts_the_pooled_lane",
            "t_the_cloud_preset_still_raises_its_card",
            "t_every_preset_on_the_contract_is_covered",
        )) {
            assertTrue("the PC's rule lost its proof: def $name", suite.contains("def $name"))
        }
        // And the contract sends NO per-row card field today (the `apply` block
        // is action/route/lane_start/auto only), so the sentence cannot be
        // derived. The day the PC adds one, this fails on purpose and the
        // sentence must start reading it instead of staying plain words.
        for (row in fixture["presets"] as JsonArray) {
            val apply = (row as JsonObject)["apply"] as JsonObject
            assertTrue(
                "a card field has appeared in an apply block ($apply): derive " +
                    "HOW_PICKING_WORKS from it instead of hand-typing the rule",
                apply.keys.none { key ->
                    key.contains("card", ignoreCase = true) ||
                        key.contains("tier", ignoreCase = true)
                },
            )
        }
    }

    @Test
    fun `every word the screen shows is the contract's - never a hardcoded preset`() {
        for (p in view.presets) {
            assertTrue(p.id, p.title.isNotBlank())
            assertTrue(p.id, p.focus.isNotBlank())
            assertTrue(p.id, p.what.isNotBlank())
            assertTrue(p.id, p.cost.isNotBlank())
            assertTrue(p.id, p.worse.isNotBlank())
            // 2026-12-20: every preset carries its short "Why this model" line, in Atlas's words.
            assertTrue(p.id, p.whyModel.contains("Atlas") && !p.whyModel.contains("Jarvis"))
            assertTrue(p.id, p.model.isNotBlank())
            assertTrue(p.id, p.lane.card.isNotBlank())
            assertTrue(p.id, p.lane.words.isNotBlank())
            assertEquals(p.id, "Use this preset", p.apply.action)
            assertFalse(p.id, p.apply.auto)
        }
        // The exact strings the fixture really carries, so a changed contract
        // is caught here rather than silently reworded on the phone alone.
        assertEquals("General", view.preset("general")!!.title)
        assertEquals("everyday questions, writing, life admin", view.preset("general")!!.focus)
        // 2026-11-18, after external review: the owner chose the 26B at a
        // 32,768-token window, and it runs on the POOLED lane because the
        // everyday lane on 11436 is pinned to one 12 GB card - a 15.5 GiB
        // model there would spill. So General is a heavy preset now.
        assertEquals("gemma4:26b-a4b-it-qat", view.preset("general")!!.model)
        assertEquals("pooled", view.preset("general")!!.lane.key)
        assertEquals("all three cards", view.preset("general")!!.lane.card)
        assertEquals("one model across all three cards",
            view.preset("general")!!.lane.words)
        assertEquals(32768, view.preset("general")!!.context)
        assertTrue("General is a heavy preset on the pooled lane",
            view.preset("general")!!.heavyMode)
        // The contract's own rule: lane_start = lane != "main". General's lane is
        // "pooled" now, so applying it starts that on-demand lane - this is the
        // assertion that moved with the lane.
        assertTrue("applying General starts the pooled lane on demand",
            view.preset("general")!!.apply.laneStart)
    }

    @Test
    fun `General Uncensored is the measured uncensored MoE, on the pooled lane`() {
        val uncensored = requireNotNull(view.preset("general_uncensored"))
        assertEquals("General Uncensored", uncensored.title)
        assertFalse("the model ref is confirmed now", uncensored.pending)
        // 2026-11-18, the external review's ruling: General keeps the aligned 26B
        // and every uncensored model lives on THIS separate preset. 2026-11-19,
        // the same review's swap ruling: the downloaded 30B MoE beat the 27B on
        // quality, speed and tool calls, so the row names it instead. It is the
        // measured uncensored MoE on the pooled three-card lane at 32,768 tokens,
        // the largest window its own measurement proved zero-spill (49,152
        // measured 0.226 GiB spilled, so the 27B's headroom is gone).
        assertEquals("orcarouter/Qwen4-35B-A3B-abliterated:mix-31g",
            uncensored.model)
        assertEquals("pooled", uncensored.lane.key)
        assertEquals("all three cards", uncensored.lane.card)
        assertEquals(32768, uncensored.context)
        assertTrue("General Uncensored is a heavy preset on the pooled lane",
            uncensored.heavyMode)
        // The contract's own rule: lane_start = lane != "main", so applying it
        // starts the pooled lane on demand - the same shape General now has.
        assertTrue("applying it starts the pooled lane on demand",
            uncensored.apply.laneStart)
        val measured = requireNotNull(uncensored.measured) { "measured figures missing" }
        // Ruling 5.4: the median of three separate loads on a PC with no test
        // load, published WITH its spread because the runs disagreed; the busy
        // range stays in the note as the honest limit.
        assertEquals(17.0, measured.tokensPerSecond)
        assertEquals("2026-12-20", measured.measuredOn)
        assertEquals(20.1, measured.sizeGib)
        assertEquals(0.0, measured.spillGib)
        assertTrue("the note says it was a private test server run",
            measured.note!!.contains("private"))
        assertFalse("the cost line no longer says PENDING",
            uncensored.cost.startsWith("PENDING:"))
        // The PC's own honest words travel with the row: the aligned 26B is the
        // better measured row, and the other local candidate is described, not
        // chosen because it has not been benchmarked.
        assertTrue("the aligned 26B comparison is in the row",
            uncensored.worse.contains("22/24") && uncensored.worse.contains("52.3"))
        assertTrue("the unmeasured alternative is described",
            uncensored.worse.contains("muse-glimmer-uncensored:30b"))
        assertTrue("the slower speed and the lost 64K stop are said",
            uncensored.worse.contains("SLOWER")
                && uncensored.worse.contains("spills at 64K"))
        // The words are still the PC's, and the row is rendered normally.
        assertNull(FocusPresets.blocker(view, uncensored, stale = false, linkUp = true))
        assertNotNull(FocusPresets.applyRoute(uncensored))
    }

    @Test
    fun `a contract that still marks a preset pending draws it as being prepared and never postable`() {
        // The old fixture's shape, kept as the generic rule: General Uncensored
        // was exactly this until its measurement landed.
        val pending = buildJsonObject {
            put("presets", kotlinx.serialization.json.buildJsonArray {
                add(buildJsonObject {
                    put("id", "being_prepared")
                    put("title", "Being Prepared")
                    put("model", "pending")
                    put("cost", "PENDING: waiting for the model ref.")
                    put("pending", true)
                    put("lane", buildJsonObject { put("card", "card") })
                    put("apply", buildJsonObject {
                        put("action", "Use this preset")
                        put("switch_route", "/api/models/switch")
                    })
                })
            })
        }
        val v = requireNotNull(FocusPresets.parse(pending))
        val p = v.presets.single()
        assertTrue(p.pending)
        assertEquals(
            FocusPresets.PENDING + ". PENDING: waiting for the model ref.",
            FocusPresets.blocker(v, p, stale = false, linkUp = true),
        )
    }

    @Test
    fun `Fast is qwen3_5_4b on the everyday lane, and Coding is the heavy three-card preset`() {
        val fast = requireNotNull(view.preset("fast"))
        assertEquals("qwen3.5:4b", fast.model)
        // Since 2026-11-18 Fast shares the ONE everyday lane: the separate
        // 2080 SUPER lane on 11435 is retired, so there is no "coding" card
        // left to name.
        assertEquals("main", fast.lane.key)
        // The everyday lane is ONE card: the tracked logon task pins the 2060
        // with one -GpuUuid (tools/check_lane_launcher.py enforces it).
        assertEquals("RTX 2060", fast.lane.card)
        assertEquals("the everyday lane", fast.lane.words)
        // 196,608 since 2026-12-13: the everyday lane's own window, which Fast really
        // runs at (it sends no num_ctx). The old 16,384 was a label only.
        assertEquals(196608, fast.context)
        // The everyday lane is already running, so applying Fast starts nothing
        // any more: the contract's own rule is `lane_start = lane != main`, and
        // Fast's lane IS main now. The on-demand starter belonged to :11435.
        assertFalse("the everyday lane is always on, so nothing starts on demand",
            fast.apply.laneStart)
        assertFalse(fast.heavyMode)

        val coding = requireNotNull(view.preset("coding"))
        assertEquals("qwen3-coder-30b-a3b-ud-q3-k-xl", coding.model)
        assertEquals("all three cards", coding.lane.card)
        assertEquals("pooled", coding.lane.key)
        assertEquals(49152, coding.context)
        assertTrue("Coding needs all three cards while it runs", coding.heavyMode)
        assertNull("no second worker is planned in this contract", coding.helper)
        // Heavy mode IS offered (2026-11-02): the PC's pooled both-card lane
        // applies it, so there is no blocker any more - and the cost it states
        // is shown as its own line, never as a reason it cannot be used.
        assertNull(
            "a heavy preset is offered like every other one",
            FocusPresets.blocker(view, coding, stale = false, linkUp = true),
        )
        assertTrue(
            "the heavy cost is said in the PC's own words: ${FocusPresets.heavyCost(coding)}",
            FocusPresets.heavyCost(coding).contains("all three cards")
                && FocusPresets.heavyCost(coding).contains("paused"),
        )
        assertEquals("", FocusPresets.heavyCost(requireNotNull(view.preset("fast"))))
        assertNull(FocusPresets.blocker(view, fast, stale = false, linkUp = true))
    }

    @Test
    fun `Medical Expert is the tenth row - medgemma 27b on the pooled all-three-card lane`() {
        val medical = requireNotNull(view.preset("medical"))
        assertEquals("Medical Expert", medical.title)
        assertEquals("medgemma:27b", medical.model)
        assertEquals("pooled", medical.lane.key)
        assertEquals("all three cards", medical.lane.card)
        assertEquals(32768, medical.context)
        assertTrue("Medical needs all three cards while it runs", medical.heavyMode)
        assertNull("no second worker is planned in this contract", medical.helper)
        // Its measured numbers are the PC's own, carried in the same shape as
        // every other measured row.
        val measured = requireNotNull(medical.measured) {
            "Medical carries its measured numbers, in every row's shape"
        }
        assertEquals(11.4, measured.tokensPerSecond ?: 0.0, 0.001)
        assertEquals(17.31, measured.sizeGib ?: 0.0, 0.001)
        assertEquals(0.0, measured.spillGib ?: -1.0, 0.001)
        // Heavy mode IS offered (2026-11-02): the PC's pooled three-card lane
        // applies it, so there is no blocker - and the cost it states is shown
        // as its own line, never as a reason it cannot be used.
        assertNull(
            "a heavy preset is offered like every other one",
            FocusPresets.blocker(view, medical, stale = false, linkUp = true),
        )
        assertTrue(
            "the heavy cost is said in the PC's own words: ${FocusPresets.heavyCost(medical)}",
            FocusPresets.heavyCost(medical).contains("all three cards")
                && FocusPresets.heavyCost(medical).contains("paused"),
        )
        // Appended last, so the nine older rows above keep their order.
        assertEquals("medical", view.presets.last().id)
    }

    @Test
    fun `the merged apply action is the apply route and its preset body`() {
        for (p in live.presets) {
            assertFalse(p.id, p.apply.auto)
            assertEquals(p.id, FocusPresets.APPLY_PATH, FocusPresets.applyRoute(p))
            assertEquals(
                p.id,
                "{\"preset\":\"${p.id}\"}",
                FocusPresets.applyBody(p).toString(),
            )
        }
    }

    @Test
    fun `an older contract without apply_route keeps the switch fallback`() {
        // Deliberately strip apply_route, so the fallback is tested on its own
        // and cannot pass just because the installed contract is the old one.
        val oldRows = (fixture["presets"] as JsonArray).map { row ->
            val p = row as JsonObject
            val apply = p["apply"] as JsonObject
            JsonObject(p + ("apply" to JsonObject(apply - "apply_route")))
        }
        val old = requireNotNull(
            FocusPresets.parse(buildJsonObject { put("presets", JsonArray(oldRows)) }),
        )
        val general = requireNotNull(old.preset("general"))
        assertEquals("/api/models/switch", FocusPresets.applyRoute(general))
        assertEquals("{\"ref\":\"gemma4:26b-a4b-it-qat\"}", FocusPresets.applyBody(general).toString())
        assertNull(FocusPresets.blocker(old, general, stale = false, linkUp = true))
    }

    @Test
    fun `a stale link blocks the action, and a pending preset is never offered as ready`() {
        val general = requireNotNull(view.preset("general"))
        assertEquals(
            FocusPresets.STALE,
            FocusPresets.blocker(view, general, stale = true, linkUp = true),
        )
        assertEquals(
            FocusPresets.STALE,
            FocusPresets.blocker(view, general, stale = false, linkUp = false),
        )
        assertNull(FocusPresets.blocker(view, general, stale = false, linkUp = true))
    }

    /** The chip/box words for Coding: its title and the size the PC sends (49,152 = 48K). */
    private fun coding(): String = "Coding \u00b7 48K memory"

    @Test
    fun `the selected preset is shown with its memory size - chip and box agree`() {
        // 2026-12-11: the menu named the preset but not its context window.
        val general = FocusPresets.View(view.presets, chosen = "general", found = null, switchPath = null)
        // General has a slider: the PC's saved choice (64K) wins over its 32,768 default.
        assertEquals("General \u00b7 64K memory", FocusPresets.chipLabel(general))
        // Coding has none: its own `context` is the size.
        assertEquals("48K memory", FocusPresets.memoryWords(view.preset("coding")!!))
        // The box above the list says the same words when the lane agrees.
        val agrees = general.copy(activeLane = FocusPresets.ActiveLane("pooled", null))
        assertEquals(
            "\u2713 In use now: General \u00b7 64K memory" to true,
            FocusPresets.statusBox(agrees, null),
        )
        // A PC that sends no size says nothing about one - never a guess.
        val none = view.preset("coding")!!.copy(context = null, windows = null)
        assertNull(FocusPresets.memoryWords(none))
        assertEquals("Coding", FocusPresets.titleWithMemory(none))
    }

    @Test
    fun `the chip reads the current preset from the contract, or says none`() {
        val chosen = FocusPresets.View(view.presets, chosen = "coding", found = null, switchPath = null)
        assertEquals(coding(), FocusPresets.chipLabel(chosen))
        assertEquals("general", FocusPresets.View(view.presets, "general", null, null).current!!.id)
        assertEquals(FocusPresets.NO_CHOICE, FocusPresets.chipLabel(null))
        assertEquals(FocusPresets.NO_CHOICE, FocusPresets.chipLabel(view.copy(chosen = null)))
    }

    @Test
    fun `a contract with a non-api apply route is not postable`() {
        val unsafe = buildJsonObject {
            put("presets", kotlinx.serialization.json.buildJsonArray {
                add(buildJsonObject {
                    put("id", "x")
                    put("title", "X")
                    put("lane", buildJsonObject { put("card", "card") })
                    put("apply", buildJsonObject {
                        put("action", "Use this preset")
                        put("route", "https://evil.example/apply")
                    })
                })
            })
        }
        val v = requireNotNull(FocusPresets.parse(unsafe))
        assertNull(FocusPresets.applyRoute(v.presets.single()))
        assertEquals(
            FocusPresets.APPLY_UNPUBLISHED,
            FocusPresets.blocker(v, v.presets.single(), stale = false, linkUp = true),
        )
    }

    @Test
    fun `the apply answer is said honestly - asked, changed, or refused`() {
        assertEquals(
            FocusPresets.WAITING,
            FocusPresets.replyLine(202, buildJsonObject { }),
        )
        // The 200 body carries no sentence of its own, and a 200 does not prove
        // the switch happened (the caller re-reads the list), so the fallback
        // must not claim "nothing else changed" - it says only that the PC
        // answered and the list is being re-read.
        assertEquals(
            "Preset applied. Your PC answered; the list is being re-read to show " +
                "what is in use now.",
            FocusPresets.replyLine(
                200,
                buildJsonObject {
                    put("ok", true)
                    put("changed", true)
                },
            ),
        )
        assertEquals(
            "Not changed. the model switch did not happen",
            FocusPresets.replyLine(
                409,
                buildJsonObject { put("error", "the model switch did not happen") },
            ),
        )
    }

    @Test
    fun `a missing presets list is a refused read, not an empty menu`() {
        assertNull(FocusPresets.parse(buildJsonObject { put("found", "nothing") }))
        assertEquals(
            FocusPresets.UPDATE,
            (FocusPresets.readOf(ApiResult.Ok(buildJsonObject { })) as FocusPresets.Read.Failed).words,
        )
        assertEquals(
            FocusPresets.UPDATE,
            (FocusPresets.readOf(ApiResult.Failed(ApiError.NotFound)) as FocusPresets.Read.Failed).words,
        )
    }
    /**
     * Field report 2026-12-10 (D4/D6): the chosen General model failed to load
     * and a smaller one answered while the screen still named General. The PC's
     * `answering` block now says what the lane really holds; only an explicit
     * `matches: false` with a model counts, and silence is never a claim.
     */
    @Test
    fun answeringNamesTheModelThatReallyAnswers() {
        val base = FocusPresets.View(view.presets, chosen = "coding", found = null, switchPath = null)
        val fell = FocusPresets.parse(
            buildJsonObject {
                put("presets", JsonArray(fixture["presets"] as JsonArray))
                put("chosen", "coding")
                put("answering", buildJsonObject {
                    put("matches", false)
                    put("model", "qwen3.5:9b")
                })
            },
        )!!
        assertTrue(fell.answering!!.mismatch)
        assertEquals(
            "Not loaded: you picked Coding, but qwen3.5:9b is answering instead." to false,
            FocusPresets.statusBox(fell, null),
        )
        assertEquals(coding() + " (not running)", FocusPresets.chipLabel(fell))
        // Not read / matches / no model named: no claim.
        for (a in listOf(
            FocusPresets.Answering(null, ""),
            FocusPresets.Answering(true, "qwen3.5:9b"),
            FocusPresets.Answering(false, ""),
        )) {
            assertFalse(a.mismatch)
            assertEquals(coding(), FocusPresets.chipLabel(base.copy(answering = a)))
        }
        assertNull(base.answering)
    }
}
