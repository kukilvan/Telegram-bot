# The Steam library is read with the owner's own Web API key

Status: accepted

The owner wants the tracker to know the games they have bought in Steam (`docs/ideas/013-games-bought-in-steam.md`). Unlike the wishlist (ADR 0023), Steam gives a library to nobody without a key: `IPlayerService/GetOwnedGames` answers 401, and the page of the library leads to the sign-in (checked 2026-12-24). With a Steam Web API key of the owner it answers in one request.

So the key goes into `.env` as `STEAM_API_KEY`, optional, like the other keys of services. It is sent in the header `x-webapi-key`, never in an address. The decision of ADR 0023 stays: the tracker only reads and never signs in to Steam; a Web API key opens no session, no purchases and no writing to the wishlist. What this ADR replaces is one consequence of 0023: «Nothing new in `.env`; the template of stage 8 needs no Steam key».

Options that lost:
- **A signed-in Steam session**: refused by ADR 0023 for its risks, and they are the same here.
- **The key as a field of Settings**: the database and every copy of it, the ones in Google Drive included, would hold a secret; today they hold none.
- **A mark «Куплено» by hand**: no key, but the owner would repeat every purchase; offered and not taken.
- **Guessing by the wishlist** (a game that left it was bought): a game taken out by hand looks the same.

## Consequences

- Without the key the tracker works as before: no line in Settings, no marks. The template of stage 8 names the key as optional.
- An account needs to meet Steam's conditions to get a key; who cannot get one loses only this.
- The key is one more secret: masked in the log, set by hand on the NAS (`docs/nas-changes.md`), replaced with the others before publishing (stage 8).
- The answer holds games only, without DLC (KI-115).
