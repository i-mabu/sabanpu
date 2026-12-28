"""
🔧 定期処理
リマインダー、毎日の話題、週次レポート、古い集計の整理を行います。
"""

# 📌 取り込み
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

import discord

from .context import BotContext, present_services
from .domain import get_timezone, is_quiet_time, parse_clock
from .embeds import (
    channel_label,
    reminder_embed,
    report_embed,
    topic_embed,
)
from .logger import logger
from .topics import choose_topic


# 📌 リマインダーボタン
def reminder_view(service_keys: str | list[str]) -> discord.ui.View:
    """
    🧹 先送りと停止のボタンを作る
    複数サービス分をまとめて操作する
    """
    keys = (
        service_keys
        if isinstance(service_keys, str)
        else "+".join(service_keys)
    )
    view = discord.ui.View(timeout=None)
    view.add_item(
        discord.ui.Button(
            label="やったよ",
            style=discord.ButtonStyle.success,
            custom_id=f"sabanpu:done:{keys}",
        )
    )
    view.add_item(
        discord.ui.Button(
            label="30分あとで",
            style=discord.ButtonStyle.secondary,
            custom_id=f"sabanpu:snooze:{keys}:30",
        )
    )
    view.add_item(
        discord.ui.Button(
            label="1時間あとで",
            style=discord.ButtonStyle.secondary,
            custom_id=f"sabanpu:snooze:{keys}:60",
        )
    )
    view.add_item(
        discord.ui.Button(
            label="今回は止める",
            style=discord.ButtonStyle.danger,
            custom_id=f"sabanpu:stop:{keys}",
        )
    )
    return view


# 📌 チャンネル取得
async def _fetch_text_channel(
    client: discord.Client, channel_id: int
) -> discord.TextChannel | None:
    """
    🌐 キャッシュに無ければ API から取る
    """
    channel = client.get_channel(channel_id)
    if channel is None:
        try:
            channel = await client.fetch_channel(channel_id)
        except (discord.NotFound, discord.Forbidden, discord.HTTPException):
            return None
    return channel if isinstance(channel, discord.TextChannel) else None


# 🔧 リマインダー処理
async def process_reminders(
    client: discord.Client,
    ctx: BotContext,
    now: datetime | None = None,
) -> None:
    """
    🕐 期限が来た通知を送る
    同じサーバー分は1通にまとめ、メンションは初回だけにする
    """
    current = now or datetime.now(timezone.utc)
    grouped: dict[int, tuple] = {}
    for settings, state in ctx.store.due_reminders(current):
        local_now = current.astimezone(get_timezone(settings.timezone))
        if is_quiet_time(
            local_now, settings.quiet_start, settings.quiet_end
        ):
            continue
        service = ctx.store.get_service(
            settings.guild_id, state.service_key
        )
        if service is None or settings.notification_channel_id is None:
            continue
        guild = client.get_guild(settings.guild_id)
        if guild is not None and not await present_services(
            guild, [service]
        ):
            continue
        entry = grouped.setdefault(settings.guild_id, (settings, []))
        entry[1].append((service, state))

    for settings, items in grouped.values():
        channel = await _fetch_text_channel(
            client, settings.notification_channel_id
        )
        if channel is None:
            logger.warn(
                "notification channel unavailable: "
                f"guild={settings.guild_id} "
                f"channel={settings.notification_channel_id}"
            )
            for service, _state in items:
                ctx.store.mark_reminder_sent(
                    settings.guild_id, service.key, current
                )
            continue
        # 📨 メンションは初回通知のときだけ付ける
        # 再通知で何度も鳴らさない
        first_time = any(state.reminder_count == 0 for _s, state in items)
        mention = settings.mention_role_id if first_time else None
        content = f"<@&{mention}>" if mention else None
        allowed_mentions = discord.AllowedMentions(
            everyone=False,
            users=False,
            roles=[discord.Object(id=mention)] if mention else False,
        )
        services = [service for service, _state in items]
        try:
            await channel.send(
                content=content,
                embed=reminder_embed(
                    services,
                    states={service.key: state for service, state in items},
                    repeat_minutes=settings.reminder_repeat_minutes,
                    max_count=settings.reminder_max_count,
                ),
                view=reminder_view([s.key for s in services]),
                allowed_mentions=allowed_mentions,
            )
        except (discord.Forbidden, discord.HTTPException) as error:
            logger.warn(
                "reminder send failed: "
                f"guild={settings.guild_id} "
                f"services={[s.key for s in services]}",
                error,
            )
        for service in services:
            ctx.store.mark_reminder_sent(
                settings.guild_id, service.key, current
            )


# 🔧 毎日の話題処理
async def process_topics(
    client: discord.Client,
    ctx: BotContext,
    now: datetime | None = None,
) -> None:
    """
    ⚙️ 設定時刻を過ぎたら1日1回だけ出す
    """
    current = now or datetime.now(timezone.utc)
    for settings in ctx.store.list_settings():
        if not settings.topic_enabled or settings.topic_channel_id is None:
            continue
        local_now = current.astimezone(get_timezone(settings.timezone))
        today = local_now.date().isoformat()
        if settings.last_topic_date == today:
            continue
        if local_now.time() < parse_clock(settings.topic_time):
            continue
        ctx.store.update_settings(
            settings.guild_id, last_topic_date=today
        )
        channel = await _fetch_text_channel(
            client, settings.topic_channel_id
        )
        if channel is None:
            logger.warn(
                "topic channel unavailable: "
                f"guild={settings.guild_id} "
                f"channel={settings.topic_channel_id}"
            )
            continue
        topic = choose_topic(
            ctx.store.recent_topic_ids(settings.guild_id)
        )
        ctx.store.record_topic(settings.guild_id, topic.topic_id, current)
        try:
            await channel.send(embed=topic_embed(topic))
        except (discord.Forbidden, discord.HTTPException) as error:
            logger.warn(
                f"topic send failed: guild={settings.guild_id}", error
            )


# 🔧 週次レポート処理
async def process_weekly_reports(
    client: discord.Client,
    ctx: BotContext,
    now: datetime | None = None,
) -> None:
    """
    ⚙️ 月曜の設定時刻に前週分を出す
    """
    current = now or datetime.now(timezone.utc)
    for settings in ctx.store.list_settings():
        if (
            not settings.activity_enabled
            or not settings.weekly_report_enabled
            or settings.notification_channel_id is None
        ):
            continue
        local_now = current.astimezone(get_timezone(settings.timezone))
        if local_now.weekday() != 0:
            continue
        if local_now.time() < parse_clock(settings.weekly_report_time):
            continue
        iso_year, iso_week, _ = local_now.isocalendar()
        report_key = f"{iso_year}-W{iso_week:02d}"
        if settings.last_weekly_report_key == report_key:
            continue
        ctx.store.update_settings(
            settings.guild_id, last_weekly_report_key=report_key
        )
        channel = await _fetch_text_channel(
            client, settings.notification_channel_id
        )
        if channel is None:
            continue
        guild = client.get_guild(settings.guild_id)
        guild_name = guild.name if guild else "サーバー"
        current_end = local_now.date() - timedelta(days=1)
        current_start = current_end - timedelta(days=6)
        previous_end = current_start - timedelta(days=1)
        previous_start = previous_end - timedelta(days=6)
        current_report = ctx.store.activity_report(
            settings.guild_id, current_start, current_end
        )
        previous_report = ctx.store.activity_report(
            settings.guild_id, previous_start, previous_end
        )
        top_channel_name = None
        if current_report.top_channel_id:
            top_channel = (
                guild.get_channel(current_report.top_channel_id)
                if guild
                else None
            )
            # 🔒 通知先は全員が見られる場合があるため、非公開
            # チャンネル（@everyone が見られない）の名前は出さない
            everyone = guild.default_role if guild else None
            is_private = (
                top_channel is not None
                and everyone is not None
                and not top_channel.permissions_for(everyone).view_channel
            )
            top_channel_name = (
                "非公開チャンネル"
                if is_private or top_channel is None
                else channel_label(
                    settings.guild_id,
                    current_report.top_channel_id,
                    getattr(top_channel, "name", None),
                )
            )
        try:
            await channel.send(
                embed=report_embed(
                    guild_name,
                    current_report,
                    previous_report,
                    top_channel_name,
                )
            )
        except (discord.Forbidden, discord.HTTPException) as error:
            logger.warn(
                f"weekly report send failed: guild={settings.guild_id}",
                error,
            )


# 📌 スケジューラ本体
async def scheduler_loop(
    client: discord.Client, ctx: BotContext
) -> None:
    """
    🧪 30秒ごとに期限を確認する
    """
    last_purge_date: str | None = None
    while True:
        now = datetime.now(timezone.utc)
        try:
            await process_reminders(client, ctx, now)
            await process_topics(client, ctx, now)
            await process_weekly_reports(client, ctx, now)
            purge_date = now.date().isoformat()
            if last_purge_date != purge_date:
                ctx.store.purge_old_data(now)
                last_purge_date = purge_date
        except asyncio.CancelledError:
            raise
        except Exception as error:
            logger.error("scheduler iteration failed", error)
        await asyncio.sleep(30)
