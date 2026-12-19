"""
------------------
環境変数の解析と検証
------------------
アプリケーション設定として環境変数を読むのはこのモジュールだけです。
特権インテントは明示的な opt-in で、既定では無効です。
"""

# ------------------
# 取り込み
# ------------------
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping


# ------------------
# 設定値の型
# ------------------
@dataclass(frozen=True)
class AppConfig:
    """
    ------------------
    アプリケーション設定
    ------------------
    """

    discord_token: str
    discord_application_id: str
    discord_guild_ids: tuple[str, ...]
    data_dir: str
    log_level: str
    enable_message_content_intent: bool
    enable_guild_members_intent: bool
    sync_commands_on_start: bool


# ------------------
# 設定エラー
# ------------------
class ConfigError(Exception):
    """
    ------------------
    設定の不備を表す例外
    ------------------
    """


# ------------------
# 既知の環境変数
# ------------------
KNOWN_KEYS = frozenset(
    {
        "DISCORD_TOKEN",
        "DISCORD_APPLICATION_ID",
        "DISCORD_GUILD_IDS",
        "DATA_DIR",
        "LOG_LEVEL",
        "ENABLE_MESSAGE_CONTENT_INTENT",
        "ENABLE_GUILD_MEMBERS_INTENT",
        "SYNC_COMMANDS_ON_START",
    }
)

# ------------------
# タイプミス検出の対象プレフィックス
# ------------------
WATCHED_PREFIXES = (
    "DISCORD_",
    "DATA_",
    "LOG_",
    "ENABLE_",
    "SYNC_",
)

# ------------------
# Discord の ID 形式
# ------------------
SNOWFLAKE = re.compile(r"^\d{17,20}$")


# ------------------
# .env の読み込み
# ------------------
def load_dotenv(path: str | Path = ".env") -> dict[str, str]:
    """
    ------------------
    .env を読む。既存の環境変数は上書きしない
    ------------------
    """
    values: dict[str, str] = {}
    dotenv_path = Path(path)
    if not dotenv_path.is_file():
        return values
    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line.removeprefix("export ").strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key and key not in os.environ:
            values[key] = value
    return values


# ------------------
# 真偽値の解析
# ------------------
def _parse_bool(env: Mapping[str, str], key: str, fallback: bool) -> bool:
    """
    ------------------
    真偽値として読む
    ------------------
    """
    raw = env.get(key, "").strip().lower()
    if raw == "":
        return fallback
    if raw in ("true", "1", "yes", "on"):
        return True
    if raw in ("false", "0", "no", "off"):
        return False
    raise ConfigError(
        f"{key} must be a boolean (true/false), got {env.get(key)!r}."
    )


# ------------------
# ID の解析
# ------------------
def _parse_snowflake(env: Mapping[str, str], key: str) -> str:
    """
    ------------------
    Discord の ID として読む
    ------------------
    """
    raw = env.get(key, "").strip()
    if raw and not SNOWFLAKE.match(raw):
        raise ConfigError(f"{key} must be a Discord snowflake ID.")
    return raw


# ------------------
# 設定全体の解析
# ------------------
def parse_config(env: Mapping[str, str]) -> AppConfig:
    """
    ------------------
    環境変数から設定を組み立てる
    ------------------
    """
    unknown = sorted(
        key
        for key in env
        if key not in KNOWN_KEYS
        and any(key.startswith(prefix) for prefix in WATCHED_PREFIXES)
    )
    if unknown:
        raise ConfigError(
            f"Unknown environment variable(s): {', '.join(unknown)}. "
            "Check for typos; see .env.example for the supported variables."
        )

    log_level = env.get("LOG_LEVEL", "").strip().lower() or "info"
    if log_level not in ("debug", "info", "warn", "error"):
        raise ConfigError(
            "LOG_LEVEL must be debug, info, warn or error, "
            f"got {env.get('LOG_LEVEL')!r}."
        )

    guild_ids = tuple(
        dict.fromkeys(
            part.strip()
            for part in env.get("DISCORD_GUILD_IDS", "").split(",")
            if part.strip()
        )
    )
    for guild_id in guild_ids:
        if not SNOWFLAKE.match(guild_id):
            raise ConfigError(
                "DISCORD_GUILD_IDS must contain Discord snowflake IDs."
            )

    return AppConfig(
        discord_token=env.get("DISCORD_TOKEN", "").strip(),
        discord_application_id=_parse_snowflake(
            env, "DISCORD_APPLICATION_ID"
        ),
        discord_guild_ids=guild_ids,
        data_dir=env.get("DATA_DIR", "").strip() or "./data",
        log_level=log_level,
        enable_message_content_intent=_parse_bool(
            env, "ENABLE_MESSAGE_CONTENT_INTENT", False
        ),
        enable_guild_members_intent=_parse_bool(
            env, "ENABLE_GUILD_MEMBERS_INTENT", False
        ),
        sync_commands_on_start=_parse_bool(
            env, "SYNC_COMMANDS_ON_START", False
        ),
    )


# ------------------
# プロセス共通の設定
# ------------------
_cached: AppConfig | None = None


# ------------------
# 設定の取得
# ------------------
def get_config() -> AppConfig:
    """
    ------------------
    .env とプロセス環境から一度だけ解析して返す
    ------------------
    """
    global _cached
    if _cached is None:
        env = dict(load_dotenv())
        env.update(os.environ)
        _cached = parse_config(env)
    return _cached


# ------------------
# 必須値の確認
# ------------------
def require_config(config: AppConfig, keys: tuple[str, ...]) -> None:
    """
    ------------------
    必須値が無ければ分かりやすく失敗させる
    ------------------
    """
    names = {
        "discord_token": "DISCORD_TOKEN",
        "discord_application_id": "DISCORD_APPLICATION_ID",
    }
    missing = [names[key] for key in keys if not getattr(config, key)]
    if missing:
        verb = "are" if len(missing) > 1 else "is"
        raise ConfigError(
            f"{' and '.join(missing)} {verb} required. "
            "Copy .env.example to .env and set the value(s)."
        )
