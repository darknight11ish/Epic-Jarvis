package com.jarvis.client.phonemodel

import com.jarvis.client.phonemodel.PhoneModelCommand.Ask
import com.jarvis.client.phonemodel.PhoneModelCommand.Device
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** The sentences about the phone's model, and the ones that must still reach the PC. */
class PhoneModelCommandTest {

    private fun ask(said: String) = PhoneModelCommand.command(said)

    @Test
    fun theOwnersOwnQuestionAsksWhatMattersMost() {
        val said = "Can atlas help me choose a local on device ai model for my phone based on my " +
            "needs, phone hardware, and storage?"
        assertEquals(Ask.Choose(null, Device.PHONE), ask(said))
    }

    @Test
    fun choosingWithAPhoneNamedIsAboutThePhone() {
        assertEquals(Ask.Choose(null, Device.PHONE), ask("help me choose a model for my phone"))
        assertEquals(Ask.Choose(null, Device.PHONE), ask("which local model should my phone use?"))
        assertEquals(Ask.Choose(Need.FAST, Device.PHONE), ask("recommend a phone model for quick answers"))
        assertEquals(Ask.Choose(Need.BEST, Device.PHONE), ask("Hey Atlas, which model is best for my phone"))
        assertEquals(Ask.Choose(Need.SMALL, Device.PHONE), ask("suggest a small model for my phone"))
    }

    @Test
    fun aLocalModelWithNoDeviceAsksWhichOne() {
        assertEquals(Ask.Choose(null, Device.UNCLEAR), ask("help me choose a local model"))
        assertEquals(Ask.Choose(null, Device.UNCLEAR), ask("which ai model should i use"))
        assertEquals(Ask.Download(null, Device.UNCLEAR), ask("download a model"))
        assertEquals(Ask.Benchmark(null, Device.UNCLEAR), ask("benchmark my model"))
        assertEquals(Ask.ListModels(Device.UNCLEAR), ask("what local models do i have"))
    }

    @Test
    fun downloadingNamesTheModelOrTheNeed() {
        assertEquals(Ask.Download(Which(Need.FAST), Device.PHONE), ask("download the quick one on my phone"))
        assertEquals(Ask.Download(null, Device.PHONE), ask("download a model for my phone"))
        assertEquals(Ask.Download(Which(name = "gemma"), Device.PHONE), ask("download gemma on my phone"))
        assertEquals(
            Ask.Download(Which(name = "lfm 1.2"), Device.PHONE),
            ask("please download LFM2.5 1.2B to my phone"),
        )
    }

    @Test
    fun testingTheSpeedIsReadAsThat() {
        assertEquals(Ask.Benchmark(null, Device.PHONE), ask("test my phone model"))
        assertEquals(Ask.Benchmark(null, Device.PHONE), ask("how fast is the model on my phone?"))
        assertEquals(Ask.Benchmark(null, Device.PHONE), ask("benchmark the models on my phone"))
        assertEquals(Ask.Benchmark(Which(Need.FAST), Device.PHONE), ask("benchmark the quick model on my phone"))
    }

    @Test
    fun keepingSeveralModelsForDifferentJobs() {
        assertEquals(Ask.Assign(Which(Need.SMALL), Purpose.QUICK), ask("use the small model for quick answers"))
        assertEquals(Ask.Assign(Which(name = "gemma"), Purpose.EVERYDAY), ask("use gemma when my PC is off"))
        assertEquals(Ask.ListModels(Device.PHONE), ask("what models are on my phone?"))
    }

    @Test
    fun anythingElseStaysAnOrdinaryQuestion() {
        val others = listOf(
            "download a model on my pc",
            "benchmark the coding model",
            "start a benchmark",
            "which model should i use for coding",
            "what model are you using",
            "can you install a model from my phone?",
            "test my model",
            "how fast is the model",
            "download qwen3:8b",
            "what models are installed",
            "help me choose a model",
            "turn on the phone's model",
            "use the phone's model when my pc is off",
            "what is my phone model",
            "get me one for my phone",
            "install the app on my phone",
        )
        for (said in others) assertNull("$said should go on to the PC", ask(said))
    }

    @Test
    fun theAnswerToPhoneOrPcAndDownloadIt() {
        assertEquals(PhoneModelCommand.DeviceReply.PHONE, PhoneModelCommand.deviceReply("My phone"))
        assertEquals(PhoneModelCommand.DeviceReply.PC, PhoneModelCommand.deviceReply("on the PC"))
        assertNull(PhoneModelCommand.deviceReply("what's on my phone"))
        assertTrue(PhoneModelCommand.isDownloadYes("Yes, download it"))
        assertTrue(PhoneModelCommand.isDownloadYes("go ahead and download it"))
        assertNull(PhoneModelCommand.command("yes"))
    }
}
