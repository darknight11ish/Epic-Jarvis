package com.jarvis.client

import com.jarvis.client.net.StoryDesk
import com.jarvis.client.ui.screens.StoryTreeShape
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** The story tree's geometry. It does not see the drawing or watch it move. */
class StoryTreeShapeTest {
    private val seeds = longArrayOf(1, 2, 3, 77, 808, 4242, 918273, 123456789, 3000000000, 4294967295)

    private fun tree(
        stage: Int = 7, seed: Long = 123456789, roots: Int = 9, branches: Int = 3, leaves: Int = 120,
        blossoms: Int = 4, fruit: Int = 3,
    ) = StoryDesk.Tree(stage, 8, "A sapling", "", "", roots, branches, leaves, blossoms, fruit, seed)

    private fun full(seed: Long) =
        tree(seed = seed, roots = 500, branches = 40, leaves = 400, blossoms = 400, fruit = 400)

    private fun points(s: StoryTreeShape.Shape) = s.d.flatMap { cmd -> cmd.v.chunked(2) }

    @Test
    fun theSameTreeIsDrawnTheSameEveryTime() {
        for (stage in 0..7) {
            assertEquals(
                StoryTreeShape.build(tree(stage), stage.toDouble()),
                StoryTreeShape.build(tree(stage), stage.toDouble()),
            )
        }
        assertNotEquals(StoryTreeShape.build(tree(), 7.0), StoryTreeShape.build(tree(seed = 5), 7.0))
    }

    @Test
    fun everythingStaysInsideThePicture() {
        for (seed in seeds) {
            for (t in listOf(tree(seed = seed), full(seed), tree(seed = seed, branches = 1, leaves = 0))) {
                for (step in 0..14) {
                    val scene = StoryTreeShape.build(t, step / 2.0)
                    for (s in scene.groups.flatMap { it.shapes }) {
                        assertTrue("opacity ${s.op}", s.op in 0.0..1.0)
                        for ((x, y) in points(s)) {
                            assertTrue("seed $seed step $step at $x,$y", x in 0.0..400.0 && y in 0.0..400.0)
                        }
                    }
                }
            }
        }
    }

    @Test
    fun itOnlyGrows() {
        for (i in 1..70) assertTrue(StoryTreeShape.height(i / 10.0) >= StoryTreeShape.height((i - 1) / 10.0) - 1e-9)
        for (seed in seeds) {
            var top = 400.0
            for (stage in 1..7) {
                val scene = StoryTreeShape.build(tree(stage, seed), stage.toDouble())
                val wood = scene.groups.first { it.name == "wood" }.shapes.flatMap { points(it) }
                val now = wood.minOf { it[1] }
                assertTrue("stage $stage seed $seed", now <= top + 0.01)
                top = now
            }
        }
    }

    @Test
    fun aLongerStoryMakesABiggerFullerTree() {
        // words in one, two and three long chapters, then a full book
        val sizes = listOf(35, 1500, 3000, 4500, 12000).map { kotlin.math.sqrt(it / 12000.0).coerceAtMost(1.0) }
        for (seed in seeds) {
            for (stage in 3..7) {
                var top = 400.0
                var painted = 0
                for (fullness in sizes) {
                    val scene = StoryTreeShape.build(tree(stage, seed).copy(fullness = fullness), stage.toDouble())
                    val wood = scene.groups.first { it.name == "wood" }.shapes.flatMap { points(it) }
                    val now = wood.minOf { it[1] }
                    val count = scene.groups.sumOf { it.shapes.size }
                    assertTrue("stage $stage seed $seed fullness $fullness is no taller", now < top - 1)
                    assertTrue("stage $stage seed $seed fullness $fullness has less on it", count >= painted)
                    top = now
                    painted = count
                }
            }
        }
        for (f in listOf(0.0, 0.05, 0.5)) {
            for (i in 1..70) {
                assertTrue(StoryTreeShape.height(i / 10.0, f) >= StoryTreeShape.height((i - 1) / 10.0, f) - 1e-9)
            }
        }
    }

    @Test
    fun aChosenTreeLooksLikeWhatWasChosen() {
        val fruitTrees = listOf("orange", "avocado", "coffee", "blossom")
        val kinds = fruitTrees + listOf("oak", "willow", "maple")
        fun hasFruit(kind: String, stage: Int) = StoryTreeShape.build(tree(stage, fruit = 0).copy(kind = kind), stage.toDouble())
            .groups.any { it.name.startsWith("fruit") && it.shapes.isNotEmpty() }
        for (kind in fruitTrees) assertTrue("$kind in leaf has fruit", hasFruit(kind, 5) && !hasFruit(kind, 3))
        for (kind in listOf("atlas", "oak", "willow", "maple")) assertTrue(kind, !hasFruit(kind, 7))
        assertEquals(kinds.size, kinds.map { StoryTreeShape.build(tree().copy(kind = it), 7.0) }.distinct().size)
        for (other in listOf("atlas", "", "pine")) {
            assertEquals(StoryTreeShape.build(tree(), 7.0), StoryTreeShape.build(tree().copy(kind = other), 7.0))
        }
        for (kind in kinds) {
            for (seed in seeds) {
                for (stage in 0..7) {
                    val t = full(seed).copy(kind = kind)
                    val scene = StoryTreeShape.build(t, stage.toDouble())
                    for (s in scene.groups.flatMap { it.shapes }) {
                        for ((x, y) in points(s)) {
                            assertTrue("$kind seed $seed stage $stage at $x,$y", x in 0.0..400.0 && y in 0.0..400.0)
                        }
                    }
                    val big = scene.groups.sumOf { it.shapes.size }
                    val little = StoryTreeShape.build(t, stage.toDouble(), small = true).groups.sumOf { it.shapes.size }
                    assertTrue("$kind stage $stage: $big", big < 1500)
                    assertTrue("small $kind stage $stage: $little", little < 750)
                }
            }
        }
    }

    @Test
    fun oneLimbForEachRecordingAndFruitOnlyForAgreedPages() {
        fun crowns(n: Int) = StoryTreeShape.build(tree(branches = n), 7.0).groups.count { it.name.startsWith("crown") }
        assertEquals(6, crowns(5)) // five limbs and the top
        assertEquals(2, crowns(1))
        assertTrue(StoryTreeShape.build(tree(fruit = 0), 7.0).groups.none { it.name.startsWith("fruit") })
        assertTrue(StoryTreeShape.build(tree(), 7.0).groups.any { it.name.startsWith("fruit") })
    }

    @Test
    fun itStaysCheapAndAThumbnailIsCheaper() {
        for (seed in seeds) {
            for (stage in 0..7) {
                val big = StoryTreeShape.build(full(seed), stage.toDouble()).groups.sumOf { it.shapes.size }
                val thumb = StoryTreeShape.build(full(seed), stage.toDouble(), small = true)
                val little = thumb.groups.sumOf { it.shapes.size }
                assertTrue("stage $stage: $big", big < 1500)
                assertTrue("small stage $stage: $little", little < 750)
            }
        }
    }

    @Test
    fun whatAScreenReaderSays() {
        assertEquals("Nana's story tree: a sapling", StoryTreeShape.label(tree(), "Nana"))
        assertEquals("Story tree: a sapling", StoryTreeShape.label(tree()))
    }

    @Test
    fun theSwayIsVeryLight() {
        for (turn in 0..9) {
            for (i in 0..200) assertTrue(kotlin.math.abs(StoryTreeShape.sway(turn, i / 10.0)) <= 1.0f)
        }
    }
}
