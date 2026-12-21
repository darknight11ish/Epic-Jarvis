# Long Term Memory — wt

<!-- Managed by the DeepSeek "Long Term Session Memory" plugin. -->
<!-- One entry per line: - [id] YYYY-MM-DD | [tags] | text -->
<!-- New entries are saved automatically; changing or deleting one always asks the owner first. -->
<!-- Entries: 2 / 150. Keep memory small: update or delete stale facts instead of piling up. -->

- [m-0001] 2026-11-28 | [gotcha, windows, generators, jarvis-backend, fixtures] | On this PC JARVIS_BACKEND is set at user level, so fixture generators that import the backend (tools/gen_card_words_cases.py, gen_asks_first_cases.py) read the LIVE folder and write stale fixtures. Always `$env:JARVIS_BACKEND=$null` before running them, then `--check`.
- [m-0002] 2026-11-28 | [decision, price-radar, gate, switch] | Price radar switch (owner 2026-11-27): action `price_radar_enable`, tier ask; ON raises ONE card and writes nothing until approved; OFF instant and withdraws it. Gate row ("yes","local") sits in jarvis-backend/jarvis_gate.py end blocks plus the repair tool.
