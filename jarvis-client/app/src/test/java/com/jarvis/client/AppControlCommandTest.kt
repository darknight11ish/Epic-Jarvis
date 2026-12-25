package com.jarvis.client

import com.jarvis.client.data.AppControl
import com.jarvis.client.data.AppControlCommand
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Screen control's way in from chat and Live (stage 1, 2026-12-25). */
class AppControlCommandTest {

    private val allowed = listOf(
        AppControl.AppEntry("com.google.android.gm", "Gmail"),
        AppControl.AppEntry("com.google.android.calculator", "Calculator"),
        AppControl.AppEntry("com.google.android.apps.maps", "Maps"),
        AppControl.AppEntry("com.example.gmaps", "Google Maps"),
    )

    private fun app(said: String) = AppControlCommand.match(said, allowed)?.app?.label

    @Test
    fun theOwnersSentenceNamingAListedAppMatches() {
        val said = "Open up my Gmail, search for the email for dog pictures. It should be " +
            "from the last week and open it and download the pictures"
        assertEquals("Gmail", app(said))
        assertEquals(said, AppControlCommand.match(said, allowed)?.want)
        assertEquals("Calculator", app("open calculator and press 7"))
        assertEquals("Calculator", app("Hey Atlas, can you open the Calculator app and press 7"))
        assertEquals("Calculator", app("Use my calculator to add two and two"))
        assertEquals("Gmail", app("On my phone, open Gmail and find the dog email"))
        assertEquals("Gmail", app("in Gmail on my phone, find the dog email"))
        assertEquals("Google Maps", app("open Google Maps and search for parks"))
    }

    @Test
    fun ordinaryMessagesStayOrdinary() {
        listOf(
            "what did Gmail say today?",
            "open Gmail",
            "open Spotify and play jazz",
            "in Gmail, how do I make a filter?",
            "how do I open Calculator and press 7?",
            "open the calculators drawer and look",
            "",
        ).forEach { assertNull(it, app(it)) }
        assertNull(AppControlCommand.match("open Gmail and read it", emptyList()))
    }

    @Test
    fun thePlanCarriesTheAppsNameAndThePeekSendsNoScreen() {
        val snapshot = AppControl.Snapshot("com.google.android.gm", "Main", emptyList())
        val body = AppControl.planBody(allowed, "find it", snapshot, "Gmail")
        assertTrue(body.contains("\"app_name\":\"Gmail\""))
        assertTrue(body.contains("\"open_app\":true"))
        assertEquals("{\"run\":\"r1\",\"peek\":true}", AppControl.peekBody("r1"))
        assertEquals(
            AppControl.StepReply.Approved,
            AppControl.parseStep(
                200,
                kotlinx.serialization.json.buildJsonObject {
                    put("status", kotlinx.serialization.json.JsonPrimitive("approved"))
                },
            ),
        )
    }
}
