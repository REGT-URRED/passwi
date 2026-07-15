import os
import sys
import json
import secrets
import shlex
import logging
import argparse
from datetime import datetime, timedelta
from dotenv import load_dotenv

# Asegurar importación de módulos locales
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
from printer_module import imprimir_baucher

# 1. Configurar directorios del sistema
BASE_DIR = os.environ.get("WIPASS_BASE_DIR", os.path.dirname(os.path.abspath(__file__)))
QR_DIR = os.path.join(BASE_DIR, "qr")
LOG_DIR = os.path.join(BASE_DIR, "logs")
os.makedirs(QR_DIR, exist_ok=True)
os.makedirs(LOG_DIR, exist_ok=True)

# 2. Configurar logger centralizado
log_file_path = os.path.join(LOG_DIR, "rotator.log")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(log_file_path, encoding="utf-8"),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger("wifi_rotator")

def cargar_configuracion():
    """Carga config.json y variables .env"""
    config_path = os.path.join(BASE_DIR, "config.json")
    if not os.path.exists(config_path):
        logger.error(f"No se encontro el archivo de configuracion en: {config_path}")
        sys.exit(1)
        
    with open(config_path, "r", encoding="utf-8") as f:
        config = json.load(f)
        
    env_path = os.path.join(BASE_DIR, ".env")
    if os.path.exists(env_path):
        load_dotenv(env_path)
    else:
        logger.warning(f"No se encontro el archivo .env en {env_path}. Se usaran variables de entorno del sistema.")
        
    return config

def generar_contrasena(length=10, use_readable=True):
    """
    Genera una contraseña segura pero legible para facilitar la escritura manual si falla el QR.
    MED-008: Usar secrets.choice() en lugar de random.choice() para generación criptográfica.
    """
    if use_readable:
        # Palabras amigables en español para facilitar la lectura
        adjetivos = ["Rojo", "Verde", "Azul", "Solar", "Luna", "Brillante", "Feliz", "Fuerte", "Rapido", "Calido"]
        sustantivos = ["Gato", "Perro", "Pato", "Leon", "Arbol", "Rio", "Nube", "Sol", "Viento", "Roca"]
        
        adj = secrets.choice(adjetivos)
        sust = secrets.choice(sustantivos)
        num = secrets.randbelow(900) + 100  # 100-999
        
        pwd = f"{adj}{sust}{num}"
        # Asegurar longitud minima ajustando con un caracter especial
        if len(pwd) < length:
            pwd += secrets.choice(["*", "#", "$", "!"])
        return pwd
    else:
        # Alfanumérico puro excluyendo caracteres confusos (O, 0, I, l, 1)
        caracteres = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKMNPQRSTUVWXYZ23456789"
        return "".join(secrets.choice(caracteres) for _ in range(length))

def aplicar_cambio_router(config, nueva_clave):
    """
    Conecta al router por SSH y aplica la nueva contraseña de WiFi.
    Soporta 'openwrt', 'mikrotik' y 'mock'.
    """
    router_config = config.get("router", {})
    router_type = router_config.get("type", "mock").lower()
    ip = router_config.get("ip", "192.168.1.1")
    username = router_config.get("username", "root")
    port = int(router_config.get("ssh_port", 22))
    ssid = router_config.get("ssid", "WIFI_INVITADOS")
    
    password = os.getenv("ROUTER_PASSWORD")
    
    logger.info(f"Aplicando cambio en router tipo: {router_type.upper()} en {ip}:{port}")
    
    if router_type == "mock":
        logger.info(f"[MOCK] Simulando cambio exitoso de clave de la red '{ssid}'")
        return True
        
    if not password:
        logger.error("No se encontro ROUTER_PASSWORD en las variables de entorno o archivo .env")
        return False
        
    try:
        import paramiko
    except ImportError:
        logger.error("No se pudo importar 'paramiko'. Por favor instálala usando: pip install paramiko")
        return False
        
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.WarningPolicy())
    
    try:
        logger.info(f"Estableciendo conexion SSH con {ip}...")
        ssh.connect(ip, port=port, username=username, password=password, timeout=15)
        logger.info("Conexion SSH establecida. Enviando comandos...")
        
        if router_type == "openwrt":
            # Script inteligente en OpenWrt para buscar la sección inalámbrica por SSID y actualizarla
            # CRIT-001: Usar shlex.quote() para prevenir inyección de comandos
            ssid_escaped = shlex.quote(ssid)
            clave_escaped = shlex.quote(nueva_clave)
            cmd = f"""
            success=false
            for sec in $(uci show wireless | grep "=wifi-iface" | cut -d. -f2 | cut -d= -f1); do
                curr_ssid=$(uci -q get wireless.$sec.ssid)
                if [ "$curr_ssid" = {ssid_escaped} ]; then
                    uci set wireless.$sec.key={clave_escaped}
                    uci commit wireless
                    success=true
                fi
            done
            if [ "$success" = true ]; then
                wifi reload || wifi
                echo "SUCCESS"
            else
                echo "SSID_NOT_FOUND"
            fi
            """
            stdin, stdout, stderr = ssh.exec_command(cmd, timeout=30)
            salida = stdout.read().decode("utf-8").strip()
            error = stderr.read().decode("utf-8").strip()
            
            if "SUCCESS" in salida:
                logger.info(f"OpenWrt actualizo correctamente la clave de la red '{ssid}'")
                return True
            else:
                logger.error(f"OpenWrt fallo al buscar o actualizar el SSID '{ssid}'. Salida: {salida}. Error: {error}")
                return False
                
        elif router_type == "mikrotik":
            # Comando en MikroTik RouterOS para buscar el security-profile y actualizarlo.
            # CRIT-001: Usar shlex.quote() para prevenir inyección de comandos
            # HIGH-004: No loguear la contraseña en texto plano
            clave_escaped = shlex.quote(nueva_clave)
            cmd = f'/interface wireless security-profiles set [find name=default] wpa2-pre-shared-key={clave_escaped} wpa-pre-shared-key={clave_escaped}'
            stdin, stdout, stderr = ssh.exec_command(cmd, timeout=30)
            salida = stdout.read().decode("utf-8").strip()
            error = stderr.read().decode("utf-8").strip()
            
            if error:
                logger.error(f"MikroTik reporto un error: {error}")
                return False
                
            logger.info(f"MikroTik actualizo la clave de seguridad del perfil default exitosamente.")
            return True
            
        else:
            logger.error(f"Tipo de router '{router_type}' no soportado de forma predeterminada.")
            return False
            
    except Exception as e:
        logger.error(f"Error de conexion o ejecucion SSH con el router: {str(e)}")
        return False
    finally:
        ssh.close()
        logger.info("Conexion SSH cerrada.")

def generar_codigo_qr(ssid, password, security_type):
    """
    Genera el código QR para autoconexión WiFi en la ruta estática qr/wifi_qr_actual.png.
    Formato estándar: WIFI:S:SSID;T:WPA;P:PASSWORD;;
    """
    try:
        import qrcode
    except ImportError:
        logger.error("No se pudo importar 'qrcode'. Por favor instala: pip install qrcode[pil]")
        return False
        
    qr_path = os.path.join(QR_DIR, "wifi_qr_actual.png")
    
    # 1. Eliminar QR previo si existe para asegurar frescura de datos
    if os.path.exists(qr_path):
        try:
            os.remove(qr_path)
            logger.info("Archivo QR anterior eliminado correctamente.")
        except Exception as e:
            logger.warning(f"No se pudo eliminar el QR anterior: {str(e)}")
            
    # 2. Formatear la cadena de conexión WiFi conforme a la especificación
    # WIFI:S:<SSID>;T:<WPA|WEP|>;P:<PASSWORD>;H:<true|false|>;
    wifi_data = f"WIFI:S:{ssid};T:{security_type};P:{password};;"
    
    logger.info(f"Generando QR con payload de conexion: WIFI:S:{ssid};T:{security_type};P:******;;")
    
    try:
        qr = qrcode.QRCode(
            version=1,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=10,
            border=4,
        )
        qr.add_data(wifi_data)
        qr.make(fit=True)
        
        img = qr.make_image(fill_color="black", back_color="white")
        img.save(qr_path)
        
        logger.info(f"Nuevo codigo QR guardado exitosamente en: {qr_path}")
        return True
    except Exception as e:
        logger.error(f"Fallo al generar la imagen del codigo QR: {str(e)}")
        return False

def registrar_estado(ssid, password=None):
    """Persiste el estado actual del rotator para control de ejecuciones"""
    state_path = os.path.join(BASE_DIR, "state.json")
    hoy = datetime.now().strftime("%Y-%m-%d")
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    estado = {
        "last_rotation_date": hoy,
        "ssid": ssid,
        "timestamp": timestamp
    }
    
    try:
        with open(state_path, "w", encoding="utf-8") as f:
            json.dump(estado, f, indent=2)
        logger.info(f"Estado de la rotacion actualizado y guardado en state.json")
    except Exception as e:
        logger.error(f"No se pudo escribir en state.json: {str(e)}")

def ya_se_roto_hoy():
    """Retorna True si hoy ya se ejecuto una rotacion registrada en state.json"""
    state_path = os.path.join(BASE_DIR, "state.json")
    if not os.path.exists(state_path):
        return False
        
    try:
        with open(state_path, "r", encoding="utf-8") as f:
            estado = json.load(f)
        last_date = estado.get("last_rotation_date")
        hoy = datetime.now().strftime("%Y-%m-%d")
        return last_date == hoy
    except Exception:
        return False

def ejecutar_flujo_completo(config, forzar=False):
    """
    Orquesta el flujo de rotación completo:
    1. Comprueba si ya se rotó hoy (si no es forzado)
    2. Genera nueva clave
    3. Cambia clave en Router
    4. Genera QR
    5. Guarda estado
    6. Imprime Baucher
    """
    ssid = config.get("router", {}).get("ssid", "WIFI_INVITADOS")
    security_type = config.get("router", {}).get("security_type", "WPA")
    
    if not forzar and ya_se_roto_hoy():
        logger.info("La rotacion ya se ha completado exitosamente el dia de hoy. Omitiendo proceso.")
        return True
        
    logger.info("Iniciando ciclo de rotacion de contrasena WiFi...")
    
    # 1. Generar la nueva contraseña
    largo = config.get("rotation", {}).get("psk_length", 10)
    legible = config.get("rotation", {}).get("use_readable_words", True)
    nueva_clave = generar_contrasena(length=largo, use_readable=legible)
    
    # 2. Intentar actualizar el Router
    exito_router = aplicar_cambio_router(config, nueva_clave)
    
    if not exito_router:
        logger.critical("El cambio en el router falló. Se cancela el flujo de impresion y actualizacion del QR para mantener coherencia.")
        return False
        
    # 3. Generar nuevo QR
    exito_qr = generar_codigo_qr(ssid, nueva_clave, security_type)
    if not exito_qr:
        logger.error("No se pudo generar el nuevo QR, se detiene el flujo de impresion.")
        return False
        
    # 4. Registrar estado exitoso
    registrar_estado(ssid, nueva_clave)
    
    # 5. Generar fechas para el ticket de impresión
    horas_validez = config.get("printer", {}).get("voucher_valid_hours", 24)
    ahora = datetime.now()
    vencimiento = ahora + timedelta(hours=horas_validez)
    
    fecha_gen_str = ahora.strftime("%d/%m/%Y %H:%M")
    fecha_venc_str = vencimiento.strftime("%d/%m/%Y %H:%M")
    
    # 6. Disparar impresión (con manejo de excepciones aislado)
    try:
        imprimir_baucher(config, ssid, nueva_clave, fecha_gen_str, fecha_venc_str, BASE_DIR)
    except Exception as e:
        logger.error(f"Error imprevisto en el submodulo de impresion: {str(e)}")
        
    logger.info("Flujo de rotacion y generacion finalizado con exito.")
    return True

def main():
    parser = argparse.ArgumentParser(description="WiFi Rotator Automatizado con Impresion Integrada")
    grupo = parser.add_mutually_exclusive_group(required=True)
    grupo.add_argument("--now", action="store_true", help="Fuerza la rotacion e impresion inmediata de la clave")
    grupo.add_argument("--daily", action="store_true", help="Verifica si ya se roto hoy, y de lo contrario ejecuta la rotacion")
    grupo.add_argument("--catchup", action="store_true", help="Modo inicio rapido para verificar y recuperar rotaciones del dia pendientes")
    
    args = parser.parse_args()
    config = cargar_configuracion()
    
    if args.now:
        logger.info("Ejecutando con parametro '--now' (Rotacion forzada)")
        ejecutar_flujo_completo(config, forzar=True)
    elif args.daily or args.catchup:
        logger.info(f"Ejecutando con parametro '{'--daily' if args.daily else '--catchup'}' (Rotacion controlada)")
        ejecutar_flujo_completo(config, forzar=False)

if __name__ == "__main__":
    main()
