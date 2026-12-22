package com.jarvis.client.net

/**
 * The task board (2026-12-19, one of the Claude Duet ideas the owner chose):
 * four lanes over the Jobs screen's background jobs - Needs you, Working,
 * Stopped, Done - each with its count, and a tap on one shows only that
 * lane's jobs. Approval cards that wait count under Needs you too. Off by
 * default ([com.jarvis.client.data.Look.taskBoard]).
 *
 * A view only: the jobs, their states and Cancel are unchanged; nothing here
 * approves, cancels or starts anything. The desktop's `task-board.js` puts
 * the same lanes over Brain → Work, from the same job states.
 */
object TaskBoard {

    enum class Lane(val words: String) {
        NEEDS("Needs you"),
        WORKING("Working"),
        STOPPED("Stopped"),
        DONE("Done"),
    }

    const val TITLE = "Task board"
    const val CAPTION =
        "Puts four lanes over Jobs: Needs you, Working, Stopped and Done, each with its " +
            "count. Tap one to see only its jobs."
    const val SHOW_ALL = "Show all"
    const val EMPTY_LANE = "Nothing in this lane."

    /** The lane a job state belongs in (`jarvis_jobs.STATES`). Unknown reads as working. */
    fun laneOf(state: String?): Lane = when (state?.ifBlank { null } ?: "queued") {
        Jobs.WAITING_APPROVAL -> Lane.NEEDS
        "failed", "cancelled" -> Lane.STOPPED
        "done" -> Lane.DONE
        else -> Lane.WORKING
    }

    /** Counts per lane; [cards] waiting approval cards add to Needs you. */
    fun counts(jobs: List<JobRecord>, cards: Int = 0): Map<Lane, Int> {
        val c = Lane.entries.associateWith { 0 }.toMutableMap()
        for (j in jobs) c[laneOf(j.state)] = c.getValue(laneOf(j.state)) + 1
        c[Lane.NEEDS] = c.getValue(Lane.NEEDS) + cards.coerceAtLeast(0)
        return c
    }

    /** The jobs in [lane], or all of them for none. */
    fun inLane(jobs: List<JobRecord>, lane: Lane?): List<JobRecord> =
        if (lane == null) jobs else jobs.filter { laneOf(it.state) == lane }

    /** What one lane's button says: "Needs you 2". */
    fun label(lane: Lane, counts: Map<Lane, Int>): String = "${lane.words} ${counts[lane] ?: 0}"
}
