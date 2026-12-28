# The Story desk

2026-12-25. How Atlas helps your family record, talk through and write their own stories.
Built in code; **not tried yet on your PC or phone**. How to try it: `docs/FIELD-TEST-STORY-DESK.md`.

## What it is, in five lines

1. Each person gets a **profile**: a brainstorming board, recordings, pages, photos, notes and progress.
2. You talk with them and record. Atlas turns it into words and listens back with you.
3. You (or they) write. **Atlas never writes the story.** It asks, points and checks.
4. Voice is everywhere: talk into any box, and hear a page read back like a story.
5. A story is finished when **the person whose story it is** says so. Atlas does the last check.

## Atlas's four jobs

| Job | What it does | What it never does |
|---|---|---|
| Editor | Works in an editor's order: get it down, then order and flow, then details | Hand you replacement sentences |
| Brainstormer | Asks open questions, groups your cards, suggests a shape from a fixed list | Put an idea or a memory on the board |
| Organiser | Keeps recordings, pages, facts, photos, page order and one next step per person | Move or delete a file by itself |
| Last check | Goal chosen, person agreed, nothing private left in, no gaps | Say a story is perfect, or send it anywhere |

## Asking well

The guide, the opening and closing lines, and the "is now a good time?" line are fixed words, checked by hand.
They do not depend on the model. The ideas behind them, and where each came from:

- **Agree on what is off limits first, and let people skip, stop or change their mind.** Consent is asked
  again as you go, not once ([Voice of Witness](https://voiceofwitness.org/?p=8616),
  [National Public Housing Museum](https://nphm.org/listen/oral-history-resources/trauma-informed-care-for-narrators-oral-historians),
  [Boston Public Library](https://guides.bpl.org/OralHistory/principles)).
- **Don't push for more detail than someone offers; take breaks after heavy parts** (the same sources).
- **Ask what they want to talk about before you start; short open questions, one at a time; bring photos**
  ([StoryCorps](https://support.storycorps.org/help-center/what-questions-should-i-ask-in-my-interview),
  [MyHeritage](https://myheritage.com/wiki/How_to_interview_family_members_for_genealogy)).
- **Let an older person set the pace, and ask if they want to go on**
  ([HealthLink BC](https://www.healthlinkbc.ca/healthwise/sharing-memories-older-adults)).
- **Never put the answer in the question.** One study found that leading questions from a chatbot caused about
  three times more false memories than no help ([arXiv 2408.04681](https://arxiv.org/abs/2408.04681)). So code
  drops any question of Atlas's that is leading, or that has a name or number the person never said.

"Finish on something easy" and "check on them the next day" are common sense and my own choice. I looked for a study
that tests them and did not find one.

**These sources were read as search summaries, not as full articles.**

### The "go gently" notes

| Kind | What Atlas does with it |
|---|---|
| Don't bring it up | Drops any question about it, and refuses to suggest ways to ask |
| Ask first, gently | Leaves it out of a first sitting; later, puts "is now a good time?" before it and a way out after |
| Hear it, don't write it | Points it out if it turns up on a page, and stops the finished copy |
| What helps them | Puts it at the top of every plan |

This is a word match. It can miss a subject said in other words, and the screen says so.
A moment in a recording can also be marked **Keep out**. Atlas then never picks that line, never plays it back in a
page, and points it out if the words turn up in one.

If words about wanting to die are typed, the crisis help line is shown and nothing else.

## Starting from recordings (2026-12-27)

The owner's ask: build a story by importing sound recordings, without Atlas assuming anything.

1. **Start from recordings** (both apps): type whose story it is, say whether they agreed to be recorded, choose the files.
2. Atlas makes their page, saves the recordings and raises **one card** to type them up into words.
3. Their page then has **Atlas needs to know**: questions for whatever would otherwise be a guess. Who is each
   unnamed voice (with a line that voice said, to recognise it by), who the person is to you, what you want at the
   end, when they were born. Voices are asked about separately for each recording.
4. **Not sure** sets a question aside for good. Naming a voice raises the usual card, because it changes the file.

The sample line is never one marked "Keep out" or one that touches a "Go gently" note. The questions are made by
code; no model is asked, and nothing is filled in.

## What Atlas picks up about a person

While a profile is open, Atlas reads each new transcript once and keeps short pieces of **what they said**: people,
places, things they love, sayings, things they did, what matters to them.

- Each is their exact words, with the place in the recording. Code drops anything that is not.
- It never describes or judges them.
- Health, money and other sensitive ones wait for your yes, like Atlas's own memory.
- It can be switched off for one person. A removed one does not come back.
- It lives in that person's folder, **not** in Atlas's memory.

## Feedback on a page

Counted by code (the same every time): long sentences, doubled words, echoes, rhythm, names and years nobody said.
Asked of the model on this PC: a reader's notes, what each paragraph does, open questions. A quotation that is not
really on the page is dropped, and so is any note that hands over new wording.

Why so strict: AI edits were found to change what a text means
([arXiv 2603.18161](https://arxiv.org/abs/2603.18161)), and models were near chance at finding plot holes in longer
stories ([arXiv 2504.11900](https://arxiv.org/abs/2504.11900)). So Atlas never says "no problems found".

## What good writing looks like (2026-12-27)

The owner's question: what helps the model understand good writing, especially about people's lives? Until now,
almost nothing: the rules above said what it must not do, and each task said what to look for. Now the reader's notes,
the open questions and "Listen with me" also get a short guide (`CRAFT` in `jarvis_story_desk.py`, about 110 words):

| In the guide | Where the idea comes from |
|---|---|
| A moment that matters gets room; passing time can be told quickly; both are right | [Snow College, Memoirs](https://uen.pressbooks.pub/snowcollegecomp/chapter/chapter-6-memoirs/), [Phillip Lopate](https://whitman.edu/documents/edit/Reflection%20and%20Retrospection-%20A%20Pedagogic%20Mystery%20Story%20%C2%BB%20Phillip%20Lopate.pdf) (telling is not a fault) |
| The reader needs to know who, and roughly when and where | Lopate |
| Looking back to say what it meant is welcome | Lopate, Snow College |
| Their own way of talking is right | [Baylor oral history style guide](https://baylor.edu/content/services/document.php?id=14142) (keep their speech patterns), [FamilySearch](https://familysearch.org/en/blog/the-art-of-remembering-9-tips-for-capturing-personal-and-family-stories) (write as you speak) |
| Not being sure is fine, and two versions can both stay | [Creative Nonfiction, on rebuilding scenes](https://creativenonfiction.org/writing/reconstruction-of-scene-and-dialogue/) (admit the gaps), [on family history](https://creativenonfiction.org/writing/family-history-narrative/) (say "perhaps") |
| Any order works if the reader can follow the jumps | [NPR](https://www.npr.org/2023/07/11/1186984114/how-to-tell-your-own-story) and FamilySearch (order by theme or memory is fine), Snow College (mark jumps in time) |

These pages were read through a page reader that returns a summary with quotations, not word for word.

It does not go to "What each paragraph does" (which only describes), to answers about a recording, or to reading a page
through someone's eyes. The code checks above are unchanged, and apply to whatever the guide leads the model to say.

**Not measured yet.** Nobody has run it on the real model. `py -3 tools/story_feedback_compare.py`, on the PC where
Ollama runs, asks the model about made-up stories with and without the guide and saves both side by side.

## Through other people's eyes

You can have a page read as a grandchild years from now, as someone named in it, as someone else who was there, or as a
stranger. Atlas shows the real line, what that reader **might** wonder or miss, and one question. It never says what a real
person felt or remembers: code drops any note that does not start with "They might", or that claims to know.
"Who is in this" lists the names on a page with the lines that mention them, and the things people remember differently.

## The story tree and checking in

Each person has a tree that grows from a seed to a grown tree as the story does: a card on the board, a recording, a page,
a page heard by them, every page agreed, a finished copy. When adding a person (or on their profile) you can pick a fruit tree (orange, avocado, coffee, cherry blossom) or a leafy one (oak, willow, maple), or any tree of either group, or let Atlas choose. Those say which parts the tree has; how long the story is
says how big and full it is (full size at about 12,000 words). It is counted from your real files and never shrinks. Ask
"how is Nana's story coming along?" any time, or choose how often Atlas may ask you.

## Hearing it

Three ways to read a page: like a story, to catch mistakes, or straight through. Rests follow the page: short after a
sentence, longer after a paragraph, longest at a scene break. If the page quotes someone word for word, their **own
recorded voice** plays for that line. No family voice is ever copied.

Talking into a box works for anyone at the table. Your voice check guards commands; here the words only land in a box,
nothing acts on them, and the sound is thrown away.

## The book cover

Eight plain questions, pictures that really come up in their pages, and one detailed prompt to copy into Gemini or
another picture tool. Code builds it from the answers, in the order such tools' guides suggest: subject, setting, light, look,
colours, exact lettering, shape ([one guide](https://www.linkmodel.ai/blog/gemini-image-prompting-guide),
[another](https://nanoprompts.net/guides/nano-banana-pro-prompting-guide/); not Google's own page, which I did not
find). There is a second version without lettering, because spelling can still go wrong. Atlas sends nothing.
No page or recording goes into it, and it warns about names and dates before you copy.

## Printing family copies

The owner chose family books first. After the finished copy, Atlas lists what to sort out: who is named and whether
they agreed, which photos may be printed, quoted songs or poems, where the cover picture came from. It counts rough
pages for a book size and writes a message you can send to any printer. It quotes no prices, orders nothing, pays
nothing, and says it is not legal advice. Selling, magazines and agents are not built. If a book is ever sold, check
each seller's rules; Amazon, for example, asks you to
[say when a cover was made by AI](https://kdp.amazon.com/help/topic/G200672390) (seen as a search summary).

## Where things live

`Family stories/<name>/` inside a folder you already allowed: `recordings`, `writing`, `files`, `finished`,
`put aside` and one notes file. Ordinary files; pages open in Obsidian and Word. **They are not encrypted**, so anyone who can open
the folder can read them, including the "go gently" notes. Before a page changes, the old version is kept.

## Known limits

- "Family is here" tidies the screen. It is not a lock.
- Atlas's normal chat does not know what is on the desk.
- The older "book draft" from transcripts does not know about Keep out marks; its card says so.
- Feedback comes from the model on your PC. It will miss things.

## Typing out a handwritten page (2026-12-26)

The owner's ask: digitize handwritten stories, especially cursive, keeping privacy first.

- **On this PC only.** No online reader. If local reading is not good enough, that is reported, not worked around.
- **The photo is the original.** It is never changed, and the typed words sit beside it as a plain text file.
- **Read twice, mark the differences.** A model can be wrong without saying so, so its own "[?]" is not enough.
- **Transcribing, not writing.** The words go into files, never into a story page.
- **Not measured yet.** Field test scenario 11 measures it on the owner's pages.
