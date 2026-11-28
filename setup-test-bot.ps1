# Switches this folder from the real bot to the test bot (stage 7.4, ADR 0017). Run once, after the move to the NAS.
# The real .env and data are moved, untouched, into the folder real-bot: the way back of the move. The working .env
# becomes the real one with the test bot's token (typed hidden) and without the Google Drive lines; the working data
# becomes a copy without the Google Drive connection. The real bot's id goes to real-bot-id, and start-bot.ps1 then
# refuses its token. No value of .env is ever printed. Details: docs/test-bot.md.
Set-Location $PSScriptRoot
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$aside = Join-Path $PSScriptRoot "real-bot"
$idFile = Join-Path $PSScriptRoot "real-bot-id"
$envFile = Join-Path $PSScriptRoot ".env"
$dataFolder = Join-Path $PSScriptRoot "data"
# Lines the test bot must not have: with them it could send its copies to the owner's Google Drive folder
$driveNames = @("GOOGLE_DRIVE_CLIENT_ID", "GOOGLE_DRIVE_CLIENT_SECRET", "BACKUP_PASSWORD")
$noBom = New-Object System.Text.UTF8Encoding $false

function Get-TokenValue([string[]]$lines) {
    # The last TELEGRAM_BOT_TOKEN line wins, as in the app; outer spaces and quotes are not part of the token
    $value = ""
    foreach ($envLine in $lines) {
        if ($envLine -match '^\s*TELEGRAM_BOT_TOKEN\s*=(.*)$') { $value = $Matches[1].Trim().Trim('"').Trim("'").Trim() }
    }
    return $value
}

if ((Test-Path $aside) -or (Test-Path $idFile)) {
    Write-Host "Тестовый бот уже настроен: есть папка real-bot или файл real-bot-id. Ничего не изменено."
    exit 1
}
if (-not (Test-Path $envFile)) {
    Write-Host "Нет файла .env настоящего бота. Ничего не изменено."
    exit 1
}
if (-not (Test-Path (Join-Path $dataFolder "tracker.db"))) {
    Write-Host "Нет базы data\tracker.db. Ничего не изменено."
    exit 1
}

# Files may be moved only while no container of this folder runs (it holds data open)
if (Get-Command docker -ErrorAction SilentlyContinue) {
    docker info *> $null
    if ($LASTEXITCODE -eq 0) {
        $running = docker compose ps -q 2>$null
        if ($running) {
            Write-Host "На этом ПК запущен бот в Docker. Сначала остановите его: .\stop-bot.ps1 — и запустите этот скрипт снова. Ничего не изменено."
            exit 1
        }
    }
}

$realToken = Get-TokenValue (Get-Content $envFile -Encoding UTF8)
if ($realToken -notmatch '^(\d+):') {
    Write-Host "В .env нет токена настоящего бота (TELEGRAM_BOT_TOKEN). Ничего не изменено."
    exit 1
}
$realId = $Matches[1]

if ([Console]::IsInputRedirected) {
    # Piped in (the tests do so): a hidden prompt cannot read a pipe
    $testToken = "$([Console]::In.ReadLine())".Trim()
} else {
    $secure = Read-Host "Вставьте токен тестового бота от BotFather (символы не видны) и нажмите Enter" -AsSecureString
    $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
    try { $testToken = "$([Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer))".Trim() }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer) }
}

if ($testToken -notmatch '^(\d+):[A-Za-z0-9_-]{30,}$') {
    Write-Host "Это не похоже на токен: он выглядит как число, двоеточие и длинная строка букв и цифр. Ничего не изменено, запустите скрипт снова."
    exit 1
}
if ($Matches[1] -eq $realId) {
    Write-Host "Это токен настоящего бота, а нужен токен нового, тестового. Ничего не изменено."
    exit 1
}

New-Item -ItemType Directory $aside -ErrorAction Stop | Out-Null
try {
    Move-Item $envFile (Join-Path $aside ".env") -ErrorAction Stop
    try {
        Move-Item $dataFolder (Join-Path $aside "data") -ErrorAction Stop
    } catch {
        Move-Item (Join-Path $aside ".env") $envFile -ErrorAction Stop
        throw
    }
} catch {
    Remove-Item $aside -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host "Не удалось отложить настоящие .env и data: $($_.Exception.Message). Ничего не изменено; закройте программы, которые держат папку data, и запустите скрипт снова."
    exit 1
}

# From here the real files are aside and stay untouched; the working ones are new
[System.IO.File]::WriteAllText($idFile, $realId, $noBom)

$raw = [System.IO.File]::ReadAllText((Join-Path $aside ".env"))
$newline = if ($raw.Contains("`r`n")) { "`r`n" } else { "`n" }
$lines = foreach ($envLine in ($raw -split "\r?\n")) {
    $name = if ($envLine -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=') { $Matches[1] } else { "" }
    if ($name -eq "TELEGRAM_BOT_TOKEN") { "TELEGRAM_BOT_TOKEN=$testToken" }
    elseif ($driveNames -contains $name) { "# $name — не для тестового бота (ADR 0017)" }
    else { $envLine }
}
[System.IO.File]::WriteAllText($envFile, ($lines -join $newline), $noBom)

try {
    Copy-Item (Join-Path $aside "data") $dataFolder -Recurse -ErrorAction Stop
} catch {
    Write-Host "Настоящие .env и data отложены в папку real-bot, но копия data для тестового бота не сделалась: $($_.Exception.Message)"
    Write-Host "Пришлите этот текст в сессию Claude."
    exit 1
}
foreach ($connection in @("google_drive_token.json", "google_drive_state.json")) {
    Remove-Item (Join-Path $dataFolder $connection) -ErrorAction SilentlyContinue
}

Write-Host "Готово. Настоящие .env и data лежат в папке real-bot — не трогайте её: это путь назад с NAS."
Write-Host "В .env теперь токен тестового бота и нет строк Google Drive; в data — копия базы без подключения Google Drive."
Write-Host "start-bot.ps1 больше не запустит настоящего бота. Запуск тестового: .\start-bot.ps1"
exit 0
