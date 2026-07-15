# =============================================================================
# install.ps1 — WiFi Rotator Setup Guiado para Windows
# Uso: .\scripts\install.ps1
#      .\scripts\install.ps1 -NonInteractive
#      .\scripts\install.ps1 -SkipPrinter
#      .\scripts\install.ps1 -WhatIf
# =============================================================================

param(
    [switch]$NonInteractive,
    [switch]$SkipPrinter,
    [switch]$WhatIf
)

$ErrorActionPreference = "Stop"
$Host.UI.RawUI.WindowTitle = "WiFi Rotator — Instalador Automático"

# ─── 0. VARIABLES GLOBALES ───────────────────────────────────────────────
$ScriptDir   = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Split-Path -Parent $ScriptDir
$VenPath     = Join-Path $ProjectRoot ".venv"
$ConfigFile  = Join-Path $ProjectRoot "config.json"
$EnvFile     = Join-Path $ProjectRoot ".env"
$EnvTemplate = Join-Path $ProjectRoot ".env.example"
$ReqFile     = Join-Path $ProjectRoot "requirements.txt"

$PythonExe   = Join-Path $VenPath "Scripts\python.exe"
$PipExe      = Join-Path $VenPath "Scripts\pip.exe"

# ─── 1. BANNER Y VERIFICACIÓN DE PERMISOS ──────────────────────────────

function Write-Banner {
    Clear-Host
    Write-Host "╔══════════════════════════════════════════════════════════════╗" -ForegroundColor Cyan
    Write-Host "║          WiFi Rotator — Instalador Automático v1.0          ║" -ForegroundColor Cyan
    Write-Host "║   Rotación de contraseña WiFi + QR + Impresión de Baucher  ║" -ForegroundColor Cyan
    Write-Host "╚══════════════════════════════════════════════════════════════╝" -ForegroundColor Cyan
    Write-Host ""
}

function Test-Administrator {
    $identity = [System.Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object System.Security.Principal.WindowsPrincipal($identity)
    return $principal.IsInRole([System.Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Write-Step {
    param([string]$Message, [string]$Status = "INFO")
    $color = switch ($Status) {
        "OK"    { "Green" }
        "WARN"  { "Yellow" }
        "ERROR" { "Red" }
        "INFO"  { "Cyan" }
        "SKIP"  { "DarkGray" }
        default { "White" }
    }
    Write-Host "  [$Status] " -NoNewline -ForegroundColor $color
    Write-Host $Message
}

function Read-UserInput {
    param([string]$Prompt, [string]$Default = "", [bool]$Mandatory = $true)
    do {
        $input = if ($NonInteractive) { $Default }
                 else { Read-Host -Prompt "  > $Prompt" }
        if ([string]::IsNullOrWhiteSpace($input)) { $input = $Default }
        if ($Mandatory -and [string]::IsNullOrWhiteSpace($input)) {
            Write-Host "    [!] Este campo es obligatorio." -ForegroundColor Red
        }
    } while ($Mandatory -and [string]::IsNullOrWhiteSpace($input))
    return $input
}

function Read-YesNo {
    param([string]$Prompt, [bool]$Default = $true)
    if ($NonInteractive) { return $Default }
    $yn = Read-Host -Prompt "  > $Prompt (s/n)"
    if ([string]::IsNullOrWhiteSpace($yn)) { return $Default }
    return $yn -match '^[sSyY]'
}

# ─── 2. DETECCIÓN DE PYTHON ───────────────────────────────────────────

function Find-SystemPython {
    Write-Step "Buscando Python 3.9+ en el sistema..." "INFO"
    $candidates = @()
    foreach ($cmd in @("python", "python3", "py")) {
        try {
            $result = & $cmd --version 2>&1
            if ($LASTEXITCODE -eq 0 -and $result -match "Python 3\.(\d+)") {
                $minor = [int]$matches[1]
                if ($minor -ge 9) {
                    $where = (Get-Command $cmd -ErrorAction SilentlyContinue).Source
                    $candidates += @{ Exe=$cmd; Version=$result.Trim(); Path=$where }
                }
            }
        } catch { }
    }
    if ($candidates.Count -eq 0) {
        Write-Step "No se encontró Python 3.9+. Instálalo desde https://python.org" "ERROR"
        Write-Step "El instalador puede descargarlo automáticamente con winget..." "WARN"
        if (Read-YesNo "¿Intentar instalar Python 3.12 con winget?" -Default $true) {
            if ($WhatIf) {
                Write-Step "[WHATIF] winget install -e --id Python.Python.3.12" "SKIP"
            } else {
                winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
                if ($LASTEXITCODE -ne 0) {
                    Write-Step "No se pudo instalar Python. Aborta." "ERROR"; exit 1
                }
            }
        } else {
            Write-Step "Instala Python manualmente y re-ejecuta este script." "ERROR"; exit 1
        }
    }
    $best = $candidates | Sort-Object { [version]($_.Version -replace 'Python ','') } -Descending | Select-Object -First 1
    Write-Step "Python detectado: $($best.Version) en $($best.Path)" "OK"
    return $best.Exe
}

# ─── 3. ENTORNO VIRTUAL Y DEPENDENCIAS ────────────────────────────────

function New-VirtualEnvironment {
    param([string]$SystemPython)
    Write-Step "Creando entorno virtual en: $VenPath" "INFO"
    if ($WhatIf) {
        Write-Step "[WHATIF] $SystemPython -m venv ""$VenPath""" "SKIP"
        return
    }
    if (Test-Path $VenPath) {
        Write-Step "Entorno virtual ya existe. Se reutilizará." "WARN"
    } else {
        & $SystemPython -m venv $VenPath
        if ($LASTEXITCODE -ne 0) {
            Write-Step "Fallo al crear entorno virtual." "ERROR"; exit 1
        }
    }
    Write-Step "Entorno virtual listo." "OK"
}

function Install-Dependencies {
    Write-Step "Instalando dependencias desde requirements.txt..." "INFO"
    $logFile = Join-Path $ProjectRoot "logs\install_deps.log"
    if ($WhatIf) {
        Write-Step "[WHATIF] $PipExe install -r ""$ReqFile""" "SKIP"
        return
    }
    & $PipExe install --upgrade pip 2>&1 | Out-Null
    & $PipExe install -r $ReqFile 2>&1 | Tee-Object -FilePath $logFile
    if ($LASTEXITCODE -ne 0) {
        Write-Step "Fallo al instalar dependencias. Revisa: $logFile" "ERROR"; exit 1
    }
    Write-Step "Dependencias instaladas correctamente." "OK"
}

# ─── 4. DETECCIÓN DE IMPRESORA ────────────────────────────────────────

function Detect-Printer {
    if ($SkipPrinter) {
        Write-Step "Detección de impresora saltada por --SkipPrinter." "SKIP"
        return "none"
    }
    Write-Step "Detectando impresoras conectadas..." "INFO"
    Write-Host ""
    Write-Host "  Tipos de conexión disponibles:" -ForegroundColor White
    Write-Host "    1) USB    — Impresora térmica conectada por cable USB"
    Write-Host "    2) Red    — Impresora Ethernet/WiFi con IP fija (puerto 9100)"
    Write-Host "    3) Windows — Impresora instalada con driver en Windows"
    Write-Host "    4) Serial — Impresora por puerto COM"
    Write-Host "    5) Ninguna — Solo simulación (sin hardware)"
    Write-Host ""

    $choice = Read-UserInput "Selecciona el tipo (1-5)" "5"
    switch ($choice) {
        "1" { return Configure-USBPrinter }
        "2" { return Configure-NetworkPrinter }
        "3" { return Configure-WindowsPrinter }
        "4" { return Configure-SerialPrinter }
        default { Write-Step "Modo simulación seleccionado." "INFO"; return "none" }
    }
}

function Configure-USBPrinter {
    Write-Step "Listando dispositivos USB conectados..." "INFO"
    $usbDevices = Get-PnpDevice -Class Ports -PresentOnly | Where-Object { $_.FriendlyName -match "(USB|Serial|Printer|POS|Receipt|Thermal)" } -ErrorAction SilentlyContinue
    if ($usbDevices) {
        $usbDevices | Format-Table FriendlyName, InstanceId -AutoSize
    } else {
        Write-Step "No se detectaron impresoras USB automáticamente." "WARN"
    }
    $vid = Read-UserInput "VID (vendor ID, ej: 0x0416)" "0x0416"
    $pid = Read-UserInput "PID (product ID, ej: 0x5011)" "0x5011"
    Write-Step "Impresora USB configurada: VID=$vid PID=$pid" "OK"
    return @{ connection="usb"; vid=$vid; pid=$pid }
}

function Configure-NetworkPrinter {
    $hostIp = Read-UserInput "IP de la impresora (ej: 192.168.1.50)" ""
    $port   = Read-UserInput "Puerto (default: 9100)" "9100"
    Write-Step "Impresora de red configurada: $($hostIp):$port" "OK"
    return @{ connection="network"; host=$hostIp; port=$port }
}

function Configure-WindowsPrinter {
    Write-Step "Impresoras instaladas en Windows:" "INFO"
    Get-Printer | Where-Object { $_.Type -ne "Local" } | Format-Table Name, DriverName, PortName -AutoSize
    $name = Read-UserInput "Nombre EXACTO de la impresora (copiar del listado)" ""
    Write-Step "Impresora Windows configurada: $name" "OK"
    return @{ connection="windows"; name=$name }
}

function Configure-SerialPrinter {
    Write-Step "Puertos COM disponibles:" "INFO"
    [System.IO.Ports.SerialPort]::GetPortNames() | ForEach-Object { Write-Host "    $_" }
    $port = Read-UserInput "Puerto COM (ej: COM3)" "COM3"
    Write-Step "Impresora serial configurada: $port" "OK"
    return @{ connection="serial"; port=$port }
}

# ─── 5. CONFIGURACIÓN DEL ROUTER ─────────────────────────────────────

function Configure-Router {
    Write-Step "Configurando conexión al router..." "INFO"
    Write-Host ""
    $routerType = Read-UserInput "Tipo de router (openwrt/mikrotik/mock)" "mock"
    $routerIp   = Read-UserInput "IP del router" "192.168.1.1"
    $routerUser = Read-UserInput "Usuario SSH del router" "root"
    $routerPort = Read-UserInput "Puerto SSH" "22"
    $ssid       = Read-UserInput "SSID de la red WiFi a rotar" "WIFI_INVITADOS"
    $secType    = Read-UserInput "Tipo de seguridad (WPA/WPA2/WEP)" "WPA"
    $routerPass = Read-UserInput "Contraseña SSH del router"

    if ($routerType -ne "mock") {
        Write-Step "Verificando conectividad con router ($routerIp)..." "INFO"
        if ($WhatIf) {
            Write-Step "[WHATIF] Test-Connection $routerIp" "SKIP"
        } else {
            $ping = Test-Connection -ComputerName $routerIp -Count 2 -Quiet
            if (-not $ping) {
                Write-Step "Router NO responde a ping. Verifica la IP y conexión." "WARN"
            } else {
                Write-Step "Router responde a ping." "OK"
            }
        }
    }

    return @{
        router_type     = $routerType
        router_ip       = $routerIp
        router_user     = $routerUser
        router_port     = $routerPort
        ssid            = $ssid
        security_type   = $secType
        router_password = $routerPass
    }
}

# ─── 6. CONFIGURACIÓN DE ALERTAS EMAIL ──────────────────────────────

function Configure-Alerts {
    Write-Step "Configurando alertas por email..." "INFO"
    $enable = Read-YesNo "¿Habilitar alertas por email ante fallos?" -Default $false
    if (-not $enable) {
        Write-Step "Alertas por email deshabilitadas." "SKIP"
        return @{}
    }
    $smtpHost = Read-UserInput "Servidor SMTP (ej: smtp.gmail.com)" ""
    $smtpPort = Read-UserInput "Puerto SMTP (587 para TLS)" "587"
    $smtpUser = Read-UserInput "Usuario SMTP (email)" ""
    $smtpPass = Read-UserInput "Contraseña SMTP (o app password)" ""
    $alertTo  = Read-UserInput "Email destino para alertas"
    Write-Step "Alertas configuradas: $alertTo vía $smtpHost" "OK"
    return @{
        smtp_host = $smtpHost
        smtp_port = $smtpPort
        smtp_user = $smtpUser
        smtp_pass = $smtpPass
        alert_to  = $alertTo
    }
}

# ─── 7. ESCRITURA DE ARCHIVOS DE CONFIGURACIÓN ───────────────────────

function Write-EnvFile {
    param($RouterCfg, $AlertCfg)
    Write-Step "Escribiendo archivo .env..." "INFO"
    $envContent = @"
# =============================================================================
# WiFi Rotator — Variables de entorno (CREDENCIALES — NO VERSIONAR)
# Generado por install.ps1 el $(Get-Date -Format "yyyy-MM-dd HH:mm:ss")
# =============================================================================

# Router
ROUTER_PASSWORD=$($RouterCfg.router_password)

# Alertas por email (opcional)
SMTP_HOST=$($AlertCfg.smtp_host)
SMTP_PORT=$($AlertCfg.smtp_port)
SMTP_USER=$($AlertCfg.smtp_user)
SMTP_PASS=$($AlertCfg.smtp_pass)
ALERT_EMAIL_TO=$($AlertCfg.alert_to)
"@
    if ($WhatIf) {
        Write-Step "[WHATIF] Escribir $EnvFile" "SKIP"
        return
    }
    Set-Content -Path $EnvFile -Value $envContent -Encoding UTF8
    Write-Step ".env guardado correctamente." "OK"
}

function Write-ConfigJson {
    param($PrinterCfg, $RouterCfg)
    Write-Step "Actualizando config.json..." "INFO"
    $config = @{
        router = @{
            type          = $RouterCfg.router_type
            ip            = $RouterCfg.router_ip
            username      = $RouterCfg.router_user
            ssh_port      = [int]$RouterCfg.router_port
            ssid          = $RouterCfg.ssid
            security_type = $RouterCfg.security_type
        }
        printer = @{
            connection        = $PrinterCfg.connection
            usb_vendor_id     = if ($PrinterCfg.vid) { $PrinterCfg.vid } else { "0x0416" }
            usb_product_id    = if ($PrinterCfg.pid) { $PrinterCfg.pid } else { "0x5011" }
            network_host      = if ($PrinterCfg.host) { $PrinterCfg.host } else { "192.168.1.50" }
            network_port      = if ($PrinterCfg.port) { [int]$PrinterCfg.port } else { 9100 }
            serial_port       = if ($PrinterCfg.port) { $PrinterCfg.port } else { "COM3" }
            windows_name      = if ($PrinterCfg.name) { $PrinterCfg.name } else { "POS-58" }
            footer_text       = "Escanea el codigo QR para conectarte`nGracias por tu visita"
            show_psk_on_voucher = $true
            voucher_valid_hours = 24
        }
        rotation = @{
            psk_length         = 10
            use_readable_words = $true
        }
    }
    if ($WhatIf) {
        Write-Step "[WHATIF] Escribir $ConfigFile" "SKIP"
        return
    }
    $json = $config | ConvertTo-Json -Depth 4
    Set-Content -Path $ConfigFile -Value $json -Encoding UTF8
    Write-Step "config.json actualizado." "OK"
}

# ─── 8. CREACIÓN DE TAREAS PROGRAMADAS ──────────────────────────────

function Register-WiFiRotatorTasks {
    Write-Step "Creando tareas programadas en Windows Task Scheduler..." "INFO"
    Write-Step "Esto requiere permisos de Administrador." "WARN"
    if (-not (Test-Administrator)) {
        Write-Step "NO tienes permisos de Administrador. Ejecuta PowerShell como Admin." "ERROR"
        Write-Step "Alternativa: crea las tareas manualmente con taskschd.msc" "WARN"
        return $false
    }
    if ($WhatIf) {
        Write-Step "[WHATIF] Se crearían 2 tareas: WiFiRotator-Daily y WiFiRotator-Catchup" "SKIP"
        return $true
    }

    $pythonExe   = $PythonExe
    $scriptPath  = Join-Path $ProjectRoot "wifi_rotator.py"
    $workDir     = $ProjectRoot

    # ── Tarea Diaria (00:05) ──
    $taskNameDaily = "WiFiRotator-Daily"
    Write-Step "Creando tarea: $taskNameDaily" "INFO"

    $actionDaily = New-ScheduledTaskAction `
        -Execute $pythonExe `
        -Argument "`"$scriptPath`" --daily" `
        -WorkingDirectory $workDir

    $triggerDaily = New-ScheduledTaskTrigger -Daily -At "00:05"

    $settings = New-ScheduledTaskSettingsSet `
        -AllowStartIfOnBatteries `
        -DontStopIfGoingOnBatteries `
        -StartWhenAvailable `
        -RestartCount 3 `
        -RestartInterval (New-TimeSpan -Minutes 5) `
        -MultipleInstances IgnoreNew `
        -ExecutionTimeLimit (New-TimeSpan -Minutes 10) `
        -WakeToRun

    $principal = New-ScheduledTaskPrincipal -LogonType Interactive -RunLevel Highest

    try {
        Register-ScheduledTask -TaskName $taskNameDaily -Action $actionDaily `
            -Trigger $triggerDaily -Settings $settings -Principal $principal `
            -Description "WiFi Rotator — Rotación diaria de contraseña a las 00:05" -Force
        Write-Step "Tarea '$taskNameDaily' creada correctamente." "OK"
    } catch {
        Write-Step "Error al crear '$taskNameDaily': $_" "ERROR"
    }

    # ── Tarea al Iniciar Sesión (catchup) ──
    $taskNameCatchup = "WiFiRotator-Catchup"
    Write-Step "Creando tarea: $taskNameCatchup" "INFO"

    $actionCatchup = New-ScheduledTaskAction `
        -Execute $pythonExe `
        -Argument "`"$scriptPath`" --catchup" `
        -WorkingDirectory $workDir

    $triggerCatchup = New-ScheduledTaskTrigger -AtLogOn

    $settingsCatchup = New-ScheduledTaskSettingsSet `
        -AllowStartIfOnBatteries `
        -DontStopIfGoingOnBatteries `
        -StartWhenAvailable `
        -RestartCount 1 `
        -RestartInterval (New-TimeSpan -Minutes 1) `
        -MultipleInstances IgnoreNew `
        -ExecutionTimeLimit (New-TimeSpan -Minutes 5)

    try {
        Register-ScheduledTask -TaskName $taskNameCatchup -Action $actionCatchup `
            -Trigger $triggerCatchup -Settings $settingsCatchup -Principal $principal `
            -Description "WiFi Rotator — Recupera rotación pendiente al iniciar sesión" -Force
        Write-Step "Tarea '$taskNameCatchup' creada correctamente." "OK"
    } catch {
        Write-Step "Error al crear '$taskNameCatchup': $_" "ERROR"
    }

    return $true
}

# ─── 9. VERIFICACIÓN FINAL ──────────────────────────────────────────

function Test-Installation {
    Write-Step "Ejecutando verificación final..." "INFO"
    if ($WhatIf) {
        Write-Step "[WHATIF] python wifi_rotator.py --daily (dry-run)" "SKIP"
        return
    }
    Write-Step "Probando generación de QR..." "INFO"
    & $PythonExe -c "import qrcode; print('qrcode OK')" 2>&1 | Out-Null
    if ($LASTEXITCODE -eq 0) { Write-Step "Librería qrcode: OK" "OK" }
    else { Write-Step "Librería qrcode: FALLO" "ERROR" }

    & $PythonExe -c "import paramiko; print('paramiko OK')" 2>&1 | Out-Null
    if ($LASTEXITCODE -eq 0) { Write-Step "Librería paramiko: OK" "OK" }
    else { Write-Step "Librería paramiko: FALLO" "ERROR" }

    & $PythonExe -c "import escpos; print('python-escpos OK')" 2>&1 | Out-Null
    if ($LASTEXITCODE -eq 0) { Write-Step "Librería python-escpos: OK" "OK" }
    else { Write-Step "Librería python-escpos: FALLO (solo necesaria si usas impresora física)" "WARN" }
}

function Show-Summary {
    Write-Host ""
    Write-Host "╔══════════════════════════════════════════════════════════════╗" -ForegroundColor Green
    Write-Host "║               INSTALACIÓN COMPLETADA                        ║" -ForegroundColor Green
    Write-Host "╚══════════════════════════════════════════════════════════════╝" -ForegroundColor Green
    Write-Host ""
    Write-Host "  Resumen de la instalación:" -ForegroundColor White
    Write-Host "  ─────────────────────────────────────────────" -ForegroundColor White
    Write-Host "  📁 Proyecto:     $ProjectRoot"
    Write-Host "  🐍 Python:       $PythonExe"
    Write-Host "  ⚙️  Config:       $ConfigFile"
    Write-Host "  🔐 Secretos:     $EnvFile"
    Write-Host "  📋 Logs:         $ProjectRoot\logs\"
    Write-Host ""
    Write-Host "  Próximos pasos:" -ForegroundColor Yellow
    Write-Host "  ─────────────────────────────────────────────" -ForegroundColor Yellow
    Write-Host "  1️⃣  Prueba manual:  .\.venv\Scripts\python.exe wifi_rotator.py --now"
    Write-Host "  2️⃣  Revisar log:    type logs\rotator.log"
    Write-Host "  3️⃣  Monitorear:     .\scripts\healthcheck.ps1"
    Write-Host "  4️⃣  Backup config:  .\scripts\backup.ps1"
    Write-Host ""
    Write-Host "  Tareas programadas en Windows:" -ForegroundColor Yellow
    Write-Host "  ─────────────────────────────────────────────" -ForegroundColor Yellow
    Write-Host "  🕐 WiFiRotator-Daily    → Todos los días a las 00:05 AM"
    Write-Host "  🔄 WiFiRotator-Catchup  → Al iniciar sesión en Windows"
    Write-Host ""
    Write-Host "  Para gestionar tareas: taskschd.msc" -ForegroundColor DarkGray
}

# ─── 10. MAIN ──────────────────────────────────────────────────────

try {
    Write-Banner

    if (-not (Test-Administrator)) {
        Write-Step "AVISO: No tienes permisos de Administrador." "WARN"
        Write-Step "  - El entorno virtual y dependencias se instalarán sin problema." "INFO"
        Write-Step "  - Las tareas programadas NO se podrán crear sin Admin." "WARN"
        Write-Step "  - Ejecuta PowerShell como Administrador para crear las tareas." "WARN"
        if (-not $NonInteractive) {
            Read-Host "`n  Presiona Enter para continuar (solo instalación básica)"
        }
    }

    # Paso 1: Python
    $sysPython = Find-SystemPython

    # Paso 2: Entorno virtual
    New-VirtualEnvironment -SystemPython $sysPython
    Install-Dependencies

    # Paso 3: Impresora
    $printerCfg = Detect-Printer
    if ($printerCfg -is [hashtable]) {
        $printerConnType = $printerCfg.connection
    } else {
        $printerConnType = $printerCfg
        $printerCfg = @{ connection = $printerConnType }
    }

    # Paso 4: Router
    $routerInfo = Configure-Router

    # Paso 5: Alertas
    $alertInfo = Configure-Alerts

    # Paso 6: Escribir archivos
    Write-EnvFile -RouterCfg $routerInfo -AlertCfg $alertInfo
    Write-ConfigJson -PrinterCfg $printerCfg -RouterCfg $routerInfo

    # Paso 7: Task Scheduler
    Register-WiFiRotatorTasks

    # Paso 8: Verificación
    Test-Installation

    # Resumen
    Show-Summary

} catch {
    Write-Host "`n[ERROR CRÍTICO] $_" -ForegroundColor Red
    Write-Host " StackTrace: $($_.ScriptStackTrace)" -ForegroundColor DarkRed
    exit 1
}
