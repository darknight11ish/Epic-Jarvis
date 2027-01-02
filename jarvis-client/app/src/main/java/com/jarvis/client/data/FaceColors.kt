package com.jarvis.client.data

import com.jarvis.client.FaceState
import com.jarvis.client.face.Bindings

/**
 * Each face keeps its own state colors (the PC does the same in
 * `jarvis_face_extras`). A face not visited yet starts from the colors in use
 * the first time a face was changed. The waiting-for-yes and error colors are
 * the same on every face: they are warnings, not decoration.
 */
internal object FaceColors {
    /** One face's colors, and whether they still have to reach the PC. */
    data class Colors(val bindings: Bindings, val unsent: Boolean)

    data class Store(val base: Bindings?, val faces: Map<String, Colors>)

    private val GUARDED = listOf(FaceState.APPROVAL, FaceState.ERROR)

    /** Leaving [from] (wearing [here]) for [to]: what to keep, and what to wear. */
    fun swap(store: Store, from: String, to: String, here: Colors): Pair<Store, Colors> {
        val base = store.base ?: here.bindings
        val faces = store.faces + (from to here)
        val next = faces[to] ?: Colors(base, unsent = false)
        var byState = next.bindings.byState
        for (state in GUARDED) {
            val worn = here.bindings.byState[state] ?: continue
            byState = byState + (state to worn)
        }
        return Store(base, faces) to Colors(Bindings(byState), next.unsent)
    }
}
