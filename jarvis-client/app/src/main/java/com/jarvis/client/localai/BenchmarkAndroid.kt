package com.jarvis.client.localai

import android.content.Context
import android.os.Debug
import java.io.File

/**
 * The Android half of the speed test: one private file for the history, and a
 * read of this app's own memory use. Nothing here touches the network or any
 * other app, and no permission is needed.
 */
object BenchmarkAndroid {

    private const val FILE_NAME = "local_ai_benchmarks.json"

    fun history(context: Context): BenchmarkHistory {
        val target = File(context.filesDir, FILE_NAME)
        return BenchmarkHistory(
            object : BenchmarkFile {
                override fun read(): String? = if (target.isFile) target.readText() else null

                override fun write(text: String) {
                    target.writeText(text)
                }
            },
        )
    }

    /** The app's proportional memory use, which counts the model's mapped pages once. */
    fun memory(): MemoryProbe = MemoryProbe {
        val info = Debug.MemoryInfo()
        runCatching { Debug.getMemoryInfo(info) }
        info.totalPss.toLong() * 1024L
    }
}
