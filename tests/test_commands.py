"""
------------------
コマンド定義のテスト
------------------
"""

# ------------------
# 取り込み
# ------------------
from __future__ import annotations

import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock

import discord

from sabanpu.commands import TextChannelTransformer, command_payloads
from sabanpu.config import parse_config
from sabanpu.context import BotContext
from sabanpu.store import SabanpuStore


# ------------------
# コマンドテスト
# ------------------
class CommandTest(unittest.TestCase):
    """
    ------------------
    /sabanpu 配下の葉コマンド
    ------------------
    """

    # ------------------
    # コマンド一覧
    # ------------------
    def test_command_payloads(self) -> None:
        """
        ------------------
        想定した葉コマンドがそろっている
        ------------------
        """
        with tempfile.TemporaryDirectory() as temporary:
            store = SabanpuStore(temporary)
            try:
                payloads = command_payloads(
                    BotContext(config=parse_config({}), store=store)
                )
            finally:
                store.close()
        self.assertEqual(len(payloads), 1)
        self.assertEqual(payloads[0]["name"], "sabanpu")
        options = payloads[0]["options"]
        names = {option["name"] for option in options}  # type: ignore[union-attr]
        self.assertEqual(
            names,
            {
                "help",
                "setup",
                "status",
                "record",
                "service-list",
                "service-add",
                "service-remove",
                "service-toggle",
                "quiet",
                "reminder",
                "topic",
                "topic-setup",
                "welcome-setup",
                "activity",
                "report",
                "privacy",
                "forget-me",
            },
        )


# ------------------
# チャンネル変換テスト
# ------------------
class TextChannelTransformerTest(unittest.IsolatedAsyncioTestCase):
    """
    ------------------
    AppCommandChannel から実チャンネルへの解決
    ------------------
    """

    # ------------------
    # キャッシュから解決
    # ------------------
    async def test_resolves_app_command_channel(self) -> None:
        """
        ------------------
        id だけの値でもギルドの実チャンネルを返す
        ------------------
        """
        channel = MagicMock(spec=discord.TextChannel)
        guild = SimpleNamespace(get_channel=lambda channel_id: channel)
        interaction = SimpleNamespace(guild=guild)
        value = SimpleNamespace(id=123456789012345678)
        resolved = await TextChannelTransformer().transform(
            interaction,  # type: ignore[arg-type]
            value,
        )
        self.assertIs(resolved, channel)


# ------------------
# 直接実行
# ------------------
if __name__ == "__main__":
    unittest.main()
