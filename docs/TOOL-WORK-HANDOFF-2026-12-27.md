# Tool review: what is done and what is left (2026-12-27)

Written for whoever picks this up next. Work is on branch
`claude/project-thread-k84h8z`, pull request 2606.

## Done (in pull request 2606)

- Small tool-call slips are fixed instead of refused (capitals, JSON sent as
  text, blank optional values, a near-miss tool name).
- Tool history (used, failed, switched on or off, last 90 days) on the Logs
  page of both apps.
- Steadier tool picking: temperature at most 0.2 while the model picks a tool.
  Switch `[tools] steady_picking`.
- One line when a switched-off tool might have helped, at most once a day per
  tool. Switch `[tools] say_missed_tool`.

None of it has been tried on the owner's PC or phone.

## Field tests owed

1. Ask for a reminder, a to-do and a web search on the real model; the right
   tool should be picked.
2. With the smart-home tool off, say "turn off the bedroom lights": one line
   about the switched-off tool, and nothing turned on.
3. Settings, Limits: both new switches show and work on the PC and the phone.
4. Logs page on both apps: the tool history shows real use and switch changes.

## Not started (the owner picked these, then paused for low usage)

**Scheduled research with read-only tools.** The owner's words: perform several
kinds of research with different tools, on a schedule, and come back with a
report or options. Suggested shape (not a decision, not built):

- A job on `jarvis_schedule`, like `jarvis_ai_jobs.py` (whose model gets no
  tools today).
- Local model only, with a fixed list of read-only tools (calendar, notes,
  memory, to-dos, calculator, web search and page reading).
- Internet steps ask every time (the owner's rule from 2026-12-22). Anything
  that changes something is refused.
- Set up by chat ("research X every Monday"), listed under Coming up, report
  delivered like an AI job's answer, naming any switched-off tool that might
  have helped.
- `jarvis_deep_research.py` is web-only and cannot be scheduled.

**A model planner (design only, report with options; do not build).** Group
queued tasks by the local model they need, to reload less; suggest smartly; ask
before anything goes to a cloud model; include a "move this chat to a cloud
model" command. Research what already exists first. Look at
`jarvis_presets.py`, `jarvis_preset_advisor.py`, `jarvis_model_lanes.py`,
`jarvis_jobs.py`, `jarvis_schedule.py` and the `cloud_escalation` tool.

## Findings worth keeping

- Only 16 of 114 tools have ever been picked correctly by a real model
  (`docs/tool-eval-results-2026-12-08.json`, an older model). `send_email` and
  `control_computer` never were.
- 75 tools are off by default. Email, lights and GitHub need setup first.
  `browser_control` needs the second graphics card.
