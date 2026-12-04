"""The word lists of the candidate rules (pure): kind words, name markers, the names that are never a title, the common
capitalised words, the counting and the joining words.

The kind words name a kind of work, the markers mark a name that is not the work's (a studio, a shop, a «like»
comparison); a common word («Вы», a month, «Новый») is no name in the middle of a sentence; a number before a counting
word counts something and is no part of a name.

`candidates` builds its patterns and its stop keys from them; a list grows here, the rules do not change.
"""

KIND_WORDS = (
    r"игр[аыуе]|гр[аиу]|сериал[аеу]?|серіал[уі]?|аниме|аніме|фильм[аеу]?|фільм[уі]?|мультфильм\w*|"
    r"экранизаци[яию]|екранізаці[яїю]|ремастер|ремейк|дорам[аыу]|экшн|экшен|лайфсим|симулятор|приключени[ея]"
)
# the serial «серии» after «известн… по» is not part of the marker: a name after it keeps its weight
MARKERS = (
    r"смес\w*|как в|как у|вроде|наподобие|аналог\w*|в духе|похож\w*|наследник\w*|наступник\w*|преемник\w*|"
    r"известн\w* по|відом\w* за|вытеснив|помимо|кроме|после|на основе|по мотивам|от|від|from|студи\w*|студі\w*|"
    r"компани\w*|компані\w*|издател\w*|видав\w*|разработчик\w*|розробник\w*|выходцами из|из|магазин\w*|фестивал\w*"
)

STOP_NAMES = (
    "Steam", "PC", "ПК", "PS4", "PS5", "PlayStation", "Xbox", "Xbox One", "Xbox Series", "Xbox Series X|S", "Nintendo",
    "Nintendo Switch", "Nintendo Switch 2", "Switch", "Switch 2", "Quest", "Meta", "Meta Horizon", "Netflix", "HBO",
    "Apple TV+", "Disney+", "Amazon Prime Video", "YouTube", "Twitch", "Telegram", "IGN", "Metacritic", "Opencritic",
    "VR", "AR", "XR", "NPC", "AI", "DLC", "RU", "EU", "US", "UA", "Hard", "Easy", "Normal", "MAPPA", "A24", "Sony",
    "Microsoft", "Epic Games Store", "GOG", "itch.io",
    # what IGDB does not know as a company (7.3 of 9.1d): services, shops, events, sites
    "Crunchyroll", "Kinopoisk", "Кинопоиск", "Okko", "Иви", "Wink", "Amediateka", "Prime Video", "Apple TV", "Hulu",
    "Paramount+", "Game Pass", "PS Plus", "Gamescom", "The Game Awards", "Summer Game Fest", "State of Play",
    "Nintendo Direct", "Reddit", "VK", "Kotaku", "Polygon", "Eurogamer", "GameSpot", "StopGame", "Игромания", "DTF",
    # engines and tech (2.6 of 9.2b); any name whose last word is «Engine» is dropped by a rule of `candidates`
    "Unity", "Unreal", "Unreal Engine", "Vulkan", "DirectX", "OpenGL", "FPS", "RTX", "DLSS", "FSR", "XeSS", "HDR", "VRR",
    "4K", "8K", "QHD", "Ray Tracing", "PvP", "PvE", "PvPvE", "MMO", "RPG", "JRPG", "ARPG", "CRPG", "MMORPG", "RTS",
    "MOBA", "AAA", "OST", "UI", "UX", "HD", "Early Access", "Steam Deck", "Next Fest",
    # events
    "TGA", "E3",
    # studios and publishers posts name without a company word, and the spellings IGDB does not know
    "CD Projekt", "CD Projekt RED", "CD Project", "CD Project RED", "Ubisoft", "EA", "Valve", "Bethesda", "Capcom",
    "Square Enix", "Bandai Namco", "Sega", "Konami", "Warner Bros", "Riot", "Blizzard", "Activision",
)

# stems of the words a number counts («Hades: 2 дня», «Elden Ring: 10 из 10»): as a regular expression, any ending; the
# words of an episode, a season and a part are a rule of `candidates` of their own
COUNT_WORDS = (
    r"(?:день|дн|час|минут|секунд|недел|месяц|год|лет|раз|мест|млн|миллион|тыс|процент|балл|очк|игрок|копи|штук|рубл|"
    r"доллар|евро)\w*|из\b|%"
)

# the small words that stand inside a name
JOINING_WORDS = (
    "of", "the", "and", "a", "an", "in", "on", "at", "to", "for", "vs", "de", "la", "no", "и", "в", "на", "с", "из", "или",
)

NOT_VERBS = r"или|если"  # they end like a plural verb («Hades или Diablo») and take nothing from the name before them

# the capitalised Russian words that are no name in the middle of a sentence (7.1 of 9.1d): such a word ends a run
COMMON_WORDS = (
    "Вы", "Вас", "Вам", "Вами", "Ваш", "Ваша", "Ваше", "Ваши", "Вашего", "Вашей", "Вашу", "Вашим", "Ваших",
    "Бог", "Бога", "Богу", "Господь", "Господи", "Боже", "Интернет", "Интернете", "Новый", "Рождество", "Рождества",
    "Пасха", "Хэллоуин",
    "Январь", "Января", "Февраль", "Февраля", "Март", "Марта", "Апрель", "Апреля", "Май", "Мая", "Июнь", "Июня",
    "Июль", "Июля", "Август", "Августа", "Сентябрь", "Сентября", "Октябрь", "Октября", "Ноябрь", "Ноября",
    "Декабрь", "Декабря",
    "Понедельник", "Понедельника", "Вторник", "Вторника", "Среда", "Среды", "Четверг", "Четверга", "Пятница",
    "Пятницы", "Суббота", "Субботы", "Воскресенье", "Воскресенья",
)
