package com.jarvis.client.net

/**
 * Export a project's hub note to Obsidian from the phone (2026-12-12, the
 * phone-parity work; docs/JARVIS-API.md section 88.12).
 *
 * `POST /api/projects/<id>/export` calls the SAME `export_hub()` the desktop's
 * Export button and the chat tool call, so the notes editor raises its ONE
 * `edit_vault_note` card and nothing is written before the yes. The route
 * answers 202 while that card waits and 200 once it ended; the phone sends the
 * one request through [JarvisRuntime.projectsWrite] (held on a stale link) and
 * says the PC's own words back through [Projects.said].
 *
 * The words are the desktop's `PLAN_WORDS` (jarvis-desktop/src/projects.js),
 * kept here rather than in [Projects.WORDS] because that map is the shared
 * contract's `words` list; `ProjectExportTest` holds these to the desktop's.
 */
object ProjectExport {
    const val EXPORT = "Export hub note to Obsidian"
    const val UNDER =
        "Writes one read-only copy of this project into your Obsidian vault. It asks you with one approval card first, and no benchmark number ever goes into the note."
    const val WAITING = "Waiting for your approval card."
    const val MORE = "The note is rebuilt from this project every time, and it is never read back."

    /** The one route, for a well-formed project id only. */
    fun path(pid: String): String? = if (Projects.isId(pid)) "/api/projects/$pid/export" else null
}
