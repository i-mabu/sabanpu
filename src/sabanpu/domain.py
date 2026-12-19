"""
------------------
ドメイン定義と時刻まわりの純粋関数
------------------
Discord に依存しない型と判定だけを置きます。
"""

# ------------------
# 取り込み
# ------------------
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


# ------------------
# 掲示板サービスの定義
# ------------------
@dataclass(frozen=True)
class ServiceDefinition:
    """
    ------------------
    bump / up 先の掲示板1件
    ------------------
    """

    key: str
    label: str
    bot_id: int
    command_label: str
    cooldown_minutes: int
    success_phrases: tuple[str, ...]
    failure_phrases: tuple[str, ...] = ()
    command_names: tuple[str, ...] = ()
    builtin: bool = True
    command_id: int | None = None

    @property
    def command_mention(self) -> str:
        """
        ------------------
        クリックで入力欄に入るコマンドリンク
        ID が無ければ通常の表示にする
        ------------------
        """
        if self.command_id and self.command_names:
            return f"</{self.command_names[0]}:{self.command_id}>"
        return f"`{self.command_label}`"


# ------------------
# 共通の失敗表現
# ------------------
COMMON_FAILURE_PHRASES = (
    "クールダウン",
    "クールタイム",
    "あと少し待",
    "もう少し待",
    "待ってください",
    "まだできません",
    "実行できません",
    "please wait",
    "already bumped",
    "cooldown",
)

# ------------------
# 組み込みサービス
# ------------------
BUILTIN_SERVICES: dict[str, ServiceDefinition] = {
    "disboard": ServiceDefinition(
        key="disboard",
        label="DISBOARD",
        bot_id=302050872383242240,
        command_label="/bump",
        cooldown_minutes=120,
        success_phrases=(
            "表示順位を上げました",
            "表示順位が上がりました",
            "表示順位をアップしました",
            "表示順をアップした",
            "bumpしました",
            "bump done",
            "successfully bumped",
            "check it on disboard",
        ),
        failure_phrases=COMMON_FAILURE_PHRASES,
        command_names=("bump",),
        command_id=947088344167366698,
    ),
    "dissoku": ServiceDefinition(
        key="dissoku",
        label="ディス速",
        bot_id=761562078095867916,
        command_label="/up",
        cooldown_minutes=120,
        success_phrases=(
            "表示順位を上げました",
            "表示順位が上がりました",
            "掲載順位を上げました",
            "掲載順位を更新しました",
            "順位を上げました",
            "upしました",
            "アップしました",
            "アップしたよ",
            "サーバーをup",
        ),
        failure_phrases=COMMON_FAILURE_PHRASES,
        command_names=("up", "dissoku up"),
        command_id=1363739182672904354,
    ),
    "dcafe": ServiceDefinition(
        key="dcafe",
        label="DCafe",
        bot_id=850493201064132659,
        command_label="/up",
        cooldown_minutes=120,
        success_phrases=(
            "サーバーの表示順位を上げました",
            "表示順位を上げました",
        ),
        failure_phrases=COMMON_FAILURE_PHRASES,
        command_names=("up",),
        command_id=980136954169536525,
    ),
    "dicoall": ServiceDefinition(
        key="dicoall",
        label="Dicoall",
        bot_id=903541413298450462,
        command_label="/up",
        cooldown_minutes=60,
        success_phrases=(
            "サーバーがリストの最上段に更新されました",
            "最上段に更新されました",
        ),
        failure_phrases=COMMON_FAILURE_PHRASES,
        command_names=("up",),
        command_id=935190259111706754,
    ),
}

# ------------------
# サービスキーの形式
# ------------------
SERVICE_KEY = re.compile(r"^[a-z0-9][a-z0-9_-]{1,31}$")


# ------------------
# ギルド設定
# ------------------
@dataclass
class GuildSettings:
    """
    ------------------
    サーバーごとの設定
    ------------------
    """

    guild_id: int
    notification_channel_id: int | None = None
    mention_role_id: int | None = None
    timezone: str = "Asia/Tokyo"
    quiet_start: str | None = None
    quiet_end: str | None = None
    thank_you_enabled: bool = False
    reminder_repeat_minutes: int = 60
    reminder_max_count: int = 3
    topic_channel_id: int | None = None
    topic_time: str = "20:00"
    topic_enabled: bool = False
    welcome_channel_id: int | None = None
    welcome_message: str = (
        "{user} さん、{server} へようこそ.ᐟ.ᐟ "
        "まずは自己紹介や雑談から、自分のペースでどうぞ。"
    )
    welcome_enabled: bool = False
    activity_enabled: bool = False
    weekly_report_enabled: bool = False
    weekly_report_time: str = "09:00"
    last_topic_date: str | None = None
    last_weekly_report_key: str | None = None


# ------------------
# bump 状態
# ------------------
@dataclass
class BumpState:
    """
    ------------------
    サービスごとの次回可能時刻
    ------------------
    """

    guild_id: int
    service_key: str
    last_bumped_at: datetime | None = None
    next_at: datetime | None = None
    reminder_count: int = 0
    last_reminder_at: datetime | None = None
    snoozed_until: datetime | None = None


# ------------------
# 活動レポート
# ------------------
@dataclass
class ActivityReport:
    """
    ------------------
    期間集計の結果
    ------------------
    """

    start_date: str
    end_date: str
    message_count: int = 0
    active_user_count: int = 0
    join_count: int = 0
    voice_minutes: int = 0
    bump_count: int = 0
    top_channel_id: int | None = None
    top_channel_message_count: int = 0
    peak_hour: int | None = None
    peak_hour_message_count: int = 0
    daily_message_counts: tuple[tuple[str, int], ...] = ()


# ------------------
# タイムゾーン取得
# ------------------
def get_timezone(name: str) -> ZoneInfo:
    """
    ------------------
    不正な名前では東京へ倒す
    ------------------
    """
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("Asia/Tokyo")


# ------------------
# タイムゾーン検証
# ------------------
def is_valid_timezone(name: str) -> bool:
    """
    ------------------
    IANA タイムゾーン名として読めるか
    ------------------
    """
    try:
        ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return False
    return True


# ------------------
# 時刻文字列の解析
# ------------------
def parse_clock(value: str) -> time:
    """
    ------------------
    HH:MM を時刻へ変換する
    ------------------
    """
    match = re.fullmatch(r"([01]\d|2[0-3]):([0-5]\d)", value.strip())
    if not match:
        raise ValueError("時刻は HH:MM 形式で指定してください。")
    return time(int(match.group(1)), int(match.group(2)))


# ------------------
# 静かな時間帯の判定
# ------------------
def is_quiet_time(local_now: datetime, start: str | None, end: str | None) -> bool:
    """
    ------------------
    日付をまたぐ指定にも対応する
    ------------------
    """
    if not start or not end or start == end:
        return False
    start_time = parse_clock(start)
    end_time = parse_clock(end)
    current = local_now.timetz().replace(tzinfo=None)
    if start_time < end_time:
        return start_time <= current < end_time
    return current >= start_time or current < end_time


# ------------------
# 残り時間の表示
# ------------------
def format_duration(delta: timedelta) -> str:
    """
    ------------------
    日本語の短い残り時間にする
    ------------------
    """
    seconds = max(0, int(delta.total_seconds()))
    if seconds < 60:
        return "まもなく"
    minutes = (seconds + 59) // 60
    if minutes < 60:
        return f"あと{minutes}分"
    hours, rest = divmod(minutes, 60)
    if rest == 0:
        return f"あと{hours}時間"
    return f"あと{hours}時間{rest}分"


# ------------------
# Discord 時刻表示
# ------------------
def discord_timestamp(value: datetime, style: str = "R") -> str:
    """
    ------------------
    Discord の相対・絶対時刻記法にする
    ------------------
    """
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return f"<t:{int(value.timestamp())}:{style}>"


# ------------------
# ISO 時刻の解析
# ------------------
def parse_iso(value: str | None) -> datetime | None:
    """
    ------------------
    DB の ISO 文字列を UTC 日時へ戻す
    ------------------
    """
    if not value:
        return None
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


# ------------------
# ISO 時刻の整形
# ------------------
def format_iso(value: datetime) -> str:
    """
    ------------------
    UTC の ISO 文字列にする
    ------------------
    """
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")
