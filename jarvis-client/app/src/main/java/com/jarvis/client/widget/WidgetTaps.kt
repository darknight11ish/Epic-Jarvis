package com.jarvis.client.widget

import android.content.Context
import android.content.Intent
import androidx.glance.action.Action
import androidx.glance.appwidget.action.actionStartActivity
import com.jarvis.client.MainActivity

/*
 * A widget tap says WHERE it goes. A bare "start the app" brought back
 * whatever screen was last open, so tapping "No habits yet" could show the
 * calendar (field test, 2026-12-20). These only navigate; App lock still comes
 * first.
 */
private fun open(context: Context, what: String): Action =
    actionStartActivity(
        Intent(context, MainActivity::class.java)
            .setAction(what)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
    )

internal fun openHome(context: Context): Action = open(context, MainActivity.ACTION_OPEN_HOME)

internal fun openHabits(context: Context): Action = open(context, MainActivity.ACTION_OPEN_HABITS)

internal fun openWidgets(context: Context): Action = open(context, MainActivity.ACTION_OPEN_WIDGETS)
