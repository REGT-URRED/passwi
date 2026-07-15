import os
import sys
import json
from datetime import datetime, timedelta

BASE_DIR = os.environ.get("WIPASS_BASE_DIR", os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE_DIR)

from printer_module import imprimir_baucher

def main():
    config_path = os.path.join(BASE_DIR, "config.json")
    if not os.path.exists(config_path):
        print(f"ERROR: No se encuentra config.json en {config_path}")
        sys.exit(1)

    with open(config_path, "r", encoding="utf-8") as f:
        config = json.load(f)

    printer_cfg = config.get("printer", {})
    conn_type = printer_cfg.get("connection", "none")
    print(f"Tipo de conexion configurado: {conn_type.upper()}")
    print(f"Buscando QR en: {os.path.join(BASE_DIR, 'qr', 'wifi_qr_actual.png')}")

    if not os.path.exists(os.path.join(BASE_DIR, "qr", "wifi_qr_actual.png")):
        print("ADVERTENCIA: No existe wifi_qr_actual.png en la carpeta qr/")
        print("Ejecuta primero: python wifi_rotator.py --now")
    else:
        print("QR encontrado correctamente.")

    ssid = config.get("router", {}).get("ssid", "WIFI_INVITADOS")
    ahora = datetime.now()
    venc = ahora + timedelta(hours=printer_cfg.get("voucher_valid_hours", 24))

    print("\nEnviando ticket de prueba a la impresora...")
    resultado = imprimir_baucher(
        config, ssid, "TEST_PRINT",
        ahora.strftime("%d/%m/%Y %H:%M"),
        venc.strftime("%d/%m/%Y %H:%M"),
        BASE_DIR
    )

    if resultado:
        print("✅ Ticket de prueba enviado correctamente.")
    else:
        print("❌ Fallo al enviar el ticket. Revisa el log para mas detalles.")
        sys.exit(1)

if __name__ == "__main__":
    main()
