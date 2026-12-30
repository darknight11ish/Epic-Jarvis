# What has been tested on a real device

`field-status.json` feeds the "What's built and tested" page in both apps.

- A row is added only after the thing was tried on the owner's real PC or phone.
  Code tests, emulators, screenshots and plans do not count.
- `result` is `passed`, `partly`, `failed` or `blocked`. Only `passed` is a pass.
- Each row carries the date of the run, where it is written up (`source`) and one
  plain sentence (`note`).
- Something with no row shows as "Not tested".
- `live` says whether a feature works in Atlas Live as it does in typed chat.
  It comes from reading the code, not from trying it by voice. A new feature that
  is in none of the four lists shows as "Not checked".

This folder is public. Put no private details in a note.
