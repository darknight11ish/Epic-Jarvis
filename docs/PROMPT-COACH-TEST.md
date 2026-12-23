# Does the prompt coach actually help? A test you can run

**Written 2026-12-23. Not yet run.** It answers one question: when the coach
rewrites what you asked, is the answer you get better?

## What you do

1. Start Atlas and send it one message, so its model is loaded.
2. Open PowerShell in the folder that holds this project.
3. Paste this one line and press Enter. The first time, it only makes a file
   called `prompt-coach-questions.txt` in that folder:

   ```powershell
   py -3 tools\prompt_coach_blind_test.py
   ```

4. Open `prompt-coach-questions.txt`, write 20 real questions of your own, one
   per line, and save it.
5. Paste the same line again. For each question you see two answers, called A
   and B. One came from your words and one from the coach's rewrite, in a random
   order. Type `a`, `b`, or `s` (same) and press Enter.
6. At the end it says which was which, and saves everything to
   `prompt-coach-results.txt` in the same folder.

Allow about half an hour. Most of that is reading.

## How to read the result

- **The rewrite wins clearly** (say 12 or more of the questions it rewrote,
  against 5 or fewer for your own words): the coach is worth its wait.
- **Close to even**: it is not helping much. Turn it off, or keep it only for
  the gaps it points out.
- **Your own words win**: the rewrite is making things worse.

The results also show how long you waited for the coach on average. Ask
yourself whether the gain was worth that wait.

Twenty questions is a small sample, so treat a close result as "don't know".

## What this does not test

- The answers come straight from the model, without Atlas's memory, tools or
  personality. It tests the wording only.
- The questions have no earlier conversation, so follow-up questions like "and
  the second one?" do not belong in the file.
- It uses the coach's normal settings.

Your questions and results stay on your PC. Both files are listed in
`.gitignore`, so they are not uploaded with the project.
