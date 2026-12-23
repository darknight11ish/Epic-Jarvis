package com.jarvis.client

import com.jarvis.client.net.ModeLookRoute
import com.jarvis.client.net.ModeLookRoute.Change
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class ModeLookRouteTest {
    @Test
    fun readsOnlyFixedValues() {
        assertNull(ModeLookRoute.fromRoute("{}"))
        assertEquals(Change(true, null, null), ModeLookRoute.fromRoute("""{"mode_look":{"undo":true}}"""))
        assertEquals(
            Change(false, "calm", null),
            ModeLookRoute.fromRoute("""{"mode_look":{"apply":{"motion":"calm","theme":"neon"}}}"""),
        )
    }

    @Test
    fun appliesAndUndoes() {
        val on = ModeLookRoute.plan(Change(false, "calm", "reactor"), "lively", "daylight", true, null)
        assertEquals("calm", on.motion)
        assertEquals("reactor", on.theme)
        assertEquals(false, on.follow)
        val off = ModeLookRoute.plan(Change(true, null, null), "calm", "reactor", false, on.kept)
        assertEquals("lively", off.motion)
        assertEquals("daylight", off.theme)
        assertEquals(true, off.follow)
        assertNull(off.kept)
    }

    @Test
    fun stillAndContrastStay() {
        val p = ModeLookRoute.plan(Change(false, "calm", "reactor"), "still", "contrast", false, null)
        assertNull(p.motion)
        assertNull(p.theme)
        assertNull(p.kept)
    }

    @Test
    fun aChangeMadeWhileOnStays() {
        val on = ModeLookRoute.plan(Change(false, "calm", null), "standard", "reactor", false, null)
        val off = ModeLookRoute.plan(Change(true, null, null), "liquid", "reactor", false, on.kept)
        assertNull(off.motion)
    }

    @Test
    fun keptSurvivesSaving() {
        val kept = ModeLookRoute.Kept("standard", "calm", null, null, false)
        assertEquals(kept, ModeLookRoute.Kept.decode(kept.encode()))
    }
}
