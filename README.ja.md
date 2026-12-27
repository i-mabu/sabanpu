# 鯖ばんぷ.ᐟ.ᐟ

[English](README.md) | [日本語](README.ja.md)

![鯖ばんぷ.ᐟ.ᐟ のアイコン](assets/icon.webp)

読みは **さばんぷ** です。

Discord サーバーの活発化を支援する Bot です。掲示板の bump / up を忘れにくくするだけでなく、会話のきっかけ、歓迎、活動の振り返りまでを、無理のないペースで支えます。

## できること

- DISBOARD（`/bump`）・ディス速（`/up`）・DCafe（`/up`）・Dicoall（`/up`）の成功を自動検知し、次にできる時刻を記録
- 次回可能時刻に、通知チャンネルと任意のロールへリマインダー（複数掲示板分は1通にまとめ、メンションは初回だけ。再通知は間隔を広げながら最大3回。いつから可能かと次回のお知らせまでの目安、最後のお知らせであることも表示）
- 「30分あとで」「1時間あとで」「今回は止める」ボタン
- 夜間など、通知しない時間帯の設定
- 再通知の間隔と上限の設定
- 別の掲示板 Bot をカスタムサービスとして追加
- `/sabanpu topic` で会話のきっかけを出す
- 毎日の話題投下
- 新規参加者への歓迎メッセージ
- メッセージ本文を保存しない活動集計
- 管理者向け活動レポートと、月曜の週次レポート
- 自分の活動集計を削除する `/sabanpu forget-me`

## 安全方針

- 自動 bump はしません。bump / up は人が実行します。
- bump した人への報酬、個人別ランキング、強制はしません。
- 活動集計は管理者が有効化した場合だけ行います。
- メッセージ本文は保存しません。
- 個人に紐づく日別活動集計は90日で整理します。
- 特権インテントは opt-in です。

DISBOARD のガイドラインでは、Bot やスクリプトによる自動 bump と、報酬を餌にした bump の依頼が禁止されています。鯖ばんぷ.ᐟ.ᐟ は、成功の記録と次回時刻のお知らせだけを行います。

## 必要なもの

- Python 3.12 以上
- discord.py 2.4 以上
- Discord Developer Portal で作成した Bot アプリケーション

## セットアップ

```bash
python3 -m venv .venv
.venv/bin/pip install .
cp .env.example .env
```

`.env` に Bot トークンとアプリケーション ID を入れます。

```dotenv
DISCORD_TOKEN=...
DISCORD_APPLICATION_ID=...
ENABLE_MESSAGE_CONTENT_INTENT=true
ENABLE_GUILD_MEMBERS_INTENT=true
```

自動検知を使う場合は、Discord Developer Portal の Bot 設定でも次を有効化してください。

- Message Content Intent: 掲示板Botの成功メッセージ検知に必要
- Server Members Intent: 歓迎メッセージと参加数記録に必要

スラッシュコマンドを同期します。開発中は `.env` の `DISCORD_GUILD_IDS` にテストサーバー ID を入れると反映が速くなります。

```bash
.venv/bin/sabanpu-sync-commands
.venv/bin/sabanpu
```

Bot の招待 URL は、アプリケーション ID を置き換えて使います。

```text
https://discord.com/oauth2/authorize?client_id=YOUR_APPLICATION_ID&permissions=85056&scope=bot%20applications.commands
```

権限 `85056` には、チャンネルを見る、メッセージを送信、埋め込みリンク、メッセージ履歴を読む、リアクションを付ける、が含まれます。

通知ロールをメンションする場合は、そのロールの「誰でもこのロールにメンションできる」を有効にするのがおすすめです。Bot に「@everyone、@here、全てのロールにメンション」権限を渡す必要はありません。

## 最初の設定

サーバー管理者が実行します。

```text
/sabanpu setup channel:#bump mention_role:@ばんぷ係
```

任意で、夜間通知を止めます。

```text
/sabanpu quiet start:23:00 end:07:00
```

毎日の話題を出す場合:

```text
/sabanpu topic-setup enabled:true channel:#雑談 time:20:00
```

歓迎メッセージを使う場合:

```text
/sabanpu welcome-setup enabled:true channel:#ようこそ
```

活動集計と週次レポートを使う場合:

```text
/sabanpu activity enabled:true weekly_report:true report_time:09:00
```

## コマンド

### みんな向け

- `/sabanpu help` 使い方
- `/sabanpu status` 次に bump / up できる時刻
- `/sabanpu topic` 会話のきっかけ
- `/sabanpu privacy` 保存する情報
- `/sabanpu forget-me` 自分の活動集計を削除

### 管理者向け

- `/sabanpu setup` 通知先、メンションロール、タイムゾーン、お礼メッセージ
- `/sabanpu record` 成功を手動記録
- `/sabanpu service-list` 掲示板サービス一覧
- `/sabanpu service-add` 別の掲示板 Bot を追加
- `/sabanpu service-remove` 追加したサービスを削除
- `/sabanpu service-toggle` サービスの有効・無効
- `/sabanpu quiet` 通知しない時間帯
- `/sabanpu reminder` 再通知の間隔と上限
- `/sabanpu topic-setup` 毎日の話題投下
- `/sabanpu welcome-setup` 歓迎メッセージ
- `/sabanpu activity` 活動集計と週次レポート
- `/sabanpu report` 活動レポート

## カスタムサービス

組み込みの4サービス以外も、成功メッセージを出す Bot であれば追加できます。

```text
/sabanpu service-add key:example label:Example bot_id:123456789012345678 command_label:/up cooldown_minutes:120 success_keyword:表示順位を上げました
```

Bot ID は、開発者モードを有効にした Discord で対象 Bot を右クリックし、「ユーザーIDをコピー」から確認できます。

## データ

既定では `data/sabanpu.db` に SQLite で保存します。

保存するのは、サーバー設定、bump / up の成功時刻と次回可能時刻、話題の使用履歴、活動集計です。bump 実行者の個人別回数は保存しません。

## 配備

- systemd: `deploy/sabanpu.service`
- pm2: `deploy/ecosystem.config.cjs`

どちらも1インスタンスだけを動かしてください。複数インスタンスで同じ DB と通知を共有する構成には対応していません。

## SabaLang版

`sabalang/` にSabaLang版（置き換え候補）を並行保持しています。核は検知・リマインダー・設定コマンドで、話題・歓迎・活動集計はenvフラグ（既定off）の任意モジュールです。Python版DBからの変換、配置手順、Python版との差異は [sabalang/README.ja.md](sabalang/README.ja.md) を参照してください。Python版とSabaLang版を同時に起動しないでください（通知が二重になります）。

## 開発

```bash
python3 -m venv .venv
.venv/bin/pip install .
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v
```

## ロードマップ候補

- サーバーごとの話題追加
- イベント・募集の開始前リマインダー
- 新規参加者向けの自己紹介テンプレート
- 掲示板ごとの成功メッセージ判定の拡充
- 管理画面

## ライセンス

[MIT License](LICENSE) です。脆弱性の報告は [SECURITY.ja.md](SECURITY.ja.md)、プライバシーは [docs/privacy.ja.md](docs/privacy.ja.md)、利用規約は [docs/terms.ja.md](docs/terms.ja.md) を参照してください。
