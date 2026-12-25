# 📜 更新履歴

更新履歴はこのファイルに記録します。Bot群は節目ごとにタグとReleaseを付けます。

## [Unreleased]

- Documentation: added English and Japanese READMEs (README.md / README.ja.md) and bilingual SECURITY / privacy / terms docs.

- CI: Python 3.12 単独から対応版マトリクス（3.12 / 3.13 / 3.14、`requires-python >=3.12` と整合）へ拡大し、テストが 0 件のときは失敗にするようにした。`actions/setup-python` を v7 へ更新。
- Release: 公開前にインストール＋テスト＋コンパイル確認を必須にした（タグ push でも省略不可、テスト 0 件も失敗）。

## v0.1.0（2026-12-24）

- 本番反映: 済み（本番で稼働中。このRelease作成自体は本番変更ではない）
- 実機確認: 本番稼働で確認済み（このタグ付けに伴う新規の実機確認は未実施）

現行の版表記 0.1.0 を初回タグとして付ける節目リリースです。

- 掲示板の bump / up 成功を自動検知し、次にできる時刻を記録してリマインダーを送る
- 話題投下・歓迎メッセージ・活動集計など、サーバーの活発化を無理のないペースで支える
- 自動 bump はせず、bump への報酬や個人別ランキングもしない設計
- 成果物はソースの自動添付のみ（配布用バイナリは含まない）
