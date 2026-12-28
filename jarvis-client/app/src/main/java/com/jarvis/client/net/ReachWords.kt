package com.jarvis.client.net

/**
 * The words of Settings' "Reach Atlas from anywhere" (ui/screens/
 * ReachAtlasPlate.kt), with no Android in them so the tests can read them.
 */
object ReachWords {
    const val TITLE = "Reach Atlas from anywhere"
    const val ABOUT =
        "Every way to get to Atlas from outside the app. Not one of them sends anything " +
            "or acts until you say so."

    const val HOME_TITLE = "Hold the home or power button"
    const val MAKE_ASSISTANT = "Make Atlas the assistant"
    const val ASSISTANT_SETTINGS = "Open Android's assistant settings"
    const val SCREEN_SETTING = "Let it read the screen (Security)"

    /** What holding the home button does now. */
    fun home(assistant: Boolean, readsScreen: Boolean): String = when {
        !assistant -> "Atlas is not this phone's assistant yet."
        !readsScreen ->
            "On: it opens Atlas. It does not read the screen, so you cannot ask about " +
                "what is in front of you."
        else ->
            "On: it opens Atlas with the screen in front, so you can ask about it. " +
                "\"Show what Atlas sees\" lists what it read."
    }

    const val PANEL_TITLE = "Small panel over other apps"
    const val PANEL =
        "Holding the button opens a small Atlas panel instead of the whole app. It never " +
            "shows over the lock screen and never answers approval cards."
    const val PANEL_LISTEN_TITLE = "Listen as it opens"
    const val PANEL_LISTEN = "The microphone starts by itself and stops when you pause."

    const val READS_TITLE = "Atlas reads to you"
    const val READS =
        "Atlas reads out loud by itself, so anyone near you hears it. With the phone " +
            "locked it reads no details."
    const val CAR_TITLE = "When your car connects"
    const val CAR = "Reads your brief. Choose your car below."
    const val HEADPHONES_TITLE = "When your headphones connect"
    const val HEADPHONES = "Reads what you missed. Choose your headphones below."
    const val NIGHT_TITLE = "When you plug in at night"
    const val NIGHT = "Reads what you missed, once, between 9 PM and 4 AM. Not while Do Not Disturb is on."
    const val PICK_CAR = "Choose your car"
    const val PICK_HEADPHONES = "Choose your headphones"
    const val NONE_CONNECTED =
        "No Bluetooth audio is connected right now. Connect it, then tap here again."

    const val SHARE_TITLE = "Share from any app"
    const val SHARE =
        "Tap Share, then Atlas. For words, Atlas may also be in the top row of the share " +
            "sheet. It waits in the chat box until you tap Send."

    const val SELECT_TITLE = "Highlight words"
    const val SELECT =
        "Select text in another app, then pick \"Ask Atlas\" or \"Rewrite with Atlas\" " +
            "in the menu (it can be behind the three dots)."

    const val TILE_TITLE = "Quick Settings tile"
    const val TILE = "Pull down from the top of the screen and tap Atlas Live."
    const val ADD_TILE = "Add the Atlas Live tile"
    const val MORE_TILES = "Set up the other tiles"

    /** What Android answered to "add this tile?" (StatusBarManager's codes; null: it could not ask). */
    fun tile(result: Int?): String = when (result) {
        2 -> "The Atlas Live tile was added."
        1 -> "The Atlas Live tile is already there."
        0 -> "The tile was not added."
        else ->
            "Android could not add the tile from here. Pull the panel down, tap the pencil " +
                "or Edit, and drag Atlas Live in."
    }

    const val WIDGET_TITLE = "Home screen widget"
    const val WIDGET = "A widget on the home screen gets you to Atlas in one tap."
    const val ADD_WIDGET = "Add an Atlas widget"

    const val AUTO_TITLE = "Atlas in Android Auto"
    const val AUTO =
        "Play \"Brief me\" or \"What did I miss?\" from the car screen. Passengers hear it, " +
            "even with the phone locked. It only reads."
    const val AUTO_HOW =
        "Also needed once: in Android Auto's settings, tap Version until developer settings " +
            "appear, then turn on Unknown sources."

    const val NEEDS_PC =
        "The small panel, reading to you and Android Auto need your PC, so they are not " +
            "offered while this phone is set up without one."

    const val LOCK_TITLE = "Lock screen"
    const val LOCK =
        "Add the \"Atlas counts\" widget to your lock screen to see how many things wait. " +
            "It shows numbers only, and no other Atlas widget can go there."

    const val ICON_TITLE = "Hold the app icon"
    const val ICON = "Touch and hold the Atlas icon for Talk, Live, Note and more."

    const val FLOATING_TITLE = "Floating Atlas"
    const val FLOATING = "A small face that stays on top of other apps."
    const val FLOATING_SETTING = "Set up Floating Atlas"
}
