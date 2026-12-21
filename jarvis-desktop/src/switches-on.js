/**
 * Loaded by the pages that have switches or the bar's big buttons (settings,
 * brain, index) as a module file, so no page gains an inline <script>
 * (tests/csp-inline.mjs). switch-style.js says what it does.
 */
import { wireSwitches } from "./switch-style.js";

wireSwitches();
