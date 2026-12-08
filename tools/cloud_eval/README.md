# Cloud eval and leak check

Step 1 of the cloud routing plan (`research/cloud-routing-design-2026-12-08.md`).

- **Check it works, no key needed:** `python tools/cloud_eval/cloud_eval.py --selftest`.
  It plants fake secrets, "sends" four questions to a local fake server, and fails if any fake secret leaves.
- **Score a real model:** put the key in an environment variable, then run it with `--base-url`, `--model`, `--key-env` (the variable's NAME, never the key) and the prices. Same command for a direct provider and for OpenRouter, so they can be compared on cost and speed.
- **Add your own failures** to `cases.json` (a question plus a regex the right answer matches). No private text in that file.

Not measured yet: no real cloud model has been scored, and OpenRouter's extra delay and fee are unmeasured.
