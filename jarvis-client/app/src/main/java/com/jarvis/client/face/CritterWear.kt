package com.jarvis.client.face

import android.graphics.ColorFilter
import android.graphics.Paint
import android.graphics.RuntimeShader
import android.util.Log
import java.util.concurrent.Executors
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive

/** Work for the faces that must not hold up a frame: shaders, paintings, the moving places. */
internal object FaceWork {
    private val pool = Executors.newSingleThreadExecutor { r ->
        Thread({
            runCatching { android.os.Process.setThreadPriority(android.os.Process.THREAD_PRIORITY_BACKGROUND) }
            r.run()
        }, "atlas-face").apply { isDaemon = true }
    }

    fun post(what: String, job: () -> Unit) {
        pool.execute { runCatching(job).onFailure { Log.w("JarvisFace", "$what did not work; left out", it) } }
    }
}

/**
 * What an animal wears, in 3D (the owner, 2026-12-22: "fitted to each
 * animal"): a second picture laid over the animal's own, traced with the same
 * pose, camera and light. The desktop's `wearSource`, and the same shader
 * parts (`critter-wear.json`, from jarvis-desktop/critters/wear/), joined
 * here the same way.
 *
 * A shader takes a moment to build, so it is built off the main thread and
 * fades in when it is there. One that a graphics chip refuses costs that hat,
 * not the face.
 */
internal class CritterWear private constructor(source: String) {
    val shader = RuntimeShader(source)
    val paint = Paint().apply { shader = this@CritterWear.shader }
    private val readyAt = System.nanoTime()

    /** Its own uniforms; the animal's are set with the animal's. */
    fun dress(animal: String, x: ExtraFrame, uniforms: Map<String, FloatArray>, dim: ColorFilter?) {
        paint.colorFilter = dim
        val now = System.nanoTime()
        val r = minOf(x.itemR, (now - readyAt) / 3e8f)
        shader.setFloatUniform("uWear", r * r * (3f - 2f * r))
        val sway = x.sway?.at(now / 1e9, uniforms.getValue("uHeadR1"), uniforms.getValue("uNeck")) ?: FloatArray(3)
        shader.setFloatUniform("uSway", sway[0], sway[1], sway[2])
        // A character's quiet colours, which a holiday's take the place of - but not on its own thing.
        val quiet = quiet(parts, animal, x.item)
        val tint = quiet?.takeIf { OWN_ITEM[animal] == x.item } ?: ExtrasNow.facts?.tint?.get(x.itemHol) ?: quiet
        shader.setFloatUniform("uTint", if (tint == null) 0f else 1f)
        fun put(name: String, hex: String) {
            val c = SceneColour.of(hex)
            shader.setFloatUniform(name, (c shr 16 and 255) / 255f, (c shr 8 and 255) / 255f, (c and 255) / 255f)
        }
        put("uTintA", tint?.first ?: "#000000")
        put("uTintB", tint?.second ?: "#000000")
    }

    /** As an instrument, [k] of the way in (0..1). */
    fun play(k: Float, dim: ColorFilter?) {
        paint.colorFilter = dim
        shader.setFloatUniform("uWear", minOf(k, (System.nanoTime() - readyAt) / 3e8f))
        shader.setFloatUniform("uSway", 0f, 0f, 0f)
        shader.setFloatUniform("uTint", 0f)
        shader.setFloatUniform("uTintA", 0f, 0f, 0f)
        shader.setFloatUniform("uTintB", 0f, 0f, 0f)
    }

    companion object {
        @Volatile private var parts: JsonObject? = null
        private val made = object : LinkedHashMap<String, CritterWear?>(8, 0.75f, true) {
            override fun removeEldestEntry(eldest: MutableMap.MutableEntry<String, CritterWear?>?) = size > 8
        }
        private val asked = HashSet<String>()

        fun load(text: String) { parts = Json.parseToJsonElement(text).jsonObject }

        /** One animal's one item, as a whole shader (gen_critters.py wear_whole). */
        fun source(w: JsonObject, animal: String, item: String): String? {
            fun JsonObject.part(k: String) = this[k]?.jsonPrimitive?.content
            val base = (w["base"] as JsonObject).part(animal) ?: return null
            val it = (w["item"] as JsonObject).part(item) ?: return null
            val main = w.part("main")!!
            // The fifteen characters have their own fit, and a piece or two cut for them.
            val c = w["council"] as? JsonObject
            val fits = c?.get("fit") as? JsonObject
            val fit = fits?.part(animal) ?: return base + it + w.part("tail") + main
            return base + (fits.part("$animal.$item") ?: fit) + ((c["item"] as JsonObject).part(item) ?: it) + c.part("tail") + main
        }

        /** What [animal] plays when it moves to music, as a whole shader (gen_critters.py council_wear `band`); null: nothing of its own. */
        fun bandSource(w: JsonObject, animal: String): String? {
            fun JsonObject.part(k: String) = this[k]?.jsonPrimitive?.content
            val inst = MusicMoves.HOW[animal]?.inst ?: return null
            val c = w["council"] as? JsonObject ?: return null
            val small = (c["band"] as? JsonObject)?.part(inst) ?: return null
            return (w["base"] as JsonObject).part(animal) + (c["fit"] as JsonObject).part(animal) + small + c.part("bandTail") + w.part("main")
        }

        /** Can what [animal] plays be drawn now? Asking has it built, ahead of its turn. */
        fun bandReady(animal: String): Boolean = band(animal) != null

        /** The shader for what [animal] plays, or null while it is not there (yet). */
        fun band(animal: String): CritterWear? = make("$animal:band") { bandSource(it, animal) }

        /** The quiet colours a serious character wears [item] in, dark then light; null: the item's own. */
        fun quiet(w: JsonObject?, animal: String, item: String): Pair<String, String>? {
            val two = (((w?.get("council") as? JsonObject)?.get("tint") as? JsonObject)?.get(animal) as? JsonObject)?.get(item) as? JsonArray ?: return null
            return two[0].jsonPrimitive.content to two[1].jsonPrimitive.content
        }

        /** The shader for what [animal] wears in this frame, or null while there is nothing (yet) to draw. */
        fun ready(animal: String, x: ExtraFrame): CritterWear? {
            if (x.item.isEmpty() || x.itemR <= 0.01f) return null
            return make("$animal:${x.item}") { source(it, animal, x.item) }
        }

        /** The one called [key]: null while it is being built, or when this phone's graphics refused it. */
        private fun make(key: String, text: (JsonObject) -> String?): CritterWear? {
            val w = parts ?: return null
            synchronized(made) {
                made[key]?.let { return it }
                if (!asked.add(key)) return null
            }
            FaceWork.post("Drawing $key") {
                val s = text(w)?.let { CritterWear(it) }
                synchronized(made) { made[key] = s; if (s != null) asked.remove(key) }
            }
            return null
        }
    }
}
