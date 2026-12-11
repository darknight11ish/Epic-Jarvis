# Google Tasks setup (one time, about 10 minutes)

Atlas can read your Google Tasks. Google makes you create a small "sign-in
client" for that, once. Nothing here is a payment and nothing goes public.

**If you already set up Google Calendar** (`docs/GOOGLE-CALENDAR-SETUP.md`), skip
to step 3 - Atlas reuses that same client.

## 1. Make the Google Cloud project
1. Open https://console.cloud.google.com and sign in with the Google account that owns the tasks.
2. Top bar, click the project name, then **New project**. Name it `Atlas`. Click **Create**, then select it.

## 2. Make the sign-in client
1. Left menu: **APIs & Services**, then **OAuth consent screen** (may be called **Google Auth Platform**). Click **Get started**.
2. App name `Atlas`, your own email twice. Audience: **External**. Finish.
3. Open **Audience**, then **Test users**, **Add users**, and add your own Google address. Leave the app in **Testing**.
4. Left menu: **Clients** (or **Credentials**), **Create client**. Type **Desktop app**. Name `Atlas`. Click **Create**.
5. Copy the **Client ID** and **Client secret** that appear.

## 3. Switch the Tasks API on
1. Left menu: **APIs & Services**, then **Library**.
2. Search `Google Tasks API`, open it, click **Enable**. (Use the same project as step 1.)

## 4. Tell Atlas
In the backend folder, one line at a time:

```
py -3 jarvis_google_tasks.py client <paste the Client ID>
```
It then asks for the secret. Paste it; nothing is shown. (Skip this line if Calendar's client is already saved.)

```
py -3 jarvis_google_tasks.py connect
py -3 jarvis_google_tasks.py enable
py -3 jarvis_google_tasks.py list
```
`connect` opens your browser. Click your account, then **Continue** past "Google hasn't verified this app" (it is yours), then **Allow**. The last line should print your open tasks.

## Good to know
- While the project is in **Testing**, Google ends the permission after about **7 days**. Atlas will say so and you run `connect` again.
- Atlas asks Google for permission to view, add and tick off tasks (never to edit or delete them). **If you already ran `connect` before 2026-12-10** your sign-in can only view: run `py -3 jarvis_google_tasks.py connect` once more, and Atlas will say so if you ask it to add a task before then.
- Adding or ticking off a task always raises one approval card showing the exact task. Say "add buy milk to my google tasks" or "tick off buy milk in my google tasks".
- Your token is kept in Windows Credential Manager, never in a file and never on the phone. `py -3 jarvis_google_tasks.py disconnect` removes it and asks Google to forget it.
