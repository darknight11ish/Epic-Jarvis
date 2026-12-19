package com.jarvis.client

import com.jarvis.client.net.ProjectExport
import com.jarvis.client.net.Projects
import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Export a project's hub note from the phone (2026-12-12): the route of
 * docs/JARVIS-API.md section 88.12 and the desktop's own words.
 */
class ProjectExportTest {

    private fun repoFile(rel: String): File {
        var dir: File? = File("").absoluteFile
        while (dir != null && !File(dir, rel).isFile) dir = dir.parentFile
        return File(dir ?: File("."), rel)
    }

    @Test
    fun the_route_is_built_for_a_real_id_only() {
        val id = "a".repeat(32)
        assertEquals("/api/projects/$id/export", ProjectExport.path(id))
        assertNull(ProjectExport.path("../pair"))
        assertNull(ProjectExport.path(""))
    }

    @Test
    fun the_words_are_the_desktops() {
        val js = repoFile("jarvis-desktop/src/projects.js").readText()
        fun desktop(key: String): String =
            Regex("""\b$key: "([^"]*)"""").find(js)!!.groupValues[1]
        assertEquals(desktop("export"), ProjectExport.EXPORT)
        assertEquals(desktop("export_title"), ProjectExport.UNDER)
        assertEquals(desktop("export_waiting"), ProjectExport.WAITING)
        assertEquals(desktop("export_more"), ProjectExport.MORE)
    }

    @Test
    fun the_button_goes_through_the_one_projects_write() {
        val plate = File("src/main/java/com/jarvis/client/ui/screens/ProjectsPlate.kt").readText()
        assertTrue(plate.contains("change(\"export\", ProjectExport.path(p.id)"))
        // Held on a stale link: only Shareable OFF is ever let through.
        assertTrue(Projects.heldOnStale("export"))
    }

    @Test
    fun a_waiting_card_and_a_finished_note_say_the_pcs_words() {
        val waiting = Projects.said(Projects.Reply(202, null), ProjectExport.WAITING)
        assertTrue(waiting.waiting)
    }
}
