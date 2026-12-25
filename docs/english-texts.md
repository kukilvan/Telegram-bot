# English texts of the app

How the app speaks English. Every ticket that writes an English text reads this file; a word missing here is added by the ticket that needs it. The Russian words and their meaning: `CONTEXT.md`.

## Style

- American spelling («canceled», «favorite»). Sentence case everywhere: «Quiet hours», not «Quiet Hours».
- The app speaks to one person: «you»; the bot says «I». Short sentences, no «please», no exclamation marks.
- A whole phrase is written in English, never glued from translated words. The order of its parts may differ from the Russian.
- Names of titles stand in “ ”. A dash is « — », a list ends with «and» without a comma before it («PC, PS5 and Switch 2»).
- Numbers: «1 title», «5 titles» (`language.counted`), «40% off», «−30%» (no space).
- Dates: the day first, the month as a word: «15 December 2026», «15 Dec 2026», «Fri, 15 Jan», «January 2027», «Q1 2027», «2020s». Hours of 24: «today at 14:05», «yesterday at 23:10», «4 November at 07:58», «Mon, 12 Oct at 18:00». Without a day: «in January 2027», «in Q4 2026», «in 2027».
- An unknown count stays «?». «Not announced» is said of the date: «date not announced».
- After a name in an event message comes « — » or «: », then a phrase that also reads alone with a capital letter: the Feed cuts the name off («🎮 Hades II: out on PC» → «Out on PC»).
- Names of buttons in a sentence stand in “ ” exactly as on the button.

## Words

| Russian | English |
|---|---|
| Трекер релизов · Трекер | Release tracker · Tracker |
| Лента · Недавно · Скоро · Позже | Feed · Recent · Soon · Later |
| Список · Поиск · Входящие · Архив · Настройки | List · Search · Inbox · Archive · Settings |
| тайтл | title |
| Фильм · Сериал · Аниме · Игра | Film · Series · Anime · Game (plural: Films · Series · Anime · Games) |
| Хочу посмотреть · Хочу поиграть · Хочу | Want to watch · Want to play · Want |
| Смотрю · Играю · Смотрю, играю | Watching · Playing · Watching, playing |
| Жду новый сезон · Досмотреть | Waiting for a new season · To finish |
| Посмотрел · Прошёл · Бросил | Watched · Completed · Dropped |
| Начал играть · Вернуть в список | Started playing · Back to the list |
| Карточка · Просмотр | Card · Preview |
| Следить · Удалить · Убрать · Отмена · Готово | Follow · Delete · Remove · Cancel · Done |
| Добавить в список · В списке · Это оно | Add to the list · In the list · This is it |
| Найти · Найти снова · Ещё | Find · Find again · More |
| Трейлер · Обзоры | Trailer · Reviews |
| Сезон 2, часть 1 · серия 5 | Season 2, part 1 · episode 5 |
| Продолжение · Дополнение · серия игр | sequel · expansion · series of games |
| выйдет 18 дек · выйдет в 1 кв. 2027 | coming 18 Dec · coming in Q1 2027 |
| … ещё не вышел — отметить можно после выхода | The film is not out yet — it can be marked after the release |
| Премьера в кино · Цифровой релиз | In cinemas · Digital release |
| ранний доступ · играю здесь | early access · I play here |
| Оценка · средняя по сезонам | Score · average of the seasons |
| Жанр · Тип · Статус · Год · Выход | Genre · Type · Status · Year · Release |
| По дате · По алфавиту · Сначала новые · По выходу | By date · A–Z · Newest first · By release |
| Скидка · бандл · издание | discount · bundle · edition |
| Вишлист Steam · В желаемое Steam · В вишлисте Steam | Steam wishlist · Add to Steam wishlist · On the Steam wishlist |
| Куплено в Steam · Библиотека Steam · Профиль Steam | Owned on Steam · Steam library · Steam profile |
| Сводка · Сводка сейчас | Summary · Summary now |
| Рабочие дни · Выходной · Тихие часы | Work days · Day off · Quiet hours |
| Мои платформы · Страна магазинов | My platforms · Store country |
| Копия · Копия в Google Drive · Восстановление · Выгрузка | Backup · Google Drive backup · Restore · Export |
| Вход · Войти · Выйти · Выйти на всех устройствах | Sign-in · Sign in · Sign out · Sign out on all devices |
| Сведения об ошибке · журнал | Error details · log |
| Русский язык · народный перевод | Russian · fan translation |
| Тестовое событие | Test event |
| ПК | PC |

Never translated: names of services (TMDb, IGDB, Shikimori, AniList, Steam, ZoG), names in `.env`, commands, addresses, the folder «Трекер — копии» in Google Drive.
