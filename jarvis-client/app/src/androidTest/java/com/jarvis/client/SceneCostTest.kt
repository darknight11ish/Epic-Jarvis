package com.jarvis.client

import android.graphics.Bitmap
import android.graphics.Canvas
import android.graphics.PorterDuff
import android.graphics.RectF
import android.os.Debug
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import com.jarvis.client.face.CanvasScene
import com.jarvis.client.face.SceneStage
import com.jarvis.client.face.placeSky
import org.junit.Test
import org.junit.runner.RunWith

/** SCRATCH: what one picture of each place costs the processor, drawn as Scenery's Reel does. */
@RunWith(AndroidJUnit4::class)
class SceneCostTest {
    @Test
    fun costs() {
        SceneStage.load(ApplicationProvider.getApplicationContext())
        val until = System.currentTimeMillis() + 20_000
        while (!SceneStage.ready && System.currentTimeMillis() < until) Thread.sleep(50)
        val s = checkNotNull(SceneStage.scene)
        val px = 840
        val log = StringBuilder("places=${(s.value("P") as Map<*, *>).size}")
        val b = Bitmap.createBitmap(px, px, Bitmap.Config.ARGB_8888)
        for (id in listOf("meadow", "beach", "oldtree", "rain", "snow", "seawall", "bamboo", "waterfall")) {
            val live = ((s.value("P") as Map<*, *>)[id] as Map<*, *>)["live"]
            val t0 = Debug.threadCpuTimeNanos()
            val far = SceneStage.painting(s, id, px)
            val once = (Debug.threadCpuTimeNanos() - t0) / 1e6
            val sky = placeSky(0.0, if (id == "seawall" || id == "rain") 1.0 else 0.0, 0.2, true, 23)
            var sum = 0.0; var sumSky = 0.0; var bare = 0.0
            val n = 60
            for (i in 0 until n + 10) {
                val a = Debug.threadCpuTimeNanos()
                val g = Canvas(b)
                g.drawColor(0, PorterDuff.Mode.CLEAR)
                g.scale(px / 560f, px / 560f)
                g.drawBitmap(far, null, RectF(0f, 0f, 560f, 560f), android.graphics.Paint(android.graphics.Paint.FILTER_BITMAP_FLAG))
                val c = Debug.threadCpuTimeNanos()
                val sc = CanvasScene(g)
                s.run(live, sc, 560, 100.0 + i / 12.0)
                val d = Debug.threadCpuTimeNanos()
                s.call("sky", sc, id, sky, 560, 100.0 + i / 12.0)
                val e = Debug.threadCpuTimeNanos()
                if (i >= 10) { bare += (c - a) / 1e6; sum += (d - c) / 1e6; sumSky += (e - d) / 1e6 }
            }
            log.append("\nCOST %s once=%.1f ms copy=%.2f live=%.2f sky=%.2f".format(id, once, bare / n, sum / n, sumSky / n))
        }
        org.junit.Assert.fail("DIAG $log")
    }
}
