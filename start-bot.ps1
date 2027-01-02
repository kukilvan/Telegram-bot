# Starts the bot in Docker. Works from any folder: goes first to the folder of the script itself.
Set-Location $PSScriptRoot

# A console in UTF-8, so the Russian text is not garbled
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
. "$PSScriptRoot\script-language.ps1"  # Say: the language of APP_LANGUAGE

if (-not (Test-Path ".env")) {
    Write-Host (Say "Нет файла .env: скопируйте .env.example в .env и заполните" "There is no .env file: copy .env.example to .env and fill it in")
    exit 1
}

# After the move the real bot runs on the NAS (ADR 0017): this PC runs only the test bot. The number before the colon of
# a token is its bot's id; real-bot-id (git-ignored, written by setup-test-bot.ps1) holds the real bot's one, and a .env
# whose token starts with it is refused before anything is stopped or built. No value is printed.
$realIdFile = Join-Path $PSScriptRoot "real-bot-id"
if (Test-Path $realIdFile) {
    $realId = "$(Get-Content $realIdFile -Raw)".Trim()
    if ($realId -notmatch '^\d+$') {
        Write-Host (Say "Файл real-bot-id испорчен: в нём должно быть только число. Ничего не запущено; напишите об этом в сессию Claude." "The file real-bot-id is spoiled: it must hold a number and nothing else. Nothing was started; tell a Claude session about it.")
        exit 1
    }
    $token = ""
    foreach ($envLine in (Get-Content ".env" -Encoding UTF8)) {
        if ($envLine -match '^\s*TELEGRAM_BOT_TOKEN\s*=(.*)$') { $token = $Matches[1].Trim().Trim('"').Trim("'").Trim() }
    }
    if ($token.StartsWith("${realId}:")) {
        Write-Host (Say "В .env токен настоящего бота, а он работает на NAS: второй бот с тем же токеном теряет сообщения. На этом ПК запускается только тестовый бот (docs/test-bot.md). Ничего не запущено." "The .env holds the token of the real bot, which runs on the NAS: a second bot with the same token loses messages. Only the test bot runs on this PC (docs/test-bot.md). Nothing was started.")
        exit 1
    }
}

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Host (Say "Не найден Docker. Установите Docker Desktop: https://www.docker.com/products/docker-desktop/" "Docker is not found. Install Docker Desktop: https://www.docker.com/products/docker-desktop/")
    exit 1
}

docker info *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Host (Say "Docker Desktop не запущен: откройте его, дождитесь зелёной надписи Engine running и запустите этот скрипт снова" "Docker Desktop is not running: open it, wait for the green words Engine running and run this script again")
    exit 1
}

# Docker spoils a $ sign in the values of .env (a password stops matching), and "${" breaks all its commands: with such a
# .env nothing is started. The line itself is not printed (a password may be in it), only its number and the name
$withDollar = 0
$lineNumber = 0
foreach ($envLine in (Get-Content ".env" -Encoding UTF8)) {
    $lineNumber++
    $trimmed = $envLine.Trim()
    if ($trimmed -eq "" -or $trimmed.StartsWith("#")) { continue }
    if ($envLine.Contains('$')) {
        $name = if ($envLine.Contains("=")) { ($envLine -split "=", 2)[0].Trim() } else { Say 'строка без знака равенства' 'a line without an equals sign' }
        Write-Host (Say "В файле .env в строке $lineNumber ($name) есть знак `$ — Docker его портит, и значение (например, пароль) перестанет подходить." "Line $lineNumber of .env ($name) has a `$ sign: Docker spoils it, and the value (a password, for example) stops matching.")
        $withDollar++
    }
}
if ($withDollar -gt 0) {
    Write-Host (Say "Уберите знак `$ из значения (для WEB_PASSWORD — придумайте пароль без него) и запустите скрипт снова." "Remove the `$ sign from the value (for WEB_PASSWORD, make up a password without it) and run the script again.")
    exit 1
}

# The bot runs in one instance only: an old one started outside Docker is stopped.
# The old bot is a python.exe of the .venv of this very folder (the whole program path, any case) with the whole command
# "-m app.main" or "-m app.bot.main": someone else's "uvicorn app.main:app", "-m app.mainframe", "-m myapp.main" and the
# same "-m app.main" of another project or of the base Python are left alone. Its child python.exe goes with it: on
# Windows the python.exe of a .venv starts the base Python with the same command. The child must have that command too:
# Windows reuses process ids, and a stranger whose dead parent had the old bot's id is not its child.
$oldBotPattern = '(^|\s)-m\s+app\.(bot\.)?main(\s|"|$)'
$ownPython = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
$pythons = @(Get-CimInstance Win32_Process -Filter "Name='python.exe'")
$old = @($pythons | Where-Object { $_.ExecutablePath -and ($_.ExecutablePath -ieq $ownPython) -and ($_.CommandLine -match $oldBotPattern) })
$children = @($pythons | Where-Object { ($old.ProcessId -contains $_.ParentProcessId) -and ($_.CommandLine -match $oldBotPattern) })
$toStop = @($children) + @($old)
if ($toStop.Count -gt 0) {
    $toStop | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Write-Host (Say "Остановлен старый бот, запущенный не через Docker" "Stopped an old bot that was started without Docker")
}

$port = "8080"
$line = Select-String -Path ".env" -Pattern '^\s*WEB_PORT\s*=\s*(\d+)' | Select-Object -First 1
if ($line) { $port = $line.Matches[0].Groups[1].Value }

# Rebuilt after an update of the files; with no change the cache makes it quick. Every line of Docker (of both streams: it
# writes the progress of a build to the error one) is shown at once as plain text, and kept for the hint about the port
$buildLines = New-Object System.Collections.Generic.List[string]
docker compose up -d --build 2>&1 | ForEach-Object {
    $text = "$_"
    Write-Host $text
    $buildLines.Add($text)
}
if ($LASTEXITCODE -ne 0) {
    Write-Host (Say "Не удалось запустить, ошибка выше" "Could not start, the error is above")
    if (($buildLines -join "`n") -match 'port is already allocated|bind') {
        Write-Host (Say "Порт занят другой программой: впишите в .env строку WEB_PORT=8081 и запустите снова" "The port is taken by another program: add the line WEB_PORT=8081 to .env and start again")
    }
    exit 1
}

# Wait for the outcome: is the container healthy. The number of restarts is noted at once, to see the new ones
$inspectFormat = '{{.State.Status}}|{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}|{{.RestartCount}}|{{.State.StartedAt}}'
function Get-ContainerState {
    $id = (docker compose ps -q tracker 2>$null | Select-Object -First 1)
    if (-not $id) { return $null }
    $parts = ("$(docker inspect -f $inspectFormat $id 2>$null)").Trim() -split "\|"
    if ($parts.Count -lt 4) { return $null }
    return [pscustomobject]@{ Id = "$id"; Status = $parts[0]; Health = $parts[1]; Restarts = [int]$parts[2]; StartedAt = $parts[3] }
}

$first = Get-ContainerState
$baseRestarts = if ($first) { $first.Restarts } else { 0 }
$outcome = "waiting"
$state = $null
Write-Host (Say "Жду запуска приложения (до 90 секунд)…" "Waiting for the app to start (up to 90 seconds)…")
# Wait by the clock, not by the number of checks: the checks themselves (docker compose ps, docker inspect) take time too.
# The last check starts before the deadline
$deadline = (Get-Date).AddSeconds(90)
while ((Get-Date) -lt $deadline) {
    $state = Get-ContainerState
    if (-not $state) { $outcome = "failed"; break }
    if ($state.Health -eq "healthy") { $outcome = "healthy"; break }
    if (@("restarting", "exited", "dead") -contains $state.Status -or $state.Restarts -gt $baseRestarts -or $state.Health -eq "unhealthy") {
        $outcome = "failed"
        break
    }
    Start-Sleep -Seconds 2
}

if ($outcome -eq "failed") {
    Write-Host (Say "Запуск не удался. Последние строки журнала:" "The start failed. The last lines of the log:")
    docker compose logs --no-color --tail 30 tracker 2>&1 | ForEach-Object { Write-Host "$_" }
    Write-Host (Say "Полный журнал: .\logs-bot.ps1. Docker будет пробовать запустить снова каждую минуту; остановить — .\stop-bot.ps1. Исправьте причину и запустите этот скрипт снова." "The full log: .\logs-bot.ps1. Docker will try to start it again every minute; to stop it: .\stop-bot.ps1. Fix the cause and run this script again.")
    exit 1
}

if ($outcome -eq "waiting") {
    Write-Host (Say "Приложение запускается дольше обычного. Через минуту откройте http://localhost:$port/health или посмотрите журнал: .\logs-bot.ps1" "The app is taking longer than usual to start. In a minute open http://localhost:$port/health or look at the log: .\logs-bot.ps1")
    exit 0
}

Write-Host (Say "Готово. Бот работает в Docker. Приложение: http://localhost:$port" "Ready. The bot is running in Docker. The app: http://localhost:$port")

# The web works without the bot: a token of the wrong form (empty, or the one of .env.example) does not bring the container
# down, so the script says it. The words it looks for are the app's line of the log, Russian in any language
$sinceStart = docker logs --since $state.StartedAt $state.Id 2>&1 | ForEach-Object { "$_" }
if (($sinceStart -join "`n") -match 'the bot token is malformed') {
    Write-Host (Say "Внимание: бот не подключён к Telegram — токен бота неверного вида. Проверьте TELEGRAM_BOT_TOKEN в .env и запустите скрипт снова. Веб работает." "Note: the bot is not connected to Telegram: the bot token has the wrong form. Check TELEGRAM_BOT_TOKEN in .env and run the script again. The web app works.")
}
exit 0
