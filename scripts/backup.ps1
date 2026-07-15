# =============================================================================
# backup.ps1 — WiFi Rotator Configuration Backup
# Uso: .\scripts\backup.ps1
#      .\scripts\backup.ps1 -Name "pre_cambio_router"
#      .\scripts\backup.ps1 -List
# =============================================================================

param(
    [string]$Name = "",
    [switch]$List
)

$ErrorActionPreference = "Stop"
$ScriptDir   = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Split-Path -Parent $ScriptDir
$BackupRoot  = Join-Path $ProjectRoot "backups"

# Archivos a respaldar
$FilesToBackup = @(
    @{ Source = "config.json"; Required = $true  }
    @{ Source = ".env";        Required = $true  }
    @{ Source = "state.json";  Required = $false }
)

# ─── FUNCIONES ──────────────────────────────────────────────────────────

function Get-BackupPath {
    param([string]$BackupName)
    $timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
    if ($BackupName) {
        $folderName = "backup_${timestamp}_$BackupName"
    } else {
        $folderName = "backup_${timestamp}"
    }
    return Join-Path $BackupRoot $folderName
}

function Write-BackupMetadata {
    param([string]$BackupDir, [string]$BackupName)
    $meta = @{
        backup_name      = $BackupName
        created_at        = (Get-Date -Format "yyyy-MM-dd HH:mm:ss")
        created_by        = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
        hostname          = [System.Net.Dns]::GetHostName()
        project_root      = $ProjectRoot
        files_backed_up   = @()
    }

    foreach ($file in $FilesToBackup) {
        $sourcePath = Join-Path $ProjectRoot $file.Source
        if (Test-Path $sourcePath) {
            $meta.files_backed_up += @{
                name = $file.Source
                size = (Get-Item $sourcePath).Length
                hash = (Get-FileHash $sourcePath -Algorithm SHA256).Hash
            }
        }
    }

    $metaPath = Join-Path $BackupDir "backup_metadata.json"
    $meta | ConvertTo-Json -Depth 3 | Set-Content -Path $metaPath -Encoding UTF8
}

function New-Backup {
    $backupDir = Get-BackupPath -BackupName $Name

    if (Test-Path $backupDir) {
        Write-Warning "El directorio de backup ya existe: $backupDir"
        $backupDir = $backupDir + "_" + (Get-Random -Minimum 1000 -Maximum 9999)
    }

    Write-Host ""
    Write-Host "╔══════════════════════════════════════╗" -ForegroundColor Yellow
    Write-Host "║  WiFi Rotator — Backup de Config     ║" -ForegroundColor Yellow
    Write-Host "╚══════════════════════════════════════╝" -ForegroundColor Yellow
    Write-Host ""

    New-Item -ItemType Directory -Path $backupDir -Force | Out-Null
    Write-Host "  📁 Backup: $backupDir" -ForegroundColor Cyan
    Write-Host ""

    $ok = 0; $skip = 0; $fail = 0

    foreach ($file in $FilesToBackup) {
        $source = Join-Path $ProjectRoot $file.Source
        $dest   = Join-Path $backupDir $file.Source

        if (-not (Test-Path $source)) {
            if ($file.Required) {
                Write-Host "  ❌ FALTA: $($file.Source) (archivo requerido no encontrado)" -ForegroundColor Red
                $fail++
            } else {
                Write-Host "  ⏭️  OMITIDO: $($file.Source) (no existe, no es requerido)" -ForegroundColor DarkGray
                $skip++
            }
            continue
        }

        try {
            Copy-Item -Path $source -Destination $dest -Force
            $size = (Get-Item $source).Length
            $sizeKB = [math]::Round($size / 1KB, 1)
            Write-Host "  ✅ $($file.Source) → $sizeKB KB" -ForegroundColor Green
            $ok++
        } catch {
            Write-Host "  ❌ ERROR copiando $($file.Source): $_" -ForegroundColor Red
            $fail++
        }
    }

    Write-BackupMetadata -BackupDir $backupDir -BackupName $Name

    Write-Host ""
    Write-Host "  ─────────────────────────────────────" -ForegroundColor DarkGray
    Write-Host "  Resultado: $ok copiados, $skip omitidos, $fail fallos" -ForegroundColor White

    if ($fail -gt 0) {
        Write-Host "  ⚠️  Algunos archivos no se respaldaron correctamente." -ForegroundColor Yellow
    } else {
        Write-Host "  ✅ Backup completado exitosamente." -ForegroundColor Green
    }

    $totalBackups = (Get-ChildItem -Path $BackupRoot -Directory -ErrorAction SilentlyContinue).Count
    Write-Host "  📊 Total de backups almacenados: $totalBackups" -ForegroundColor DarkGray
    Write-Host ""
}

function Show-BackupList {
    Write-Host ""
    Write-Host "╔══════════════════════════════════════╗" -ForegroundColor Yellow
    Write-Host "║  WiFi Rotator — Backups Disponibles  ║" -ForegroundColor Yellow
    Write-Host "╚══════════════════════════════════════╝" -ForegroundColor Yellow
    Write-Host ""

    $backups = Get-ChildItem -Path $BackupRoot -Directory -ErrorAction SilentlyContinue | Sort-Object Name -Descending

    if (-not $backups) {
        Write-Host "  No se encontraron backups." -ForegroundColor DarkGray
        Write-Host ""
        return
    }

    Write-Host "  Directorio de backups: $BackupRoot" -ForegroundColor DarkGray
    Write-Host ""
    Write-Host "  #   Nombre                            Fecha       Archivos" -ForegroundColor Cyan
    Write-Host "  ─── ───────────────────────────────── ──────────  ────────" -ForegroundColor Cyan

    $i = 1
    foreach ($backup in $backups) {
        $created = $backup.LastWriteTime.ToString("yyyy-MM-dd HH:mm")
        $files   = (Get-ChildItem -Path $backup.FullName -File).Count
        $name    = $backup.Name
        if ($name.Length -gt 33) { $name = $name.Substring(0, 30) + "..." }
        Write-Host ("  {0,-3} {1,-33} {2,-11} {3} archivos" -f $i, $name, $created, $files)
        $i++
    }

    Write-Host ""
    Write-Host "  Para restaurar: .\scripts\restore.ps1 -BackupName <nombre>" -ForegroundColor DarkGray
    Write-Host ""
}

# ─── MAIN ──────────────────────────────────────────────────────────────

if (-not (Test-Path $BackupRoot)) {
    New-Item -ItemType Directory -Path $BackupRoot -Force | Out-Null
}

if ($List) {
    Show-BackupList
} else {
    # Backup previo automático (si existe config.json)
    if (Test-Path (Join-Path $ProjectRoot "config.json")) {
        Write-Host "  ℹ️  Creando backup de seguridad..." -ForegroundColor DarkGray
    }
    New-Backup
}
