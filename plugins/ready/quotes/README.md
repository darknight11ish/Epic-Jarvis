# quotes

Quote notifications: **your own list of quotes**, sent to your phone as a
notification at the times you choose. Off until you turn it on.

**Drop-in, and this one replaces NO patch.** Nothing about `jarvis_hud.py`
changes to add this. Copy this folder into the backend's `jarvis_plugins\`
folder (or run `scripts\add-plugin.ps1 -Name quotes`) and restart Atlas.

- Module the loader calls: `jarvis_quotes.install()` (takes the core's Handler)
- The patch this replaces: none
- Routes: `GET /api/quotes` (status), `GET /api/quotes/list`,
  `GET /api/quotes/favorites`, `POST /api/quotes/import`, `POST /api/quotes/plan`,
  `POST /api/quotes/next`, `POST /api/quotes/favorite`, `POST /api/quotes/remove`,
  `POST /api/quotes/clear`

## The shape, exactly

- **Your list** lives in `my_quotes.json` in the same folder as memory.db. One
  quote per line when pasted ("words - Author"; the author is optional), or a
  CSV file with a `quote` (or `text`) column and an optional `author` column.
  Exact repeats are skipped. While your list is empty, the built-in
  public-domain list is used instead.
- **No repeats until the list has cycled.** A shuffled bag: each quote sent is
  taken out, and the bag is refilled in a new order only when it is empty.
- **How often is yours to choose, and there is no default.** Set times each day,
  a number of random times in a window each day, or a number a week, on the
  days you pick. Turning quotes on before choosing is refused with the
  question. The PC's quiet hours are respected.
- **Another and Favorite** are buttons on the phone's notification, and
  sentences in chat ("another quote", "favorite that quote").

## What it deliberately does not do

- No AI model writes or picks a quote: the words are yours, or the public-domain
  list's, word for word.
- Nothing is sent anywhere but your own phone, over the same private link
  everything else uses.
- No approval card: a quote changes nothing on your PC and lets Atlas do
  nothing new.
