package com.jarvis.client

import com.jarvis.client.net.LifeLog
import com.jarvis.client.widget.HabitsWidgetRules
import com.jarvis.client.widget.HabitsWidgetRules.State
import com.jarvis.client.widget.WidgetStates
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/** The one-tap Habits home-screen widget's decisions (2026-12-11, Streak step 2). */
class HabitsWidgetRulesTest {

    private val today = "2026-12-11"

    private fun habit(n: Int, done: Boolean = false, active: Boolean = true) = LifeLog.Habit(
        id = "h%010x".format(n), text = "habit $n", active = active,
        doneDays = if (done) setOf(today) else emptySet(),
    )

    private fun view(vararg h: LifeLog.Habit) = LifeLog.HabitsView(h.toList(), 20, 300)

    private fun plan(
        v: LifeLog.HabitsView? = view(habit(1)),
        ready: Boolean = true, paired: Boolean = true, hidden: Boolean = false, live: Boolean = true,
        read: WidgetStates.Read = WidgetStates.Read.CONTENT, missing: Boolean = false,
    ) = HabitsWidgetRules.plan(ready, paired, hidden, live, read, missing, v, today)

    @Test
    fun `it lists the habits still to do, at most three, and counts the done ones`() {
        val p = plan(view(habit(1, done = true), habit(2), habit(3), habit(4), habit(5), habit(6, active = false)))
        assertEquals(State.CONTENT, p.state)
        assertEquals(1, p.done)
        assertEquals(5, p.total)
        assertEquals(3, p.rows.size)
        assertFalse(p.rows.any { it.text == "habit 1" })
        assertEquals("1 of 5 done today", HabitsWidgetRules.countLine(p.done, p.total))
    }

    @Test
    fun `the more line counts every habit still to do, not just the three held`() {
        val p = plan(view(*(1..6).map { habit(it) }.toTypedArray()))
        assertEquals(3, p.rows.size)
        assertEquals(3, HabitsWidgetRules.more(p, 3))
        assertEquals(4, HabitsWidgetRules.more(p, 2))
        val two = plan(view(habit(1), habit(2)))
        assertEquals(0, HabitsWidgetRules.more(two, 2))
    }

    @Test
    fun `when everything is ticked there are no buttons`() {
        val p = plan(view(habit(1, done = true), habit(2, done = true)))
        assertEquals(State.CONTENT, p.state)
        assertTrue(p.rows.isEmpty())
        assertEquals(2, p.done)
    }

    @Test
    fun `under App lock or hidden lists it shows no names, no count and no buttons`() {
        val p = plan(hidden = true)
        assertEquals(State.HIDDEN, p.state)
        assertTrue(p.rows.isEmpty())
        assertEquals(0, p.total)
    }

    @Test
    fun `on a stale or down link there are no buttons and it says so`() {
        val p = plan(live = false)
        assertEquals(State.STALE, p.state)
        assertTrue(p.rows.isEmpty())
        assertEquals("Not up to date", HabitsWidgetRules.words(State.STALE).first)
    }

    @Test
    fun `every state without a list has words, and each says what to do next`() {
        State.values().filter { it != State.CONTENT }.forEach {
            val (a, b) = HabitsWidgetRules.words(it)
            assertTrue("$it has a first line", a.isNotBlank())
            assertTrue("$it has a next step", b.isNotBlank())
        }
        assertEquals(State.NOT_STARTED, plan(ready = false).state)
        assertEquals(State.NOT_PAIRED, plan(paired = false).state)
        assertEquals(State.TIMED_OUT, plan(read = WidgetStates.Read.TIMED_OUT).state)
        assertEquals(State.FAILED, plan(read = WidgetStates.Read.FAILED).state)
        assertEquals(State.FAILED, plan(v = null).state)
        assertEquals(State.OFF, plan(v = null, missing = true).state)
        assertEquals(State.EMPTY, plan(view(habit(1, active = false))).state)
    }

    @Test
    fun `the widget is wired the way a new widget must be`() {
        fun src(rel: String): String {
            var dir: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
            while (dir != null) {
                val f = File(dir, rel)
                if (f.isFile) return f.readText()
                dir = dir.parentFile
            }
            error("$rel not found")
        }
        val base = "jarvis-client/app/src/main"
        val widget = src("$base/java/com/jarvis/client/widget/HabitsWidget.kt")
        assertTrue(widget.contains("JarvisRuntime.tickHabit"))
        assertFalse(widget.contains("untickHabit"))
        assertFalse(widget.contains("stopHabit"))
        val manifest = src("$base/AndroidManifest.xml")
        assertTrue(manifest.contains(".widget.HabitsWidgetReceiver"))
        assertTrue(manifest.contains("@xml/widget_habits_info"))
        assertTrue(src("$base/java/com/jarvis/client/JarvisRuntime.kt").contains("HabitsWidget().updateAll(app)"))
        val code = src("$base/java/com/jarvis/client/widget/HabitsWidgetRules.kt")
        assertFalse(Regex("""(val|var|fun)\s+\w*(streak|percent|average|score)""", RegexOption.IGNORE_CASE).containsMatchIn(code))
    }
}
