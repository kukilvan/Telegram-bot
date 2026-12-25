# The log of the bot from Docker. Works from any folder.
Set-Location $PSScriptRoot
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
. "$PSScriptRoot\script-language.ps1"  # Say: the language of APP_LANGUAGE

Write-Host (Say "Выход из журнала - Ctrl+C. Бот при этом продолжает работать." "To leave the log press Ctrl+C. The bot keeps running.")
docker compose logs -f --tail 100
