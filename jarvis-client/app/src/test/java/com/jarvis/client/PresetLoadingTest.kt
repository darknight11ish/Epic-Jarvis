package com.jarvis.client

import com.jarvis.client.net.PresetLoading
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Test

/** The preset-loading line: parsed from the PC's `now` list, worded like the desktop bar. */
class PresetLoadingTest {

    private fun item(json: String) = PresetLoading.parse(Json.parseToJsonElement(json).jsonObject)

    @Test fun no_list_or_no_preset_means_no_line() {
        assertNull(item("""{}"""))
        assertNull(item("""{"now": []}"""))
        assertNull(item("""{"now": [{"kind": "answer", "title": "Thinking about your message"}]}"""))
    }

    @Test fun the_preset_item_is_picked_out_of_the_list() {
        val got = item(
            """{"now": [{"kind": "answer", "title": "x"},
               {"kind": "preset", "title": "Loading the \"General\" preset", "seconds": 23,
                "seconds_left": null, "estimated": false}]}""",
        )
        assertNotNull(got)
        assertEquals("Loading the \"General\" preset · 23 s so far", PresetLoading.line(got!!))
    }

    @Test fun an_estimate_is_said_only_when_the_pc_has_one() {
        val got = item(
            """{"now": [{"kind": "preset", "title": "Loading the \"General\" preset",
               "seconds": 23, "seconds_left": 17, "estimated": true}]}""",
        )!!
        assertEquals(
            "Loading the \"General\" preset · 23 s so far · about 17 s left (estimate)",
            PresetLoading.line(got),
        )
    }

    @Test fun a_time_left_under_one_second_is_not_promised() {
        val got = item(
            """{"now": [{"kind": "preset", "title": "Loading the \"General\" preset",
               "seconds": 97, "seconds_left": 0, "estimated": true}]}""",
        )!!
        assertEquals("Loading the \"General\" preset · 1 min 37 s so far", PresetLoading.line(got))
    }

    @Test fun the_card_wait_and_a_missing_title_read_plainly() {
        assertEquals(
            "Waiting for your approval card (\"General\" preset) · 4 s so far",
            PresetLoading.line(
                item("""{"now": [{"kind": "preset", "title": "Waiting for your approval card (\"General\" preset)", "seconds": 4}]}""")!!,
            ),
        )
        assertEquals(
            "Loading a preset",
            PresetLoading.line(item("""{"now": [{"kind": "preset", "title": ""}]}""")!!),
        )
    }

    @Test fun spans_match_the_desktop() {
        assertEquals("1 min 5 s", PresetLoading.span(65.0))
        assertEquals("0 s", PresetLoading.span(-3.0))
    }
}
