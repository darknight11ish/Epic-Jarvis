# google-tasks

Reads your open Google Tasks, and adds or ticks off one at a time behind an approval card.

- It has **its own Google sign-in**, because Calendar's sign-in was never given
  permission to see tasks.
- It is **off until you switch it on**. Signing in does not switch it on.
- It reuses Calendar's Google "client" (the ID and secret from your Google Cloud
  project) if you already made one. You then only switch the Google Tasks API on
  in that same project.
- Adding and ticking off tasks raise one approval card each; nothing is sent to
  Google before you say yes.

In the backend folder:

```
py -3 jarvis_google_tasks.py connect
py -3 jarvis_google_tasks.py enable
py -3 jarvis_google_tasks.py list
```

`docs/GOOGLE-TASKS-SETUP.md` is the one-time Google Cloud setup, click by click.
Drop-in, replaces no patch: copy this folder into the backend's `jarvis_plugins\`
folder and restart Atlas.
