# Apple Watch readings on the Android phone

Your Apple Watch sends to your iPhone. An iPhone app called "Health Auto Export"
posts the readings over your own network to Atlas on this phone. Atlas writes
them into Health Connect (Android's own health data store).

**Where:** Atlas on the phone, Settings, Devices, Apple Watch. **Off until you
turn it on.** While it is off no port is open, nothing runs and no health
permission is asked for.

## What it does and does not do

- Saves heart rate, resting heart rate, steps, distance, active energy, flights
  climbed, blood oxygen, breathing rate and sleep (one total per night).
- Does not save Apple's heart rate variability: Apple measures it differently
  from the only kind Health Connect has.
- A resend replaces the same reading; it does not add a second one. This relies
  on the iPhone app keeping the same grouping (by minute). Changing the grouping
  later can count readings twice; "Remove all" and send again.
- A reading is labelled as from the watch or the iPhone only when the upload
  says so. Otherwise Atlas says nothing about the device.
- Nothing goes to the PC, to any AI model or to the internet.
- Importing Apple's "Export All Health Data" zip is **not built**. Its times do
  not line up with the minute-by-minute uploads, so importing both would count
  steps twice.

## Safety

- A password is required (Atlas makes it; stored encrypted by the Android
  Keystore; never logged).
- Five wrong tries from one address lock it out for ten minutes.
- Only this phone, private home-network addresses and Meshnet/Tailscale
  (100.64.0.0/10) are answered. No web page can use it (no CORS headers).
- The upload is plain HTTP. On your home Wi-Fi it is readable by others on that
  Wi-Fi; through Meshnet or Tailscale it is encrypted. Never a public tunnel.
- Some mobile carriers also use 100.64.x.x, which is why the password is never
  optional.
- The screen's own 14-day list is kept in the app's private files.

## Not tried yet

Written without an Android SDK: the pure logic has unit tests, the screen,
service and Health Connect code have not been compiled or run, and no iPhone
has sent a real upload to it. Health Auto Export's field names come from its
published format as remembered, not checked against its current help pages.

## How to remove it completely

Every touch point is marked `APPLE-WATCH-BRIDGE`. First, on the phone, tap
"Remove all watch data Atlas saved". Then:

1. Delete the folders `jarvis-client/app/src/main/java/com/jarvis/client/watch/`
   and `jarvis-client/app/src/test/java/com/jarvis/client/watch/`.
2. `AndroidManifest.xml`: delete the two marked blocks (permissions, components).
3. `jarvis-client/app/build.gradle.kts`: delete the marked `connect-client` line.
4. `ui/screens/SettingsScreen.kt`: delete the marked `AppleWatchEntry()` line.
5. `ui/SettingsSearch.kt`: remove the marked "Apple Watch" search words.
6. `service/NotificationIds.kt`: delete `APPLE_WATCH` (two marked lines).
7. `ManifestGuardTest.kt`: delete the two marked parts.
8. `backend/jarvis_tool_updates.py` and `jarvis-backend/jarvis_tool_updates.py`:
   delete the marked `connect-client` line.
9. `assets/licenses/NOTICES.txt`: delete the `connect-client` paragraph.
10. `docs/ARCHITECTURE.md` section 8: delete the marked paragraph. Delete this
    page and lower the document count in `docs/README.md` by one.

`grep -rn APPLE-WATCH-BRIDGE` should then print nothing outside the dated
records (`changelog.d`, `decisions.d` or what they were rolled into).

- `jarvis-client/app/src/test/java/com/jarvis/client/PipTest.kt`: put the service count back from 9 to 8.
