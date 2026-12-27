package com.jarvis.client

import com.jarvis.client.data.PlayQueue
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The play queue's reader and its state machine (data/PlayQueue.kt). The
 * sentences come from `contract/play-queue-cases.json`, the same table the PC's
 * test reads, so the two readers cannot drift (backend/test_play_queue.py also
 * checks that this copy of the file is the same file).
 */
class PlayQueueTest {

    private val table: JsonObject by lazy {
        val text = requireNotNull(javaClass.classLoader?.getResourceAsStream("contract/play-queue-cases.json")) {
            "contract/play-queue-cases.json is missing from the test resources"
        }.bufferedReader().use { it.readText() }
        Json.parseToJsonElement(text).jsonObject
    }
    private val apps by lazy { table["apps"]!!.jsonArray.map { it.jsonPrimitive.content } }

    private fun rows(name: String) = table[name]!!.jsonArray.map { it.jsonObject }
    private fun JsonObject.say() = this["say"]!!.jsonPrimitive.content

    private fun shape(items: List<PlayQueue.Item>): List<List<String>> = items.map {
        if (it.play) listOf("play", it.app, it.link.ifEmpty { it.query }) else listOf("wait", it.seconds.toString())
    }

    @Test
    fun `every sentence that starts a queue reads as the table says`() {
        for (row in rows("starts")) {
            val got = PlayQueue.parse(row.say(), apps)
            val want = row["expect"]!!
            if (want is JsonNull) {
                assertNull(row.say(), got)
                continue
            }
            val o = want.jsonObject
            requireNotNull(got) { row.say() }
            val problem = o["problem"]
            if (problem != null) {
                assertEquals(row.say(), problem.jsonPrimitive.content, got.problem?.code)
                assertEquals(row.say(), o["number"]!!.jsonPrimitive.int, got.problem?.number)
            } else {
                assertNull(row.say(), got.problem)
                val expected = o["items"]!!.jsonArray.map { r -> (r as JsonArray).map { it.jsonPrimitive.content } }
                assertEquals(row.say(), expected, shape(got.items))
            }
        }
    }

    @Test
    fun `which device a sentence means`() {
        for (row in rows("targets")) {
            assertEquals(row.say(), row["target"]!!.jsonPrimitive.content, PlayQueue.target(row.say()).first)
        }
    }

    @Test
    fun `skip, stop, list, remove and add`() {
        for (row in rows("controls")) {
            val running = row["running"]!!.jsonPrimitive.boolean
            val got = when (val c = PlayQueue.control(row.say(), running, apps)) {
                null -> null
                PlayQueue.Control.Skip -> listOf("skip")
                PlayQueue.Control.Stop -> listOf("stop")
                PlayQueue.Control.Listing -> listOf("list")
                is PlayQueue.Control.Remove -> listOf("remove", c.number.toString())
                is PlayQueue.Control.Add -> listOf("add", c.items.size.toString())
            }
            val want = row["expect"]!!.let { e ->
                if (e is JsonNull) null else e.jsonArray.map { it.jsonPrimitive.content }
            }
            assertEquals("${row.say()} (running=$running)", want, got)
        }
    }

    // ---- the queue, with a fake world --------------------------------------

    private class World(sentence: String) {
        var now = 1000.0
        val players = mutableListOf<PlayQueue.Player>()
        val queue = PlayQueue.Queue(PlayQueue.parse(sentence)!!.items, now)
        val opened = mutableListOf<PlayQueue.Item>()
        val paused = mutableListOf<String>()

        init {
            run(queue.begin(now, players))
        }

        fun run(acts: List<PlayQueue.Act>) {
            for (act in acts) {
                when (act) {
                    is PlayQueue.Act.Open -> opened.add(act.item)
                    is PlayQueue.Act.Pause -> {
                        paused.add(act.app)
                        players.replaceAll { if (it.app == act.app) it.copy(playing = false) else it }
                    }
                }
            }
        }

        fun play(app: String, title: String, position: Double = 0.0, duration: Double = 200.0, playing: Boolean = true) {
            players.removeAll { it.app == app }
            players.add(PlayQueue.Player(app, title, playing, position, duration))
        }

        fun step(seconds: Double = 1.0) {
            now += seconds
            run(queue.tick(now, players.toList()))
        }
    }

    @Test
    fun `plays in order, pausing what it started`() {
        val w = World("play lofi on youtube then Yellow on tidal then pause for 2 minutes then play Teardrop on tidal")
        w.queue.expect = "yt"
        w.play("other", "A notification sound")
        w.step()
        assertEquals("another app's sound is not the video", PlayQueue.Phase.STARTING, w.queue.phase)
        w.play("yt", "Lofi", position = 1.0, duration = 300.0)
        w.step()
        w.play("yt", "Lofi", position = 298.5, duration = 300.0)
        w.step()
        assertEquals(listOf("yt"), w.paused)
        assertEquals("Yellow", w.opened.last().query)
        w.step(30.0)
        assertEquals(PlayQueue.Phase.WAITING_YOU, w.queue.phase)
        w.play("tidal", "Yellow", duration = 270.0)
        w.step()
        w.play("tidal", "Sparks", position = 1.0)
        w.step()
        assertEquals(PlayQueue.Phase.PAUSING, w.queue.phase)
        w.step(60.0)
        assertEquals(2, w.opened.size)
        w.step(61.0)
        assertEquals("Teardrop", w.opened.last().query)
        w.run(w.queue.advance(w.now, w.players))
        assertEquals(false, w.queue.active)
    }

    @Test
    fun `an advert is not the video, and a pause of your own is waited out`() {
        val w = World("play lofi on youtube then Teardrop on tidal")
        w.play("yt", "Buy this", duration = 15.0)
        w.step()
        w.play("yt", "Buy this", position = 14.0, duration = 15.0)
        w.step()
        w.play("yt", "The video", duration = 600.0)
        w.step()
        assertEquals(0, w.queue.index)
        w.play("yt", "The video", position = 50.0, duration = 600.0, playing = false)
        w.step(30.0)
        assertEquals(0, w.queue.index)
        w.play("yt", "The video", position = 599.0, duration = 600.0, playing = false)
        w.step()
        w.step(3.0)
        assertEquals(1, w.queue.index)
    }

    @Test
    fun `remove, move up, add, stop and expiry`() {
        val w = World("play a on tidal then b on tidal then c on tidal")
        w.queue.moveUp(3)
        assertEquals(listOf("a", "c", "b"), w.queue.items.map { it.query })
        w.queue.moveUp(2)
        assertEquals("the one playing is not moved", listOf("a", "c", "b"), w.queue.items.map { it.query })
        assertNull(w.queue.remove(9, w.now, w.players))
        w.queue.remove(2, w.now, w.players)
        assertEquals(listOf("a", "b"), w.queue.items.map { it.query })
        assertTrue(w.queue.add(PlayQueue.parse("play d on tidal then e on tidal")!!.items))
        assertEquals(4, w.queue.items.size)
        w.play("tidal", "A")
        w.step()
        w.run(w.queue.stop())
        assertEquals(listOf("tidal"), w.paused)
        assertEquals(false, w.queue.active)

        val old = World("play a on tidal then b on tidal")
        old.step(PlayQueue.MAX_AGE_S + 1.0)
        assertEquals(false, old.queue.active)
    }
}
