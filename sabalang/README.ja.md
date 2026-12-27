# 鯖ばんぷ.ᐟ.ᐟ SabaLang版

[English](README.md) | [日本語](README.ja.md)

Python版（`src/sabanpu/`）と並行保持する、SabaLang
（`sabalang-version.txt` の版へ固定）による置き換え候補です。
核は bump / up 成功の検知とリマインダー、設定コマンドで、
話題・歓迎・活動集計は任意モジュールとして同梱し、envフラグで
有効化します。自動 bump、bumpへの報酬、個人ランキングは
Python版と同じく行いません。

## 構成

- `sabanpu.saba` — 入口。検知、リマインダー、ボタン、定期処理、
  `/sabanpu` 配下17コマンド、store定義
- `parts/services.saba` — 組み込み掲示板4件の定義
  （DISBOARD 120分、ディス速 120分、DCafe 120分、Dicoall 60分。
  成功・失敗表現はPython版 `domain.py` と同じ）
- `parts/topics.saba` — 話題60件（Python版 `topics.py` と同じ）
- `scripts/migrate_from_python.py` — Python版DBからstoreへの変換
- `scripts/smoke_test.py` — 偽Discordでの成功経路の動作確認
- `scripts/check_dependencies.py` — 依存ロックの検査
- `requirements.lock.txt` / `sabalang-version.txt` — 依存の固定
- `.env.example` — 環境変数の見本（キー名のみ）

## 機能の対応

| Python版 | SabaLang版 |
|---|---|
| 成功検知（Bot ID＋成功表現、失敗表現を除外、埋め込み含む、編集追随、重複防止、🐟リアクション、お礼） | 同じ |
| リマインダー（複数まとめ、メンション初回のみ、再通知の間隔拡大・上限、静かな時間帯、やったよ/30分/1時間/止めるボタン） | 同じ |
| `/sabanpu` 17コマンド（help、setup、status、record、service-list/add/remove/toggle、quiet、reminder、topic、topic-setup、welcome-setup、activity、report、privacy、forget-me） | 同じ名前・同じ引数 |
| カスタムサービス（最大10件）、サービス無効化 | 同じ |
| 話題（手動60件・カテゴリ・1分クールダウン、毎日投下） | 任意モジュール `TOPIC_MODULE_ENABLED=on` のときだけ |
| 歓迎（`{user}` `{server}` `{count}` 置換） | 任意モジュール `WELCOME_MODULE_ENABLED=on` のときだけ |
| 活動集計（本文を保存しない件数集計、VC合計、週次レポート、report、forget-me） | 任意モジュール `ACTIVITY_MODULE_ENABLED=on` のときだけ |
| guild_settings などのSQLite表 | store項目（対応は変換スクリプト参照） |

任意モジュールは env が on のうえで、サーバー側の設定
（`topic-setup` / `welcome-setup` / `activity`）も有効なときだけ
動作します。env が off の間、関係コマンドは無効である旨を案内し、
記録も投下も行いません。既定はすべて off です。

## Python版との差異

- 特権intent（Message Content、Server Members）は宣言が固定で、
  開発者ポータル側の有効化が必須です。Python版のような
  `ENABLE_*_INTENT` による段階的な無効化はありません。
- 定期処理は1分ごとです（Python版は30秒ごと）。
  リマインダーは最大で約1分遅れる場合があります。
- 成功判定は成功表現の一致だけです。Python版が補助的に見る
  interaction のコマンド名は取得できません。
- リマインダーのボタンは直近のお知らせの対象へ作用します。
  古いお知らせのボタンは案内だけを返します。
- 個人に紐づく活動集計の保持は62日です（Python版は90日）。
  storeの辞書上限に収めるためで、レポートの前期間比較に必要な
  60日は確保しています。日別合計とbump回数は400日で同じです。
- bump回数はサーバーの日付ごとの集計です。直近7日表示と
  レポートの境界は日単位になります。
- 週次レポートの送信済みキーは月曜の日付です。変換時に
  Python版のISO週表記からそろえます。
- `setup` 時のチャンネル権限の事前確認はありません。
  送信に失敗した場合はログへ残ります。
- `status` は在籍している掲示板に加え、記録のある掲示板も
  表示します。

## セットアップ

```bash
cd sabalang
python3 -m venv .venv
.venv/bin/pip install -r requirements.lock.txt
cp .env.example .env
```

`.env` にトークンと、使う任意モジュールのフラグを入れます。
`saba` 自体は `.env` を読まないため、systemd の
`EnvironmentFile` かシェルで環境変数として渡します。

開発者ポータルで Message Content Intent と
Server Members Intent を有効化してください。招待時の権限は
Python版と同じで、チャンネルを見る、メッセージを送信、
埋め込みリンク、メッセージ履歴を読む、リアクションを付ける
（`85056`）が目安です。通知ロールは「誰でもこのロールに
メンションできる」を有効にするのがおすすめです。

コマンド同期と起動:

```bash
set -a; . ./.env; set +a
.venv/bin/saba sync sabanpu.saba
.venv/bin/saba run sabanpu.saba
```

store は既定で `sabanpu.saba` の隣の `sabanpu.store.db` です。
`SABA_STORE_PATH` または `--store` で変えられます。

## Python版からの移行

Python版を止めてから変換します。同時起動すると検知と通知が
二重になります。

```bash
# 1. Python版を止める（systemdの例）
systemctl stop sabanpu

# 2. 件数だけ確認する（書き込まない）
python3 sabalang/scripts/migrate_from_python.py \
  --from data/sabanpu.db --to sabalang/sabanpu.store.db --dry-run

# 3. 変換する（旧DBの退避コピーを作り、照合まで行う）
python3 sabalang/scripts/migrate_from_python.py \
  --from data/sabanpu.db --to sabalang/sabanpu.store.db
```

変換対象は、ギルド設定（通知先、メンションロール、
タイムゾーン、静かな時間帯、お礼、再通知、話題、歓迎、
活動集計、週次レポート）、カスタムサービス、無効化一覧、
bump状態、日別bump回数、処理済み成功メッセージ、話題履歴、
活動集計です。変換先に既存のstore値がある場合は止まります。
上書きする場合は `--overwrite` を付けてください。旧DBは
`data/sabanpu.db.pre-sabalang-<日時>.bak` へ退避され、
元のDBは変更されません。

変換後は、使う任意モジュールのenvフラグを on にしてください。
Python版で話題・歓迎・活動集計を使っていたサーバーでも、
envが off の間はその機能だけ止まります（設定自体は移ります）。

## 配置（systemd）

`deploy/sabanpu-sabalang.service` がテンプレートです。
`User` と `WorkingDirectory` を環境に合わせ、
`/etc/systemd/system/sabanpu-sabalang.service` へコピーして
有効化します。Python版の `sabanpu.service` と `Conflicts` で
競合させてあるため、両方を同時に起動できません。

再構築後の復元で配置する場合は、次の順序を守ってください。

1. リポジトリと旧DB（`data/sabanpu.db`）を復元する
2. `sabalang/` で venv を作り、ロックから導入する
3. `.env` を作り、トークンと任意モジュールのフラグを入れる
4. 開発者ポータルで特権intent2件が有効か確認する
5. Python版が止まっていることを確認し、DBを変換する
6. `saba sync sabanpu.saba` でコマンドを同期する
7. `sabanpu-sabalang` を有効化して起動し、ログを確認する
8. 実Discordで `/sabanpu status`、掲示板の成功検知、
   リマインダーとボタン、任意モジュールを目視確認する

戻す場合は `sabanpu-sabalang` を止めてから Python版を
起動します。SabaLang版で進んだbump状態はPython版へは
戻らないため、戻した直後は `/sabanpu record` で
必要に応じて記録し直してください。

## 開発

```bash
cd sabalang
.venv/bin/saba check sabanpu.saba
.venv/bin/saba test .
.venv/bin/python scripts/smoke_test.py
.venv/bin/python scripts/check_dependencies.py --installed
```

変換と棚卸しの一致は、リポジトリ直下の
`tests/test_sabalang_migration.py` でも確認します。
