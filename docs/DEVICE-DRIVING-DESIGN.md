# Atlas driving Windows and Android: design

Status (2026-12-27): **design only, nothing here is built.** It joins parts
that already exist. The owner has made the two picks in section 2.

## 1. What already exists

| Part | What it does | State |
|---|---|---|
| `jarvis_ui_control.py` (tool `control_computer`) | Clicks and types in Windows programs by the names of their buttons and boxes | One card per plan |
| `jarvis_android_control.py` (tool `control_phone`) | Drives the paired phone over `adb` (Android's cable or network debugging tool) | One card per plan, listed apps only |
| `jarvis_app_control.py` + the phone's accessibility service | Drives apps from the phone itself | Off by default, one card per step, not tried on a real phone |
| `jarvis_plan.py` | One card for several steps; risky steps still ask | Off until a model test passes |
| `jarvis_schedule.py` | Runs things at set times | Built |
| `jarvis_stop_all.py` | Stop everything | PR 2605 adds phone app control to it |

No program needs its own code for simple clicking and typing: controls are
found by name. So nothing new has to be installed for a first version.

The missing piece is **one job that runs across several apps and both
devices**.

## 2. The owner's picks (2026-12-27)

1. **One card per job.** It lists the steps and the apps. Anything risky,
   new or filled in from an earlier step still asks on its own card.
2. **Where it runs depends** on the task, the owner's saved preference and
   what the owner says when asking.

## 3. Choosing background or on screen

First match wins:

1. What the owner said in this request ("do it in the background").
2. The saved preference for that app or kind of task.
3. Atlas's recommendation: background if the steps work without taking over
   the screen; on screen if the app needs to be in front, or the owner should
   watch (a form, a purchase page).

The card says which one it will use and why, in one line. Atlas never takes
over the screen without that line having been approved. Phone steps usually
need the screen; the card says so.

## 4. The job

- Built from `jarvis_plan.py`: every step shown before approval.
- A job approved once ends when it finishes, on Stop everything, or when
  Jarvis restarts. It lists every step it took.
- It does not act while the event stream is stale.
- A screen that no longer matches the card stops the job.
- The limits of each driver stay as they are: no password or money apps on
  the phone, only listed apps, no sending or deleting through
  `jarvis_app_control.py`.

## 5. Still to be decided

- **Levels of control per area** (proposed: Off, Look only, Ask per job).
- **Scheduled jobs.** The one standing approval today covers only scheduled
  modes. So a scheduled app job would show its card when it is due, unless the
  owner decides otherwise.

## 6. Build order

1. A job runner that chains Windows steps under one card, with Stop and a log.
2. Phone steps in the same job.
3. The background or on-screen choice and its saved preference.
4. Scheduling.

The plan card stays off until its model test passes on the current model, so
step 1 cannot be switched on before then.
