package com.jarvis.client

import com.jarvis.client.face.Council
import com.jarvis.client.face.CouncilPose
import com.jarvis.client.face.CritterPose
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.abs

/**
 * What the fifteen characters (CouncilPose) must keep whatever they are doing:
 * calm, smooth, never a pop; still when the owner asks for still; the orb off
 * until it is asked for. That their numbers are the desktop's is
 * [CritterPoseTest]'s.
 */
class CouncilPoseTest {
    private fun each(f: (String, CouncilPose) -> Unit) = Council.all.forEach { (id, c) -> f(id, c) }
    private fun CouncilPose.at(s: FaceState, t: Float, o: CritterPose.Opts = CritterPose.Opts(), since: Float = 99f) =
        uniforms(pose(s, s, since, t, 0.3f, opts = o))

    /**
     * The eyes may be quick (a blink, a glance); a turning part (uFx) comes
     * round to where it began; and a finger's own bones are read off its curl.
     * Everything else must glide.
     */
    private fun glides(name: String, i: Int) = name != "uLook" && name != "uFx" && !(name == "uEyes" && i < 2) &&
        !(i == 3 && (name.startsWith("uFore") || name.startsWith("uUp") || name.startsWith("uThumb") || name.startsWith("uTip") || name == "uOrb"))

    private fun steady(id: String, what: String, limit: Float, frames: Sequence<Map<String, FloatArray>>) {
        var last: Map<String, FloatArray>? = null
        for ((f, now) in frames.withIndex()) {
            val prev = last
            if (prev != null) for ((name, v) in now) for (i in v.indices) {
                assertTrue("$id: $name[$i] is not a number, $what", v[i].isFinite())
                if (glides(name, i)) {
                    val d = abs(v[i] - prev.getValue(name)[i])
                    assertTrue("$id: $name[$i] jumped $d in one frame, $what, frame $f", d < limit)
                }
            }
            last = now
        }
    }

    @Test
    fun `a change of state never jumps`() = each { id, c ->
        // Every one of the 56 changes at 60 frames a second. (A hand crossing
        // the body turns over as it goes: up to a fifth of a turn a frame.)
        for (a in FaceState.entries) for (b in FaceState.entries) if (a != b) {
            steady(id, "$a to $b", 0.25f, (-2..90).asSequence().map { f ->
                val since = f / 60f
                val t = 40f + since
                c.uniforms(
                    if (since < 0f) c.pose(a, a, 9f, t, 0.3f)
                    else c.pose(b, a, since, t, 0.3f, hist = CritterPose.Hist(prevAmp = 0.3f)),
                )
            })
        }
    }

    @Test
    fun `its three moves play from start to end without a jump`() = each { id, c ->
        // (The quickest is the Breakwater bringing a fist down: half a turn of the hand in a quarter of a second.)
        for (k in c.lens.indices) {
            var moved = 0f
            val rest = c.at(FaceState.IDLE, 600f)
            steady(id, "move $k", 0.45f, (0..(c.lens[k] * 60).toInt() + 30).asSequence().map { f ->
                val ago = f / 60f
                val now = c.at(FaceState.IDLE, 600f + ago, CritterPose.Opts(trick = k, trickAgo = ago))
                for (n in listOf("uHandL", "uHandR", "uHeadR0", "uHeadR1", "uFx", "uBodyPos")) {
                    for (i in 0 until 3) moved = maxOf(moved, abs(now.getValue(n)[i] - rest.getValue(n)[i]))
                }
                now
            })
            assertTrue("$id: move $k did nothing to be seen ($moved)", moved > 0.03f)
        }
    }

    @Test
    fun `the orb is off until it is asked for`() = each { id, c ->
        for (s in FaceState.entries) {
            assertTrue("$id $s: an orb nobody asked for", c.at(s, 12f).getValue("uOrb")[3] < 0f)
            assertEquals("$id $s: its light without it", 0f, c.at(s, 12f).getValue("uOrbGlow")[0], 0f)
            val on = c.at(s, 12f, CritterPose.Opts(orb = 1f))
            assertTrue("$id $s: no orb with it on", on.getValue("uOrb")[3] > 0.03f)
            assertTrue("$id $s: the orb is out of the picture", abs(on.getValue("uOrb")[0]) < 1f && abs(on.getValue("uOrb")[1]) < 1f)
        }
    }

    @Test
    fun `asleep, dozing and waiting on you, hands and head are still`() = each { id, c ->
        for (s in listOf(FaceState.STANDBY, FaceState.APPROVAL, FaceState.ERROR)) {
            val first = c.at(s, 200f)
            for (f in 1..100) {
                val now = c.at(s, 200f + f / 10f)
                for (n in listOf("uHandL", "uHandR", "uHeadR0", "uHeadR1")) for (i in 0 until 3) {
                    val d = abs(now.getValue(n)[i] - first.getValue(n)[i])
                    assertTrue("$id $s: $n[$i] moved $d", d < 0.05f)
                }
            }
        }
        assertEquals("$id: its eyes are open asleep", 0f, c.at(FaceState.STANDBY, 200f).getValue("uEyes")[0], 0f)
    }

    @Test
    fun `under still nothing but the breath moves, and no move plays`() = each { id, c ->
        val o = CritterPose.Opts(still = 1f, trick = 0, trickAgo = 1.5f)
        for (s in listOf(FaceState.IDLE, FaceState.LISTENING, FaceState.THINKING, FaceState.SPEAKING)) {
            val first = c.at(s, 300f, o)
            for (f in 1..200) {
                val now = c.at(s, 300f + f / 5f, o)
                for ((n, v) in now) {
                    if (n == "uEyes" || n == "uLook" || n == "uFace") continue
                    for (i in 0 until minOf(3, v.size)) {
                        val d = abs(v[i] - first.getValue(n)[i])
                        assertTrue("$id $s: $n[$i] moved $d under still", d < 0.02f)
                    }
                }
            }
        }
    }

    @Test
    fun `a clock restarted at a multiple of 4096 seconds changes nothing`() = each { id, c ->
        val period = CritterPose.PERIOD.toFloat()
        for (s in FaceState.entries) for (t in floatArrayOf(0.4f, 203.75f, 1000.5f)) {
            val a = c.at(s, t)
            val b = c.at(s, t + period)
            for ((n, v) in a) for (i in v.indices) {
                if (n == "uFx" || !glides(n, i)) continue
                assertEquals("$id $s: $n[$i] at $t s and a period later", v[i], b.getValue(n)[i], 4e-3f)
            }
        }
    }

    @Test
    fun `with no voice the mouth stays shut`() = each { id, c ->
        assertEquals("$id: it moved its mouth with no voice", 0f, c.at(FaceState.SPEAKING, 9f).getValue("uFace")[0], 0f)
        val p = c.pose(FaceState.SPEAKING, FaceState.SPEAKING, 9f, 9f, 0.3f)
        assertTrue("$id: its mouth does not follow the voice", c.uniforms(p, floatArrayOf(0.8f, 0.2f, 0.1f)).getValue("uFace")[0] > 0.7f)
    }

    @Test
    fun `the arms always reach their hands`() = each { id, c ->
        // An elbow worked out for a hand too far away would stretch the arm.
        for (s in FaceState.entries) for (orb in listOf(0f, 0.5f, 1f)) {
            val u = c.at(s, 30f, CritterPose.Opts(orb = orb))
            for (n in listOf("uForeL", "uForeR", "uUpL", "uUpR")) {
                val v = u.getValue(n)
                val long = kotlin.math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
                assertTrue("$id $s: $n is $long long", long in 0.1f..0.36f)
            }
        }
    }
}
