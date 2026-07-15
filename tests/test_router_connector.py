import pytest
from unittest.mock import patch, MagicMock
from wifi_rotator import aplicar_cambio_router


class TestRouterMock:
    def test_mock_always_returns_true(self):
        cfg = {"router": {"type": "mock", "ssid": "TEST"}}
        assert aplicar_cambio_router(cfg, "any_pwd") is True

    def test_mock_case_insensitive(self):
        cfg = {"router": {"type": "MOCK"}}
        assert aplicar_cambio_router(cfg, "pwd") is True


class TestRouterNoPassword:
    def test_openwrt_without_password_returns_false(self, monkeypatch):
        monkeypatch.delenv("ROUTER_PASSWORD", raising=False)
        cfg = {"router": {"type": "openwrt", "ip": "10.0.0.1", "ssid": "WIFI"}}
        assert aplicar_cambio_router(cfg, "test") is False


class TestRouterSSH:
    def test_paramiko_missing_returns_false(self, monkeypatch):
        monkeypatch.setenv("ROUTER_PASSWORD", "test123")
        with patch.dict("sys.modules", {"paramiko": None}):
            cfg = {"router": {"type": "openwrt", "ip": "10.0.0.1", "ssid": "WIFI"}}
            assert aplicar_cambio_router(cfg, "test") is False

    def test_openwrt_success(self, monkeypatch):
        monkeypatch.setenv("ROUTER_PASSWORD", "test123")
        with patch("paramiko.SSHClient") as mc:
            inst = MagicMock()
            mc.return_value = inst
            stdout = MagicMock()
            stdout.read.return_value = b"SUCCESS\n"
            stderr = MagicMock()
            stderr.read.return_value = b""
            inst.exec_command.return_value = (MagicMock(), stdout, stderr)
            cfg = {"router": {"type": "openwrt", "ip": "10.0.0.1", "ssid": "WIFI_TEST"}}
            assert aplicar_cambio_router(cfg, "newpass") is True

    def test_openwrt_ssid_not_found(self, monkeypatch):
        monkeypatch.setenv("ROUTER_PASSWORD", "test123")
        with patch("paramiko.SSHClient") as mc:
            inst = MagicMock()
            mc.return_value = inst
            stdout = MagicMock()
            stdout.read.return_value = b"SSID_NOT_FOUND\n"
            stderr = MagicMock()
            stderr.read.return_value = b""
            inst.exec_command.return_value = (MagicMock(), stdout, stderr)
            cfg = {"router": {"type": "openwrt", "ip": "10.0.0.1", "ssid": "MISSING"}}
            assert aplicar_cambio_router(cfg, "newpass") is False

    def test_mikrotik_success(self, monkeypatch):
        monkeypatch.setenv("ROUTER_PASSWORD", "test123")
        with patch("paramiko.SSHClient") as mc:
            inst = MagicMock()
            mc.return_value = inst
            stdout = MagicMock(); stdout.read.return_value = b""
            stderr = MagicMock(); stderr.read.return_value = b""
            inst.exec_command.return_value = (MagicMock(), stdout, stderr)
            cfg = {"router": {"type": "mikrotik", "ip": "10.0.0.2"}}
            assert aplicar_cambio_router(cfg, "newpass") is True

    def test_mikrotik_error(self, monkeypatch):
        monkeypatch.setenv("ROUTER_PASSWORD", "test123")
        with patch("paramiko.SSHClient") as mc:
            inst = MagicMock()
            mc.return_value = inst
            stdout = MagicMock(); stdout.read.return_value = b""
            stderr = MagicMock(); stderr.read.return_value = b"ERROR: invalid"
            inst.exec_command.return_value = (MagicMock(), stdout, stderr)
            cfg = {"router": {"type": "mikrotik", "ip": "10.0.0.2"}}
            assert aplicar_cambio_router(cfg, "newpass") is False

    def test_ssh_connection_refused(self, monkeypatch):
        monkeypatch.setenv("ROUTER_PASSWORD", "test123")
        with patch("paramiko.SSHClient") as mc:
            inst = MagicMock()
            mc.return_value = inst
            inst.connect.side_effect = OSError("Connection refused")
            cfg = {"router": {"type": "openwrt", "ip": "10.0.0.1", "ssid": "WIFI"}}
            assert aplicar_cambio_router(cfg, "newpass") is False

    def test_unknown_router_type(self, monkeypatch):
        monkeypatch.setenv("ROUTER_PASSWORD", "test123")
        with patch("paramiko.SSHClient"):
            cfg = {"router": {"type": "cisco", "ip": "10.0.0.1"}}
            assert aplicar_cambio_router(cfg, "newpass") is False

    def test_ssh_close_called_on_error(self, monkeypatch):
        monkeypatch.setenv("ROUTER_PASSWORD", "test123")
        with patch("paramiko.SSHClient") as mc:
            inst = MagicMock()
            mc.return_value = inst
            inst.connect.side_effect = Exception("Boom")
            cfg = {"router": {"type": "openwrt", "ip": "10.0.0.1"}}
            aplicar_cambio_router(cfg, "newpass")
            inst.close.assert_called_once()
