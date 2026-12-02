param(
    [ValidatePattern('^([01]?[0-9]|2[0-3]):[0-5][0-9]$')]
    [string]$DailyTime = "09:00",
    [string]$SyncDirectory = (Join-Path $env:USERPROFILE "Documents\Gdrive\AniNote")
)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$passwordFile = Join-Path $root "data\google-drive-backup-password.dpapi"
$syncDirectoryFile = Join-Path $root "data\google-drive-sync-directory.txt"
$backupScript = Join-Path $root "scripts\backup-to-google.ps1"

try {
    $syncDirectory = (Resolve-Path -LiteralPath $SyncDirectory -ErrorAction Stop).Path
} catch {
    throw "Le dossier de synchronisation Google Drive est inaccessible : $SyncDirectory"
}

if (-not (Test-Path -LiteralPath $syncDirectory -PathType Container)) {
    throw "Le chemin doit pointer vers un dossier Google Drive synchronise."
}

Set-Content -LiteralPath $syncDirectoryFile -Value $syncDirectory -Encoding UTF8
Write-Host "Les archives seront placees directement dans : $syncDirectory"

if (-not (Test-Path -LiteralPath $passwordFile -PathType Leaf)) {
    $password = Read-Host "Mot de passe de chiffrement (12 caracteres minimum)" -AsSecureString
    if ($password.Length -lt 12) {
        throw "Le mot de passe doit contenir au moins 12 caracteres."
    }
    $confirmation = Read-Host "Confirmez le mot de passe de chiffrement" -AsSecureString
    $passwordBstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($password)
    $confirmationBstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($confirmation)
    try {
        if (
            [Runtime.InteropServices.Marshal]::PtrToStringBSTR($passwordBstr) -cne
            [Runtime.InteropServices.Marshal]::PtrToStringBSTR($confirmationBstr)
        ) {
            throw "Les mots de passe ne correspondent pas."
        }
    } finally {
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($passwordBstr)
        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($confirmationBstr)
    }

    $password | ConvertFrom-SecureString |
        Set-Content -LiteralPath $passwordFile -Encoding ASCII
} else {
    Write-Host "Le mot de passe DPAPI existant sera conserve."
}

$action = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$backupScript`" -Retention 5" `
    -WorkingDirectory $root
$trigger = New-ScheduledTaskTrigger -Daily -At $DailyTime
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable
$principal = New-ScheduledTaskPrincipal `
    -UserId "$env:USERDOMAIN\$env:USERNAME" `
    -LogonType Interactive `
    -RunLevel Limited

Register-ScheduledTask `
    -TaskName "AniNote Daily Google Backup" `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Principal $principal `
    -Force | Out-Null

& $backupScript -Retention 5
Write-Host "Archive locale validee et tache quotidienne configuree a $DailyTime."
