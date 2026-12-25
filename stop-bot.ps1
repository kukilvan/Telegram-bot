# Stops the bot and the app. Works from any folder.
Set-Location $PSScriptRoot
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
. "$PSScriptRoot\script-language.ps1"  # Say: the language of APP_LANGUAGE

docker compose down
if ($LASTEXITCODE -ne 0) {
    Write-Host (Say "Не удалось остановить, ошибка выше" "Could not stop, the error is above")
    exit 1
}
Write-Host (Say "Бот и приложение остановлены" "The bot and the app are stopped")
