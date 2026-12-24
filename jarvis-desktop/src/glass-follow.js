/**
 * Loaded by the two pages that wear the glass look (the bar and the widget
 * window) as an ordinary module file rather than an inline script, so no page
 * gains an inline <script> block (tests/csp-inline.mjs). The look itself is
 * painted before first paint by each page's theme bootstrap; this keeps an
 * open window in step when another window changes it (glass-look.js).
 */
import { followGlass } from "./glass-look.js";

followGlass();
