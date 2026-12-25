# The language of the scripts (spec 2.3 and 3.2 of stage 8.1, ADR 0027): APP_LANGUAGE of .env and nothing else, so one run
# never mixes languages. start-bot.ps1, stop-bot.ps1, logs-bot.ps1 and restore-bot.ps1 dot-source this file and write every
# line with Say 'Russian' 'English'; with no .env there is no language to read, and a line comes in both. This file writes
# nothing itself, and of .env it looks for the one line.

function Get-ScriptLanguage {
    $file = Join-Path $PSScriptRoot ".env"
    if (-not (Test-Path -LiteralPath $file)) { return "both" }
    $written = ""
    # The last line wins, and quotes or a trailing comment are no part of the value: as Docker and the app read .env
    foreach ($envLine in (Get-Content -LiteralPath $file -Encoding UTF8)) {
        if ($envLine -cmatch '^\s*(?:export\s+)?APP_LANGUAGE\s*=\s*(?:"([^"]*)"|''([^'']*)''|(.*?))(?:\s+#.*)?\s*$') {
            $written = "$($Matches[1])$($Matches[2])$($Matches[3])".Trim()
        }
    }
    if ($written -eq "en") { return "en" }  # any letter case; anything else is Russian, as in the app
    return "ru"
}

$ScriptLanguage = Get-ScriptLanguage

function Say([string]$Russian, [string]$English) {
    if ($ScriptLanguage -eq "en") { return $English }
    if ($ScriptLanguage -eq "ru") { return $Russian }
    return "$Russian`n$English"
}

# The answers that start the restore: the Russian "yes", "yes" and "y" in both languages, any letter case, spaces aside
function Test-Yes([string]$Answer) {
    return @("да", "yes", "y") -contains ($Answer -replace '\s', '')
}
