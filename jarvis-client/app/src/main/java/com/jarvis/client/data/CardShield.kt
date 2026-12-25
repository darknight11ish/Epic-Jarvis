package com.jarvis.client.data

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

/** Stub. */
object CardShield {
    val onScreen: StateFlow<Boolean> = MutableStateFlow(false)
    fun enter(window: Any, shield: () -> (() -> Unit)): () -> Unit = {}
}
