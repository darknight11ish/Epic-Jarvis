package com.jarvis.client

import android.accessibilityservice.AccessibilityService
import android.graphics.Rect
import android.os.ParcelFileDescriptor
import android.view.accessibility.AccessibilityNodeInfo
import androidx.activity.compose.setContent
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.safeDrawingPadding
import androidx.compose.ui.Modifier
import androidx.test.core.app.ActivityScenario
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import com.jarvis.client.face.Palette
import com.jarvis.client.ui.screens.StoryScreen
import com.jarvis.client.ui.theme.JarvisTheme
import com.jarvis.client.ui.theme.Themes
import java.io.ByteArrayOutputStream
import java.net.InetAddress
import java.net.ServerSocket
import java.net.Socket
import kotlin.concurrent.thread
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test
import org.junit.runner.RunWith

/**
 * Pictures of the Story desk screens on the CI emulator, so they can be LOOKED at.
 *
 * The real screens, the real controller and the real HTTP client run against a stand-in PC
 * in this process, which answers with replies recorded from the real desk code over a
 * made-up family (assets/story/). Runs in the `face-shots` job, which gates nothing. Screens
 * are moved between by pressing their words, as an accessibility service would.
 *
 * It fails only if the desk never showed the family: anything else that could not be
 * reached is written to manifest.txt and the other pictures are still taken.
 */
@RunWith(AndroidJUnit4::class)
class StoryShotTest {

    private val context get() = ApplicationProvider.getApplicationContext<android.content.Context>()
    private val instrumentation get() = InstrumentationRegistry.getInstrumentation()
    private val manifest = StringBuilder()
    private val asked = mutableListOf<String>()

    @Test
    fun photographTheStoryDesk() {
        // Only when the job asks for this class by name. The smoke job runs everything else,
        // and its notClass list did not keep this out; pictures must never gate the APK.
        assumeTrue(InstrumentationRegistry.getArguments().getString("class").orEmpty().contains("StoryShotTest"))
        shell("mkdir -p $SHOT_DIR")
        val replies = listOf("desk", "person", "recording", "page").associateWith { name ->
            instrumentation.context.assets.open("story/$name.json").use { it.readBytes() }
        }
        val server = ServerSocket(0, 50, InetAddress.getByName("127.0.0.1"))
        thread(isDaemon = true) {
            while (!server.isClosed) {
                val socket = runCatching { server.accept() }.getOrNull() ?: break
                thread(isDaemon = true) { runCatching { answer(socket, replies) } }
            }
        }
        var sawFamily = false
        try {
            JarvisRuntime.initialize(context)
            JarvisRuntime.settings.setHost("127.0.0.1:${server.localPort}")
            JarvisRuntime.tokens.setToken("instrumentation-test-token")
            ActivityScenario.launch(MainActivity::class.java).use { scenario ->
                scenario.onActivity { activity ->
                    activity.setContent {
                        JarvisTheme(chrome = Themes.DEFAULT, idleColor = Palette.ICE_3) {
                            StoryScreen(
                                canAct = true,
                                privateHidden = false,
                                showPrivateBusy = false,
                                onShowPrivate = {},
                                onBack = {},
                                modifier = Modifier.fillMaxSize().background(Themes.DEFAULT.well).safeDrawingPadding(),
                            )
                        }
                    }
                }
                sawFamily = waitFor("Nana")  // the card shows what the family calls her
                shot("01-desk")
                press("Nana")
                waitFor("Board")
                shot("02-person-talk")
                for ((i, tab) in listOf("Board", "Listen", "Write", "More").withIndex()) {
                    press(tab)
                    shot("0${i + 3}-${tab.lowercase()}")
                }
                press("Write")
                press("Write", top = true)  // the first page's own button, not the tab
                manifest.append("after Write: ${onScreen()}\n")
                synchronized(asked) { asked.forEach { manifest.append("asked: $it\n") } }
                shot("07-page")

                // The deeper screens: each one is opened, photographed and left again.
                press("Editor")
                shot("08-editor")
                back()
                back()
                press("More")
                for ((i, button) in listOf("Check in", "Finish the story", "Print family copies", "Book cover").withIndex()) {
                    press(button, top = true)
                    shot("${"%02d".format(9 + i)}-${button.lowercase().replace(' ', '-')}")
                    back()
                    press("More")
                }
                press("Listen")
                press("Open")
                shot("13-recording")
                back()
                press("Board")
                press("Think with me")
                shot("14-think-with-me")
            }
        } finally {
            server.close()
            writeViaShell("manifest.txt", manifest.toString().toByteArray())
        }
        assertTrue("the desk never showed the made-up family:\n$manifest", sawFamily)
    }

    /**
     * The other screens that changed lately: Settings and its search, and the home screen's
     * notice when the PC cannot be reached. Same job, same rule: pictures, never a gate.
     */
    @Test
    fun photographOtherScreens() {
        assumeTrue(InstrumentationRegistry.getArguments().getString("class").orEmpty().contains("StoryShotTest"))
        shell("mkdir -p $SHOT_DIR")
        // Nothing listens here once it is closed: a PC that cannot be reached.
        val dead = ServerSocket(0, 1, InetAddress.getByName("127.0.0.1")).let { s -> s.localPort.also { s.close() } }
        try {
            JarvisRuntime.initialize(context)
            JarvisRuntime.settings.setHost("127.0.0.1:$dead")
            JarvisRuntime.tokens.setToken("instrumentation-test-token")
            ActivityScenario.launch(MainActivity::class.java).use {
                Thread.sleep(6_000)
                shot("20-home-pc-off")
                type("Hello")
                press("Send")
                Thread.sleep(8_000)
                shot("21-home-pc-off-sent")
                press("Settings")
                shot("22-settings")
                for ((i, words) in listOf("voice", "hey Atlas", "dark mode").withIndex()) {
                    type(words)
                    shot("${23 + i}-search-${words.lowercase().replace(' ', '-')}")
                }
            }
        } finally {
            writeViaShell("manifest-screens.txt", manifest.toString().toByteArray())
        }
    }

    /** Puts [words] into the first box on screen that takes typing. */
    private fun type(words: String) {
        fun box(node: AccessibilityNodeInfo?): AccessibilityNodeInfo? {
            if (node == null) return null
            node.refresh()
            if (node.isEditable) return node
            for (i in 0 until node.childCount) box(node.getChild(i))?.let { return it }
            return null
        }
        val args = android.os.Bundle()
        args.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, words)
        if (box(instrumentation.uiAutomation.rootInActiveWindow)?.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, args) != true) {
            manifest.append("could not type: $words. On screen: ${onScreen()}\n")
        }
        Thread.sleep(2_000)
    }

    private fun answer(socket: Socket, replies: Map<String, ByteArray>) = socket.use { s ->
        val input = s.getInputStream()
        val head = StringBuilder()
        while (!head.endsWith("\r\n\r\n")) {
            val c = input.read()
            if (c < 0) return
            head.append(c.toChar())
        }
        val length = Regex("(?i)content-length: *(\\d+)").find(head)?.groupValues?.get(1)?.toInt() ?: 0
        var left = length
        while (left > 0) {
            val n = input.skip(left.toLong()).toInt()
            if (n <= 0) break
            left -= n
        }
        val line = head.lineSequence().first()
        synchronized(asked) { asked += line }
        val what = Regex("what=(\\w+)").find(line)?.groupValues?.get(1)
        val found = if ("/api/stories" in line) replies[what] else null
        val posted = line.startsWith("POST /api/stories")
        val body = found ?: if (posted) """{"ok":true,"said":""}""".toByteArray() else "{}".toByteArray()
        val status = if (found != null || posted) "200 OK" else "404 Not Found"
        val out = ByteArrayOutputStream()
        out.write(
            ("HTTP/1.1 $status\r\nContent-Type: application/json\r\nContent-Length: ${body.size}\r\n" +
                "Connection: close\r\n\r\n").toByteArray(),
        )
        out.write(body)
        s.getOutputStream().write(out.toByteArray())
    }

    /** Every node on screen whose words or description are exactly [words]. */
    private fun find(words: String): List<AccessibilityNodeInfo> {
        val found = mutableListOf<AccessibilityNodeInfo>()
        fun walk(node: AccessibilityNodeInfo?) {
            if (node == null) return
            node.refresh() // the cached copy can still show the screen before last
            if (node.text?.toString() == words || node.contentDescription?.toString() == words) found += node
            for (i in 0 until node.childCount) walk(node.getChild(i))
        }
        walk(instrumentation.uiAutomation.rootInActiveWindow)
        return found
    }

    private fun waitFor(words: String): Boolean {
        repeat(60) {
            if (find(words).isNotEmpty()) return true
            Thread.sleep(500)
        }
        manifest.append("never appeared: $words. On screen: ${onScreen()}\n")
        return false
    }

    /** The words on screen, to say why something was not there. */
    private fun onScreen(): String {
        val words = mutableListOf<String>()
        fun walk(node: AccessibilityNodeInfo?) {
            if (node == null) return
            node.refresh() // the cached copy can still show the screen before last
            (node.text ?: node.contentDescription)?.let { words += it.toString() }
            for (i in 0 until node.childCount) walk(node.getChild(i))
        }
        val root = instrumentation.uiAutomation.rootInActiveWindow
        walk(root)
        return "${root?.packageName}: ${words.take(25).joinToString(" | ")}"
    }

    /** Presses the LAST match, so the bar at the bottom wins over a heading; [top] picks the highest on screen. */
    private fun press(words: String, top: Boolean = false) {
        var node = if (top) find(words).minByOrNull { Rect().also(it::getBoundsInScreen).top } else find(words).lastOrNull()
        while (node != null && !node.isClickable) node = node.parent
        if (node?.performAction(AccessibilityNodeInfo.ACTION_CLICK) != true) {
            manifest.append("could not press: $words\n")
        }
        Thread.sleep(2_000)
    }

    /** The phone's own Back button. What is showing afterwards is written down. */
    private fun back() {
        instrumentation.uiAutomation.performGlobalAction(AccessibilityService.GLOBAL_ACTION_BACK)
        Thread.sleep(2_000)
        manifest.append("back -> ${onScreen()}\n")
    }

    private fun shot(name: String) {
        Thread.sleep(1_000)
        val bitmap = instrumentation.uiAutomation.takeScreenshot()
        if (bitmap == null) {
            manifest.append("no screenshot: $name\n")
            return
        }
        // Small and in JPEG, because the pictures are also printed into the job's log.
        val small = android.graphics.Bitmap.createScaledBitmap(bitmap, bitmap.width / 2, bitmap.height / 2, true)
        val bytes = ByteArrayOutputStream()
        small.compress(android.graphics.Bitmap.CompressFormat.JPEG, 70, bytes)
        writeViaShell("$name.jpg", bytes.toByteArray())
        manifest.append("$name.jpg\n")
    }

    private fun shell(cmd: String) {
        val pfd = instrumentation.uiAutomation.executeShellCommand(cmd)
        ParcelFileDescriptor.AutoCloseInputStream(pfd).use { it.readBytes() }
    }

    private fun writeViaShell(name: String, bytes: ByteArray) {
        val fds = instrumentation.uiAutomation.executeShellCommandRw("dd of=$SHOT_DIR/$name")
        ParcelFileDescriptor.AutoCloseOutputStream(fds[1]).use { it.write(bytes) }
        ParcelFileDescriptor.AutoCloseInputStream(fds[0]).use { it.readBytes() }
    }

    private companion object {
        const val SHOT_DIR = "/data/local/tmp/jarvis-story-shots"
    }
}
