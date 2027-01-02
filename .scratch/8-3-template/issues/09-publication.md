# 09: The publication

Status: open
Complexity: medium
Blocked by: 08

Spec: `../spec.md`, sections 11.4, 10 (after the publication), 12 (a key found after it). Also blocked by the review of 8.3 (on Fable, `docs/models.md`): it runs before this ticket and sees what will be published.

After this ticket every leaked key is dead and `kukilvan/release-tracker` is public.

## What to do

Step by step with the owner, in this order (11.4):

1. New keys: the bot token, TMDb, IGDB, Steam, the Google client secret. The owner makes each; a session of the NAS project sets them (hidden input) and is open before BotFather is asked — the old token dies at once. Then the four keys of the services on the PC; the test bot keeps its own token. `BACKUP_PASSWORD` stays. Each key checked by its work: a message, a search, the line of the library, a copy to Google Drive.
2. Each old key tried once and refused.
3. The web password changed if it is still the one in the stash.
4. `tools/make_template.py` once more; the whole history of `release-tracker` searched for the new and the old values.
5. **The owner's separate «ОК», in words, for making it public.**
6. Public; Pages, the scanning for secrets with push protection, the private reports, the picture for links, the release `v1.0.0`.
7. The repository, the page, the pictures and the badge looked at without signing in.
8. The three stashes on the PC shown and deleted, with the owner's «да».
9. Docs: `docs/workflow.md`, `PROJECT_CONTEXT.md`, `docs/project-spec.md`.

## Done when

- [ ] The new keys work, the old ones are refused.
- [ ] No value, new or old, in the history of the template.
- [ ] Public, the page opens, the three jobs green, `v1.0.0` released.
- [ ] No stash is left.

## Tests to add

None.

## Owner check

1. The real bot: «📋 Сводка сейчас»; a search in the web by the domain; Settings → the Steam library line and the Google Drive copy.
2. From the phone, without signing in: `https://kukilvan.github.io/release-tracker/ru/` opens.

«Не так» looks like: a failure report from the bot; a page that does not open.

## For the session

Never ask for a key's value in the chat and never print one. Optional after it, by instructions: Google Search Console, Yandex Webmaster (10); the owner posts by `../places.md`.
