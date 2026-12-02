param(
    [string]$ArchivePath,
    [string]$BackupDirectory,
    [ValidateRange(1, 65535)]
    [int]$ApiPort = 8000
)

$ErrorActionPreference = "Stop"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$python = Join-Path $root "backend\.venv\Scripts\python.exe"
$restoreScript = Join-Path $root "backend\scripts\restore_cloud_backup.py"
$syncDirectoryFile = Join-Path $root "data\google-drive-sync-directory.txt"

if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
    $uv = Get-Command uv -ErrorAction SilentlyContinue
    if ($null -eq $uv) {
        throw "Python n'est pas configure. Installez uv, puis lancez uv sync --project backend --locked."
    }
    Write-Host "Installation des dependances Python verrouillees..."
    & $uv.Source sync --project (Join-Path $root "backend") --locked
    if ($LASTEXITCODE -ne 0) {
        throw "Impossible d'installer les dependances du backend."
    }
}

if ([string]::IsNullOrWhiteSpace($BackupDirectory)) {
    if (Test-Path -LiteralPath $syncDirectoryFile -PathType Leaf) {
        $BackupDirectory = (Get-Content -LiteralPath $syncDirectoryFile -Raw).Trim()
    } else {
        $BackupDirectory = Join-Path $env:USERPROFILE "Documents\Gdrive\AniNote\Saves"
    }
}

if ([string]::IsNullOrWhiteSpace($ArchivePath)) {
    if (-not (Test-Path -LiteralPath $BackupDirectory -PathType Container)) {
        throw "Dossier de sauvegardes introuvable : $BackupDirectory. Utilisez -BackupDirectory ou -ArchivePath."
    }
    $archives = @(
        Get-ChildItem -LiteralPath $BackupDirectory -Filter "aninote-backup-*.encrypted.zip" -File |
            Sort-Object LastWriteTime -Descending
    )
    if ($archives.Count -eq 0) {
        throw "Aucune archive AniNote chiffree trouvee dans : $BackupDirectory"
    }

    Write-Host "Choisissez l'archive a restaurer :"
    for ($index = 0; $index -lt $archives.Count; $index++) {
        Write-Host "[$($index + 1)] $($archives[$index].Name) - $($archives[$index].LastWriteTime)"
    }
    $selection = Read-Host "Numero de l'archive"
    $selectedIndex = 0
    if (-not [int]::TryParse($selection, [ref]$selectedIndex) -or
        $selectedIndex -lt 1 -or $selectedIndex -gt $archives.Count) {
        throw "Selection d'archive invalide."
    }
    $ArchivePath = $archives[$selectedIndex - 1].FullName
}

try {
    $archive = (Resolve-Path -LiteralPath $ArchivePath -ErrorAction Stop).Path
} catch {
    throw "Fichier de sauvegarde introuvable : $ArchivePath"
}
if (-not $archive.EndsWith(".encrypted.zip", [StringComparison]::OrdinalIgnoreCase)) {
    throw "Selectionnez une archive AniNote .encrypted.zip."
}

Write-Host ""
Write-Host "Cette operation va remplacer les deux bases SQLite et les couvertures locales."
Write-Host "Les autres reglages et fichiers du dossier data seront conserves."
Write-Host "Fermez le backend AniNote ; si le port $ApiPort ecoute, l'operation sera refusee."
Write-Host "Archive : $archive"
$confirmation = Read-Host "Pour confirmer, tapez RESTAURER"
if ($confirmation -cne "RESTAURER") {
    Write-Host "Restauration annulee."
    return
}

if (-not [string]::IsNullOrEmpty($env:ANINOTE_BACKUP_PASSWORD)) {
    throw "ANINOTE_BACKUP_PASSWORD est deja defini dans cette session. Retirez-le puis relancez le script."
}
$password = Read-Host "Mot de passe de chiffrement" -AsSecureString
if ($password.Length -lt 12) {
    throw "Le mot de passe doit contenir au moins 12 caracteres."
}

$passwordBstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($password)
try {
    $env:ANINOTE_BACKUP_PASSWORD =
        [Runtime.InteropServices.Marshal]::PtrToStringBSTR($passwordBstr)
    & $python $restoreScript --archive $archive --api-port $ApiPort
    if ($LASTEXITCODE -ne 0) {
        throw "La restauration a echoue. Les erreurs ci-dessus indiquent la cause."
    }
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($passwordBstr)
    Remove-Item Env:\ANINOTE_BACKUP_PASSWORD -ErrorAction SilentlyContinue
}
