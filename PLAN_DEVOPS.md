# 🏗️ PLAN DEVOPS: WiFi Rotator — Automatización de Deployment y Operaciones

> **Versión**: 1.0 | **Fecha**: 2026-07-15 | **Plataforma**: Windows

---

## 1. ARQUITECTURA DE AUTOMATIZACIÓN

```
┌─────────────────────────────────────────────────────┐
│                  WINDOWS TASK SCHEDULER              │
│                                                     │
│  ┌──────────────────┐    ┌───────────────────────┐  │
│  │ WiFiRotator-Daily│    │ WiFiRotator-Catchup   │  │
│  │  00:05 AM diario │    │  Al iniciar sesión    │  │
│  │  --daily         │    │  --catchup            │  │
│  └──────┬───────────┘    └───────────┬───────────┘  │
│         │                            │              │
│         └──────────┬─────────────────┘              │
│                    ▼                                 │
│     ┌──────────────────────────────┐                │
│     │     wifi_rotator.py          │                │
│     │  → state.json (ya rotó hoy?) │                │
│     │  → Router SSH (cambiar PSK)  │                │
│     │  → Generar QR nuevo          │                │
│     │  → Imprimir baucher          │                │
│     └──────────────┬───────────────┘                │
│                    │                                 │
│          ┌─────────┴─────────┐                      │
│          ▼                   ▼                      │
│   ┌────────────┐    ┌───────────────┐               │
│   │ rotator.log│    │ simulated.txt │               │
│   └─────┬──────┘    └───────────────┘               │
│         │                                            │
│         ▼                                            │
│  ┌──────────────────┐                               │
│  │ healthcheck.ps1  │ (semanal o bajo demanda)      │
│  │  → Parsear logs  │                               │
│  │  → Verificar QR  │                               │
│  │  → Alertar email │                               │
│  └──────────────────┘                               │
└─────────────────────────────────────────────────────┘
```

### Componentes clave:

| Componente | Propósito | Trigger |
|---|---|---|
| `WiFiRotator-Daily` | Rotación programada diaria | Task Scheduler, 00:05 AM |
| `WiFiRotator-Catchup` | Recuperación tras apagado | Task Scheduler, al iniciar sesión |
| `healthcheck.ps1` | Monitoreo de estado | Manual o tarea semanal |
| `backup.ps1` | Respaldo pre-cambio | Manual antes de editar config |
| `restore.ps1` | Rollback | Manual ante fallo de config |

---

## 2. POLÍTICAS DEL TASK SCHEDULER

### Tarea: WiFiRotator-Daily
```
Triggers:     Daily at 00:05
Action:       pythonw.exe "D:\...\wifi_rotator.py" --daily
Conditions:   ☑ Wake computer to run
              ☐ Stop if battery (permitir en laptop enchufada)
Settings:     ☑ Allow on demand
              ☑ Run as soon as possible after missed start
              ☑ Stop if runs longer than: 10 minutes
              ☑ If task fails, restart every: 5 minutes
              ☑ Attempt restart up to: 3 times
              ☑ Do not start new instance if already running
```

### Tarea: WiFiRotator-Catchup
```
Triggers:     At log on (any user o específico)
Action:       pythonw.exe "D:\...\wifi_rotator.py" --catchup
Settings:     ☑ Stop if runs longer than: 5 minutes
              ☑ Do not start new instance if already running
              Delay: 30 seconds (dar tiempo a servicios de red)
```

### Comportamiento esperado:
- **Solapamiento**: Si ya hay una instancia ejecutándose (`--daily` o `--catchup`), no se lanza otra (`IgnoreNew`).
- **Reintentos**: Si `--daily` falla (router caído, sin internet), reintenta cada 5 min (máx 3 intentos = 15 min de ventana).
- **Catch-up**: Al iniciar la PC, verifica `state.json`. Si hoy ya se rotó → `exit 0`. Si no → ejecuta la rotación.
- **Timeout**: 10 minutos máximo para `--daily`, 5 minutos para `--catchup`. Si excede, Task Scheduler mata el proceso.

---

## 3. ESTRUCTURA DE ARCHIVOS (NEW)

```
wipass/
│
├── 📄 wifi_rotator.py              # Script principal (REFACTORIZADO: sin paths duros)
├── 📄 printer_module.py            # Módulo de impresión (REFACTORIZADO)
├── 📄 config.json                  # ⚙️ Configuración declarativa
├── 📄 .env                         # 🔐 Secretos (ROUTER_PASSWORD, SMTP_*)
├── 📄 .env.example                 # 📋 Template de .env para setup
├── 📄 state.json                   # 📊 Control de última rotación
├── 📄 requirements.txt             # 📦 Dependencias Python
├── 📄 PLAN_DEVOPS.md               # 📖 Este plan
│
├── 📁 qr/
│   └── wifi_qr_actual.png          # QR vigente (generado automáticamente)
│
├── 📁 logs/
│   ├── rotator.log                 # Log principal de rotación
│   ├── healthcheck.log             # Log de monitoreo
│   └── simulated_print.txt         # Simulación de impresión (cuando no hay hardware)
│
├── 📁 scripts/                     # 🛠️ Tooling de DevOps
│   ├── install.ps1                 # Setup guiado completo
│   ├── healthcheck.ps1             # Verificación de estado + alertas
│   ├── backup.ps1                  # Respaldo de configuración
│   └── restore.ps1                 # Rollback desde backup
│
└── 📁 backups/                     # 💾 Historial de respaldos
    └── backup_YYYYMMDD_HHmmss/
        ├── config.json
        ├── .env
        └── state.json
```

---

## 4. SCRIPT: install.ps1 (Setup Guiado)

### Flujo:
```
1. Bienvenida y verificación de permisos
2. Detectar Python 3.9+ en el sistema
3. Crear entorno virtual (.venv) en el directorio del proyecto
4. pip install -r requirements.txt
5. Detectar impresora conectada:
   a. USB: leer VID/PID vía Get-PnpDevice
   b. Red: solicitar IP + puerto
   c. Windows: listar impresoras instaladas
6. Configurar router:
   a. Tipo (openwrt/mikrotik/mock)
   b. IP, usuario, puerto SSH
   c. SSID
   d. Contraseña → guardar en .env
7. Configurar alertas email:
   a. SMTP server, puerto, usuario, contraseña
   b. Email destino para alertas
   c. Guardar en .env
8. Probar conectividad:
   a. Ping al router
   b. SSH al router (verificar credenciales)
   c. Prueba de QR (generar uno de prueba)
9. Crear tareas programadas en Task Scheduler
10. Mostrar resumen y próximos pasos
```

### Opciones de línea de comandos:
```powershell
.\scripts\install.ps1                    # Modo interactivo (guiado)
.\scripts\install.ps1 -NonInteractive    # Usa valores de .env.example
.\scripts\install.ps1 -SkipPrinter       # Saltar detección de impresora
.\scripts\install.ps1 -WhatIf            # Simular sin hacer cambios
```

### Validaciones:
- Python >= 3.9 (requerido por `paramiko>=3.4.0`)
- `pip` accesible
- Espacio en disco >= 100 MB
- Permisos de administrador para Task Scheduler
- Conectividad de red al router
- Impresora detectable (si `connection != "none"`)

---

## 5. SCRIPT: healthcheck.ps1 (Monitoreo)

### Verificaciones:
| Check | Método | Severidad |
|---|---|---|
| `state.json` existe y es JSON válido | Test-Path + ConvertFrom-Json | 🔴 CRITICAL |
| Última rotación fue hoy | Leer `last_rotation_date` | 🟡 WARNING |
| `qr/wifi_qr_actual.png` existe | Test-Path | 🔴 CRITICAL |
| QR se generó en las últimas 24h | (Get-Item).LastWriteTime | 🟡 WARNING |
| `logs/rotator.log` sin errores recientes | Parsear últimas 50 líneas | 🟡 WARNING |
| Conectividad con router (ping) | Test-Connection | 🟡 WARNING |
| Python y dependencias instaladas | python -c "import qrcode, paramiko" | 🔴 CRITICAL |
| Tareas del Task Scheduler habilitadas | Get-ScheduledTask | 🟡 WARNING |

### Alertas:
```powershell
.\scripts\healthcheck.ps1 -SendEmail   # Envía resumen por email
.\scripts\healthcheck.ps1 -Verbose     # Salida detallada
.\scripts\healthcheck.ps1 -Fix         # Intenta auto-reparar problemas menores
```

### Códigos de salida:
```
0  = Todo OK
1  = Warning (rotación pendiente, QR viejo)
2  = Error crítico (sin QR, sin state.json, sin dependencias)
```

---

## 6. SCRIPT: backup.ps1 + restore.ps1 (Resiliencia)

### backup.ps1:
```powershell
.\scripts\backup.ps1                    # Backup rápido (timestamp automático)
.\scripts\backup.ps1 -Name "pre_cambio_router"  # Backup con nombre descriptivo
```
Crea: `backups/backup_20260715_120000/` con `config.json`, `.env`, `state.json`

### restore.ps1:
```powershell
.\scripts\restore.ps1 -BackupName "backup_20260715_120000"  # Restaurar backup específico
.\scripts\restore.ps1 -Latest                                # Restaurar el más reciente
.\scripts\restore.ps1 -List                                  # Listar backups disponibles
```

---

## 7. REFACTORIZACIÓN DE CÓDIGO PYTHON

### Cambios necesarios en `wifi_rotator.py`:

```python
# Línea 15: ELIMINAR path hardcodeado
# ANTES:
BASE_DIR = "D:\\PROCESO\\wipass"

# DESPUÉS:
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
```

### Cambios en `printer_module.py`:

```python
# Agregar al inicio del archivo después de imports:
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Línea 25: ELIMINAR path hardcodeado
# ANTES:
qr_path = os.path.join("D:\\PROCESO\\wipass\\qr", "wifi_qr_actual.png")
# DESPUÉS:
qr_path = os.path.join(BASE_DIR, "qr", "wifi_qr_actual.png")

# Línea 138: ELIMINAR path hardcodeado
# ANTES:
sim_dir = "D:\\PROCESO\\wipass\\logs"
# DESPUÉS:
sim_dir = os.path.join(BASE_DIR, "logs")
```

---

## 8. MATRIZ DE RECUPERACIÓN ANTE FALLOS

| Escenario | Detección | Recuperación Automática | Recuperación Manual |
|---|---|---|---|
| PC apagada a las 00:05 | Task Scheduler: "Run as soon as possible" + Catchup al iniciar | ✅ Auto | — |
| Router inalcanzable | `paramiko` timeout 15s | ✅ Reintento cada 5 min (x3) | `python wifi_rotator.py --now` |
| Impresora sin papel | `python-escpos` exception | ❌ Solo log | Reponer papel + `--now` |
| QR corrupto/no generado | `os.path.exists(qr_path)` | ✅ Se regenera en próxima rotación | `python wifi_rotator.py --now` |
| Config dañada | `json.JSONDecodeError` | ❌ Solo log | `.\scripts\restore.ps1 -Latest` |
| Dependencias faltantes | `ImportError` al ejecutar | ❌ | `pip install -r requirements.txt` |
| Disco lleno | `OSError` al escribir log | ❌ | Liberar espacio |

---

## 9. SECUENCIA DE IMPLEMENTACIÓN (PRIORIZADA)

| # | Tarea | Prioridad | Esfuerzo | Depende de |
|---|---|---|---|---|
| 1 | Refactorizar paths hardcodeados en Python | 🔴 P0 | 5 min | — |
| 2 | Crear `scripts/install.ps1` | 🔴 P0 | 45 min | #1 |
| 3 | Crear tareas en Task Scheduler | 🔴 P0 | 15 min | #2 |
| 4 | Agregar `.env.example` con template | 🟡 P1 | 5 min | — |
| 5 | Crear `scripts/healthcheck.ps1` | 🟡 P1 | 30 min | #1 |
| 6 | Crear `scripts/backup.ps1` + `restore.ps1` | 🟡 P1 | 20 min | — |
| 7 | Actualizar `.gitignore` | 🟢 P2 | 2 min | — |
| 8 | Diferenciar `--daily` vs `--catchup` real | 🟡 P1 | 10 min | #1 |
| 9 | Prueba de 48h en producción | 🟡 P1 | 48h | #1-8 |
| 10 | Agregar logging de auditoría (JSON Lines) | 🟢 P2 | 20 min | — |

---

## 10. CRONOGRAMA ESTIMADO

```
Día 1 (2 horas):
  ├── 09:00 - Refactorizar Python (items 1, 8)
  ├── 09:15 - Crear install.ps1 (item 2)
  ├── 10:00 - Crear y probar Task Scheduler (item 3)
  └── 10:15 - .env.example + healthcheck (items 4, 5)

Día 2 (1 hora):
  ├── 09:00 - backup/restore scripts (item 6)
  ├── 09:20 - Actualizar .gitignore (item 7)
  ├── 09:30 - Prueba end-to-end completa
  └── 10:00 - Iniciar período de observación 48h
```

---

**DevOps Automator**: Claude  
**Infrastructure Date**: 2026-07-15  
**Deployment**: PowerShell + Windows Task Scheduler  
**Monitoring**: healthcheck.ps1 con alertas email  
**Status**: ✅ Plan completado — Listo para implementar
