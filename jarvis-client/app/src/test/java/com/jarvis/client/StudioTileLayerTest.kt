package com.jarvis.client

import java.io.File
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * The Face studio's tiles of one animal are all one size. They must not share
 * an offscreen picture, or every tile shows whichever was drawn last (seen on
 * the owner's phone, 2026-12-24). Read from the source: a RenderNode cannot be
 * made on the JVM.
 */
class StudioTileLayerTest {

    private fun source(name: String): String =
        File("src/main/java/com/jarvis/client/face/$name").readText()

    @Test
    fun every_tile_brings_its_own_picture() {
        assertTrue(source("FaceView.kt").contains("ownLayer = OwnLayer()"))
        assertTrue(source("CritterFaces.kt").contains("val own = f.ownLayer"))
    }
}
