"""
------------------
Bot 全体で共有する文脈
------------------
設定、ストア、実行時の一時状態をまとめます。
"""

# ------------------
# 取り込み
# ------------------
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from .config import AppConfig
from .store import SabanpuStore


# ------------------
# 共有文脈
# ------------------
@dataclass
class BotContext:
    """
    ------------------
    コマンドとイベントが共有する状態
    ------------------
    """

    config: AppConfig
    store: SabanpuStore
    client: object | None = None
    topic_cooldowns: dict[tuple[int, int], datetime] = field(
        default_factory=dict
    )
    voice_sessions: dict[tuple[int, int], datetime] = field(
        default_factory=dict
    )


# ------------------
# 掲示板 Bot の在籍確認
# ------------------
async def present_services(guild, services):
    """
    ------------------
    サーバーに入っている掲示板 Bot の分だけ返す
    入っていない掲示板は通知・表示の対象にしない
    ------------------
    """
    import discord

    present = []
    for service in services:
        if guild.get_member(service.bot_id) is not None:
            present.append(service)
            continue
        try:
            await guild.fetch_member(service.bot_id)
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            continue
        present.append(service)
    return present
