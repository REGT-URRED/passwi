import os
import json
import subprocess
import threading
import time
from datetime import datetime, timedelta
from flask import Flask, jsonify, render_template, request, send_file

BASE_DIR = os.environ.get("WIPASS_BASE_DIR", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
app = Flask(__name__)

task_store = {}


def tail_lines(filepath, n=50):
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            lines = f.readlines()
        return lines[-n:]
    except (FileNotFoundError, IOError):
        return []


def leer_json(filename):
    path = os.path.join(BASE_DIR, filename)
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def escribir_json(filename, data):
    path = os.path.join(BASE_DIR, filename)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def parse_log_line(line):
    try:
        ts = line[11:19]
        bracket_lvl = line.index("[") + 1
        bracket_end = line.index("]", bracket_lvl)
        level = line[bracket_lvl:bracket_end]
        msg = line[bracket_end + 2:].strip()
        return {
            "timestamp": ts,
            "level": level,
            "message": msg,
            "is_error": level in ("ERROR", "CRITICAL")
        }
    except (ValueError, IndexError):
        return {"timestamp": "", "level": "INFO", "message": line.strip(), "is_error": False}


def ejecutar_rotacion(task_id):
    process = subprocess.Popen(
        ["python", "wifi_rotator.py", "--now"],
        cwd=BASE_DIR,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )
    output_lines = []
    for line in process.stdout:
        output_lines.append(line)
        task_store[task_id]["output"] = "".join(output_lines[-30:])
    process.wait()
    task_store[task_id]["status"] = "done"
    task_store[task_id]["success"] = process.returncode == 0
    task_store[task_id]["output"] = "".join(output_lines)


def ejecutar_test_print(task_id):
    script = (
        f'import sys, json, os; '
        f'sys.path.insert(0, r"{BASE_DIR}"); '
        f'from printer_module import imprimir_baucher; '
        f'cfg = json.load(open(os.path.join(r"{BASE_DIR}", "config.json"), encoding="utf-8")); '
        f'state = json.load(open(os.path.join(r"{BASE_DIR}", "state.json"), encoding="utf-8")); '
        f'from datetime import datetime, timedelta; '
        f'ahora = datetime.now(); '
        f'venc = ahora + timedelta(hours=cfg["printer"]["voucher_valid_hours"]); '
        f'imprimir_baucher(cfg, state["ssid"], "TEST_PRINT", '
        f'   ahora.strftime("%d/%m/%Y %H:%M"), venc.strftime("%d/%m/%Y %H:%M"), '
        f'   r"{BASE_DIR}")'
    )
    process = subprocess.Popen(
        ["python", "-c", script],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True
    )
    output_lines = []
    for line in process.stdout:
        output_lines.append(line)
    process.wait()
    task_store[task_id]["status"] = "done"
    task_store[task_id]["success"] = process.returncode == 0
    task_store[task_id]["output"] = "".join(output_lines)


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/config")
def config_page():
    return render_template("config.html")


@app.route("/api/status")
def api_status():
    state = leer_json("state.json")
    config = leer_json("config.json")
    qr_exists = os.path.exists(os.path.join(BASE_DIR, "qr", "wifi_qr_actual.png"))

    printer_cfg = config.get("printer", {})
    conn_type = printer_cfg.get("connection", "none")
    if conn_type in ("none", "mock"):
        printer_status = "simulacion"
        printer_detail = "Sin impresora fisica - modo simulacion"
    else:
        printer_status = "configurada"
        printer_detail = f"Tipo: {conn_type}"

    now = datetime.now()
    next_rot = now.replace(hour=0, minute=5, second=0, microsecond=0)
    if now >= next_rot:
        next_rot += timedelta(days=1)

    return jsonify({
        "system_status": "active",
        "last_rotation": {
            "date": state.get("last_rotation_date", "N/A"),
            "timestamp": state.get("timestamp", "N/A"),
            "ssid": state.get("ssid", "N/A"),
        },
        "qr": {"exists": qr_exists},
        "printer": {"connection_type": conn_type, "status": printer_status, "detail": printer_detail,
                      "show_psk": printer_cfg.get("show_psk_on_voucher", True),
                      "footer_text": printer_cfg.get("footer_text", "")},
        "next_rotation": {"scheduled": next_rot.strftime("%d/%m/%Y %H:%M"),
                           "in_hours": round((next_rot - now).total_seconds() / 3600, 1)},
        "router": {"type": config.get("router", {}).get("type", "N/A"),
                    "ssid": config.get("router", {}).get("ssid", "N/A")}
    })


@app.route("/api/log")
def api_log():
    log_path = os.path.join(BASE_DIR, "logs", "rotator.log")
    n = request.args.get("lines", 50, type=int)
    raw_lines = tail_lines(log_path, n)
    parsed = [parse_log_line(l) for l in raw_lines if l.strip()]
    return jsonify({"lines": parsed, "total": len(parsed)})


@app.route("/api/config", methods=["GET", "POST"])
def api_config():
    if request.method == "POST":
        data = request.get_json()
        escribir_json("config.json", data)
        return jsonify({"status": "saved"})
    return jsonify(leer_json("config.json"))


@app.route("/api/rotate", methods=["POST"])
def api_rotate():
    active = [tid for tid, t in task_store.items() if t.get("status") == "running"]
    if active:
        return jsonify({"error": "Ya hay una rotacion en curso", "task_id": active[0]}), 409

    task_id = f"rot_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    task_store[task_id] = {"status": "running", "output": "", "success": None, "started_at": datetime.now().isoformat()}
    thread = threading.Thread(target=ejecutar_rotacion, args=(task_id,), daemon=True)
    thread.start()
    return jsonify({"task_id": task_id, "status": "started"})


@app.route("/api/test-print", methods=["POST"])
def api_test_print():
    task_id = f"print_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    task_store[task_id] = {"status": "running", "output": "", "success": None}
    thread = threading.Thread(target=ejecutar_test_print, args=(task_id,), daemon=True)
    thread.start()
    return jsonify({"task_id": task_id, "status": "started"})


@app.route("/api/task/<task_id>")
def api_task(task_id):
    task = task_store.get(task_id)
    if not task:
        return jsonify({"error": "Task not found"}), 404
    return jsonify(task)


@app.route("/qr-image")
def qr_image():
    path = os.path.join(BASE_DIR, "qr", "wifi_qr_actual.png")
    if os.path.exists(path):
        return send_file(path, mimetype="image/png")
    return jsonify({"error": "QR no encontrado"}), 404


@app.route("/api/cleanup-tasks", methods=["POST"])
def cleanup_tasks():
    now = time.time()
    to_remove = [tid for tid, t in task_store.items()
                 if t["status"] == "done" and "started_at" in t
                 and (now - datetime.fromisoformat(t["started_at"]).timestamp()) > 300]
    for tid in to_remove:
        del task_store[tid]
    return jsonify({"removed": len(to_remove)})


if __name__ == "__main__":
    import webbrowser
    webbrowser.open("http://localhost:8888")
    app.run(host="127.0.0.1", port=8888, debug=False)
