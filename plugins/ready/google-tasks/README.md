# google-tasks

Reads your open Google Tasks, and nothing more (stage 1).

- It has **its own Google sign-in**, because Calendar's sign-in was never given
  permission to see tasks. It asks Google only to **view** tasks.
- It is **off until you switch it on**. Signing in does not switch it on.
- It reuses Calendar's Google "client" (the ID and secret from your Google Cloud
  project) if you already made one. You then only switch the Google Tasks API on
  in that same project.
- Adding and ticking off tasks is stage 2, with one approval card each.

In the backend folder:

```
py -3 jarvis_google_tasks.py connect
py -3 jarvis_google_tasks.py enable
py -3 jarvis_google_tasks.py list
```

`docs/GOOGLE-TASKS-SETUP.md` is the one-time Google Cloud setup, click by click.
Drop-in, replaces no patch: copy this folder into the backend's `jarvis_plugins\`
folder and restart Atlas.
