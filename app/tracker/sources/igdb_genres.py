"""Our own words for the genres of IGDB in Russian and in English (pure): KI-30, no mix of languages in the archive.

A genre of the table has its Russian and its English; an unknown one stays as IGDB writes it, in either language."""

from app.language import Language

# the genre as IGDB writes it → (Russian, English); the English differs where the name of IGDB is clumsy (spec 2 of 8.2)
GENRES: dict[str, tuple[str, str]] = {
    "Adventure": ("Приключения", "Adventure"),
    "Arcade": ("Аркада", "Arcade"),
    "Card & Board Game": ("Карточная и настольная", "Card and board game"),
    "Fighting": ("Файтинг", "Fighting"),
    "Hack and slash/Beat 'em up": ("Слэшер", "Hack and slash"),
    "Indie": ("Инди", "Indie"),
    "MOBA": ("MOBA", "MOBA"),
    "Music": ("Музыка", "Music"),
    "Pinball": ("Пинбол", "Pinball"),
    "Platform": ("Платформер", "Platformer"),
    "Point-and-click": ("Квест", "Point-and-click"),
    "Puzzle": ("Головоломка", "Puzzle"),
    "Quiz/Trivia": ("Викторина", "Quiz"),
    "Racing": ("Гонки", "Racing"),
    "Real Time Strategy (RTS)": ("Стратегия в реальном времени", "Real-time strategy"),
    "Role-playing (RPG)": ("Ролевая", "Role-playing"),
    "Shooter": ("Шутер", "Shooter"),
    "Simulator": ("Симулятор", "Simulator"),
    "Sport": ("Спорт", "Sport"),
    "Strategy": ("Стратегия", "Strategy"),
    "Tactical": ("Тактика", "Tactical"),
    "Turn-based strategy (TBS)": ("Пошаговая стратегия", "Turn-based strategy"),
    "Visual Novel": ("Визуальная новелла", "Visual Novel"),
}


def genre_name(name: str, language: Language) -> str:
    """The genre `name` of IGDB in the language."""
    russian, english = GENRES.get(name, (name, name))
    return english if language is Language.EN else russian
