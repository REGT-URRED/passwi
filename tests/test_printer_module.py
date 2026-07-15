import os
import pytest
from unittest.mock import patch, MagicMock
from printer_module import imprimir_baucher, generar_impresion_simulada


class TestImprimirBaucher:
    def test_none_connection_creates_simulated_print(self, tmp_path):
        logs_dir = tmp_path / "logs"
        qr_dir = tmp_path / "qr"
        logs_dir.mkdir(exist_ok=True)
        qr_dir.mkdir(exist_ok=True)
        (qr_dir / "wifi_qr_actual.png").write_bytes(b"fake png")

        config = {"printer": {"connection": "none", "show_psk_on_voucher": True,
                               "footer_text": "Footer test", "voucher_valid_hours": 24}}
        result = imprimir_baucher(config, "TEST_SSID", "testpass",
                                   "15/07/2026 10:00", "16/07/2026 10:00",
                                   base_dir=str(tmp_path))
        assert result is True
        sim_file = logs_dir / "simulated_print.txt"
        assert sim_file.exists()
        content = sim_file.read_text(encoding="utf-8")
        assert "TEST_SSID" in content
        assert "testpass" in content

    def test_missing_qr_returns_false(self, tmp_path):
        qr_dir = tmp_path / "qr"
        qr_dir.mkdir(exist_ok=True)
        config = {"printer": {"connection": "usb"}}
        result = imprimir_baucher(config, "SSID", "pass", "", "",
                                   base_dir=str(tmp_path))
        assert result is False

    def test_show_psk_false_hides_password(self, tmp_path):
        logs_dir = tmp_path / "logs"
        qr_dir = tmp_path / "qr"
        logs_dir.mkdir(exist_ok=True)
        qr_dir.mkdir(exist_ok=True)
        (qr_dir / "wifi_qr_actual.png").write_bytes(b"fake")

        config = {"printer": {"connection": "none", "show_psk_on_voucher": False,
                               "footer_text": "F", "voucher_valid_hours": 24}}
        imprimir_baucher(config, "SSID", "SECRET_PWD", "", "",
                          base_dir=str(tmp_path))
        content = (logs_dir / "simulated_print.txt").read_text(encoding="utf-8")
        assert "SECRET_PWD" not in content
        assert "Contrasena" not in content

    def test_mock_same_as_none(self, tmp_path):
        logs_dir = tmp_path / "logs"
        qr_dir = tmp_path / "qr"
        logs_dir.mkdir(exist_ok=True)
        qr_dir.mkdir(exist_ok=True)
        (qr_dir / "wifi_qr_actual.png").write_bytes(b"fake")

        config = {"printer": {"connection": "mock", "show_psk_on_voucher": True,
                               "footer_text": "F", "voucher_valid_hours": 24}}
        result = imprimir_baucher(config, "SSID", "pass", "", "",
                                   base_dir=str(tmp_path))
        assert result is True
        assert (logs_dir / "simulated_print.txt").exists()

    def test_fallback_to_simulation_on_error(self, tmp_path):
        logs_dir = tmp_path / "logs"
        qr_dir = tmp_path / "qr"
        logs_dir.mkdir(exist_ok=True)
        qr_dir.mkdir(exist_ok=True)
        (qr_dir / "wifi_qr_actual.png").write_bytes(b"fake")

        config = {"printer": {"connection": "usb", "usb_vendor_id": "0x0416",
                               "usb_product_id": "0x5011"}}
        result = imprimir_baucher(config, "SSID", "pass", "", "",
                                   base_dir=str(tmp_path))
        assert result is False
        assert (logs_dir / "simulated_print.txt").exists()


class TestGenerarImpresionSimulada:
    def test_appends_multiple_tickets(self, tmp_path):
        logs_dir = tmp_path / "logs"
        logs_dir.mkdir(exist_ok=True)
        qr_path = str(tmp_path / "qr" / "wifi_qr_actual.png")

        generar_impresion_simulada("A", "p1", True, "F", "d1", "d2", qr_path, str(tmp_path))
        generar_impresion_simulada("B", "p2", True, "F", "d3", "d4", qr_path, str(tmp_path))

        content = (logs_dir / "simulated_print.txt").read_text(encoding="utf-8")
        assert content.count("WIFI INVITADOS") == 2
        assert "Red SSID: A" in content
        assert "Red SSID: B" in content
