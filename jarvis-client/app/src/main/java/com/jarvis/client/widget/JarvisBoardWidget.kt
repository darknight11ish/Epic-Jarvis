package com.jarvis.client.widget

import com.jarvis.client.widget.WidgetGlass.widgetGround
import android.content.Context
import android.content.Intent
import androidx.compose.runtime.Composable
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.glance.GlanceId
import androidx.glance.GlanceModifier
import androidx.glance.action.Action
import androidx.glance.action.ActionParameters
import androidx.glance.action.actionParametersOf
import androidx.glance.action.actionStartActivity
import androidx.glance.action.clickable
import androidx.glance.appwidget.GlanceAppWidget
import androidx.glance.appwidget.GlanceAppWidgetReceiver
import androidx.glance.appwidget.LinearProgressIndicator
import androidx.glance.appwidget.SizeMode
import androidx.glance.appwidget.action.ActionCallback
import androidx.glance.appwidget.action.actionRunCallback
import androidx.glance.appwidget.action.actionStartActivity as actionStartActivityIntent
import androidx.glance.appwidget.cornerRadius
import androidx.glance.appwidget.provideContent
import androidx.glance.appwidget.updateAll
import androidx.glance.background
import androidx.glance.layout.Alignment
import androidx.glance.layout.Box
import androidx.glance.layout.Column
import androidx.glance.layout.Row
import androidx.glance.layout.Spacer
import androidx.glance.layout.fillMaxSize
import androidx.glance.layout.fillMaxWidth
import androidx.glance.layout.height
import androidx.glance.layout.padding
import androidx.glance.layout.width
import androidx.glance.text.FontWeight
import androidx.glance.text.Text
import androidx.glance.text.TextStyle
import androidx.glance.unit.ColorProvider
import com.jarvis.client.JarvisRuntime
import com.jarvis.client.LinkState
import com.jarvis.client.MainActivity
import com.jarvis.client.data.QuickTiles
import com.jarvis.client.data.TileAction
import com.jarvis.client.net.ApiError
import com.jarvis.client.net.ApiResult
import com.jarvis.client.net.JarvisWidgets
import com.jarvis.client.net.PlainErrors
import com.jarvis.client.service.EventService
import com.jarvis.client.service.QuickTileService
import kotlinx.serialization.json.JsonObject

/**
 * "Jarvis widget" 1, 2 and 3 on the home screen: each draws the saved widget
 * the owner gave its slot under Brain, Widgets ([JarvisWidgets],
 * docs/JARVIS-API.md section 86). The same shape as the Quick Settings tile
 * slots: Android cannot add a widget type at run time, so the app ships
 * three and the owner assigns each one.
 *
 * It draws blocks natively from the PC's filled-in answer, through
 * [JarvisWidgets.viewOf] - the rule the desktop and the PC share - so only
 * the five block kinds and the five tile buttons can ever appear, whatever
 * the PC sends. The ARRANGEMENT (one of four, [JarvisWidgets.LAYOUTS]) comes
 * from [JarvisWidgets.boardOf], also shared: it decides which block is drawn
 * large and in what order, never what a block may show.
 *
 * THE HOME SCREEN IS PUBLIC. Anyone holding the phone sees it without
 * unlocking Jarvis, so while App lock or "Hide memory lists and chat
 * history" is on, every private block (reminders, timers, Today cards,
 * to-do items, what is playing) shows its label and "Hidden - open Jarvis to
 * see it." instead of its words ([JarvisWidgets.hide]). Counts, the disk and
 * the focus countdown stay.
 *
 * READ ONLY, ON A CONNECTED LINK. Like [ApprovalWidget], a process the
 * launcher woke only to draw this has no link: then it says "Not up to date"
 * and opens the app, rather than draw something it has not checked. A link
 * that is CONNECTED but still catching up DOES read: rule 4 holds ACTING on a
 * stale link, and every button holds itself where it is tapped
 * ([BoardButtonCallback] -> [QuickTiles.decide]); a `!stale` gate here drew
 * "Not up to date" over a working link and switched off the read that clears
 * staleness (docs/ARCHITECTURE.md, "stale is deliberately not a condition on
 * either side"). Nothing is kept on the phone between draws - not the widget,
 * not its words.
 *
 * BUTTONS follow the tiles exactly: [QuickTiles.decide] decides, and
 * [QuickTileService.perform] does it - held on a stale link (rule 4) except
 * Stop everything, "Brief me" only opens the app (behind App lock). Under
 * App lock every button but Stop everything only opens Jarvis, which asks
 * for the unlock, and does nothing on its own. Never Approve or Deny.
 */
open class JarvisBoardWidget(private val slot: Int) : GlanceAppWidget() {

    override val sizeMode: SizeMode = SizeMode.Exact

    override suspend fun provideGlance(context: Context, id: GlanceId) {
        // Bounded, and terminal in every branch (WidgetStates.board). The
        // read used to be bare: `JarvisRuntime.widgetShow` runs on the general
        // HTTP client, whose read timeout is 120 s on purpose (chat streams),
        // so one unreachable desktop could hold this widget's whole draw open
        // for two minutes and then draw nothing. It is one budgeted read now,
        // and running out of budget is its own state - "Could not reach your
        // PC" - not an empty widget and not a wait.
        val ready = WidgetRuntime.start(context) && JarvisRuntime.isInitialized
        val paired = ready && JarvisRuntime.isPaired()
        // CONNECTED, not "live" (see this class's own comment): a link that is
        // merely catching up still reads, and reading is what clears it.
        val connected = ready && JarvisRuntime.link.value == LinkState.CONNECTED
        val chosen = if (ready) JarvisRuntime.settings.homeWidgets.value.getOrNull(slot) else null
        val security = if (ready) JarvisRuntime.settings.security.value else null
        // Fails closed: settings that cannot be read count as hidden.
        val hideWords = security == null || security.appLock || security.privateLists

        var view: JarvisWidgets.View? = null
        val state = if (!ready || !paired || chosen == null || !connected) {
            // Nothing is asked of the PC until all four of those hold; each of
            // them has its own words, so none is ever shown as "empty".
            WidgetStates.board(ready, paired, chosen != null, connected, WidgetStates.Read.CONTENT)
        } else {
            val answer = WidgetRuntime.readWidget(chosen)
            view = (answer as? ApiResult.Ok<JsonObject>)?.let { JarvisWidgets.viewOf(it.value) }
            val read = when {
                answer == null -> WidgetStates.Read.TIMED_OUT
                answer is ApiResult.Failed && answer.error == ApiError.NotFound -> WidgetStates.Read.GONE
                // An answer that is not a drawable view (not ok, no blocks
                // we know) is "could not read this widget", not "nothing to
                // show": the two are different sentences on purpose.
                view == null -> WidgetStates.Read.FAILED
                else -> WidgetStates.Read.CONTENT
            }
            WidgetStates.board(ready, paired, true, connected, read)
        }

        // The look the card is drawn in (2026-11-14). A message state has no
        // widget and so no look: it keeps the default colours, which are
        // exactly the ones every widget had before the look existed.
        val palette = BoardPalette(view?.look ?: JarvisWidgets.LOOK_DEFAULT)

        // The glass look (WidgetGlass), read when the card is drawn.
        val glass = WidgetGlass.on()
        provideContent {
            Box(
                modifier = GlanceModifier
                    .fillMaxSize()
                    .widgetGround(palette.Background, glass && palette.glassable, 16.dp)
                    .padding(12.dp),
            ) {
                val v = view
                if (state == WidgetStates.Board.CONTENT && v != null) {
                    Board(context, if (hideWords) JarvisWidgets.hide(v) else v, security?.appLock, palette)
                } else {
                    val words = WidgetStates.boardWords(state)
                    MessageState(words.first, words.second, palette)
                }
            }
        }
    }

    @Composable
    private fun MessageState(headline: String, sub: String, palette: BoardPalette) {
        Column(
            modifier = GlanceModifier.fillMaxSize().clickable(actionStartActivity<MainActivity>()),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                text = headline,
                style = TextStyle(color = palette.TextHi, fontSize = 12.sp, fontWeight = FontWeight.Bold),
            )
            Spacer(GlanceModifier.height(2.dp))
            Text(sub, style = TextStyle(color = palette.TextMuted, fontSize = 11.sp))
        }
    }

    @Composable
    private fun Board(context: Context, view: JarvisWidgets.View, appLock: Boolean?, palette: BoardPalette) {
        // One arrangement rule, shared with the desktop (JarvisWidgets.boardOf,
        // tools/gen_widget_cases.py): the block drawn large, then the rest in
        // order, then the buttons two to a row. Nothing here decides WHAT goes
        // where - that is the pure rule the JVM tests prove.
        val board = JarvisWidgets.boardOf(view)
        Column(modifier = GlanceModifier.fillMaxSize()) {
            Column(
                modifier = GlanceModifier.defaultWeight().fillMaxWidth()
                    .clickable(actionStartActivity<MainActivity>()),
            ) {
                board.big?.let { BigCount(it, palette) }
                for (b in board.blocks) {
                    Part(b, palette)
                    Spacer(GlanceModifier.height(3.dp))
                }
            }
            // Two to a row, so four still fit a 4x2 widget.
            for (pair in board.buttons.chunked(2)) {
                Spacer(GlanceModifier.height(4.dp))
                Row(modifier = GlanceModifier.fillMaxWidth()) {
                    pair.forEachIndexed { i, b ->
                        if (i > 0) Spacer(GlanceModifier.width(6.dp))
                        PillButton(
                            b.label, press(context, b.action, appLock),
                            GlanceModifier.defaultWeight(), palette,
                        )
                    }
                }
            }
        }
    }

    /** "big": the number at 28sp - more than double a block's 13sp value - so
     *  a count is what the eye lands on. Its label and note stay small. */
    @Composable
    private fun BigCount(b: JarvisWidgets.Block.Count, palette: BoardPalette) {
        Column(modifier = GlanceModifier.fillMaxWidth()) {
            Text(b.label, maxLines = 1, style = small(palette.TextMuted))
            if (b.value.isNotEmpty()) {
                Text(
                    b.value, maxLines = 1,
                    style = TextStyle(color = palette.Accent, fontSize = 28.sp, fontWeight = FontWeight.Bold),
                )
            }
            if (b.note.isNotEmpty()) Text(b.note, maxLines = 1, style = small(palette.TextMuted))
        }
    }

    /** One block, drawn the one way it is always drawn - whatever the layout. */
    @Composable
    private fun Part(b: JarvisWidgets.Block, palette: BoardPalette) {
        when (b) {
            is JarvisWidgets.Block.Title -> Text(
                b.text, maxLines = 1,
                style = TextStyle(color = palette.TextHi, fontSize = 14.sp, fontWeight = FontWeight.Bold),
            )
            is JarvisWidgets.Block.Count -> {
                Row(modifier = GlanceModifier.fillMaxWidth()) {
                    Text(b.label, maxLines = 1, style = small(palette.TextMuted))
                    Spacer(GlanceModifier.defaultWeight())
                    if (b.value.isNotEmpty()) {
                        Text(b.value, style = TextStyle(color = palette.Accent, fontSize = 13.sp, fontWeight = FontWeight.Bold))
                    }
                }
                if (b.note.isNotEmpty()) Text(b.note, maxLines = 1, style = small(palette.TextMuted))
            }
            is JarvisWidgets.Block.Items -> {
                Text(b.label, maxLines = 1, style = small(palette.TextMuted))
                for ((words, whenWords) in b.items) {
                    Text(
                        if (whenWords.isEmpty()) words else "$whenWords  $words",
                        maxLines = 1, style = small(palette.TextHi),
                    )
                }
                if (b.more > 0) Text("+${b.more} more", style = small(palette.Accent))
                if (b.items.isEmpty() && b.note.isEmpty() && b.empty.isNotEmpty()) {
                    Text(b.empty, maxLines = 1, style = small(palette.TextMuted))
                }
                if (b.note.isNotEmpty()) Text(b.note, maxLines = 1, style = small(palette.TextMuted))
            }
            is JarvisWidgets.Block.Progress -> {
                Row(modifier = GlanceModifier.fillMaxWidth()) {
                    Text(b.label, maxLines = 1, style = small(palette.TextMuted))
                    Spacer(GlanceModifier.defaultWeight())
                    if (b.value.isNotEmpty()) Text(b.value, maxLines = 1, style = small(palette.TextHi))
                }
                LinearProgressIndicator(
                    progress = b.fraction.toFloat(),
                    modifier = GlanceModifier.fillMaxWidth().height(4.dp),
                    color = palette.Accent,
                    backgroundColor = palette.Surface1,
                )
                if (b.note.isNotEmpty()) Text(b.note, maxLines = 1, style = small(palette.TextMuted))
            }
            is JarvisWidgets.Block.Button -> Unit
        }
    }

    private fun small(color: ColorProvider) = TextStyle(color = color, fontSize = 11.sp)

    /** "Brief me" opens the app straight from the tap (the tile's own
     *  OpenBriefing). Under App lock every other button except Stop
     *  everything only opens Jarvis, which asks for the unlock first, and
     *  does nothing on its own ([QuickTiles.widgetOpensApp]); otherwise it
     *  goes through [BoardButtonCallback]. [appLock] null: settings could not
     *  be read, which counts as locked. */
    private fun press(context: Context, action: TileAction, appLock: Boolean?): Action =
        if (action == TileAction.BRIEF_ME) {
            actionStartActivityIntent(
                Intent(context, MainActivity::class.java)
                    .setAction(MainActivity.ACTION_OPEN_BRIEFING)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
            )
        } else if (QuickTiles.widgetOpensApp(action, appLock)) {
            actionStartActivity<MainActivity>()
        } else {
            actionRunCallback<BoardButtonCallback>(actionParametersOf(BoardButtonCallback.PARAM_ACTION to action.wire))
        }

    @Composable
    private fun PillButton(label: String, onClick: Action, modifier: GlanceModifier, palette: BoardPalette) {
        Box(
            modifier = modifier
                .background(palette.Surface1)
                .cornerRadius(10.dp)
                .clickable(onClick)
                .padding(vertical = 8.dp),
            contentAlignment = Alignment.Center,
        ) {
            Text(label, maxLines = 1, style = TextStyle(color = palette.Accent, fontSize = 12.sp, fontWeight = FontWeight.Bold))
        }
    }
}

/** Slot 1 ("Jarvis widget 1" in the launcher's widget list). */
class JarvisBoardWidgetOne : JarvisBoardWidget(0)

/** Slot 2. */
class JarvisBoardWidgetTwo : JarvisBoardWidget(1)

/** Slot 3. */
class JarvisBoardWidgetThree : JarvisBoardWidget(2)

/** Slots 4 to 6 (2026-12-11, the owner's "more slots"). */
class JarvisBoardWidgetFour : JarvisBoardWidget(3)

class JarvisBoardWidgetFive : JarvisBoardWidget(4)

class JarvisBoardWidgetSix : JarvisBoardWidget(5)

class JarvisBoardWidgetOneReceiver : GlanceAppWidgetReceiver() {
    override val glanceAppWidget: GlanceAppWidget = JarvisBoardWidgetOne()
}

class JarvisBoardWidgetTwoReceiver : GlanceAppWidgetReceiver() {
    override val glanceAppWidget: GlanceAppWidget = JarvisBoardWidgetTwo()
}

class JarvisBoardWidgetThreeReceiver : GlanceAppWidgetReceiver() {
    override val glanceAppWidget: GlanceAppWidget = JarvisBoardWidgetThree()
}

class JarvisBoardWidgetFourReceiver : GlanceAppWidgetReceiver() {
    override val glanceAppWidget: GlanceAppWidget = JarvisBoardWidgetFour()
}

class JarvisBoardWidgetFiveReceiver : GlanceAppWidgetReceiver() {
    override val glanceAppWidget: GlanceAppWidget = JarvisBoardWidgetFive()
}

class JarvisBoardWidgetSixReceiver : GlanceAppWidgetReceiver() {
    override val glanceAppWidget: GlanceAppWidget = JarvisBoardWidgetSix()
}

/** Redraws all six slots (each reads the PC again when it draws). */
object JarvisBoardWidgets {
    suspend fun updateAll(context: Context) {
        runCatching { JarvisBoardWidgetOne().updateAll(context) }
        runCatching { JarvisBoardWidgetTwo().updateAll(context) }
        runCatching { JarvisBoardWidgetThree().updateAll(context) }
        runCatching { JarvisBoardWidgetFour().updateAll(context) }
        runCatching { JarvisBoardWidgetFive().updateAll(context) }
        runCatching { JarvisBoardWidgetSix().updateAll(context) }
    }
}

/**
 * One button on a home-screen Jarvis widget: the Quick Settings tile's own
 * decision ([QuickTiles.decide]) and action ([QuickTileService.perform]).
 * Under App lock the button is drawn as "open Jarvis" instead and never
 * reaches here ([QuickTiles.widgetOpensApp], the owner's 2026-09-28 rule);
 * a tap on a button drawn before App lock went on is refused here too.
 */
class BoardButtonCallback : ActionCallback {

    override suspend fun onAction(context: Context, glanceId: GlanceId, parameters: ActionParameters) {
        val action = TileAction.fromWire(parameters[PARAM_ACTION]) ?: return
        val app = context.applicationContext
        runCatching { JarvisRuntime.initialize(app) }
        if (!JarvisRuntime.isInitialized) return
        // The button was drawn before App lock went on (the redraw has not
        // happened yet): do nothing, say why, and redraw so the next tap
        // opens Jarvis. A widget's background tap cannot open the app itself.
        if (QuickTiles.widgetOpensApp(action, JarvisRuntime.settings.security.value.appLock)) {
            QuickTileService.say(app, QuickTiles.WIDGET_LOCKED)
            runCatching { JarvisBoardWidgets.updateAll(app) }
            return
        }
        val paired = JarvisRuntime.isPaired()
        val decision = QuickTiles.decide(
            action = action,
            paired = paired,
            connected = JarvisRuntime.link.value == LinkState.CONNECTED,
            stale = JarvisRuntime.stale.value,
            appLock = JarvisRuntime.settings.security.value.appLock,
            phoneLocked = QuickTileService.phoneLocked(app),
            staleWords = PlainErrors.shown("link_stale").text,
        )
        when (decision) {
            QuickTiles.Decision.Run -> QuickTileService.perform(app, action)
            is QuickTiles.Decision.Held -> QuickTileService.say(app, decision.why)
            QuickTiles.Decision.Reconnect -> {
                if (paired) EventService.start(app)
                QuickTileService.say(app, JarvisWidgets.W_STALE_SUB)
            }
            QuickTiles.Decision.UnlockThenRun -> QuickTileService.say(app, UNLOCK_FIRST)
            // Not reached: "Brief me" opens the app from the tap itself, and
            // a button always has an action. Plain words anyway, not the
            // "not connected" line these used to show.
            QuickTiles.Decision.OpenBriefing -> QuickTileService.say(app, OPEN_FOR_BRIEFING)
            QuickTiles.Decision.OpenChooser -> QuickTileService.say(app, JarvisWidgets.W_NONE_SUB)
        }
    }

    companion object {
        val PARAM_ACTION = ActionParameters.Key<String>("board_action")
        const val UNLOCK_FIRST = "Unlock your phone first, then tap it again."
        const val OPEN_FOR_BRIEFING = "Open Atlas to hear your briefing."
    }
}

/**
 * A widget's colours, computed from its [JarvisWidgets.Look] (2026-11-14):
 * the contrast gives the four base colours, the accent gives the accent, and
 * the shade gives the ALPHA on the background and the panel - and on nothing
 * else. Text is never transparent (WIDGET-LOOK-SPEC section 3, rule 3), so
 * "see-through" moves the card and the buttons' ground, never the words.
 *
 * "normal + solid" here is exactly the fixed palette this widget shipped with
 * (background `#04070C`, surface `#0E1822`, accents `#63F7FF`), so every
 * widget saved before the look existed draws identically.
 *
 * WHY ALPHA IS EXPECTED TO REACH THE LAUNCHER, and how far that is proven.
 * The chain was read out of the pinned libraries in the Gradle cache on
 * 2026-11-14 (no `-sources` jar exists there; these are the AARs' bytecode):
 *
 *  1. `ColorProvider(Color(argb))` builds an `androidx.glance.unit.FixedColorProvider`
 *     (`glance-1.1.1.aar`, `ColorProviderKt.ColorProvider-8_81llA`).
 *  2. `glance-appwidget-1.1.1.aar` -> `ApplyModifiersKt.applyBackgroundModifier$applyBackgroundColorModifier`
 *     matches that type and calls `ColorKt.toArgb(Color)` (which returns the
 *     packed ARGB, alpha in the top byte - `ui-graphics` 1.7.0
 *     `ColorKt.toArgb-8_81llA` is `convert(...).value ushr 32`), then
 *     `androidx.core.widget.RemoteViewsCompat.setViewBackgroundColor(view, id, argb)`.
 *  3. `core-remoteviews-1.1.0.aar`, `RemoteViewsCompat.setViewBackgroundColor(RemoteViews, int, int)`
 *     calls `RemoteViews.setInt(id, "setBackgroundColor", colorInt)` with the int
 *     untouched - so the alpha byte is in the RemoteViews command.
 *  4. Glance's own root layout (`root_match_match.xml`, `glance_frame.xml`) sets
 *     no background of its own, so there is nothing opaque painted under the
 *     card that would swallow the alpha.
 *
 * What is NOT proven: that a LAUNCHER composites it over the wallpaper. That
 * has never been seen on a device in this project (the field-test line is
 * "Set a widget to See-through and put it on the home screen - does your
 * wallpaper show through it?"). The failure is graceful by construction: the
 * same colour at alpha 255 is the solid look, so a launcher that ignores alpha
 * still draws a readable widget.
 */
private class BoardPalette(look: JarvisWidgets.Look) {
    private val contrast = JarvisWidgets.contrastOf(look.contrast)
    private val shade = JarvisWidgets.shadeOf(look.shade)
    private val accent = JarvisWidgets.accentOf(look.accent)

    /**
     * Whether the phone's glass look may dress this card: only the solid,
     * normal-contrast look. A card the PC set to see-through or to High
     * contrast keeps exactly that (WidgetGlass).
     */
    val glassable: Boolean = shade.id == "solid" && contrast.id == "normal"

    /** The shade's background alpha - the only place it is applied. */
    val Background = ColorProvider(Color(JarvisWidgets.argb(contrast.bg, shade.alpha)))

    /** The panels: buttons and a bar's track. The shade's own second alpha. */
    val Surface1 = ColorProvider(Color(JarvisWidgets.argb(contrast.surface, shade.surfaceAlpha)))

    // No shade on any of these three: text is never transparent.
    val TextHi = ColorProvider(Color(JarvisWidgets.argb(contrast.textHi)))
    val TextMuted = ColorProvider(Color(JarvisWidgets.argb(contrast.textMuted)))
    val Accent = ColorProvider(Color(JarvisWidgets.argb(accent.color)))
}
