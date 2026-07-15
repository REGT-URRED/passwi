import os
import sys
import logging
from datetime import datetime

# Configuración del registrador de logs
logger = logging.getLogger("wifi_rotator")

def imprimir_baucher(config, ssid, password, fecha_gen, fecha_venc, base_dir=None):
    """
    Gestiona la conexión con la impresora y realiza la impresión del baucher de WiFi.
    
    Parámetros:
        config (dict): Configuración leída de config.json.
        ssid (str): Nombre de la red WiFi.
        password (str): Contraseña actual de la red WiFi.
        fecha_gen (str): Fecha y hora de generación.
        fecha_venc (str): Fecha y hora de vencimiento.
        base_dir (str, opcional): Directorio base del proyecto. Por defecto se calcula desde la ubicación del script.
    """
    if base_dir is None:
        base_dir = os.environ.get("WIPASS_BASE_DIR", os.path.dirname(os.path.abspath(__file__)))
    
    printer_config = config.get("printer", {})
    conn_type = printer_config.get("connection", "none").lower()
    show_psk = printer_config.get("show_psk_on_voucher", True)
    footer_text = printer_config.get("footer_text", "Escanea el codigo QR para conectarte\nGracias por tu visita")
    
    qr_path = os.path.join(base_dir, "qr", "wifi_qr_actual.png")
    
    logger.info(f"Iniciando proceso de impresión. Tipo de conexión: {conn_type.upper()}")
    
    # 1. Verificar existencia del archivo QR
    if not os.path.exists(qr_path):
        logger.error(f"No se pudo imprimir: El archivo QR no existe en la ruta: {qr_path}")
        return False

    # Si es "none" o modo simulación, generamos un archivo de texto representativo
    if conn_type == "none" or conn_type == "mock":
        generar_impresion_simulada(ssid, password, show_psk, footer_text, fecha_gen, fecha_venc, qr_path, base_dir)
        return True

    # Intentar cargar python-escpos
    try:
        from escpos import printer
    except ImportError as e:
        logger.error("No se pudo cargar la librería 'python-escpos'. Por favor, instálala con: pip install python-escpos")
        logger.info("Generando impresión simulada como alternativa...")
        generar_impresion_simulada(ssid, password, show_psk, footer_text, fecha_gen, fecha_venc, qr_path, base_dir)
        return False

    p = None
    try:
        if conn_type == "usb":
            vid_str = printer_config.get("usb_vendor_id", "0x0416")
            pid_str = printer_config.get("usb_product_id", "0x5011")
            
            # Convertir hex strings a enteros
            vid = int(vid_str, 16) if vid_str.lower().startswith("0x") else int(vid_str)
            pid = int(pid_str, 16) if pid_str.lower().startswith("0x") else int(pid_str)
            
            logger.info(f"Conectando a impresora USB (VID: {vid_str}, PID: {pid_str})...")
            p = printer.Usb(vid, pid)
            
        elif conn_type == "network":
            host = printer_config.get("network_host", "192.168.1.50")
            port = int(printer_config.get("network_port", 9100))
            logger.info(f"Conectando a impresora de Red ({host}:{port})...")
            p = printer.Network(host, port=port)
            
        elif conn_type == "serial":
            port_name = printer_config.get("serial_port", "COM3")
            logger.info(f"Conectando a impresora Serial ({port_name})...")
            p = printer.Serial(port_name)
            
        elif conn_type == "windows":
            win_name = printer_config.get("windows_name", "POS-58")
            logger.info(f"Conectando a impresora Windows Driver ({win_name})...")
            try:
                p = printer.Win32Raw(win_name)
            except AttributeError:
                # Algunas versiones de python-escpos pueden variar en el nombre o soporte
                logger.warning("El controlador Win32Raw no está disponible directamente de esta forma en python-escpos.")
                raise Exception("Controlador Windows Win32Raw no disponible. Intente USB o Red.")
        else:
            raise ValueError(f"Tipo de conexión de impresora desconocido: {conn_type}")

        # Ejecutar secuencia de impresión ESC/POS
        logger.info("Impresora conectada con éxito. Enviando datos...")
        
        # Inicializar impresora
        p.hw("INIT")
        
        # Encabezado (Centrado, negrita, tamaño grande)
        p.set(align="center", bold=True, double_height=True, double_width=True)
        p.text("WIFI INVITADOS\n\n")
        
        # Nombre de Red (Centrado, normal)
        p.set(align="center", bold=True, double_height=False, double_width=False)
        p.text(f"Red SSID: {ssid}\n\n")
        
        # Imprimir imagen QR (Centrada)
        p.set(align="center")
        p.image(qr_path)
        p.text("\n")
        
        # Contraseña en texto si está configurada
        if show_psk:
            p.set(align="center", bold=True)
            p.text(f"Contrasena WiFi:\n")
            p.set(align="center", bold=False, double_height=True, double_width=True)
            p.text(f"{password}\n\n")
            p.set(align="center", bold=False, double_height=False, double_width=False)
            
        # Texto de pie de página
        p.set(align="center", bold=False)
        p.text(f"{footer_text}\n\n")
        
        # Fechas de validez
        p.set(align="center", font="b")
        p.text(f"Generado: {fecha_gen}\n")
        p.text(f"Vence: {fecha_venc}\n\n")
        
        # Línea de separación y corte de papel
        p.text("--------------------------------\n\n\n")
        p.cut()
        
        logger.info("Impresión enviada correctamente y papel cortado.")
        return True

    except Exception as e:
        logger.error(f"Error crítico durante la impresión física: {str(e)}")
        logger.info("Registrando baucher en simulación debido al fallo de la impresora física...")
        generar_impresion_simulada(ssid, password, show_psk, footer_text, fecha_gen, fecha_venc, qr_path, base_dir)
        return False

def generar_impresion_simulada(ssid, password, show_psk, footer_text, fecha_gen, fecha_venc, qr_path, base_dir=None):
    """
    Simula la impresión física generando un diseño en un archivo de texto plano.
    Ideal para testing sin hardware conectado.
    """
    if base_dir is None:
        base_dir = os.environ.get("WIPASS_BASE_DIR", os.path.dirname(os.path.abspath(__file__)))
    sim_dir = os.path.join(base_dir, "logs")
    os.makedirs(sim_dir, exist_ok=True)
    sim_path = os.path.join(sim_dir, "simulated_print.txt")
    
    ancho = 32
    borde = "=" * ancho
    separador = "-" * ancho
    
    ticket = []
    ticket.append(borde)
    ticket.append("       WIFI INVITADOS       ".center(ancho))
    ticket.append(borde)
    ticket.append(f"Red SSID: {ssid}".center(ancho))
    ticket.append(separador)
    ticket.append("[ IMAGEN QR GENERADA ]".center(ancho))
    ticket.append(f"({os.path.basename(qr_path)})".center(ancho))
    ticket.append(separador)
    
    if show_psk:
        ticket.append("Contrasena WiFi:".center(ancho))
        ticket.append(f">> {password} <<".center(ancho))
        ticket.append(separador)
        
    for linea in footer_text.split("\n"):
        ticket.append(linea.center(ancho))
    ticket.append(separador)
    
    ticket.append(f"Generado: {fecha_gen}".center(ancho))
    ticket.append(f"Vence: {fecha_venc}".center(ancho))
    ticket.append(borde)
    ticket.append("\n\n")
    
    contenido_ticket = "\n".join(ticket)
    
    try:
        with open(sim_path, "a", encoding="utf-8") as f:
            f.write(contenido_ticket)
        logger.info(f"Simulación de impresión exitosa. Ticket guardado en: {sim_path}")
        print("\n=== TICKET SIMULADO ===")
        print(contenido_ticket)
    except Exception as e:
        logger.error(f"No se pudo guardar la simulación de impresión: {str(e)}")
