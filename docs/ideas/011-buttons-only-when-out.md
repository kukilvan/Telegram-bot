# Idea 011: status buttons only for what is out

Status: taken in by `.scratch/9-2e-small-wishes/description.md` (stage 9.2e)
Added: 2026-12-18

## Why

- The Лента's «Недавно» shows «Посмотрел» under «Молодёжь — Премьера перенесена», a film that comes out in August 2027 (the owner's screenshot, 2026-12-17). Nobody can have watched it yet; the button asks for a mark that cannot be true, and one stray press sends the film to the Архив as «Просмотрено» and stops following its release.
- The owner's rule: «Посмотрел», «Начал играть», «Прошёл», «Бросил» and the like are offered only for what is already out. No place of the app or the bot offers a status button where it makes no sense.
- What changes for the owner: the Лента and the bot's messages offer «Посмотрел» by the same rule as the card already does; before the release only the time of the event is there.

## Scenario

1. TMDb moves the premiere of «Молодёжь» (not out anywhere) to August 2027.
2. The bot sends «🎬 Молодёжь — премьера перенесена …» with «📄 Карточка» and no «✅ Посмотрел».
3. In the web, Лента → «Недавно», the row «Молодёжь · Премьера перенесена» has its time pill and no «Посмотрел».
4. The card of «Молодёжь» shows no status button, as now; it can only be deleted, in «⋯».
5. In August 2027 the film comes out in cinemas: the bot's message «вышел в кино» comes with «✅ Посмотрел», the Лента row of that event has «Посмотрел», the card has «Посмотрел» and «Бросил». The older Лента rows of the film («Премьера перенесена») now show «Посмотрел» too while the film is «Хочу», since the row asks the film's state of today.

## Behaviour

- One rule for every place, the glossary's «Вышло» (`released`): a film is out in the cinema (anywhere) or at home by the owner's today; an old film without any date by its year. The places ask that rule; none keeps its own.
- **The Лента, «Недавно»:** «Посмотрел» under an event of a film only while the film is «Хочу» **and** out (today `RecentRow.watched` asks the event type and the status, not the release). The row of an event of a film not out: name, event line, time pill, no button. Rows of other kinds are unchanged (they have no «Посмотрел»).
- **The bot's messages:** «✅ Посмотрел» under an event of a film («Дата объявлена», «Премьера перенесена», «Вышел в кино», «Вышел в цифре») only when the film is out at the moment the message is built (`event_actions` today asks only the event type). A message already sent keeps its buttons; Telegram messages are not edited afterwards.
- **The core's mark refuses a film not out:** `mark_watched` of a film (and «Начал играть», «Прошёл», «Бросил» of any kind) that is not out changes nothing and says so. This covers the old messages, a web page opened long ago and a press that races the state.
  - The bot answers the press with the pop-up «Фильм ещё не вышел — отметить можно после выхода» (`callback.answer`, as «Уже отмечено как просмотренное» now); the message stays as it is.
  - The web answers with the card (or the Лента) fresh, as after any press: the button is gone; no error page.
- **The card** (web and bot): unchanged — it already shows the status buttons only when the title is out (`_actions` in `app/web/card.py`, `card_actions` in `app/tracker/actions.py`); season marks only for aired seasons (`can_mark`, «Отметить все вышедшие»).
- The description of 9.2e walks every place that shows a status button (the card, the Лента, the bot's event messages and cards, Поиск, Список, Архив, «Входящие», the «Просмотр») and lists any other place it finds; this idea covers them all.

## What changes in existing behaviour

- The Лента and the bot no longer offer «Посмотрел» under an event of a film not out («Дата объявлена», «Премьера перенесена» of a film that has not come out anywhere).
- A film out in the cinema whose digital date moves keeps «Посмотрел» (it is out).
- An old message or page whose «Посмотрел» is pressed for a film not out no longer moves the film to the Архив.
- The glossary «Вышло» says the status buttons follow it everywhere, not only in the card.

## Data and external services

None: the release state is already known by the core (`movie_events.is_out`, `seasons.is_out`, `game_rows.is_out`). No new data, keys or requests.

## Edge cases

- A film that is out, «Хочу», with an older event row «Премьера перенесена» in «Недавно»: that row shows «Посмотрел» (the rule asks the film's state now).
- A film with no date at all: out by its year, as the card does (an old film).
- A film whose cinema date was moved into the future after it seemed out (TMDb corrected the date): it is not out again; the buttons go until the new date.
- A film already watched, «Бросил», or deleted: no «Посмотрел», as now.
- An old bot message with «✅ Посмотрел» for a film not out: the press is refused with the pop-up; pressed after the release, it marks as usual.
- Two presses at once (bot and web): the second sees the first's result, as now.
- The core cannot read the release state (a broken snapshot): no button — safer to hide than to offer a wrong mark; logged once.

## Out of scope

- «Бросил» before the release: not added; a title not out can only be deleted (the owner chose so).
- The checkmarks «играю здесь» of a game's platforms stay before the release: they choose the platforms whose release events and prices the owner follows.
- Editing Telegram messages already sent.
- Other kinds' event messages get no new buttons.

## Decisions

- Out means «in the cinema or at home», as the card (the owner).
- The idea goes to 9.2e, in the plan's order (the owner).
- Before the release only «Удалить» (the owner).
- The core refuses a mark of a title not out, with the pop-up in the bot (the agent: the owner said they will not press old messages; one guard in the core keeps every place right, including ones added later, at no cost).
- One rule (`released`) asked by every place, no copy of it per screen (the agent: the card and the Лента disagreed exactly because each place kept its own condition).

## Owner check

1. In the test bot's web, Лента → «Недавно»: a film not out with an event «Премьера перенесена» or «Дата объявлена» has no «Посмотрел»; a film out with an event has it.
2. In the test bot: a test event of a film not out (the session sets it up) comes without «✅ Посмотрел»; of a film that is out — with it.
3. The card of a film not out: no status buttons, «Удалить» in «⋯» (unchanged).

## Tests

- The Лента: `RecentRow.watched` is False for an event of a film in «Хочу» not out, True for one out; a film out in the cinema with a moved digital date — True.
- The bot: `event_actions` gives no `WATCHED` for a film not out, gives it for one out, for each of the four movie event types.
- The core: `mark_watched` of a film not out changes nothing and reports «not out»; `mark_started` and `mark_dropped` of a game not out the same; the bot's press answers with the pop-up text.
- The card's existing tests stay green (no change of its rule).

## Open questions for the stage

- The exact pop-up text in the bot and whether the web shows a line after a refused press (the description of 9.2e).
- Whether `event_actions` gets the release state passed in or asks the core (the spec of 9.2e; it is built when the message is built, in `delivery_service.py`, and for the Лента in `feed_rows.py`).
