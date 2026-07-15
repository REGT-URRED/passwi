# =============================================================================
# healthcheck.ps1 — WiFi Rotator Health Monitor & Alert System
# Uso: .\scripts\healthcheck.ps1
#      .\scripts\healthcheck.ps1 -SendEmail
#      .\scripts\healthcheck.ps1 -Fix
#      .\scripts\healthcheck.ps1 -Verbose
# =============================================================================

param(
    [switch]$SendEmail,
    [switch]$Fix,
    [switch]$Verbose,
    [string]$LogFile = ""
)

$ErrorActionPreference = "Continue"
$ScriptDir   = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Split-Path -Parent $ScriptDir

if (-not $LogFile) {
    $LogFile = Join-Path $ProjectRoot "logs\healthcheck.log"
}
$RotatorLog = Join-Path $ProjectRoot "logs\rotator.log"
$StateFile  = Join-Path $ProjectRoot "state.json"
$QrFile     = Join-Path $ProjectRoot "qr\wifi_qr_actual.png"
$ConfigFile = Join-Path $ProjectRoot "config.json"
$EnvFile    = Join-Path $ProjectRoot ".env"

$Timestamp  = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
$StatusCode = 0
$Issues     = @()
$Warnings   = @()
$Info       = @()

# ─── HELPERS ────────────────────────────────────────────────────────────

function Write-Log {
    param([string]$Message, [string]$Level = "INFO")
    $line = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') [$Level] $Message"
    Add-Content -Path $LogFile -Value $line -Encoding UTF8
    $color = switch ($Level) {
        "OK"     { "Green" }
        "WARN"   { "Yellow" }
        "ERROR"  { "Red" }
        "FIX"    { "Magenta" }
        default  { "White" }
    }
    if ($Verbose -or $Level -ne "INFO") {
        Write-Host "  [$Level] $Message" -ForegroundColor $color
    }
}

function Add-Issue {
    param([string]$Check, [string]$Detail, [string]$Severity = "ERROR")
    $entry = @{ Check = $Check; Detail = $Detail; Severity = $Severity; Timestamp = $Timestamp }
    switch ($Severity) {
        "ERROR"   { $script:Issues   += $entry; $script:StatusCode = [Math]::Max($script:StatusCode, 2) }
        "WARNING" { $script:Warnings += $entry; $script:StatusCode = [Math]::Max($script:StatusCode, 1) }
        "INFO"    { $script:Info     += $entry }
    }
}

# ─── CHECK 1: Archivos de configuración ─────────────────────────────────

function Test-ConfigFiles {
    Write-Log "=== Iniciando Healthcheck ===" "INFO"
    Write-Log "Check: Archivos de configuración" "INFO"

    if (-not (Test-Path $ConfigFile)) {
        Add-Issue "config.json" "No existe config.json. Restaura desde backup." "ERROR"
        Write-Log "config.json: FALTA" "ERROR"
    } else {
        try {
            $cfg = Get-Content $ConfigFile -Raw -Encoding UTF8 | ConvertFrom-Json
            Write-Log "config.json: OK (router=$($cfg.router.type), printer=$($cfg.printer.connection))" "OK"
        } catch {
            Add-Issue "config.json" "JSON inválido: $_" "ERROR"
            Write-Log "config.json: JSON CORRUPTO" "ERROR"
        }
    }

    if (-not (Test-Path $EnvFile)) {
        Add-Issue ".env" "No existe .env. Sin credenciales del router." "ERROR"
        Write-Log ".env: FALTA" "ERROR"
    } else {
        $envContent = Get-Content $EnvFile -Raw -Encoding UTF8
        if ($envContent -match "ROUTER_PASSWORD=mi_password_segura") {
            Add-Issue ".env" "ROUTER_PASSWORD tiene valor por defecto. Configúrala." "WARNING"
            Write-Log ".env: Contraseña por defecto" "WARN"
        } else {
            Write-Log ".env: OK (ROUTER_PASSWORD configurada)" "OK"
        }
    }
}

# ─── CHECK 2: state.json ────────────────────────────────────────────────

function Test-StateFile {
    Write-Log "Check: state.json" "INFO"

    if (-not (Test-Path $StateFile)) {
        Add-Issue "state.json" "No existe. Se generará en la primera rotación." "WARNING"
        Write-Log "state.json: NO EXISTE" "WARN"
        return
    }

    try {
        $state = Get-Content $StateFile -Raw -Encoding UTF8 | ConvertFrom-Json
        $lastDate = $state.last_rotation_date
        $hoy = (Get-Date).ToString("yyyy-MM-dd")
        $lastTimestamp = $state.timestamp

        Write-Log "state.json: Última rotación: $lastDate (hoy: $hoy)" "INFO"

        if ($lastDate -eq $hoy) {
            Write-Log "state.json: Rotación de hoy COMPLETADA" "OK"
        } else {
            $daysSince = (New-TimeSpan -Start (Get-Date $lastDate) -End (Get-Date)).Days
            Add-Issue "state.json" "Última rotación fue hace $daysSince días ($lastDate). Hoy NO se ha rotado." "WARNING"
            Write-Log "state.json: Rotación PENDIENTE (última: $lastDate)" "WARN"
        }
    } catch {
        Add-Issue "state.json" "JSON inválido: $_" "ERROR"
        Write-Log "state.json: JSON CORRUPTO" "ERROR"
    }
}

# ─── CHECK 3: QR File ──────────────────────────────────────────────────

function Test-QrFile {
    Write-Log "Check: QR File" "INFO"

    if (-not (Test-Path $QrFile)) {
        Add-Issue "QR" "qr/wifi_qr_actual.png no existe." "ERROR"
        Write-Log "qr/wifi_qr_actual.png: NO EXISTE" "ERROR"
        return
    }

    $qrInfo = Get-Item $QrFile
    $qrAge = (New-TimeSpan -Start $qrInfo.LastWriteTime -End (Get-Date)).TotalHours
    $qrSize = [math]::Round($qrInfo.Length / 1KB, 1)

    Write-Log "QR: $qrSize KB, modificado hace $([math]::Round($qrAge, 1)) horas" "INFO"

    if ($qrAge -gt 30) {
        Add-Issue "QR" "QR tiene más de 30 horas ($([math]::Round($qrAge, 0)) h). Puede estar desactualizado." "WARNING"
        Write-Log "QR: Antigüedad elevada ($([math]::Round($qrAge, 0)) h)" "WARN"
    } elseif ($qrAge -lt 0.5) {
        Write-Log "QR: Generado recientemente." "OK"
    }

    if ($qrSize -lt 0.1) {
        Add-Issue "QR" "QR es sospechosamente pequeño ($qrSize KB). Puede estar corrupto." "WARNING"
        Write-Log "QR: Tamaño anómalo ($qrSize KB)" "WARN"
    }
}

# ─── CHECK 4: Log de rotación ──────────────────────────────────────────

function Test-RotatorLog {
    Write-Log "Check: Log de rotación" "INFO"

    if (-not (Test-Path $RotatorLog)) {
        Add-Issue "Log" "logs/rotator.log no existe." "WARNING"
        Write-Log "rotator.log: NO EXISTE" "WARN"
        return
    }

    # Leer últimas 100 líneas
    $lines = Get-Content $RotatorLog -Tail 100 -Encoding UTF8
    $totalLines = (Get-Content $RotatorLog).Count

    # Buscar errores recientes (últimas 24h)
    $recentErrors = $lines | Where-Object {
        $_ -match "\[ERROR\]|\[CRITICAL\]|Fallo|falló|No se pudo"
    }

    # Buscar última rotación exitosa en el log
    $lastSuccess = $lines | Where-Object { $_ -match "Flujo de rotacion y generacion finalizado con exito" } | Select-Object -Last 1

    Write-Log "rotator.log: $totalLines líneas totales" "INFO"

    if ($lastSuccess) {
        if ($lastSuccess -match '^(\d{4}-\d{2}-\d{2})') {
            $successDate = $matches[1]
            Write-Log "rotator.log: Última rotación exitosa: $successDate" "INFO"
            if ($successDate -ne (Get-Date).ToString("yyyy-MM-dd")) {
                Add-Issue "Log" "Última rotación exitosa registrada: $successDate. Puede que hoy no se haya ejecutado." "WARNING"
            }
        }
    } else {
        Add-Issue "Log" "No se encontró ninguna rotación exitosa en las últimas 100 líneas." "WARNING"
        Write-Log "rotator.log: Sin registros de rotación exitosa reciente" "WARN"
    }

    if ($recentErrors.Count -gt 0) {
        $lastError = $recentErrors | Select-Object -Last 1
        Add-Issue "Log" "Se encontraron $($recentErrors.Count) errores en el log reciente. Último: $($lastError.Substring(0, [Math]::Min(120, $lastError.Length)))" "ERROR"
        Write-Log "rotator.log: $($recentErrors.Count) errores detectados" "ERROR"
    }
}

# ─── CHECK 5: Conectividad con Router ──────────────────────────────────

function Test-RouterConnectivity {
    Write-Log "Check: Conectividad con router" "INFO"

    if (-not (Test-Path $ConfigFile)) { return }

    try {
        $cfg = Get-Content $ConfigFile -Raw -Encoding UTF8 | ConvertFrom-Json
        $routerIp = $cfg.router.ip
        $routerType = $cfg.router.type

        if ($routerType -eq "mock") {
            Write-Log "Router: Modo MOCK — no se verifica conectividad." "INFO"
            return
        }

        $ping = Test-Connection -ComputerName $routerIp -Count 1 -Quiet -ErrorAction SilentlyContinue
        if ($ping) {
            Write-Log "Router ($routerIp): Responde a ping." "OK"
        } else {
            Add-Issue "Router" "Router ($routerIp) NO responde a ping." "WARNING"
            Write-Log "Router ($routerIp): SIN RESPUESTA" "WARN"
        }
    } catch {
        Add-Issue "Router" "No se pudo leer config.json para verificar router." "ERROR"
        Write-Log "Router: Error al leer config" "ERROR"
    }
}

# ─── CHECK 6: Dependencias Python ──────────────────────────────────────

function Test-PythonDependencies {
    Write-Log "Check: Dependencias Python" "INFO"

    $pythonExe = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
    if (-not (Test-Path $pythonExe)) {
        # Fallback a python del sistema
        $pythonExe = (Get-Command python -ErrorAction SilentlyContinue).Source
    }
    if (-not $pythonExe) {
        Add-Issue "Python" "Python no encontrado en el sistema." "ERROR"
        Write-Log "Python: NO ENCONTRADO" "ERROR"
        return
    }

    $modules = @("qrcode", "paramiko", "escpos", "dotenv")
    foreach ($mod in $modules) {
        $result = & $pythonExe -c "import $mod; print('OK')" 2>&1
        if ($result -eq "OK") {
            Write-Log "Python/$mod: OK" "INFO"
        } else {
            Add-Issue "Python/$mod" "Módulo '$mod' no instalado. Ejecuta: pip install $mod" "ERROR"
            Write-Log "Python/$mod: FALTA" "ERROR"
        }
    }
}

# ─── CHECK 7: Tareas programadas ───────────────────────────────────────

function Test-ScheduledTasks {
    Write-Log "Check: Tareas programadas" "INFO"

    $tasks = @("WiFiRotator-Daily", "WiFiRotator-Catchup")
    foreach ($taskName in $tasks) {
        try {
            $task = Get-ScheduledTask -TaskName $taskName -ErrorAction Stop
            $status = if ($task.State -eq "Ready") { "OK" } else { "WARN" }
            Write-Log "Task Scheduler/$taskName: Estado=$($task.State)" $status
            if ($task.State -ne "Ready") {
                Add-Issue "TaskScheduler" "Tarea '$taskName' no está Ready (Estado: $($task.State))" "WARNING"
            }
        } catch {
            Add-Issue "TaskScheduler" "Tarea '$taskName' NO EXISTE en el Task Scheduler." "WARNING"
            Write-Log "Task Scheduler/$taskName: NO EXISTE — ejecuta install.ps1" "WARN"
        }
    }
}

# ─── AUTO-FIX ──────────────────────────────────────────────────────────

function Invoke-AutoFix {
    if (-not $Fix) { return }
    Write-Log "=== Iniciando Auto-Fix ===" "FIX"

    foreach ($issue in $Issues) {
        Write-Log "Procesando: $($issue.Check) — $($issue.Detail)" "FIX"

        if ($issue.Check -eq "Python" -and $issue.Detail -match "no encontrado") {
            Write-Log "Auto-Fix: No se puede instalar Python automáticamente." "WARN"
        }

        if ($issue.Check -match "Python/(.+)" -and $issue.Detail -match "no instalado") {
            $mod = $Matches[1]
            Write-Log "Auto-Fix: Intentando instalar $mod..." "FIX"
            $pipExe = Join-Path $ProjectRoot ".venv\Scripts\pip.exe"
            if (Test-Path $pipExe) {
                & $pipExe install $mod 2>&1 | Out-Null
                if ($LASTEXITCODE -eq 0) {
                    Write-Log "Auto-Fix: $mod instalado correctamente." "OK"
                } else {
                    Write-Log "Auto-Fix: Falló instalación de $mod." "ERROR"
                }
            }
        }
    }
}

# ─── EMAIL ALERT ───────────────────────────────────────────────────────

function Send-AlertEmail {
    if (-not $SendEmail) { return }

    if ($StatusCode -eq 0) {
        Write-Log "Email: Estado OK — no se envía alerta." "INFO"
        return
    }

    Write-Log "Preparando alerta por email..." "INFO"

    if (-not (Test-Path $EnvFile)) {
        Write-Log "Email: No se puede enviar — .env no existe." "ERROR"
        return
    }

    $envVars = @{}
    Get-Content $EnvFile | Where-Object { $_ -notmatch '^\s*#' -and $_ -match '=' } | ForEach-Object {
        $parts = $_ -split '=', 2
        if ($parts.Count -eq 2) {
            $envVars[$parts[0].Trim()] = $parts[1].Trim()
        }
    }

    $smtpHost = $envVars['SMTP_HOST']
    $smtpPort = $envVars['SMTP_PORT']
    $smtpUser = $envVars['SMTP_USER']
    $smtpPass = $envVars['SMTP_PASS']
    $alertTo  = $envVars['ALERT_EMAIL_TO']

    if (-not $smtpHost -or -not $alertTo) {
        Write-Log "Email: Configuración SMTP incompleta en .env" "WARN"
        return
    }

    $subject = if ($StatusCode -eq 2) { "[CRÍTICO] WiFi Rotator — Fallos detectados" }
               else { "[WARNING] WiFi Rotator — Advertencias" }

    $body = @"
WiFi Rotator Healthcheck — $Timestamp
────────────────────────────────────────
Estado: $(if ($StatusCode -eq 2) { 'CRÍTICO' } else { 'WARNING' })
Código: $StatusCode

Errores ($($Issues.Count)):
$($Issues | ForEach-Object { "  - [$($_.Check)] $($_.Detail)" } | Out-String)

Advertencias ($($Warnings.Count)):
$($Warnings | ForEach-Object { "  - [$($_.Check)] $($_.Detail)" } | Out-String)

Proyecto: $ProjectRoot
Revisa el log completo en: $LogFile
"@

    try {
        $smtp = New-Object Net.Mail.SmtpClient($smtpHost, $smtpPort)
        $smtp.EnableSsl = $true
        $smtp.Credentials = New-Object System.Net.NetworkCredential($smtpUser, $smtpPass)
        $msg = New-Object Net.Mail.MailMessage($smtpUser, $alertTo, $subject, $body)
        $smtp.Send($msg)
        Write-Log "Email: Alerta enviada a $alertTo" "OK"
    } catch {
        Write-Log "Email: Error al enviar: $_" "ERROR"
    }
}

# ─── MAIN ──────────────────────────────────────────────────────────────

try {
    Write-Host ""
    Write-Host "╔══════════════════════════════════════╗" -ForegroundColor Cyan
    Write-Host "║  WiFi Rotator — Healthcheck v1.0    ║" -ForegroundColor Cyan
    Write-Host "╚══════════════════════════════════════╝" -ForegroundColor Cyan
    Write-Host "  Proyecto: $ProjectRoot" -ForegroundColor DarkGray
    Write-Host "  $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')" -ForegroundColor DarkGray
    Write-Host ""

    Test-ConfigFiles
    Test-StateFile
    Test-QrFile
    Test-RotatorLog
    Test-RouterConnectivity
    Test-PythonDependencies
    Test-ScheduledTasks

    Invoke-AutoFix
    Send-AlertEmail

    # ── Resumen ──
    Write-Host ""
    Write-Host "════════════════════════════════════════" -ForegroundColor White
    Write-Host "  RESULTADO DEL HEALTHCHECK" -ForegroundColor White
    Write-Host "════════════════════════════════════════" -ForegroundColor White
    Write-Host "  Errores:     $($Issues.Count)" -ForegroundColor $(if ($Issues.Count -gt 0) { "Red" } else { "Green" })
    Write-Host "  Advertencias: $($Warnings.Count)" -ForegroundColor $(if ($Warnings.Count -gt 0) { "Yellow" } else { "Green" })
    Write-Host "  Estado:      $(if ($StatusCode -eq 0) { '✅ SALUDABLE' } elseif ($StatusCode -eq 1) { '⚠️  WARNING' } else { '🔴 CRÍTICO' })"
    Write-Host "  Log:         $LogFile" -ForegroundColor DarkGray
    Write-Host ""

    exit $StatusCode

} catch {
    Write-Host "[FATAL] $_" -ForegroundColor Red
    exit 2
}
