# 2026-11-30

- **2026-11-30 — A TZID the PC cannot resolve is read from the calendar's own VTIMEZONE, never guessed:** the owner's audit measured that a Windows install without `tzdata` read "09:00 in America/New_York" as this PC's local time, an hour or more wrong with no warning. The honest fallback is the rules the feed itself carries (STANDARD/DAYLIGHT offset pairs) resolved to UTC; a feed with no usable VTIMEZONE keeps the old "this PC's time" behaviour, and the refusal words are unchanged — the change makes the exact moment right, it does not invent a zone.
