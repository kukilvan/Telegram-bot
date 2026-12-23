# The sections stay ordinary pages; the posters of Shikimori come small from our own app

Status: accepted

Supersedes ADR 0022, which allowed a second script that keeps the sections of the menu in memory and shows them at once.

The owner waited 0.5–1 s at a press on a section. The script was chosen before anyone knew where the time goes; the description of 9.2e asked for a measurement first. It was made on 2026-12-23 (`.scratch/9-2e-small-wishes/spec-3-sections.md`, section 2). The way through the domain takes 15–20 ms now (100–200 ms on 2026-12-14), the sections are answered in 20–150 ms. What is left is a plain fault: the browser loads the posters of Shikimori anew at every opening, 400–770 ms each, because the site gives originals of up to 530 KB and forbids the browser to keep them. The two sections the owner feels as slow are those that show such posters.

So the sections stay pages of the server, without the script. The app loads a poster of Shikimori itself, shrinks it (Pillow, a new package) and gives it to the signed-in browser from its own address with leave to keep it for a year. The results live in the memory of the app only.

Options that lost:
- **The script of ADR 0022**: about three sessions and the riskiest part of the stage, for a delay it would only hide: the posters would still be loaded anew. The owner chose to remove the causes.
- **The smaller sizes of Shikimori** (`mainUrl`, `miniUrl`): 10–80 times lighter, but only 7 of 23 may be kept by the browser, and their addresses cannot be made from the stored one: a migration and one more request for every anime.
- **Keeping the shrunk posters on the disk or in the base**: files to clean up and to leave out of the copies, for a gain only on a new device after a restart.
- **All posters through the app**: those of TMDb and IGDB are small and are kept by the browser already.

## Consequences

- Shikimori says `no-store` and the app keeps a copy all the same: a small one, in memory, for its one owner. Shikimori is asked far less than today, when every opening loads the originals.
- Only pictures of the one known path at the site of `SHIKIMORI_BASE_URL` are loaded; the address in a request never names a host.
- The pages keep `Cache-Control: no-store`; the small posters are the only answers behind the sign-in that a browser keeps. They say no more than the posters of TMDb, which it keeps already.
- The bot goes on using the original addresses: Telegram cannot sign in to the app.
- A section opened from the menu has no filter and is at its top, as before. If the delay comes back, measure again before thinking of a script; that needs a new ADR.
