"""
🤖 Discord 埋め込みの組み立て
表示文言をここへ寄せ、コマンド側を薄く保ちます。
"""

# 📌 取り込み
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import discord

from . import BOT_NAME, BOT_READING
from .domain import (
    ActivityReport,
    BumpState,
    GuildSettings,
    ServiceDefinition,
    discord_timestamp,
    format_duration,
)
from .topics import Topic


# 📌 色
COLOR_MAIN = discord.Color.from_rgb(64, 156, 255)
COLOR_READY = discord.Color.from_rgb(87, 242, 135)
COLOR_WAIT = discord.Color.from_rgb(254, 231, 92)
COLOR_ERROR = discord.Color.from_rgb(237, 66, 69)
COLOR_TOPIC = discord.Color.from_rgb(235, 69, 158)


# 📌 基本埋め込み
def build_embed(
    title: str,
    description: str,
    color: discord.Color = COLOR_MAIN,
) -> discord.Embed:
    """
    📌 フッター付きの埋め込みを作る
    """
    embed = discord.Embed(
        title=title, description=description, color=color
    )
    embed.set_footer(text=f"🐟 {BOT_NAME}（{BOT_READING}）")
    return embed


# 💬 チャンネル表示（平文名＋URLリンク）
def channel_label(guild_id: int, channel_id: int, name: str | None) -> str:
    """
    📌 メンションは見られない人に名前が伝わらないため平文名で出す
    """
    label = f"#{name}" if name else "チャンネル"
    return f"[{label}](https://discord.com/channels/{guild_id}/{channel_id})"


# 📌 ヘルプ
def help_embed() -> discord.Embed:
    """
    🤖 主要コマンドと安全方針を示す
    """
    embed = build_embed(
        f"🐟 {BOT_NAME}",
        "サーバーの活発化を、無理のないペースで支援します.ᐟ.ᐟ\n"
        "自動 bump や、bump への報酬付与は行いません。",
    )
    embed.add_field(
        name="みんな向け",
        value=(
            "`/sabanpu status` 次に bump / up できる時刻\n"
            "`/sabanpu topic` 会話のきっかけを1つ出す\n"
            "`/sabanpu privacy` 保存する情報の説明\n"
            "`/sabanpu forget-me` 自分の活動集計を消す"
        ),
        inline=False,
    )
    embed.add_field(
        name="管理者向け",
        value=(
            "`/sabanpu setup` 通知先とメンションロールを設定\n"
            "`/sabanpu quiet` 夜間など通知しない時間帯\n"
            "`/sabanpu topic-setup` 毎日の話題投下\n"
            "`/sabanpu welcome-setup` 歓迎メッセージ\n"
            "`/sabanpu activity` 活動集計と週次レポート\n"
            "`/sabanpu report` 活動レポートを見る"
        ),
        inline=False,
    )
    return embed


# 🎨 状態表示
def status_embed(
    settings: GuildSettings,
    services: list[ServiceDefinition],
    states: dict[str, BumpState],
    bump_count_7d: int,
    now: datetime | None = None,
) -> discord.Embed:
    """
    📌 掲示板ごとの次回可能時刻を示す
    """
    current = now or datetime.now(timezone.utc)
    lines: list[str] = []
    for service in services:
        state = states.get(service.key)
        if state is None or state.next_at is None:
            lines.append(
                f"**{service.label}**　未記録\n"
                f"　{service.command_mention} を実行すると記録します。"
            )
        elif state.next_at <= current:
            lines.append(
                f"**{service.label}**　今できます.ᐟ.ᐟ\n"
                f"　{service.command_mention}"
            )
        else:
            lines.append(
                f"**{service.label}**　{format_duration(state.next_at - current)}\n"
                f"　次回 {discord_timestamp(state.next_at, 'F')}"
                f"（{discord_timestamp(state.next_at, 'R')}）"
            )
    if not lines:
        lines.append("有効な掲示板サービスがありません。")
    embed = build_embed(
        "🐟 ばんぷ状況",
        "\n\n".join(lines),
        COLOR_READY
        if any(
            state.next_at and state.next_at <= current
            for state in states.values()
        )
        else COLOR_MAIN,
    )
    embed.add_field(
        name="直近7日",
        value=f"全体で {bump_count_7d} 回記録されています。",
        inline=False,
    )
    if settings.notification_channel_id is None:
        embed.add_field(
            name="通知先",
            value="未設定です。管理者が `/sabanpu setup` で設定してください。",
            inline=False,
        )
    return embed


# 📌 リマインダー
def reminder_embed(
    services: ServiceDefinition | list[ServiceDefinition],
    states: dict[str, BumpState] | None = None,
    repeat_minutes: int | None = None,
    max_count: int | None = None,
) -> discord.Embed:
    """
    📌 次回可能時刻が来たことを知らせる
    複数サービスは1通にまとめる
    いつから可能かと、次回のお知らせ（または最後であること）も添える
    """
    items = [services] if isinstance(services, ServiceDefinition) else services
    state_map = states or {}

    # 🕐 可能になった時刻を相対表示で添える（急かさないための目安）
    def since_text(service: ServiceDefinition) -> str:
        state = state_map.get(service.key)
        if state is None or state.next_at is None:
            return ""
        return f"（{discord_timestamp(state.next_at, 'R')}から可能）"

    # 🔔 次回のお知らせまでの目安、または最後のお知らせであること
    def notice_text() -> str:
        counts = [
            state_map[service.key].reminder_count
            for service in items
            if service.key in state_map
        ]
        if not counts or repeat_minutes is None or max_count is None:
            return ""
        if all(count + 1 >= max_count for count in counts):
            return "\n今回が最後のお知らせです。"
        intervals = [
            repeat_minutes * (2**count)
            for count in counts
            if count + 1 < max_count
        ]
        if not intervals:
            return ""
        wait = format_duration(timedelta(minutes=min(intervals)))
        return f"\n次回のお知らせは{wait}です（最大{max_count}回まで）。"

    if len(items) == 1:
        service = items[0]
        return build_embed(
            f"🐟 {service.label} ができます.ᐟ.ᐟ",
            f"できるときで大丈夫です。{service.command_mention} をどうぞ。"
            f"{since_text(service)}\n"
            "無理に急がなくて大丈夫です。" + notice_text(),
            COLOR_READY,
        )
    lines = [
        f"・**{service.label}**　{service.command_mention}{since_text(service)}"
        for service in items
    ]
    return build_embed(
        f"🐟 {len(items)}件の掲示板ができます.ᐟ.ᐟ",
        "\n".join(lines)
        + "\nできるときで大丈夫です。無理に急がなくて大丈夫です。"
        + notice_text(),
        COLOR_READY,
    )


# 📌 お礼
def thank_you_embed(
    service: ServiceDefinition, state: BumpState
) -> discord.Embed:
    """
    📌 報酬ではなく、次回時刻だけを添えて感謝する
    """
    next_text = (
        discord_timestamp(state.next_at, "R")
        if state.next_at
        else "次回"
    )
    return build_embed(
        "ありがとう.ᐟ.ᐟ",
        f"{service.label} を記録しました。次は {next_text} です。",
        COLOR_READY,
    )


# 📌 話題
def topic_embed(topic: Topic) -> discord.Embed:
    """
    🎨 会話のきっかけを表示する
    """
    embed = build_embed(
        "💬 今日の話題",
        f"**{topic.text}**\n\n"
        "答えは短くても、眺めるだけでも大丈夫です。",
        COLOR_TOPIC,
    )
    embed.add_field(name="カテゴリ", value=topic.category, inline=True)
    return embed


# 🎨 増減表示
def _delta_text(current: int, previous: int) -> str:
    """
    📌 前期間との差を短く示す
    """
    if previous == 0:
        return "前期間の記録なし"
    diff = current - previous
    percent = round(diff / previous * 100)
    sign = "+" if diff > 0 else ""
    return f"前期間比 {sign}{diff}（{sign}{percent}%）"


# 📌 活動レポート
def report_embed(
    guild_name: str,
    current: ActivityReport,
    previous: ActivityReport,
    top_channel_name: str | None = None,
) -> discord.Embed:
    """
    📌 個人を競わせず、全体の流れだけを示す
    """
    embed = build_embed(
        f"📈 {guild_name} の活動レポート",
        f"{current.start_date} 〜 {current.end_date}",
    )
    embed.add_field(
        name="メッセージ",
        value=(
            f"**{current.message_count}件**\n"
            f"{_delta_text(current.message_count, previous.message_count)}"
        ),
        inline=True,
    )
    embed.add_field(
        name="発言した人",
        value=(
            f"**{current.active_user_count}人**\n"
            f"{_delta_text(current.active_user_count, previous.active_user_count)}"
        ),
        inline=True,
    )
    embed.add_field(
        name="新規参加",
        value=f"**{current.join_count}人**",
        inline=True,
    )
    embed.add_field(
        name="VC 合計",
        value=f"**{current.voice_minutes // 60}時間{current.voice_minutes % 60}分**",
        inline=True,
    )
    embed.add_field(
        name="bump / up",
        value=f"**{current.bump_count}回**",
        inline=True,
    )
    if current.peak_hour is not None:
        embed.add_field(
            name="にぎわう時間",
            value=f"**{current.peak_hour}時台**（{current.peak_hour_message_count}件）",
            inline=True,
        )
    if top_channel_name:
        embed.add_field(
            name="よく使われた場所",
            value=f"{top_channel_name}（{current.top_channel_message_count}件）",
            inline=False,
        )
    suggestions: list[str] = []
    if current.message_count == 0:
        suggestions.append(
            "まずは `/sabanpu topic` を、人がいる時間に1つ置くのがおすすめです。"
        )
    elif current.active_user_count <= 2:
        suggestions.append(
            "少人数でも答えやすい二択の話題が合いそうです。"
        )
    elif current.message_count < previous.message_count:
        suggestions.append(
            "話題投下の時刻を、にぎわう時間帯へ寄せると届きやすくなります。"
        )
    else:
        suggestions.append(
            "今のペースを保ちながら、週に1回だけ新しい話題や募集を置くのがおすすめです。"
        )
    if current.join_count > 0 and current.active_user_count == 0:
        suggestions.append(
            "新規参加者が最初に声をかけやすい自己紹介の案内を確認してみてください。"
        )
    embed.add_field(
        name="次の一手",
        value="\n".join(f"・{item}" for item in suggestions),
        inline=False,
    )
    return embed


# 📌 プライバシー説明
def privacy_embed() -> discord.Embed:
    """
    📁 保存範囲と削除方法を説明する
    """
    embed = build_embed(
        "🔒 保存する情報",
        "メッセージ本文は保存しません。",
    )
    embed.add_field(
        name="bump / up",
        value=(
            "サーバーごとの成功時刻と次回可能時刻だけを保存します。"
            "実行した人の個人別回数やランキングは作りません。"
        ),
        inline=False,
    )
    embed.add_field(
        name="活動集計（管理者が有効化した場合のみ）",
        value=(
            "日ごとのメッセージ件数、発言した人の数、"
            "よく使われたチャンネル、時間帯、VC 合計時間を集計します。"
            "個人に紐づく日別集計は90日で整理します。"
        ),
        inline=False,
    )
    embed.add_field(
        name="削除",
        value="`/sabanpu forget-me` で、自分の日別活動集計を削除できます。",
        inline=False,
    )
    return embed
