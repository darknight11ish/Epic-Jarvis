package com.jarvis.client

import com.jarvis.client.net.Entities
import com.jarvis.client.net.GalaxyLook
import com.jarvis.client.net.GalaxyPicture
import com.jarvis.client.net.JarvisJson
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.double
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import kotlin.math.abs
import kotlin.math.sqrt

/**
 * The phone's Galaxy PICTURE - the pure half ([GalaxyPicture]); no Compose, no
 * emulator, no network.
 *
 * The picture is not a new picture. It is the desktop's Galaxy, drawn with the
 * desktop's own deterministic `zen-ring` layout: the best-known name at the
 * centre, the rest on R=108, and a list too large for that halo growing outward
 * at 24. `contract/galaxy-picture-cases.json` was written by
 * tools/gen_galaxy_picture_cases.py, which runs the REAL desktop modules
 * (`jarvis-desktop/src/galaxy-view.js` orderedEntities/buildEntityGraph and
 * `jarvis-desktop/src/galaxy-presets.js` layoutZenRing) and records the
 * positions, radii and links they compute. So the first test below is the one
 * that matters: it holds the Kotlin port to the JavaScript's own numbers - name
 * for name, link for link, position for position - not to "a layout that looks
 * reasonable".
 *
 * The rest pins what the picture promises around those numbers: the same list
 * always draws the same picture, whatever order the PC sent it in; 48 names are
 * drawn out of the real total; a fact naming more than
 * [Entities.MAX_NAMES_PER_FACT] names is a list, not a connection; a dot's
 * radius is the desktop's own weight-plus-share formula; and the canvas fit,
 * the hit test and the no-overlap fallback each behave the same way twice.
 *
 * Two more pin the PLATE's wiring against its own source, the way
 * `PhoneGalaxyTest` holds the read-only rule: the picture sits INSIDE the
 * hidden-lists gate (a hidden phone must not draw names) and above the band,
 * a past as-of date hides it with the band (whose counts are then that date's),
 * and it adds no control, write, route, drag or animation of its own.
 *
 * Three more close the gaps a mutation review found: the ranking's three
 * tie-breaks are each the only answer for a pair built so the id, the input
 * order and the case-insensitive comparison all point the other way; a fact id
 * repeated on one name counts once (the desktop's `buildEntityGraph` rule); and
 * a name opened from a dot reads its connections over the unfiltered list, so
 * the number the dot announced is the number the panel shows.
 *
 * NOT-TESTABLE here (no emulator): what the picture actually looks like on a
 * phone, and how a tap feels. Those stay field-test rows - never a pass.
 */
class GalaxyPictureTest {

    private val main = "jarvis-client/app/src/main/java/com/jarvis/client/"

    private val doc: JsonObject = run {
        val text = requireNotNull(javaClass.classLoader?.getResource("contract/galaxy-picture-cases.json")) {
            "contract/galaxy-picture-cases.json is missing - run tools/gen_galaxy_picture_cases.py"
        }.readText()
        JarvisJson.parseToJsonElement(text) as JsonObject
    }

    private val cases: List<JsonObject> = doc["cases"]!!.jsonArray.map { it.jsonObject }

    private fun caseName(case: JsonObject): String = case["name"]!!.jsonPrimitive.content

    private fun case(name: String): JsonObject =
        cases.firstOrNull { caseName(it) == name } ?: error("the fixture has no \"$name\" case")

    /**
     * The fixture's entities, read by the same parser the app reads its answer
     * with - so this also holds [Entities.parse] to the shape the fixture uses.
     */
    private fun entitiesOf(case: JsonObject): List<Entities.Entity> {
        val body = JsonObject(mapOf("entities" to case["entities"]!!))
        return requireNotNull(Entities.parse(body)) {
            "case \"${caseName(case)}\" entities do not parse"
        }
    }

    /** A screen dot with only the fields [GalaxyPicture.hit] reads. */
    private fun screenDot(id: String, x: Float, y: Float, r: Float) =
        GalaxyPicture.ScreenDot(
            id = id,
            name = id,
            group = "person",
            facts = 1,
            shared = 0,
            x = x,
            y = y,
            r = r,
        )

    // ------------------------------- the desktop's own numbers (the point) ---

    @Test
    fun everyCaseIsTheDesktopsOwnPicture() {
        assertEquals(listOf("names", "cap", "thirteen"), cases.map { caseName(it) })

        for (case in cases) {
            val name = caseName(case)
            val entities = entitiesOf(case)
            val picture = GalaxyPicture.build(entities)

            // The names drawn, in the desktop's order - the cap included.
            val orderedIds = case["ordered_ids"]!!.jsonArray.map { it.jsonPrimitive.content }
            assertEquals("$name: drawn names", orderedIds, picture.dots.map { it.id })
            assertEquals("$name: the real total", case["total"]!!.jsonPrimitive.int, picture.total)

            // The desktop's own positions and radii, one node per drawn name.
            val nodes = case["nodes"]!!.jsonArray.map { it.jsonObject }
            assertEquals("$name: one node per drawn name", orderedIds.size, nodes.size)
            for (i in nodes.indices) {
                val node = nodes[i]
                val dot = picture.dots[i]
                assertEquals("$name: node $i is the wrong name", node["id"]!!.jsonPrimitive.content, dot.id)
                assertEquals("$name: node $i x", node["x"]!!.jsonPrimitive.double, dot.x, 1e-6)
                assertEquals("$name: node $i y", node["y"]!!.jsonPrimitive.double, dot.y, 1e-6)
                assertEquals("$name: node $i radius", node["r"]!!.jsonPrimitive.double, dot.radius, 1e-6)
            }

            // The desktop's own links: the same pairs, at the same strength, in
            // the same order. A port that drew a reasonable picture but joined
            // the wrong names would still fail here.
            val links = case["links"]!!.jsonArray.map {
                val link = it.jsonObject
                Triple(
                    link["source"]!!.jsonPrimitive.content,
                    link["target"]!!.jsonPrimitive.content,
                    link["shared"]!!.jsonPrimitive.int,
                )
            }
            assertEquals(
                "$name: links",
                links,
                picture.edges.map { Triple(it.source, it.target, it.shared) },
            )
            assertEquals("$name: connections", links.size, picture.connections)
        }
    }

    /**
     * Every look the desktop builds, at the desktop's own numbers.
     *
     * The phone's eight layouts are a PORT, and a port is only honest if it can
     * be checked against the original - so this compares
     * [com.jarvis.client.net.GalaxyLayouts]'s positions with the ones
     * `galaxy-presets.js` computed for the same names, look by look, name by
     * name. The fixture's `look_ids` come from that module's own
     * `BUILT_PRESETS`, so a look the desktop adds and this phone has never
     * heard of fails here, naming it, instead of quietly drawing the zen ring.
     */
    @Test
    fun everyLookIsTheDesktopsOwnLayout() {
        val ids = doc["look_ids"]!!.jsonArray.map { it.jsonPrimitive.content }
        assertEquals(
            "the phone draws every look the desktop builds",
            ids,
            com.jarvis.client.net.GalaxyLayouts.LOOKS,
        )

        for (case in cases) {
            val name = caseName(case)
            val entities = entitiesOf(case)
            val looks = case["looks"]!!.jsonObject
            val kept = GalaxyPicture.ordered(entities)
            for (look in ids) {
                val want = looks[look]?.jsonArray ?: error("$name: no \"$look\" positions")
                val got = com.jarvis.client.net.GalaxyLayouts.layout(look, kept)
                    ?: error("$name: GalaxyLayouts does not draw \"$look\"")
                assertEquals("$name/$look: one point per name", want.size, got.size)
                for (i in want.indices) {
                    val pair = want[i].jsonArray
                    assertEquals(
                        "$name/$look: point $i x",
                        pair[0].jsonPrimitive.double,
                        got[i].x,
                        1e-6,
                    )
                    assertEquals(
                        "$name/$look: point $i y",
                        pair[1].jsonPrimitive.double,
                        got[i].y,
                        1e-6,
                    )
                }
            }
        }
    }

    /**
     * A look this phone cannot draw is SAID, never silently swapped.
     *
     * `docs/APPEARANCE-SYNC-PROPOSAL.md` §2 is the rule: a phone quietly showing
     * one face while the desktop shows another is the same private-language
     * problem the shared document exists to end, and it is worse than an error
     * because it looks like it worked. So [GalaxyPicture.Picture] keeps both the
     * look that was ASKED for and the one that was DRAWN, and the plate reads
     * the difference.
     */
    @Test
    fun aLookThisPhoneLacksIsSaidOutLoudNotSubstituted() {
        val entities = entitiesOf(case("names"))

        val zen = GalaxyPicture.build(entities, "zen-ring")
        assertEquals("zen-ring", zen.look)
        assertEquals("zen-ring", zen.drawn)
        assertFalse(zen.lookSubstituted)

        val unknown = GalaxyPicture.build(entities, "hypercube")
        assertEquals("hypercube", unknown.look)
        assertEquals(GalaxyPicture.CONSTELLATION, unknown.drawn)
        assertTrue(unknown.lookSubstituted)

        // The constellation is the desktop's force simulation, which this phone
        // does not run - so it is the zen ring, unchanged from before the look
        // was shared, and it does not claim to be a look it is not.
        val plain = GalaxyPicture.build(entities)
        assertEquals(GalaxyPicture.CONSTELLATION, plain.drawn)
        assertFalse(plain.lookSubstituted)
        assertEquals(zen.dots, plain.dots)
    }

    /**
     * The phone's own list of looks is the desktop module's list - ids AND
     * labels.
     *
     * The Appearance screen shows these labels and posts these ids, so a look
     * renamed on the desktop must not stay stale here: `galaxy-presets.js` is
     * the one list, the fixture is written from it, and this compares the
     * phone's copy with it.
     */
    @Test
    fun thePhonesLookListIsTheDesktopsOwn() {
        val want = doc["looks"]!!.jsonArray.map {
            val look = it.jsonObject
            look["id"]!!.jsonPrimitive.content to look["label"]!!.jsonPrimitive.content
        }
        assertEquals(
            want,
            com.jarvis.client.net.GalaxyLook.BUILT.map { it.id to it.label },
        )
        // The desktop's default is a look but not a flat layout, so it is
        // offered by the picker and is NOT one of the eight the phone draws.
        assertTrue(
            com.jarvis.client.net.GalaxyLook.Constellation !in
                com.jarvis.client.net.GalaxyLook.BUILT,
        )
        // A value the desktop does not recognise is the constellation there
        // (`storedPreset`), so it is the constellation here.
        assertEquals(
            com.jarvis.client.net.GalaxyLook.Constellation,
            com.jarvis.client.net.GalaxyLook.byId("hypercube"),
        )
        assertEquals(
            com.jarvis.client.net.GalaxyLook.byId("dna-helix"),
            com.jarvis.client.net.GalaxyLook.byId("dna-helix"),
        )
    }

    /**
     * The picker shows the desktop's three featured looks first and folds the
     * rest under "More looks" (the owner's choice, 2026-11-30). Nothing may
     * drop out: the two groups together are every look, once each.
     */
    @Test
    fun theFeaturedLooksAreTheDesktopsAndNoLookIsLost() {
        val want = doc["featured"]!!.jsonArray.map { it.jsonPrimitive.content }
        assertEquals(want, GalaxyLook.FEATURED.map { it.id })
        val all = GalaxyLook.FEATURED + GalaxyLook.MORE
        assertEquals(GalaxyLook.entries.size, all.size)
        assertEquals(GalaxyLook.entries.toSet(), all.toSet())
        assertTrue(GalaxyLook.Constellation in GalaxyLook.MORE)
    }

    /** Closed over the chosen look, the button names it; otherwise it is plain. */
    @Test
    fun theMoreLooksButtonNamesAHiddenChoice() {
        val chosen = GalaxyLook.Constellation
        assertEquals(
            "More looks: Constellation",
            GalaxyLook.moreButtonLabel(chosen, open = false),
        )
        assertEquals("More looks", GalaxyLook.moreButtonLabel(chosen, open = true))
        assertEquals("More looks", GalaxyLook.moreButtonLabel(GalaxyLook.ZenRing, open = false))
    }

    @Test
    fun theSameListAlwaysDrawsTheSamePicture() {
        val entities = entitiesOf(case("names"))
        val once = GalaxyPicture.build(entities)

        // Twice is the same picture, exactly.
        val again = GalaxyPicture.build(entities)
        assertEquals(once.dots, again.dots)
        assertEquals(once.edges, again.edges)
        assertEquals(once.total, again.total)

        // And the order the PC happened to send does not decide it: the desktop
        // ranks by facts, then the newest fact, then the name, then the id.
        val reversed = GalaxyPicture.build(entities.reversed())
        assertEquals(once.dots, reversed.dots)
        assertEquals(once.edges, reversed.edges)
        assertEquals(once.total, reversed.total)

        val shuffled = GalaxyPicture.build(
            listOf(entities[2], entities[0], entities[3], entities[1]),
        )
        assertEquals(once.dots, shuffled.dots)
        assertEquals(once.edges, shuffled.edges)
    }

    @Test
    fun theCapKeepsFortyEightNamesAndTheRealTotal() {
        val case = case("cap")
        val entities = entitiesOf(case)
        assertEquals(60, entities.size)

        val picture = GalaxyPicture.build(entities)
        assertEquals(48, GalaxyPicture.MAX_NODES)
        assertEquals(48, picture.dots.size)
        assertEquals("the plate must be able to say \"Showing 48 of 60\"", 60, picture.total)

        // Every link joins two dots that are really drawn: a dropped name gets
        // no dot and no link.
        val drawn = picture.dots.map { it.id }.toSet()
        assertEquals(48, drawn.size)
        assertTrue("the cap case draws no links", picture.edges.isNotEmpty())
        for (edge in picture.edges) {
            assertTrue("an edge joins a dropped name: ${edge.source}", edge.source in drawn)
            assertTrue("an edge joins a dropped name: ${edge.target}", edge.target in drawn)
        }

        // And no name is drawn that the desktop's own cap did not keep.
        val orderedIds = case["ordered_ids"]!!.jsonArray.map { it.jsonPrimitive.content }
        assertEquals(48, orderedIds.size)
        assertTrue("a drawn name is outside the desktop's kept order", orderedIds.containsAll(drawn))
    }

    @Test
    fun aFactNamingThirteenNamesJoinsNothing() {
        // The desktop's own number (`galaxy-view.js` MAX_NAMES_PER_FACT), held
        // equal on the phone so the two apps agree on what a connection is.
        assertEquals(12, Entities.MAX_NAMES_PER_FACT)

        fun inOneFact(count: Int, fact: Long): List<Entities.Entity> = (1..count).map {
            Entities.Entity(
                id = "e$it",
                name = "Name ${it.toString().padStart(2, '0')}",
                kind = "person",
                factIds = listOf(fact),
            )
        }

        // Twelve names in one fact is the last size that still connects: all
        // 66 pairs, each by the one fact they share.
        val twelve = GalaxyPicture.build(inOneFact(12, 500L))
        assertEquals(12, twelve.dots.size)
        assertEquals(12 * 11 / 2, twelve.edges.size)
        assertEquals(66, twelve.edges.size)
        assertTrue("every shared count is the one fact", twelve.edges.all { it.shared == 1 })

        // Thirteen is a list ("milk, eggs, bread"), not twelve connections.
        val thirteen = GalaxyPicture.build(inOneFact(13, 501L))
        assertEquals(13, thirteen.dots.size)
        assertTrue("a fact naming thirteen names joined them", thirteen.edges.isEmpty())
    }

    @Test
    fun theRadiusIsTheDesktopsWeightPlusShareRule() {
        val entities = entitiesOf(case("names"))
        val picture = GalaxyPicture.build(entities)

        val priya = picture.dots.first { it.id == "1" }
        assertEquals("Priya", priya.name)
        assertEquals("Priya is in four facts", 4, priya.facts)
        assertEquals("Priya shares a fact with two drawn names", 2, priya.shared)
        // `radiusOf` in the desktop's brain.js: 3 + min(9, sqrt(2 * facts + deg)):
        // 3 + sqrt(2 * 4 + 2) = 3 + sqrt(10).
        assertEquals(3.0 + sqrt(10.0), priya.radius, 1e-9)

        // `facts` is counted from the fact ids, never from a number a model said.
        for (dot in picture.dots) {
            val entity = entities.first { it.id == dot.id }
            assertEquals("${dot.name}: facts", entity.factIds.size, dot.facts)
        }
    }

    // ------------------------------------------------------- onto a canvas ---

    @Test
    fun fitKeepsEveryDotOnTheCanvas() {
        val picture = GalaxyPicture.build(entitiesOf(case("cap")))
        val width = 320f
        val height = 280f
        val padding = 16f

        val fitted = GalaxyPicture.fit(picture, width, height, padding)
        assertEquals(picture.dots.size, fitted.size)
        assertEquals(picture.dots.map { it.id }, fitted.map { it.id })
        for (dot in fitted) {
            assertTrue(
                "${dot.id} is off the canvas horizontally: x=${dot.x}",
                dot.x >= padding - 1e-3f && dot.x <= width - padding + 1e-3f,
            )
            assertTrue(
                "${dot.id} is off the canvas vertically: y=${dot.y}",
                dot.y >= padding - 1e-3f && dot.y <= height - padding + 1e-3f,
            )
            assertTrue("${dot.id} has no size", dot.r > 0f)
        }

        // The same picture on the same canvas is the same pixels, twice.
        assertEquals(fitted, GalaxyPicture.fit(picture, width, height, padding))

        // No canvas is nothing to draw, not a division by zero.
        assertTrue(GalaxyPicture.fit(picture, 0f, height, padding).isEmpty())
        assertTrue(GalaxyPicture.fit(GalaxyPicture.build(emptyList()), width, height, padding).isEmpty())
    }

    @Test
    fun aTwoNamePictureNeverGrowsPastTheScaleCap() {
        val two = listOf(
            Entities.Entity("a", "Ana", "person", listOf(1L)),
            Entities.Entity("b", "Ben", "person", listOf(1L)),
        )
        val picture = GalaxyPicture.build(two)
        assertEquals(2, picture.dots.size)

        // A canvas far larger than the picture: without MAX_SCALE it would be
        // grown until the two dots were two blobs.
        val fitted = GalaxyPicture.fit(picture, 1000f, 1000f, 16f)
        assertEquals(2, fitted.size)

        val dx = (fitted[0].x - fitted[1].x).toDouble()
        val dy = (fitted[0].y - fitted[1].y).toDouble()
        val apart = sqrt(dx * dx + dy * dy)
        // The widest a two-name layout can be is 2 * ZEN_RADIUS before scaling.
        assertTrue(
            "two dots $apart apart",
            apart <= 2.0 * GalaxyPicture.MAX_SCALE * GalaxyPicture.ZEN_RADIUS + 1e-3,
        )
        for (dot in fitted) {
            // The largest layout radius is 3 + 9; scaled, it is still a dot.
            assertTrue(
                "a dot of radius ${dot.r}",
                dot.r.toDouble() <= 12.0 * GalaxyPicture.MAX_SCALE + 1e-3,
            )
        }
    }

    /**
     * The owner's screenshot, 2026-11-01: ONE saved name, and the plate drew a
     * speck at the centre of a 264dp empty canvas - "it clearly doesn't show
     * anything".
     *
     * One name is the one picture the fit had never been asked about.
     * [GalaxyPicture.MAX_SCALE] exists so a TWO-name layout cannot grow into
     * two blobs; with a single dot there is no layout to fit, so that cap was
     * deciding the dot's own size. On a 2.625x phone the dot came out with an
     * 8.83px radius (3.4dp, so about 7dp across) in a 693px-tall canvas.
     * So the test is the fix's whole promise: the one node is really drawn, in
     * the middle, at a size a thumb can see, and it is named.
     */
    @Test
    fun aOneNamePictureIsADotYouCanSeeAndItIsNamed() {
        val priya = Entities.Entity("1", "Priya", "person", listOf(7L))
        val picture = GalaxyPicture.build(listOf(priya))
        assertEquals("the one name must be drawn, not dropped", 1, picture.dots.size)
        assertTrue("one name cannot share a fact with anything", picture.edges.isEmpty())
        assertEquals(1, picture.total)

        // The plate's own canvas on a Pixel-class phone: 360dp wide, the real
        // 264dp tall, the plate's 14dp padding, at 2.625x.
        val density = 2.625f
        val width = 360f * density
        val height = 264f * density
        val padding = 14f * density
        val dot = GalaxyPicture.fit(picture, width, height, padding).single()

        // Where a one-dot layout is: the centre.
        assertEquals(width / 2f, dot.x, 1e-3f)
        assertEquals(height / 2f, dot.y, 1e-3f)

        // How big: LONE_DOT_SHARE of the room's smaller side, about a 14dp
        // radius (28dp across) - against the ~3dp radius MAX_SCALE alone gave.
        val room = minOf(width, height) - 2f * padding
        assertEquals(room * GalaxyPicture.LONE_DOT_SHARE, dot.r.toDouble(), 1e-3)
        assertTrue(
            "the lone dot is a speck again: ${dot.r / density}dp radius",
            dot.r >= 10f * density,
        )
        assertTrue(
            "the lone dot has grown into a blob: ${dot.r * 2f}px across",
            dot.r * 2f <= room / 2f,
        )

        // The label, in both the places the owner can meet it: the dot's own
        // TalkBack line, and the one visible line under the canvas.
        assertEquals("Priya, 1 fact", Entities.galaxyNameLine(dot.name, dot.facts, dot.shared))
        val line = Entities.lonePictureLine("Priya")
        assertTrue("the one line does not name the dot: $line", line.startsWith("This dot is Priya."))
        assertTrue(
            "the one line does not say why the picture is otherwise empty: $line",
            line.endsWith(Entities.ALONE_WHY),
        )
        // A blank name gets the reason alone, and nothing ever claims the
        // owner has no memories (the same rule the empty list follows).
        assertEquals(Entities.ALONE_WHY, Entities.lonePictureLine(""))
        assertEquals(Entities.ALONE_WHY, Entities.lonePictureLine("   "))
        assertFalse(line.contains("no memories", ignoreCase = true))

        // And the bug itself, as a number: MAX_SCALE alone would have drawn
        // this dot with an 8.83px radius, which is the speck the owner saw.
        val capped = picture.dots.single().radius * GalaxyPicture.MAX_SCALE
        assertTrue(
            "the lone dot (${dot.r}px) is not clearly bigger than the cap that made it a speck ($capped px)",
            dot.r > capped * 3,
        )
    }

    @Test
    fun hitPicksTheNearestDotAndTheEarlierOneWinsATie() {
        val dots = listOf(
            screenDot("a", x = 0f, y = 0f, r = 10f),
            screenDot("b", x = 40f, y = 0f, r = 10f),
        )
        assertEquals("a", GalaxyPicture.hit(dots, 0f, 0f, 0f))
        assertEquals("b", GalaxyPicture.hit(dots, 40f, 0f, 0f))

        // A finger just outside the dot still hits it with slack, and misses
        // without it.
        assertEquals("a", GalaxyPicture.hit(dots, 14f, 0f, 5f))
        assertNull(GalaxyPicture.hit(dots, 14f, 0f, 0f))

        // Far away is a miss, slack or no slack.
        assertNull(GalaxyPicture.hit(dots, 100f, 100f, 0f))
        assertNull(GalaxyPicture.hit(dots, 100f, 100f, 5f))

        // Two overlapping dots: the nearer one wins, not the first one.
        val overlap = listOf(
            screenDot("left", x = 0f, y = 0f, r = 20f),
            screenDot("right", x = 10f, y = 0f, r = 20f),
        )
        assertEquals("left", GalaxyPicture.hit(overlap, 3f, 0f, 0f))
        assertEquals("right", GalaxyPicture.hit(overlap, 7f, 0f, 0f))

        // Exactly between two dots both are the same distance away, and the
        // documented rule is "the dot earlier in the list wins" - so the answer
        // is the same twice, and it follows the list, not the id.
        val tie = listOf(
            screenDot("z", x = -10f, y = 0f, r = 10f),
            screenDot("a", x = 10f, y = 0f, r = 10f),
        )
        assertEquals("z", GalaxyPicture.hit(tie, 0f, 0f, 0f))
        assertEquals("z", GalaxyPicture.hit(tie, 0f, 0f, 0f))
        assertEquals("a", GalaxyPicture.hit(tie.reversed(), 0f, 0f, 0f))
    }

    // ------------------------------------- the no-overlap fallback, twice ---

    @Test
    fun separatePushesOverlapsApartTheSameWayEveryTime() {
        fun threePoints() = mutableListOf(
            GalaxyPicture.Pt(0.0, 0.0),
            GalaxyPicture.Pt(0.0, 0.0),
            GalaxyPicture.Pt(10.0, 0.0),
        )

        val points = threePoints()
        GalaxyPicture.separate(points, 21.0)

        for (i in points.indices) {
            for (j in i + 1 until points.size) {
                val dx = points[j].x - points[i].x
                val dy = points[j].y - points[i].y
                val apart = sqrt(dx * dx + dy * dy)
                assertTrue(
                    "two points are $apart apart, under the 21 gap",
                    apart >= 21.0 - 1e-9,
                )
            }
        }

        // The same list separates to exactly the same points, twice: the
        // fallback is deterministic, never a random jitter.
        val again = threePoints()
        GalaxyPicture.separate(again, 21.0)
        assertEquals(points, again)
    }

    // ------------------------------- the TalkBack boxes do not cover each other ---

    /** True when two axis-aligned squares of side [a] and [b], whose centres are
     *  [dx], [dy] apart, share any area at all. */
    private fun boxesCover(a: Float, b: Float, dx: Float, dy: Float): Boolean =
        abs(dx) < (a + b) / 2f && abs(dy) < (a + b) / 2f

    @Test
    fun aDotsTalkBackBoxNeverCoversItsNeighbour() {
        // 2026-10-27 accessibility audit, finding 7: the plate laid one fixed
        // 48dp box on every dot of a picture whose names are ~18dp apart, so a
        // box was covered two or three deep by the boxes drawn after it - and a
        // finger exploring the picture only ever reaches the topmost node. The
        // boxes now come from `semanticSides`, and this is the promise they make.
        val cap = 132f // 48dp at ~2.75x: the size the plate used to use, now a ceiling
        val grid = listOf(
            screenDot("a", x = 0f, y = 0f, r = 6f),
            screenDot("b", x = 18f, y = 0f, r = 6f),
            screenDot("c", x = 36f, y = 0f, r = 6f),
            screenDot("d", x = 9f, y = 16f, r = 6f),
        )
        val sides = GalaxyPicture.semanticSides(grid, cap)
        assertEquals(grid.size, sides.size)
        for (i in grid.indices) {
            assertTrue("dot ${grid[i].id} got no box (${sides[i]})", sides[i] > 0f)
            assertTrue("a box grew past its cap (${sides[i]} > $cap)", sides[i] <= cap + 1e-6f)
        }
        for (i in grid.indices) {
            for (j in i + 1 until grid.size) {
                assertFalse(
                    "the boxes over ${grid[i].id} and ${grid[j].id} overlap: " +
                        "${sides[i]} and ${sides[j]} at ${grid[j].x - grid[i].x},${grid[j].y - grid[i].y}",
                    boxesCover(sides[i], sides[j], grid[j].x - grid[i].x, grid[j].y - grid[i].y),
                )
            }
        }

        // The real picture at the size the plate draws it: 48 names fitted to a
        // 264dp-tall canvas at 2.75x, with the plate's 14dp padding.
        val picture = GalaxyPicture.build(entitiesOf(case("cap")))
        assertEquals(48, picture.dots.size)
        val dots = GalaxyPicture.fit(picture, 726f, 726f, 38.5f)
        val real = GalaxyPicture.semanticSides(dots, cap)
        assertEquals(48, real.size)
        var smallest = Float.MAX_VALUE
        for (i in dots.indices) {
            assertTrue("a real dot got no box: ${dots[i].id}", real[i] > 0f)
            smallest = minOf(smallest, real[i])
            for (j in i + 1 until dots.size) {
                assertFalse(
                    "the real picture's boxes over ${dots[i].id} and ${dots[j].id} overlap",
                    boxesCover(real[i], real[j], dots[j].x - dots[i].x, dots[j].y - dots[i].y),
                )
            }
        }
        // And it is honest about WHY it is smaller than 48dp: the names really
        // are that close together. If a future layout makes 48dp fit everywhere,
        // this test's premise has changed and a reader should see it here.
        assertTrue(
            "the smallest real box is $smallest, not under the $cap cap - the picture is less dense than this test assumes",
            smallest < cap,
        )
        // A lone dot has no neighbour to avoid, so it takes the whole cap.
        val lone = GalaxyPicture.semanticSides(listOf(grid[0]), cap).single()
        assertTrue("a lone dot did not take its whole cap ($lone)", abs(lone - cap) < 1e-6f)
        assertEquals(emptyList<Float>(), GalaxyPicture.semanticSides(emptyList(), cap))
    }

    // -------------------------------- the ring numbers the 48 names rely on ---

    @Test
    fun theRingCapacitiesAreTheDesktopsNumbers() {
        // zen-ring's own values (`galaxy-presets.js` ZEN_RADIUS,
        // ZEN_RING_PITCH, ZEN_HALO_GAP), pinned so a "small improvement" cannot
        // quietly move the phone's picture off the desktop's.
        assertEquals(108.0, GalaxyPicture.ZEN_RADIUS, 0.0)
        assertEquals(24.0, GalaxyPicture.ZEN_RING_PITCH, 0.0)
        assertEquals(21.0, GalaxyPicture.ZEN_HALO_GAP, 0.0)
        assertEquals(2.0, GalaxyPicture.MAX_SCALE, 0.0)

        // The capacities the desktop's own formula gives: 8 on R=34, 17 on
        // R=68, 32 on the R=108 halo, 39 on the R=132 outward ring.
        assertEquals(8, GalaxyPicture.ringCapacity(34.0, 24.0))
        assertEquals(17, GalaxyPicture.ringCapacity(68.0, 24.0))
        assertEquals(32, GalaxyPicture.ringCapacity(108.0, GalaxyPicture.ZEN_HALO_GAP))
        assertEquals(39, GalaxyPicture.ringCapacity(132.0, GalaxyPicture.ZEN_HALO_GAP))

        // 48 is exactly centre + 32 + 15: one dot at the centre, a full halo,
        // and the first 15 places on the outward ring.
        assertEquals(GalaxyPicture.MAX_NODES, 1 + 32 + 15)

        val points = GalaxyPicture.layout(GalaxyPicture.MAX_NODES)
        assertEquals(48, points.size)
        // And the construction plus `separate` really keep the 21 air between
        // every pair at the cap - which is what makes 48 dots readable at
        // thumb width.
        for (i in points.indices) {
            for (j in i + 1 until points.size) {
                val dx = points[j].x - points[i].x
                val dy = points[j].y - points[i].y
                val apart = sqrt(dx * dx + dy * dy)
                assertTrue(
                    "dots $i and $j are $apart apart, under the 21 gap",
                    apart >= GalaxyPicture.ZEN_HALO_GAP,
                )
            }
        }
    }

    @Test
    fun groupsAndShapesMirrorTheDesktopsStyle() {
        // A filled disc for a person, a place or a project...
        for (kind in listOf("person", "place", "project")) {
            assertEquals(kind, GalaxyPicture.groupFor(kind))
            assertTrue("$kind should be a disc", GalaxyPicture.disc(GalaxyPicture.groupFor(kind)))
        }
        // ...a hollow ring for a pet, an organisation or a thing...
        for (kind in listOf("pet", "organisation", "thing")) {
            assertEquals(kind, GalaxyPicture.groupFor(kind))
            assertFalse("$kind should be a ring", GalaxyPicture.disc(GalaxyPicture.groupFor(kind)))
        }
        // ...and anything unknown, missing or differently cased is "other",
        // never an invented group.
        for (kind in listOf(null, "", "spaceship", "Person", " person")) {
            assertEquals("other", GalaxyPicture.groupFor(kind))
            assertFalse("other should be a ring", GalaxyPicture.disc(GalaxyPicture.groupFor(kind)))
        }
    }

    // ----------------------------------------- honest pins on the fixture ---

    @Test
    fun theFixtureIsTheGeneratorsThreeNamedCases() {
        assertEquals(listOf("names", "cap", "thirteen"), cases.map { caseName(it) })
        assertEquals(48, doc["max_nodes"]!!.jsonPrimitive.int)
        assertEquals(GalaxyPicture.MAX_NODES, doc["max_nodes"]!!.jsonPrimitive.int)

        // The fixture says who wrote it, and that tool is here and reads the
        // desktop's own two modules - so the numbers above can be traced back
        // to the JavaScript, not just to a JSON file that agrees with itself.
        assertTrue(
            "the fixture no longer names the tool that wrote it",
            doc["_comment"]!!.jsonPrimitive.content.contains("tools/gen_galaxy_picture_cases.py"),
        )
        val generator = repoFile("tools/gen_galaxy_picture_cases.py").readText()
        assertTrue(
            "the generator no longer runs the desktop layout module (galaxy-presets.js)",
            generator.contains("galaxy-presets.js"),
        )
        assertTrue(
            "the generator no longer runs the desktop graph module (galaxy-view.js)",
            generator.contains("galaxy-view.js"),
        )
    }

    // ------------------------------------------------ the plate's wiring ---

    @Test
    fun thePictureIsInsideTheHiddenGateAndAboveTheBand() {
        val plate = repoFile(main + "ui/screens/EntitiesPlate.kt").readText()

        // 1. The hidden-lists gate comes FIRST and returns to the locked
        // prompt. The picture is after it, so a phone with the memory lists
        // hidden never draws the names - it is not a way around the gate.
        val gateAt = plate.indexOf("if (privateHidden) {")
        assertTrue("the hidden-memory-lists gate is gone", gateAt >= 0)
        val pictureAt = plate.indexOf("GalaxyPicture(band")
        assertTrue("the plate no longer draws the picture", pictureAt >= 0)
        assertTrue(
            "the picture is drawn before the hidden-lists gate, so a hidden phone still draws names",
            pictureAt > gateAt,
        )
        assertTrue(
            "the hidden case must stop, not fall through to the picture",
            plate.substring(gateAt, minOf(plate.length, gateAt + 220)).contains("return"),
        )

        // 2. The picture is ABOVE the "at a glance" band, and the band is still
        // drawn: the picture is an addition, not a replacement.
        val bandAt = plate.indexOf("GalaxyBand(band)")
        assertTrue("the band under the picture is gone", bandAt >= 0)
        assertTrue("the picture must be above the band", bandAt > pictureAt)

        // 3. The as-of chips hide the picture WITH the band: both are inside
        // one branch guarded by `asOfEpoch == null`, so a past date - whose
        // counts are that date's, not today's - draws neither.
        val asOfAt = plate.indexOf("if (asOfEpoch == null")
        assertTrue(
            "the picture and band are not guarded by the as-of choice",
            asOfAt >= 0 && asOfAt < pictureAt,
        )
        val block = plate.substring(asOfAt, minOf(plate.length, bandAt + 40))
        assertTrue("the picture is outside the as-of guard", block.contains("GalaxyPicture(band"))
        assertTrue("the band is outside the as-of guard", block.contains("GalaxyBand(band)"))

        // 4. Exactly one call site, so no second picture can be added outside
        // the guarded branch later. Counted over every `GalaxyPicture(` call,
        // not just the one that passes `band`: a second call with any other
        // list would draw a second picture around the gate.
        assertEquals(1, Regex("GalaxyPicture\\(").findAll(plate).count())

        // 5. A tap opens the name's EXISTING facts/connections panel - the same
        // `openId` the list rows set - instead of a new screen or a new card.
        assertTrue(
            "a dot does not open the name's existing facts view",
            plate.contains("GalaxyPicture(band, look = galaxy, onOpen = {"),
        )
        assertTrue(
            "a dot does not set the same openId the list rows set",
            plate.contains("openId = it"),
        )
        assertTrue(
            "the plate no longer draws the existing facts panel for the opened name",
            plate.contains("EntityFacts(open,"),
        )

        // 6. The look is the SHARED one (2026-10-28), read from the appearance
        // store rather than typed here: a look chosen on the PC redraws this
        // picture on the `appearance` event, and one chosen on the phone
        // reaches the PC. A hard-coded look here would agree with itself and be
        // wrong on both apps at once.
        assertTrue(
            "the picture is not drawn in the owner's chosen Galaxy look",
            plate.contains("JarvisRuntime.appearance.galaxy.collectAsState()"),
        )
    }

    @Test
    fun thePictureAddsNoControlNoWriteAndNoRoute() {
        val plate = repoFile(main + "ui/screens/GalaxyPicturePlate.kt").readText()
        val data = repoFile(main + "net/GalaxyPicture.kt").readText()
        for (src in listOf(plate, data)) {
            // No route, no write and no second read: this picture is a view of
            // the list the plate already holds.
            assertFalse("the picture names a route", src.contains("\"/api/"))
            assertFalse("the picture posts", src.contains("api.post"))
            for (w in listOf(
                "forgetAutoFact", "eraseFact", "pinFact", "unpinFact",
                "memoryErase", "entitiesMerge", "entitiesRename", "entityForget",
            )) {
                assertFalse("the picture calls $w", src.contains(w))
            }
            // Deterministic means STATIC: no animation, no frame loop, no force
            // simulation on the phone (the desktop keeps those; the phone's
            // positions come from GalaxyPicture.layout).
            for (anim in listOf(
                "rememberInfiniteTransition", "withFrameNanos", "Animatable(",
                "LaunchedEffect", "animateFloatAsState", "repel", "velocity",
            )) {
                assertFalse("the picture animates or simulates ($anim)", src.contains(anim))
            }
        }

        // It has a TAP, and only a tap: no drag, and nothing that swallows the
        // finger before the Canvas sees it.
        assertTrue("the picture has no tap of its own", plate.contains("detectTapGestures"))
        assertFalse("the picture has a drag", plate.contains("detectDragGestures"))
        assertFalse("the picture has a clickable control", plate.contains("Modifier.clickable"))
        assertFalse("the picture adds a Quiet control", plate.contains("Quiet("))
        assertFalse("the picture adds a Pill label", plate.contains("Pill("))
        assertFalse("the picture adds a text field", plate.contains("TextInput("))
        assertFalse("the picture adds a button", plate.contains("Button("))

        // Every dot is a real TalkBack control that says the band's own line
        // and opens the name; the whole picture says what it is.
        assertTrue(
            "a dot does not announce the existing name line",
            plate.contains("Entities.galaxyNameLine(dot.name, dot.facts, dot.shared)"),
        )
        assertTrue(
            "the picture does not say what it is",
            plate.contains("Entities.pictureSaid(picture.dots.size, picture.connections)"),
        )
        assertTrue("a dot does not open its name from TalkBack", plate.contains("onOpen(dot.id)"))

        // 2026-10-27 accessibility audit, finding 7 (4.1.2 / 2.5.8): a name with
        // an action attached is not announced as a button unless the node says
        // so, and a fixed 48dp box on a picture whose names are ~18dp apart was
        // covered two or three deep by its siblings - so touch exploration only
        // reached the last-drawn dot of a cluster.
        assertTrue("a dot's node is not a button to TalkBack", plate.contains("role = Role.Button"))
        assertTrue(
            "the dot boxes are a fixed size again, not sized to their own dot",
            plate.contains("GalaxyPictureData.semanticSides(dots, targetPx)"),
        )
        assertFalse(
            "a dot's box went back to the fixed 48dp",
            plate.contains(".size(DOT_TARGET)"),
        )

        // The cap is honest: when the picture leaves names out, the plate says
        // so in the existing "Showing n of total" words rather than pretending
        // the picture is the whole list.
        assertEquals(48, GalaxyPicture.MAX_NODES)
        assertTrue(
            "the picture hides names without saying so",
            plate.contains("Entities.showingLine(picture.dots.size, picture.total)"),
        )
    }

    /**
     * A one-name picture is NAMED under the canvas, never on it (2026-11-02).
     *
     * The canvas draws no text - 48 names drawn as labels would collide into a
     * smear - but one name has no neighbour to collide with, and a lone dot
     * with nothing saying whose it is is exactly the state the owner read as
     * broken. So the plate draws one line under the picture, and only for a
     * single dot. That keeps the no-labels-on-the-canvas rule while giving the
     * one case a label, which is why this is a caption and not canvas text.
     */
    @Test
    fun aOneNamePictureIsNamedUnderTheCanvasNotOnIt() {
        val plate = repoFile(main + "ui/screens/GalaxyPicturePlate.kt").readText()

        assertTrue(
            "a one-name picture is not named anywhere",
            plate.contains("Entities.lonePictureLine(picture.dots.single().name)"),
        )
        val lineAt = plate.indexOf("Entities.lonePictureLine(")
        val guard = plate.substring(maxOf(0, lineAt - 300), lineAt)
        assertTrue(
            "the one line is drawn for more than a single dot",
            guard.contains("if (picture.dots.size == 1)"),
        )

        // Still no text ON the canvas: the rule that keeps a crowded picture
        // readable is unchanged, and the caption sits in the plate's column.
        assertFalse("the picture now draws text on the canvas", plate.contains("drawText"))
        assertFalse("the picture now measures text to draw it", plate.contains("rememberTextMeasurer"))

        // And it is a sentence, not a control: no tap, no button.
        val word = plate.substring(lineAt, minOf(plate.length, lineAt + 320))
        assertFalse("the one-name line is tappable", word.contains("onClick"))
        assertFalse("the one-name line is a button", word.contains("Modifier.clickable"))
    }

    // ------------------------------------------- the ranking's tie-breaks ---

    /**
     * The desktop's ranking ends `facts, newest fact id, name A-Z, entity id`,
     * and the last three are what this test exists for: the `names` fixture case
     * has no ties at all, and a port that dropped the tie-breaks would still
     * match it. Every pair below is arranged so that the tie-break being tested
     * is the ONLY rule that gives the expected answer (the ids, the input order
     * or the case-insensitive comparison all point the other way), so deleting
     * one `.thenBy` line fails here - found by the Lead's mutation review.
     */
    @Test
    fun theRankingTieBreaksArePinnedNotAccidental() {
        // 1. Equal facts and equal newest fact id: the NAME decides, A-Z and
        // case-insensitively first ("apple" before "Zed"), whatever order the
        // PC sent. The ids sort the other way, so the id cannot stand in for it.
        val zed = Entities.Entity("1", "Zed", "person", listOf(1L))
        val apple = Entities.Entity("9", "apple", "person", listOf(1L))
        assertEquals(
            listOf("apple", "Zed"),
            GalaxyPicture.ordered(listOf(zed, apple)).map { it.name },
        )
        assertEquals(
            listOf("apple", "Zed"),
            GalaxyPicture.ordered(listOf(apple, zed)).map { it.name },
        )

        // 2. Names equal but for case: the exact name breaks it ("Amy" before
        // "amy"), and the ids sort the other way again.
        val lower = Entities.Entity("1", "amy", "person", listOf(5L))
        val upper = Entities.Entity("9", "Amy", "person", listOf(5L))
        assertEquals(
            listOf("Amy", "amy"),
            GalaxyPicture.ordered(listOf(lower, upper)).map { it.name },
        )
        assertEquals(
            listOf("Amy", "amy"),
            GalaxyPicture.ordered(listOf(upper, lower)).map { it.name },
        )

        // 3. Facts, newest fact id and name all equal: the numeric entity id
        // decides - the last tie-break, so the order never falls back to the
        // order the PC happened to send. Sent both ways on purpose.
        val nine = Entities.Entity("9", "Same", "person", listOf(7L))
        val two = Entities.Entity("2", "Same", "person", listOf(7L))
        assertEquals(
            listOf("2", "9"),
            GalaxyPicture.ordered(listOf(nine, two)).map { it.id },
        )
        assertEquals(
            listOf("2", "9"),
            GalaxyPicture.ordered(listOf(two, nine)).map { it.id },
        )

        // The same order is what the picture actually uses: dots, radii and
        // positions all come from `ordered`, not from the PC's order.
        assertEquals(
            listOf("apple", "Zed"),
            GalaxyPicture.build(listOf(zed, apple)).dots.map { it.name },
        )
    }

    // ------------------------------------------------- repeated fact ids ---

    @Test
    fun aRepeatedFactIdOnOneNameJoinsNothingTwice() {
        // The app's parser de-duplicates fact ids, but this is the pure picture
        // code, and the desktop's `buildEntityGraph` counts a name ONCE per
        // fact (`if (!names.includes(n.id)) names.push(n.id)`). A repeated id
        // must not make a name its own partner, and must not inflate a line's
        // strength or a dot's shared count.
        val repeated = Entities.Entity("a", "Ana", "person", listOf(7L, 7L))
        val once = Entities.Entity("b", "Ben", "person", listOf(7L))
        val picture = GalaxyPicture.build(listOf(repeated, once))

        assertEquals("a repeated fact made a second line", 1, picture.edges.size)
        val edge = picture.edges.first()
        assertEquals("a", edge.source)
        assertEquals("b", edge.target)
        assertEquals("the repeated fact must count once", 1, edge.shared)
        assertTrue(
            "a name was made its own partner",
            picture.edges.none { it.source == it.target },
        )
        assertEquals(1, picture.dots.first { it.id == "a" }.shared)
        assertEquals(1, picture.dots.first { it.id == "b" }.shared)
    }

    // ------------------------- a name opened from a dot, with a filter on ---

    @Test
    fun aPictureOpenedNameKeepsTheDotsConnectionPromise() {
        val plate = repoFile(main + "ui/screens/EntitiesPlate.kt").readText()

        // The picture draws every name; a kind chip or the search narrows the
        // LIST below it. A name opened from a dot must keep the number the dot
        // announced ("shares facts with N names"), so its connections are read
        // over the unfiltered list - otherwise the panel could show fewer
        // connections than the dot promised, and a filter could drop one.
        assertTrue(
            "the plate does not remember that a dot opened the name",
            plate.contains("var openedFromPicture by remember"),
        )
        assertTrue(
            "a picture-opened name reads its connections from the filtered list",
            plate.contains("if (openedFromPicture) all.orEmpty() else shown"),
        )
        assertTrue(
            "a dot does not mark the name it opened",
            plate.contains("openedFromPicture = true"),
        )
        assertTrue(
            "opening a list row does not clear the picture-opened mark",
            plate.contains("openedFromPicture = false"),
        )

        // The hint must not promise that a filtered list still SHOWS every
        // name: it says the list HOLDS every name and that a filter can narrow
        // it - which is true at every moment.
        assertFalse(
            "the picture hint promises a filtered list shows every name",
            Entities.PICTURE_HINT.contains("Every name is also in the list below"),
        )
        assertTrue(
            "the picture hint no longer says where the names are",
            Entities.PICTURE_HINT.contains("list below holds every name"),
        )
    }

    // ------------------------------------------------------------- helper ---

    /**
     * A path from this repository's root, found by walking up from the working
     * directory - the same helper `EntitiesTest` uses, so the test still finds
     * it whether Gradle runs from the app folder or from the repository root.
     */
    private fun repoFile(rel: String): File {
        var dir: File? = File(System.getProperty("user.dir") ?: ".").absoluteFile
        while (dir != null) {
            val f = File(dir, rel)
            if (f.isFile) return f
            dir = dir.parentFile
        }
        error("$rel not found above ${System.getProperty("user.dir")}")
    }
}
