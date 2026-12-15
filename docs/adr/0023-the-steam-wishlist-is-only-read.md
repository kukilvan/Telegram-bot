# The Steam wishlist is only read; the tracker never signs in to Steam

Status: accepted

The owner wants games to move between the wishlist of their Steam account and «Хочу поиграть» in both directions (`docs/ideas/009-steam-wishlist.md`). Steam gives the wishlist of a profile without a key or a sign-in when the profile's «Сведения об играх» are open (`IWishlistService/GetWishlist`). Writing to it has no open way: `IWishlistService/AddToWishlist` and the store's own «Добавить в желаемое» need a signed-in session of the account.

So the tracker only reads the wishlist, by the number of the profile, and the owner opens «Сведения об играх». The way from the tracker to Steam is a link to the game's page in the store, where the owner presses «Добавить в желаемое» themselves.

Options that lost:
- **Keeping a signed-in Steam session** (the `steamLoginSecure` cookie or a token of the Steam sign-in): it opens the whole account, purchases included, to whoever reads the data folder or a copy of the database; it expires and has to be taken again by hand; Steam may count such use as a bot. One press in Steam is cheaper than that risk.
- **A Steam Web API key of the owner**: it does not open a hidden wishlist either, and it does not write to it.
- **Sites that keep wishlists** (SteamDB, IsThereAnyDeal): another account, another set of terms, the same need for an open profile.

## Consequences

- A hidden wishlist is not followed; Settings tells the owner to open «Сведения об играх».
- The endpoint is unofficial, like the price requests (`app/providers/steam.py`): it may change without warning; a failure is a line in Settings and the log, never a broken check of anything else.
- Nothing new in `.env`; the template of stage 8 needs no Steam key.
- Writing to the wishlist would need a new ADR that answers the risks above.
