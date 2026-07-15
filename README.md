# passwi — WiFi Password Rotator

Automatización de rotación diaria de contraseñas WiFi con generación de QR e impresión automática de bauchers térmicos. Sin intervención manual.

## Cómo funciona

```
00:05 → Nueva PSK → Router SSH → QR → Impresión automática
```

- **Router**: OpenWrt / MikroTik / genérico vía SSH con reintentos
- **QR**: Estándar `WIFI:S:SSID;T:WPA;P:clave;;`
- **Impresora**: USB / Red / Serial / Windows Driver (python-escpos)
- **Dashboard**: `localhost:8888` — estado, log, rotar, configurar

## Stack

`Python 3.12` · `Flask` · `paramiko` · `python-escpos` · `qrcode`

## Instalación

```bash
git clone https://github.com/REGT-URRED/passwi.git
cd passwi
pip install -r requirements.txt
# Editar config.json y .env con los datos del router
python wifi_rotator.py --now
```

## Uso

| Comando | Acción |
|---------|--------|
| `python wifi_rotator.py --now` | Rotación forzada inmediata |
| `python wifi_rotator.py --daily` | Rotación si no se hizo hoy |
| `python scripts/print_test.py` | Probar impresora sin rotar |
| `python dashboard/app.py` | Iniciar dashboard web |
| `pytest tests/` | Ejecutar 51 tests |

## Estructura

```
passwi/
├── wifi_rotator.py          # Orquestador: router + QR + estado + impresión
├── printer_module.py        # Módulo ESC/POS (USB/Red/Serial/Windows/Mock)
├── dashboard/               # Flask web dashboard
│   ├── app.py               # 10 endpoints REST
│   ├── templates/           # Jinja2 + Tailwind CDN
│   └── static/js/           # Polling + acciones asíncronas
├── tests/                   # 51 tests (pytest, mocks SSH/hardware)
├── scripts/
│   └── print_test.py        # Prueba aislada de impresora
├── config.json              # Configuración única
└── .env                     # Credenciales del router
```

## Seguridad

- Contraseñas generadas con `secrets` (criptográficamente seguras)
- Comandos SSH sanitizados con `shlex.quote()`
- Host key SSH verificada (`WarningPolicy`)
- PSK no persiste en `state.json`
- Timeouts en conexiones SSH

## Licencia

MIT
