"""
------------------
時刻まわりのテスト
------------------
"""

# ------------------
# 取り込み
# ------------------
from __future__ import annotations

import unittest
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from sabanpu.domain import format_duration, is_quiet_time, parse_clock


# ------------------
# ドメインテスト
# ------------------
class DomainTest(unittest.TestCase):
    """
    ------------------
    静かな時間帯と表示
    ------------------
    """

    # ------------------
    # 日付またぎ
    # ------------------
    def test_quiet_time_across_midnight(self) -> None:
        """
        ------------------
        23時から7時までの指定を判定する
        ------------------
        """
        tokyo = ZoneInfo("Asia/Tokyo")
        self.assertTrue(
            is_quiet_time(
                datetime(2026, 12, 15, 23, 30, tzinfo=tokyo),
                "23:00",
                "07:00",
            )
        )
        self.assertTrue(
            is_quiet_time(
                datetime(2026, 12, 16, 6, 59, tzinfo=tokyo),
                "23:00",
                "07:00",
            )
        )
        self.assertFalse(
            is_quiet_time(
                datetime(2026, 12, 16, 12, 0, tzinfo=tokyo),
                "23:00",
                "07:00",
            )
        )

    # ------------------
    # 時刻解析
    # ------------------
    def test_parse_clock_rejects_invalid(self) -> None:
        """
        ------------------
        24時以降を弾く
        ------------------
        """
        with self.assertRaises(ValueError):
            parse_clock("24:00")

    # ------------------
    # 残り時間
    # ------------------
    def test_format_duration(self) -> None:
        """
        ------------------
        分と時間を日本語で示す
        ------------------
        """
        self.assertEqual(
            format_duration(timedelta(minutes=45)), "あと45分"
        )
        self.assertEqual(
            format_duration(timedelta(hours=2)), "あと2時間"
        )
        self.assertEqual(
            format_duration(timedelta(hours=1, minutes=5)),
            "あと1時間5分",
        )


# ------------------
# 直接実行
# ------------------
if __name__ == "__main__":
    unittest.main()
