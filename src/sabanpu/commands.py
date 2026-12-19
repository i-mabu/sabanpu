"""
------------------
スラッシュコマンド定義
------------------
/sabanpu 配下に、状態確認・話題・管理設定をまとめます。
"""

# ------------------
# 取り込み
# ------------------
from __future__ import annotations

import re
import sqlite3
from datetime import datetime, timedelta, timezone

import discord
from discord import app_commands

from .context import BotContext, present_services
from .domain import (
    BUILTIN_SERVICES,
    COMMON_FAILURE_PHRASES,
    SERVICE_KEY,
    ServiceDefinition,
    discord_timestamp,
    get_timezone,
    is_valid_timezone,
    parse_clock,
)
from .embeds import (
    COLOR_ERROR,
    COLOR_READY,
    build_embed,
    help_embed,
    privacy_embed,
    report_embed,
    status_embed,
    topic_embed,
)
from .topics import TOPIC_CATEGORIES, choose_topic


# ------------------
# テキストチャンネル専用の変換
# ------------------
class TextChannelTransformer(app_commands.Transformer):
    """
    ------------------
    channel_types をテキストだけに絞る変換
    ------------------
    """

    # ------------------
    # オプション種別
    # ------------------
    @property
    def type(self) -> discord.AppCommandOptionType:
        """
        ------------------
        チャンネル型として扱う
        ------------------
        """
        return discord.AppCommandOptionType.channel

    # ------------------
    # 許可するチャンネル種別
    # ------------------
    @property
    def channel_types(self) -> list[discord.ChannelType]:
        """
        ------------------
        テキストチャンネルだけを許可する
        ------------------
        """
        return [discord.ChannelType.text]

    # ------------------
    # 値の変換
    # ------------------
    async def transform(
        self, interaction: discord.Interaction, value: object
    ) -> discord.TextChannel:
        """
        ------------------
        AppCommandChannel を実チャンネルへ解決する
        ------------------
        """
        if isinstance(value, discord.TextChannel):
            return value
        channel_id = getattr(value, "id", None)
        guild = interaction.guild
        channel = None
        if guild is not None and isinstance(channel_id, int):
            channel = guild.get_channel(channel_id)
            if channel is None:
                try:
                    channel = await guild.fetch_channel(channel_id)
                except discord.HTTPException:
                    channel = None
        if isinstance(channel, discord.TextChannel):
            return channel
        raise app_commands.TransformerError(
            value, discord.AppCommandOptionType.channel, self
        )


# ------------------
# テキストチャンネルの型
# ------------------
TextChannelOption = app_commands.Transform[
    discord.TextChannel, TextChannelTransformer
]

# ------------------
# サーバー管理権限
# ------------------
MANAGE_GUILD = discord.Permissions(manage_guild=True)


# ------------------
# エラー応答
# ------------------
async def _reply_error(
    interaction: discord.Interaction, message: str
) -> None:
    """
    ------------------
    実行者だけに見えるエラーにする
    ------------------
    """
    embed = build_embed("⚠️ 設定できませんでした", message, COLOR_ERROR)
    if interaction.response.is_done():
        await interaction.followup.send(embed=embed, ephemeral=True)
    else:
        await interaction.response.send_message(
            embed=embed, ephemeral=True
        )


# ------------------
# ギルド確認
# ------------------
def _guild(interaction: discord.Interaction) -> discord.Guild | None:
    """
    ------------------
    サーバー内実行かを確認する
    ------------------
    """
    return interaction.guild


# ------------------
# 管理者確認
# ------------------
def _is_admin(interaction: discord.Interaction) -> bool:
    """
    ------------------
    サーバー管理権限または鯖主かを見る
    ------------------
    """
    guild = interaction.guild
    user = interaction.user
    if guild is None:
        return False
    if user.id == guild.owner_id:
        return True
    permissions = getattr(user, "guild_permissions", None)
    return bool(permissions and permissions.manage_guild)


# ------------------
# Bot 権限確認
# ------------------
def _channel_problem(
    guild: discord.Guild, channel: discord.TextChannel
) -> str | None:
    """
    ------------------
    投稿に必要な権限が足りない場合に理由を返す
    ------------------
    """
    me = guild.me
    if me is None:
        return "Bot のメンバー情報を取得できませんでした。"
    permissions = channel.permissions_for(me)
    missing: list[str] = []
    if not permissions.view_channel:
        missing.append("チャンネルを見る")
    if not permissions.send_messages:
        missing.append("メッセージを送信")
    if not permissions.embed_links:
        missing.append("埋め込みリンク")
    if not permissions.read_message_history:
        missing.append("メッセージ履歴を読む")
    if missing:
        return (
            f"{channel.mention} で次の権限が不足しています: "
            + "、".join(missing)
        )
    return None


# ------------------
# コマンド登録
# ------------------
def register_commands(
    tree: app_commands.CommandTree, ctx: BotContext
) -> None:
    """
    ------------------
    /sabanpu グループをツリーへ登録する
    ------------------
    """
    group = app_commands.Group(
        name="sabanpu",
        description="鯖ばんぷ.ᐟ.ᐟ（さばんぷ）の設定と状態確認",
        guild_only=True,
    )

    # ------------------
    # サービス候補
    # ------------------
    async def service_autocomplete(
        interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        """
        ------------------
        有効サービスを候補に出す
        ------------------
        """
        if interaction.guild_id is None:
            return []
        services = ctx.store.list_services(interaction.guild_id)
        return [
            app_commands.Choice(
                name=f"{service.label}（{service.key}）",
                value=service.key,
            )
            for service in services
            if current.lower() in service.key.lower()
            or current.lower() in service.label.lower()
        ][:25]

    # ------------------
    # 全サービス候補
    # ------------------
    async def all_service_autocomplete(
        interaction: discord.Interaction, current: str
    ) -> list[app_commands.Choice[str]]:
        """
        ------------------
        無効化中のものも候補に出す
        ------------------
        """
        if interaction.guild_id is None:
            return []
        services = ctx.store.list_services(
            interaction.guild_id, include_disabled=True
        )
        return [
            app_commands.Choice(
                name=f"{service.label}（{service.key}）",
                value=service.key,
            )
            for service in services
            if current.lower() in service.key.lower()
            or current.lower() in service.label.lower()
        ][:25]

    # ------------------
    # ヘルプ
    # ------------------
    @group.command(name="help", description="使い方を表示します")
    async def help_command(interaction: discord.Interaction) -> None:
        """
        ------------------
        /sabanpu help
        ------------------
        """
        await interaction.response.send_message(
            embed=help_embed(), ephemeral=True
        )

    # ------------------
    # 初期設定
    # ------------------
    @group.command(
        name="setup", description="通知先チャンネルとロールを設定します"
    )
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(
        channel="bump / up の通知先チャンネル",
        mention_role="通知時にメンションするロール（任意）",
        clear_mention_role="メンションロールを解除する",
        timezone_name="タイムゾーン（例: Asia/Tokyo）",
        thank_you="成功時に短いお礼メッセージを出す",
    )
    @app_commands.rename(timezone_name="timezone")
    async def setup_command(
        interaction: discord.Interaction,
        channel: TextChannelOption,
        mention_role: discord.Role | None = None,
        clear_mention_role: bool = False,
        timezone_name: str | None = None,
        thank_you: bool | None = None,
    ) -> None:
        """
        ------------------
        /sabanpu setup
        ------------------
        """
        guild = _guild(interaction)
        if guild is None or not _is_admin(interaction):
            await _reply_error(
                interaction, "サーバー管理権限が必要です。"
            )
            return
        problem = _channel_problem(guild, channel)
        if problem:
            await _reply_error(interaction, problem)
            return
        if timezone_name and not is_valid_timezone(timezone_name):
            await _reply_error(
                interaction,
                "タイムゾーンは Asia/Tokyo のような IANA 名で指定してください。",
            )
            return
        settings = ctx.store.ensure_settings(guild.id)
        values: dict[str, object] = {
            "notification_channel_id": channel.id,
        }
        if clear_mention_role:
            values["mention_role_id"] = None
        elif mention_role is not None:
            values["mention_role_id"] = mention_role.id
        if timezone_name:
            values["timezone"] = timezone_name
        if thank_you is not None:
            values["thank_you_enabled"] = thank_you
        settings = ctx.store.update_settings(guild.id, **values)
        warnings: list[str] = []
        if mention_role is not None and not mention_role.mentionable:
            me = guild.me
            can_mention = bool(
                me and channel.permissions_for(me).mention_everyone
            )
            if not can_mention:
                warnings.append(
                    "指定ロールがメンション可能になっていないため、"
                    "通知が届かない場合があります。"
                    "ロール設定で「誰でもこのロールにメンションできる」を"
                    "有効にしてください。"
                )
        if not ctx.config.enable_message_content_intent:
            warnings.append(
                "成功メッセージの自動検知には、"
                "ENABLE_MESSAGE_CONTENT_INTENT=true と"
                " Developer Portal 側の Message Content Intent が必要です。"
                "未設定の間は `/sabanpu record` で手動記録できます。"
            )
        description = (
            f"通知先を {channel.mention} に設定しました.ᐟ.ᐟ\n"
            f"タイムゾーン: `{settings.timezone}`\n"
            "掲示板Botの成功を記録し、"
            "次にできる時刻にお知らせします。"
        )
        if warnings:
            description += "\n\n" + "\n".join(
                f"・{warning}" for warning in warnings
            )
        await interaction.response.send_message(
            embed=build_embed(
                "🐟 設定できました", description, COLOR_READY
            ),
            ephemeral=True,
        )

    # ------------------
    # 状態確認
    # ------------------
    @group.command(
        name="status", description="次に bump / up できる時刻を表示します"
    )
    async def status_command(interaction: discord.Interaction) -> None:
        """
        ------------------
        /sabanpu status
        ------------------
        """
        guild = _guild(interaction)
        if guild is None:
            await _reply_error(
                interaction, "サーバー内で実行してください。"
            )
            return
        settings = ctx.store.ensure_settings(guild.id)
        services = await present_services(
            guild, ctx.store.list_services(guild.id)
        )
        states = ctx.store.list_bump_states(guild.id)
        count = ctx.store.bump_count_since(
            guild.id, datetime.now(timezone.utc) - timedelta(days=7)
        )
        await interaction.response.send_message(
            embed=status_embed(settings, services, states, count)
        )

    # ------------------
    # 手動記録
    # ------------------
    @group.command(
        name="record", description="bump / up の成功を手動で記録します"
    )
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(service="記録する掲示板サービス")
    @app_commands.autocomplete(service=service_autocomplete)
    async def record_command(
        interaction: discord.Interaction, service: str
    ) -> None:
        """
        ------------------
        /sabanpu record
        ------------------
        """
        guild = _guild(interaction)
        if guild is None or not _is_admin(interaction):
            await _reply_error(
                interaction, "サーバー管理権限が必要です。"
            )
            return
        definition = ctx.store.get_service(guild.id, service)
        if definition is None:
            await _reply_error(
                interaction, "そのサービスは見つからないか、無効です。"
            )
            return
        state = ctx.store.record_bump(
            guild.id, definition, datetime.now(timezone.utc)
        )
        next_text = (
            discord_timestamp(state.next_at, "F")
            if state and state.next_at
            else "次回"
        )
        await interaction.response.send_message(
            embed=build_embed(
                "🐟 記録しました",
                f"{definition.label} の次回は {next_text} です。",
                COLOR_READY,
            ),
            ephemeral=True,
        )

    # ------------------
    # サービス一覧
    # ------------------
    @group.command(
        name="service-list", description="掲示板サービスの一覧を表示します"
    )
    @app_commands.default_permissions(manage_guild=True)
    async def service_list_command(
        interaction: discord.Interaction,
    ) -> None:
        """
        ------------------
        /sabanpu service-list
        ------------------
        """
        guild = _guild(interaction)
        if guild is None or not _is_admin(interaction):
            await _reply_error(
                interaction, "サーバー管理権限が必要です。"
            )
            return
        services = ctx.store.list_services(
            guild.id, include_disabled=True
        )
        lines = []
        for service in services:
            enabled = ctx.store.is_service_enabled(guild.id, service.key)
            lines.append(
                f"{'✅' if enabled else '⏸️'} **{service.label}**"
                f"（`{service.key}`）\n"
                f"　{service.command_label} / "
                f"{service.cooldown_minutes}分 / Bot ID `{service.bot_id}`"
            )
        await interaction.response.send_message(
            embed=build_embed("🐟 掲示板サービス", "\n\n".join(lines)),
            ephemeral=True,
        )

    # ------------------
    # カスタムサービス追加
    # ------------------
    @group.command(
        name="service-add", description="別の掲示板 Bot を追加します"
    )
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(
        key="英小文字・数字・-・_ のキー",
        label="表示名",
        bot_id="掲示板 Bot のユーザー ID",
        command_label="案内するコマンド（例: /up）",
        cooldown_minutes="次回までの分数",
        success_keyword="成功メッセージに含まれる言葉",
        command_id="コマンドリンク用のコマンド ID（任意）",
    )
    async def service_add_command(
        interaction: discord.Interaction,
        key: str,
        label: app_commands.Range[str, 1, 50],
        bot_id: str,
        command_label: app_commands.Range[str, 1, 50],
        cooldown_minutes: app_commands.Range[int, 5, 10080],
        success_keyword: app_commands.Range[str, 2, 100],
        command_id: str | None = None,
    ) -> None:
        """
        ------------------
        /sabanpu service-add
        ------------------
        """
        guild = _guild(interaction)
        if guild is None or not _is_admin(interaction):
            await _reply_error(
                interaction, "サーバー管理権限が必要です。"
            )
            return
        if not SERVICE_KEY.fullmatch(key):
            await _reply_error(
                interaction,
                "キーは英小文字・数字・-・_ で2〜32文字にしてください。",
            )
            return
        if not re.fullmatch(r"\d{17,20}", bot_id):
            await _reply_error(
                interaction, "Bot ID は17〜20桁の数字で指定してください。"
            )
            return
        if key in BUILTIN_SERVICES:
            await _reply_error(
                interaction, "組み込みサービスと同じキーは使えません。"
            )
            return
        if command_id is not None and not re.fullmatch(
            r"\d{17,20}", command_id
        ):
            await _reply_error(
                interaction,
                "コマンド ID は17〜20桁の数字で指定してください。",
            )
            return
        definition = ServiceDefinition(
            key=key,
            label=label,
            bot_id=int(bot_id),
            command_label=command_label,
            cooldown_minutes=cooldown_minutes,
            success_phrases=(success_keyword,),
            failure_phrases=COMMON_FAILURE_PHRASES,
            builtin=False,
            command_id=int(command_id) if command_id else None,
            command_names=(command_label.lstrip("/"),),
        )
        try:
            ctx.store.add_custom_service(guild.id, definition)
        except (ValueError, sqlite3.IntegrityError) as error:
            await _reply_error(interaction, str(error))
            return
        await interaction.response.send_message(
            embed=build_embed(
                "🐟 追加しました",
                f"{label}（`{key}`）を監視対象にしました。",
                COLOR_READY,
            ),
            ephemeral=True,
        )

    # ------------------
    # カスタムサービス削除
    # ------------------
    @group.command(
        name="service-remove",
        description="追加した掲示板サービスを削除します",
    )
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(service="削除するサービスキー")
    @app_commands.autocomplete(service=all_service_autocomplete)
    async def service_remove_command(
        interaction: discord.Interaction, service: str
    ) -> None:
        """
        ------------------
        /sabanpu service-remove
        ------------------
        """
        guild = _guild(interaction)
        if guild is None or not _is_admin(interaction):
            await _reply_error(
                interaction, "サーバー管理権限が必要です。"
            )
            return
        key = ctx.store.resolve_service_key(guild.id, service)
        if key in BUILTIN_SERVICES:
            await _reply_error(
                interaction,
                "組み込みサービスは削除できません。"
                "`/sabanpu service-toggle` で無効化してください。",
            )
            return
        removed = (
            key is not None
            and ctx.store.remove_custom_service(guild.id, key)
        )
        if not removed:
            await _reply_error(interaction, "そのサービスはありません。")
            return
        await interaction.response.send_message(
            embed=build_embed(
                "🐟 削除しました", f"`{service}` を削除しました。"
            ),
            ephemeral=True,
        )

    # ------------------
    # サービス有効・無効
    # ------------------
    @group.command(
        name="service-toggle",
        description="掲示板サービスの通知を切り替えます",
    )
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(
        service="切り替えるサービス", enabled="有効にするか"
    )
    @app_commands.autocomplete(service=all_service_autocomplete)
    async def service_toggle_command(
        interaction: discord.Interaction, service: str, enabled: bool
    ) -> None:
        """
        ------------------
        /sabanpu service-toggle
        ------------------
        """
        guild = _guild(interaction)
        if guild is None or not _is_admin(interaction):
            await _reply_error(
                interaction, "サーバー管理権限が必要です。"
            )
            return
        key = ctx.store.resolve_service_key(guild.id, service)
        if key is None:
            await _reply_error(interaction, "そのサービスはありません。")
            return
        service = key
        ctx.store.set_service_enabled(guild.id, service, enabled)
        await interaction.response.send_message(
            embed=build_embed(
                "🐟 切り替えました",
                f"`{service}` を{'有効' if enabled else '無効'}にしました。",
                COLOR_READY,
            ),
            ephemeral=True,
        )

    # ------------------
    # 静かな時間帯
    # ------------------
    @group.command(
        name="quiet", description="通知しない時間帯を設定します"
    )
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(
        start="開始時刻 HH:MM（未指定で解除）",
        end="終了時刻 HH:MM（未指定で解除）",
    )
    async def quiet_command(
        interaction: discord.Interaction,
        start: str | None = None,
        end: str | None = None,
    ) -> None:
        """
        ------------------
        /sabanpu quiet
        ------------------
        """
        guild = _guild(interaction)
        if guild is None or not _is_admin(interaction):
            await _reply_error(
                interaction, "サーバー管理権限が必要です。"
            )
            return
        if (start is None) != (end is None):
            await _reply_error(
                interaction, "開始と終了は両方指定してください。"
            )
            return
        if start and end:
            try:
                parse_clock(start)
                parse_clock(end)
            except ValueError as error:
                await _reply_error(interaction, str(error))
                return
            if start == end:
                await _reply_error(
                    interaction, "開始と終了は別の時刻にしてください。"
                )
                return
        ctx.store.update_settings(
            guild.id, quiet_start=start, quiet_end=end
        )
        message = (
            f"{start}〜{end} は通知しません。"
            if start and end
            else "静かな時間帯を解除しました。"
        )
        await interaction.response.send_message(
            embed=build_embed("🌙 静かな時間帯", message, COLOR_READY),
            ephemeral=True,
        )

    # ------------------
    # 再通知設定
    # ------------------
    @group.command(
        name="reminder", description="再通知の間隔と上限を設定します"
    )
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(
        repeat_minutes="再通知までの分数",
        max_count="1回分につき通知する最大回数",
    )
    async def reminder_command(
        interaction: discord.Interaction,
        repeat_minutes: app_commands.Range[int, 15, 1440],
        max_count: app_commands.Range[int, 1, 10],
    ) -> None:
        """
        ------------------
        /sabanpu reminder
        ------------------
        """
        guild = _guild(interaction)
        if guild is None or not _is_admin(interaction):
            await _reply_error(
                interaction, "サーバー管理権限が必要です。"
            )
            return
        ctx.store.update_settings(
            guild.id,
            reminder_repeat_minutes=repeat_minutes,
            reminder_max_count=max_count,
        )
        await interaction.response.send_message(
            embed=build_embed(
                "🐟 再通知設定",
                f"{repeat_minutes}分ごとに、最大{max_count}回まで通知します。",
                COLOR_READY,
            ),
            ephemeral=True,
        )

    # ------------------
    # 話題を出す
    # ------------------
    @group.command(
        name="topic", description="会話のきっかけを1つ出します"
    )
    @app_commands.describe(category="話題のカテゴリ（任意）")
    @app_commands.choices(
        category=[
            app_commands.Choice(name=name, value=name)
            for name in TOPIC_CATEGORIES
        ]
    )
    async def topic_command(
        interaction: discord.Interaction,
        category: app_commands.Choice[str] | None = None,
    ) -> None:
        """
        ------------------
        /sabanpu topic
        ------------------
        """
        guild = _guild(interaction)
        if guild is None:
            await _reply_error(
                interaction, "サーバー内で実行してください。"
            )
            return
        now = datetime.now(timezone.utc)
        cooldown_key = (guild.id, interaction.user.id)
        last = ctx.topic_cooldowns.get(cooldown_key)
        if last and now - last < timedelta(seconds=60):
            await _reply_error(
                interaction,
                "話題は1分に1回までです。少しだけ待ってください。",
            )
            return
        ctx.topic_cooldowns[cooldown_key] = now
        topic = choose_topic(
            ctx.store.recent_topic_ids(guild.id),
            category.value if category else None,
        )
        ctx.store.record_topic(guild.id, topic.topic_id, now)
        await interaction.response.send_message(embed=topic_embed(topic))

    # ------------------
    # 毎日の話題設定
    # ------------------
    @group.command(
        name="topic-setup", description="毎日の話題投下を設定します"
    )
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(
        enabled="有効にするか",
        channel="話題を出すチャンネル",
        time_text="出す時刻 HH:MM",
    )
    @app_commands.rename(time_text="time")
    async def topic_setup_command(
        interaction: discord.Interaction,
        enabled: bool,
        channel: TextChannelOption | None = None,
        time_text: str | None = None,
    ) -> None:
        """
        ------------------
        /sabanpu topic-setup
        ------------------
        """
        guild = _guild(interaction)
        if guild is None or not _is_admin(interaction):
            await _reply_error(
                interaction, "サーバー管理権限が必要です。"
            )
            return
        settings = ctx.store.ensure_settings(guild.id)
        if channel is not None:
            problem = _channel_problem(guild, channel)
            if problem:
                await _reply_error(interaction, problem)
                return
        if time_text:
            try:
                parse_clock(time_text)
            except ValueError as error:
                await _reply_error(interaction, str(error))
                return
        channel_id = channel.id if channel else settings.topic_channel_id
        if enabled and channel_id is None:
            await _reply_error(
                interaction, "話題を出すチャンネルを指定してください。"
            )
            return
        values: dict[str, object] = {"topic_enabled": enabled}
        if channel is not None:
            values["topic_channel_id"] = channel.id
        if time_text:
            values["topic_time"] = time_text
        settings = ctx.store.update_settings(guild.id, **values)
        await interaction.response.send_message(
            embed=build_embed(
                "💬 毎日の話題",
                (
                    f"毎日 {settings.topic_time} に話題を出します。"
                    if enabled
                    else "毎日の話題投下を止めました。"
                ),
                COLOR_READY,
            ),
            ephemeral=True,
        )

    # ------------------
    # 歓迎設定
    # ------------------
    @group.command(
        name="welcome-setup", description="歓迎メッセージを設定します"
    )
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(
        enabled="有効にするか",
        channel="歓迎メッセージのチャンネル",
        message="文言（{user} {server} {count} が使えます）",
    )
    async def welcome_setup_command(
        interaction: discord.Interaction,
        enabled: bool,
        channel: TextChannelOption | None = None,
        message: app_commands.Range[str, 1, 1000] | None = None,
    ) -> None:
        """
        ------------------
        /sabanpu welcome-setup
        ------------------
        """
        guild = _guild(interaction)
        if guild is None or not _is_admin(interaction):
            await _reply_error(
                interaction, "サーバー管理権限が必要です。"
            )
            return
        settings = ctx.store.ensure_settings(guild.id)
        if channel is not None:
            problem = _channel_problem(guild, channel)
            if problem:
                await _reply_error(interaction, problem)
                return
        if message:
            placeholders = set(re.findall(r"\{([^{}]+)\}", message))
            unknown = placeholders - {"user", "server", "count"}
            if unknown:
                await _reply_error(
                    interaction,
                    "使える置換は {user} {server} {count} だけです。",
                )
                return
        channel_id = (
            channel.id if channel else settings.welcome_channel_id
        )
        if enabled and channel_id is None:
            await _reply_error(
                interaction, "歓迎メッセージのチャンネルを指定してください。"
            )
            return
        values: dict[str, object] = {"welcome_enabled": enabled}
        if channel is not None:
            values["welcome_channel_id"] = channel.id
        if message:
            values["welcome_message"] = message
        ctx.store.update_settings(guild.id, **values)
        warning = ""
        if enabled and not ctx.config.enable_guild_members_intent:
            warning = (
                "\n\nENABLE_GUILD_MEMBERS_INTENT=true と"
                " Developer Portal 側の Server Members Intent が必要です。"
            )
        await interaction.response.send_message(
            embed=build_embed(
                "👋 歓迎メッセージ",
                (
                    "有効にしました。"
                    if enabled
                    else "無効にしました。"
                )
                + warning,
                COLOR_READY,
            ),
            ephemeral=True,
        )

    # ------------------
    # 活動集計設定
    # ------------------
    @group.command(
        name="activity", description="活動集計と週次レポートを設定します"
    )
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(
        enabled="活動集計を有効にするか",
        weekly_report="月曜に週次レポートを出すか",
        report_time="週次レポートの時刻 HH:MM",
    )
    async def activity_command(
        interaction: discord.Interaction,
        enabled: bool,
        weekly_report: bool | None = None,
        report_time: str | None = None,
    ) -> None:
        """
        ------------------
        /sabanpu activity
        ------------------
        """
        guild = _guild(interaction)
        if guild is None or not _is_admin(interaction):
            await _reply_error(
                interaction, "サーバー管理権限が必要です。"
            )
            return
        if report_time:
            try:
                parse_clock(report_time)
            except ValueError as error:
                await _reply_error(interaction, str(error))
                return
        settings = ctx.store.ensure_settings(guild.id)
        weekly_enabled = (
            weekly_report
            if weekly_report is not None
            else settings.weekly_report_enabled
        )
        if weekly_enabled and not enabled:
            await _reply_error(
                interaction,
                "週次レポートには活動集計の有効化が必要です。",
            )
            return
        if weekly_enabled and settings.notification_channel_id is None:
            await _reply_error(
                interaction,
                "先に `/sabanpu setup` で通知先を設定してください。",
            )
            return
        values: dict[str, object] = {"activity_enabled": enabled}
        if weekly_report is not None:
            values["weekly_report_enabled"] = weekly_report
        if report_time:
            values["weekly_report_time"] = report_time
        settings = ctx.store.update_settings(guild.id, **values)
        await interaction.response.send_message(
            embed=build_embed(
                "📈 活動集計",
                (
                    "有効にしました。本文は保存せず、件数だけを集計します。"
                    if enabled
                    else "無効にしました。"
                )
                + (
                    f"\n週次レポートは月曜 {settings.weekly_report_time} です。"
                    if settings.weekly_report_enabled
                    else ""
                ),
                COLOR_READY,
            ),
            ephemeral=True,
        )

    # ------------------
    # 活動レポート
    # ------------------
    @group.command(
        name="report", description="活動レポートを表示します"
    )
    @app_commands.default_permissions(manage_guild=True)
    @app_commands.describe(days="集計日数")
    @app_commands.choices(
        days=[
            app_commands.Choice(name="7日", value=7),
            app_commands.Choice(name="14日", value=14),
            app_commands.Choice(name="30日", value=30),
        ]
    )
    async def report_command(
        interaction: discord.Interaction,
        days: app_commands.Choice[int] | None = None,
    ) -> None:
        """
        ------------------
        /sabanpu report
        ------------------
        """
        guild = _guild(interaction)
        if guild is None or not _is_admin(interaction):
            await _reply_error(
                interaction, "サーバー管理権限が必要です。"
            )
            return
        settings = ctx.store.ensure_settings(guild.id)
        if not settings.activity_enabled:
            await _reply_error(
                interaction,
                "活動集計が無効です。`/sabanpu activity` で有効化してください。",
            )
            return
        length = days.value if days else 7
        today = datetime.now(get_timezone(settings.timezone)).date()
        current_end = today
        current_start = today - timedelta(days=length - 1)
        previous_end = current_start - timedelta(days=1)
        previous_start = previous_end - timedelta(days=length - 1)
        current = ctx.store.activity_report(
            guild.id, current_start, current_end
        )
        previous = ctx.store.activity_report(
            guild.id, previous_start, previous_end
        )
        top_channel_name = None
        if current.top_channel_id:
            channel = guild.get_channel(current.top_channel_id)
            top_channel_name = (
                channel.mention if channel else f"<#{current.top_channel_id}>"
            )
        await interaction.response.send_message(
            embed=report_embed(
                guild.name, current, previous, top_channel_name
            ),
            ephemeral=True,
        )

    # ------------------
    # プライバシー
    # ------------------
    @group.command(
        name="privacy", description="保存する情報を説明します"
    )
    async def privacy_command(interaction: discord.Interaction) -> None:
        """
        ------------------
        /sabanpu privacy
        ------------------
        """
        await interaction.response.send_message(
            embed=privacy_embed(), ephemeral=True
        )

    # ------------------
    # 自分の集計削除
    # ------------------
    @group.command(
        name="forget-me", description="自分の活動集計を削除します"
    )
    async def forget_me_command(
        interaction: discord.Interaction,
    ) -> None:
        """
        ------------------
        /sabanpu forget-me
        ------------------
        """
        guild = _guild(interaction)
        if guild is None:
            await _reply_error(
                interaction, "サーバー内で実行してください。"
            )
            return
        deleted = ctx.store.delete_user_activity(
            guild.id, interaction.user.id
        )
        await interaction.response.send_message(
            embed=build_embed(
                "🔒 削除しました",
                f"あなたの日別活動集計を {deleted} 件削除しました。",
                COLOR_READY,
            ),
            ephemeral=True,
        )

    tree.add_command(group)


# ------------------
# コマンドペイロード
# ------------------
def command_payloads(ctx: BotContext) -> list[dict[str, object]]:
    """
    ------------------
    同期ツール用の JSON 化可能な定義を返す
    ------------------
    """
    client = discord.Client(intents=discord.Intents.none())
    tree = app_commands.CommandTree(client)
    register_commands(tree, ctx)
    return [command.to_dict(tree) for command in tree.get_commands()]
