from __future__ import annotations

import pytest

from nalmai.config import Settings


REQUIRED = {
    "NALMAI_FERNET_KEY": "fernet",
    "NALMAI_HMAC_KEY": "hmac",
    "NALMAI_INTERNAL_API_TOKEN": "token",
}
NUMERIC = (
    "NALMAI_HTTP_TIMEOUT_SECONDS",
    "NALMAI_LOCAL_API_PORT",
    "NALMAI_QQ_EXPENSIVE_COOLDOWN_SECONDS",
    "NALMAI_QQ_MAX_CONCURRENT_EXPENSIVE",
)


def _prepare_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in NUMERIC:
        monkeypatch.delenv(name, raising=False)
    for name, secret in REQUIRED.items():
        monkeypatch.setenv(name, secret)


@pytest.mark.parametrize(
    ("name", "value", "message"),
    [
        ("NALMAI_HTTP_TIMEOUT_SECONDS", "nan", "必须是有限数值"),
        ("NALMAI_HTTP_TIMEOUT_SECONDS", "0", "必须大于 0"),
        ("NALMAI_LOCAL_API_PORT", "65536", "必须大于等于 1 且小于等于 65535"),
        ("NALMAI_LOCAL_API_PORT", "1.5", "必须是整数"),
        ("NALMAI_QQ_EXPENSIVE_COOLDOWN_SECONDS", "-0.1", "必须大于等于 0"),
        ("NALMAI_QQ_EXPENSIVE_COOLDOWN_SECONDS", "inf", "必须是有限数值"),
        ("NALMAI_QQ_MAX_CONCURRENT_EXPENSIVE", "0", "必须大于等于 1"),
    ],
)
def test_from_env_rejects_invalid_numeric_settings(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str, message: str
) -> None:
    _prepare_environment(monkeypatch)
    monkeypatch.setenv(name, value)

    with pytest.raises(RuntimeError, match=message):
        Settings.from_env()


def test_from_env_accepts_numeric_boundaries(monkeypatch: pytest.MonkeyPatch) -> None:
    _prepare_environment(monkeypatch)
    monkeypatch.setenv("NALMAI_HTTP_TIMEOUT_SECONDS", "0.001")
    monkeypatch.setenv("NALMAI_LOCAL_API_PORT", "65535")
    monkeypatch.setenv("NALMAI_QQ_EXPENSIVE_COOLDOWN_SECONDS", "0")
    monkeypatch.setenv("NALMAI_QQ_MAX_CONCURRENT_EXPENSIVE", "1")

    settings = Settings.from_env()

    assert settings.http_timeout_seconds == 0.001
    assert settings.local_api_port == 65535
    assert settings.qq_expensive_cooldown_seconds == 0
    assert settings.qq_max_concurrent_expensive == 1
