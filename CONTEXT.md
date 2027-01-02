# Release tracker — glossary

A personal Telegram bot and web app that follow the owner's movies, series, anime and games, report important events and keep the owner's progress. Anyone can deploy their own instance on their own API keys.

The project's words. Headings are the Russian words of the UI and of the owner's speech; "Avoid" lists Russian words not to use in messages and talk. "In code" gives the fixed English name ("not in code yet" — the concept has no name in code). Code, docs and messages use these words; the session that introduces a term adds it here (rule 5 in `docs/coding-standards.md`). In code `kind` means only the kind of a title (movie, series, anime, game).

## Language

**Владелец** (owner):
The only person who owns the instance, its list and all notifications.
_Avoid_: пользователь, юзер, клиент
In code: `owner`.

**Тайтл** (title):
One entry in the list: a movie, a series, an anime franchise or a game. Seasons and episodes live inside the title and are not separate entries.
_Avoid_: медиа-элемент, MediaItem, произведение, элемент списка
In code: `title`; its name — `name` (`original_name` — the original); its kind — `kind` (`TitleKind`: `movie`, `series`, `anime`, `game`); its status — `status` (`TitleStatus`); status of a delivery-queue entry — `DeliveryStatus` (`pending`, `delivered`).

**Список** (list):
All the owner's titles with state and progress. A title stays in the list after release and after watching. On the web it is filtered by rows of links — **Тип**, **Статус** («Все» is every status out of the archive, «Весь список» every status), **Выход** («Все · Вышло · Не вышло»), **Вишлист Steam** («Все · Нет в вишлисте Steam»: the games whose card has «В желаемое Steam»; the whole row is hidden when its second link would be and is not chosen, so there is none without «Профиль Steam») and **Сортировка** («Сначала новые · По названию · По выходу») —, each link of the first four with its count: how many found titles a press would show, with the other rows as chosen; a link with 0 is not shown unless it is chosen or the «Все» of its row. The chosen rows stand as small chips in **the line of the chosen** under the search field (a press resets that row); their number is the badge of the filter icon. This search card — the field, the filter icon, the line of the chosen, the panel with its counts — is the same in the Архив, with rows of its own. The search finds a title by its name in either language and by the original one.
_Avoid_: вочлист, watchlist, закладки
In code: `list`; the filters `Filters` (`out`: «Вышло» True, «Не вышло» False; in the address `out=yes|no`; «Нет в вишлисте Steam» `wishlist=no`, `TitleSummary.can_wish`), the counted rows `FilterView` (`app/web/list_filters.py`), a link's count `Link.count`, a chip `Chip`, the badge `FilterView.badge`; what both pages share — `app/web/filters.py` (`FilterCard`, `Addresses`).

**Вышло** (out):
A title is out exactly when its card shows the status buttons: a film in the cinema or at home by the owner's today (an old film without any date by its year), a series or an anime with an episode out (an anime's films do not count), a game out — a full release or an early access on an exact day that has come, or an approximate date whose period is over («1997») — on any platform of the tracker that is not cancelled, «Мои платформы» or not; a game without any date by its year, as an old film. One rule per kind serves the card, the row «Выход» of the Список, «Посмотрел» under an event of a film (in «Недавно» and under the bot's messages) and the core, which refuses «Посмотрел», «Прошёл», «Начал играть» and «Бросил» of a title that is not out: «Фильм ещё не вышел — отметить можно после выхода».
_Avoid_: «релиз состоялся», «доступно»
In code: `released` (`CardPart.released`, `TitleSummary.released`, `Released.out`); the rules `movie_events.is_out`, `seasons.is_out`, `game_rows.is_out`; asked for the list by `Poller.list_releases`, for the buttons and the marks by `Pollers.released`; the refusal — `NotReleased`, its words `KindInfo.not_out`, `kinds.not_out_text`.

**Ближайший выход** (next release):
The first row a title has in the Лента's «Скоро» or «Позже»: the earliest piece, an exact day before an approximate date ending that day. In the Список it is the date pill at the right of every row that has one, whatever the order: blue for an exact day («сегодня», «завтра», «18 дек», «12 мар 2027» another year), grey for an approximate date («янв 2027», «1 кв. 2027», «2028»). A title in the archive has none, as in the Лента.
_Avoid_: «следующая серия» (only one kind of it), «дата релиза»
In code: `when`, `when_rough` (`TitleSummary`, `Row`); the first piece `list_releases.next_releases`, its words `list_releases.pill`.

**По выходу** (by release):
The order of the Список that puts first the titles with a next release, the nearest first; then the titles already out with nothing ahead, the latest release first; then those without any date; ties by name. The day of a title's last release is the later of a film's two days that have come, the latest episode out (an anime's on the owner's clock), a game's latest release that has come.
In code: `ListOrder.RELEASE`, the key `list_releases.release_key`, the last day `Released.last_day`.

**Сводка** (summary):
A daily message with all events accumulated since the last summary. The owner can ask for it by hand. Two messages are never its lines and go as messages of their own, «Сводка сейчас» included: the «Сообщение о входе» (at once, whatever the hour) and the games added from the «Вишлист Steam» (at the hours of the delivery rules, on a work day right before the summary; several games waiting together make one message, at most 10).
_Avoid_: дайджест, рассылка
In code: `summary` (the hour setting — `summary_at`).

## Series and anime

**Сезон** (season):
A numbered unit of a series or anime franchise that the owner can mark as watched. Specials, OVA, recaps and trailers are not seasons. An anime season is recognised by its first Shikimori record; its number is only the display order: when Shikimori inserts, removes or regroups records, the season keeps its mark and episodes and its number shifts.
_Avoid_: season-запись
In code: `season`.

**Часть сезона** (season part):
A portion of episodes of one season released separately after a long break (season 3, part 1 and part 2). A part is the same season, not a new one.
_Avoid_: cour, Part как отдельный сезон
In code: `part`.

**Серия** (episode):
The number of an episode inside a season, as in the source. The bot does not track watching single episodes, only their release. Its moment is known in one of three ways: «точное время» (the source named the moment: the day and the hour on the owner's clock), «только день» (the source knows the day: the date as the source gives it, no hour) or «неизвестно» (no moment from the source: the moment of the check that found it, or the start day of its entry; the day, no hour, and no news after «Вернуть в список»). The first episode of an announced anime season or part whose premiere the source knows only by the month or the year has no moment at all: it holds the «Примерная дата» of the premiere and is never out.
_Avoid_: эпизод
In code: `episode`; where its moment comes from — `EpisodeTiming` (`episodes.timing`); the approximate premiere — `EpisodeTiming.MONTH`/`YEAR` with `Episode.rough`.

## Statuses and archive

Each status has its words per kind (`KindInfo.status_words` in `KINDS`, read by `cards.status_word`; spec 9.2c · 3, 4.1): a film, a series and an anime share one table (a film has only «Хочу посмотреть», «Посмотрел», «Бросил»), a game has its own. Where kinds stand together (the rows of statuses of the Список and the Архив) a status has one filter word (`cards.FILTER_WORDS`). A pair a kind's table lacks reads the filter word. The bot's buttons and messages keep their own words.

**Хочу** (want):
The title is added but the owner has not started watching or playing it. Words: «Хочу посмотреть» (film, series, anime), «Хочу поиграть» (game); filter word «Хочу».
In code: `want`.

**Смотрю**, **Играю** (in progress):
The owner is now watching a series or anime («Смотрю») or playing a game («Играю»): two words of one status, not two statuses. For a running series or anime the status is set by itself: some of the released seasons are marked. For a game the owner sets it with the button «Начал играть». Filter word «Смотрю, играю».
_Avoid_: «В процессе» (the old word)
In code: `in_progress`; the button «Начал играть» — `start` (`mark_started`).

**Жду новый сезон** (waiting):
Everything released is watched, the next season is expected, release tracking is on. Series and anime only.
_Avoid_: «Жду» (the old word)
In code: `waiting`.

**Досмотреть** (to finish):
A series or anime is closed, the owner started it (at least one season is marked) but has not watched everything; release tracking is off. A closed and not started series stays «Хочу посмотреть» and is checked once a week so that a comeback is not missed.
In code: `to_finish`.

**Посмотрел**, **Прошёл**, **Бросил** (watched, completed, dropped):
Final statuses. «Посмотрел» — for a movie, series and anime; «Прошёл» — for a game; «Бросил» — for any kind. The final "done" status is set by a button: «Посмотрел» for a movie, «Прошёл» for a game; for a series and anime «Посмотрел» is set by itself from the season marks.
_Avoid_: «Просмотрено», «Пройдено» (the old words)
In code: `watched` («Посмотрел»), `completed` («Прошёл»), `dropped` («Бросил»); the "done" status of a kind — `KINDS[…].finished`. The buttons «Посмотрел» and «Прошёл» are one action `watched` (`mark_watched`; the name already lives in bot buttons), the button's label — `KINDS[…].finish_press`.

**Пояснение статуса** (status note):
The line under the status on the web card (spec 9.2c · 3, 4.3): a progress part by the status («Посмотрено 2 из 3 сезонов», «Все вышедшие посмотрены», «Посмотрел 12 марта 2026») and a release part the poller of the kind gives by the status («Выйдет в кино 17 июля 2026», «4 сезон — 8 июля 2027», «Вышла на ПК 25 февраля 2022», «играю на ПК»), joined with « · ». The bot's card has none. Before anything of a title is out (`TitleCard.released`) its card has no status button: it can only be deleted; a game gets «Бросил» only after «Начал играть».
In code: `status_notes.note`; the release part — `CardPart.release_note` / `TitleCard.release_note`; the day of the status — `TitleCard.status_since`.

**Архив** (archive):
All titles with a final status: what was watched, played and dropped, to see what was lately and to advise a friend. The page lays them out in groups by one of the seven **группировки** (grouping): «По дате» (it always opens so), «По оценке», «По жанру», «По типу», «По статусу», «По году», «По алфавиту». A **группа** (group) is the titles of one month, score, genre and so on under a heading that folds; the first one is unfolded, under a search every one, and the address keeps which are. The **day** of a title in the archive is the day its status was set, on the owner's clock: a film seen years ago and marked today stands in this month. The filters are Тип, Жанр and Статус; a row names the status only of a dropped title. Tracking of the title itself has stopped, but a movie in «Посмотрел» is still checked for an announced sequel, and a game in «Прошёл» for its expansions and the new games of its series.
_Avoid_: история, просмотренное (as a section); сортировка (of the Архив: that is a grouping)
In code: `archive`; a grouping — `Grouping`, a group — `Group` (`app/web/archive_groups.py`), unfolded — `open` in the address; the day — `since` (`TitleSummary.since`); the filters — `app/web/archive_filters.py`.

**Вернуть в список** (restore):
Cancels a final status: the title leaves the archive and is checked again. The first check after the return is a reference point, without messages: what happened while the title lay in the archive does not come. For a series and anime only from «Бросил»: they get «Посмотрел» by themselves from the marks, to return such a title unmark a season.
In code: `restore`.

**Продолжение** (sequel):
For a movie: the next movie of the same TMDb collection that came out or was announced after a watched movie. For a game: a game of the same series of games that comes out on «Мои платформы» and did not come out before this game — a new part, a spin-off, a remake or a remaster («новая игра серии»). The owner decides whether to follow it («Следить» adds it to the list as «Хочу посмотреть» or «Хочу поиграть»).
In code: `sequel` (the game event — `game_sequel_announced`). «Следить» under an announcement of a sequel or an expansion: what it adds — `Followable`, the offer in the Feed — `FollowOffer`, the event types that have it — `FOLLOW_TYPES`; the stored key of the announced title stays `sequel_id` for an expansion too.

**Трейлер** (trailer):
The official trailer of a title on YouTube, in the language of the app: in Russian — Russian when there is an official one, else English, else the original language; in English — English, else the original language; of a series or an anime — of the season the owner watches next; under a message of the bot — of what the message is about: the season (or its part), the announced title. An anime's is the studio's own promo video (Shikimori names no language), a game's the trailer IGDB lists (it names neither the language nor whether it is official; its name decides). The button «Трейлер» of the card and of the bot's messages (not of the summary) and the link «трейлер» of the bot's list of variants open it; when the source knows none, the search of YouTube with the name and «трейлер». Not a trailer: a fan dub, a clip of a scene.
_Avoid_: видео, ролик (as a name of the button)
In code: `trailer`; which one a title has — `trailers` (`Trailers`, the season `next_season`, an answer of a source kept a day, by what was asked and the language), what a source is asked — `TrailerAsk` (`Poller.trailer_ids`, the method `trailers` of a source; the choice — `sources/tmdb_videos`, `shikimori_videos`, `igdb_videos`), the addresses of YouTube — `videos`; the button `trailer-link` (`templates/trailer_link.html`, `card_trailer`). In the bot: the trailer of an event — `Trailers.for_events`, the buttons — `video_actions` (`TRAILER`), the link of a variant — `VariantRow.trailer`.

**Обзоры** (reviews):
The button of a game that is out, in the card and under the bot's message of its release: opens the search of YouTube «<name> обзор». The app picks and keeps no review.
_Avoid_: рецензии; «описание» (`overview` in code) is another thing
In code: `reviews` (`CardVideos.reviews`, `KindInfo.reviews`, `videos.reviews_search`); the bot's button — `video_actions` (`REVIEWS`).

**Оценка** (score):
The owner's personal score from 5 to 10 with modifiers «+» and «−» (9−, 9, 9+): 16 steps, «10+» and «5−» do not exist. A score below 5 given before the scale began at 5 stays as it is — shown, averaged, ordered, grouped («Оценка 4») and exported —, it is only not given anew; its list keeps it as the last choice. «+» and «−» weigh a third of a point, so the score is stored as an integer in thirds (9 — 27, 9+ — 28, 10− — 29). Stored only in the app. Given only to a watched title: a movie in the archive, a season with a mark. For a series and anime a score is given per season, and the title's score is its own (set by hand) or the **average over seasons**: the exact average of the visible season scores, shown as the nearest step (exactly in the middle — up). It is set on the card and in a row of the Архив, where the score (or «Оценить») is a button with the list; the row goes to its group at once.
_Avoid_: рейтинг (that is a foreign score from a source)
In code: `score` (the scale — `scores`: `SCALE`, `LOWEST_GIVEN`, `check_given` for a new one, `check` for a stored one, `label`, `average`, `rounded`; the average over seasons — `by_seasons`, `TitleSummary.seasons_score`; the list — `app/web/score_choices.py`; the row's press — `archive_score`).

**Жанр** (genre):
The genre of a title as its source names it (TMDb, Shikimori). In the Архив — its filter, its groups and the line of a row (at most three) — equal genres are merged: case does not matter, «ё» counts as «е» («драма» and «Драма» are one genre «Драма»). Synonyms of different sources are merged there by an own table («Боевик» of TMDb and «Экшен» of Shikimori are «Боевик»), a composite TMDb genre counts under each part («НФ и Фэнтези» is «Фантастика» and «Фэнтези»); the card and the Search keep the source's names.
In code: `genre` (merging — `genres`: `key_of`, `merge`, `names_of` for one title, the table `SYNONYMS`; `TitleSummary.genres`).

## Games

**Бандл** (bundle):
A set of a tracked game and at least one other separate game sold together («Hades + Hades II», «The Witcher Trilogy»). In Steam — a purchase option with two games or more, whatever Steam calls it. A message comes about a new bundle of a game; about a discount on a bundle — no. The price is of the whole set: Steam is asked without the owner's account, so what the owner already has is not taken off (KI-43); the card row and the message say «, цена набора целиком».
_Avoid_: набор (in messages, except the fixed words «цена набора целиком»), комплект
In code: `bundle`.

**Издание** (edition):
A version of the same game that adds its own extras (Complete, Collector's etc.). Not a bundle. It is not added as a separate title: IGDB marks an edition as a "version" of another game (`version_parent`) and it does not reach Search suggestions. In Steam an edition is a purchase option with one game, even when Steam calls it a bundle («Cyberpunk 2077: Полное издание»); it becomes the price of the game only if it is cheaper than the game itself.
_Avoid_: бандл (for editions)
In code: `edition` (the edition's name when the game's price is its price).

**Цена** (price):
The price of a game in Steam in the currency of the store country: the cheapest purchase option that holds one game (the game itself or its edition; not a bundle and not a subscription). The currency sign and its place come from how Steam writes the price. Only Steam has prices (PlayStation does not, ADR 0009).
In code: `price` (a purchase option — `purchase option`, an amount — `Money`). The owner reads it in the block «Steam» of the web card and in the line «Цена в Steam: …» of the bot card (both only for a game in «Хочу поиграть» that prices are told about and that is not bought in Steam: `reports_prices`), and as the mark «−30 %» of the row of the list while a discount goes (`mark`; a discount whose end has come is over for the owner before the next check): `steam view`, `price_rows`.

**Скидка** (discount):
A temporary reduction of a game's price in Steam: percent, price before and after and the end day. A message comes when a discount starts or gets deeper in the same sale; the same discount does not come twice, the next sale comes again. A 100 % discount is «раздают бесплатно». A discount that Steam itself does not show as a discount (the EU lowest-price-in-30-days law) is not counted by the tracker either.
_Avoid_: акция, распродажа (about one game's discount)
In code: `discount`.

**История цен** (price history):
Records of a game's price in Steam: a new record only when the price or the discount changed. It accumulates while the game's prices are checked. From it comes «самая низкая с добавления»: only records of the same country, currency and Steam number.
In code: `price history` (table `price_history`, a record — `PriceRecord`; «самая низкая с добавления» — `lowest`).

**Страница в Steam** (Steam page):
A game's page in the Steam store; its number (`steam_id`) comes from IGDB. When IGDB lists several numbers, the tracker takes the one Steam calls a game, not a demo, a beta or an additional app; among several games, the one named as the record. When IGDB first learns the number of a game whose prices would be checked, the message «появилась страница в Steam» comes — once per game.
In code: `steam page`. The choice of the number is `sources/steam_numbers`. The number is `steam_id`; where the core keeps what Steam was asked about — the price look and the price history — it is `appid`, the name Steam answers by (a key of stored snapshots and a column, so it stays, rule 5).

**Магазин Meta** (Meta store):
The store of the apps of the Quest headsets. A game's page there is found by its number from IGDB; when IGDB knows none, the link is the store's search by the original name. The link stands in the card when Meta Quest is among «Мои платформы» and the game is on it, and as a button under the message of a release on Meta Quest; a link to the page sent to the bot is offered like a Steam link. The tracker asks the store nothing: no prices, no check of the page.
_Avoid_: Oculus Store, магазин Oculus (the old name)
In code: `meta store`: the number `meta_store_id`, the address `meta_store_url`, the payload key `meta_url`, the action `META`; the source of a link of an inbox item — `meta` (`suggest_by_meta`).

**Вишлист Steam** (Steam wishlist):
The list of games the owner wants in their Steam account. With «Профиль Steam» set in Настройки → «Игры» (the profile's number, ADR 0023), the tracker reads it every 6 hours (30 minutes after a failure, at once by «Проверить сейчас») without a sign-in (Steam shows it only while the profile's «Сведения об играх» are open) and adds each game new in it to «Хочу поиграть», with a message; the first read adds all at once with one message of the result. The message of new games has «Карточка» and «Убрать» a game; «Убрать» deletes it without a question, only while it is in «Хочу поиграть», and it is not added again. A game the owner deleted from the tracker is not added again; a game that left the wishlist stays as it is. The tracker never writes to the wishlist: the card's «В желаемое Steam» opens the game's page in Steam. Stage 6.6, idea 009.
_Avoid_: список желаемого (Steam's own word, in the button only), избранное
In code: `steam wishlist` (`SteamWishlist`; the tables `steam_wishlist` — the profile and its last reading — and `steam_wishlist_games` — a row per game seen in it; what became of it — `outcome`: `added`, `listed` (in the tracker already, or added by hand), `missed` (IGDB does not know it; asked again once a week), `declined` (deleted by the owner) —; the adding — `WishlistAdding`; the messages — `wishlist_events`; whether a game can be put in it — `can_wish`). Its messages of several games — `added_many_text`, `delivery.stands_apart`; «Убрать» — `Tracker.take_out_title`, `NotWanted`, the button `take_out`. On the pages: a game **can be wished** (`game_rows.can_wish`) when there are marks (a wishlist was read for the profile: `wishlist_store.marks` → `WishMarks`), it is in «Хочу поиграть», its card links to Steam (ПК among «Мои платформы»), it is not «куплена в Steam» and it is not in the wishlist; the mark — `game_rows.in_wishlist`, in any status (a bought game says «Куплено в Steam» instead).

**Профиль Steam** (Steam profile):
The owner's profile in Steam, whose wishlist the tracker reads: the field in Настройки → «Игры», the last one. A link to the profile or to its wishlist, with a number or a name, or the 17 digits; Steam is asked for its page once, and only the number is kept. Another profile or an empty field: the old wishlist is forgotten, but for the games the owner deleted; the games of the list stay. The number and the name never reach the log.
_Avoid_: аккаунт Steam (nobody signs in)
In code: `steam profile` (`Tracker.save_steam_profile`; the column `steam_wishlist.profile`; the forms of a link — `profile_path`).

**Библиотека Steam** (Steam library):
The games of the owner's Steam account: bought, received as a gift or activated by a key. Read together with the wishlist, by the same «Профиль Steam», when the owner's key `STEAM_API_KEY` is in `.env` (ADR 0026); without the key there is no library. Free games, games of family sharing and DLC are not in it. A game that is in it is «куплена в Steam»: the card says «Куплено в Steam», it is not offered for the wishlist, and its prices, discounts and bundles are neither told nor shown; its status does not change. Stage 6.7, idea 013.
_Avoid_: купленные игры (for the list), коллекция
In code: `steam library` (`SteamLibrary`; the table `steam_library_games`; the step of the check — `library`, its line in Settings — `LibraryLine`); a game in it — `bought` (`game_rows.bought`: its Steam number is in the library as last read).

**Проверка цен** (price check):
Every 6 hours the tracker asks Steam about the prices of games in «Хочу поиграть» that have a Steam page and the checkmark «играю здесь» on PC (and PC among «Мои платформы») and are not «куплены в Steam» — all in one request. The first check after a game became such (added, checkmark set, restored to the list) and after the store country changed is a reference point, without messages. A press that makes a game no longer such («Начал играть», «Прошёл», «Бросил», the checkmark taken off, PC taken out of «Мои платформы») ends its price check at once: its snapshot and its undelivered Steam messages go in the press itself. A purchase found in the «Библиотека Steam» ends it the same way, in the write that stores the library. The events of one check are queued together, so two discounts come as one message.
In code: `price check` (the snapshot of source `steam`; what one check saw of a game — `PriceLook`, what Steam answered — its `answer`). The rule «игра для цен» — which games have their prices checked and by which number — is `steam_number`; without the number (the card shows its block even before the page in Steam) it is `reports_prices`.

**Дополнение** (expansion):
A big expansion of a game: a new story or a region (Blood and Wine, Shadow of the Erdtree) — what IGDB records as an expansion. Small DLC (a quest, gear, a soundtrack) is not one. A standalone expansion plays without its game (Miles Morales, The Lost Legacy). «Следить» makes an expansion a game of its own in the list (ADR 0011): its card says «Дополнение к игре «…»», its row in the List and the Archive has the word «дополнение» after the name. An expansion that needs its game has no expansions and sequels of its own; a standalone one has.
_Avoid_: DLC (that is the small stuff), аддон
In code: `expansion` (`GameState.expansion`: `expansion` or `standalone`; the game it belongs to — `parent`; the event — `game_expansion_announced`; the word after the name of a row — `tag`: `Poller.list_tags`, `TitleSummary.tag`; not `mark`, which is the discount of Steam).

**Серия игр** (game series):
The games IGDB puts together under one name («The Witcher», «Hades»). In messages and on the card always with «игр» or «игра»: «новая игра серии», «серия «The Witcher»» — a bare «серия» is an episode.
_Avoid_: франшиза (IGDB has franchises too, with editions and crossovers in them; they are not used)
In code: `collection` (the word of IGDB; `series` is the kind of a TV series).

**Проверка дополнений и продолжений** (follow-up check):
Once a week the tracker asks IGDB about the expansions of a game and the games of its series: for a game in «Хочу поиграть», «Играю» and «Прошёл», not in «Бросил» and not for an expansion that needs its game. The first check of a game (after adding, after «Вернуть в список» from «Бросил») only records what exists, without messages; from «Прошёл» back to «Хочу поиграть» the check goes on as it was. «Бросил» ends the check at once, so «Вернуть в список» right after it still starts anew. Each new expansion or new game of the series comes as a message of its own with «Следить»; one announced game comes once, however many games of the series are in the list (one taken out by «Бросил» before it went out can still come from another game of the series). A change of «Мои платформы» or of the store country gives no messages.
In code: `follow-up check` (`follow_ups`; the snapshot of source `igdb_follow_ups`; which games are checked — `for_follow_ups`; an expansion or a game of the series the snapshot lists — `FollowUp`, never `Candidate`, which is the «Кандидат» of «Входящие»).

**Платформа** (platform):
Where a game comes out: PC, PlayStation 5, Xbox Series X|S, Nintendo Switch 2, Nintendo Switch or Meta Quest. PC is one platform wherever the game is sold (Steam is only a link in the card), and it includes SteamVR, where IGDB puts the PC version of a VR game. Meta Quest is one platform for Quest 3 (with 3S), Quest 2 and the first Quest: one app in the Meta store. A game has its own release date and its own checkmark «играю здесь» on each platform. A platform may have several IGDB numbers of its own (ПК: Windows and SteamVR; Meta Quest: its three headsets, ADR 0018): the date that ends earliest among them is the platform's date, with no text about a version. The game's snapshot remembers which IGDB numbers the tracker knew when it was taken, so a number taken later gives no messages on its first poll.
_Avoid_: консоль, система
In code: `platform` (`Platform`, table `PLATFORMS`; own numbers — `igdb_ids`; the numbers a snapshot knew — `known`).

**Обратная совместимость** (backward compatibility):
A new console runs the games of the old one: PS5 — PS4 games, Xbox Series X|S — Xbox One, Switch 2 — Switch. If the old version comes out earlier, its date counts as the date of the new platform («PS5 — 27 марта 2015 (версия для PS4)»). "Earlier" is by the end of the period: «2026» ends on 31 December, so the exact day of PS5 «10 ноября 2026» is earlier than the year of the PS4 version; with equal ends the own date is taken. PS4 and Xbox One cannot be chosen in «Мои платформы»; Switch can be chosen on its own. The Quest headsets and SteamVR are not older platforms: they are own numbers of Meta Quest and ПК («Платформа»).
In code: the older platform — `older`; the date taken from it — `via`.

**Ранний доступ** (early access):
A release of a game before the full one: it can be played but is not finished (Hades II — from 6 May 2024, in full — 25 September 2025). One message about it — «вышла в раннем доступе»; later «вышла» comes separately.
_Avoid_: альфа, бета, предзаказ (not early access)
In code: `early access` (date kind — `early`; full release — `full`).

**Примерная дата** (approximate date):
A game's release date without a day: month, quarter or year («март 2027», «4 квартал 2026», «2027»); also the premiere of an anime season or part or the date of a franchise film known by the month or the year («в январе 2027» in the card and the message, the date line «Январь 2027» in «Позже»; the card shows a film's year only), and the date of an offer of «Входящие» («выйдет в 4 квартале 2027»). Visible in the card and in «Позже» but gives no messages: messages come only about an exact day.
_Avoid_: неточная дата, TBD (that is "date not announced")
In code: `ReleaseDate` without a day (`release_dates`; `label` alone, `phrase` inside a sentence); for an anime premiere `EpisodeTiming.MONTH`/`YEAR` and `Episode.rough`; for a franchise film `FranchiseMovie.aired` and `MovieRecord.aired` (`franchise_movies.aired_timing`).

**Дата вне страны** (date outside the country):
A release date of a game in a region that is not the store country's (for the owner Japan, Australia…; for a country of Asia also Europe or North America). It is not a release for the owner: no message, no piece of the Feed, no effect on the check interval. The card shows it in a line of its own after the platforms («в Японии — 12 марта 2027») when it ends earlier than the platform's own date.
In code: `outside date` (`game_rows.outside_date`, `CardPart.outside_date`).

**Поздний выход** (late release):
A game that came out earlier than yesterday and is told only now («🎮 Hades II вышла на ПК 5 октября»). It is told when its day is not earlier than 30 days before the tracker began following the game (adding or «Вернуть в список», the later one); an older day is IGDB correcting old data, not news.
In code: `late` (payload of «вышла» and «вышла в раннем доступе»), `since` of `game_events.detect_events`.

**Играю здесь** (playing here):
A checkmark at a platform in the game card: a message about the release on this platform will come; the checkmark on PC also decides Steam prices and discounts. At adding it stands on all my platforms where the game exists or is announced; a platform of mine that the game gets later receives it by itself.
In code: `playing` (table `game_platforms`).

**Русский язык** (Russian support):
Whether a game can be played in Russian: «текст» (Russian interface or subtitles), «озвучка» (full Russian voice), both, «нет», or «нет данных» when no source has said anything yet (never shown as «нет»). Official Russian comes from Steam, for a game with no Steam page from IGDB; fan Russian (народный перевод) from ZoG. The bot's card shows both apart in the line «Русский: …», the web card the parts of that line as small tiles («Текст — официально», «Озвучка — народная») with the moment of the latest check at the heading's right; the fan part only for what the official lacks (fan voice beside official text, never fan text beside official text); «(ПК)» when the data is about the PC version only and the owner plays the game elsewhere too. Idea 002, stage 9.1b. Only in Russian (stage 8.2): while the app speaks English the card has no such block and the bot's card no line, «Страница на ZoG» and «Не та игра» change nothing, «Тестовое событие» offers no samples of it, «Недавно» does not show its events, and the change to English withdraws the undelivered messages about it.
_Avoid_: локализация (in messages), русификатор, фанатский перевод
In code: `russian` (what one source says — `Support` with `text` and `voice`, «нет данных» is None; the line — `russian.line`; what IGDB says in the own snapshot — `GameState.russian`; its parts — `Line.segments`; the card — `RussianView`; the events — `game_russian_official`, `game_russian_fan`, the one list `russian_events.TYPES`).

**Народный перевод** (fan translation):
Russian made by fans for a game, from the game's page on ZoG (zoneofgames.ru): its «Русификатор» entries for PC or with no platform named — «текст», «звук» or both; «Українізатор» and patches for Switch or other platforms do not count. Always about the PC version. The card shows it only for what the official Russian lacks («текст — официально; озвучка — народная»), with the link «Страница перевода» to the page. «Страница на ZoG» is the game's page there: found by the name or pasted by the owner; «Не та игра» says the found page is another game. Once a page is set, the web card folds the field under «Изменить страницу ZoG».
_Avoid_: русификатор (in the app's texts), фанатский перевод, патч
In code: `fan` (`russian.FanLook` — the state of the snapshot `zog`; `FOUND`, `OWNER`, `NOT_FOUND`, `REJECTED`), the page `zog page` (`sources/zog_pages`: `addresses`, `matches`, `read_page`, `page_of`), `set_zog_page`, `reject_zog_page` (ticket 9.1b.06).

**Проверка русского языка** (Russian check):
Every 6 hours the tracker asks Steam which languages the games in «Хочу поиграть» and «Играю» have (on any platforms), all in one request, in the US store (a game not sold in a country lists no languages there); a game with no Steam page takes what IGDB said with its dates. Once a week it reads the game's page on ZoG for the fan translation, two games a minute: a page not known yet is found by the game's original name (at most four addresses, taken only when ZoG's name and year match the game); a ZoG failure is not reported, only tried again in 6 hours; a page whose layout cannot be read keeps what it said before. The first check of a game, the check after a Steam page appeared or changed, the first read of a ZoG page and the first check after «Вернуть в список» only record what exists, without messages; later each Russian part that appears (text, voice) comes as a message («🎮 В «Stray» появился русский текст», «🎮 Для «Baldur’s Gate 3» вышла народная русская озвучка» — a fan part only when the official lacks it), Russian that disappears gives none, and a source that says nothing keeps what it said before. «Прошёл» and «Бросил» stop the check and take its undelivered messages out; the card keeps the last line. In English neither Steam nor ZoG is asked; the snapshots and the owner's ZoG pages stay. After more than a day in English the first check of each game only records, like the one after «Вернуть в список»; after a day or less it goes on as before.
In code: `Russian check` (`pollers/game_russian` — the official part; `pollers/game_zog` — the ZoG part; the snapshots of sources `russian_official` and `zog`, what one check saw — `russian.Look`, `russian.FanLook`; which games are checked — `pollers/russian_games.for_russian`; the pause in English — `russian_pause`, the row `russian_pause` of the settings table; the events — `game_russian_official`, `game_russian_fan`).

## Delivery

**Рабочие дни** (work days):
Days when events accumulate until the summary hour (for the owner Sunday to Thursday). On other days events come at once. Until they are chosen in Settings they are those of the country of the launch file's time zone: Sunday to Thursday where the week is so (Israel, Saudi Arabia…), else Monday to Friday.
In code: `workdays` (until chosen — `home_country.home_of`).

**Тестовое событие** (test event):
Only in the bot's chat mode (no app address), a menu button: the owner picks a sample and gets it the way a real event would come, at once, whatever the hour. The last item of the list is the delivery-rules check. The app has none, and in link mode an old button says so.
In code: `test sample` — `TestSample`, `register_test_sample`, `Tracker.test_samples()`; the bot's side `app/bot/test_event_handlers.py`.

**Проверка правил доставки** (delivery check):
An item of the bot's «Тестовое событие», so only in chat mode: the owner picks a moment of the week and sees what the delivery rules would do with an event at that moment (delivered at once, held and played out as a summary, not delivered). The real queue is not touched.
In code: `delivery check` — `DeliveryCheck`, `DELIVERY_CHECKS`, `Tracker.delivery_check` (the one place of the logic; the bot only words its `DeliveryCheckResult`), `Tracker.delivery_check_moment`.

**Тихие часы** (quiet hours):
A span of time when the bot sends nothing; what accumulated comes after it ends (for the owner 21:00 to 7:30).
In code: `quiet hours` — `quiet_from` / `quiet_until`.

## Copies

**Копия базы** (backup):
A file of `data/backups` that holds the whole database at one moment, made with SQLite's online backup. Four, by what made it (its origin, not a «kind»: that word is a title's): the daily copy (the hourly job makes it when the newest daily one is over a day old; 14 newest and one a month for 12 months are kept), the manual copy (the button «Сделать копию сейчас»; 10 newest kept), the copy before an update (before a migration; never deleted) and the copy before a restore (never deleted). The time in its name is UTC with a `Z` (`tracker_db_20261123_132100Z.db`); a name made before 9.1d has no `Z` and is the clock of the container that wrote it. Every copy is shown in the zone chosen in Settings. The folder `data/backups` may lie on another disk (`docker-compose.override.yml`, the NAS).
_Avoid_: бэкап (in messages to the owner), дамп
In code: `backup` — `app/utils/backup.py` (`Copy`, `Copy.origin`, `copies`), the core's `Backups`, `Tracker.backup_block`, `make_backup_now`, `backup_database`; the event `backup_failed`.

**Копия в Google Drive** (drive copy):
An encrypted archive of a copy of the database in the owner's own Google Drive, in the folder «Трекер — копии» (7z with AES-256, the password `BACKUP_PASSWORD`; 30 kept). Off by default: on when `.env` has the owner's Google client and the password (`DriveSettings.setup`), then connected once by «Подключить Google Drive» in Settings on this PC; the connection is the file `data/google_drive_token.json`, outside the database.
_Avoid_: бэкап в облаке, облачная копия
In code: `drive copy` — module `google_drive` (`GoogleDrive`, `DriveSettings`, `DriveFiles`), its sending `drive_copies` (`DriveCopies`: after each daily and manual copy and after the sign-in), the state of the sending `drive_state` (`DriveState`, the file `data/google_drive_state.json`), its texts `drive_rows` and `backup_events` (the reason keys `connection`, `sign_in`, `full`, `down`, `no_copy`, `unknown`), the archive `app/utils/archive.py`, the Google client `app/providers/google_drive.py`; `Tracker.drive_sign_in`, `drive_signed_in`, `drive_sign_out`.

**Пароль копий** (backup password):
The password the archives of the Google Drive copy are encrypted with: `BACKUP_PASSWORD` in `.env`, at least 12 characters. Kept by the owner outside this PC too: without it the copies in Google Drive cannot be opened; a new password holds only for new copies.
_Avoid_: ключ шифрования
In code: `backup_password` (`Settings`), `DriveSettings.password`.

**Восстановление** (restore):
The database replaced as a whole by a copy — one of `data/backups`, a downloaded archive of the Google Drive copy or a `.db` taken out of it — by `restore-bot.ps1`, or by three `docker compose` commands with the asking restore (`docker compose stop`, `docker compose run --rm tracker python -m app.container_start app.utils.restore`, `docker compose up -d`), with the bot stopped (the restore refuses while it runs); the base it replaces is kept first as the copy before a restore. It touches nothing but `tracker.db`. Not «Вернуть в список» of a title (in code `restore_title`).
_Avoid_: откат, импорт
In code: `restore` — `app/utils/restore.py` (`list_copies`, `check`, `apply`, the asking `ask_restore`, the guard `bot_state` with its `BotState` and the owner's word `--bot-stopped` (`STOPPED_WORD`) for a name service that does not answer, the command `RESTORE_COMMAND`), run by `restore-bot.ps1` in a one-off container (`app.container_start app.utils.restore`).

**Выгрузка** (export):
The data of the owner as a file to download from Settings: the CSV list (one line per title, for Excel) and the JSON of everything (titles with seasons, episodes, platforms, prices, the settings and «Входящие»). Download only: there is no import, the data comes back from a copy of the database.
_Avoid_: импорт, дамп
In code: `export` — `Tracker.export_list`, `export_all`, the core's `Exports` (`exports`), `export_all` (the JSON document), `export_rows` (the formats, pure); the addresses `/settings/export.csv`, `/settings/export.json`.

**Переезд** (move):
The app going from the owner's PC to the NAS, done by the NAS project by `docs/nas-move.md`: the whole `data` and `.env` are copied, the app is built and started there by `docker compose`. One instance only: the bot on the PC is stopped first and never started again.
_Avoid_: миграция (that is a change of the database structure), перенос базы
In code: not in code yet (a guide, no module).

**Отчёт о переезде** (move report):
The file `nas-report.md` the NAS project writes at the end of the move (the template is section 10 of `docs/nas-move.md`): the NAS, Docker, folders, `PUID`/`PGID`, the tunnel side, the exact commands, the results of the checks, the problems met; no secret values. The owner brings it here, and stage 7.4 takes it in.
_Avoid_: акт, лог переезда
In code: not in code yet.

**Тестовый бот** (test bot):
After the move, the owner's second Telegram bot with its own token, `.env` and `data` on the PC: sessions check their work on it, while the real bot runs on the NAS and gets only `master` after «ОК» (ADR 0017). Its `data` is a copy without the Google Drive connection.
_Avoid_: второй экземпляр (that is the same bot twice, forbidden), dev-бот
In code: not in code yet (stage 7.4).

**Шаблон** (template):
The app as strangers get it: the public repository `kukilvan/release-tracker`, made from this one (the workshop) by a script that only chooses files, without the working notes, private data and other people's texts (ADR 0029). Whoever runs their own copy is a stranger («чужой человек»), an owner of their own instance.
_Avoid_: релиз (a release is of a title); копия (that is a copy of the database)
In code: `template` (`tools/make_template.py`, the folder `template/`; stage 8.3).

## Interface

**Адрес приложения** (app address):
The address the links of the bot lead to: `APP_URL` in `.env`, the PC's address in the home network with the port or a name with a dot (not `localhost`: Telegram refuses such links); a Cyrillic name is taken as written (`https://трекер.рф`), the bot's links and the browser use its `xn--…` form, Settings shows it as written. With it the bot is in link mode: «Карточка» under a message is a link, a card in the chat has «Открыть в приложении», the menu is «Сводка сейчас» alone. Without it (or with a malformed one) the bot is in chat mode and keeps the cards in the chat, as before. Settings shows the address, or what is wrong with it, under «Адрес приложения» in the section «Приложение и вход»; a malformed one makes the line under the section's name red. The mode is fixed at start.
_Avoid_: URL бота, ссылка на веб
In code: `app_url` (`Settings`, read through `app_url_reading` → `AppUrl` with `address`, `host` and `shown`, `parse_app_url`), `AppLinks` (`app/bot/app_links.py`), `link mode` / `chat mode`.

**Вход** (sign-in):
One browser where the password was typed and that has not been ended: the PC, the phone, the browser of Telegram each count as a device. «Выйти» in the section «Приложение и вход» of Settings ends this one; «Выйти на всех устройствах» beside it ends all of them; 30 days without a request end one by itself. The server keeps them, the last login and the count of wrong passwords in `data/web_login.json` (ADR 0014), with a mark of the password and the key of `data/web_secret`: a change of either ends all sign-ins at start, so the section, which shows the last login and how many are open (the number also under its name), counts only those that still work.
_Avoid_: сессия (in the owner's texts), авторизация
In code: `sign-in` — the store `SignIns` and the cookie middleware `SessionCookies` of `app/web/sessions.py`, the id `sid` in the cookie and the file, the `mark` of the file (`auth.login_mark`); the block `app/web/settings_sign_in.py`. Not the Google Drive sign-in (`drive_sign_in`).

**Меню** (menu):
The list of the six sections on every signed-in page: «Лента» and «Список» as words, «Поиск», «Входящие», «Архив», «Настройки» as icons. On the phone it is the bottom bar (the icons without their words), on the PC the top bar with «Трекер» at the left (the icons with their words). The open section is marked by a pale fill. «Входящие» carries the badge: the red number of the waiting items, «99+» above 99, none at 0.
_Avoid_: навигация, таббар
In code: `menu` (`app/web/menu.py`: `SECTIONS` of `Section`, its `icon` and `badge`, `with_inbox_count`; `templates/menu.html`).

**Плашка** (notice):
The line the app shows after a press («Сохранено», «Добавлено в список. …», «Удалено: «…»», what went wrong): it floats at the top of the page and goes after 5 seconds, at a click anywhere or at a scroll, without moving the page. A press on a name of a title in the card or the «Просмотр» shows its own, «Скопировано: <name>» (or that it did not work), which asks the server nothing. Not a Telegram message, not the Telegram warning (which stands at the top of every page while the bot is not connected), not the farewell of the login page.
_Avoid_: уведомление, тост
In code: `notice` (`pages.notify`, the macro `notice` of `macros.html`, `card_notice`, `feed_notice`; its going asks `/notice-seen` of `frame`); the one of a copy — `#copied` (the macro `copy_notice`, filled by `copy.js`).

**Сведения об ошибке** (error details):
What the page «Не получилось» gives about an unexpected error, for the owner to send to the tracker's project in the Claude app: a code of four characters (`K7Q2`, the same in the log line), when, what was asked, from which page, when the app started, how many such errors since the start, the error, its cause and where in the code it broke — masked like a message to Telegram. «Скопировать сведения» puts it on the clipboard; «Показать текст ошибки» opens it in a window over the whole page. Not the error report of the bot (a Telegram message), not «Не удалось проверить» (a source failure), not the expected sentences (404, «Тайтла нет», a source that did not answer), which have none.
_Avoid_: лог ошибки, отчёт
In code: `fault` (`app/web/faults.py`: `Fault`, `FaultBook`, `describe`; `pages.failed`, the macros `fault_block`, `fault_window`; `static/copy.js`, ADR 0020; `/error-check` of `frame`).

**Сообщение о входе** (login report):
The Telegram message about a sign-in or a lock: «🔐 Вход в приложение: Android, Chrome, сегодня в 14:32, адрес …» for every right password, «⚠️ Вход в приложение закрыт на 15 минут: 5 неверных паролей подряд…» for the wrong try that begins a lock. Both are sent at once, whatever the delivery rules, and never wait for Telegram; one that failed to send goes at the next delivery pass, whatever the rules (quiet hours, a working morning), as a message of its own and never in a summary, and never expires (KI-73). The address is named only when it is a public one. It has a sample in «Тестовое событие» («Вход в приложение»). The device is in words (`Android, Chrome`), never the raw `User-Agent`.
_Avoid_: уведомление о входе, алерт
In code: the events `web_login` and `web_login_locked` (`WEB_LOGIN`, `WEB_LOGIN_LOCKED`; no title, so the Feed never shows them), the texts `app/tracker/login_events.py`, the record `Tracker.record_login_report` (`login_reports`), the web side `LoginReporter` (`app/web/login_report.py`), the device words `app/web/devices.py`.

**Лента** (feed):
The main screen of the app: what comes out in the next days and what came out recently, by dates. Blocks, in this order: «Недавно» — events of 7 days, «Скоро» — the next 14 days by day, «Позже» — what comes out after them. Each block folds and unfolds by a press on its heading; each device (each browser) opens the Лента as it left it, at first with «Скоро» open and the other two folded, and the answer to a press in «Недавно» keeps it open. «Позже» stands under date lines of what is known: a month («Январь» «2027», the exact days of that month in it, each with its day «9 янв»), a quarter («1 квартал» «2027») or a year («2027 год»). Each row is a card: the title's name and one line under it — what comes out, or in «Недавно» the event line, the first line of the bot's message without the kind's icon and the title's name («Вышла серия 5 из 10»); the hour at the right. «Недавно» also shows what came out in those days before adding or while the title was in the archive (rows from the schedule: the event line ends with the grey reason, «Сезон 2, серия 3 · вышла до добавления в список» / «…, пока тайтл был в архиве», no hour, no buttons), unless an event already tells it.
_Avoid_: дашборд, календарь; «часть» for a block (`part` is a part of a season)
In code: `feed`; blocks — `upcoming` («Скоро»), `later` («Позже»), `recent` («Недавно»), the fold box `fold`, the memory of a device — the cookie `feed_blocks`; a group of «Позже» — `LaterGroup` (`feed_rows.later_groups`), the approximate date of a row — `rough`; the event line — `event` (`RecentRow.event`, `feed_rows.event_line`); rows from the schedule — `feed_released`.

**Карточка** (card):
A title's page in the app (in the bot — a message) with details, seasons and buttons. On the web: the back bar at the top, «‹» with the word of the page it leads back to («‹ Лента», «‹ Список», «‹ Архив», «‹ Поиск», «‹ Входящие»: the page the card was opened from, with its filters, else the Список, or the Архив for a title there) or, for a card opened from another card, with the name of that card («‹ Ведьмак 3», a long one cut with «…»; a card reached by such a «‹» leads to the page the way began from, so two cards never lead to each other in a circle), and the menu «⋯» at the right («Открыть в TMDb / Shikimori / IGDB» — the title's page at its own source, for a game the address IGDB gave — and «Удалить» with its question); under it the head card with the blurred cover of the poster (a press on the large poster opens it on the whole screen), the name and the original name (a press copies it), the status pill, the score, the description (a long one folded with «Ещё») and the row «Трейлер», for a game that is out also «Обзоры»; each part a card of its own with its colour mark («Сезоны», «Выход», a game's «Платформы» — its links to the stores, where the link to Steam reads «В желаемое Steam» for a game that can be wished, and «✓ В вишлисте Steam» under them for a game of the wishlist —, «Русский язык», «Steam», «Дополнения», «Продолжения» — a name in the last two leads to the card of the title or, when it is not in the list, to its «Просмотр»; a row of an anime's «Фильмы франшизы» says «✓ В списке · <status>» and leads to the card of the film, else it opens the Поиск of films with its name), the moment of a block's last check small at its heading's right; the status buttons in the last card, the step forward filled.
In code: `card` (`app/web/card.py`, `card_blocks.py`; `templates/card.html` — the back bar, `card_body.html` — `#card`); the back bar `back-bar`, `BackLink` of `app/web/way_back.py` (`of_card`; the card it was opened from — `card=` in the address, the last section — `card_section` of the session); a film of the franchise known in the list — the pure `franchise_films` (the same name, the years at most one apart), `MovieLine.title_id` and `status`; the menu `card-menu` and the question `delete-question` (HTML popovers); the page at the source `source_link` from `TitleCard.source` (`SourceRef`; IGDB's own address — `GameState.igdb_url`); the row of the videos `video-links` from `TitleCard.videos` (`CardVideos`); a season row's pieces `season_parts`; the main button `Action.main`.

**Страница Списка** (list page):
The web page of the Список: the heading «Список» with «⋯» at its right (seen on the PC too; its menu holds «Выбрать и удалить несколько», which opens the mode of choosing); the search card — the field «Название», «Найти» and the filter icon, which opens and closes the panel of filters on the phone (on the PC the panel is always shown), the line of the chosen —; then one card of rows, each the poster, the name in bold and «год · статус» under it, at the right the date pill of the next release («Ближайший выход»), the score and the deal (the green «−45 %» of a Steam discount going). The page asks the core once and counts the filters from those rows.
_Avoid_: «Показано N тайтлов» (gone), «Удалить несколько» (now in «⋯»)
In code: `app/web/title_list.py`, `list_filters.py`; `templates/title_list.html`, `title_list_results.html`, `search_card.html` (shared with the Архив); the box of the panel `list-filters-open`, the menu `list-menu`, the mode of choosing `select=1`; the line under the name `Row.line`, the date pill `pill when` (`Row.when`, grey `rough`), the deal `deal` (`TitleSummary.mark`).

**Поиск** (search):
The app screen where the owner looks for a movie, series, anime or game in the sources and adds it to the list. The search card holds the field «Название» with «Найти» and, under it, the segments «Фильмы · Сериалы · Аниме · Игры» (a press asks at once; the kind of the last search is remembered) with the kind's note under them. Under the card, one card of rows: the poster, the name in bold, under it «<original> · <year>» or «… · выйдет 18 дек 2026» of a release still to come, a game's platforms, and «✓ В списке · <status>» for a title in the list; or a hint card («Наберите название…», nothing found, a source that failed). A row of a title in the list is the link to its card («›» at its right); any other row is the link to its «Просмотр». «+» («Добавить») at a row adds without leaving the page: the row gets its «✓ В списке» and the notice comes. «×» («Убрать») stands at a row this browser added (here or from a variant of «Входящие») less than an hour ago and deletes that title in one press, without a question (an undo of a mistaken add; any other title is deleted in its card). Opened by «Найти» of an inbox item, the search card says «Из «Входящих»: добавленный тайтл уберёт эту запись. Тайтл уже в списке — «Это оно» уберёт её.»: adding a title removes that item (the `inbox` parameter of the address), and a row of a title in the list has «Это оно», which removes the item; «×» after such an add takes the title out of the list and, within the hour, brings the item back («Запись снова во «Входящих»»). Opened from a card (a film of «Фильмы франшизы» that is not in the list), it has the back bar with the name of that card above the heading (the `card` parameter of the address), which stays through typing, a change of the kind, «+», «×» and a «Просмотр»; opened from the menu it has no back bar.
_Avoid_: добавление (as a section); «Убрать» of «Входящие» (that one removes an item)
In code: `search`. The page `app/web/search.py`; `templates/search.html`, `suggestions.html`, `search_answer.html`; the macros `suggestion_row`, `suggestion_side`; the segments `segments`; a row `search.Row` with its side `Side` (`add` «+», `remove` «×», `open` «›», `this_one` «Это оно»); the memory of the adds `search_added` in the session (`app/web/recent_adds.py`, shared with «Входящие»); «Убрать» `search_remove`; the card it was opened from — `Forms.card`; the words of a release ahead `Suggestion.ahead` (`moment_words.release_ahead`), the status `Suggestion.status`.

**Просмотр** (look):
The page of a suggestion of the Поиск, or of a name in «Продолжения» and «Дополнения» of a card, that is not in the list yet: what its source knows of it now, before adding. Laid out like a card with nothing that needs the list: the back bar «‹ Поиск» to the same suggestions, the head card with the blurred cover, the name, «<original> · <year>» (a press on either name copies it; the year is never copied) and the genres, with the poster that opens on the whole screen as in a card, the description (folded with «Ещё») with «Открыть в TMDb / Shikimori / IGDB» under it, then «Выход» (a film's two dates; a series' or an anime's count of seasons with its state, the next episode or the start of the last season) or a game's «Платформы» (every platform of the tracker it is on, with the card's words), and «Добавить в список», which adds and goes back to the Поиск. Opened from a variant of «Входящие», its back bar is «‹ Входящие», and it adds and goes back to the unfolded entry, which stays. Opened from a card, its back bar has the name of that card, and it adds and goes back to the card. The look of a title already in the list is its card; nothing of a look is stored.
_Avoid_: предпросмотр, карточка (a card is a title in the list)
In code: `search_preview` (`app/web/search_preview.py`, `templates/search_preview.html`); the core `Tracker.preview` (`previews`) and `Tracker.known_title`; what it holds `TitlePreview`, the kind's part `PreviewPart` from `Poller.preview_part` (words in `preview_parts`); the add form's `from=preview`; from «Входящие» — `inbox` and `variant` in the address, the form goes to `inbox_add`; from a card — `card` in the address and in the form.

**Постер на весь экран** (full-screen poster):
The window over the whole page with the title's poster in the largest size its source has, on a dark background, with a cross; a press on the large poster of the card or of the «Просмотр» opens it, the cross, a press anywhere or Esc closes it. Not the picture of a post.
_Avoid_: галерея, просмотр постера («Просмотр» is a page)
In code: `full-poster` — the window (`macros.full_poster`, the button `macros.poster_button`), the size `posters.FULL_SIZE`.

**Маленький постер** (small poster):
The poster of an anime as the pages show it, in a row and on a card: the app loads the original from Shikimori itself, shrinks it, keeps the last 400 in memory and gives it to the browser with leave to keep it for a year. The posters of TMDb and IGDB come small from their sites; the full-screen poster and the posters of the bot are the originals, from Shikimori.
_Avoid_: миниатюра, превью
In code: `small poster` (`SmallPosters` and the address `/poster/<width>/<entry>/<file>` of `app/web/small_posters.py`; which picture gets it — `posters.picture_address` of the web; the loading — `ShikimoriPictures`).

**Приложение со значка** (app from the icon):
The tracker opened from its icon on the home screen of the phone or the PC (installed from the browser; on the owner's iPhone through Yandex Browser, on Safari's engine), in a window of its own without the browser's bar. Not the tracker in an ordinary browser tab. In it an outside link opens in the phone's in-app tab, which the app closes when the owner comes back (idea 010, ADR 0024).
_Avoid_: PWA (in the owner's texts), ярлык
In code: `standalone` (`display-mode: standalone`, `navigator.standalone`; the manifest `app/web/static/manifest.webmanifest`; `static/outside.js` asks both signs at each press).

**Внешняя ссылка** (outside link):
A link of the web to another site: the stores under «Платформы», «Страница перевода», «Открыть в TMDb / Shikimori / IGDB», the picture of a video post and «Пост ↗», «Трейлер» and «Обзоры». It opens in a new tab with `rel="noopener"`; in the app from the icon the page it opened is closed when the owner comes back (idea 010, stage 9.2e). It holds the address of the site itself, never one of ours that redirects: that leaves an empty page on the iPhone (KI-108). The link to the Steam program on the PC (`steam://`, beside the link to the Steam store) is not one: it opens no tab and has no mark.
_Avoid_: внешний URL
In code: `outside` — the links with `target="_blank"` and the mark `data-outside` in `app/web/templates/`; `static/outside.js` (ADR 0024) keeps the window of each it opened and closes it on the owner's return, except the links `data-outside="app"` — the stores, YouTube and the posts of Telegram, which the apps of the phone take.

**Входящие** (inbox):
An app tab with what the owner sent to the bot (a forwarded post, a name, an album, a forward with its comment) and the bot could not resolve: found nothing, got no answer, a post without text, the source did not answer, none of the variants chosen. The entries stand under the date lines of the days they came («Сегодня», «Вчера», «Среда», «3 ноября»), newest first, each folded to one row: the «Картинка поста», without one the icon of its kind (the envelope without a kind), the beginning of the post, under it the kind, what was found («3 варианта», «2 названия», «добавлено 1» or the reason) and the hour. A press unfolds it: the text (three lines and «Ещё»), under it the picture of the post, «Нашёл в посте» — the variants as rows of the Поиск, each leading to its «Просмотр» or its card, with «+», «×» for a title this browser added less than an hour ago, or «›» —, «Похоже на название» — up to 8 names its text looks like it names, with a kind and without, each a link to the search —, then «Найти», «Убрать» and «Пост ↗». The address of the page remembers the entry unfolded last, so «‹ Входящие» of a card or a look comes back to it. An entry leaves the tab when its title is added on the search page opened from it or the owner removes it («Убрать», which reads «Готово» while a title added from its variants is in the list — the add alone keeps it). In the place of a removed entry stands «Запись убрана» with «Вернуть» for 30 seconds; the tracker itself keeps the entry for an hour, seen nowhere, then deletes it. One entry is an **inbox item** («запись Входящих»). A waiting item from which a variant was added leaves by «Готово» or, silently, by its 12 hours or a new post; it never reaches the tab. Every entry that leaves is kept in the «Память выбора».
_Avoid_: очередь (that is the delivery queue), черновики
In code: `inbox`; an entry — `inbox item` (table `inbox_items`, `InboxRecord`; what the core hands out — `InboxEntry`; the message it is made of — `IncomingMessage`; what the bot says next about it — `InboxReply`). Its states (`InboxState`): `waiting` «ждёт ответа» (the question «Что это?» or the list of variants waits in the chat; at most one), `inbox` (in the tab) and `removed` (closed: no reader sees it, `closed_at` says when, deleted an hour later). The answer to its pause — the question or the list — is marked (`answered_at`): a waiting item a restart left without it gets the question after the start too, in the owner's chat. Its reasons (`InboxReason`): `not_found` «не нашёл», `no_answer` «без ответа», `no_text` «нет текста», `source_failed` «источник не ответил», `not_connected` «игры не подключены», `not_chosen` «не выбрано» («Ничего из этого» in the list). Every end of an item is `inbox_choices.close`; «Вернуть» — `restore_inbox_item` (`inbox_restore`). The tab: `app/web/inbox.py`, `templates/inbox.html`, `inbox_item.html`; the fold `fold` (`inbox_fold`, `?open=`), «+» `inbox_add`, «×» `inbox_take_back`, the names `InboxEntry.names`, a row `search.Row`.

**Картинка поста** (post picture):
The photo of a post in «Входящие», or one frame of its video: small at the left of the folded entry, whole under the text of the unfolded one. A frame has «▶», and a press on it opens the post in Telegram; without a public address it is no link and says «видео». The bot loads it beside its answers, which never wait for it; an album has the first one loaded. A load that failed leaves the entry without a picture, and so are the entries from before 2026-12-12. It goes with its entry, comes back with «Вернуть», is in the copies of the database and not in the «Экспорт», and is shown only behind the sign-in.
_Avoid_: постер, обложка (those are a title's), миниатюра (for the picture itself)
In code: `picture` (table `inbox_pictures`, `InboxPictureRecord`; the module `inbox_pictures`; the sizes and `video` — `InboxPicture`, `InboxEntry.picture`; the content — `Tracker.keep_inbox_picture`, `inbox_picture`; the file the bot takes — `inbox_message.picture_of`; the address `/inbox/<id>/picture`, `inbox_picture`).

**Память выбора** (choice memory):
What the tracker keeps of every closed entry of «Входящие»: the post, the names the rules found in it, its variants, how it ended (a title added, «Это оно», «Убрать», «Не сохранять») and the titles taken, with what was searched. It is there for the later learning from the owner's choices (idea 004); nothing reads it yet and no page shows it. At most 2,000 entries, the oldest go. It is in the copies of the database and not in the «Экспорт»; «Вернуть» takes its row back.
_Avoid_: история, журнал
In code: `inbox choice` (table `inbox_choices`, `InboxChoice`; the module `inbox_choices`; the ending — `InboxEnding`: `added`, `this_one`, `removed`, `not_saved`; the titles taken — `chosen`).

**Кандидат** (candidate):
A name the rules pick from what the owner sent to the bot (a name message, a Latin run, a quote, a bold piece, a hashtag, the slug of a link, a capitalised Russian name in the middle of a sentence…), with a weight; the most likely ones are searched in the source of the kind. A bold piece is a name as a whole when it has at most six words and no shorter name inside; any other is split, and the names inside it gain weight. Never a candidate: a name with no capital and no digit (but a name message, a slug and the first line taken when nothing else is), a platform, a shop, a service, a tech word, an engine, an event or a studio of the fixed lists. The subject of a plural verb («Team Cherry показали») loses weight. Before the search the companies of IGDB are asked about: a name of a company with at least 20 games is dropped, one with 1–19 («Facepunch Studios») keeps a quarter of its weight — but never the first candidate («Rust Games» is a studio, «Rust» at the head of a post the game). The candidates of at least a third of the first one's weight are searched, at most four: each in its «Нормальная форма», then as written; a candidate keeps its written form, and «Найти» searches the first one in its normal form. An English post (at most a tenth of its letters Cyrillic, three English service words or more) has rules of its own: a run of capitalised words is a name, but not the common words that open a sentence or stand in a headline, nor the owner, the season and the edition at its ends («Christopher Nolan's The Odyssey»). TMDb is asked in the language of the post; the variants are shown in the language of now.
_Avoid_: вариант
In code: `candidate` (`Candidate` of `candidate_pool`, picked by `candidates`; the rules — `candidates_russian`, `candidates_english`; the lists — `candidate_words`; the links of an item — `candidate_links`; the language of the search — `language_of`); the companies — `companies` (`IgdbGameSource.companies`, `sources/igdb_companies`).

**Нормальная форма** (normal form):
A Russian name in the nominative, as a source searches it: «Ведьмака 4» → «Ведьмак 4», «Гарри Поттеру» → «Гарри Поттер», «Ходячих мертвецов» → «Ходячие мертвецы» (the plural stays plural). Only the head of a name changes — its adjectives and nouns of one case; the words after it stay. An offline dictionary gives it (ADR 0019), and it may be wrong (KI-98).
_Avoid_: лемма, начальная форма
In code: `normal form` (`name_forms.normal`).

**Предложение** (offer):
A record of a source the bot shows for an inbox item in one list «Нашёл в посте:» (up to 5; «Нашёл:» for a name message, «Возможно, вы имели в виду:» when all come from a corrected typo), with a button each; the owner may add several, «Готово» ends the item, «Ничего из этого» moves it to «Входящие». The owner calls it «вариант». Its date is as precise as the source knows it: «выйдет 12 февраля 2027», «выйдет в 4 квартале 2027», «выйдет в 2028», the year once out. Not a search suggestion of the web or of a source.
_Avoid_: подсказка, результат поиска
In code: `offer` (`Offer` of `offer_cards`, `added` once added from its item; the searches — `offers`, which records and in which order — `offer_ranking`; the list the bot and the tab show — `VariantList` of `VariantRow`, the bot's side `app/bot/inbox_list.py`); a search suggestion is `Suggestion`. Not the «Следить» of an announcement (`FollowOffer`, `offers_follow_ups` — «Продолжение»): there `offer` is part of a longer name, never alone.

**Настройки** (settings):
The app screen with the owner's rules (time zone, work days, summary hour, quiet hours, season-part threshold — the break in weeks after which a series season is split into parts; my platforms; store country); stored in the database. Under a card of this minute (when the new comes, the titles and the check of the sources, the bot) stand five sections («раздел»): «Сообщения», «Игры», «Сериалы», «Копии и выгрузка», «Приложение и вход» — cards that fold, all folded at every opening, with what is chosen now written under the name. There is no button «Сохранить»: every change is saved at once, together with its group of fields (the days; the three hours; the zone; the platforms; the country; the break), and touches no other group. Not the `.env` file — that is the launch settings (`Settings` in `app/config.py`).
_Avoid_: конфиг
In code: `settings`. A section — `section` (`app/web/settings_sections.py`), a group of fields — `GROUPS` in `app/web/settings.py`, what one change sent — `SettingsChange`.

**Язык** (language):
The language the app and the bot speak, one for the whole instance: Russian or English. Chosen in Настройки → «Приложение и вход» («Язык · Language»), else `APP_LANGUAGE` of `.env`, else Russian; the scripts and the restore go by `.env` alone. The titles follow it («Перевод тайтлов»). It is not «Русский язык» of a game. The English words: `docs/english-texts.md`. Stage 8.1.
_Avoid_: локализация, перевод (of the interface)
In code: `language` (`app/language.py`: `Language`, `current`; a text in both languages — `say`, a constant one — `Phrase`, a number with its English noun — `counted`; ADR 0027). The choice — the group `language` of Settings (`check_language`), after which the bot sends its new menu and one silent message (`app/bot/language_notice.py`). What a change does in the write session of the save — `Translation.change`.

**Перевод тайтлов** (translation):
After a change of the «Язык» the names, descriptions, genres and posters of all titles, the archive included, come in the new language: those stored from before at once, the others by themselves within minutes, asked of their sources. A text the source does not have stays as it was. Statuses, scores and dates do not change and no message comes. Under «Язык · Language» Settings count what is done. Stage 8.2. By itself, without a change, the same work asks TMDb again for the texts and posters of films and series, the archive included, five months after it gave them, in each language they are stored in: TMDb lets nobody keep them longer than six. Nothing says so but the new text or poster itself (stage 8.3).
_Avoid_: локализация; «перевод» alone (that is the «Народный перевод» of a game)
In code: `translation` (the module `translation`: `change` in the save, the pass, its block in Settings — `TranslationBlock`; what a source is asked and answers — `TextsAsk`, `TextsAnswer`); the texts of a title in one language — `title texts` (table `title_texts`, the module `title_texts`; the language of the columns — `titles.language`; ADR 0028). The texts asked again — `renewal` (`title_texts.asked_at`, `title_texts.old`, `TEXTS_RENEWED_AFTER` of a source).

**Мои платформы** (my platforms):
Checkmarks of platforms in Settings (default PC and PlayStation 5; at least one). The game card shows only them; release events, the Feed and prices count only them — and the checkmarks «играю здесь» of the game itself.
_Avoid_: все платформы
In code: `my platforms` (setting `my_platforms`).

**Страна магазинов** (store country):
The country of the owner's Steam and PlayStation accounts, one of the 45 Steam has prices for. Until it is chosen in Settings it is the country of the time zone of the launch file (`BOT_TIMEZONE`; no zone, or a country that is not among the 45 — the United States); a zone chosen in Settings does not move it. It picks the region of a game's release dates, the store in the PlayStation Store link and the Steam prices (their currency). The link to the Meta store is the same in every country: the store picks the language and the currency itself.
In code: `store country` (setting `store_country`, table `STORE_COUNTRIES`, the country until one is chosen — `home_country.home_of`).
