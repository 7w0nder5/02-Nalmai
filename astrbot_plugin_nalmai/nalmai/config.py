from __future__ import annotations

import math
import os
from dataclasses import dataclass
from pathlib import Path


def _bool_env(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _float_env(name: str, default: str, *, minimum: float, inclusive: bool) -> float:
    raw = os.getenv(name, default)
    try:
        value = float(raw)
    except ValueError as error:
        raise RuntimeError(f"{name} 必须是有限数值。") from error
    if not math.isfinite(value):
        raise RuntimeError(f"{name} 必须是有限数值。")
    if value < minimum or (not inclusive and value == minimum):
        operator = "大于等于" if inclusive else "大于"
        raise RuntimeError(f"{name} 必须{operator} {minimum:g}。")
    return value


def _int_env(name: str, default: str, *, minimum: int, maximum: int | None = None) -> int:
    raw = os.getenv(name, default)
    try:
        value = int(raw)
    except ValueError as error:
        raise RuntimeError(f"{name} 必须是整数。") from error
    if value < minimum or (maximum is not None and value > maximum):
        maximum_text = f" 且小于等于 {maximum}" if maximum is not None else ""
        raise RuntimeError(f"{name} 必须大于等于 {minimum}{maximum_text}。")
    return value


@dataclass(frozen=True, slots=True)
class Settings:
    database_path: Path
    fernet_key: str
    hmac_key: str
    internal_api_token: str
    allow_group_secrets: bool
    http_timeout_seconds: float
    b50_output_dir: Path
    arcade_provider: str = "unavailable"
    arcade_http_proxy: str | None = None
    local_api_port: int = 8000
    qq_expensive_cooldown_seconds: float = 30.0
    qq_max_concurrent_expensive: int = 2

    @classmethod
    def from_env(cls) -> "Settings":
        fernet_key = os.getenv("NALMAI_FERNET_KEY", "")
        hmac_key = os.getenv("NALMAI_HMAC_KEY", "")
        internal_api_token = os.getenv("NALMAI_INTERNAL_API_TOKEN", "")
        if not fernet_key or not hmac_key or not internal_api_token:
            raise RuntimeError(
                "NALMAI_FERNET_KEY、NALMAI_HMAC_KEY 与 "
                "NALMAI_INTERNAL_API_TOKEN 必须通过环境变量配置。"
            )
        return cls(
            database_path=Path(os.getenv("NALMAI_DATABASE_PATH", "./data/nalmai.sqlite3")),
            fernet_key=fernet_key,
            hmac_key=hmac_key,
            internal_api_token=internal_api_token,
            allow_group_secrets=_bool_env("NALMAI_ALLOW_GROUP_SECRETS"),
            http_timeout_seconds=_float_env(
                "NALMAI_HTTP_TIMEOUT_SECONDS", "15", minimum=0, inclusive=False
            ),
            b50_output_dir=Path(os.getenv("NALMAI_B50_OUTPUT_DIR", "./data")),
            arcade_provider=os.getenv(
                "NALMAI_ARCADE_PROVIDER", "unavailable"
            ).strip(),
            arcade_http_proxy=os.getenv("NALMAI_ARCADE_HTTP_PROXY") or None,
            local_api_port=_int_env(
                "NALMAI_LOCAL_API_PORT", "8000", minimum=1, maximum=65535
            ),
            qq_expensive_cooldown_seconds=_float_env(
                "NALMAI_QQ_EXPENSIVE_COOLDOWN_SECONDS",
                "30",
                minimum=0,
                inclusive=True,
            ),
            qq_max_concurrent_expensive=_int_env(
                "NALMAI_QQ_MAX_CONCURRENT_EXPENSIVE", "2", minimum=1
            ),
        )
