import re
import secrets
import pytest
from wifi_rotator import generar_contrasena


class TestGenerarContrasenaReadable:
    def test_default_length_at_least_10(self):
        pwd = generar_contrasena()
        assert len(pwd) >= 10

    def test_contains_three_digit_number(self):
        pwd = generar_contrasena()
        assert re.search(r"\d{3}", pwd), f"Falta numero de 3 digitos en: {pwd}"

    def test_no_shell_metacharacters(self):
        for _ in range(500):
            pwd = generar_contrasena(use_readable=True)
            dangerous = re.findall(r"[`;$|&\\\"'<>()\[\]{}]", pwd)
            assert not dangerous, f"Caracteres peligrosos en: {pwd}"

    def test_uniqueness_across_100_calls(self):
        passwords = {generar_contrasena() for _ in range(100)}
        assert len(passwords) > 90, f"Solo {len(passwords)} unicas de 100"

    def test_respects_minimum_length(self):
        for _ in range(50):
            pwd = generar_contrasena(length=8)
            assert len(pwd) >= 8, f"Longitud {len(pwd)} menor a 8"

    def test_readable_always_returns_with_adj_sust_num(self):
        pwd = generar_contrasena(length=20)
        assert len(pwd) >= 10
        assert any(c.isdigit() for c in pwd), "Falta numero en contrasena legible"


class TestGenerarContrasenaAlphanumeric:
    def test_exact_length(self):
        for length in [8, 12, 16, 24]:
            pwd = generar_contrasena(length=length, use_readable=False)
            assert len(pwd) == length, f"Longitud esperada {length}, obtenida {len(pwd)}"

    def test_excludes_confusable_characters(self):
        for _ in range(500):
            pwd = generar_contrasena(length=12, use_readable=False)
            confusos = set(pwd) & set("O0Il1")
            assert not confusos, f"Caracteres confusos en: {pwd}: {confusos}"

    def test_only_allowed_charset(self):
        allowed = set("abcdefghjkmnpqrstuvwxyzABCDEFGHJKMNPQRSTUVWXYZ23456789")
        for _ in range(200):
            pwd = generar_contrasena(length=20, use_readable=False)
            assert set(pwd).issubset(allowed), f"Chars no permitidos en: {pwd}"

    def test_empty_length_returns_empty(self):
        pwd = generar_contrasena(length=0, use_readable=False)
        assert pwd == ""
