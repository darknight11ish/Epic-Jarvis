package com.jarvis.client.ui.parts

import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.runtime.mutableIntStateOf
import com.jarvis.client.ui.theme.LocalLiquid
import com.jarvis.client.ui.theme.LiquidGlass
import androidx.compose.ui.graphics.Brush
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.compositionLocalOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import kotlinx.coroutines.delay
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Shape
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.text.font.FontWeight
import com.jarvis.client.LinkState
import com.jarvis.client.net.MenuWords
import com.jarvis.client.ui.theme.LocalAccent
import com.jarvis.client.ui.theme.LocalAnimTint
import com.jarvis.client.ui.theme.LocalChrome
import com.jarvis.client.ui.theme.LocalMotion
import com.jarvis.client.ui.theme.LocalRadii
import androidx.compose.foundation.clickable
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.LocalTextStyle
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.foundation.selection.toggleable
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import com.jarvis.client.ui.theme.LocalPlateEdges
import com.jarvis.client.ui.theme.LocalSpacing
import com.jarvis.client.ui.theme.PlateEdges
import com.jarvis.client.ui.theme.contrastRatio
import androidx.compose.ui.graphics.compositeOver

/**
 * A tap that presses.
 *
 * Replaces Material's ripple, which is a circle of someone else's brand
 * expanding across a surface that is meant to look machined. A spring on scale
 * is both cheaper (a draw-phase read, no recomposition) and more physical: the
 * thing you touched moves, and nothing else does.
 *
 * Honours reduced motion by not scaling at all — the click still works.
 *
 * Carries the 48dp touch minimum itself (UI audit 2026-10-05, finding A4).
 * `JarvisTheme` already promised "every control in Parts.kt keeps its 48dp
 * minimum in Compact too", and the components here kept it one at a time -
 * but `pressable` did not, and it had 34 call sites, five of them bare text
 * (FaqScreen's GitHub link and third-party notices among them, about 19dp
 * tall when the audit read the source). The minimum was then a rule every
 * new call site had to remember, which is how twelve of them came to be too
 * small. [minTouchTarget] is applied before `clickable` so it grows the area
 * that answers a tap and the press animation's centre, never a painted pill
 * (the a11y-12 ordering note in AppearanceScreen's chips) and never a
 * swatch's own square (FaceEditor's palette passes 0.dp, see there).
 */
@Composable
fun Modifier.pressable(
    enabled: Boolean = true,
    role: Role = Role.Button,
    /** 48.dp, Android's own minimum; a call site that cannot fit one opts out. */
    minTouchTarget: Dp = 48.dp,
    /** A control on Liquid Glass lifts toward the finger instead of sinking. */
    lift: Boolean = false,
    onClick: () -> Unit,
): Modifier {
    val motion = LocalMotion.current
    val interaction = remember { MutableInteractionSource() }
    val pressed by interaction.collectIsPressedAsState()
    val glass = LocalLiquid.current
    val lifts = lift && glass.bend && !glass.still
    val scale by animateFloatAsState(
        targetValue = if (pressed && !motion.reduced) {
            if (lifts) 1.045f else 0.972f
        } else {
            1f
        },
        animationSpec = spring(
            dampingRatio = Spring.DampingRatioMediumBouncy,
            stiffness = if (lifts) Spring.StiffnessLow / glass.slow.coerceIn(0.25f, 4f) else Spring.StiffnessHigh,
        ),
        label = "press",
    )
    return this
        .graphicsLayer { scaleX = scale; scaleY = scale }
        // The invisible minimum. heightIn, not size: a control already taller
        // than 48dp keeps its height, so nothing that was big enough grows.
        .heightIn(min = minTouchTarget)
        .clickable(
            interactionSource = interaction,
            // Null, deliberately: see above.
            indication = null,
            enabled = enabled,
            role = role,
            onClick = onClick,
        )
}

/**
 * The standard raised surface.
 *
 * A hairline rather than a shadow. Every `shadow()` or Card elevation is a
 * RenderNode with an outline shadow rasterised on every frame while the list
 * scrolls — twenty cards is an estimated 2–8ms, and this design is flat plates
 * and 1dp borders, so it never wanted them.
 */
@Composable
fun Plate(
    modifier: Modifier = Modifier,
    tone: Color? = null,
    outline: Color? = null,
    shape: Shape? = null,
    content: @Composable ColumnScope.() -> Unit,
) {
    val chrome = LocalChrome.current
    val radii = LocalRadii.current
    val edges = LocalPlateEdges.current
    val s = shape ?: radii.cardShape
    // The 1dp border the design always described ("flat plates and 1dp
    // borders") used to be drawn only where surface1 equals surface0, which
    // is High Contrast alone - Void's surface1 is #070A0F, not black, whatever
    // an older version of this comment said. Everywhere else a plate stood
    // off the page by tone only, about 1.06:1, so cards barely registered and
    // screens read as text floating on black. So every plate now gets the
    // decorative `hairline` (1.2-2.0:1, which is right for a card edge; the
    // words inside say what it is) unless the owner picks "Panel edges: None".
    //
    // A flat theme keeps the stronger edge under EVERY setting, None
    // included: with no tone difference, None would leave no boundary at all.
    // An explicit `outline` from the caller always wins.
    val flat = chrome.surface1 == chrome.surface0
    // The Liquid Glass theme (Liquid.kt): a plate with no colour of its own
    // lets the field behind the screen through, under a rim lit from above. A
    // plate a caller coloured (a warning) keeps that colour. High Contrast
    // never gets here: the theme is off there.
    val liquid = LocalLiquid.current
    val pane = liquid.on && tone == null && outline == null
    val effectiveOutline = outline ?: when {
        flat -> chrome.hairlineStrong
        edges == PlateEdges.NONE -> null
        else -> chrome.hairline
    }
    // Bevel's "light catch": one static 1dp line just inside the top edge,
    // drawn once per draw of the plate - no blur, no shadow, no animation.
    // Inset by the corner radius at both ends so it never pokes out past a
    // rounded corner. On a light theme a line lighter than a white card is
    // invisible, so there it is the plain hairline and reads as an engraved
    // top edge instead.
    val catchColor = when {
        chrome.dark -> chrome.hairlineStrong
        else -> chrome.hairline
    }
    val catchInset = radii.card
    Column(
        modifier
            .fillMaxWidth()
            .clip(s)
            .background(
                tone ?: if (pane) {
                    chrome.surface1.copy(alpha = LiquidGlass.cardKeep(liquid.clear))
                } else {
                    chrome.surface1
                },
            )
            .then(
                if (edges == PlateEdges.BEVEL) {
                    Modifier.drawBehind {
                        val stroke = 1.dp.toPx()
                        // Below the 1dp border when there is one, so the two
                        // lines sit side by side instead of on top of each other.
                        val y = (if (effectiveOutline != null) stroke else 0f) + stroke / 2f
                        val inset = catchInset.toPx()
                        if (size.width > inset * 2f) {
                            drawLine(
                                color = catchColor,
                                start = Offset(inset, y),
                                end = Offset(size.width - inset, y),
                                strokeWidth = stroke,
                            )
                        }
                    }
                } else {
                    Modifier
                },
            )
            .then(
                if (pane) {
                    val lit = if (chrome.dark) chrome.textHi else chrome.surface1
                    Modifier.border(
                        1.dp,
                        Brush.verticalGradient(
                            0f to lit.copy(alpha = if (chrome.dark) 0.45f else 1f),
                            0.35f to chrome.hairline,
                            1f to chrome.hairlineStrong,
                        ),
                        s,
                    )
                } else if (effectiveOutline != null) {
                    Modifier.border(1.dp, effectiveOutline, s)
                } else {
                    Modifier
                },
            )
            .padding(LocalSpacing.current.plate),
        content = content,
    )
}

/**
 * The uppercase section label.
 *
 * Tracked out. At 11sp, uppercase without letter-spacing reads as shouting
 * rather than as a label — the desktop tracks its kickers 0.4–0.7px and the
 * phone tracked them not at all.
 */
/**
 * The tracked, semi-bold look of a section label or a pill. Only for a few
 * words: sentences use `labelSmall` as it is.
 */
@Composable
private fun kickerStyle(): TextStyle = MaterialTheme.typography.labelSmall.copy(
    fontWeight = FontWeight.SemiBold,
    fontSize = 11.5.sp,
    lineHeight = 15.sp,
    letterSpacing = 0.09.em,
)

@Composable
fun Kicker(text: String, modifier: Modifier = Modifier, color: Color? = null) {
    Text(
        text.uppercase(),
        style = kickerStyle(),
        color = color ?: LocalChrome.current.textLo,
        modifier = modifier,
    )
}

/**
 * The fully-round chip: "this is a label, not a control".
 *
 * The phone had no such shape anywhere while the desktop used it for route
 * badges, note chips, approval targets and digest kinds, so the one shape
 * signal that separates a fact from a button was missing on the device where
 * mistaking one for the other costs the most.
 */
@Composable
fun Pill(
    text: String,
    modifier: Modifier = Modifier,
    color: Color? = null,
    filled: Boolean = false,
) {
    val chrome = LocalChrome.current
    val shape = LocalRadii.current.chipShape
    val c = color ?: chrome.textMid
    Text(
        text,
        style = kickerStyle(),
        color = if (filled) chrome.surface0 else c,
        modifier = modifier
            .clip(shape)
            .background(if (filled) c else c.copy(alpha = 0.13f))
            .padding(horizontal = 9.dp, vertical = 4.dp),
    )
}

/** A status dot. Always paired with a word — never the only signal. */
@Composable
fun Dot(color: Color, modifier: Modifier = Modifier, size: Int = 8) {
    Box(modifier.size(size.dp).clip(CircleShape).background(color))
}

/**
 * Whether what is on the screen below can be trusted, said in words.
 *
 * Lifted out of BrainScreen, where it was private and therefore used on one
 * screen out of five. Rule 4 blocks *acting* on a stale stream; it does not
 * stop a screen showing what it last knew - but a screen that shows last-known
 * data and does not say so is the one thing that rule cannot tolerate, because
 * the owner cannot tell "nothing is waiting" from "I stopped being told".
 *
 * "Live." on its own describes the event stream, not the data under it. Mind
 * and Inbox are read once when they open, so ten minutes later a bare "Live."
 * sat over ten-minute-old numbers. Given [readWhat], the line splits into its
 * two halves - "Link live · board read 2 min ago" - and the age ticks on a
 * slow timer (see [rememberTickingNow]), not every frame.
 *
 * @param fetchedAtMs when the data below was read. 0 means not yet, and reads
 *   "Reading…". The default, 1, means the caller does not time its data, and
 *   keeps the old bare "Live.".
 * @param readWhat what was read, e.g. "Board" or "Inbox". Null keeps the old
 *   wording.
 * @param refreshing true while a re-read is in flight.
 */
@Composable
fun Freshness(
    link: LinkState,
    stale: Boolean,
    fetchedAtMs: Long = 1L,
    readWhat: String? = null,
    refreshing: Boolean = false,
) {
    val chrome = LocalChrome.current
    val bad = stale || link != LinkState.CONNECTED
    val timed = readWhat != null && fetchedAtMs > 1L
    // Only a line that shows an age needs a clock. Called conditionally on
    // purpose: an untimed line should not wake up every few seconds.
    val age = if (timed) ageText(rememberTickingNow(fetchedAtMs) - fetchedAtMs) else null
    val what = readWhat?.lowercase()
    Row(verticalAlignment = Alignment.CenterVertically) {
        Dot(if (bad) chrome.warnMark else chrome.okMark)
        Spacer(Modifier.width(10.dp))
        Text(
            when {
                link != LinkState.CONNECTED && age != null ->
                    "Not connected. Everything below is last known, read $age."
                link != LinkState.CONNECTED -> "Not connected. Everything below is last known."
                stale && age != null ->
                    "The stream is stale. Everything below is last known, read $age."
                stale -> "The stream is stale. Everything below is last known."
                fetchedAtMs == 0L -> "Reading…"
                age != null && refreshing -> "Link live · $what read $age · refreshing…"
                age != null -> "Link live · $what read $age"
                else -> "Live."
            },
            style = MaterialTheme.typography.bodyMedium,
            color = if (bad) chrome.warnInk else chrome.textMid,
        )
    }
}

/**
 * The wall clock, re-read every [periodMs] rather than every frame - for
 * "read 2 min ago" lines, which only need to move once a minute. Restarts
 * (and so re-reads at once) whenever [key] changes, so a fresh read never
 * shows an age worked out from a clock that is still up to a period behind.
 */
@Composable
fun rememberTickingNow(key: Any? = null, periodMs: Long = 15_000L): Long {
    var now by remember { mutableStateOf(System.currentTimeMillis()) }
    LaunchedEffect(key, periodMs) {
        while (true) {
            now = System.currentTimeMillis()
            delay(periodMs)
        }
    }
    return now
}

/** "just now", "4 min ago", "2 h ago" - coarse on purpose, and never negative. */
fun ageText(elapsedMs: Long): String {
    val s = elapsedMs.coerceAtLeast(0L) / 1000L
    return when {
        s < 60L -> "just now"
        s < 3_600L -> "${s / 60L} min ago"
        s < 86_400L -> "${s / 3_600L} h ago"
        else -> "${s / 86_400L} d ago"
    }
}

/** A value longer than this is drawn under its label, not beside it. */
const val LONG_FIELD_VALUE = 36

/** A label/value row (value under the label when it is long), with the value in the machine face when it is one. */
@Composable
fun Field(
    label: String,
    value: String,
    modifier: Modifier = Modifier,
    valueColor: Color? = null,
    machine: Boolean = false,
) {
    val chrome = LocalChrome.current
    // A long value used to take the whole row and squeeze the label into a column
    // one letter wide (seen on the phone, 2026-12-02: "Answer ordering (re-ranker)"
    // printed down the screen). Past this length the value goes UNDER its label.
    if (value.length > LONG_FIELD_VALUE) {
        Column(modifier.fillMaxWidth().padding(vertical = LocalSpacing.current.field)) {
            Text(label, style = MaterialTheme.typography.bodyMedium, color = chrome.textMid)
            Text(
                value,
                style = if (machine) {
                    com.jarvis.client.ui.theme.JarvisType.machine
                } else {
                    MaterialTheme.typography.bodyMedium
                },
                color = valueColor ?: chrome.textHi,
            )
        }
        return
    }
    Row(
        modifier.fillMaxWidth().padding(vertical = LocalSpacing.current.field),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(
            label,
            style = MaterialTheme.typography.bodyMedium,
            color = chrome.textMid,
            modifier = Modifier.weight(1f),
        )
        Spacer(Modifier.width(12.dp))
        Text(
            value,
            style = if (machine) {
                com.jarvis.client.ui.theme.JarvisType.machine
            } else {
                MaterialTheme.typography.bodyMedium
            },
            color = valueColor ?: chrome.textHi,
            textAlign = TextAlign.End,
        )
    }
}

/**
 * A determinate bar.
 *
 * Redrawn at the DATA's rate, not the display's, and the needle glides between
 * server values through one float animation. That is where the live feeling
 * comes from — latency, and one thing in motion — not from interpolating a
 * number that only changes once a second.
 */
@Composable
fun Meter(
    fraction: Float,
    modifier: Modifier = Modifier,
    color: Color? = null,
    track: Color? = null,
    height: Int = 6,
) {
    val chrome = LocalChrome.current
    val motion = LocalMotion.current
    val accent = LocalAccent.current
    val target = fraction.coerceIn(0f, 1f)
    val animated by animateFloatAsState(
        targetValue = target,
        animationSpec = motion.state(),
        label = "meter",
    )
    val fill = color ?: accent
    val bed = track ?: chrome.hairline
    Box(
        modifier
            .fillMaxWidth()
            .height(height.dp)
            .clip(RoundedCornerShape(percent = 50))
            .background(bed)
            // Read in the draw phase, so the animation never recomposes anything.
            .drawBehind {
                drawRect(
                    color = fill,
                    size = size.copy(width = size.width * animated),
                )
            },
    )
}

/**
 * The affirmative and destructive pair.
 *
 * Shape is the second channel and it is not decoration: verdant-4 and rose-4
 * are 67.7 ΔE apart to most eyes and 8.2 apart to a deuteranope — both simulate
 * to nearly the same beige (#cbc4ac against #b9ae83, differing by 1.2 on the
 * red-green axis). So the affirmative is filled and the destructive is
 * outlined, and the two are distinguishable with the colour removed entirely.
 */
@Composable
fun RowScope.Affirm(
    text: String,
    enabled: Boolean = true,
    modifier: Modifier = Modifier,
    onClick: () -> Unit,
) {
    val chrome = LocalChrome.current
    val shape = LocalRadii.current.controlShape
    Box(
        modifier
            .weight(1f)
            .heightIn(min = 48.dp)
            .clip(shape)
            .background(if (enabled) chrome.okMark else chrome.hairline)
            .pressable(enabled = enabled, onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            text,
            style = MaterialTheme.typography.labelLarge,
            color = if (enabled) chrome.surface0 else chrome.textLo,
        )
    }
}

@Composable
fun RowScope.Refuse(
    text: String,
    enabled: Boolean = true,
    modifier: Modifier = Modifier,
    onClick: () -> Unit,
) {
    val chrome = LocalChrome.current
    val shape = LocalRadii.current.controlShape
    Box(
        modifier
            .weight(1f)
            .heightIn(min = 48.dp)
            .clip(shape)
            .border(1.5.dp, if (enabled) chrome.badMark else chrome.hairline, shape)
            .pressable(enabled = enabled, onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            text,
            style = MaterialTheme.typography.labelLarge,
            color = if (enabled) chrome.badInk else chrome.textLo,
        )
    }
}

/**
 * A quiet text action. 48dp of touch target regardless of how small it looks.
 *
 * [maxLines] and [overflow] exist for a label in a cell with a fixed width
 * that must not grow or be cut without a sign (the full-screen face bar at a
 * large text size, 2026-11-02): pass `1` with [TextOverflow.Ellipsis] and the
 * words end in "…" instead of overflowing the cell or wrapping it taller.
 * Left at the default, a label wraps as it always has.
 */
@Composable
fun Quiet(
    text: String,
    modifier: Modifier = Modifier,
    color: Color? = null,
    enabled: Boolean = true,
    maxLines: Int = Int.MAX_VALUE,
    overflow: TextOverflow = TextOverflow.Clip,
    onClick: () -> Unit,
) {
    val chrome = LocalChrome.current
    Box(
        modifier
            .heightIn(min = 48.dp)
            .widthIn(min = 48.dp)
            .clip(LocalRadii.current.insetShape)
            .pressable(enabled = enabled, onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        Text(
            text,
            style = MaterialTheme.typography.labelMedium,
            color = if (enabled) (color ?: LocalAccent.current) else chrome.textLo,
            maxLines = maxLines,
            overflow = overflow,
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 8.dp),
        )
    }
}

/**
 * The boxed, full-width action: Connect, Start link, Allow notifications.
 *
 * Every button on Pairing and Checks used to be a stock Material `Button` -
 * its own ripple, a 40dp default minimum, colours from `ButtonDefaults`
 * reaching outside this file's tokens entirely. It was never actually
 * "primary" in a fixed sense across those two screens: the original code
 * painted six different buttons on the same plate background with six
 * different text tints, so [color] says which one this is rather than the
 * component insisting on the accent. Same flat-plate shape as [Plate], same
 * spring-press as every other control here, sized to the 48dp touch minimum.
 *
 * It used to be a bare `surface1` box: 1.06:1 against the page on Reactor and
 * 1.00:1 inside a plate, so "Connect" - the first thing a new owner must
 * press - looked like a floating label, and it was the same box as "Platform
 * checks" beside it. Now it is filled with its own tint at 12% and ringed in
 * `hairlineFocus`, which clears the 3:1 a control's boundary needs on every
 * theme. The quieter choice beside it is [Secondary].
 */
@Composable
fun Primary(
    text: String,
    modifier: Modifier = Modifier,
    color: Color? = null,
    enabled: Boolean = true,
    /** Shows a spinner instead of the label. The click target stays put. */
    busy: Boolean = false,
    onClick: () -> Unit,
) = BoxedAction(text, modifier, color, enabled, busy, emphasised = true, onClick = onClick)

/**
 * The quieter boxed action, for the second choice beside a [Primary]:
 * "Platform checks" next to "Connect", "Ask the desktop again".
 *
 * Told apart from Primary by shape and fill, not by text colour alone - a
 * hairline outline and no fill, against Primary's tinted fill and stronger
 * ring - so the pair reads correctly in greyscale and to a colour-blind eye.
 * Same signature as [Primary], so a call site switches by changing the name.
 */
@Composable
fun Secondary(
    text: String,
    modifier: Modifier = Modifier,
    color: Color? = null,
    enabled: Boolean = true,
    busy: Boolean = false,
    onClick: () -> Unit,
) = BoxedAction(text, modifier, color, enabled, busy, emphasised = false, onClick = onClick)

@Composable
private fun BoxedAction(
    text: String,
    modifier: Modifier,
    color: Color?,
    enabled: Boolean,
    busy: Boolean,
    emphasised: Boolean,
    onClick: () -> Unit,
) {
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    val shape = LocalRadii.current.controlShape
    val tint = color ?: accent
    // Disabled drops the fill and falls back to the decorative hairline, so
    // "not yet" is visible in the shape too and not only in the grey text.
    val edge = when {
        !enabled -> chrome.hairline
        emphasised -> chrome.hairlineFocus
        else -> chrome.hairline
    }
    val fill = if (emphasised && enabled) {
        tint.copy(alpha = 0.12f).compositeOver(chrome.surface1)
    } else {
        chrome.surface1
    }
    // The tinted fill costs the label some contrast: measured across every
    // palette family, an accent that clears 4.5:1 on a plain card can fall
    // to about 3.9:1 on its own 12% fill (Daylight is the worst). Where that
    // happens the label takes the theme's main text colour instead, so the
    // fill never makes a button harder to read.
    val ink = when {
        !enabled -> chrome.textLo
        contrastRatio(tint, fill) >= 4.5f -> tint
        else -> chrome.textHi
    }
    Box(
        modifier
            .heightIn(min = 48.dp)
            .clip(shape)
            .background(fill)
            .border(1.dp, edge, shape)
            .pressable(enabled = enabled && !busy, onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        if (busy) {
            CircularProgressIndicator(
                strokeWidth = 2.dp,
                color = tint,
                modifier = Modifier.size(18.dp),
            )
        } else {
            Text(
                text,
                style = MaterialTheme.typography.labelLarge,
                color = ink,
                textAlign = TextAlign.Center,
                // Now that the box has a visible edge, a long label in a
                // half-width button must not run into it.
                modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp),
            )
        }
    }
}

/**
 * A flat text field: `BasicTextField` in a `surface2` box, the same shape
 * the composer already uses and the same reasoning that composer's own
 * comment gives - the Material text field brings its own container, its own
 * 56dp minimum, its own floating-label animation and its own notched
 * outline, none of which belong in a design made of flat plates and
 * hairlines. Pairing was the one screen still paying for all four.
 */
@Composable
fun TextInput(
    value: String,
    onValueChange: (String) -> Unit,
    modifier: Modifier = Modifier,
    label: String? = null,
    placeholder: String? = null,
    supportingText: String? = null,
    supportingColor: Color? = null,
    /** Masks the value and disables suggestions - for a token, never for prose. */
    password: Boolean = false,
    keyboardOptions: KeyboardOptions = KeyboardOptions.Default,
    keyboardActions: KeyboardActions = KeyboardActions.Default,
    /** False for prose: the field grows to [maxLines] lines, then scrolls. */
    singleLine: Boolean = true,
    maxLines: Int = 6,
) {
    FieldFrame(value.isEmpty(), modifier, label, placeholder, supportingText, supportingColor) {
            textStyle, cursor, focus ->
        BasicTextField(
            value = value,
            onValueChange = onValueChange,
            textStyle = textStyle,
            cursorBrush = cursor,
            visualTransformation = if (password) {
                PasswordVisualTransformation()
            } else {
                VisualTransformation.None
            },
            keyboardOptions = keyboardOptions,
            keyboardActions = keyboardActions,
            singleLine = singleLine,
            maxLines = if (singleLine) 1 else maxLines,
            modifier = focus,
        )
    }
}

/**
 * The same box, for a field whose cursor or selection the screen needs to know
 * (the note editor's formatting buttons change the words at the cursor).
 */
@Composable
fun TextInput(
    value: TextFieldValue,
    onValueChange: (TextFieldValue) -> Unit,
    modifier: Modifier = Modifier,
    label: String? = null,
    maxLines: Int = 6,
) {
    FieldFrame(value.text.isEmpty(), modifier, label, null, null, null) { textStyle, cursor, focus ->
        BasicTextField(
            value = value,
            onValueChange = onValueChange,
            textStyle = textStyle,
            cursorBrush = cursor,
            singleLine = false,
            maxLines = maxLines,
            modifier = focus,
        )
    }
}

@Composable
private fun FieldFrame(
    empty: Boolean,
    modifier: Modifier,
    label: String?,
    placeholder: String?,
    supportingText: String?,
    supportingColor: Color?,
    field: @Composable (TextStyle, SolidColor, Modifier) -> Unit,
) {
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    val radii = LocalRadii.current
    // The field's edge. It used to be marked out by tone alone - surface2 on
    // surface1, 1.06:1 - although Chrome names "an input border" as exactly
    // what `hairlineFocus` (3:1 or better on every theme) exists for. With
    // focus it becomes a 2dp ring in the accent: a change of width as well as
    // colour, so it does not rely on colour alone. The focus flag changes only
    // when focus moves, so this costs nothing per frame.
    var focused by remember { mutableStateOf(false) }
    Column(modifier.fillMaxWidth()) {
        if (label != null) {
            Kicker(label)
            Gap(6)
        }
        Box(
            Modifier
                .fillMaxWidth()
                .clip(radii.controlShape)
                .background(chrome.surface2)
                .border(
                    width = if (focused) 2.dp else 1.dp,
                    color = if (focused) accent else chrome.hairlineFocus,
                    shape = radii.controlShape,
                )
                .padding(horizontal = 14.dp, vertical = 12.dp),
        ) {
            if (empty && placeholder != null) {
                Text(placeholder, style = MaterialTheme.typography.bodyLarge, color = chrome.textLo)
            }
            field(
                LocalTextStyle.current.merge(
                    MaterialTheme.typography.bodyLarge.copy(color = chrome.textHi),
                ),
                SolidColor(accent),
                Modifier
                    .fillMaxWidth()
                    .onFocusChanged { focused = it.isFocused },
            )
        }
        if (supportingText != null) {
            Gap(4)
            Text(
                supportingText,
                style = MaterialTheme.typography.labelSmall,
                color = supportingColor ?: chrome.textLo,
            )
        }
    }
}

/**
 * A dismissible warning line: what went wrong, or what the desktop said no to.
 *
 * Lifted out of HomeScreen, where it was private and therefore used on one
 * screen out of five — the same gap [Freshness] closed for staleness. Every
 * other screen either had nowhere to put `JarvisRuntime.notice` at all
 * (Appearance's own comment used to say the store "refuses the change
 * anyway - the notice explains it in words instead", except nothing on that
 * screen rendered one) or reinvented it.
 */
@Composable
fun Notice(
    text: String,
    onDismiss: () -> Unit,
    /**
     * A failure's technical detail for a bug report, already scrubbed of
     * tokens, keys, passwords, email addresses and user names
     * ([com.jarvis.client.net.PlainErrors.scrubDetails]). Behind "Details",
     * closed until tapped. Null or blank: no toggle.
     */
    details: String? = null,
    /** The failure's ONE fix button ("Try again", "Check the connection settings"...). */
    actionLabel: String? = null,
    onAction: (() -> Unit)? = null,
    /** News, not a fault ("Motion is already set that way."): no warning colour. */
    calm: Boolean = false,
) {
    val chrome = LocalChrome.current
    var open by remember(text) { mutableStateOf(false) }
    // A long message is a short headline here, with all of it under Details,
    // so no sender can fill the screen (NoticeShape).
    val shaped = remember(text) { com.jarvis.client.net.NoticeShape.shape(text, limit = 160) }
    val more = if (shaped.lines.isEmpty()) emptyList() else shaped.lines
    val all = (more + listOfNotNull(details?.takeIf { it.isNotBlank() })).joinToString("\n")
    val ink = if (calm) chrome.textHi else chrome.warnInk
    Plate(
        tone = if (calm) chrome.surface1 else chrome.warnInk.copy(alpha = 0.10f),
        outline = ink.copy(alpha = if (calm) 0.15f else 0.35f),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(
                shaped.headline,
                style = MaterialTheme.typography.bodyMedium,
                color = ink,
                // The headline is already held to 160 characters; three lines beside
                // Dismiss cut short messages off (field test, 2026-12-28).
                maxLines = 8,
                overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis,
                // Spoken when it appears or changes. A refused theme change or
                // a failed send used to appear in silence for a TalkBack user.
                modifier = Modifier.weight(1f).liveStatus(),
            )
            Spacer(Modifier.width(8.dp))
            Quiet("Dismiss", onClick = onDismiss)
        }
        val hasDetails = all.isNotEmpty()
        if ((onAction != null && !actionLabel.isNullOrBlank()) || hasDetails) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                if (onAction != null && !actionLabel.isNullOrBlank()) {
                    Quiet(actionLabel, onClick = onAction)
                    Spacer(Modifier.width(8.dp))
                }
                if (hasDetails) {
                    Quiet(if (open) "Hide details" else "Details", onClick = { open = !open })
                }
            }
        }
        if (hasDetails && open) {
            // Selectable, so it can be copied by hand into a bug report
            // (ease-of-use audit 2026-09-27, #6). No Copy button: the
            // desktop's clipboard can sync off the PC, and one wording and
            // one way for both apps.
            SelectionContainer(
                Modifier.heightIn(max = 200.dp).verticalScroll(rememberScrollState()),
            ) {
                Text(
                    all,
                    style = MaterialTheme.typography.labelSmall,
                    color = chrome.textLo,
                )
            }
        }
    }
}

/**
 * Marks text as a status that TalkBack should read out when it changes,
 * without interrupting what it is already saying ("polite").
 *
 * For news the owner has to hear - a warning, a link going stale, a reason a
 * button just stopped working. Never for something that changes every second,
 * such as a countdown: a polite region that updates each second never stops
 * talking. The face's own description is the only other live region in the
 * app (FaceView).
 */
fun Modifier.liveStatus(): Modifier = semantics { liveRegion = LiveRegionMode.Polite }

/**
 * An on/off switch drawn in this app's own parts, replacing Material's
 * `Switch` - the last recognisably stock control, a pill track with a round
 * thumb sitting beside hand-built plates.
 *
 * State is shown three ways, so it never rests on colour alone: the word ON
 * or OFF inside the track, the thumb's side, and the colour (accent when on).
 * The track's edge is `hairlineFocus` when off, which is the token for "the
 * only thing marking this control's boundary" and clears 3:1 on every theme.
 *
 * TalkBack hears it as a switch with its on/off state (Role.Switch). The ON/
 * OFF word is hidden from TalkBack, because the state is already spoken and
 * would otherwise be read twice. Give it a label where it is used - the text
 * beside it, or a contentDescription on [modifier] - because a switch with no
 * name is only "switch, on".
 *
 * No ripple, and no auto-anything: it changes only when tapped.
 *
 * How it moves is the owner's "Switch animation" setting (SwitchStyle.kt);
 * [big] marks the switches that charge up under "By importance". A row that
 * wants the colour sweep passes its own [move] and draws `chargeSweep`.
 * [onCheckedChange] is null when the row around it takes the tap.
 */
@Composable
fun Toggle(
    checked: Boolean,
    onCheckedChange: ((Boolean) -> Unit)?,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
    big: Boolean = false,
    move: SwitchMove = rememberSwitchMove(checked, big),
) {
    val chrome = LocalChrome.current
    val accent = LocalAccent.current
    val motion = LocalMotion.current
    val interaction = remember { MutableInteractionSource() }
    val trackShape = LocalRadii.current.insetShape
    val thumbShape = RoundedCornerShape(3.dp)
    // Read in the draw phase below, so the slide never recomposes anything.
    val position by animateFloatAsState(
        targetValue = if (checked) 1f else 0f,
        animationSpec = motion.micro(),
        label = "toggle",
    )
    val onColor = if (enabled) accent else chrome.textLo
    val trackEdge = when {
        !enabled -> chrome.hairline
        checked -> accent
        else -> chrome.hairlineFocus
    }
    val trackFill = if (checked && enabled) {
        accent.copy(alpha = 0.15f).compositeOver(chrome.surface2)
    } else {
        chrome.surface2
    }
    // Same guard as the boxed actions: the accent word on its own tinted
    // track can dip under 4.5:1, and then it takes the main text colour.
    val word = when {
        !checked -> chrome.textMid
        !enabled -> chrome.textLo
        contrastRatio(accent, trackFill) >= 4.5f -> accent
        else -> chrome.textHi
    }
    // The 48dp touch target wraps a smaller drawn track, the same way the
    // Quiet action does: the control looks compact and is still easy to hit.
    Box(
        modifier
            .heightIn(min = 48.dp)
            .widthIn(min = 48.dp)
            .then(
                if (onCheckedChange != null) {
                    Modifier.toggleable(
                        value = checked,
                        interactionSource = interaction,
                        // Null, deliberately: no Material ripple (see pressable).
                        indication = null,
                        enabled = enabled,
                        role = Role.Switch,
                        onValueChange = onCheckedChange,
                    )
                } else {
                    Modifier
                },
            )
            .chargeSparks(move, if (enabled) LocalAnimTint.current else onColor),
        contentAlignment = Alignment.Center,
    ) {
        Box(
            Modifier
                .size(width = TOGGLE_WIDTH, height = TOGGLE_HEIGHT)
                .clip(trackShape)
                .background(trackFill)
                .border(1.dp, trackEdge, trackShape),
        ) {
            Text(
                if (checked) "ON" else "OFF",
                // Sized in dp: the track is a fixed size, so at a large font
                // size the word ran under the thumb.
                style = com.jarvis.client.ui.theme.JarvisType.telemetry.copy(
                    fontSize = with(LocalDensity.current) { 11.dp.toSp() },
                    lineHeight = with(LocalDensity.current) { 14.dp.toSp() },
                ),
                color = word,
                modifier = Modifier
                    // On: the word on the left, thumb on the right. Off: the
                    // other way round, so the word is never under the thumb.
                    .align(if (checked) Alignment.CenterStart else Alignment.CenterEnd)
                    .padding(horizontal = 7.dp)
                    .clearAndSetSemantics { },
            )
            Box(
                Modifier
                    .align(Alignment.CenterStart)
                    .padding(horizontal = TOGGLE_INSET)
                    .graphicsLayer {
                        val travel = (TOGGLE_WIDTH - TOGGLE_THUMB - TOGGLE_INSET * 2).toPx()
                        val moving = knobShape(move.effect, move.progress.value, checked)
                        // Until the movement for this value has started, stay
                        // where it was: one frame of the plain slide, then a
                        // jump back, read as sliding twice.
                        val waiting = move.seen != null && move.seen != checked
                        val held = if (checked) 0f else 1f
                        translationX = travel * (if (waiting) held else moving?.first ?: position)
                        scaleX = moving?.second ?: 1f
                        scaleY = moving?.third ?: 1f
                    }
                    .size(TOGGLE_THUMB)
                    .clip(thumbShape)
                    .background(if (checked) onColor else chrome.textLo),
            )
        }
    }
}

private val TOGGLE_WIDTH = 56.dp
private val TOGGLE_HEIGHT = 28.dp
private val TOGGLE_THUMB = 18.dp
private val TOGGLE_INSET = 5.dp

/** A hairline rule. */
@Composable
fun Rule(modifier: Modifier = Modifier) {
    Box(
        modifier
            .fillMaxWidth()
            .height(1.dp)
            .background(LocalChrome.current.hairline),
    )
}

/**
 * Section spacing, so the screens do not each invent their own. Tightens by
 * a third under Density: Compact (see `Spacing.gap`).
 */
@Composable
fun Gap(dp: Int = 12) = Spacer(Modifier.height(LocalSpacing.current.gap(dp)))

/**
 * "Show or hide menus" (docs/JARVIS-API.md section 109): set by the screen around a menu that can
 * be folded, read by the FIRST [Section] inside it. Null everywhere else, so a Section that is
 * not the head of a foldable menu draws exactly as it always did.
 */
class MenuFold(val folded: Boolean, val onToggle: () -> Unit)

val LocalMenuFold = compositionLocalOf<MenuFold?> { null }

/** A titled group of fields. */
@Composable
fun Section(
    title: String,
    modifier: Modifier = Modifier,
    trailing: (@Composable RowScope.() -> Unit)? = null,
    content: @Composable ColumnScope.() -> Unit,
) {
    // Only the head Section of a foldable menu takes this; anything inside it draws as normal.
    val fold = LocalMenuFold.current
    // Sci-fi: the one group the owner just opened, folded or added to.
    var height by remember { mutableIntStateOf(0) }
    var settled by remember { mutableStateOf(false) }
    Column(
        modifier
            .fillMaxWidth()
            .onSizeChanged {
                if (height != 0) settled = true
                height = it.height
            }
            .scifiTrace(if (settled) height else 0, onlyActed = true),
    ) {
        Row(
            Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.SpaceBetween,
        ) {
            // A heading for TalkBack's "jump by heading" gesture. Mind, Checks
            // and Help are long lists, and with no headings anywhere in the app
            // the only way through them was one swipe per row. Here rather than
            // in Kicker, because a Kicker is also a field label and a "Jarvis"
            // tag on a reply, and those are not headings.
            // weight, not its natural width: a long title used to take the whole
            // row and squeeze the buttons into a column of letters (2026-12-05).
            Kicker(title, Modifier.weight(1f, fill = false).semantics { heading() })
            if (trailing != null || fold != null) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    if (trailing != null && (fold == null || !fold.folded)) trailing()
                    if (fold != null) {
                        Quiet(
                            if (fold.folded) MenuWords.EXPAND else MenuWords.COLLAPSE,
                            modifier = Modifier.semantics {
                                stateDescription =
                                    if (fold.folded) MenuWords.STATE_COLLAPSED else MenuWords.STATE_EXPANDED
                            },
                            onClick = fold.onToggle,
                        )
                    }
                }
            }
        }
        if (fold != null && fold.folded) {
            Text(
                MenuWords.FOLDED_LINE,
                style = MaterialTheme.typography.labelSmall,
                color = LocalChrome.current.textLo,
            )
        } else {
            Gap(8)
            CompositionLocalProvider(LocalMenuFold provides null) { content() }
        }
    }
}
