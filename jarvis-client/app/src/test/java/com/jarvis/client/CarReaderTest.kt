package com.jarvis.client

import com.jarvis.client.car.CarObd
import com.jarvis.client.car.CarReport
import com.jarvis.client.car.CarWords
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The car reader add-on: what it sends, what it understands, how it reads replies. */
class CarReaderTest {

    @Test
    fun onlyTheCarReaderAsksForBluetooth() {
        val root = listOf(java.io.File("src/main/java"), java.io.File("app/src/main/java"),
            java.io.File("jarvis-client/app/src/main/java")).first { it.isDirectory }
        val users = root.walk().filter { it.extension == "kt" }
            .filter { f -> f.readText().let { "BLUETOOTH_CONNECT" in it || "BLUETOOTH_SCAN" in it || "connectGatt" in it } }
            .map { it.parentFile.name }.toSet()
        assertEquals(setOf("car"), users)
    }

    @Test
    fun everythingSentToTheCarOnlyReads() {
        // Services 22 (read a value) and 03 (read stored codes); the rest sets up the plug itself.
        for (command in CarObd.ALLOWED) {
            assertTrue(command, command.startsWith("22") || command == "03" || command.startsWith("AT"))
        }
        assertTrue("04" !in CarObd.ALLOWED) // clear codes
    }

    @Test
    fun repliesAreReadAsNumbers() {
        assertEquals(50.2, CarObd.Reading.CHARGE.read("62833480\r>")!!, 0.05)
        assertEquals(178.6, CarObd.Reading.CAPACITY.read("62 41 A3 06 FA \r>")!!, 0.05)
        assertEquals(21.0, CarObd.Reading.COOLANT.read("7EC056241A43D\r>")!!, 0.0)
        assertNull(CarObd.Reading.CHARGE.read("NO DATA\r>"))
        assertNull(CarObd.Reading.CHARGE.read("7F2231\r>"))
        assertEquals(12.6, CarObd.volts("12.6V\r>")!!, 0.0)
    }

    @Test
    fun warningCodesAreNamed() {
        assertEquals(listOf("P0A80", "C0035"), CarObd.codes("43020A804035\r>"))
        assertEquals(emptyList<String>(), CarObd.codes("4300\r4300\r>"))
        assertEquals(listOf("P0A80", "P0AC4", "U0100"), CarObd.codes("008\r0:43030A800AC4\r1:C1000000000000\r>"))
        assertNull(CarObd.codes("NO DATA\r>"))
    }

    @Test
    fun onlySentencesAboutTheCarAreTaken() {
        assertEquals(CarWords.Ask.Off, CarWords.parse("Atlas, turn off the car reader."))
        assertEquals(CarWords.Ask.On, CarWords.parse("turn the OBD plug on"))
        assertEquals(
            CarWords.Ask.Read(listOf(CarObd.Reading.CHARGE)),
            CarWords.parse("How much charge does my Bolt have?"),
        )
        assertEquals(CarWords.Ask.Read(listOf(CarObd.Reading.CAPACITY)), CarWords.parse("what's my car battery health"))
        assertEquals(CarWords.Ask.Read(volts12 = true), CarWords.parse("check my car 12 volt battery"))
        assertEquals(CarWords.Ask.Read(codes = true), CarWords.parse("any warning codes on my car?"))
        assertTrue(CarWords.parse("check my car") is CarWords.Ask.Read)
        for (other in listOf(
            "how much battery does my phone have",
            "any error codes",
            "turn off the lights",
            "how do I check my car insurance",
            "my car is red",
            "how much battery is left",
        )) {
            assertNull(other, CarWords.parse(other))
        }
    }

    @Test
    fun aReportSaysWhatItGotAndWhatItDidNot() = runBlocking {
        val replies = mapOf("228334" to "62833480\r>", "ATRV" to "12.4V\r>")
        val said = CarReport.run(
            CarWords.Ask.Read(listOf(CarObd.Reading.CHARGE, CarObd.Reading.COOLANT), volts12 = true),
        ) { replies[it] ?: "OK\r>" }
        assertEquals("Battery charge: 50%\n12-volt battery: 12.4 V\nNo answer for: battery coolant temperature.", said)
        assertEquals(CarReport.NOT_ANSWERING, CarReport.run(CarWords.Ask.Read(listOf(CarObd.Reading.CHARGE))) { null })
    }
}
