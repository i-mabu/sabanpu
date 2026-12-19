"""
------------------
最小限のロガー
------------------
外部依存なしで、時刻とレベル付きの行を標準エラーへ出します。
"""

# ------------------
# 取り込み
# ------------------
from __future__ import annotations

import sys
from datetime import datetime, timezone


# ------------------
# レベルの強さ
# ------------------
_LEVELS = {"debug": 10, "info": 20, "warn": 30, "error": 40}


# ------------------
# ロガー本体
# ------------------
class Logger:
    """
    ------------------
    レベルで間引く単純なロガー
    ------------------
    """

    # ------------------
    # 初期化
    # ------------------
    def __init__(self, level: str = "info") -> None:
        """
        ------------------
        出力レベルを保持する
        ------------------
        """
        self.level = level if level in _LEVELS else "info"

    # ------------------
    # レベル設定
    # ------------------
    def set_level(self, level: str) -> None:
        """
        ------------------
        出力レベルを変更する
        ------------------
        """
        if level in _LEVELS:
            self.level = level

    # ------------------
    # 出力本体
    # ------------------
    def _write(
        self, level: str, message: str, error: BaseException | None = None
    ) -> None:
        """
        ------------------
        条件を満たすときだけ1行出す
        ------------------
        """
        if _LEVELS[level] < _LEVELS[self.level]:
            return
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        suffix = f": {error!r}" if error is not None else ""
        print(
            f"{stamp} {level.upper()} {message}{suffix}",
            file=sys.stderr,
            flush=True,
        )

    # ------------------
    # デバッグ
    # ------------------
    def debug(self, message: str) -> None:
        """
        ------------------
        デバッグ行を出す
        ------------------
        """
        self._write("debug", message)

    # ------------------
    # 情報
    # ------------------
    def info(self, message: str) -> None:
        """
        ------------------
        情報行を出す
        ------------------
        """
        self._write("info", message)

    # ------------------
    # 警告
    # ------------------
    def warn(
        self, message: str, error: BaseException | None = None
    ) -> None:
        """
        ------------------
        警告行を出す
        ------------------
        """
        self._write("warn", message, error)

    # ------------------
    # エラー
    # ------------------
    def error(
        self, message: str, error: BaseException | None = None
    ) -> None:
        """
        ------------------
        エラー行を出す
        ------------------
        """
        self._write("error", message, error)


# ------------------
# 共通ロガー
# ------------------
logger = Logger()
