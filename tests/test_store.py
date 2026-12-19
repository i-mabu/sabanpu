"""
------------------
SQLite ストアのテスト
------------------
"""

# ------------------
# 取り込み
# ------------------
from __future__ import annotations

import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone

from sabanpu.domain import BUILTIN_SERVICES
from sabanpu.store import SabanpuStore


# ------------------
# ストアテスト
# ------------------
class StoreTest(unittest.TestCase):
    """
    ------------------
    設定、bump、活動集計
    ------------------
    """

    # ------------------
    # 前準備
    # ------------------
    def setUp(self) -> None:
        """
        ------------------
        一時 DB を用意する
        ------------------
        """
        self.temporary = tempfile.TemporaryDirectory()
        self.store = SabanpuStore(self.temporary.name)
        self.guild_id = 123456789012345678

    # ------------------
    # 後片付け
    # ------------------
    def tearDown(self) -> None:
        """
        ------------------
        DB と一時ディレクトリを閉じる
        ------------------
        """
        self.store.close()
        self.temporary.cleanup()

    # ------------------
    # bump 記録と重複防止
    # ------------------
    def test_record_bump_and_deduplicate(self) -> None:
        """
        ------------------
        同じ成功メッセージは一度だけ記録する
        ------------------
        """
        service = BUILTIN_SERVICES["disboard"]
        bumped_at = datetime(2026, 12, 15, 0, 0, tzinfo=timezone.utc)
        state = self.store.record_bump(
            self.guild_id, service, bumped_at, source_message_id=999
        )
        self.assertIsNotNone(state)
        assert state is not None
        self.assertEqual(
            state.next_at, bumped_at + timedelta(hours=2)
        )
        duplicate = self.store.record_bump(
            self.guild_id, service, bumped_at, source_message_id=999
        )
        self.assertIsNone(duplicate)
        self.assertEqual(
            self.store.bump_count_since(
                self.guild_id, bumped_at - timedelta(days=1)
            ),
            1,
        )

    # ------------------
    # リマインダー期限
    # ------------------
    def test_due_reminder_and_snooze(self) -> None:
        """
        ------------------
        期限到来と先送りを判定する
        ------------------
        """
        self.store.update_settings(
            self.guild_id, notification_channel_id=222
        )
        service = BUILTIN_SERVICES["dissoku"]
        bumped_at = datetime(2026, 12, 15, 0, 0, tzinfo=timezone.utc)
        self.store.record_bump(self.guild_id, service, bumped_at)
        due_at = bumped_at + timedelta(hours=2)
        self.assertEqual(len(self.store.due_reminders(due_at)), 1)
        self.store.snooze_reminder(
            self.guild_id,
            service.key,
            due_at + timedelta(minutes=30),
        )
        self.assertEqual(len(self.store.due_reminders(due_at)), 0)
        self.assertEqual(
            len(
                self.store.due_reminders(
                    due_at + timedelta(minutes=30)
                )
            ),
            1,
        )

    # ------------------
    # 再通知の間隔拡大
    # ------------------
    def test_reminder_backoff(self) -> None:
        """
        ------------------
        再通知は回数に応じて間隔が広がる
        ------------------
        """
        self.store.update_settings(
            self.guild_id, notification_channel_id=222
        )
        service = BUILTIN_SERVICES["dissoku"]
        bumped_at = datetime(2026, 12, 15, 0, 0, tzinfo=timezone.utc)
        self.store.record_bump(self.guild_id, service, bumped_at)
        due_at = bumped_at + timedelta(hours=2)
        self.store.mark_reminder_sent(
            self.guild_id, service.key, due_at
        )
        # 1回目の再通知は60分後
        self.assertEqual(
            len(self.store.due_reminders(due_at + timedelta(minutes=59))),
            0,
        )
        self.assertEqual(
            len(self.store.due_reminders(due_at + timedelta(minutes=60))),
            1,
        )
        self.store.mark_reminder_sent(
            self.guild_id, service.key, due_at + timedelta(minutes=60)
        )
        # 2回目の再通知は120分後まで出ない
        self.assertEqual(
            len(
                self.store.due_reminders(
                    due_at + timedelta(minutes=60 + 119)
                )
            ),
            0,
        )
        self.assertEqual(
            len(
                self.store.due_reminders(
                    due_at + timedelta(minutes=60 + 120)
                )
            ),
            1,
        )

    # ------------------
    # サービス無効化
    # ------------------
    def test_disable_builtin_service(self) -> None:
        """
        ------------------
        組み込みサービスを個別に止められる
        ------------------
        """
        self.store.set_service_enabled(
            self.guild_id, "dissoku", False
        )
        keys = {
            service.key
            for service in self.store.list_services(self.guild_id)
        }
        self.assertEqual(keys, {"disboard", "dcafe", "dicoall"})

    # ------------------
    # ラベルでの取得
    # ------------------
    def test_get_service_by_label(self) -> None:
        """
        ------------------
        キーだけでなく表示名でも引ける
        ------------------
        """
        service = self.store.get_service(self.guild_id, "DISBOARD")
        self.assertIsNotNone(service)
        self.assertEqual(service.key, "disboard")  # type: ignore[union-attr]
        self.assertEqual(
            self.store.resolve_service_key(self.guild_id, "ディス速"),
            "dissoku",
        )
        self.assertIsNone(
            self.store.resolve_service_key(self.guild_id, "ない")
        )

    # ------------------
    # 活動集計
    # ------------------
    def test_activity_report(self) -> None:
        """
        ------------------
        件数、人数、時間帯を集計する
        ------------------
        """
        at = datetime(2026, 12, 15, 12, 0, tzinfo=timezone.utc)
        self.store.record_message_activity(
            self.guild_id, 111, 333, at, "Asia/Tokyo"
        )
        self.store.record_message_activity(
            self.guild_id, 222, 333, at, "Asia/Tokyo"
        )
        self.store.record_join(self.guild_id, at, "Asia/Tokyo")
        self.store.add_voice_minutes(
            self.guild_id, 45, at, "Asia/Tokyo"
        )
        report = self.store.activity_report(
            self.guild_id, date(2026, 12, 15), date(2026, 12, 15)
        )
        self.assertEqual(report.message_count, 2)
        self.assertEqual(report.active_user_count, 2)
        self.assertEqual(report.join_count, 1)
        self.assertEqual(report.voice_minutes, 45)
        self.assertEqual(report.top_channel_id, 333)
        self.assertEqual(report.peak_hour, 21)
        deleted = self.store.delete_user_activity(self.guild_id, 111)
        self.assertEqual(deleted, 1)


# ------------------
# 直接実行
# ------------------
if __name__ == "__main__":
    unittest.main()
