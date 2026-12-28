package com.jarvis.client

import com.jarvis.client.data.PhoneExtras
import com.jarvis.client.data.PhoneExtrasCommand
import com.jarvis.client.service.CarMediaRules
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class CarMediaRulesTest {

    private val own = "com.jarvis.client"

    @Test
    fun `only Android Auto and Atlas may browse`() {
        assertTrue(CarMediaRules.mayBrowse("com.google.android.projection.gearhead", own))
        assertTrue(CarMediaRules.mayBrowse(own, own))
        assertFalse(CarMediaRules.mayBrowse("com.example.music", own))
        assertFalse(CarMediaRules.mayBrowse("", own))
    }

    @Test
    fun `the car list holds titles only`() {
        assertEquals(listOf("Brief me", "What did I miss?"), CarMediaRules.ITEMS.map { it.second })
    }

    @Test
    fun `hidden memory lists still hold in the car`() {
        assertTrue(CarMediaRules.full(privateLists = false))
        assertFalse(CarMediaRules.full(privateLists = true))
    }

    @Test
    fun `the car and the triggers switch by sentence`() {
        assertEquals(
            PhoneExtras.Switch.CAR_AUTO,
            PhoneExtrasCommand.command("turn on Atlas in the car")?.switch,
        )
        assertEquals(PhoneExtras.Switch.CAR_BRIEF, PhoneExtrasCommand.command("turn off the car brief")?.switch)
        assertEquals(
            PhoneExtras.Switch.NIGHT_MISSED,
            PhoneExtrasCommand.command("is the night catch-up on?")?.switch,
        )
        assertEquals(
            PhoneExtras.Switch.HEADPHONES_MISSED,
            PhoneExtrasCommand.command("switch on the headphones catch-up")?.switch,
        )
    }
}
