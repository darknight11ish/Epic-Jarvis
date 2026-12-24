package com.jarvis.client

import com.jarvis.client.net.ActivityPanel
import com.jarvis.client.net.TaskSteps
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** The step view: the same cases the desktop's `tests/task-steps.mjs` runs. */
class TaskStepsTest {

    private fun JsonElement?.str(): String? =
        if (this == null || this is JsonNull) null else jsonPrimitive.contentOrNull

    private fun tools(e: JsonElement?): List<String>? =
        (e as? JsonArray)?.map { it.jsonPrimitive.content }

    private fun event(o: JsonObject): TaskSteps.Event {
        val d = o["device"] as? JsonObject ?: return TaskSteps.Event(
            o["phase"].str(), o["tool"].str(), o["ok"]?.jsonPrimitive?.booleanOrNull ?: true,
        )
        val where = d["where"].str()?.let { said -> ActivityPanel.Where.values().first { it.label == said } }
        return TaskSteps.Event(
            device = ActivityPanel.Progress(
                d["step"]!!.jsonPrimitive.int, d["of"]!!.jsonPrimitive.int, d["action"].str()!!, where,
            ),
        )
    }

    private fun expected(o: JsonObject) = TaskSteps.View(
        title = o["title"].str()!!,
        count = o["count"].str()!!,
        earlier = o["earlier"]!!.jsonPrimitive.int,
        rows = o["rows"]!!.jsonArray.map {
            val r = it.jsonObject
            TaskSteps.Row(
                TaskSteps.Mark.valueOf(r["mark"].str()!!.uppercase()),
                r["text"].str()!!,
                r["review"]!!.jsonPrimitive.boolean,
            )
        },
        problem = o["problem"].str(),
        changed = o["changed"].str(),
    )

    @Test
    fun `the shared cases`() {
        val text = javaClass.getResource("/contract/task-steps-cases.json")!!.readText()
        for (c in Json.parseToJsonElement(text).jsonArray.map { it.jsonObject }) {
            val i = c["input"]!!.jsonObject
            val plan = (i["plan"] as? JsonObject)?.let {
                TaskSteps.Plan(tools(it["tools"])!!, it["at"]!!.jsonPrimitive.int)
            }
            val got = TaskSteps.view(
                log = i["log"]!!.jsonArray.map { event(it.jsonObject) },
                busy = i["busy"]!!.jsonPrimitive.boolean,
                paused = i["paused"]!!.jsonPrimitive.boolean,
                card = i["card"].str(),
                title = i["title"].str(),
                plan = plan,
                before = tools(i["before"]),
            )
            val name = c["name"].str()
            val want = c["view"] as? JsonObject
            if (want == null) assertNull(name, got) else assertEquals(name, expected(want), got)
        }
    }

    @Test
    fun `only this run's steps, and App lock keeps them off other apps`() {
        fun step(at: Long, tool: String) =
            ActivityPanel.Entry(at, ActivityPanel.Kind.TOOL, "tool_finished", tool, true)
        val log = listOf(step(10, "send_email"), step(200, "web_search"))
        val run = ActivityPanel.Run(startedMs = 100)
        val view = TaskSteps.of(log, run, Activity.WORKING, null, 300)!!
        assertEquals("Searched the web", view.rows.first().text)
        val chip = ActivityPanel.Chip(ActivityPanel.State.WORKING, "Working")
        assertEquals(listOf("Working", ActivityPanel.LOCKED_LINE), TaskSteps.overlayLines(chip, view, true))
    }

    @Test
    fun `a moment's quiet keeps the same run`() {
        val ran = ActivityPanel.Run(startedMs = 1_000, endedMs = 10_000)
        assertEquals(1_000L, ActivityPanel.nextRun(ran, Activity.WORKING, 12_000)!!.startedMs)
        assertEquals(60_000L, ActivityPanel.nextRun(ran, Activity.WORKING, 60_000)!!.startedMs)
    }
}
