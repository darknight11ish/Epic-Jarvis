# Field test: Atlas in an iPad browser

Written 2026-12-28 from the code on `main` of darknight11ish/Epic-Jarvis
(commit 4ade69f41). **Nothing here has been run on a real iPad yet**, so this is
its first real test.

## For the Claude helping with this

You are coaching the owner through the test. They do the physical steps.

- The owner is a beginner developer. Use plain words. Give **one step at a
  time** and wait for what they see.
- When they have a decision, offer two or three clickable choices.
- **Never ask for a key, pairing token, the 8-character code, or a photo of a
  QR code.** If one gets pasted anyway, say so and have them remove that device
  (test H1) and make a new sign-in.
- Ask for screenshots with keys, codes, emails and personal facts covered.
- Never approve an Atlas card for them, and never tell them to approve one they
  don't understand.
- If you can run commands on the PC, you may run the read-only checks yourself.
  Ask before anything that changes the PC.
- Don't change Atlas's code during the test. Record problems; fix them after,
  if the owner asks.
- Score each test **PASS, FAIL, PARTIAL, BLOCKED** (couldn't reach it) or
  **NOT-TESTABLE**. Only something actually seen on the real devices is a PASS.
- Background: `docs/INSTALL.md` section 3.5, `docs/DESIGN-BROWSER-SIGN-IN.md`,
  `backend/jarvis_browser.py`.

**Stop and tell the owner at once if:** anything of theirs shows on a device
that isn't signed in; a removed device still works; the iPad can approve a risky
action; or Atlas is reachable with Meshnet off.

## Words used

- **Meshnet:** NordVPN's private network between your own devices.
- **Backend folder:** where Atlas's server lives on the PC, normally
  `Documents\Claude\Open jarvis files\Desktop program`.
- **Card:** Atlas's approval box, which you say yes or no to.

## Part 0: What you need

- The Windows PC, awake, with Atlas and **Windows Hello** (a PIN is enough).
- The iPad with Safari and NordVPN Meshnet on. Note its iPadOS version.
- The PC's Meshnet name (ends `.nord`) and address (starts `100.`), from the
  NordVPN app.
- About an hour. Parts A to C are the core; D onwards can be a second sitting.

## Part A: Get the PC ready

**A1. Update both halves** (server and desktop app). One line in PowerShell. It
stops Atlas, updates, restarts it, and writes a log to `_jarvis-logs` in the
backend folder. If it says Atlas is still open, close it.

```powershell
cd "$env:USERPROFILE\Epic-Jarvis"; git pull; powershell -ExecutionPolicy Bypass -File .\scripts\update-jarvis.ps1
```

Pass: it finishes without an error, and **Settings, Devices** has a **Sign in a
browser** button. No button means the desktop app didn't update; try
**Settings, Updates, Check now**, and note it.

**A2. Let other devices reach Atlas.** In the desktop app, **Settings,
Connection**, "Let my phone reach this": type the PC's `100.x` address and save.
Restart Atlas. Set "When nobody is using this PC" to **keep it awake**.

**A3. Check it is listening.** This changes nothing.

```powershell
Get-NetTCPConnection -State Listen -LocalPort 4719 | Format-Table LocalAddress, LocalPort
```

Pass: you see `127.0.0.1` and your `100.x` address. Fail: you see `0.0.0.0`
(stop and report it).

**A4. Firewall**, only if the iPad can't connect. In PowerShell opened as
administrator:

```powershell
New-NetFirewallRule -DisplayName "Atlas 4719 (private mesh only)" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 4719 -RemoteAddress 100.64.0.0/10 -Profile Any
```

## Part B: Sign in by scanning

| # | Do this | Expected |
|---|---|---|
| B1 | On the iPad, open `http://<PC name>.nord:4719/` in Safari | A "Sign in to Atlas" page. Nothing of yours on it. |
| B2 | On the PC: Settings, Devices. Type the PC's `.nord` name in the address box if asked. Press **Sign in a browser** | A QR code and an 8-character code, with a countdown (10 minutes) |
| B3 | Point the iPad camera at the QR code and tap the link | The iPad shows four words; a card appears on the PC |
| B4 | Compare the words on both screens | They match exactly. **If not, deny.** |
| B5 | Approve on the PC with Windows Hello | The iPad opens Atlas, properly styled |
| B6 | Look at Settings, Devices | A new device, "iPad", that you can remove |

## Part C: Everyday use

| # | Do this on the iPad | Expected |
|---|---|---|
| C1 | Look at the status | It shows it is linked |
| C2 | Type "what are your rules?" and send | A reply |
| C3 | Ask something harmless that takes a while | The answer arrives without reloading |
| C4 | Ask for a timer or reminder a few minutes out | It is set, and also shows on the PC |
| C5 | Turn the iPad sideways and back; open the keyboard | Nothing cut off or unreachable |
| C6 | Tap round every panel and button you can find | Note each one that does nothing, errors or looks broken. Some desktop-only things are not expected to work. |
| C7 | Close Safari, reopen the address | Still signed in |
| C8 | Lock the iPad for 5 minutes, unlock | Reconnects by itself, or after one reload |
| C9 | Restart Atlas on the PC, then use the iPad | Reconnects and stays signed in |

**Home Screen icon**

| # | Do this | Expected |
|---|---|---|
| C10 | In Safari open `http://<PC name>.nord:4719/sign-in`, Share, **Add to Home Screen** | An icon with Atlas's picture and name |
| C11 | Press **Sign in a browser** on the PC again. Open the icon and type the 8-character code | Four words, a card; approve; signed in. The icon keeps its own sign-in. |
| C12 | Close the icon fully and reopen it | Still signed in |

## Part D: Sign in with a key (optional backup way)

The key is long, shows for about a minute and has no Copy button, so this is
awkward. Do it once, or mark it BLOCKED.

| # | Do this | Expected |
|---|---|---|
| D1 | PC: Settings, Devices, **Add a laptop or browser**, kind **Tablet**, **Make a key** | Windows Hello, then the key shows briefly |
| D2 | In a Safari **Private** tab open the main address and type the key | Signs in |
| D3 | Try again with one character wrong | It says the PC did not accept that key |

Remove this extra device afterwards. Never send the key to yourself.

## Part E: Safety checks (do not skip)

| # | Do this | Expected |
|---|---|---|
| E1 | Turn **Meshnet off** on the iPad, reload | It cannot reach Atlas at all |
| E2 | Still off, on home Wi-Fi, open `http://<PC's 192.168 address>:4719/` | Cannot connect. Turn Meshnet back on afterwards. |
| E3 | Start **Sign in a browser**, then **deny** the card | iPad: "You said no on your PC. Nothing was signed in." |
| E4 | Start again, open `.../sign-in` in a Private tab and type a wrong code three times | Refused each time, then the code stops working |
| E5 | Press Sign in a browser, press **Cancel** on the PC, then use that code | It no longer works |
| E6 | Ask the iPad for something that needs a **risky** approval, one you can safely deny. Try **Approve** on the iPad | Refused. Then deny it on the PC. If it approves, **stop**. |
| E7 | Ask for something needing an ordinary approval and press **Deny** on the iPad | The card closes and nothing happens |
| E8 | Turn the PC's Atlas off and use the iPad | It says it cannot reach the PC, and nothing can be approved |

A signed-in iPad can read your chats and memory, so treat it like your phone.

## Part F: Microphone (needs https)

First check your voice print is saved on the PC (Settings, Voice).

**F1.** On the iPad tap the mic on the plain `http` page. Expected: it says it
needs https. Nothing records.

**F2.** Make the certificate, with your own name and address:

```powershell
cd "$env:USERPROFILE\Documents\Claude\Open jarvis files\Desktop program"; py -3 jarvis_browser.py --make-certificate yourpc.nord 100.x.y.z
```

**F3.** Restart Atlas, then check for port 4720:

```powershell
Get-NetTCPConnection -State Listen -LocalPort 4720 | Format-Table LocalAddress, LocalPort
```

If the iPad can't reach it, run the firewall line from A4 with `4720` in place
of `4719` (in both the name and the port).

**F4.** On the iPad open `http://yourpc.nord:4719/atlas-certificate.crt` and
allow the download. Settings, General, **VPN & Device Management**, install it.
Then Settings, General, About, **Certificate Trust Settings**, turn it on.

| # | Do this | Expected |
|---|---|---|
| F5 | Open `https://yourpc.nord:4720/` | No certificate warning. It may ask you to sign in again. |
| F6 | Tap the mic, allow it, say a short sentence, tap again | Your words appear in the box. Nothing is sent yet. |
| F7 | Press send | A reply |
| F8 | Speak 5 more sentences, some longer, some with names or numbers | Note how many words were wrong |
| F9 | Have someone else speak, if anyone is there | "Your PC did not recognise that as your voice. Nothing was written." |
| F10 | Try the mic from the Home Screen icon on the https address | Note whether it works |

## Part G: Away from home

Do C2, C3 and F6 with the iPad on mobile data or another Wi-Fi, Meshnet on.
Note how long replies take compared with home.

## Part H: Clean up and switch-off checks

| # | Do this | Expected |
|---|---|---|
| H1 | On the PC **Remove** the iPad device, then use the iPad | It stops working at once; a reload shows the sign-in page |
| H2 | Settings, Devices, **Ways a new key may be made**: switch "Sign in a browser" off | The button stops working until you switch it on again |
| H3 | If you don't want https any more: run the line below, restart Atlas, and delete the profile on the iPad | Port 4720 no longer listens |

```powershell
cd "$env:USERPROFILE\Documents\Claude\Open jarvis files\Desktop program"; py -3 jarvis_browser.py --remove-certificate
```

Then sign the iPad in again if you want to keep using it.

## Not testable in one sitting

The 30-day sign-in expiry and the 800-day certificate.

## When something fails

| What you see | Try |
|---|---|
| Page never loads | Meshnet on at both ends? PC awake? A2, A3, A4 |
| Works by `100.x`, not by name | Check the name in the NordVPN app; note it as a bug |
| Plain text "401" instead of a sign-in page | The server didn't update; redo A1 |
| Page loads with no styling | Screenshot and report |
| Never shows linked | Reload once; restart Atlas; report |
| Certificate command errors | Copy the whole message (it has no secrets) |
| Certificate warning on the iPad | The trust switch in F4 is off, or the name differs from F2 |

## Report to produce at the end

1. Date, iPadOS version, commit tested (`git -C "$env:USERPROFILE\Epic-Jarvis" log --oneline -1`).
2. A table: test number, result, what was actually seen.
3. Problems in order of seriousness: safety first, then blocks-use, then
   annoying. For each, the steps to repeat it.
4. What was not tested, and why.
5. Offer the owner the report as a file to bring to whoever fixes it.
