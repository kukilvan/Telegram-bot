# Report on the move

From the home NAS project, 2026-11-28, for stage 7.4 of the release tracker. The template of `docs/nas-move.md` § 10, followed by what 7.4 needs beyond it. Placeholders only: `<NAS>` — its address, `<domain>`, `<user>` — the NAS admin account, `<alias>` — the SSH host alias, which is `nas`. How to run updates: `tracker-update-instructions.md`, sent with this report.

## The NAS
Model, UGOS version, disks and volumes (SSD, HDD), what else runs there and on which ports:

- UGREEN DXP2800 (Intel N100, 8 GB), UGOS Pro 1.21.1 (Debian 12).
- `/volume1`: two HDDs in RAID 1, Btrfs, 2.8 T. `/volume2`: NVMe SSD, Btrfs, 451 G (about 442 G free).
- Other Compose stacks, with their host ports: Caddy 80 and 443, Dockge 5001, a test page 8081, Homepage 8082, Gatus 8083, Scrutiny 8084, Beszel 8085, CrowdSec 8086, the other app's PocketBase 8090; without a port: DDNS, Diun, Tailscale, that app's `cloudflared`. UGOS itself holds SSH (22), SMB (445) and its own services; a UPS server listens on 3493.
- Memory: about 4.8 GB available with everything running.

## Docker
Engine version, Compose version:

Engine 29.6.2, Compose 5.1.3. The admin is in the `docker` group (no `sudo`).

## Folders
<app folder>, data, <copies folder> (or: on the SSD):

- There is no clone of the app on the NAS. The `<app folder>` of your guide is the stack folder `/volume2/docker/stacks/tracker` (`compose.yaml`, `.env` with mode 0600, `.env.example`): run every `docker compose -p tracker …` command there.
- data: `/volume2/docker/appdata/tracker` (SSD), mounted at `/app/data`, owned `1000:10`, folder mode 0700.
- Copies: on the SSD, `data/backups`; no override file. The NAS's nightly copy of all app data carries them, with the database, to the HDD mirror and keeps 14 days.
- The update command keeps its record and the last build's log in `/volume2/docker/health/tracker/`.
- Leftovers in `data`: deleted on the NAS on 2026-11-28 with the owner's yes (your answer § 7): `archive/`, `tracker-before-0008.db`, `tracker-before-0009.db`, `tracker-before-0031.db`, `tracker_before_delete_test.db`. The PC's frozen `data` still holds them.

## Compose files used
docker-compose.yml, docker-compose.override.yml (or: none):

Neither. The NAS runs its own `compose.yaml` (stack `tracker`, kept in the NAS project's repo). It repeats your load-bearing parts: service `tracker`, `init: true`, `stop_grace_period: 45s`, `restart: unless-stopped`, `env_file: .env`, container port 8080, the data mounted at `/app/data`, json-file logs 10m × 3; no `user`, `cap_drop`, `cap_add`, `read_only`, `command`, `entrypoint` or `healthcheck` on `tracker`. It adds a 512 MiB memory limit, the local image `home-nas/tracker:current` and the service `cloudflared`. The six NAS values (`APP_URL`, `WEB_HOST`, `WEB_PORT`, `TRUSTED_PROXIES`, `PUID`, `PGID`) are in its `environment`, not in `.env`.

## PUID and PGID
The numbers, and whose they are:

`PUID=1000`, `PGID=10`: the NAS admin `<user>` and the group `admin`, the owner of the data folder.

## Container and network
Container name, Docker network:

`tracker-tracker-1` (and `tracker-cloudflared-1`); network `tracker_default`, the stack's own, with a fixed subnet. The restore's name check works there: the service name is `tracker`.

## cloudflared and the domain
Where it runs, TRUSTED_PROXIES, the domain in APP_URL:

- `cloudflared` 2026.11.2 runs as a service of the same stack, with a tunnel of its own (`nas-tracker`) whose route is `tracker.<domain>` → `http://tracker:8080`; the original `Host` passes through. No router port.
- `TRUSTED_PROXIES` is that container's one fixed address on `tracker_default`; the NAS health check compares the two.
- `APP_URL=https://tracker.<domain>`.
- Cloudflare Access: Google sign-in only (the owner's account), instant authentication, application and global sessions one month; a second application bypasses `static/*` and nothing else.

## WEB_HOST and WEB_PORT

`WEB_HOST=0.0.0.0`, `WEB_PORT=8080`. At home and over the owner's private network the web also opens at `http://<NAS>:8080` with the app's own password. The router does not forward the port.

## Time zone
BOT_TIMEZONE and the NAS clock (NTP):

`BOT_TIMEZONE` moved unchanged with the PC's `.env` (its value was not read); `compose.yaml` sets no `TZ` on `tracker`, so the app sets its zone from it. The NAS clock is synchronised by NTP and set to the home's zone.

## Getting and updating the code
How the code gets there and how it is updated:

The NAS has no `git`. It downloads GitHub's tarball of a commit of `master`, checks it, builds the image `home-nas/tracker:<12 hex>` (the full commit in its label) and tags the running one `home-nas/tracker:current`. It keeps the running image and the two newest others. Updates: `python E:\NAS\tools\tracker.py update <commit>` (below); nothing updates by itself. Running on 2026-11-28: `19cc585` (the first build was `225b1fc`).

## Commands
Start, stop, read the log, restore (exact):

From the PC, PowerShell:

```powershell
python E:\NAS\tools\nas.py start tracker
```

```powershell
python E:\NAS\tools\nas.py stop tracker
```

```powershell
python E:\NAS\tools\nas.py logs tracker
```

Restore, with the tracker stopped (the middle command lists the copies and asks the number and «да»; add `data/backups/<file>` or `data/restore/<file>` at its end to name one):

```powershell
ssh -t nas "cd /volume2/docker/stacks/tracker && docker compose -p tracker run --rm tracker python -m app.container_start app.utils.restore"
```

then `start`. The rehearsal on the NAS used `-T` and a piped Enter: `printf '\n' | docker compose run --rm -T tracker python -m app.container_start app.utils.restore`.

Stop and restore are for a session of the NAS project with the owner, never for the tracker's project on its own.

## SSH from the PC
The command (user, host, port, key file name; never the key):

`ssh nas` (`<alias>` = `nas`). Its host, user and key file are in the PC user's `~/.ssh/config`; port 22; key login through the Windows ssh-agent. Use Windows' own client (`C:\Windows\System32\OpenSSH\ssh.exe`, what PowerShell finds): Git Bash's `ssh` does not see that agent. Copying files from the NAS needs `scp -O` (the default SFTP mode answers «No such file or directory»).

## Google Drive
Connected or not:

Connected: the connection moved with `data`. Its Google client's project is «In production», so the sign-in does not expire after 7 days. To sign in again: `ssh -L 8080:127.0.0.1:8080 nas`, then `http://localhost:8080` on the PC (the PC's 8080 must be free).

*Correction (review 11, 2026-11-28, sent after the report):* the `ssh -L` way does not work — the NAS's SSH server refuses every forward (`AllowTcpForwarding no`, UGOS's own setting). Until the NAS project proves another way (its KI-45), a Drive sign-in on the NAS is done by a session of the NAS project with the owner; nothing changes for the app.

## Checks of section 8
health: `{"status":"ok"}` from the NAS; also through the domain (the manifest through the bypass).
log (the poll_due line): no `Traceback`; `Job "Tracker.poll_due …" executed successfully` every minute.
Telegram /start and «Сводка сейчас»: both answered (the owner).
web by the home address and by the domain: both done by the owner — by the domain on an iPhone on mobile data (Google, then the tracker's password), the home-screen icon added and opened.
a manual copy in the copies folder: `data/backups/tracker_db_20261128_160009Z_manual.db`.
Google Drive copy: Settings said the copy went to Google Drive.
restore rehearsed: «Отменено. Ничего не изменено.», the bot back after `up -d`.
restart of the NAS (app back by itself, df of the copies folder): done 2026-11-28: both containers came back by themselves, the bot answered, no second-bot conflict; the copies are in `data/backups` on the SSD (`/volume2`).

## The HDD's sleep
Does the tracker wake it (KI-90)?

No question here: the HDDs never sleep (hibernation is off in UGOS), and the database and the copies are on the SSD. KI-90 and KI-91 do not apply.

## Problems met
What happened and what was done (numbers of section 9):

- None of section 9's problems occurred. Number 5 was prevented by the NAS's move command (byte-order mark, `\r`, `$`).
- The domain answered Cloudflare's error 1033 while `cloudflared` was connected: the DNS record pointed at an earlier, deleted tunnel. The record was pointed at the running tunnel.
- The PC had run code ahead of the commit first built on the NAS (`225b1fc`), so the NAS logged `the stored my_platforms … is not valid` and used the default platforms. The NAS was updated to `19cc585` (no change to migrations, `docker-compose.yml`, `.env.example`, `docs/nas-changes.md`, `Dockerfile` or `requirements.lock` since `225b1fc`); the warning went. **For your side:** the data may hold what only a newer build understands whenever the PC (a test bot's copy now) ran ahead of `master`.
- About Access's bypass: Cloudflare matches `static/*` without regard to case, and lets `/static/..%2f…` through as a static path. The running app answers 404 there. **Keep it so:** whatever the app serves under `/static` is reachable without any sign-in.
- The move itself: the bot was silent about 13 minutes.

## Left on the PC
What stays there, and that the PC bot is stopped for good:

The PC's app folder keeps its `data` and `.env`, frozen since the move, and the image; its container was removed (`docker compose down`, checked again 2026-11-28), so Docker Desktop has nothing to start. The PC bot is stopped for good: **never start it with the real token** while the NAS one runs. It is the way back until your 7.4 switches that folder to the test bot and keeps the real `data` and `.env` aside; after that your notes say how they come back (the NAS's owner guide asks you first).

---

# For stage 7.4

## 1. SSH

`ssh nas`; the real values live in the PC user's `~/.ssh/config` (see «SSH from the PC»).

## 2. The update command

```powershell
python E:\NAS\tools\tracker.py update <commit>
```

From any folder, plain Python 3.12. `<commit>` is 7–40 hex characters of a commit in `master`, newer than the running one. It runs 1–5 minutes (a first or uncached build up to 10). Its output is Russian, UTF-8, and ends with one line `Итог: …`:

| Exit | Result | Last line |
|---|---|---|
| 0 | updated | `Итог: обновлено до <new>.` |
| 0 | already | `Итог: уже на <new>, ничего не сделано.` |
| 1 | failed | `Итог: не обновлено — <reason>. Работает прежняя версия <prev>.` (or `Трекер не тронут.`) |
| 1 | rollback failed | `Итог: трекер не работает — <reason>. Нужна сессия проекта NAS («Срочная правка»).` |
| 2 | a NAS session is needed | `Итог: остановлено — нужна сессия проекта NAS (изменились <files>).` |
| 3 | refused | `Итог: отказ — <reason> Ничего не изменено.` |
| 4 | the connection broke | `Итог: связь с NAS прервалась — обновление на NAS доводится само; итог: python tools/tracker.py status.` |

`<new>` and `<prev>` are 7-character commits. What to do after each: `tracker-update-instructions.md`.

## 3. Health and log

```powershell
python E:\NAS\tools\tracker.py status
```

Exit 0 only when the tracker runs healthy; it prints the running version, the last update and the images on the NAS.

```powershell
python E:\NAS\tools\nas.py logs tracker
```

The last 100 lines of both containers. `--follow` keeps streaming: only in a terminal where Ctrl+C can be pressed. In Git Bash set `PYTHONIOENCODING=utf-8` first. The log holds outside addresses and personal titles: do not copy it into a repo. The app's own file is `data/logs/bot.log`.

## 4. A secret (your stage 8)

```powershell
python E:\NAS\tools\nas.py env tracker <NAME>
```

Hidden input, so the owner types the value in a real terminal; Enter keeps the present one. `<NAME>` is a name of the NAS stack's `.env.example` (the app's names without the six NAS values, plus `TUNNEL_TOKEN`). It only writes the NAS's `.env`. The new value takes effect when the containers are made again:

```powershell
python E:\NAS\tools\nas.py deploy tracker
```

`deploy` sends the stack files from the NAS project's folder as they are at that moment, so run it only while that folder holds its accepted state, or leave it to a NAS session. A new, renamed or removed name still starts with an entry in your `docs/nas-changes.md`.

## The iPhone icon after the monthly sign-in

Not checked (the owner's decision, 2026-11-28; the NAS project's KI-43). The icon was installed and opens the tracker. What it shows when Access's month ends — one Google sign-in inside the icon, a second one or a loop (your answer § 9) — will be seen about 2026-12-28; the owner reports it if something is wrong, and it then goes to your 9.2.

## A question: `data/temp_failure.txt`

`data` holds `temp_failure.txt` (about 5 KB, last changed 2026-11-26), which is neither in your layout of `data` nor in your list of leftovers. The NAS left it where it is and did not read it. Does the app write or need it? If not, may it be deleted?
