param(
    [ValidateRange(1, 365)]
    [int]$Retention = 5
)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $root
$passwordPath = Join-Path $root "data\google-drive-backup-password.dpapi"
$syncDirectoryPath = Join-Path $root "data\google-drive-sync-directory.txt"
$logDirectory = Join-Path $root "data\backups"
$logPath = Join-Path $logDirectory "google-drive-backup.log"

if (-not (Test-Path -LiteralPath $passwordPath -PathType Leaf)) {
    throw "Le secret DPAPI manque. Relancez scripts\setup-google-backup.ps1."
}
if (-not (Test-Path -LiteralPath $syncDirectoryPath -PathType Leaf)) {
    throw "Le chemin Google Drive manque. Relancez scripts\setup-google-backup.ps1."
}

$syncDirectory = (Get-Content -LiteralPath $syncDirectoryPath -Raw).Trim()
if (-not (Test-Path -LiteralPath $syncDirectory -PathType Container)) {
    throw "Le dossier Google Drive synchronise est inaccessible : $syncDirectory"
}

$protectedPassword = (Get-Content -LiteralPath $passwordPath -Raw).Trim()
$securePassword = $protectedPassword |
    ConvertTo-SecureString
$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($securePassword)
$transcriptStarted = $false
try {
    New-Item -ItemType Directory -Path $logDirectory -Force | Out-Null
    Start-Transcript -Path $logPath -Append | Out-Null
    $transcriptStarted = $true
    $env:ANINOTE_BACKUP_PASSWORD = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr)
    & $root\backend\.venv\Scripts\python.exe `
        $root\backend\scripts\cloud_backup.py `
        --sync-directory $syncDirectory `
        --retention $Retention

    if ($LASTEXITCODE -ne 0) {
        throw "La sauvegarde Google Drive a echoue."
    }
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
    Remove-Item Env:\ANINOTE_BACKUP_PASSWORD -ErrorAction SilentlyContinue
    if ($transcriptStarted) {
        Stop-Transcript | Out-Null
    }
}
