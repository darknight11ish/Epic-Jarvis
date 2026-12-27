package com.jarvis.client.service

/**
 * Who may reach [CarMediaService] and what it offers (the owner's pick of
 * 2026-12-27: Atlas in the car). Pure, so `CarMediaRulesTest` runs it on a
 * plain JVM.
 */
object CarMediaRules {

    const val ROOT = "atlas_car"
    const val BRIEF = "brief"
    const val MISSED = "missed"

    private const val ANDROID_AUTO = "com.google.android.projection.gearhead"

    /**
     * Only Android Auto and this app itself. The framework has already checked
     * that the name belongs to the caller, so another app cannot borrow it.
     */
    fun mayBrowse(caller: String, own: String): Boolean = caller == ANDROID_AUTO || caller == own

    /** The two things to play, as (id, title). Titles only: nothing of the owner's. */
    val ITEMS: List<Pair<String, String>> = listOf(BRIEF to "Brief me", MISSED to "What did I miss?")

    /**
     * The full words, or only the count. The car plays them even with the
     * phone locked, which is what it is for; "Hide memory lists" still holds.
     */
    fun full(privateLists: Boolean): Boolean = !privateLists
}
