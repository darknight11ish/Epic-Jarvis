package com.jarvis.client.data

/**
 * The switches for Atlas's extra ways into Android (the owner's pick of
 * 2026-12-27): briefs that play by themselves, and Atlas in the car.
 * (The small panel's two switches became one choice on 2026-12-31,
 * "When I call the assistant", voice/WaysIn.kt.) All are off until the owner turns them
 * on, all are this phone's own, and none of them is sent to the PC.
 *
 * Pure, so `PhoneExtrasTest` runs it on a plain JVM.
 */
object PhoneExtras {

    enum class Switch(val key: String, val said: String) {
        /** Read the brief when the car's Bluetooth connects ([PhoneTriggers]). */
        CAR_BRIEF("trigger_car_brief", "the brief when your car connects"),

        /** Read what was missed when the headphones connect. */
        HEADPHONES_MISSED("trigger_headphones_missed", "the catch-up when your headphones connect"),

        /** Read what was missed when plugged in at night. */
        NIGHT_MISSED("trigger_night_missed", "the catch-up when you plug in at night"),

        /** Atlas shows in Android Auto and reads the brief there. */
        CAR_AUTO("car_auto", "Atlas in Android Auto"),
    }
}
