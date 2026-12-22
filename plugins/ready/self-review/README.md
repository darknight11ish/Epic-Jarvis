# self-review

Atlas looks over itself and lists suggestions. It never applies one.

- Ask: "run a self-review", then "what did the self-review find".
- Mark one: "I want suggestion 2" or "dismiss suggestion 2".
- Module the loader calls: `jarvis_review_runner.install()` (takes the core's Handler).
