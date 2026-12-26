"""
🧪 埋め込み表示のテスト
"""

# 📌 取り込み
from __future__ import annotations

import unittest
from datetime import datetime, timezone

from sabanpu.domain import BUILTIN_SERVICES, BumpState
from sabanpu.embeds import reminder_embed


# 🧪 リマインダー表示テスト
class ReminderEmbedTest(unittest.TestCase):
    """
    🔔 いつから可能かと次回のお知らせを示す
    """

    # 📌 初回のお知らせ
    def test_first_reminder_shows_since_and_next_notice(self) -> None:
        """
        📌 可能になった時刻と次回のお知らせまでの目安を添える
        """
        service = BUILTIN_SERVICES["disboard"]
        next_at = datetime(2026, 12, 27, 0, 0, tzinfo=timezone.utc)
        embed = reminder_embed(
            [service],
            states={
                "disboard": BumpState(
                    guild_id=1,
                    service_key="disboard",
                    next_at=next_at,
                    reminder_count=0,
                )
            },
            repeat_minutes=60,
            max_count=3,
        )
        self.assertIn("から可能", embed.description)
        self.assertIn("次回のお知らせはあと1時間です（最大3回まで）", embed.description)

    # 📌 最後のお知らせ
    def test_last_reminder_says_it_is_the_last(self) -> None:
        """
        📌 上限に達する回では最後であることを示す
        """
        service = BUILTIN_SERVICES["disboard"]
        embed = reminder_embed(
            [service],
            states={
                "disboard": BumpState(
                    guild_id=1, service_key="disboard", reminder_count=2
                )
            },
            repeat_minutes=60,
            max_count=3,
        )
        self.assertIn("今回が最後のお知らせです", embed.description)
        self.assertNotIn("次回のお知らせは", embed.description)

    # 📌 状態なしでも従来表示
    def test_without_states_keeps_plain_message(self) -> None:
        """
        📌 状態が渡されない場合は従来どおりの文面になる
        """
        service = BUILTIN_SERVICES["disboard"]
        embed = reminder_embed([service])
        self.assertIn("できるときで大丈夫です", embed.description)
        self.assertNotIn("お知らせは", embed.description)


# 📌 直接実行
if __name__ == "__main__":
    unittest.main()
