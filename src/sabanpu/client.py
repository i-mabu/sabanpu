"""
------------------
クライアントの組み立てと起動
------------------
設定 → ストア → クライアント → ハンドラ の順に組み立てます。
コマンド同期は明示ツールが既定で、起動時同期は opt-in です。
"""

# ------------------
# 取り込み
# ------------------
from __future__ import annotations

import asyncio
import signal
from datetime import datetime, timedelta, timezone

import discord
from discord import app_commands

from . import BOT_NAME, BOT_READING
from .commands import register_commands
from .config import AppConfig, ConfigError, get_config, require_config
from .context import BotContext
from .detection import extract_message_text, is_success_message
from .embeds import COLOR_ERROR, build_embed, thank_you_embed
from .logger import logger
from .scheduler import scheduler_loop
from .store import SabanpuStore


# ------------------
# インテントの組み立て
# ------------------
def build_intents(config: AppConfig) -> discord.Intents:
    """
    ------------------
    特権インテントは opt-in のときだけ有効にする
    ------------------
    """
    intents = discord.Intents.none()
    intents.guilds = True
    intents.guild_messages = True
    intents.voice_states = True
    if config.enable_message_content_intent:
        intents.message_content = True
    else:
        logger.warn(
            "ENABLE_MESSAGE_CONTENT_INTENT is not set: "
            "automatic bump detection will not fire."
        )
    if config.enable_guild_members_intent:
        intents.members = True
    else:
        logger.warn(
            "ENABLE_GUILD_MEMBERS_INTENT is not set: "
            "welcome messages and join counts will not fire."
        )
    return intents


# ------------------
# クライアント本体
# ------------------
class SabanpuClient(discord.Client):
    """
    ------------------
    イベントを各処理へ振り分けるクライアント
    ------------------
    """

    # ------------------
    # 初期化
    # ------------------
    def __init__(self, ctx: BotContext) -> None:
        """
        ------------------
        ツリーと文脈を用意する
        ------------------
        """
        super().__init__(intents=build_intents(ctx.config))
        self.ctx = ctx
        ctx.client = self
        self.tree = app_commands.CommandTree(self)
        register_commands(self.tree, ctx)
        self.tree.on_error = self._on_tree_error
        self._ready_once = False
        self._scheduler_task: asyncio.Task[None] | None = None

    # ------------------
    # コマンドのエラー処理
    # ------------------
    async def _on_tree_error(
        self,
        interaction: discord.Interaction,
        error: app_commands.AppCommandError,
    ) -> None:
        """
        ------------------
        失敗をログに残し、実行者へ知らせる
        ------------------
        """
        logger.error("interaction failed", error)
        embed = build_embed(
            "⚠️ 処理に失敗しました",
            "処理に失敗しました。権限と設定を確認してください。",
            COLOR_ERROR,
        )
        try:
            if interaction.response.is_done():
                await interaction.followup.send(
                    embed=embed, ephemeral=True
                )
            else:
                await interaction.response.send_message(
                    embed=embed, ephemeral=True
                )
        except discord.HTTPException:
            pass

    # ------------------
    # 接続完了
    # ------------------
    async def on_ready(self) -> None:
        """
        ------------------
        初回だけプレゼンスと定期処理を始める
        ------------------
        """
        if self._ready_once:
            return
        self._ready_once = True
        logger.info(f"Logged in as {self.user}")
        try:
            await self.change_presence(
                activity=discord.Game(
                    name=f"{BOT_NAME}（{BOT_READING}） | /sabanpu help"
                )
            )
        except discord.HTTPException as error:
            logger.warn("presence update failed", error)
        if self.ctx.config.sync_commands_on_start:
            try:
                if self.ctx.config.discord_guild_ids:
                    for guild_id in self.ctx.config.discord_guild_ids:
                        guild = discord.Object(id=int(guild_id))
                        self.tree.copy_global_to(guild=guild)
                        await self.tree.sync(guild=guild)
                else:
                    await self.tree.sync()
                logger.info("application commands synced on start")
            except discord.HTTPException as error:
                logger.error("command sync on start failed", error)
        self._initialize_voice_sessions()
        self._scheduler_task = asyncio.create_task(
            scheduler_loop(self, self.ctx)
        )

    # ------------------
    # VC セッション初期化
    # ------------------
    def _initialize_voice_sessions(self) -> None:
        """
        ------------------
        起動時点で VC にいる人を記録開始にする
        ------------------
        """
        now = datetime.now(timezone.utc)
        for guild in self.guilds:
            settings = self.ctx.store.get_settings(guild.id)
            if settings is None or not settings.activity_enabled:
                continue
            for channel in guild.voice_channels:
                for member in channel.members:
                    if not member.bot:
                        self.ctx.voice_sessions[(guild.id, member.id)] = now

    # ------------------
    # メッセージ受信
    # ------------------
    async def on_message(self, message: discord.Message) -> None:
        """
        ------------------
        掲示板成功の検知と活動集計へ渡す
        ------------------
        """
        if message.guild is None:
            return
        if message.author.bot:
            await self._handle_board_message(message)
            return
        settings = self.ctx.store.get_settings(message.guild.id)
        if settings is None or not settings.activity_enabled:
            return
        self.ctx.store.record_message_activity(
            message.guild.id,
            message.author.id,
            message.channel.id,
            message.created_at,
            settings.timezone,
        )

    # ------------------
    # 編集されたメッセージ
    # ------------------
    async def on_message_edit(
        self, _before: discord.Message, after: discord.Message
    ) -> None:
        """
        ------------------
        後から成功文が付く掲示板 Bot に対応する
        ------------------
        """
        if after.guild is not None and after.author.bot:
            await self._handle_board_message(after)

    # ------------------
    # 掲示板 Bot のメッセージ処理
    # ------------------
    async def _handle_board_message(
        self, message: discord.Message
    ) -> None:
        """
        ------------------
        成功表現に合うものだけを記録する
        ------------------
        """
        guild = message.guild
        if guild is None:
            return
        settings = self.ctx.store.get_settings(guild.id)
        if settings is None or settings.notification_channel_id is None:
            return
        services = [
            service
            for service in self.ctx.store.list_services(guild.id)
            if service.bot_id == message.author.id
        ]
        if not services:
            return
        text = extract_message_text(message.content, message.embeds)
        command_name = None
        metadata = getattr(message, "interaction_metadata", None)
        if metadata is not None:
            command_name = getattr(metadata, "name", None)
        for service in services:
            matched = is_success_message(service, text, command_name)
            logger.info(
                "board message: "
                f"guild={guild.id} service={service.key} "
                f"matched={matched} text={text[:120]!r}"
            )
            if not matched:
                continue
            state = self.ctx.store.record_bump(
                guild.id,
                service,
                message.created_at,
                source_message_id=message.id,
            )
            if state is None:
                return
            try:
                await message.add_reaction("🐟")
            except (discord.Forbidden, discord.HTTPException):
                pass
            if settings.thank_you_enabled:
                try:
                    await message.channel.send(
                        embed=thank_you_embed(service, state)
                    )
                except (discord.Forbidden, discord.HTTPException) as error:
                    logger.warn("thank-you send failed", error)
            return

    # ------------------
    # メンバー参加
    # ------------------
    async def on_member_join(self, member: discord.Member) -> None:
        """
        ------------------
        参加数と歓迎メッセージを処理する
        ------------------
        """
        settings = self.ctx.store.get_settings(member.guild.id)
        if settings is None:
            return
        now = datetime.now(timezone.utc)
        if settings.activity_enabled:
            self.ctx.store.record_join(
                member.guild.id, now, settings.timezone
            )
        if (
            not settings.welcome_enabled
            or settings.welcome_channel_id is None
        ):
            return
        channel = member.guild.get_channel(settings.welcome_channel_id)
        if not isinstance(channel, discord.TextChannel):
            return
        text = (
            settings.welcome_message.replace("{user}", member.mention)
            .replace("{server}", member.guild.name)
            .replace("{count}", str(member.guild.member_count or ""))
        )
        try:
            await channel.send(
                text,
                allowed_mentions=discord.AllowedMentions(
                    everyone=False,
                    roles=False,
                    users=[member],
                ),
            )
        except (discord.Forbidden, discord.HTTPException) as error:
            logger.warn("welcome send failed", error)

    # ------------------
    # VC 状態変化
    # ------------------
    async def on_voice_state_update(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ) -> None:
        """
        ------------------
        個人別ではなく全体の VC 分数を集計する
        ------------------
        """
        if member.bot:
            return
        settings = self.ctx.store.get_settings(member.guild.id)
        if settings is None or not settings.activity_enabled:
            self.ctx.voice_sessions.pop((member.guild.id, member.id), None)
            return
        key = (member.guild.id, member.id)
        now = datetime.now(timezone.utc)
        if before.channel is None and after.channel is not None:
            self.ctx.voice_sessions[key] = now
        elif before.channel is not None and after.channel is None:
            started = self.ctx.voice_sessions.pop(key, None)
            if started is not None:
                minutes = int((now - started).total_seconds() // 60)
                self.ctx.store.add_voice_minutes(
                    member.guild.id, minutes, now, settings.timezone
                )

    # ------------------
    # ボタン操作
    # ------------------
    async def on_interaction(
        self, interaction: discord.Interaction
    ) -> None:
        """
        ------------------
        リマインダーのボタンだけを自前で処理する
        ------------------
        """
        if interaction.type is not discord.InteractionType.component:
            return
        data = interaction.data or {}
        custom_id = str(data.get("custom_id", ""))
        parts = custom_id.split(":")
        if len(parts) < 3 or parts[0] != "sabanpu":
            return
        guild = interaction.guild
        if guild is None:
            return
        settings = self.ctx.store.ensure_settings(guild.id)
        member = interaction.user
        role_ids = {
            role.id for role in getattr(member, "roles", []) or []
        }
        permissions = getattr(member, "guild_permissions", None)
        can_operate = bool(
            member.id == guild.owner_id
            or (permissions and permissions.manage_guild)
            or (
                settings.mention_role_id
                and settings.mention_role_id in role_ids
            )
        )
        if not can_operate:
            await interaction.response.send_message(
                "このボタンは管理者か、通知ロールを持つ人が使えます。",
                ephemeral=True,
            )
            return
        action = parts[1]
        service_keys = parts[2].split("+")
        if action == "snooze" and len(parts) == 4:
            try:
                minutes = int(parts[3])
            except ValueError:
                return
            until = datetime.now(timezone.utc) + timedelta(
                minutes=minutes
            )
            for service_key in service_keys:
                self.ctx.store.snooze_reminder(
                    guild.id, service_key, until
                )
            message = f"{minutes}分あとに、もう一度お知らせします。"
        elif action == "stop":
            for service_key in service_keys:
                self.ctx.store.stop_reminders_for_cycle(
                    guild.id, service_key, settings.reminder_max_count
                )
            message = "今回は止めました。次に記録されたら再開します。"
        elif action == "done":
            # ------------------
            # 検知できなかった分を手動記録として扱う
            # ------------------
            recorded = []
            for service_key in service_keys:
                service = self.ctx.store.get_service(
                    guild.id, service_key
                )
                if service is None:
                    continue
                self.ctx.store.record_bump(
                    guild.id, service, datetime.now(timezone.utc)
                )
                recorded.append(service.label)
            if not recorded:
                return
            message = (
                "記録しました: " + "、".join(recorded)
                + "。次回時刻からお知らせします。"
            )
        else:
            return
        await interaction.response.send_message(
            message, ephemeral=True
        )
        if interaction.message is not None:
            try:
                await interaction.message.edit(view=None)
            except (discord.Forbidden, discord.HTTPException):
                pass

    # ------------------
    # クライアントエラー
    # ------------------
    async def on_error(
        self, event_method: str, /, *args: object, **kwargs: object
    ) -> None:
        """
        ------------------
        イベント処理の例外をログに残す
        ------------------
        """
        logger.error(f"client error in {event_method}")

    # ------------------
    # 終了処理
    # ------------------
    async def close(self) -> None:
        """
        ------------------
        定期処理を止めてから閉じる
        ------------------
        """
        if self._scheduler_task is not None:
            self._scheduler_task.cancel()
            try:
                await self._scheduler_task
            except asyncio.CancelledError:
                pass
            self._scheduler_task = None
        await super().close()


# ------------------
# 起動処理
# ------------------
async def _run(config: AppConfig) -> int:
    """
    ------------------
    ログインして終了まで待つ
    ------------------
    """
    store = SabanpuStore(config.data_dir)
    ctx = BotContext(config=config, store=store)
    client = SabanpuClient(ctx)
    loop = asyncio.get_running_loop()
    shutting_down = False

    # ------------------
    # シグナル終了
    # ------------------
    async def shutdown(signal_name: str) -> None:
        """
        ------------------
        接続と DB を閉じる
        ------------------
        """
        nonlocal shutting_down
        if shutting_down:
            return
        shutting_down = True
        logger.info(f"Received {signal_name}; shutting down.")
        try:
            await asyncio.wait_for(client.close(), timeout=10)
        except Exception:
            pass
        store.close()

    for signal_name in ("SIGINT", "SIGTERM"):
        try:
            loop.add_signal_handler(
                getattr(signal, signal_name),
                lambda name=signal_name: asyncio.ensure_future(
                    shutdown(name)
                ),
            )
        except (NotImplementedError, RuntimeError):
            pass
    try:
        await client.start(config.discord_token)
    except discord.LoginFailure as error:
        logger.error("login failed", error)
        store.close()
        return 1
    except Exception as error:
        if not shutting_down:
            logger.error("client stopped with error", error)
            store.close()
            return 1
    return 0


# ------------------
# 入口
# ------------------
def main() -> int:
    """
    ------------------
    設定を確認して起動する
    ------------------
    """
    try:
        config = get_config()
        require_config(config, ("discord_token",))
    except ConfigError as error:
        logger.error(str(error))
        return 1
    logger.set_level(config.log_level)
    try:
        return asyncio.run(_run(config))
    except KeyboardInterrupt:
        return 0
