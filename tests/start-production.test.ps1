Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$repository = Split-Path -Parent $PSScriptRoot
$calls = [System.Collections.Generic.List[object]]::new()

function global:ssh {
    [void]$calls.Add(@($args))
    $global:LASTEXITCODE = 0
}

try {
    $launcher = Join-Path $repository 'scripts/start-production.ps1'
    & $launcher -Server 'deploy@example.com' -RepositoryPath '/srv/VigilAI' -Port 2222
    $arguments = $calls[0]
    if ($arguments[-2] -ne 'deploy@example.com') { throw 'SSH target mismatch.' }
    if ($arguments[-1] -ne "cd -- '/srv/VigilAI' && python3 scripts/production.py start") { throw 'Wrong production startup command.' }
    if ($arguments[1] -ne '2222') { throw 'SSH port mismatch.' }
    if (($arguments -join ' ') -notmatch 'StrictHostKeyChecking=ask') { throw 'SSH host verification must remain enabled.' }
    $trickyPath = '/srv/team''s app/$(touch unwanted)'
    & $launcher -Server 'deploy@example.com' -RepositoryPath $trickyPath
    $remote = $calls[1][-1]
    $quote = [string][char]39
    $escapedQuote = $quote + '\' + $quote + $quote
    $expected = 'cd -- ' + $quote + $trickyPath.Replace($quote, $escapedQuote) + $quote + ' && python3 scripts/production.py start'
    if ($remote -cne $expected) { throw 'Repository path was not encoded as a literal POSIX argument.' }
    & $launcher -Help
    if ($calls.Count -ne 2) { throw 'Help must not connect to a server.' }
    $batch = Get-Content -LiteralPath (Join-Path $repository 'Start-Production.cmd') -Raw
    if ($batch -notmatch 'start-production.ps1" %\*' -or $batch -notmatch 'exit /b %ERRORLEVEL%') { throw 'CMD wrapper must forward arguments and the exit code.' }
    Write-Host 'Production CMD launcher passed: argument forwarding, production-only command, host verification, literal path quoting and help.'
} finally {
    Remove-Item Function:\ssh -ErrorAction SilentlyContinue
}
