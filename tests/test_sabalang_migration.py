"""
🧪 SabaLang版への変換と棚卸し一致のテスト
"""

# 📌 取り込み
from __future__ import annotations

import importlib.util
import json
import pathlib
import re
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

from sabanpu.domain import BUILTIN_SERVICES, ServiceDefinition
from sabanpu.store import SabanpuStore
from sabanpu.topics import TOPICS

ROOT = pathlib.Path(__file__).resolve().parent.parent
SABALANG_DIR = ROOT / "sabalang"
NOW = datetime(2026, 12, 27, 3, 0, tzinfo=timezone.utc)
GUILD_ID = 300000000000000001


# 📌 変換スクリプトの読み込み
def load_migration():
    """
    🗄️ sabalang/scripts/migrate_from_python.py を読み込む
    """
    path = SABALANG_DIR / "scripts" / "migrate_from_python.py"
    spec = importlib.util.spec_from_file_location(
        "migrate_from_python", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# 🧪 変換テスト
class SabalangMigrationTest(unittest.TestCase):
    """
    🗄️ 合成DBの変換、退避、照合、棚卸しの一致
    """

    # 📌 前準備
    def setUp(self) -> None:
        """
        🗄️ 合成のPython版DBを用意する
        """
        self.temporary = tempfile.TemporaryDirectory()
        self.directory = pathlib.Path(self.temporary.name)
        store = SabanpuStore(str(self.directory / "data"))
        store.update_settings(
            GUILD_ID,
            notification_channel_id=200000000000000001,
            mention_role_id=600000000000000001,
            timezone="Asia/Tokyo",
            quiet_start="23:00",
            quiet_end="07:00",
            thank_you_enabled=True,
            reminder_repeat_minutes=45,
            reminder_max_count=2,
            topic_channel_id=200000000000000002,
            topic_time="20:30",
            topic_enabled=True,
            welcome_channel_id=200000000000000003,
            welcome_enabled=True,
            activity_enabled=True,
            weekly_report_enabled=True,
            weekly_report_time="09:30",
            last_topic_date="2026-12-26",
            last_weekly_report_key="2026-W52",
        )
        store.record_bump(
            GUILD_ID, BUILTIN_SERVICES["disboard"],
            NOW - timedelta(minutes=30),
            source_message_id=400000000000000001)
        store.record_bump(
            GUILD_ID, BUILTIN_SERVICES["dissoku"],
            NOW - timedelta(days=1),
            source_message_id=400000000000000002)
        store.add_custom_service(
            GUILD_ID,
            ServiceDefinition(
                key="example", label="Example",
                bot_id=123456789012345678, command_label="/up",
                cooldown_minutes=90,
                success_phrases=("表示順位を上げました",),
                builtin=False, command_id=123456789012345679,
                command_names=("up",)))
        store.set_service_enabled(GUILD_ID, "dcafe", False)
        store.record_topic(GUILD_ID, "chat-01", NOW - timedelta(days=1))
        store.record_topic(GUILD_ID, "daily-02", NOW)
        store.record_message_activity(
            GUILD_ID, 100000000000000001, 200000000000000002,
            NOW, "Asia/Tokyo")
        store.record_message_activity(
            GUILD_ID, 100000000000000002, 200000000000000002,
            NOW, "Asia/Tokyo")
        store.record_join(GUILD_ID, NOW, "Asia/Tokyo")
        store.add_voice_minutes(GUILD_ID, 35, NOW, "Asia/Tokyo")
        store.close()
        self.source = self.directory / "data" / "sabanpu.db"
        self.target = self.directory / "sabanpu.store.db"
        self.migration = load_migration()

    # 🧹 後片付け
    def tearDown(self) -> None:
        """
        📁 一時ディレクトリを閉じる
        """
        self.temporary.cleanup()

    # 🗄️ 変換後のstore値
    def stored_fields(self) -> dict[str, object]:
        """
        🧪 変換先storeの全項目を辞書で返す
        """
        conn = sqlite3.connect(self.target)
        try:
            rows = conn.execute(
                "SELECT field, value FROM sabalang_store "
                "WHERE scope='guild' AND scope_id=?",
                (str(GUILD_ID),)).fetchall()
        finally:
            conn.close()
        return {name: json.loads(value) for name, value in rows}

    # 🔄 件数・設定値・整合性
    def test_convert_counts_and_values(self) -> None:
        """
        🗄️ 設定・状態・集計が件数と値の両方で移る
        """
        report = self.migration.convert(
            self.source, self.target, now=NOW)
        self.assertEqual(report["guilds"], 1)
        self.assertEqual(report["settings"], 1)
        self.assertEqual(report["custom_services"], 1)
        self.assertEqual(report["disabled_services"], 1)
        self.assertEqual(report["bump_state"], 2)
        self.assertEqual(report["bump_events"], 2)
        self.assertEqual(report["bump_daily_total"], 2)
        self.assertEqual(report["warnings"], [])
        # 💡 旧DBの退避コピーが作られている
        backup = pathlib.Path(str(report["backup"]))
        self.assertTrue(backup.is_file())

        fields = self.stored_fields()
        self.assertEqual(
            set(fields), set(self.migration.STORE_FIELDS))
        self.assertEqual(
            fields["notification_channel_id"], "200000000000000001")
        self.assertEqual(fields["mention_role_id"], "600000000000000001")
        self.assertEqual(fields["quiet_start"], "23:00")
        self.assertEqual(fields["reminder_repeat_minutes"], 45)
        self.assertEqual(fields["reminder_max_count"], 2)
        self.assertTrue(fields["thank_you_enabled"])
        self.assertTrue(fields["topic_enabled"])
        # 💡 ISO週表記は月曜の日付へそろう
        self.assertEqual(fields["last_weekly_report_key"], "2026-12-21")
        custom = fields["custom_services"]
        assert isinstance(custom, dict)
        self.assertEqual(custom["example"]["cooldown_minutes"], 90)
        self.assertEqual(
            custom["example"]["bot_id"], "123456789012345678")
        self.assertEqual(fields["disabled_services"], {"dcafe": True})
        states = fields["bump_state"]
        assert isinstance(states, dict)
        self.assertEqual(
            states["disboard"]["next_at"],
            int((NOW + timedelta(minutes=90)).timestamp()))
        self.assertEqual(
            fields["bump_daily"],
            {"2026-12-26": 1, "2026-12-27": 1})
        self.assertEqual(
            fields["topic_history"], {"ids": ["daily-02", "chat-01"]})
        daily = fields["activity_daily"]
        assert isinstance(daily, dict)
        self.assertEqual(
            daily["2026-12-27"],
            {"messages": 2, "joins": 1, "voice_minutes": 35})
        users = fields["activity_users"]
        assert isinstance(users, dict)
        self.assertEqual(len(users["2026-12-27"]), 2)

    # 🧪 dry-runは書かない
    def test_dry_run_writes_nothing(self) -> None:
        """
        🗄️ dry-runでは変換先も退避も作らない
        """
        report = self.migration.convert(
            self.source, self.target, dry_run=True, now=NOW)
        self.assertTrue(report["dry_run"])
        self.assertFalse(self.target.exists())
        self.assertEqual(
            list(self.source.parent.glob("*.pre-sabalang-*.bak")), [])

    # ⚠️ 既存storeへの上書き防止
    def test_overwrite_guard(self) -> None:
        """
        🗄️ 既存値がある変換先は明示なしに上書きしない
        """
        self.migration.convert(self.source, self.target, now=NOW)
        with self.assertRaises(self.migration.MigrationError):
            self.migration.convert(self.source, self.target, now=NOW)
        report = self.migration.convert(
            self.source, self.target, overwrite=True, now=NOW)
        self.assertEqual(report["guilds"], 1)

    # 📌 store項目の一致
    def test_store_fields_match_saba(self) -> None:
        """
        🧩 sabanpu.saba の store guild と変換項目が一致する
        """
        source = (SABALANG_DIR / "sabanpu.saba").read_text(
            encoding="utf-8")
        block = re.search(
            r"store guild \{(.*?)\n\}", source, re.DOTALL)
        assert block is not None
        declared = re.findall(
            r"^  ([a-z_]+): (?:string|number|boolean|dict) default",
            block.group(1), re.MULTILINE)
        self.assertEqual(
            declared, list(self.migration.STORE_FIELDS))

    # 📌 組み込みサービスと話題の一致
    def test_builtin_services_and_topics_match(self) -> None:
        """
        🧩 掲示板定義と話題60件がPython版と一致する
        """
        services = (
            SABALANG_DIR / "parts" / "services.saba").read_text(
            encoding="utf-8")
        for service in BUILTIN_SERVICES.values():
            self.assertIn(f'key: "{service.key}"', services)
            self.assertIn(f'bot_id: "{service.bot_id}"', services)
            self.assertIn(
                f"cooldown_minutes: {service.cooldown_minutes}",
                services)
            for phrase in service.success_phrases:
                self.assertIn(phrase, services)
        topics = (SABALANG_DIR / "parts" / "topics.saba").read_text(
            encoding="utf-8")
        for topic in TOPICS:
            self.assertIn(f'id: "{topic.topic_id}"', topics)
            self.assertIn(topic.text, topics)

    # 📌 コマンドと任意モジュールの棚卸し
    def test_commands_and_modules(self) -> None:
        """
        🧩 /sabanpu 配下17件とenvモジュール既定offを確認する
        """
        source = (SABALANG_DIR / "sabanpu.saba").read_text(
            encoding="utf-8")
        commands = re.findall(
            r"^  command ([a-z-]+) \{", source, re.MULTILINE)
        self.assertEqual(commands, [
            "help", "setup", "status", "record", "service-list",
            "service-add", "service-remove", "service-toggle",
            "quiet", "reminder", "topic", "topic-setup",
            "welcome-setup", "activity", "report", "privacy",
            "forget-me",
        ])
        env_example = (SABALANG_DIR / ".env.example").read_text(
            encoding="utf-8")
        for name in ("TOPIC_MODULE_ENABLED", "WELCOME_MODULE_ENABLED",
                     "ACTIVITY_MODULE_ENABLED"):
            self.assertIn(f"{name}=off", env_example)
        # 💡 自動bump・報酬・個人ランキングの文言を方針として明記する
        self.assertIn("自動 bump、bumpへの報酬、個人ランキングは行いません",
                      source)


if __name__ == "__main__":
    unittest.main()
