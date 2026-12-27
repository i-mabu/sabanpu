# 🗄️ Python版DBからSabaLang storeへの変換
"""Python版 sabanpu.db を SabaLang版 store（SQLite）へ変換する。

使い方:
    python sabalang/scripts/migrate_from_python.py \
        --from data/sabanpu.db --to sabalang/sabanpu.store.db
    python sabalang/scripts/migrate_from_python.py \
        --from data/sabanpu.db --to sabalang/sabanpu.store.db --dry-run

変換前に旧DBの退避コピーを作り（--no-backup で省略可）、
変換後に件数と設定値を読み戻して照合する。秘密情報は扱わない。
Python版とSabaLang版を同時に起動しないこと（通知が二重になる）。
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# 📌 既定の歓迎文（Python版 GuildSettings と同じ）
DEFAULT_WELCOME_MESSAGE = (
    "{user} さん、{server} へようこそ.ᐟ.ᐟ "
    "まずは自己紹介や雑談から、自分のペースでどうぞ。"
)

# 📌 SabaLang版 store の全項目（sabanpu.saba の store guild と一致）
STORE_FIELDS = (
    "notification_channel_id",
    "mention_role_id",
    "timezone_name",
    "quiet_start",
    "quiet_end",
    "thank_you_enabled",
    "reminder_repeat_minutes",
    "reminder_max_count",
    "custom_services",
    "disabled_services",
    "bump_state",
    "bump_daily",
    "seen_board_messages",
    "pending_reminder",
    "topic_channel_id",
    "topic_time",
    "topic_enabled",
    "last_topic_date",
    "topic_history",
    "topic_cooldowns",
    "welcome_channel_id",
    "welcome_message",
    "welcome_enabled",
    "activity_enabled",
    "weekly_report_enabled",
    "weekly_report_time",
    "last_weekly_report_key",
    "activity_daily",
    "activity_users",
    "activity_channels",
    "activity_hourly",
    "vc_sessions",
    "last_purge_date",
)

# 📌 保持期間（SabaLang版の整理とそろえる）
DETAIL_RETENTION_DAYS = 62
DAILY_RETENTION_DAYS = 400
SEEN_RETENTION_DAYS = 7
SEEN_MAX_ENTRIES = 500
# 💡 storeの辞書上限（SabaLang側の検証と同じ）
MAX_DICT_TEXT_LENGTH = 65536
MAX_STRING_LENGTH = 4000


# ⚠️ 変換エラー
class MigrationError(Exception):
    """変換を続けられない問題。"""


# 🕐 ISO時刻をepoch秒へ
def parse_epoch(value: object) -> int:
    """DBのISO文字列をepoch秒にする。読めなければ0。"""
    if not value:
        return 0
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return 0
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return int(parsed.timestamp())


# 🕐 タイムゾーン取得（不正なら東京）
def get_timezone(name: str, warnings: list[str]) -> ZoneInfo:
    """IANA名を読む。不正な名前では東京へ倒して警告する。"""
    try:
        return ZoneInfo(name or "Asia/Tokyo")
    except (ZoneInfoNotFoundError, ValueError):
        warnings.append(
            f"タイムゾーン {name!r} を読めないため Asia/Tokyo にしました")
        return ZoneInfo("Asia/Tokyo")


# 🕐 HH:MM検証
def is_valid_clock(value: object) -> bool:
    """HH:MM形式かどうか。"""
    if not isinstance(value, str):
        return False
    parts = value.strip().split(":")
    if len(parts) != 2 or len(parts[0]) != 2 or len(parts[1]) != 2:
        return False
    if not parts[0].isdigit() or not parts[1].isdigit():
        return False
    return 0 <= int(parts[0]) <= 23 and 0 <= int(parts[1]) <= 59


# 📅 週次レポートキーの変換
def convert_weekly_key(value: object, warnings: list[str]) -> str:
    """Python版のISO週表記（2026-W52）を月曜の日付へそろえる。"""
    if not value:
        return ""
    text = str(value).strip()
    try:
        parsed = date.fromisoformat(text)
        return parsed.isoformat()
    except ValueError:
        pass
    try:
        year_text, week_text = text.split("-W", 1)
        monday = date.fromisocalendar(int(year_text), int(week_text), 1)
        return monday.isoformat()
    except (ValueError, IndexError):
        warnings.append(
            f"週次レポートキー {text!r} を読めないため空にしました")
        return ""


# 🗄️ 表の存在確認
def table_exists(conn: sqlite3.Connection, name: str) -> bool:
    """表があるかどうか。"""
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (name,)).fetchone()
    return row is not None


# 🗄️ 行の取得（表が無ければ空）
def fetch_rows(
        conn: sqlite3.Connection, table: str) -> list[sqlite3.Row]:
    """表の全行を返す。無い表は空として扱う。"""
    if not table_exists(conn, table):
        return []
    return conn.execute(f"SELECT * FROM {table}").fetchall()


# 📌 既定値の束
def default_fields() -> dict[str, object]:
    """store項目の既定値（sabanpu.saba の default と同じ）。"""
    return {
        "notification_channel_id": "",
        "mention_role_id": "",
        "timezone_name": "Asia/Tokyo",
        "quiet_start": "",
        "quiet_end": "",
        "thank_you_enabled": False,
        "reminder_repeat_minutes": 60,
        "reminder_max_count": 3,
        "custom_services": {},
        "disabled_services": {},
        "bump_state": {},
        "bump_daily": {},
        "seen_board_messages": {},
        "pending_reminder": {},
        "topic_channel_id": "",
        "topic_time": "20:00",
        "topic_enabled": False,
        "last_topic_date": "",
        "topic_history": {},
        "topic_cooldowns": {},
        "welcome_channel_id": "",
        "welcome_message": DEFAULT_WELCOME_MESSAGE,
        "welcome_enabled": False,
        "activity_enabled": False,
        "weekly_report_enabled": False,
        "weekly_report_time": "09:00",
        "last_weekly_report_key": "",
        "activity_daily": {},
        "activity_users": {},
        "activity_channels": {},
        "activity_hourly": {},
        "vc_sessions": {},
        "last_purge_date": "",
    }


# 🔄 変換本体（読み取りと組み立て）
def build_store_values(
        source: Path,
        now: datetime | None = None) -> tuple[
            dict[str, dict[str, object]], dict[str, object]]:
    """旧DBを読み、ギルドID→store項目の辞書と報告書を作る。"""
    current = now or datetime.now(timezone.utc)
    warnings: list[str] = []
    uri = f"file:{source}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    try:
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise MigrationError(
                f"旧DBの整合性検査に失敗しました: {integrity}")
        if not table_exists(conn, "guild_settings"):
            raise MigrationError(
                "旧DBに guild_settings 表がありません。"
                "Python版の sabanpu.db を指定してください。")
        settings_rows = fetch_rows(conn, "guild_settings")
        custom_rows = fetch_rows(conn, "custom_services")
        disabled_rows = fetch_rows(conn, "disabled_services")
        state_rows = fetch_rows(conn, "bump_state")
        event_rows = fetch_rows(conn, "bump_events")
        topic_rows = fetch_rows(conn, "topic_history")
        daily_rows = fetch_rows(conn, "activity_daily")
        user_rows = fetch_rows(conn, "activity_user_daily")
        channel_rows = fetch_rows(conn, "activity_channel_daily")
        hourly_rows = fetch_rows(conn, "activity_hourly")
    finally:
        conn.close()

    guild_ids: set[str] = set()
    for rows in (settings_rows, custom_rows, disabled_rows, state_rows,
                 event_rows, topic_rows, daily_rows, user_rows,
                 channel_rows, hourly_rows):
        for row in rows:
            guild_ids.add(str(row["guild_id"]))

    values: dict[str, dict[str, object]] = {
        guild_id: default_fields() for guild_id in sorted(guild_ids)
    }
    timezones: dict[str, ZoneInfo] = {}

    # ⚙️ ギルド設定
    for row in settings_rows:
        guild_id = str(row["guild_id"])
        fields = values[guild_id]
        zone_name = str(row["timezone"] or "Asia/Tokyo")
        zone = get_timezone(zone_name, warnings)
        timezones[guild_id] = zone
        quiet_start = row["quiet_start"] or ""
        quiet_end = row["quiet_end"] or ""
        if quiet_start and not is_valid_clock(quiet_start):
            warnings.append(
                f"guild {guild_id}: quiet_start {quiet_start!r} "
                "が不正なため解除しました")
            quiet_start = ""
            quiet_end = ""
        if quiet_end and not is_valid_clock(quiet_end):
            warnings.append(
                f"guild {guild_id}: quiet_end {quiet_end!r} "
                "が不正なため解除しました")
            quiet_start = ""
            quiet_end = ""
        repeat = int(row["reminder_repeat_minutes"])
        if not 15 <= repeat <= 1440:
            warnings.append(
                f"guild {guild_id}: reminder_repeat_minutes {repeat} "
                "を範囲内へ丸めました")
            repeat = min(1440, max(15, repeat))
        max_count = int(row["reminder_max_count"])
        if not 1 <= max_count <= 10:
            warnings.append(
                f"guild {guild_id}: reminder_max_count {max_count} "
                "を範囲内へ丸めました")
            max_count = min(10, max(1, max_count))
        fields.update({
            "notification_channel_id": _id_text(
                row["notification_channel_id"]),
            "mention_role_id": _id_text(row["mention_role_id"]),
            "timezone_name": str(zone),
            "quiet_start": quiet_start,
            "quiet_end": quiet_end,
            "thank_you_enabled": bool(row["thank_you_enabled"]),
            "reminder_repeat_minutes": repeat,
            "reminder_max_count": max_count,
            "topic_channel_id": _id_text(row["topic_channel_id"]),
            "topic_time": row["topic_time"] or "20:00",
            "topic_enabled": bool(row["topic_enabled"]),
            "welcome_channel_id": _id_text(row["welcome_channel_id"]),
            "welcome_message": (
                row["welcome_message"] or DEFAULT_WELCOME_MESSAGE),
            "welcome_enabled": bool(row["welcome_enabled"]),
            "activity_enabled": bool(row["activity_enabled"]),
            "weekly_report_enabled": bool(
                row["weekly_report_enabled"]),
            "weekly_report_time": row["weekly_report_time"] or "09:00",
            "last_topic_date": row["last_topic_date"] or "",
            "last_weekly_report_key": convert_weekly_key(
                row["last_weekly_report_key"], warnings),
        })
    for guild_id in guild_ids:
        timezones.setdefault(guild_id, ZoneInfo("Asia/Tokyo"))

    # 🧩 カスタムサービスと無効化一覧
    for row in custom_rows:
        fields = values[str(row["guild_id"])]
        custom = fields["custom_services"]
        assert isinstance(custom, dict)
        custom[str(row["service_key"])] = {
            "label": str(row["label"]),
            "bot_id": str(row["bot_id"]),
            "command_label": str(row["command_label"]),
            "cooldown_minutes": int(row["cooldown_minutes"]),
            "success_keyword": str(row["success_keyword"]),
            "command_id": _id_text(
                row["command_id"]
                if "command_id" in row.keys() else None),
        }
    for guild_id, fields in values.items():
        custom = fields["custom_services"]
        assert isinstance(custom, dict)
        if len(custom) > 10:
            warnings.append(
                f"guild {guild_id}: カスタムサービスが{len(custom)}件"
                "あります（コマンドでの追加上限は10件）")
    for row in disabled_rows:
        fields = values[str(row["guild_id"])]
        disabled = fields["disabled_services"]
        assert isinstance(disabled, dict)
        disabled[str(row["service_key"])] = True

    # 🔄 bump状態
    for row in state_rows:
        fields = values[str(row["guild_id"])]
        states = fields["bump_state"]
        assert isinstance(states, dict)
        states[str(row["service_key"])] = {
            "last_at": parse_epoch(row["last_bumped_at"]),
            "next_at": parse_epoch(row["next_at"]),
            "reminder_count": int(row["reminder_count"]),
            "last_reminder_at": parse_epoch(row["last_reminder_at"]),
            "snoozed_until": parse_epoch(row["snoozed_until"]),
        }

    # 📈 bump回数（日別）と処理済みメッセージ
    seen_cutoff = int(
        (current - timedelta(days=SEEN_RETENTION_DAYS)).timestamp())
    for row in event_rows:
        guild_id = str(row["guild_id"])
        fields = values[guild_id]
        epoch = parse_epoch(row["bumped_at"])
        if epoch <= 0:
            warnings.append(
                f"guild {guild_id}: bump_events の時刻を読めない行を"
                "飛ばしました")
            continue
        zone = timezones[guild_id]
        local_day = datetime.fromtimestamp(epoch, zone).date()
        today = current.astimezone(zone).date()
        if local_day >= today - timedelta(days=DAILY_RETENTION_DAYS):
            daily = fields["bump_daily"]
            assert isinstance(daily, dict)
            key = local_day.isoformat()
            daily[key] = int(daily.get(key, 0)) + 1
        source_message_id = row["source_message_id"]
        if source_message_id and epoch >= seen_cutoff:
            seen = fields["seen_board_messages"]
            assert isinstance(seen, dict)
            seen[str(source_message_id)] = epoch
    for fields in values.values():
        seen = fields["seen_board_messages"]
        assert isinstance(seen, dict)
        if len(seen) > SEEN_MAX_ENTRIES:
            newest = sorted(
                seen.items(), key=lambda item: item[1],
                reverse=True)[:SEEN_MAX_ENTRIES]
            fields["seen_board_messages"] = dict(newest)

    # 💬 話題履歴（新しい順に最大20件）
    topics_by_guild: dict[str, list[tuple[int, str]]] = {}
    for row in topic_rows:
        topics_by_guild.setdefault(
            str(row["guild_id"]), []).append(
                (parse_epoch(row["used_at"]), str(row["topic_id"])))
    for guild_id, entries in topics_by_guild.items():
        entries.sort(key=lambda item: item[0], reverse=True)
        values[guild_id]["topic_history"] = {
            "ids": [topic_id for _epoch, topic_id in entries[:20]]
        }

    # 📈 活動集計（保持期間で間引く）
    for row in daily_rows:
        guild_id = str(row["guild_id"])
        zone = timezones[guild_id]
        today = current.astimezone(zone).date()
        if not _within(row["activity_date"], today,
                       DAILY_RETENTION_DAYS):
            continue
        daily = values[guild_id]["activity_daily"]
        assert isinstance(daily, dict)
        daily[str(row["activity_date"])] = {
            "messages": int(row["message_count"]),
            "joins": int(row["join_count"]),
            "voice_minutes": int(row["voice_minutes"]),
        }
    _fill_detail(values, user_rows, "activity_users", "user_id",
                 timezones, current)
    _fill_detail(values, channel_rows, "activity_channels",
                 "channel_id", timezones, current)
    _fill_detail(values, hourly_rows, "activity_hourly", "hour",
                 timezones, current)

    # 🧪 store上限の確認
    for guild_id, fields in values.items():
        for field_name, value in fields.items():
            if isinstance(value, str) and len(value) > MAX_STRING_LENGTH:
                raise MigrationError(
                    f"guild {guild_id} の {field_name} が"
                    f"{MAX_STRING_LENGTH}文字を超えています")
            if isinstance(value, dict):
                text = json.dumps(value, ensure_ascii=False)
                if len(text) > MAX_DICT_TEXT_LENGTH:
                    raise MigrationError(
                        f"guild {guild_id} の {field_name} が"
                        "storeの辞書上限を超えています。"
                        "保持期間を短くするか、集計を整理してください")

    report: dict[str, object] = {
        "guilds": len(values),
        "settings": len(settings_rows),
        "custom_services": len(custom_rows),
        "disabled_services": len(disabled_rows),
        "bump_state": len(state_rows),
        "bump_events": len(event_rows),
        "bump_daily_total": sum(
            sum(fields["bump_daily"].values())  # type: ignore[union-attr]
            for fields in values.values()),
        "topic_history": len(topic_rows),
        "activity_daily": len(daily_rows),
        "activity_user_daily": len(user_rows),
        "activity_channel_daily": len(channel_rows),
        "activity_hourly": len(hourly_rows),
        "warnings": warnings,
    }
    return values, report


# 📌 IDの文字列化
def _id_text(value: object) -> str:
    """NULLは空文字、IDは文字列にする。"""
    return "" if value is None else str(value)


# 📅 保持期間内かどうか
def _within(value: object, today: date, days: int) -> bool:
    """日付文字列が保持期間内かどうか。"""
    try:
        parsed = date.fromisoformat(str(value))
    except ValueError:
        return False
    return parsed >= today - timedelta(days=days)


# 📈 活動集計の明細を詰める
def _fill_detail(
        values: dict[str, dict[str, object]],
        rows: list[sqlite3.Row],
        field_name: str,
        key_column: str,
        timezones: dict[str, ZoneInfo],
        current: datetime) -> None:
    """日付→キー→件数の形へ変換する。"""
    for row in rows:
        guild_id = str(row["guild_id"])
        zone = timezones[guild_id]
        today = current.astimezone(zone).date()
        if not _within(row["activity_date"], today,
                       DETAIL_RETENTION_DAYS):
            continue
        detail = values[guild_id][field_name]
        assert isinstance(detail, dict)
        day = detail.setdefault(str(row["activity_date"]), {})
        day[str(row[key_column])] = int(row["message_count"])


# 🗄️ 旧DBの退避コピー
def backup_source(source: Path, now: datetime | None = None) -> Path:
    """SQLiteのbackupで一貫した退避コピーを作る。"""
    current = now or datetime.now(timezone.utc)
    stamp = current.strftime("%Y%m%d%H%M%S")
    backup = source.with_name(f"{source.name}.pre-sabalang-{stamp}.bak")
    counter = 1
    while backup.exists():
        backup = source.with_name(
            f"{source.name}.pre-sabalang-{stamp}-{counter}.bak")
        counter += 1
    source_conn = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    try:
        backup_conn = sqlite3.connect(backup)
        try:
            source_conn.backup(backup_conn)
        finally:
            backup_conn.close()
    finally:
        source_conn.close()
    return backup


# 🗄️ storeへの書き込みと照合
def write_store(
        target: Path,
        values: dict[str, dict[str, object]],
        overwrite: bool) -> None:
    """sabalang_store へ書き、読み戻して照合する。"""
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(target)
    try:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS sabalang_store ("
            "scope TEXT NOT NULL, scope_id TEXT NOT NULL, "
            "field TEXT NOT NULL, value TEXT NOT NULL, "
            "updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, "
            "PRIMARY KEY (scope, scope_id, field))")
        if not overwrite:
            existing = conn.execute(
                "SELECT COUNT(*) FROM sabalang_store "
                "WHERE scope='guild'").fetchone()[0]
            if existing:
                raise MigrationError(
                    f"変換先に既存のstore値が{existing}件あります。"
                    "上書きする場合は --overwrite を付けてください")
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with conn:
            for guild_id, fields in values.items():
                for field_name in STORE_FIELDS:
                    conn.execute(
                        "INSERT OR REPLACE INTO sabalang_store "
                        "(scope, scope_id, field, value, updated_at) "
                        "VALUES ('guild', ?, ?, ?, ?)",
                        (guild_id, field_name,
                         json.dumps(fields[field_name],
                                    ensure_ascii=False),
                         stamp))
        # 🧪 読み戻して全項目を照合する
        for guild_id, fields in values.items():
            rows = conn.execute(
                "SELECT field, value FROM sabalang_store "
                "WHERE scope='guild' AND scope_id=?",
                (guild_id,)).fetchall()
            stored = {name: json.loads(value) for name, value in rows}
            for field_name in STORE_FIELDS:
                if stored.get(field_name) != fields[field_name]:
                    raise MigrationError(
                        f"照合に失敗しました: guild {guild_id} "
                        f"{field_name}")
    finally:
        conn.close()


# 🔄 変換の入口
def convert(
        source: Path,
        target: Path,
        dry_run: bool = False,
        overwrite: bool = False,
        backup: bool = True,
        now: datetime | None = None) -> dict[str, object]:
    """変換を実行し、報告書を返す。"""
    if not source.is_file():
        raise MigrationError(f"旧DBが見つかりません: {source}")
    values, report = build_store_values(source, now=now)
    report["dry_run"] = dry_run
    if dry_run:
        return report
    if backup:
        report["backup"] = str(backup_source(source, now=now))
    write_store(target, values, overwrite)
    report["target"] = str(target)
    report["written_fields"] = len(values) * len(STORE_FIELDS)
    return report


# 📌 CLI
def main(argv: list[str] | None = None) -> int:
    """引数を読み、変換して報告書を表示する。"""
    parser = argparse.ArgumentParser(
        description="Python版 sabanpu.db を SabaLang store へ変換します")
    parser.add_argument(
        "--from", dest="source", required=True,
        help="Python版DB（data/sabanpu.db）")
    parser.add_argument(
        "--to", dest="target", required=True,
        help="SabaLang store（sabalang/sabanpu.store.db）")
    parser.add_argument(
        "--dry-run", action="store_true",
        help="検査と件数だけ表示し、書き込まない")
    parser.add_argument(
        "--overwrite", action="store_true",
        help="変換先の既存store値を上書きする")
    parser.add_argument(
        "--no-backup", action="store_true",
        help="旧DBの退避コピーを作らない")
    args = parser.parse_args(argv)
    try:
        report = convert(
            Path(args.source), Path(args.target),
            dry_run=args.dry_run, overwrite=args.overwrite,
            backup=not args.no_backup)
    except MigrationError as error:
        print(f"エラー: {error}", file=sys.stderr)
        return 1
    for key in ("guilds", "settings", "custom_services",
                "disabled_services", "bump_state", "bump_events",
                "bump_daily_total", "topic_history", "activity_daily",
                "activity_user_daily", "activity_channel_daily",
                "activity_hourly"):
        print(f"{key}: {report[key]}")
    for warning in report["warnings"]:  # type: ignore[union-attr]
        print(f"警告: {warning}")
    if report.get("backup"):
        print(f"旧DB退避: {report['backup']}")
    if report["dry_run"]:
        print("dry-runのため書き込んでいません")
    else:
        print(f"変換先: {report['target']}"
              f"（{report['written_fields']}項目を照合済み）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
