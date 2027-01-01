# The template on GitHub is made from this repository by a script that chooses files and rewrites none

Status: accepted

Stage 8.3 gives the app to strangers as a second repository, `kukilvan/release-tracker`, without the workshop: the specs, the history, the notes for the owner's NAS, other people's texts in the tests. It has to be renewed after later stages, and nothing private may slip in.

The script `tools/make_template.py` takes the files of the last commit by three lists: what goes, what stays, and what comes from the folder `template/` (README, licence, page). A file in no list stops it. What has to be neutral for a stranger is made neutral here, in the code the owner runs; the script changes no line of code and only cuts marked blocks out of documents. Then it searches the result for keys, private words, paths, addresses and other people's texts, and stops when it finds one, without printing it.

Considered:
- One repository for both: the history holds the owner's Telegram number and half a megabyte of working notes, and the NAS and the process of sessions depend on it as it is.
- A list of what is forbidden: a new private file would go out until somebody remembers to forbid it.
- A script that rewrites (country, paths, comments): the template would be code nobody runs and no test has checked; each rewrite breaks quietly when the line changes.
- A branch of the template with merges: every merge brings the workshop's files back to be taken out by hand.

## Consequences

- A new file of git needs a place in the lists; `tests/test_make_template.py` fails until it has one.
- Values that are the owner's live in the owner's Settings, `.env` or git-ignored files, never as a default in the code.
- Comments keep numbers of specs and known issues a stranger does not have; `docs/development.md` says what they are.
- Changes offered by strangers to the template are carried over by hand into this repository.
