package com.jarvis.client

import com.jarvis.client.net.ModelDisk
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class ModelDiskTest {
    private val doc = Json.parseToJsonElement(
        """{"ok":true,"total_words":"7.0 GB","free_words":"100.0 GB","drive":"D:",
           "pending":[],"last":null,"models":[
           {"name":"qwen3:8b","size_words":"5.0 GB","presets":["General"],
            "removable":true,"why_not":""},
           {"name":"a:1","size_words":"2.0 GB","presets":[],"removable":false,
            "why_not":"It is loaded in memory right now."}]}""",
    ).jsonObject

    @Test
    fun readsThePcsAnswer() {
        val view = ModelDisk.view(doc)!!
        assertEquals("Models take 7.0 GB. D: has 100.0 GB free.", ModelDisk.totalLine(view))
        assertTrue(view.models[0].removable)
        assertFalse(view.models[1].removable)
        assertEquals("Used by General.", ModelDisk.usedBy(view.models[0]))
    }

    @Test
    fun theQuestionNamesThePresetsAndSaysItCannotBeUndone() {
        val words = ModelDisk.question(ModelDisk.view(doc)!!.models[0])
        assertTrue(words.startsWith("Are you sure"))
        assertTrue(words.contains("General"))
        assertTrue(words.contains("cannot be undone"))
    }

    @Test
    fun anAnswerWithoutModelsIsAnOlderPc() {
        assertNull(ModelDisk.view(Json.parseToJsonElement("""{"error":"no"}""").jsonObject))
    }
}
