"""
------------------
スラッシュコマンド同期ツール
------------------
ゲートウェイへログインせず、REST API で全置換同期します。
"""

# ------------------
# 取り込み
# ------------------
from __future__ import annotations

import json
import sys
import tempfile
import urllib.error
import urllib.request

from .commands import command_payloads
from .config import AppConfig, ConfigError, get_config, require_config
from .context import BotContext
from .store import SabanpuStore


# ------------------
# API の起点
# ------------------
API_BASE = "https://discord.com/api/v10"


# ------------------
# REST エラー
# ------------------
class RestError(Exception):
    """
    ------------------
    REST 呼び出しの失敗
    ------------------
    """


# ------------------
# REST クライアント
# ------------------
class RestClient:
    """
    ------------------
    トークン付きで GET / PUT する
    ------------------
    """

    # ------------------
    # 初期化
    # ------------------
    def __init__(self, token: str) -> None:
        """
        ------------------
        トークンを保持する
        ------------------
        """
        self._token = token

    # ------------------
    # 呼び出し本体
    # ------------------
    def _request(
        self, method: str, route: str, body: object = None
    ) -> object:
        """
        ------------------
        JSON で送受信する
        ------------------
        """
        data = None
        headers = {
            "Authorization": f"Bot {self._token}",
            "User-Agent": "sabanpu (command sync tool)",
        }
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(
            API_BASE + route, data=data, headers=headers, method=method
        )
        try:
            with urllib.request.urlopen(request) as response:
                raw = response.read()
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", "replace")
            raise RestError(
                f"{method} {route} failed with HTTP {error.code}: {detail}"
            ) from error
        except urllib.error.URLError as error:
            raise RestError(f"{method} {route} failed: {error}") from error
        if not raw:
            return None
        return json.loads(raw.decode("utf-8"))

    # ------------------
    # 取得
    # ------------------
    def get(self, route: str) -> object:
        """
        ------------------
        GET する
        ------------------
        """
        return self._request("GET", route)

    # ------------------
    # 全置換
    # ------------------
    def put(self, route: str, body: object) -> object:
        """
        ------------------
        PUT で全置換する
        ------------------
        """
        return self._request("PUT", route, body)


# ------------------
# 同期先ルート
# ------------------
def _routes(config: AppConfig) -> list[str]:
    """
    ------------------
    ギルド指定があればギルド、無ければグローバル
    ------------------
    """
    if config.discord_guild_ids:
        return [
            f"/applications/{config.discord_application_id}"
            f"/guilds/{guild_id}/commands"
            for guild_id in config.discord_guild_ids
        ]
    return [f"/applications/{config.discord_application_id}/commands"]


# ------------------
# 同期処理
# ------------------
def sync_commands(rest: RestClient, config: AppConfig) -> int:
    """
    ------------------
    現在の一覧と望む一式を比べて上書き同期する
    ------------------
    """
    with tempfile.TemporaryDirectory() as temporary:
        store = SabanpuStore(temporary)
        try:
            desired = command_payloads(
                BotContext(config=config, store=store)
            )
        finally:
            store.close()
    desired_names = sorted(str(command["name"]) for command in desired)
    for route in _routes(config):
        before = rest.get(route)
        before_names = sorted(
            str(command["name"]) for command in before  # type: ignore[union-attr]
        )
        rest.put(route, desired)
        after = rest.get(route)
        after_names = sorted(
            str(command["name"]) for command in after  # type: ignore[union-attr]
        )
        if after_names != desired_names:
            print(
                "Overwrite sync verification failed. "
                f"Expected: {', '.join(desired_names)}. "
                f"Live: {', '.join(after_names)}.",
                file=sys.stderr,
            )
            return 1
        print(
            f"Synced {route}: {len(before_names)} -> {len(after_names)} "
            f"({', '.join(after_names)})"
        )
    return 0


# ------------------
# 入口
# ------------------
def main() -> int:
    """
    ------------------
    設定を確認して同期する
    ------------------
    """
    try:
        config = get_config()
        require_config(
            config, ("discord_token", "discord_application_id")
        )
    except ConfigError as error:
        print(str(error), file=sys.stderr)
        return 1
    rest = RestClient(config.discord_token)
    try:
        return sync_commands(rest, config)
    except RestError as error:
        print(str(error), file=sys.stderr)
        return 1


# ------------------
# 直接実行
# ------------------
if __name__ == "__main__":
    raise SystemExit(main())
