package com.jarvis.client.face

import com.jarvis.client.JarvisRuntime
import com.jarvis.client.data.FaceSize
import com.jarvis.client.net.AnimalOptions

/**
 * "Make the face sharper", "save battery with the face": one change to this
 * phone's own face settings, asked for in chat or Atlas Live and named by the
 * PC ([AnimalOptions.fromRoute]). Applied once, then taken off the chat.
 *
 * Out here rather than in MainActivity, because the owner may say it while the
 * face is out over another app: Atlas's own screen does nothing until it is
 * opened again, so the floating face's service applies it then.
 *
 * Something is said on screen only when nothing could change ("already
 * Maximum"); the answer itself already says what was done. Main thread only.
 */
object FaceTuningAsked {
    fun apply(change: String) {
        val look = JarvisRuntime.appearance
        val tuning = look.faceTuning.value
        val size = look.faceSize.value.id
        val line = when (change) {
            // "Make the face smaller", "slow the face down" (owner,
            // 2026-12-12): this phone's Appearance size and its "All speeds".
            in AnimalOptions.LOOK_CHANGES -> {
                val to = AnimalOptions.offLadder(size, change)?.copy(speed = tuning.speed)
                    ?: AnimalOptions.stepLook(size, tuning.speed, change)
                if (to.size != size) look.setFaceSize(FaceSize.byId(to.size))
                if (to.speed != tuning.speed) look.setFaceTuning(tuning.copy(speed = to.speed))
                if (to.changed) "" else to.line
            }
            // What only this phone's face has: battery saver, keep it lively, glow, hidden, full screen.
            in AnimalOptions.PHONE_CHANGES -> {
                val was = AnimalOptions.PhoneFace(tuning.batterySaver, look.look.value.glow, size, tuning.lively)
                val (now, said) = AnimalOptions.stepPhone(was, change)
                if (now.saver != was.saver || now.lively != was.lively) {
                    look.setFaceTuning(tuning.copy(batterySaver = now.saver, lively = now.lively))
                }
                if (now.glow != was.glow) look.setLook(look.look.value.copy(glow = now.glow))
                if (now.size != was.size) look.setFaceSize(FaceSize.byId(now.size))
                said
            }
            else -> {
                val step = AnimalOptions.step(tuning, change)
                if (step.changed) look.setFaceTuning(step.tuning)
                if (step.changed) "" else step.line
            }
        }
        if (line.isNotBlank()) JarvisRuntime.setNotice(line.replace("{device}", "this phone"))
        JarvisRuntime.chat.consumeFaceTuningChange()
    }
}
