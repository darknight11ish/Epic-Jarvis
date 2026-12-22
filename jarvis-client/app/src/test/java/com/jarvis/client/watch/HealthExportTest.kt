package com.jarvis.client.watch

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.Instant

// APPLE-WATCH-BRIDGE
class HealthExportTest {

    private val now = Instant.parse("2026-12-22T20:00:00Z")

    private fun export(name: String, units: String, vararg samples: String) =
        """{"data":{"metrics":[{"name":"$name","units":"$units","data":[${samples.joinToString(",")}]}]}}"""

    private fun read(body: String) = HealthExport.read(body, now)!!

    @Test
    fun `a heart rate keeps its own time and uses the average`() {
        val r = read(
            export("heart_rate", "count/min",
                """{"date":"2026-12-22 08:15:00 -0500","Min":60,"Avg":72.4,"Max":90,"source":"Sam's Apple Watch"}"""),
        ).readings.single()
        assertEquals(Kind.HEART_RATE, r.kind)
        assertEquals(Instant.parse("2026-12-22T13:15:00Z"), r.start)
        assertEquals(72.4, r.value, 0.001)
        assertEquals(Recorder.WATCH, recorderOf(r.source))
    }

    @Test
    fun `the same upload twice gives the same record ids`() {
        val body = export("step_count", "count", """{"date":"2026-12-22 08:15:00 +0000","qty":20}""")
        assertEquals(read(body).readings.map(::recordId), read(body).readings.map(::recordId))
    }

    @Test
    fun `two devices counting the same minute are not added together`() {
        val r = read(
            export("step_count", "count",
                """{"date":"2026-12-22 08:15:00 +0000","qty":20,"source":"Apple Watch"}""",
                """{"date":"2026-12-22 08:15:00 +0000","qty":5,"source":"Apple Watch"}""",
                """{"date":"2026-12-22 08:15:00 +0000","qty":22,"source":"iPhone"}"""),
        ).readings.single()
        assertEquals(25.0, r.value, 0.001)
    }

    @Test
    fun `units are converted and unknown ones are left out, never guessed`() {
        val km = read(export("walking_running_distance", "km", """{"date":"2026-12-22 08:00:00 +0000","qty":1.5}"""))
        assertEquals(1500.0, km.readings.single().value, 0.001)
        val odd = read(export("walking_running_distance", "furlong", """{"date":"2026-12-22 08:00:00 +0000","qty":1}"""))
        assertTrue(odd.readings.isEmpty())
        assertEquals(1, odd.skipped[HealthExport.SKIP_BAD])
    }

    @Test
    fun `no time, an impossible value or a future date is left out`() {
        val r = read(
            export("heart_rate", "count/min",
                """{"Avg":70}""",
                """{"date":"2026-12-22 08:00:00 +0000","Avg":400}""",
                """{"date":"2027-02-01 08:00:00 +0000","Avg":70}"""),
        )
        assertTrue(r.readings.isEmpty())
        assertEquals(3, r.skipped[HealthExport.SKIP_BAD])
    }

    @Test
    fun `Apple's HRV is not saved`() {
        val r = read(export("heart_rate_variability", "ms", """{"date":"2026-12-22 08:00:00 +0000","qty":40}"""))
        assertTrue(r.readings.isEmpty())
        assertEquals(1, r.skipped[HealthExport.SKIP_HRV])
    }

    @Test
    fun `a summarised night is read in hours`() {
        val r = read(
            export("sleep_analysis", "hr",
                """{"date":"2026-12-22 00:00:00 +0000","sleepStart":"2026-12-21 23:00:00 +0000",""" +
                    """"sleepEnd":"2026-12-22 06:30:00 +0000","totalSleep":7.0,"source":"Apple Watch"}"""),
        ).readings.single()
        assertEquals(420.0, r.value, 0.001)
        assertEquals(Instant.parse("2026-12-22T06:30:00Z"), r.end)
    }

    @Test
    fun `an iPhone's twelve hour clock is read`() {
        assertEquals(
            Instant.parse("2026-12-22T20:05:00Z"),
            HealthExport.time("2026-12-22 08:05:00\u202FPM +0000")?.toInstant(),
        )
    }

    @Test
    fun `something that is not an upload is refused`() {
        assertNull(HealthExport.read("{not json", now))
        assertNull(HealthExport.read("""{"heartRate":70}""", now))
    }

    @Test
    fun `history does not count a resend and reports how late readings were`() {
        val zone = java.time.ZoneOffset.UTC
        val readings = read(export("step_count", "count", """{"date":"2026-12-22 19:00:00 +0000","qty":20}""")).readings
        val history = WatchHistory.from(null)
        history.add(readings, now, zone, "first")
        history.add(readings, now.plusSeconds(3600), zone, "again")
        val again = WatchHistory.from(history.toJson())
        val today = now.atZone(zone).toLocalDate()
        val day = again.week(today).first()
        assertEquals(1, day.counts[Kind.STEPS])
        assertEquals(59 * 60L, day.typicalDelaySec)
        assertEquals(20L, again.summary(today).stepsToday)
        assertEquals(7, again.week(today).size)
        assertTrue(again.week(today)[1].counts.isEmpty())
    }
}
