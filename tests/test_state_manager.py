import json
import pytest
from wifi_rotator import ya_se_roto_hoy, registrar_estado


class TestYaSeRotoHoy:
    def test_no_state_file_returns_false(self, tmp_path, monkeypatch):
        monkeypatch.setattr("wifi_rotator.BASE_DIR", str(tmp_path))
        assert ya_se_roto_hoy() is False

    def test_today_date_returns_true(self, tmp_path, monkeypatch, frozen_today):
        state = {"last_rotation_date": "2026-07-15", "ssid": "WIFI_TEST"}
        (tmp_path / "state.json").write_text(json.dumps(state))
        monkeypatch.setattr("wifi_rotator.BASE_DIR", str(tmp_path))
        assert ya_se_roto_hoy() is True

    def test_yesterday_date_returns_false(self, tmp_path, monkeypatch, frozen_today):
        state = {"last_rotation_date": "2026-07-14", "ssid": "WIFI_TEST"}
        (tmp_path / "state.json").write_text(json.dumps(state))
        monkeypatch.setattr("wifi_rotator.BASE_DIR", str(tmp_path))
        assert ya_se_roto_hoy() is False

    def test_corrupted_json_returns_false(self, tmp_path, monkeypatch):
        (tmp_path / "state.json").write_text("{invalid json", encoding="utf-8")
        monkeypatch.setattr("wifi_rotator.BASE_DIR", str(tmp_path))
        assert ya_se_roto_hoy() is False

    def test_missing_key_returns_false(self, tmp_path, monkeypatch, frozen_today):
        state = {"ssid": "WIFI_TEST"}
        (tmp_path / "state.json").write_text(json.dumps(state))
        monkeypatch.setattr("wifi_rotator.BASE_DIR", str(tmp_path))
        assert ya_se_roto_hoy() is False


class TestRegistrarEstado:
    def test_creates_file_with_correct_structure(self, tmp_path, monkeypatch, frozen_today):
        monkeypatch.setattr("wifi_rotator.BASE_DIR", str(tmp_path))
        registrar_estado("WIFI_TEST")

        saved = json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))
        assert saved["last_rotation_date"] == "2026-07-15"
        assert saved["ssid"] == "WIFI_TEST"
        assert "current_psk" not in saved
        assert "timestamp" in saved

    def test_overwrites_previous_state(self, tmp_path, monkeypatch, frozen_today):
        monkeypatch.setattr("wifi_rotator.BASE_DIR", str(tmp_path))
        registrar_estado("OLD_SSID")
        registrar_estado("NEW_SSID")

        saved = json.loads((tmp_path / "state.json").read_text(encoding="utf-8"))
        assert saved["ssid"] == "NEW_SSID"
