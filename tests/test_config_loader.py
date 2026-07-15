import json
import pytest
from wifi_rotator import cargar_configuracion


class TestCargarConfiguracion:
    def test_loads_valid_config(self, tmp_path, monkeypatch):
        config = {"router": {"type": "mock"}, "rotation": {}}
        (tmp_path / "config.json").write_text(json.dumps(config))
        monkeypatch.setattr("wifi_rotator.BASE_DIR", str(tmp_path))

        loaded = cargar_configuracion()
        assert loaded["router"]["type"] == "mock"

    def test_missing_config_exits_with_code_1(self, tmp_path, monkeypatch):
        monkeypatch.setattr("wifi_rotator.BASE_DIR", str(tmp_path))
        config_path = tmp_path / "config.json"
        if config_path.exists():
            config_path.unlink()
        with pytest.raises(SystemExit) as exc:
            cargar_configuracion()
        assert exc.value.code == 1

    def test_missing_env_is_not_fatal(self, tmp_path, monkeypatch):
        config = {"router": {"type": "mock"}}
        (tmp_path / "config.json").write_text(json.dumps(config))
        monkeypatch.setattr("wifi_rotator.BASE_DIR", str(tmp_path))

        loaded = cargar_configuracion()
        assert loaded is not None
        assert loaded["router"]["type"] == "mock"

    def test_invalid_json_raises_decode_error(self, tmp_path, monkeypatch):
        (tmp_path / "config.json").write_text("{invalid json", encoding="utf-8")
        monkeypatch.setattr("wifi_rotator.BASE_DIR", str(tmp_path))

        with pytest.raises(json.JSONDecodeError):
            cargar_configuracion()
