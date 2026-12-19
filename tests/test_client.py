"""
------------------
クライアント組み立てのテスト
------------------
"""

# ------------------
# 取り込み
# ------------------
from __future__ import annotations

import unittest

from sabanpu.client import build_intents
from sabanpu.config import parse_config


# ------------------
# インテントテスト
# ------------------
class IntentsTest(unittest.TestCase):
    """
    ------------------
    discord.py の実属性で組み立てられること
    ------------------
    """

    # ------------------
    # 既定のインテント
    # ------------------
    def test_build_intents_defaults(self) -> None:
        """
        ------------------
        特権インテントは既定で無効、通常インテントは有効
        ------------------
        """
        intents = build_intents(parse_config({}))
        self.assertTrue(intents.guilds)
        self.assertTrue(intents.guild_messages)
        self.assertTrue(intents.voice_states)
        self.assertFalse(intents.message_content)
        self.assertFalse(intents.members)

    # ------------------
    # opt-in のインテント
    # ------------------
    def test_build_intents_opt_in(self) -> None:
        """
        ------------------
        設定で有効化した特権インテントだけが付く
        ------------------
        """
        intents = build_intents(
            parse_config(
                {
                    "ENABLE_MESSAGE_CONTENT_INTENT": "true",
                    "ENABLE_GUILD_MEMBERS_INTENT": "true",
                }
            )
        )
        self.assertTrue(intents.message_content)
        self.assertTrue(intents.members)


# ------------------
# 直接実行
# ------------------
if __name__ == "__main__":
    unittest.main()
