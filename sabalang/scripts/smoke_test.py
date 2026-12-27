# 🧪 SabaLang版の動作確認（偽Discord、実接続なし）
"""核（検知・リマインダー・ボタン）と任意モジュールを一通り流す。

使い方:
    python sabalang/scripts/smoke_test.py

saba test（ダミー引数で全コマンドを流す）では届かない成功経路、
掲示板Botの成功検知、リマインダーの再通知間隔、ボタンの先送り・
記録、envモジュールの有効/無効をここで確認する。
"""

from __future__ import annotations

import pathlib
import sys
from datetime import datetime, timedelta, timezone

from sabalang import (
    FakeChannel,
    FakeDiscord,
    FakeGuild,
    FakeMember,
    FakeRole,
)

ROOT = pathlib.Path(__file__).resolve().parent.parent
SABA_FILE = ROOT / "sabanpu.saba"

# 📌 失敗件数
FAILURES: list[str] = []


# 🧪 結果テキストの取り出し
def result_text(result: object) -> str:
    """送信・返信・埋め込みの文字をまとめて返す。"""
    parts: list[str] = []
    for action in getattr(result, "actions", []) or []:
        if getattr(action, "text", ""):
            parts.append(str(action.text))
        payload = getattr(action, "payload", None) or {}
        if payload.get("content"):
            parts.append(str(payload["content"]))
        for embed in getattr(action, "embeds", []) or []:
            parts.append(str(embed.get("title", "")))
            parts.append(str(embed.get("description", "")))
    return "\n".join(parts)


# 🧪 期待文字列の確認
def expect(label: str, result: object, needle: str) -> None:
    """結果に期待文字列が含まれるか確認する。"""
    text = result_text(result)
    if needle in text:
        print(f"OK   {label}")
    else:
        FAILURES.append(label)
        print(f"NG   {label}: 「{needle}」がありません\n{text}\n---")


# 🧪 期待文字列が無いことの確認
def expect_absent(label: str, result: object, needle: str) -> None:
    """結果に期待文字列が含まれないか確認する。"""
    text = result_text(result)
    if needle not in text:
        print(f"OK   {label}")
    else:
        FAILURES.append(label)
        print(f"NG   {label}: 「{needle}」が出てしまいました\n{text}\n---")



# 🧪 直近リマインダーのメッセージIDを偽ボタン側へそろえる
def align_pending_message_id(fake: FakeDiscord, guild: FakeGuild) -> None:
    """実接続では一致する元メッセージIDを偽Discord用に合わせる。"""
    pending = fake.store.get("guild", guild.id, "pending_reminder")
    if pending:
        pending["message_id"] = "400000000000000001"
        fake.store.set(
            "guild", guild.id, "pending_reminder", pending)

# 🧪 本体
def main() -> int:
    """偽Discordでシナリオを流し、失敗があれば1を返す。"""
    bump_channel = FakeChannel(id="200000000000000001", name="bump")
    chat_channel = FakeChannel(id="200000000000000002", name="chat")
    welcome_channel = FakeChannel(
        id="200000000000000003", name="welcome")
    voice_channel = FakeChannel(
        id="200000000000000004", name="vc", type="voice")
    mention_role = FakeRole(
        id="600000000000000001", name="bump-team", mentionable=True)
    admin = FakeMember(
        id="100000000000000001", name="admin", display_name="管理者",
        permissions={"manage_guild"})
    disboard = FakeMember(
        id="302050872383242240", name="DISBOARD", bot=True)
    dissoku = FakeMember(
        id="761562078095867916", name="ディス速", bot=True)
    guild = FakeGuild(
        id="300000000000000001", name="テストサーバー",
        channels=[bump_channel, chat_channel, welcome_channel,
                  voice_channel],
        roles=[mention_role],
        members=[admin, disboard, dissoku])
    guild.sync()
    fake = FakeDiscord.from_file(
        SABA_FILE,
        clock=datetime(2026, 12, 27, 3, 0, tzinfo=timezone.utc),
        seed=1,
        environ={
            "TOPIC_MODULE_ENABLED": "on",
            "WELCOME_MODULE_ENABLED": "on",
            "ACTIVITY_MODULE_ENABLED": "on",
        })

    # ⚙️ 初期設定
    result = fake.run_command(
        "sabanpu setup",
        {"channel": bump_channel, "mention_role": mention_role,
         "timezone_name": "Asia/Tokyo", "thank_you": True},
        member=admin, guild=guild)
    expect("setup", result, "設定できました")

    # 🤖 DISBOARDの成功検知（お礼あり）
    result = fake.dispatch_message(
        "表示順位を上げました", author=disboard,
        channel=bump_channel, guild=guild)
    expect("detection disboard", result, "ありがとう")
    # 🤖 同じ成功メッセージの再処理は記録しない
    result = fake.dispatch_message(
        "表示順位を上げました", author=disboard,
        channel=bump_channel, guild=guild)
    expect_absent("detection dedupe", result, "ありがとう")
    # 🤖 失敗表現を含むものは記録しない
    result = fake.dispatch_message(
        "クールダウン中です。表示順位を上げました", author=dissoku,
        channel=bump_channel, guild=guild)
    expect_absent("detection failure phrase", result, "ありがとう")

    # 🧪 状態確認（DISBOARDは可能、ディス速は未記録）
    result = fake.run_command(
        "sabanpu status", {}, member=admin, guild=guild)
    expect("status ready", result, "今できます")
    expect("status unrecorded", result, "未記録")

    # 🔔 リマインダー初回（メンション付き）
    result = fake.dispatch_schedule("sabanpu_tick", guild=guild)
    expect("reminder first", result, "DISBOARD ができます")
    expect("reminder mention", result, "<@&600000000000000001>")
    expect("reminder next notice", result, "次回のお知らせは")

    # 🔔 30分あとでボタン
    # 💡 偽Discordのボタンは元メッセージIDを指定できないため、
    # 💡 実接続で一致するはずのIDへそろえてから押します
    align_pending_message_id(fake, guild)
    result = fake.dispatch_button(
        "sabanpu_snooze_30", member=admin,
        channel=bump_channel, guild=guild)
    expect("button snooze", result, "30分あとに")
    # 🔔 先送り中は再通知しない
    result = fake.dispatch_schedule("sabanpu_tick", guild=guild)
    expect_absent("reminder snoozed", result, "DISBOARD ができます")

    # 🔔 再通知間隔（60分）を過ぎたら2回目（メンションなし）
    fake.clock += timedelta(minutes=61)
    result = fake.dispatch_schedule("sabanpu_tick", guild=guild)
    expect("reminder second", result, "DISBOARD ができます")
    expect_absent(
        "reminder no mention", result, "<@&600000000000000001>")

    # 🔔 やったよボタンで手動記録
    align_pending_message_id(fake, guild)
    result = fake.dispatch_button(
        "sabanpu_done", member=admin,
        channel=bump_channel, guild=guild)
    expect("button done", result, "記録しました: DISBOARD")
    result = fake.run_command(
        "sabanpu status", {}, member=admin, guild=guild)
    expect("status after done", result, "あと2時間")

    # 💬 話題（モジュール有効）と1分クールダウン
    result = fake.run_command(
        "sabanpu topic", {"category": "雑談"},
        member=admin, guild=guild)
    expect("topic", result, "今日の話題")
    result = fake.run_command(
        "sabanpu topic", {}, member=admin, guild=guild)
    expect("topic cooldown", result, "1分に1回まで")

    # 💬 毎日の話題（設定時刻を過ぎた定期処理で投下）
    result = fake.run_command(
        "sabanpu topic-setup",
        {"enabled": True, "channel": chat_channel, "time": "13:00"},
        member=admin, guild=guild)
    expect("topic-setup", result, "毎日 13:00")
    result = fake.dispatch_schedule("sabanpu_tick", guild=guild)
    expect("daily topic", result, "今日の話題")

    # 👋 歓迎メッセージ
    result = fake.run_command(
        "sabanpu welcome-setup",
        {"enabled": True, "channel": welcome_channel},
        member=admin, guild=guild)
    expect("welcome-setup", result, "有効にしました")
    newcomer = FakeMember(
        id="100000000000000002", name="newcomer",
        display_name="新人")
    result = fake.dispatch_member_join(newcomer, guild=guild)
    expect("welcome join", result, "へようこそ")

    # 📈 活動集計とレポート、自分の集計削除
    result = fake.run_command(
        "sabanpu activity", {"enabled": True},
        member=admin, guild=guild)
    expect("activity enable", result, "有効にしました")
    for text in ("こんにちは", "今日もよろしく", "雑談です"):
        fake.dispatch_message(
            text, author=admin, channel=chat_channel, guild=guild)
    result = fake.run_command(
        "sabanpu report", {"days": 7}, member=admin, guild=guild)
    expect("report", result, "3件")
    result = fake.run_command(
        "sabanpu forget-me", {}, member=admin, guild=guild)
    expect("forget-me", result, "1 件削除しました")

    # 🧩 カスタムサービスの追加・無効化・削除
    result = fake.run_command(
        "sabanpu service-add",
        {"key": "example", "label": "Example",
         "bot_id": "123456789012345678", "command_label": "/up",
         "cooldown_minutes": 120,
         "success_keyword": "表示順位を上げました"},
        member=admin, guild=guild)
    expect("service-add", result, "追加しました")
    result = fake.run_command(
        "sabanpu service-toggle",
        {"service": "example", "enabled": False},
        member=admin, guild=guild)
    expect("service-toggle", result, "無効にしました")
    result = fake.run_command(
        "sabanpu record", {"service": "example"},
        member=admin, guild=guild)
    expect("record disabled", result, "見つからないか、無効です")
    result = fake.run_command(
        "sabanpu service-remove", {"service": "example"},
        member=admin, guild=guild)
    expect("service-remove", result, "削除しました")

    # 🌙 静かな時間帯の設定と解除
    result = fake.run_command(
        "sabanpu quiet", {"start": "23:00", "end": "07:00"},
        member=admin, guild=guild)
    expect("quiet set", result, "通知しません")
    result = fake.run_command(
        "sabanpu quiet", {}, member=admin, guild=guild)
    expect("quiet clear", result, "解除しました")

    # ⚙️ 再通知設定
    result = fake.run_command(
        "sabanpu reminder",
        {"repeat_minutes": 60, "max_count": 3},
        member=admin, guild=guild)
    expect("reminder settings", result, "最大3回まで")

    # 🔒 任意モジュールがenvで無効な配置
    disabled_fake = FakeDiscord.from_file(SABA_FILE, seed=1)
    result = disabled_fake.run_command(
        "sabanpu topic", {}, member=admin, guild=guild)
    expect("topic module off", result, "TOPIC_MODULE_ENABLED=on")
    result = disabled_fake.run_command(
        "sabanpu activity", {"enabled": True},
        member=admin, guild=guild)
    expect("activity module off", result, "ACTIVITY_MODULE_ENABLED=on")

    if FAILURES:
        print(f"失敗 {len(FAILURES)} 件: {', '.join(FAILURES)}")
        return 1
    print("smoke ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
