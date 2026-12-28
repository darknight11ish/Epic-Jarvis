- **2026-12-27 — Deeper Android integration, all four:** asked how else Atlas
  could plug into Android, the owner picked all four ideas: a pop-up over any
  app, phone triggers, lock screen counts and Atlas in the car. Each is off
  until turned on. Choices made while building them: the panel never shows
  over the lock screen and never answers an approval card; a triggered brief
  reads details only while the phone is unlocked with App lock satisfied; the
  night trigger reads what was missed, not tomorrow, and stays quiet under Do
  Not Disturb; the counts widget is the only Atlas widget allowed on the lock
  screen; in Android Auto the brief is read even with the phone locked, so
  passengers hear it, unless memory lists are hidden. The car needs one
  exported service, so `ManifestGuardTest` now makes that single exception and
  requires it to stay disabled until the switch is on. The car and headphones
  are told apart by name from Android's own audio list, so no Bluetooth
  permission is asked. Rules: none.
