package com.jarvis.client

import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * Every widget button must survive the release build's shrinker (R8).
 *
 * Glance creates a button's ActionCallback by name, using its empty
 * constructor. Without a keep rule R8 removes that constructor and the button
 * silently does nothing on the phone (found in a field test on 2026-12-27).
 * Debug builds are not shrunk, so only the rule itself can be checked here.
 */
class WidgetButtonKeepRuleTest {

    private fun rules(): String {
        var dir: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        while (dir != null) {
            val f = File(dir, "jarvis-client/app/proguard-rules.pro")
            if (f.isFile) return f.readText()
            dir = dir.parentFile
        }
        error("proguard-rules.pro not found")
    }

    @Test
    fun widgetButtonHandlersKeepTheirConstructor() {
        val rule = Regex(
            "-keep class \\* implements androidx\\.glance\\.appwidget\\.action\\.ActionCallback \\{\\s*<init>\\(\\);\\s*\\}",
        )
        assertTrue("widget buttons will crash in the release APK", rule.containsMatchIn(rules()))
    }
}
