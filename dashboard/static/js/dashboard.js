let confirmCallback = null;
let statusInterval = null;

document.addEventListener("DOMContentLoaded", function () {
    if (document.getElementById("status-cards")) {
        loadStatus();
        loadLog();
        statusInterval = setInterval(loadStatus, 15000);
    }
    if (document.getElementById("config-form")) {
        loadConfig();
        setupConnFields();
    }
});

function loadStatus() {
    fetch("/api/status")
        .then(r => r.json())
        .then(d => {
            const setText = (id, text) => {
                const el = document.getElementById(id);
                if (el) el.textContent = text;
            };
            setText("last-rotation-date", d.last_rotation.date !== "N/A" ? d.last_rotation.date : "Sin rotaciones");
            setText("last-rotation-ts", d.last_rotation.timestamp !== "N/A" ? d.last_rotation.timestamp : "--");
            setText("network-ssid", d.last_rotation.ssid !== "N/A" ? d.last_rotation.ssid : d.router.ssid);
            setText("network-detail", d.qr.exists ? "QR generado" : "QR pendiente");
            setText("printer-type", d.printer.connection_type.toUpperCase());
            setText("printer-detail", d.printer.detail);
            setText("next-rotation-date", d.next_rotation.scheduled);
            setText("next-rotation-in", `En ~${d.next_rotation.in_hours}h`);

            const badge = document.getElementById("status-badge");
            const isOk = d.printer.status !== "error" && d.last_rotation.date !== "N/A";
            badge.textContent = isOk ? "Activo" : "Atencion";
            badge.className = isOk ? "px-2 py-0.5 text-xs rounded-full bg-green-100 text-green-800" :
                "px-2 py-0.5 text-xs rounded-full bg-yellow-100 text-yellow-800";

            if (d.qr.exists) document.getElementById("qr-info").textContent =
                `Red: ${d.router.ssid} | Vigencia: ${d.printer.footer_text || ''}`.substring(0, 80);
        });
}

function loadLog() {
    fetch("/api/log?lines=50")
        .then(r => r.json())
        .then(d => {
            const container = document.getElementById("log-container");
            if (!container) return;
            container.innerHTML = d.lines.map(l =>
                `<div class="${l.is_error ? 'text-red-600' : 'text-gray-700'}">${l.timestamp} [${l.level}] ${l.message}</div>`
            ).join("");
        });
}

function showQR() {
    document.getElementById("qr-modal").classList.remove("hidden");
    document.getElementById("qr-modal").classList.add("flex");
}

function closeQR() {
    document.getElementById("qr-modal").classList.add("hidden");
    document.getElementById("qr-modal").classList.remove("flex");
}

function confirmAction(action) {
    const names = { rotate: "Rotacion", "test-print": "Impresion de prueba" };
    const msgs = { rotate: "Se generara una nueva contrasena, se rotara en el router y se imprimira el baucher.", "test-print": "Se imprimira un ticket de prueba con los datos actuales." };
    document.getElementById("confirm-title").textContent = names[action] || "Confirmar";
    document.getElementById("confirm-msg").textContent = msgs[action] || "Proceder?";
    confirmCallback = () => { closeConfirm(); executeAction(action); };
    document.getElementById("confirm-yes").onclick = confirmCallback;
    document.getElementById("confirm-modal").classList.remove("hidden");
    document.getElementById("confirm-modal").classList.add("flex");
}

function closeConfirm() {
    document.getElementById("confirm-modal").classList.add("hidden");
    document.getElementById("confirm-modal").classList.remove("flex");
}

function executeAction(action) {
    const taskDiv = document.getElementById("task-status");
    taskDiv.className = "mb-4 p-3 rounded-lg text-sm bg-blue-50 text-blue-700";
    taskDiv.textContent = "Ejecutando...";
    taskDiv.classList.remove("hidden");

    fetch(`/api/${action}`, { method: "POST" })
        .then(r => r.json())
        .then(d => {
            if (d.error) {
                taskDiv.textContent = d.error;
                taskDiv.className = "mb-4 p-3 rounded-lg text-sm bg-yellow-50 text-yellow-700";
                return;
            }
            pollTask(d.task_id, taskDiv);
        });
}

function pollTask(taskId, taskDiv) {
    const check = setInterval(() => {
        fetch(`/api/task/${taskId}`)
            .then(r => r.json())
            .then(t => {
                if (t.status === "running") {
                    taskDiv.textContent = "Ejecutando... " + (t.output || "").split("\n").slice(-2).join(" | ");
                    return;
                }
                clearInterval(check);
                if (t.success) {
                    taskDiv.textContent = "Completado exitosamente.";
                    taskDiv.className = "mb-4 p-3 rounded-lg text-sm bg-green-50 text-green-700";
                } else {
                    taskDiv.textContent = "ERROR: " + (t.output || "Fallo desconocido").substring(0, 200);
                    taskDiv.className = "mb-4 p-3 rounded-lg text-sm bg-red-50 text-red-700";
                }
                setTimeout(() => { taskDiv.classList.add("hidden"); }, 8000);
                loadStatus();
                loadLog();
            });
    }, 1000);
    setTimeout(() => clearInterval(check), 60000);
}

function loadConfig() {
    fetch("/api/config")
        .then(r => r.json())
        .then(d => {
            document.querySelectorAll("#config-form [name]").forEach(el => {
                const parts = el.name.split(".");
                let val = d;
                for (const p of parts) if (val) val = val[p];
                if (el.type === "checkbox") el.checked = val === true;
                else el.value = val !== undefined && val !== null ? val : "";
            });
            updateConnFields();
        });
}

function setupConnFields() {
    const sel = document.getElementById("conn-type");
    if (sel) sel.addEventListener("change", updateConnFields);
}

function updateConnFields() {
    const sel = document.getElementById("conn-type");
    if (!sel) return;
    document.querySelectorAll(".conn-detail").forEach(el => el.classList.add("hidden"));
    const map = { usb: "conn-usb", network: "conn-network", serial: "conn-serial", windows: "conn-windows" };
    const target = document.getElementById(map[sel.value]);
    if (target) target.classList.remove("hidden");
}

document.addEventListener("submit", function (e) {
    if (e.target && e.target.id === "config-form") {
        e.preventDefault();
        const data = {};
        document.querySelectorAll("#config-form [name]").forEach(el => {
            const parts = el.name.split(".");
            let obj = data;
            for (let i = 0; i < parts.length - 1; i++) {
                if (!obj[parts[i]]) obj[parts[i]] = {};
                obj = obj[parts[i]];
            }
            const key = parts[parts.length - 1];
            if (el.type === "checkbox") obj[key] = el.checked;
            else if (el.type === "number") obj[key] = parseInt(el.value) || 0;
            else obj[key] = el.value;
        });
        fetch("/api/config", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(data)
        })
            .then(r => r.json())
            .then(d => {
                const msg = document.getElementById("config-msg");
                msg.textContent = d.status === "saved" ? "Configuracion guardada exitosamente." : "Error al guardar.";
                msg.className = d.status === "saved" ? "mt-3 text-sm text-green-600" : "mt-3 text-sm text-red-600";
                msg.classList.remove("hidden");
                setTimeout(() => msg.classList.add("hidden"), 4000);
            });
    }
});
