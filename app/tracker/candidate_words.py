"""The word lists of the candidate rules (pure): kind words, name markers, the names that are never a title, the common
capitalised words and the counting words.

The kind words name a kind of work, the markers mark a name that is not the work's (a studio, a shop, a «like»
comparison); a common word («Вы», a month, «Новый») is no name in the middle of a sentence; a number before a counting
word counts something and is no part of a name.

The names that are never a title serve every post; the lists of an English one (`ENGLISH_…`, 8.2 and 8.3 of 8.2) stand
at the end: its service words tell it from others, its common words are no name at the start of a sentence and in a
headline.

The modules of the rules build their patterns from them; a list grows here, the rules do not change.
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


# --- an English post: `|` joins regular expressions, a set holds words in lower case ------------------------------------

ENGLISH_SERVICE_WORDS = frozenset("""
    the a an is are was were be been has have had will of for to in on and or but with by from it its this that as at
    you we they he she not if after about into just now
""".split())
# the words that join a name or a headline: they are not counted when the capitals of a line are
ENGLISH_JOINING_WORDS = frozenset("""
    of the in a an and to for on at with by from or as vs but
""".split())
ENGLISH_COMMON_WORDS = frozenset("""
    a an the this that these those it's its he he's she she's we're we've they they're you you're your our his their
    here here's there there's and but or so if when while where who why how what what's which as at by for from in like
    of on to with after before during since about despite according both some many most more not yes also now then even
    yet ever never maybe meanwhile however
    is isn't are was were be been has have had will won't can can't could would should might do does don't did didn't
    get gets getting got let let's look looks watch check see play read meet join says said coming comes returns return
    returning arrives arriving launches launching launched drops dropped releases released releasing reveals revealed
    announces announced announcing confirms confirmed renewed cancelled canceled delayed starts starting started begins
    filming starring directed written produced based featuring introducing crosses hits leaves adds sets sold sells
    wins becomes reaches ends joins debuts teases shows
    new first second third next latest official officially finally exclusive news update updated rumor rumour report
    reportedly review reviews interview trailer teaser gameplay clip footage poster key visual visuals image images
    photos screenshots release date dates premiere premieres season seasons episode episodes expansion dlc demo patch
    sequel prequel spinoff spin-off adaptation series show anime cast director creator creators developer developers
    studio stars fans players viewers critics everything everyone full free out available today tonight tomorrow
    yesterday soon later early access live best huge production story tickets pre-orders preorders preorder pre-order
    sales sale million billion copies theaters cinemas streaming existing choices congratulations sorry thanks please
    remember animation music voice goty ceo uk tv alert alerts deal deals giveaway weekend
""".split())
# a name of several words may begin with them («Game of Thrones», «Breaking Bad», «Final Fantasy»), alone they are none
ENGLISH_LONE_WORDS = frozenset("""
    game games movie film steam breaking final star it we my her no one two three only once just still all every
    another top big good great until into over
""".split())
ENGLISH_DATE_WORDS = frozenset("""
    january february march april may june july august september october november december jan feb mar apr jun jul aug
    sep sept oct nov dec monday tuesday wednesday thursday friday saturday sunday
""".split())
ENGLISH_KIND_WORDS = r"video ?game|game|movie|film|series|show|anime|sitcom|miniseries|musical|drama|shooter|roguelike|rpg"
# «season 3 of», «the trailer for»: what follows is the name of the work
ENGLISH_KIND_PHRASES = (
    r"(?:seasons?|episodes?|part|chapter)(?: \w+)? of|"
    r"(?:trailer|teaser|expansion|dlc|adaptation|remake|remaster|spin-?off|finale|premiere|demo) (?:of|for)"
)
ENGLISH_MARKERS = (
    r"from|by|like|liked|unlike|than|based on|inspired by|known for|similar to|(?:sequel|prequel|successor) to|"
    r"reminiscent of|fans of|creators? of|makers? of|team behind|studios?|publishers?|developers?|distributors?|starring|"
    r"stars?|actor|actress|directors?|writers?|composer|showrunner|producer|as|(?<!look )at|with|after|before|via|"
    r"alongside|including|meets"
)
# telling and making. Before these a teller always stands
ENGLISH_TELLING = (
    r"says|confirms|announces|reveals|tells|explains|promises|unveils|teases|shares|shows off|plays|directs|voices|leads|"
    r"lets|wants|hopes|thinks|believes|said|told|wrote|explained|promised|joins|stars (?:as|in)|returns as"
)
# ... before these only when what was told follows: «Team Cherry released a trailer», not «Hades II released on PS5»
ENGLISH_TELLING_WHAT = (
    r"confirmed|announced|revealed|unveiled|teased|releases|released|shared|showed|shown|dropped|published|made|developed|"
    r"created|directed|started|finished|delayed"
)
ENGLISH_MAKING = r"working|making|bringing|developing|planning|directing|writing|adapting|producing|teasing|returning as"
ENGLISH_PIECES = frozenset(("part", "episode", "chapter", "act", "volume", "book", "season"))
# a number before them counts something: «20 million», «3 hours»
ENGLISH_COUNT_WORDS = frozenset("""
    million billion thousand percent hours hour minutes minute seconds days day weeks week months month years year
    times new more copies players episodes seasons games
""".split())
# whose possessive is the seller's, not a part of the name: «Amazon's Fallout»; the names never a title go too
ENGLISH_OWNERS = ("Amazon", "Apple", "Disney", "Apple TV+")
# a possessive that begins with them is a part of the name: «No Man's Sky», «The Handmaid's Tale»
ENGLISH_NOT_OWNERS = frozenset(("a", "an", "the", "no", "my", "our", "every", "old", "dead", "one", "all"))
