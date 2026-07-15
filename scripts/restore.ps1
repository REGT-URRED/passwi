# =============================================================================
# restore.ps1 — WiFi Rotator Configuration Restore / Rollback
# Uso: .\scripts\restore.ps1 -BackupName "backup_20260715_120000"
#      .\scripts\restore.ps1 -Latest
#      .\scripts\restore.ps1 -List
# =============================================================================

param(
    [string]$BackupName = "",
    [switch]$Latest,
    [switch]$List,
    [switch]$Force
)

$ErrorActionPreference = "Stop"
$ScriptDir   = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Split-Path -Parent $ScriptDir
$BackupRoot  = Join-Path $ProjectRoot "backups"

$RestorableFiles = @("config.json", ".env", "state.json")

# ─── FUNCIONES ──────────────────────────────────────────────────────────

function Get-BackupDirectory {
    param([string]$Name, [bool]$UseLatest)

    if (-not (Test-Path $BackupRoot)) {
        throw "No existe el directorio de backups: $BackupRoot"
    }

    $backups = Get-ChildItem -Path $BackupRoot -Directory -ErrorAction SilentlyContinue |
               Sort-Object Name -Descending

    if (-not $backups) {
        throw "No se encontraron backups en: $BackupRoot"
    }

    if ($UseLatest) {
        return $backups[0].FullName
    }

    if ($Name) {
        # Buscar coincidencia exacta o parcial
        $match = $backups | Where-Object { $_.Name -eq $Name } | Select-Object -First 1
        if (-not $match) {
            # Búsqueda parcial
            $match = $backups | Where-Object { $_.Name -like "*$Name*" } | Select-Object -First 1
        }
        if (-not $match) {
            throw "No se encontró backup con nombre: $Name"
        }
        return $match.FullName
    }

    throw "Debes especificar -BackupName <nombre> o usar -Latest"
}

function Show-RestorePreview {
    param([string]$BackupDir)
    $metaFile = Join-Path $BackupDir "backup_metadata.json"

    Write-Host ""
    Write-Host "╔══════════════════════════════════════╗" -ForegroundColor Magenta
    Write-Host "║  WiFi Rotator — Previa de Restore    ║" -ForegroundColor Magenta
    Write-Host "╚══════════════════════════════════════╝" -ForegroundColor Magenta
    Write-Host ""
    Write-Host "  📁 Backup: $(Split-Path $BackupDir -Leaf)" -ForegroundColor Cyan

    if (Test-Path $metaFile) {
        $meta = Get-Content $metaFile -Raw -Encoding UTF8 | ConvertFrom-Json
        Write-Host "  📅 Creado:  $($meta.created_at)"
        Write-Host "  👤 Por:     $($meta.created_by)"
        Write-Host "  🖥️  Host:    $($meta.hostname)"
    }

    Write-Host ""
    Write-Host "  Archivos que se restaurarán:" -ForegroundColor Yellow

    foreach ($file in $RestorableFiles) {
        $backupFile = Join-Path $BackupDir $file
        $currentFile = Join-Path $ProjectRoot $file

        if (Test-Path $backupFile) {
            $size = [math]::Round((Get-Item $backupFile).Length / 1KB, 1)
            $currentState = if (Test-Path $currentFile) { " (sobrescribirá existente)" } else { " (nuevo)" }
            Write-Host "    ✅ $file → $size KB$currentState" -ForegroundColor Green
        } else {
            Write-Host "    ❌ $file → NO EXISTE en el backup" -ForegroundColor Red
        }
    }

    Write-Host ""
}

function Invoke-Restore {
    param([string]$BackupDir)

    Show-RestorePreview -BackupDir $BackupDir

    if (-not $Force) {
        $confirm = Read-Host "  ¿Restaurar estos archivos? (s/N)"
        if ($confirm -notmatch '^[sSyY]') {
            Write-Host "  Restauración cancelada." -ForegroundColor DarkGray
            return
        }
    }

    # Crear backup de seguridad antes de restaurar
    $preRestoreBackup = Join-Path $BackupRoot "backup_pre_restore_$(Get-Date -Format 'yyyyMMdd_HHmmss')"
    New-Item -ItemType Directory -Path $preRestoreBackup -Force | Out-Null

    Write-Host ""
    Write-Host "  🔒 Backup de seguridad creado en: $(Split-Path $preRestoreBackup -Leaf)" -ForegroundColor Yellow

    $ok = 0; $fail = 0

    foreach ($file in $RestorableFiles) {
        $backupFile = Join-Path $BackupDir $file
        $currentFile = Join-Path $ProjectRoot $file
        $safetyFile = Join-Path $preRestoreBackup $file

        if (-not (Test-Path $backupFile)) {
            Write-Host "  ⏭️  $file — no existe en backup, se omite." -ForegroundColor DarkGray
            continue
        }

        try {
            # Guardar versión actual como respaldo de seguridad
            if (Test-Path $currentFile) {
                Copy-Item -Path $currentFile -Destination $safetyFile -Force
            }

            # Restaurar desde backup
            Copy-Item -Path $backupFile -Destination $currentFile -Force
            Write-Host "  ✅ $file — restaurado correctamente" -ForegroundColor Green
            $ok++
        } catch {
            Write-Host "  ❌ $file — error: $_" -ForegroundColor Red
            $fail++
        }
    }

    Write-Host ""
    Write-Host "  ─────────────────────────────────────" -ForegroundColor DarkGray
    Write-Host "  Resultado: $ok restaurados, $fail fallos" -ForegroundColor White

    if ($fail -gt 0) {
        Write-Host "  ⚠️  Algunos archivos fallaron. Revisa errores arriba." -ForegroundColor Yellow
    } else {
        Write-Host "  ✅ Restauración completada." -ForegroundColor Green
        Write-Host "  💡 Los archivos anteriores se guardaron en: $preRestoreBackup" -ForegroundColor DarkGray
    }

    Write-Host ""
    Write-Host "  Próximo paso recomendado:" -ForegroundColor Yellow
    Write-Host "    .\scripts\healthcheck.ps1 -Verbose" -ForegroundColor White
    Write-Host ""
}

# ─── MAIN ──────────────────────────────────────────────────────────────

if ($List) {
    # Delegar a backup.ps1 -List
    & (Join-Path $ScriptDir "backup.ps1") -List
    exit
}

try {
    if ($Latest) {
        $backupDir = Get-BackupDirectory -Name "" -UseLatest $true
    } elseif ($BackupName) {
        $backupDir = Get-BackupDirectory -Name $BackupName -UseLatest $false
    } else {
        Write-Host "╔══════════════════════════════════════╗" -ForegroundColor Magenta
        Write-Host "║  WiFi Rotator — Restauración         ║" -ForegroundColor Magenta
        Write-Host "╚══════════════════════════════════════╝" -ForegroundColor Magenta
        Write-Host ""
        Write-Host "  Uso:" -ForegroundColor White
        Write-Host "    .\scripts\restore.ps1 -BackupName ""backup_20260715_120000""" -ForegroundColor DarkGray
        Write-Host "    .\scripts\restore.ps1 -Latest" -ForegroundColor DarkGray
        Write-Host "    .\scripts\restore.ps1 -List" -ForegroundColor DarkGray
        Write-Host ""
        exit 1
    }

    Invoke-Restore -BackupDir $backupDir

} catch {
    Write-Host "`n  ❌ ERROR: $_" -ForegroundColor Red
    exit 1
}
