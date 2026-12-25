# Idea 004: «Входящие» learn from what the owner chose

Status: open (stage 9.2d, the last of the plan; waits for about 50 closed posts)
Added: 2026-12-12

## Why

The owner: the bot often picks the wrong names out of a post. Studios, actors and events stand beside the title («Larian», «Роберт Робертсон», «Джефф Кили»). The rules of `candidates` are fixed lists and weights; they do not know what the owner took in the end. The owner's wish: the bot looks at what was chosen, what closed the post and which name was used, and picks better in the next posts.

## What is ready

From ticket 9.2c.14 on, every closed item leaves a row in `inbox_choices` (`.scratch/9-2c-interface/spec-6-inbox.md`, section 7): the post, the candidates with their weights, the variants, the titles taken and the query that found them, or that nothing was taken.

## Scenario

1. The owner forwards posts and closes them as usual. Nothing extra to press.
2. After some weeks the bot puts the right name first more often and offers fewer names that are no titles.
3. Settings say how many posts the bot has learned from, with «Забыть всё» (to be decided).

## Ways to compare, on the real rows

- **Counting**: a name offered in several posts and never taken (a studio, a channel, a person) loses weight; the kinds of candidates (a quote, bold, the first line) get their weights from how often each was right, per channel when there are enough posts. Offline, free, explainable; slow to pay off.
- **A language model** reads the post and names the titles. It may be more accurate from the first day; it needs a key and money, sends the posts to an outside service, and needs an ADR and the owner's decision.
- **Both**: the model only where the counting is unsure.

The description measures each way on the rows kept: how often the first name is the one taken, today and with it. No way is taken without that number.

## When

After 9.2c, once there are enough closed posts with a choice (a first guess: 50).

2026-12-14: the real bot has kept the choices since 2026-12-12 and the owner has closed fewer than 20 posts (by memory), so the description waits, and stage 8 after it (the owner's choice). The owner says when there are enough.

2026-12-22: 6 rows on the copy of the real base of 2026-12-20 (5 `added`, 1 `removed`, closed 14–17 December; every title came from a variant). The owner put the learning at the end of the plan; the other stages go on meanwhile.

2026-12-25: the same 6 rows on the copy of 2026-12-23; stage 8 goes first.

To count, with nothing run on the NAS: copy `tracker.db` and `tracker.db-wal` from the newest `H:\NAS-copy\backups\appdata\<date>\appdata\tracker\` (the owner's weekly copy of the NAS on the PC) to a temporary folder, count `inbox_choices` there, delete the copy; never open the original. Say the date of the copy. The same rows serve the measuring; the posts are personal, never into the repo.

## Open questions

- How many rows are enough; whether posts closed by «Убрать» count as «nothing here was a title».
- Whether the owner can see and correct what was learned.
