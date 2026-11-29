# Start an already configured Linux production deployment from Windows over SSH.
[CmdletBinding()]
param(
    [string] $Server,
    [string] $RepositoryPath = '/srv/VigilAI',
    [ValidateRange(1, 65535)] [int] $Port = 22,
    [string] $IdentityFile,
    [switch] $Help
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Show-ProductionUsage {
    Write-Host 'Usage: Start-Production.cmd -Server deploy@your-server -RepositoryPath /srv/VigilAI'
    Write-Host 'Optional: -Port 22 -IdentityFile C:\Users\you\.ssh\id_ed25519'
    Write-Host 'Prepare the Linux deployment once using PRODUCTION.md. This launcher does not build images, initialize secrets, or run migrations.'
}

function ConvertTo-RemoteLiteral([string] $Value) {
    # POSIX single-quote escaping. Never evaluate a supplied path as shell code.
    $singleQuote = [string][char]39
    # Avoid embedded double quotes, whose native-argument handling differs in
    # Windows PowerShell 5.1. POSIX '\'' preserves an apostrophe literally.
    $escapedQuote = $singleQuote + '\' + $singleQuote + $singleQuote
    return $singleQuote + $Value.Replace($singleQuote, $escapedQuote) + $singleQuote
}

try {
    if ($Help) { Show-ProductionUsage; return }
    if ([string]::IsNullOrWhiteSpace($Server)) {
        Show-ProductionUsage
        throw 'Supply -Server with the SSH account and hostname of your Linux production server.'
    }
    if ($Server -notmatch '^(?:[a-zA-Z0-9._-]+@)?(?:[a-zA-Z0-9](?:[a-zA-Z0-9.-]*[a-zA-Z0-9])?|\[[a-fA-F0-9:]+\])$') {
        throw 'Use an SSH hostname/IP, optionally prefixed with username@. Specify the port using -Port.'
    }
    if (-not $RepositoryPath.StartsWith('/') -or $RepositoryPath.StartsWith('//') -or $RepositoryPath -match '[\x00-\x1f\x7f"\\]') {
        throw '-RepositoryPath must be an absolute Linux path without control characters, double quotes or backslashes.'
    }
    if (-not (Get-Command ssh -ErrorAction SilentlyContinue)) {
        throw 'OpenSSH Client was not found. Install the Windows OpenSSH Client optional feature first.'
    }
    $sshArguments = @('-p', [string]$Port, '-o', 'ConnectTimeout=15', '-o', 'StrictHostKeyChecking=ask')
    if ($IdentityFile) {
        $key = Get-Item -LiteralPath $IdentityFile
        if ($key.PSIsContainer) { throw '-IdentityFile must refer to a private key file.' }
        $sshArguments += @('-i', $key.FullName)
    }
    $remoteCommand = 'cd -- ' + (ConvertTo-RemoteLiteral $RepositoryPath) + ' && python3 scripts/production.py start'
    $sshArguments += @('--', $Server, $remoteCommand)
    Write-Host 'Connecting to the Linux host and checking the configured production deployment...'
    & ssh @sshArguments
    if ($LASTEXITCODE -ne 0) { throw "Production startup failed (SSH/remote exit code $LASTEXITCODE). Resolve the reported prerequisite and retry; see PRODUCTION.md." }
    Write-Host 'Production startup completed. Local evaluation services were not changed.'
} catch {
    Write-Error $_ -ErrorAction Continue
    exit 1
}
