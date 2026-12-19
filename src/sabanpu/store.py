"""
------------------
SQLite ストア
------------------
設定、bump 状態、話題履歴、活動集計を標準ライブラリだけで保存します。
メッセージ本文は保存しません。
"""

# ------------------
# 取り込み
# ------------------
from __future__ import annotations

import sqlite3
import threading
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from .domain import (
    BUILTIN_SERVICES,
    COMMON_FAILURE_PHRASES,
    ActivityReport,
    BumpState,
    GuildSettings,
    ServiceDefinition,
    format_iso,
    get_timezone,
    parse_iso,
)


# ------------------
# 更新を許可する設定列
# ------------------
SETTING_COLUMNS = frozenset(
    {
        "notification_channel_id",
        "mention_role_id",
        "timezone",
        "quiet_start",
        "quiet_end",
        "thank_you_enabled",
        "reminder_repeat_minutes",
        "reminder_max_count",
        "topic_channel_id",
        "topic_time",
        "topic_enabled",
        "welcome_channel_id",
        "welcome_message",
        "welcome_enabled",
        "activity_enabled",
        "weekly_report_enabled",
        "weekly_report_time",
        "last_topic_date",
        "last_weekly_report_key",
    }
)

# ------------------
# 真偽値として保存する設定列
# ------------------
BOOLEAN_SETTING_COLUMNS = frozenset(
    {
        "thank_you_enabled",
        "topic_enabled",
        "welcome_enabled",
        "activity_enabled",
        "weekly_report_enabled",
    }
)


# ------------------
# ストア本体
# ------------------
class SabanpuStore:
    """
    ------------------
    SQLite への読み書きをまとめる
    ------------------
    """

    # ------------------
    # 初期化
    # ------------------
    def __init__(self, data_dir: str) -> None:
        """
        ------------------
        DB を開き、必要な表を用意する
        ------------------
        """
        directory = Path(data_dir)
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / "sabanpu.db"
        self._lock = threading.RLock()
        self._connection = sqlite3.connect(
            self.path, check_same_thread=False
        )
        self._connection.row_factory = sqlite3.Row
        with self._lock:
            self._connection.execute("PRAGMA journal_mode=WAL")
            self._connection.execute("PRAGMA foreign_keys=ON")
            self._create_schema()
            columns = {
                str(row[1])
                for row in self._connection.execute(
                    "PRAGMA table_info(custom_services)"
                )
            }
            if "command_id" not in columns:
                self._connection.execute(
                    "ALTER TABLE custom_services "
                    "ADD COLUMN command_id INTEGER"
                )
            self._connection.commit()

    # ------------------
    # 表の作成
    # ------------------
    def _create_schema(self) -> None:
        """
        ------------------
        初回起動時に表と索引を作る
        ------------------
        """
        self._connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS guild_settings (
                guild_id INTEGER PRIMARY KEY,
                notification_channel_id INTEGER,
                mention_role_id INTEGER,
                timezone TEXT NOT NULL DEFAULT 'Asia/Tokyo',
                quiet_start TEXT,
                quiet_end TEXT,
                thank_you_enabled INTEGER NOT NULL DEFAULT 0,
                reminder_repeat_minutes INTEGER NOT NULL DEFAULT 60,
                reminder_max_count INTEGER NOT NULL DEFAULT 3,
                topic_channel_id INTEGER,
                topic_time TEXT NOT NULL DEFAULT '20:00',
                topic_enabled INTEGER NOT NULL DEFAULT 0,
                welcome_channel_id INTEGER,
                welcome_message TEXT NOT NULL DEFAULT '',
                welcome_enabled INTEGER NOT NULL DEFAULT 0,
                activity_enabled INTEGER NOT NULL DEFAULT 0,
                weekly_report_enabled INTEGER NOT NULL DEFAULT 0,
                weekly_report_time TEXT NOT NULL DEFAULT '09:00',
                last_topic_date TEXT,
                last_weekly_report_key TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS custom_services (
                guild_id INTEGER NOT NULL,
                service_key TEXT NOT NULL,
                label TEXT NOT NULL,
                bot_id INTEGER NOT NULL,
                command_label TEXT NOT NULL,
                cooldown_minutes INTEGER NOT NULL,
                success_keyword TEXT NOT NULL,
                command_id INTEGER,
                PRIMARY KEY (guild_id, service_key)
            );

            CREATE TABLE IF NOT EXISTS disabled_services (
                guild_id INTEGER NOT NULL,
                service_key TEXT NOT NULL,
                PRIMARY KEY (guild_id, service_key)
            );

            CREATE TABLE IF NOT EXISTS bump_state (
                guild_id INTEGER NOT NULL,
                service_key TEXT NOT NULL,
                last_bumped_at TEXT,
                next_at TEXT,
                reminder_count INTEGER NOT NULL DEFAULT 0,
                last_reminder_at TEXT,
                snoozed_until TEXT,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (guild_id, service_key)
            );

            CREATE TABLE IF NOT EXISTS bump_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                guild_id INTEGER NOT NULL,
                service_key TEXT NOT NULL,
                bumped_at TEXT NOT NULL,
                source_message_id INTEGER UNIQUE
            );
            CREATE INDEX IF NOT EXISTS idx_bump_events_guild_time
                ON bump_events (guild_id, bumped_at);

            CREATE TABLE IF NOT EXISTS topic_history (
                guild_id INTEGER NOT NULL,
                topic_id TEXT NOT NULL,
                used_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_topic_history_guild_time
                ON topic_history (guild_id, used_at DESC);

            CREATE TABLE IF NOT EXISTS activity_daily (
                guild_id INTEGER NOT NULL,
                activity_date TEXT NOT NULL,
                message_count INTEGER NOT NULL DEFAULT 0,
                join_count INTEGER NOT NULL DEFAULT 0,
                voice_minutes INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (guild_id, activity_date)
            );

            CREATE TABLE IF NOT EXISTS activity_user_daily (
                guild_id INTEGER NOT NULL,
                activity_date TEXT NOT NULL,
                user_id INTEGER NOT NULL,
                message_count INTEGER NOT NULL DEFAULT 0,
                last_at TEXT NOT NULL,
                PRIMARY KEY (guild_id, activity_date, user_id)
            );

            CREATE TABLE IF NOT EXISTS activity_channel_daily (
                guild_id INTEGER NOT NULL,
                activity_date TEXT NOT NULL,
                channel_id INTEGER NOT NULL,
                message_count INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (guild_id, activity_date, channel_id)
            );

            CREATE TABLE IF NOT EXISTS activity_hourly (
                guild_id INTEGER NOT NULL,
                activity_date TEXT NOT NULL,
                hour INTEGER NOT NULL,
                message_count INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (guild_id, activity_date, hour)
            );
            """
        )

    # ------------------
    # 終了
    # ------------------
    def close(self) -> None:
        """
        ------------------
        DB 接続を閉じる
        ------------------
        """
        with self._lock:
            self._connection.close()

    # ------------------
    # 設定行の変換
    # ------------------
    @staticmethod
    def _settings_from_row(row: sqlite3.Row) -> GuildSettings:
        """
        ------------------
        DB 行を設定オブジェクトへ戻す
        ------------------
        """
        defaults = GuildSettings(guild_id=int(row["guild_id"]))
        return GuildSettings(
            guild_id=int(row["guild_id"]),
            notification_channel_id=row["notification_channel_id"],
            mention_role_id=row["mention_role_id"],
            timezone=row["timezone"] or defaults.timezone,
            quiet_start=row["quiet_start"],
            quiet_end=row["quiet_end"],
            thank_you_enabled=bool(row["thank_you_enabled"]),
            reminder_repeat_minutes=int(row["reminder_repeat_minutes"]),
            reminder_max_count=int(row["reminder_max_count"]),
            topic_channel_id=row["topic_channel_id"],
            topic_time=row["topic_time"] or defaults.topic_time,
            topic_enabled=bool(row["topic_enabled"]),
            welcome_channel_id=row["welcome_channel_id"],
            welcome_message=row["welcome_message"]
            or defaults.welcome_message,
            welcome_enabled=bool(row["welcome_enabled"]),
            activity_enabled=bool(row["activity_enabled"]),
            weekly_report_enabled=bool(row["weekly_report_enabled"]),
            weekly_report_time=row["weekly_report_time"]
            or defaults.weekly_report_time,
            last_topic_date=row["last_topic_date"],
            last_weekly_report_key=row["last_weekly_report_key"],
        )

    # ------------------
    # 設定の用意
    # ------------------
    def ensure_settings(self, guild_id: int) -> GuildSettings:
        """
        ------------------
        無ければ既定値で作って返す
        ------------------
        """
        now = format_iso(datetime.now(timezone.utc))
        defaults = GuildSettings(guild_id=guild_id)
        with self._lock:
            self._connection.execute(
                """
                INSERT OR IGNORE INTO guild_settings (
                    guild_id, welcome_message, created_at, updated_at
                ) VALUES (?, ?, ?, ?)
                """,
                (guild_id, defaults.welcome_message, now, now),
            )
            self._connection.commit()
        settings = self.get_settings(guild_id)
        assert settings is not None
        return settings

    # ------------------
    # 設定の取得
    # ------------------
    def get_settings(self, guild_id: int) -> GuildSettings | None:
        """
        ------------------
        保存済み設定だけを返す
        ------------------
        """
        with self._lock:
            row = self._connection.execute(
                "SELECT * FROM guild_settings WHERE guild_id = ?",
                (guild_id,),
            ).fetchone()
        return self._settings_from_row(row) if row else None

    # ------------------
    # 全設定の取得
    # ------------------
    def list_settings(self) -> list[GuildSettings]:
        """
        ------------------
        スケジューラ用に全ギルド設定を返す
        ------------------
        """
        with self._lock:
            rows = self._connection.execute(
                "SELECT * FROM guild_settings ORDER BY guild_id"
            ).fetchall()
        return [self._settings_from_row(row) for row in rows]

    # ------------------
    # 設定の更新
    # ------------------
    def update_settings(
        self, guild_id: int, **values: object
    ) -> GuildSettings:
        """
        ------------------
        許可列だけを更新する
        ------------------
        """
        unknown = set(values) - SETTING_COLUMNS
        if unknown:
            raise ValueError(f"unknown setting columns: {sorted(unknown)}")
        self.ensure_settings(guild_id)
        if not values:
            settings = self.get_settings(guild_id)
            assert settings is not None
            return settings
        assignments: list[str] = []
        parameters: list[object] = []
        for key, value in values.items():
            assignments.append(f"{key} = ?")
            if key in BOOLEAN_SETTING_COLUMNS:
                parameters.append(1 if value else 0)
            else:
                parameters.append(value)
        assignments.append("updated_at = ?")
        parameters.append(format_iso(datetime.now(timezone.utc)))
        parameters.append(guild_id)
        with self._lock:
            self._connection.execute(
                f"UPDATE guild_settings SET {', '.join(assignments)} "
                "WHERE guild_id = ?",
                parameters,
            )
            self._connection.commit()
        settings = self.get_settings(guild_id)
        assert settings is not None
        return settings

    # ------------------
    # 有効サービス一覧
    # ------------------
    def list_services(
        self, guild_id: int, include_disabled: bool = False
    ) -> list[ServiceDefinition]:
        """
        ------------------
        組み込みとカスタムを合わせて返す
        ------------------
        """
        with self._lock:
            disabled = {
                str(row["service_key"])
                for row in self._connection.execute(
                    "SELECT service_key FROM disabled_services "
                    "WHERE guild_id = ?",
                    (guild_id,),
                ).fetchall()
            }
            custom_rows = self._connection.execute(
                "SELECT * FROM custom_services WHERE guild_id = ? "
                "ORDER BY label",
                (guild_id,),
            ).fetchall()
        services = [
            service
            for key, service in BUILTIN_SERVICES.items()
            if include_disabled or key not in disabled
        ]
        for row in custom_rows:
            key = str(row["service_key"])
            if not include_disabled and key in disabled:
                continue
            services.append(
                ServiceDefinition(
                    key=key,
                    label=str(row["label"]),
                    bot_id=int(row["bot_id"]),
                    command_label=str(row["command_label"]),
                    cooldown_minutes=int(row["cooldown_minutes"]),
                    success_phrases=(str(row["success_keyword"]),),
                    failure_phrases=COMMON_FAILURE_PHRASES,
                    builtin=False,
                    command_id=(
                        int(row["command_id"])
                        if row["command_id"] is not None
                        else None
                    ),
                    command_names=(
                        str(row["command_label"]).lstrip("/"),
                    ),
                )
            )
        return services

    # ------------------
    # サービス取得
    # ------------------
    def get_service(
        self, guild_id: int, service_key: str
    ) -> ServiceDefinition | None:
        """
        ------------------
        有効なサービスだけを返す
        ------------------
        """
        for service in self.list_services(guild_id):
            if service.key == service_key or service.label == service_key:
                return service
        return None

    # ------------------
    # サービスキー解決
    # ------------------
    def resolve_service_key(
        self, guild_id: int, value: str
    ) -> str | None:
        """
        ------------------
        キーでも表示名でもキーへそろえる
        ------------------
        """
        for service in self.list_services(
            guild_id, include_disabled=True
        ):
            if service.key == value or service.label == value:
                return service.key
        return None

    # ------------------
    # サービス有効化状態
    # ------------------
    def is_service_enabled(self, guild_id: int, service_key: str) -> bool:
        """
        ------------------
        無効化一覧に入っていないかを見る
        ------------------
        """
        with self._lock:
            row = self._connection.execute(
                "SELECT 1 FROM disabled_services "
                "WHERE guild_id = ? AND service_key = ?",
                (guild_id, service_key),
            ).fetchone()
        return row is None

    # ------------------
    # サービスの有効・無効
    # ------------------
    def set_service_enabled(
        self, guild_id: int, service_key: str, enabled: bool
    ) -> None:
        """
        ------------------
        サービスごとの通知を切り替える
        ------------------
        """
        with self._lock:
            if enabled:
                self._connection.execute(
                    "DELETE FROM disabled_services "
                    "WHERE guild_id = ? AND service_key = ?",
                    (guild_id, service_key),
                )
            else:
                self._connection.execute(
                    "INSERT OR IGNORE INTO disabled_services "
                    "(guild_id, service_key) VALUES (?, ?)",
                    (guild_id, service_key),
                )
            self._connection.commit()

    # ------------------
    # カスタムサービス追加
    # ------------------
    def add_custom_service(
        self, guild_id: int, service: ServiceDefinition
    ) -> None:
        """
        ------------------
        管理者が定義した掲示板を追加する
        ------------------
        """
        if service.key in BUILTIN_SERVICES:
            raise ValueError("組み込みサービスと同じキーは使えません。")
        with self._lock:
            count = self._connection.execute(
                "SELECT COUNT(*) AS count FROM custom_services "
                "WHERE guild_id = ?",
                (guild_id,),
            ).fetchone()["count"]
            if int(count) >= 10:
                raise ValueError("カスタムサービスは10件までです。")
            self._connection.execute(
                """
                INSERT INTO custom_services (
                    guild_id, service_key, label, bot_id, command_label,
                    cooldown_minutes, success_keyword, command_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    guild_id,
                    service.key,
                    service.label,
                    service.bot_id,
                    service.command_label,
                    service.cooldown_minutes,
                    service.success_phrases[0],
                    service.command_id,
                ),
            )
            self._connection.commit()

    # ------------------
    # カスタムサービス削除
    # ------------------
    def remove_custom_service(self, guild_id: int, service_key: str) -> bool:
        """
        ------------------
        カスタム定義と状態を消す
        ------------------
        """
        with self._lock:
            cursor = self._connection.execute(
                "DELETE FROM custom_services "
                "WHERE guild_id = ? AND service_key = ?",
                (guild_id, service_key),
            )
            if cursor.rowcount:
                self._connection.execute(
                    "DELETE FROM bump_state "
                    "WHERE guild_id = ? AND service_key = ?",
                    (guild_id, service_key),
                )
                self._connection.execute(
                    "DELETE FROM disabled_services "
                    "WHERE guild_id = ? AND service_key = ?",
                    (guild_id, service_key),
                )
            self._connection.commit()
        return bool(cursor.rowcount)

    # ------------------
    # bump 状態行の変換
    # ------------------
    @staticmethod
    def _state_from_row(row: sqlite3.Row) -> BumpState:
        """
        ------------------
        DB 行を状態オブジェクトへ戻す
        ------------------
        """
        return BumpState(
            guild_id=int(row["guild_id"]),
            service_key=str(row["service_key"]),
            last_bumped_at=parse_iso(row["last_bumped_at"]),
            next_at=parse_iso(row["next_at"]),
            reminder_count=int(row["reminder_count"]),
            last_reminder_at=parse_iso(row["last_reminder_at"]),
            snoozed_until=parse_iso(row["snoozed_until"]),
        )

    # ------------------
    # bump の記録
    # ------------------
    def record_bump(
        self,
        guild_id: int,
        service: ServiceDefinition,
        bumped_at: datetime,
        source_message_id: int | None = None,
    ) -> BumpState | None:
        """
        ------------------
        成功を記録し、次回可能時刻を更新する
        同じ成功メッセージの再処理では None を返す
        ------------------
        """
        if bumped_at.tzinfo is None:
            bumped_at = bumped_at.replace(tzinfo=timezone.utc)
        bumped_at = bumped_at.astimezone(timezone.utc)
        next_at = bumped_at + timedelta(minutes=service.cooldown_minutes)
        with self._lock:
            try:
                self._connection.execute(
                    """
                    INSERT INTO bump_events (
                        guild_id, service_key, bumped_at, source_message_id
                    ) VALUES (?, ?, ?, ?)
                    """,
                    (
                        guild_id,
                        service.key,
                        format_iso(bumped_at),
                        source_message_id,
                    ),
                )
            except sqlite3.IntegrityError:
                self._connection.rollback()
                return None
            self._connection.execute(
                """
                INSERT INTO bump_state (
                    guild_id, service_key, last_bumped_at, next_at,
                    reminder_count, last_reminder_at, snoozed_until,
                    updated_at
                ) VALUES (?, ?, ?, ?, 0, NULL, NULL, ?)
                ON CONFLICT (guild_id, service_key) DO UPDATE SET
                    last_bumped_at = excluded.last_bumped_at,
                    next_at = excluded.next_at,
                    reminder_count = 0,
                    last_reminder_at = NULL,
                    snoozed_until = NULL,
                    updated_at = excluded.updated_at
                """,
                (
                    guild_id,
                    service.key,
                    format_iso(bumped_at),
                    format_iso(next_at),
                    format_iso(datetime.now(timezone.utc)),
                ),
            )
            self._connection.commit()
        return self.get_bump_state(guild_id, service.key)

    # ------------------
    # bump 状態の取得
    # ------------------
    def get_bump_state(
        self, guild_id: int, service_key: str
    ) -> BumpState | None:
        """
        ------------------
        1サービス分の状態を返す
        ------------------
        """
        with self._lock:
            row = self._connection.execute(
                "SELECT * FROM bump_state "
                "WHERE guild_id = ? AND service_key = ?",
                (guild_id, service_key),
            ).fetchone()
        return self._state_from_row(row) if row else None

    # ------------------
    # bump 状態一覧
    # ------------------
    def list_bump_states(self, guild_id: int) -> dict[str, BumpState]:
        """
        ------------------
        サービスキーで引ける形で返す
        ------------------
        """
        with self._lock:
            rows = self._connection.execute(
                "SELECT * FROM bump_state WHERE guild_id = ?",
                (guild_id,),
            ).fetchall()
        return {
            str(row["service_key"]): self._state_from_row(row)
            for row in rows
        }

    # ------------------
    # 期限到来リマインダー
    # ------------------
    def due_reminders(
        self, now: datetime
    ) -> list[tuple[GuildSettings, BumpState]]:
        """
        ------------------
        通知条件を満たす状態を返す
        ------------------
        """
        if now.tzinfo is None:
            now = now.replace(tzinfo=timezone.utc)
        now = now.astimezone(timezone.utc)
        due: list[tuple[GuildSettings, BumpState]] = []
        for settings in self.list_settings():
            if settings.notification_channel_id is None:
                continue
            enabled_keys = {
                service.key
                for service in self.list_services(settings.guild_id)
            }
            for state in self.list_bump_states(settings.guild_id).values():
                if state.service_key not in enabled_keys:
                    continue
                if state.next_at is None or state.next_at > now:
                    continue
                if state.reminder_count >= settings.reminder_max_count:
                    continue
                if state.snoozed_until and state.snoozed_until > now:
                    continue
                if state.last_reminder_at and state.reminder_count > 0:
                    # ------------------
                    # 再通知は回数に応じて間隔を広げる
                    # 停滞時に通知が積み重ならないようにする
                    # ------------------
                    backoff = min(
                        settings.reminder_repeat_minutes
                        * (2 ** (state.reminder_count - 1)),
                        12 * 60,
                    )
                    repeat_at = state.last_reminder_at + timedelta(
                        minutes=backoff
                    )
                    if repeat_at > now:
                        continue
                due.append((settings, state))
        return due

    # ------------------
    # リマインダー送信済み
    # ------------------
    def mark_reminder_sent(
        self, guild_id: int, service_key: str, sent_at: datetime
    ) -> None:
        """
        ------------------
        回数と最終送信時刻を進める
        ------------------
        """
        with self._lock:
            self._connection.execute(
                """
                UPDATE bump_state
                SET reminder_count = reminder_count + 1,
                    last_reminder_at = ?,
                    snoozed_until = NULL,
                    updated_at = ?
                WHERE guild_id = ? AND service_key = ?
                """,
                (
                    format_iso(sent_at),
                    format_iso(datetime.now(timezone.utc)),
                    guild_id,
                    service_key,
                ),
            )
            self._connection.commit()

    # ------------------
    # リマインダーの先送り
    # ------------------
    def snooze_reminder(
        self, guild_id: int, service_key: str, until: datetime
    ) -> None:
        """
        ------------------
        指定時刻まで通知を止める
        ------------------
        """
        with self._lock:
            self._connection.execute(
                """
                UPDATE bump_state
                SET snoozed_until = ?, updated_at = ?
                WHERE guild_id = ? AND service_key = ?
                """,
                (
                    format_iso(until),
                    format_iso(datetime.now(timezone.utc)),
                    guild_id,
                    service_key,
                ),
            )
            self._connection.commit()

    # ------------------
    # 今回分の通知停止
    # ------------------
    def stop_reminders_for_cycle(
        self, guild_id: int, service_key: str, max_count: int
    ) -> None:
        """
        ------------------
        次に bump されるまで再通知しない
        ------------------
        """
        with self._lock:
            self._connection.execute(
                """
                UPDATE bump_state
                SET reminder_count = ?, snoozed_until = NULL,
                    updated_at = ?
                WHERE guild_id = ? AND service_key = ?
                """,
                (
                    max_count,
                    format_iso(datetime.now(timezone.utc)),
                    guild_id,
                    service_key,
                ),
            )
            self._connection.commit()

    # ------------------
    # 期間内の bump 回数
    # ------------------
    def bump_count_since(self, guild_id: int, since: datetime) -> int:
        """
        ------------------
        個人別ではなく全体の回数だけを返す
        ------------------
        """
        with self._lock:
            row = self._connection.execute(
                "SELECT COUNT(*) AS count FROM bump_events "
                "WHERE guild_id = ? AND bumped_at >= ?",
                (guild_id, format_iso(since)),
            ).fetchone()
        return int(row["count"])

    # ------------------
    # 最近使った話題
    # ------------------
    def recent_topic_ids(self, guild_id: int, limit: int = 20) -> list[str]:
        """
        ------------------
        直近の話題 ID を新しい順に返す
        ------------------
        """
        with self._lock:
            rows = self._connection.execute(
                "SELECT topic_id FROM topic_history WHERE guild_id = ? "
                "ORDER BY used_at DESC, rowid DESC LIMIT ?",
                (guild_id, limit),
            ).fetchall()
        return [str(row["topic_id"]) for row in rows]

    # ------------------
    # 話題使用の記録
    # ------------------
    def record_topic(
        self, guild_id: int, topic_id: str, used_at: datetime
    ) -> None:
        """
        ------------------
        同じ話題の連続を避けるため記録する
        ------------------
        """
        with self._lock:
            self._connection.execute(
                "INSERT INTO topic_history (guild_id, topic_id, used_at) "
                "VALUES (?, ?, ?)",
                (guild_id, topic_id, format_iso(used_at)),
            )
            self._connection.commit()

    # ------------------
    # 日次行の用意
    # ------------------
    def _ensure_activity_day(self, guild_id: int, activity_date: str) -> None:
        """
        ------------------
        集計先の日次行を作る
        ------------------
        """
        self._connection.execute(
            "INSERT OR IGNORE INTO activity_daily "
            "(guild_id, activity_date) VALUES (?, ?)",
            (guild_id, activity_date),
        )

    # ------------------
    # メッセージ活動の記録
    # ------------------
    def record_message_activity(
        self,
        guild_id: int,
        user_id: int,
        channel_id: int,
        at: datetime,
        timezone_name: str,
    ) -> None:
        """
        ------------------
        本文を保存せず、件数だけを集計する
        ------------------
        """
        local = at.astimezone(get_timezone(timezone_name))
        activity_date = local.date().isoformat()
        with self._lock:
            self._ensure_activity_day(guild_id, activity_date)
            self._connection.execute(
                "UPDATE activity_daily SET message_count = message_count + 1 "
                "WHERE guild_id = ? AND activity_date = ?",
                (guild_id, activity_date),
            )
            self._connection.execute(
                """
                INSERT INTO activity_user_daily (
                    guild_id, activity_date, user_id, message_count, last_at
                ) VALUES (?, ?, ?, 1, ?)
                ON CONFLICT (guild_id, activity_date, user_id) DO UPDATE SET
                    message_count = message_count + 1,
                    last_at = excluded.last_at
                """,
                (guild_id, activity_date, user_id, format_iso(at)),
            )
            self._connection.execute(
                """
                INSERT INTO activity_channel_daily (
                    guild_id, activity_date, channel_id, message_count
                ) VALUES (?, ?, ?, 1)
                ON CONFLICT (guild_id, activity_date, channel_id)
                DO UPDATE SET message_count = message_count + 1
                """,
                (guild_id, activity_date, channel_id),
            )
            self._connection.execute(
                """
                INSERT INTO activity_hourly (
                    guild_id, activity_date, hour, message_count
                ) VALUES (?, ?, ?, 1)
                ON CONFLICT (guild_id, activity_date, hour)
                DO UPDATE SET message_count = message_count + 1
                """,
                (guild_id, activity_date, local.hour),
            )
            self._connection.commit()

    # ------------------
    # 参加の記録
    # ------------------
    def record_join(
        self, guild_id: int, at: datetime, timezone_name: str
    ) -> None:
        """
        ------------------
        日ごとの参加数だけを増やす
        ------------------
        """
        activity_date = (
            at.astimezone(get_timezone(timezone_name)).date().isoformat()
        )
        with self._lock:
            self._ensure_activity_day(guild_id, activity_date)
            self._connection.execute(
                "UPDATE activity_daily SET join_count = join_count + 1 "
                "WHERE guild_id = ? AND activity_date = ?",
                (guild_id, activity_date),
            )
            self._connection.commit()

    # ------------------
    # VC 時間の記録
    # ------------------
    def add_voice_minutes(
        self,
        guild_id: int,
        minutes: int,
        at: datetime,
        timezone_name: str,
    ) -> None:
        """
        ------------------
        個人別ではなく全体の分数を足す
        ------------------
        """
        if minutes <= 0:
            return
        activity_date = (
            at.astimezone(get_timezone(timezone_name)).date().isoformat()
        )
        with self._lock:
            self._ensure_activity_day(guild_id, activity_date)
            self._connection.execute(
                "UPDATE activity_daily SET voice_minutes = voice_minutes + ? "
                "WHERE guild_id = ? AND activity_date = ?",
                (minutes, guild_id, activity_date),
            )
            self._connection.commit()

    # ------------------
    # 活動レポート集計
    # ------------------
    def activity_report(
        self, guild_id: int, start: date, end: date
    ) -> ActivityReport:
        """
        ------------------
        指定期間を集計する
        ------------------
        """
        start_text = start.isoformat()
        end_text = end.isoformat()
        with self._lock:
            daily_rows = self._connection.execute(
                """
                SELECT activity_date, message_count, join_count, voice_minutes
                FROM activity_daily
                WHERE guild_id = ? AND activity_date BETWEEN ? AND ?
                ORDER BY activity_date
                """,
                (guild_id, start_text, end_text),
            ).fetchall()
            active_row = self._connection.execute(
                """
                SELECT COUNT(DISTINCT user_id) AS count
                FROM activity_user_daily
                WHERE guild_id = ? AND activity_date BETWEEN ? AND ?
                """,
                (guild_id, start_text, end_text),
            ).fetchone()
            channel_row = self._connection.execute(
                """
                SELECT channel_id, SUM(message_count) AS count
                FROM activity_channel_daily
                WHERE guild_id = ? AND activity_date BETWEEN ? AND ?
                GROUP BY channel_id
                ORDER BY count DESC, channel_id
                LIMIT 1
                """,
                (guild_id, start_text, end_text),
            ).fetchone()
            hour_row = self._connection.execute(
                """
                SELECT hour, SUM(message_count) AS count
                FROM activity_hourly
                WHERE guild_id = ? AND activity_date BETWEEN ? AND ?
                GROUP BY hour
                ORDER BY count DESC, hour
                LIMIT 1
                """,
                (guild_id, start_text, end_text),
            ).fetchone()

        daily_by_date = {
            str(row["activity_date"]): int(row["message_count"])
            for row in daily_rows
        }
        daily_counts: list[tuple[str, int]] = []
        current = start
        while current <= end:
            key = current.isoformat()
            daily_counts.append((key, daily_by_date.get(key, 0)))
            current += timedelta(days=1)

        start_at = datetime.combine(
            start, datetime.min.time(), tzinfo=timezone.utc
        )
        end_at = datetime.combine(
            end + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc
        )
        with self._lock:
            bump_row = self._connection.execute(
                """
                SELECT COUNT(*) AS count FROM bump_events
                WHERE guild_id = ? AND bumped_at >= ? AND bumped_at < ?
                """,
                (guild_id, format_iso(start_at), format_iso(end_at)),
            ).fetchone()

        return ActivityReport(
            start_date=start_text,
            end_date=end_text,
            message_count=sum(
                int(row["message_count"]) for row in daily_rows
            ),
            active_user_count=int(active_row["count"]),
            join_count=sum(int(row["join_count"]) for row in daily_rows),
            voice_minutes=sum(
                int(row["voice_minutes"]) for row in daily_rows
            ),
            bump_count=int(bump_row["count"]),
            top_channel_id=(
                int(channel_row["channel_id"]) if channel_row else None
            ),
            top_channel_message_count=(
                int(channel_row["count"]) if channel_row else 0
            ),
            peak_hour=int(hour_row["hour"]) if hour_row else None,
            peak_hour_message_count=(
                int(hour_row["count"]) if hour_row else 0
            ),
            daily_message_counts=tuple(daily_counts),
        )

    # ------------------
    # 個人の活動記録削除
    # ------------------
    def delete_user_activity(self, guild_id: int, user_id: int) -> int:
        """
        ------------------
        本人の日別活動行を消す
        ------------------
        """
        with self._lock:
            cursor = self._connection.execute(
                "DELETE FROM activity_user_daily "
                "WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
            )
            self._connection.commit()
        return int(cursor.rowcount)

    # ------------------
    # 古い記録の整理
    # ------------------
    def purge_old_data(self, now: datetime) -> None:
        """
        ------------------
        個人に紐づく集計は90日、全体集計は400日で整理する
        ------------------
        """
        user_cutoff = (now.date() - timedelta(days=90)).isoformat()
        daily_cutoff = (now.date() - timedelta(days=400)).isoformat()
        event_cutoff = format_iso(now - timedelta(days=400))
        topic_cutoff = format_iso(now - timedelta(days=90))
        with self._lock:
            self._connection.execute(
                "DELETE FROM activity_user_daily WHERE activity_date < ?",
                (user_cutoff,),
            )
            self._connection.execute(
                "DELETE FROM activity_channel_daily WHERE activity_date < ?",
                (user_cutoff,),
            )
            self._connection.execute(
                "DELETE FROM activity_hourly WHERE activity_date < ?",
                (user_cutoff,),
            )
            self._connection.execute(
                "DELETE FROM activity_daily WHERE activity_date < ?",
                (daily_cutoff,),
            )
            self._connection.execute(
                "DELETE FROM bump_events WHERE bumped_at < ?",
                (event_cutoff,),
            )
            self._connection.execute(
                "DELETE FROM topic_history WHERE used_at < ?",
                (topic_cutoff,),
            )
            self._connection.commit()
