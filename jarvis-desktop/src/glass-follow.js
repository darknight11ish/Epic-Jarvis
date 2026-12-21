/**
 * Loaded by the four pages that wear the glass look (settings, brain, index,
 * widget) as an ordinary module file rather than an inline script, so no page
 * gains an inline <script> block (tests/csp-inline.mjs). The look itself is
 * painted before first paint by each page's theme bootstrap; this keeps an
 * open window in step when another window changes it (glass-look.js).
 */
import { followGlass } from "./glass-look.js";

followGlass();
