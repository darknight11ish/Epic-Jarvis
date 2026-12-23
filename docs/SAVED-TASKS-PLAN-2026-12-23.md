# Saved tasks you call by name: a plan (2026-12-23)

**Status (2026-12-23): the chat part is built** (`backend/jarvis_saved_tasks.py`): make, change, run, report, show and delete by talking; one approval card per task; only the listed websites are read. **Not built:** the Settings list in both apps, tap-able options under the answer, and running on a schedule. Instead of asking three questions, Atlas saves the name and asks for the websites and what to look for in one sentence. Website addresses are needed; a company name alone is refused. Not tried on a PC with a real model or search provider.

**The ask.** "I want a specific keyword or task keyword that I can specify and set the parameters of and it's retained or able to
be referenced in any conversation in atlas like 'run a competitiveness audit' and it will know to run a comparison task of
searching the particular websites of certain companies or projects, look for new features, glean what we can emulate or copy, and
come back to me with a straightforward response and options."

## What exists today

- **Routines** ("when I say movie night, ...") save a name, but each step must be an instant command. A research step that needs the
  AI model does not fit.
- **"Deep research: ..."** searches, reads pages and writes a report with quoted sources, behind two cards. It is off until
  switched on in the settings file.
- The name itself collides: "run a competitiveness audit" is read today as "open a program called competitiveness audit", and
  cannot be saved as a routine name.

## How a saved task would work

1. **Make it by talking:** "Make a task called competitiveness audit." Atlas asks at most three questions: which companies,
   projects or websites; what to look for; what to do with the results.
2. **Say it anywhere:** "run a competitiveness audit", in any chat or Atlas Live.
3. **It runs:** reads the named websites and searches, then compares with Atlas's own feature list.
4. **You get:** a short answer (what is new, what Atlas lacks, what is worth copying) with up to four options to tap, such as "plan
   it", "skip it" or "ask again next month". Sources are listed underneath.
5. **Next time** it says only what changed since the last run.
6. **Change it by talking:** "add Siri to my competitiveness audit", "show my tasks", "delete that task". Each task is also listed
   and editable in Settings on both apps.

A saved task is the owner's own words only. A web page can never create one, change one or add steps to one. "Copy" means the idea;
code is reused only where its licence allows it, and the report says which.

**Honest limit:** the model on the PC is small. Expect a useful first pass, not an analyst's report.

## Cards: decided (2026-12-23)

The owner chose **approve once per task**. One card, when the task is created or changed, lists its websites and its exact searches.
Saying the name then runs it with no further card. Limits:

- It covers only what the card listed. Pages are read only on the listed websites; anything found elsewhere is named in the answer,
  and reading it asks first.
- The searches are the ones written on the card. New search words mean a new card.
- Nothing from memory, email, files or the chat is sent.
- Deleting the task ends the approval.

## Not decided

- Whether it may also run on a schedule.
