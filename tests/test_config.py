"""
------------------
設定解析のテスト
------------------
"""

# ------------------
# 取り込み
# ------------------
from __future__ import annotations

import unittest

from sabanpu.config import ConfigError, parse_config


# ------------------
# 設定テスト
# ------------------
class ConfigTest(unittest.TestCase):
    """
    ------------------
    環境変数の既定値と検証
    ------------------
    """

    # ------------------
    # 既定値
    # ------------------
    def test_defaults_are_safe(self) -> None:
        """
        ------------------
        特権インテントは既定で無効
        ------------------
        """
        config = parse_config({})
        self.assertFalse(config.enable_message_content_intent)
        self.assertFalse(config.enable_guild_members_intent)
        self.assertFalse(config.sync_commands_on_start)
        self.assertEqual(config.data_dir, "./data")

    # ------------------
    # ギルド ID
    # ------------------
    def test_guild_ids_are_deduplicated(self) -> None:
        """
        ------------------
        カンマ区切りを重複なしで読む
        ------------------
        """
        config = parse_config(
            {
                "DISCORD_GUILD_IDS": (
                    "123456789012345678, 123456789012345678,"
                    "234567890123456789"
                )
            }
        )
        self.assertEqual(
            config.discord_guild_ids,
            ("123456789012345678", "234567890123456789"),
        )

    # ------------------
    # タイプミス
    # ------------------
    def test_unknown_watched_key_is_rejected(self) -> None:
        """
        ------------------
        似た名前の未知変数を弾く
        ------------------
        """
        with self.assertRaises(ConfigError):
            parse_config({"DISCORD_TOKNE": "x"})


# ------------------
# 直接実行
# ------------------
if __name__ == "__main__":
    unittest.main()
