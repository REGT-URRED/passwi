import json
import os
import sys
import pytest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


@pytest.fixture(autouse=True)
def isolate_filesystem(tmp_path, monkeypatch):
    qr_dir = tmp_path / "qr"
    log_dir = tmp_path / "logs"
    qr_dir.mkdir()
    log_dir.mkdir()

    config = {
        "router": {"type": "mock", "ssid": "WIFI_INVITADOS", "security_type": "WPA",
                   "ip": "192.168.1.1", "username": "root", "ssh_port": 22},
        "printer": {"connection": "none", "show_psk_on_voucher": True,
                     "footer_text": "Footer test", "voucher_valid_hours": 24},
        "rotation": {"psk_length": 10, "use_readable_words": True}
    }
    (tmp_path / "config.json").write_text(json.dumps(config), encoding="utf-8")

    import wifi_rotator
    monkeypatch.setattr(wifi_rotator, "BASE_DIR", str(tmp_path))
    monkeypatch.setattr(wifi_rotator, "QR_DIR", str(qr_dir))
    monkeypatch.setattr(wifi_rotator, "LOG_DIR", str(log_dir))

    yield tmp_path

    for f in log_dir.glob("*.log"):
        f.unlink(missing_ok=True)


@pytest.fixture
def sample_config(tmp_path):
    return {
        "router": {"type": "mock", "ssid": "WIFI_INVITADOS", "security_type": "WPA",
                    "ip": "192.168.1.1", "username": "root", "ssh_port": 22},
        "printer": {"connection": "none", "show_psk_on_voucher": True,
                     "footer_text": "Gracias", "voucher_valid_hours": 24},
        "rotation": {"psk_length": 10, "use_readable_words": True}
    }


@pytest.fixture
def frozen_today(monkeypatch):
    from datetime import datetime

    class FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 7, 15, 10, 30, 0)

    monkeypatch.setattr("wifi_rotator.datetime", FrozenDatetime)
    monkeypatch.setattr("printer_module.datetime", FrozenDatetime)
    return FrozenDatetime


@pytest.fixture
def mock_ssh_success():
    with patch("paramiko.SSHClient") as mock_client:
        instance = MagicMock()
        mock_client.return_value = instance
        stdout = MagicMock()
        stdout.read.return_value = b"SUCCESS\n"
        stderr = MagicMock()
        stderr.read.return_value = b""
        instance.exec_command.return_value = (MagicMock(), stdout, stderr)
        yield mock_client


@pytest.fixture
def mock_ssh_failure():
    with patch("paramiko.SSHClient") as mock_client:
        instance = MagicMock()
        mock_client.return_value = instance
        instance.connect.side_effect = OSError("Connection refused")
        yield mock_client
