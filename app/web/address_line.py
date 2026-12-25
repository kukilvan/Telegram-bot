"""The part of Settings about the app address (`APP_URL`): what stands under «Адрес приложения» (spec 9.2c · 8, 4.5); pure.

Three states by what `app.config.parse_app_url` said: an address, none, or a malformed one with its reason, which is a
red line. Under an address stands what opens it, then a hint when one applies: a private home-network address while the
web is open to this PC alone, and `127.0.0.1`, which a phone cannot open.
"""

from typing import NamedTuple

from app.language import Phrase, say
from app.config import AppUrl
from app.web.hosts import is_private_ipv4

OPEN_TO_NETWORK = "0.0.0.0"  # the value of WEB_HOST that opens the web to the home network
USED_BY = Phrase("Его открывают кнопки «Карточка» в сообщениях бота.", "The “Card” buttons of the bot's messages open it.")


class AddressNote(NamedTuple):
    line: str
    hints: tuple[str, ...] = ()
    broken: bool = False  # the address is malformed: the line is red, here and under the name of the section


def address_note(app_url: AppUrl, web_host: str) -> AddressNote:
    """The line and the hints for the state of `APP_URL`; `web_host` is the value of the environment variable WEB_HOST."""
    if app_url.address is None:
        if app_url.reason is None:
            return AddressNote(say(
                "Не задан (строка APP_URL в .env): кнопки «Карточка» показывают карточку в чате.",
                "Not set (the line APP_URL in .env): the “Card” buttons show the card in the chat.",
            ))
        return AddressNote(
            say(
                f"Записан с ошибкой (строка APP_URL в .env): {app_url.reason}. "
                "Пока кнопки «Карточка» показывают карточку в чате.",
                f"Written with a mistake (the line APP_URL in .env): {app_url.reason}. "
                "For now the “Card” buttons show the card in the chat.",
            ),
            broken=True,
        )
    hints = [str(USED_BY)]
    if app_url.host == "127.0.0.1":
        hints.append(say(
            "Адрес 127.0.0.1 открывается только на этом ПК: на телефоне кнопки не откроются.",
            "The address 127.0.0.1 opens only on this PC: the buttons will not open on a phone.",
        ))
    elif is_private_ipv4(app_url.host or "") and web_host.strip() != OPEN_TO_NETWORK:
        hints.append(say(
            "Адрес — в домашней сети, а приложение открыто только этому ПК: "
            "добавьте в .env строку WEB_HOST=0.0.0.0 и запустите .\\start-bot.ps1.",
            "The address is in the home network, but the app is open to this PC only: "
            "add the line WEB_HOST=0.0.0.0 to .env and run .\\start-bot.ps1.",
        ))
    return AddressNote(app_url.shown or app_url.address, tuple(hints))
