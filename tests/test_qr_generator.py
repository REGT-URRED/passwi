import os
import pytest
from unittest.mock import patch, MagicMock
from wifi_rotator import generar_codigo_qr


class TestQRGenerator:
    def test_creates_qr_file(self, tmp_path, monkeypatch):
        qr_dir = tmp_path / "qr"
        qr_dir.mkdir(exist_ok=True)
        monkeypatch.setattr("wifi_rotator.QR_DIR", str(qr_dir))
        result = generar_codigo_qr("WIFI_TEST", "testpass", "WPA")
        assert result is True
        assert (qr_dir / "wifi_qr_actual.png").exists()

    def test_overwrites_existing_qr(self, tmp_path, monkeypatch):
        qr_dir = tmp_path / "qr"
        qr_dir.mkdir(exist_ok=True)
        existing = qr_dir / "wifi_qr_actual.png"
        existing.write_bytes(b"old qr data")
        monkeypatch.setattr("wifi_rotator.QR_DIR", str(qr_dir))
        result = generar_codigo_qr("WIFI_TEST", "newpass", "WPA")
        assert result is True
        assert existing.stat().st_size > 0

    def test_missing_qrcode_returns_false(self, monkeypatch):
        with patch.dict("sys.modules", {"qrcode": None}):
            result = generar_codigo_qr("SSID", "pass", "WPA")
        assert result is False

    def test_qrcode_exception_returns_false(self, tmp_path, monkeypatch):
        qr_dir = tmp_path / "qr"
        qr_dir.mkdir(exist_ok=True)
        monkeypatch.setattr("wifi_rotator.QR_DIR", str(qr_dir))
        with patch("qrcode.QRCode") as mock_qr:
            instance = MagicMock()
            instance.make_image.side_effect = Exception("PIL error")
            mock_qr.return_value = instance
            result = generar_codigo_qr("SSID", "pass", "WPA")
        assert result is False

    def test_payload_follows_wifi_standard(self, tmp_path, monkeypatch):
        qr_dir = tmp_path / "qr"
        qr_dir.mkdir(exist_ok=True)
        monkeypatch.setattr("wifi_rotator.QR_DIR", str(qr_dir))
        with patch("qrcode.QRCode") as mock_qr:
            instance = MagicMock()
            mock_qr.return_value = instance
            generar_codigo_qr("MiRed", "Clave123", "WPA")
        instance.add_data.assert_called_once_with("WIFI:S:MiRed;T:WPA;P:Clave123;;")

    def test_special_chars_in_ssid(self, tmp_path, monkeypatch):
        qr_dir = tmp_path / "qr"
        qr_dir.mkdir(exist_ok=True)
        monkeypatch.setattr("wifi_rotator.QR_DIR", str(qr_dir))
        with patch("qrcode.QRCode") as mock_qr:
            instance = MagicMock()
            mock_qr.return_value = instance
            generar_codigo_qr("WiFi 2.4G", "p@ss#", "WPA")
        instance.add_data.assert_called_once_with("WIFI:S:WiFi 2.4G;T:WPA;P:p@ss#;;")

    def test_handles_remove_permission_error(self, tmp_path, monkeypatch):
        qr_dir = tmp_path / "qr"
        qr_dir.mkdir(exist_ok=True)
        (qr_dir / "wifi_qr_actual.png").write_bytes(b"old")
        monkeypatch.setattr("wifi_rotator.QR_DIR", str(qr_dir))
        with patch("os.remove", side_effect=PermissionError("Denied")):
            result = generar_codigo_qr("SSID", "pass", "WPA")
        assert result is True
