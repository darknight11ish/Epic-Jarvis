package com.jarvis.client.face

/**
 * The animals' orb, put away (the PC's `orb_animals`; the owner, 2026-12-24:
 * "there are no orb settings for the animals compared to the new characters").
 * The desktop's `orbAway` in faces.html. The fifteen characters have their own
 * switch, which their pose reads; the monkey's orb is its banana and the robot
 * has none, so neither is here. It comes out for the move that plays with it
 * ([MOVES], counted from 0: jarvis_face_extras.py ORB_MOVES).
 */
object OrbAway {
    val ANIMALS = setOf("redpanda", "pygmyowl", "seaotter", "cat", "penguin", "axolotl", "dragon")
    val MOVES = mapOf("redpanda" to 1, "seaotter" to 1, "cat" to 2, "penguin" to 3, "axolotl" to 3, "dragon" to 2)

    /**
     * [uniforms] with [face]'s orb at [a] of its size (1: as posed, 0: gone).
     * The radius goes a little below nothing, so no ray meets it and the
     * watching lens moves up beside the head.
     */
    fun apply(face: String, uniforms: Map<String, FloatArray>, a: Float): Map<String, FloatArray> {
        if (a >= 1f || face !in ANIMALS) return uniforms
        val orb = uniforms["uOrb"] ?: return uniforms
        val glow = uniforms["uOrbGlow"] ?: return uniforms
        return uniforms +
            ("uOrb" to floatArrayOf(orb[0], orb[1], orb[2], orb[3] * a - 0.08f * (1f - a))) +
            ("uOrbGlow" to floatArrayOf(glow[0] * a))
    }
}
