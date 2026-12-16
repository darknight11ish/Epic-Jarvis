package com.jarvis.client

import com.jarvis.client.net.DeviceCleanup
import com.jarvis.client.net.Devices
import com.jarvis.client.net.JarvisJson
import java.io.File
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * "Clean up duplicate/inactive devices" on the phone (2026-12-12). The shapes
 * are backend/jarvis_devices.py's `cleanup()` answers; the words are the
 * desktop's (jarvis-desktop/src/devices.js).
 */
class DeviceCleanupTest {

    private fun json(text: String): JsonObject = JarvisJson.parseToJsonElement(text).jsonObject

    @Test
    fun the_dry_run_is_read_and_said_like_the_desktop() {
        val plan = DeviceCleanup.plan(json(
            """{"ok": true, "dry_run": true, "total": 5, "keep_active_30d": 3,
                "would_remove": [{"name": "Old Pixel", "last_seen_days": 41},
                                 {"name": "Tablet", "last_seen_days": 1}],
                "kept_last_active": true}"""
        ))!!
        assertEquals(2, plan.rows.size)
        assertEquals("5 devices paired. 3 active in the last 30 days are kept. 2 would be removed after you confirm - and the removal asks on a card first:",
            DeviceCleanup.planWords(plan))
        assertEquals("Old Pixel - last seen 41 days ago", DeviceCleanup.rowWords(plan.rows[0]))
        assertEquals("Tablet - last seen 1 day ago", DeviceCleanup.rowWords(plan.rows[1]))
        assertEquals("Remove 2 devices…", DeviceCleanup.applyButton(plan))
        val none = DeviceCleanup.plan(json("""{"ok": true, "total": 1, "keep_active_30d": 1, "would_remove": []}"""))!!
        assertEquals("Nothing to clean up: 1 device paired, and every one has been active in the last 30 days.",
            DeviceCleanup.planWords(none))
        assertNull(DeviceCleanup.plan(json("""{"ok": false, "error": "x"}""")))
    }

    @Test
    fun the_confirm_says_only_what_the_pc_reported() {
        assertEquals(DeviceCleanup.WAITING,
            DeviceCleanup.applied(202, json("""{"ok": true, "waiting": true, "message": "Waiting"}""")))
        assertEquals("Removed 2 devices; kept 3.", DeviceCleanup.applied(200, json("""{"ok": true, "removed": 2, "kept": 3}""")))
        assertEquals(DeviceCleanup.NO_COUNT, DeviceCleanup.applied(200, json("""{"ok": true}""")))
        assertEquals("You said no on the card, so nothing was removed. The device list is unchanged.",
            DeviceCleanup.applied(200, json("""{"ok": false, "removed": 0, "denied": true, "error": "You said no on the card, so nothing was removed. The device list is unchanged."}""")))
        assertEquals("Nothing was removed. the gate said no",
            DeviceCleanup.applied(200, json("""{"ok": false, "refused": true, "error": "the gate said no"}""")))
        assertEquals(DeviceCleanup.OLD_PC, DeviceCleanup.applied(404, null))
    }

    @Test
    fun the_route_is_on_the_one_list_and_the_confirm_is_held() {
        assertTrue(DeviceCleanup.PATH in Devices.POST_PATHS)
        assertEquals("/api/devices/cleanup", DeviceCleanup.PATH)
        val runtime = File("src/main/java/com/jarvis/client/JarvisRuntime.kt").readText()
        val apply = runtime.substringAfter("suspend fun deviceCleanupApply()").substringBefore("\n    }\n")
        assertTrue(apply.contains("actionBlocker()"))
        val plate = File("src/main/java/com/jarvis/client/ui/screens/DevicesPlate.kt").readText()
        assertTrue(plate.contains("JarvisRuntime.deviceCleanupPlan()"))
        assertTrue(plate.contains("JarvisRuntime.deviceCleanupApply()"))
    }
}
