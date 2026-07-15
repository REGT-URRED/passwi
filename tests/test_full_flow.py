import json
import pytest
from unittest.mock import patch
from wifi_rotator import ejecutar_flujo_completo


class TestFlujoCompleto:
    def test_full_mock_flow_succeeds(self, tmp_path, monkeypatch, frozen_today):
        monkeypatch.setattr("wifi_rotator.BASE_DIR", str(tmp_path))
        (tmp_path / "qr").mkdir(exist_ok=True)
        monkeypatch.setattr("wifi_rotator.QR_DIR", str(tmp_path / "qr"))

        config = {
            "router": {"type": "mock", "ssid": "WIFI_TEST", "security_type": "WPA"},
            "printer": {"connection": "none", "show_psk_on_voucher": True,
                         "footer_text": "G", "voucher_valid_hours": 24},
            "rotation": {"psk_length": 10, "use_readable_words": True}
        }

        with patch("wifi_rotator.imprimir_baucher") as mock_print:
            result = ejecutar_flujo_completo(config, forzar=True)

        assert result is True
        mock_print.assert_called_once()

        state = json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))
        assert state["ssid"] == "WIFI_TEST"
        assert state["last_rotation_date"] == "2026-07-15"
        assert "current_psk" not in state

    def test_already_rotated_skips(self, tmp_path, monkeypatch, frozen_today):
        monkeypatch.setattr("wifi_rotator.BASE_DIR", str(tmp_path))
        state = {"last_rotation_date": "2026-07-15", "ssid": "W", "timestamp": ""}
        (tmp_path / "state.json").write_text(json.dumps(state))
        config = {"router": {"type": "mock", "ssid": "WIFI", "security_type": "WPA"},
                   "rotation": {}}

        with patch("wifi_rotator.generar_contrasena") as mock_gen:
            result = ejecutar_flujo_completo(config, forzar=False)
            mock_gen.assert_not_called()

        assert result is True

    def test_force_mode_ignores_state(self, tmp_path, monkeypatch, frozen_today):
        monkeypatch.setattr("wifi_rotator.BASE_DIR", str(tmp_path))
        (tmp_path / "qr").mkdir(exist_ok=True)
        monkeypatch.setattr("wifi_rotator.QR_DIR", str(tmp_path / "qr"))
        state = {"last_rotation_date": "2026-07-15", "ssid": "W", "timestamp": ""}
        (tmp_path / "state.json").write_text(json.dumps(state))

        config = {"router": {"type": "mock", "ssid": "WIFI", "security_type": "WPA"},
                   "rotation": {"psk_length": 10, "use_readable_words": True},
                   "printer": {"connection": "none", "show_psk_on_voucher": True,
                                "footer_text": "F", "voucher_valid_hours": 24}}

        with patch("wifi_rotator.imprimir_baucher"):
            result = ejecutar_flujo_completo(config, forzar=True)

        assert result is True
        state = json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))
        assert state["last_rotation_date"] == "2026-07-15"

    def test_router_failure_stops_flow(self, tmp_path, monkeypatch):
        monkeypatch.setattr("wifi_rotator.BASE_DIR", str(tmp_path))
        config = {"router": {"type": "mock", "ssid": "WIFI", "security_type": "WPA"},
                   "rotation": {"psk_length": 10, "use_readable_words": True}}

        with patch("wifi_rotator.aplicar_cambio_router", return_value=False):
            with patch("wifi_rotator.generar_codigo_qr") as mock_qr:
                with patch("wifi_rotator.registrar_estado") as mock_st:
                    result = ejecutar_flujo_completo(config, forzar=True)

        assert result is False
        mock_qr.assert_not_called()
        mock_st.assert_not_called()

    def test_qr_failure_stops_flow(self, tmp_path, monkeypatch):
        monkeypatch.setattr("wifi_rotator.BASE_DIR", str(tmp_path))
        config = {"router": {"type": "mock", "ssid": "WIFI", "security_type": "WPA"},
                   "rotation": {"psk_length": 10, "use_readable_words": True}}

        with patch("wifi_rotator.aplicar_cambio_router", return_value=True):
            with patch("wifi_rotator.generar_codigo_qr", return_value=False):
                with patch("wifi_rotator.registrar_estado") as mock_st:
                    result = ejecutar_flujo_completo(config, forzar=True)

        assert result is False
        mock_st.assert_not_called()

    def test_printer_failure_does_not_stop_flow(self, tmp_path, monkeypatch):
        monkeypatch.setattr("wifi_rotator.BASE_DIR", str(tmp_path))
        (tmp_path / "qr").mkdir(exist_ok=True)
        monkeypatch.setattr("wifi_rotator.QR_DIR", str(tmp_path / "qr"))

        config = {"router": {"type": "mock", "ssid": "WIFI", "security_type": "WPA"},
                   "printer": {"connection": "none", "show_psk_on_voucher": True,
                                "footer_text": "F", "voucher_valid_hours": 24},
                   "rotation": {"psk_length": 10, "use_readable_words": True}}

        with patch("wifi_rotator.imprimir_baucher", side_effect=Exception("No paper")):
            result = ejecutar_flujo_completo(config, forzar=True)

        assert result is True
        assert (tmp_path / "state.json").exists()
