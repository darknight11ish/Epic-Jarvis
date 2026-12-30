package com.jarvis.client.ui

/**
 * Search words for things [SettingsSearch.ROWS] does not draw with words of its
 * own (the owner, 2026-12-25: "this should be searchable").
 *
 * Kept out of SettingsSearch.kt on purpose: `tools/check_feature_controls.py`
 * reads that file for proof that a feature has a Settings control on the
 * phone, and nothing here is one - these are the PC's run-time row titles and
 * pointers to places outside Settings.
 */
internal object SettingsSearchMore {

    /** The PC's own row titles (backend/jarvis_limits.py), held by SettingsWordsTest. */
    const val LIVE_TITLES =
        "How long Atlas Live waits before it turns off; " +
            "Let me say \"hold on\" to pause Live's quiet timer; " +
            "How long a plain \"hold on\" waits; " +
            "Keep Live open while Atlas is thinking; " +
            "Say it out loud when Live cannot answer; " +
            "A plain \"Hey Atlas\" starts Atlas Live; " +
            "Your own words that start Atlas Live; " +
            "How long Live waits for you to finish talking; " +
            "Background work waits while Atlas Live is on; " +
            "How long Live waits after a sentence that sounds finished; " +
            "Live speed; How quickly Live answers after you pause; " +
            "Start on your words before you've fully finished; " +
            "Use the smaller, faster model in Live; "

    /** The PC's own row titles (backend/jarvis_limits.py), held by SettingsWordsTest. */
    const val NOTIFY_TITLES =
        "Speak up when an alarm rings; Chime when a reminder is due; " +
            "Say when the morning briefing is ready; Say when a website needs you; " +
            "Say when Personalize Atlas is unfinished; " +
            "Be quiet during quiet hours; Quiet hours start; Quiet hours end; "

    /** The PC's own row titles (backend/jarvis_limits.py), held by SettingsWordsTest. */
    const val LIMIT_TITLES =
        "How long you can undo; How long an approval card waits; " +
            "Show Atlas every tool when it can't tell which one you need; " +
            "Fill in a form after a web search; Logins for websites; " +
            "Let Atlas work in apps on my phone (App control); " +
            "Switch on read-only tools without asking me; Let me watch website jobs; " +
            "Run website jobs in the background; " +
            "Pay with a card the website saved; " +
            "Make Atlas's voice on a graphics card; " +
            "Let Atlas pick the graphics card for its voice when it's faster; " +
            "Check for things running late between briefings; " +
            "When you say you're going to bed; " +
            "Cloud help for mini agents; Mini agents for one job; " +
            "Minutes each mini agent may work; Tool rounds each mini agent may take; " +
            "How Atlas picks between the quick model and the big model; " +
            "Auto-pick: switch every time; Auto-pick: pin a model; " +
            "Auto-pick: back to the quick model after; " +
            "Auto-pick: what moves up to the big model; " +
            "Keep the next model ready in memory; Cards in a study run; " +
            "Earlier questions Atlas re-reads; " +
            "Most remembered text in one question; " +
            "Look for people and things in what you save; " +
            "How sure Atlas must be that it is your voice; " +
            "Trusted mode: uses of one action; Suggestions Atlas makes on its own; " +
            "Keep Atlas quiet during my hours; " +
            "Unload the graphics cards during my hours; My hours start; " +
            "My hours end; "

    val ELSEWHERE: List<SettingsSearch.Elsewhere> = listOf(
        // 2026-12-25 (the owner: "this should be searchable"): the other
        // things a person would look for in Settings that this phone keeps
        // somewhere else.
        SettingsSearch.Elsewhere(
            menuId = "settings.hardware", place = "Brain, under Hardware",
            words = "gpu; graphics card; video memory; VRAM",
        ),
        SettingsSearch.Elsewhere(
            menuId = "settings.second-card", place = "Brain, under Second graphics card",
            words = "gpu",
        ),
        SettingsSearch.Elsewhere(menuId = "settings.big-model", place = "Brain, under Big model (slow)"),
        SettingsSearch.Elsewhere(
            menuId = "brain.model.models", place = "Brain, under Models",
            words = "switch model; change model; install a model",
        ),
        SettingsSearch.Elsewhere(menuId = "brain.work.briefing", place = "Brain, under Morning briefing"),
        SettingsSearch.Elsewhere(menuId = "settings.spending", place = "Brain, under Spending", words = "money; budget; bank"),
        SettingsSearch.Elsewhere(
            menuId = "brain.memory.auto", place = "Brain, under Memory",
            words = "saved facts; memories; what Atlas remembers",
        ),
        SettingsSearch.Elsewhere(
            menuId = "entry.history", place = "Brain, under History",
            words = "chat history; past chats; old conversations",
        ),
    )
}
