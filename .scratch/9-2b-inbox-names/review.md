# Review 9.2b: «Входящие» — the names found in posts, all variants at once

Status: in review

## What was reviewed

- Commits `9450243..d00b867` (slicing accepted → ticket 05 accepted): tickets 01–05 (`issues/`), against `spec.md` and `docs/coding-standards.md`; the code map and the ADRs 0010, 0019.
- Two passes with the `code-review` skill (level high, the stage range): the correctness and standards angles over the diff, then the spec read section by section against the code (sections 1–9, the edge cases of 8, the docs of 9).
- KI-96 and KI-98, left by tickets 01 and 02 for this review to decide.

## Tests

- At the start: 6040 pass, 3 skipped; 3 fail — the two known Windows failures and `test_web_search.py::test_two_presses_at_once_on_the_real_core_make_one_title`, which passed three times alone: its fake source slept a fixed 0.2 s, and on a busy PC the second press came after the first one had finished (F12).
- At the end: 6045 pass, 3 skipped, only the two known Windows failures (the new tests of F1, F2, F5, F6 among them).
- pyflakes clean; the code map rebuilt; `core.py` 469 of 470 lines, `offers.py` 391, `candidates.py` 377 of 400.

## Verified by running, not only by reading

- F1 and F3 reproduced on the saved answers with the real core (a scratch script on `inbox_fakes`): a second analysis after an add left `added` false and «Готово» answered `not_chosen`; a typo of a name message gives the corrected variant and the weak one under «Нашёл:».
- The candidate rules and the normal forms on the examples of KI-96 and KI-98: a bold headline «Вышел трейлер Дюны» gives «Дюны» 6, a bold «Игра престолов» in the middle of a sentence «Игра» 6; «Хранителя времени» → «Хранитель время», «Чужого» → «Чужое», «Властелина колец» and «Дамблдору» unchanged.
- The test bot started from this branch: «Готово», `/health` ok, the hourly line `polling since 07:44: 1 passes, 5 titles checked, 0 failed` and no error in the log; the tab «Входящие» (logged in by HTTP) shows its 12 items, 6 blocks of variants with «Добавить» and 6 lines «Похоже на названия» («Ведьмак 4», «Гарри Поттер», «Dispatch»…; «Дамблдору» is KI-98, studios such as «Larian» stay among the names of a page by spec 7.3).

## Findings

- **F1** — `inbox_answers._finish` wrote the item's offers from scratch, so a second analysis of the same item (two kind presses at once: aiogram runs presses concurrently and the question's buttons go only after the first popup) ending after an add wiped the `added` mark: «Готово» became «Ничего из этого», the 12 hours moved the item instead of deleting it. **Fix now**: an item a variant was added from keeps its list (`has_added`); test `test_a_second_analysis_keeps_the_list_a_variant_was_added_from`.
- **F2** — `_mark_added` marked the variant by its place, read again after the add: a list stored meanwhile (the race of F1, before any add) could put «✅» on another record. **Fix now**: the variant is found by its kind and number; test `test_an_add_marks_its_record_even_when_the_list_was_stored_again_meanwhile`.
- **F3** — a typo of a name message lists the weak variant of the misspelled name after the corrected one, so the heading is «Нашёл:», not «Возможно, вы имели в виду:». **No change**: the weak offer after the corrected ones is the behaviour of 6.4.04 (`test_the_weak_offer_comes_after_the_corrected_ones`: a wrong correction leaves the right record in the list), and spec 6.2 gives «Нашёл:» to a list that is not all corrected.
- **F4** — the bot reads the pressed item through `Inbox.item`, which also builds the names of an item without a kind (`_names`: the candidate rules and the normal forms) before the popup of a kind press; rule 8 allows a read of SQLite there. **No change**: after the first message the dictionary is loaded (0.08–0.17 s measured, ADR 0019) and the rules take milliseconds; nothing goes to the network.
- **F5** — «Готово» / «Ничего из этого» caught only `UnknownInboxItem`: a database error left the press without an answer and the owner without a message, unlike the adds and the kind presses. **Fix now**: the press is answered, «Не удалось обработать ответ. Попробуйте ещё раз.», a log line; test `test_a_database_failure_at_the_last_button_answers_and_says_so`.
- **F6** — a bold piece holding a handle or a link was looked for in the cleaned text as it was, not found, and taken as a name as a whole (up to 6 words) with the names inside lost. **Fix now**: the piece is cleaned as the lines are (`candidates.candidates`); test `test_a_bold_piece_with_a_handle_or_a_link_is_cleaned_as_the_text_and_split`. The seven posts and the 18 samples are unchanged.
- **F7** — some counting stems take words that count nothing («Fallout: 76 разработчиков» → «Fallout»). **Defer** `KI-99`: rare, the owner finds it with «Найти».
- **F8** — taking in a message now reads the stored offers of the waiting item strictly (`has_added`): a spoiled one would refuse every new message until its 12 hours. **No change**: what the core stored is read strictly (rule 9), and nothing but the core writes it.
- **F9** — `candidate_words.JOINING_WORDS` (spec 2.3, «listed for 3.2») was read by nothing: `name_forms` handles «и» itself. **Fix now**: removed, with its words in the module's docstring, the code map and rule 7.
- **F10** — KI-96 (a bold Russian title in the middle of a sentence is split by its capitalised first word: «Игра престолов» → «Игра»). **Defer** `KI-96`, fix if met: the rule the entry proposed (a middle name splits only a bold piece that starts in lower case) would make a short bold headline whole («Вышел трейлер Дюны» instead of «Дюны»), the commoner case; the better candidate rule («a middle name that starts the piece does not split it») is written into the entry, to be checked on real posts.
- **F11** — KI-98 (wrong normal forms: «Чужое», «Хранитель время», «Властелина колец», «Дамблдору»). **Defer** `KI-98`, fix if met: one rule fixes only «Хранитель время» and cuts a hyphenless «Человека паука»; the other three need rules of their own, and the search asks the written form too (spec 4.3).
- **F12** — `test_two_presses_at_once_on_the_real_core_make_one_title` failed once on a busy PC (outside the stage: 7.2.04). **Fix now**: its fake source waits until both presses are inside it (5 s at most) instead of a fixed 0.2 s.

The spec pass found no deviation beyond those the tickets told the owner and the history records: the stored `corrected`, the first candidate never lowered by the companies, «Team Cherry» dropped (developed + published), the narrower head of 3.2 (ADR 0019), a failed add in the log.

No finding needs a fix round: the stage is done.

## Wishes for later stages

- KI-96, 97, 98, 99 wait for real posts: when the owner forwards a post that went wrong, its text is the test of the fix (the fixture `tests/fixtures/inbox_posts_9_2b.md` grows).
- 9.2c: the tab «Входящие» keeps the layout of the accepted mockup; its new look is that stage's.
