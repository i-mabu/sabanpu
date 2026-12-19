"""
------------------
成功メッセージ検知のテスト
------------------
"""

# ------------------
# 取り込み
# ------------------
from __future__ import annotations

import unittest
from types import SimpleNamespace

from sabanpu.detection import extract_message_text, is_success_message
from sabanpu.domain import BUILTIN_SERVICES


# ------------------
# 検知テスト
# ------------------
class DetectionTest(unittest.TestCase):
    """
    ------------------
    成功とクールダウン失敗の切り分け
    ------------------
    """

    # ------------------
    # DISBOARD 成功
    # ------------------
    def test_disboard_success(self) -> None:
        """
        ------------------
        日本語の成功表現を拾う
        ------------------
        """
        service = BUILTIN_SERVICES["disboard"]
        self.assertTrue(
            is_success_message(
                service,
                "表示順をアップしたよ 👍 ディスボードで確認してね",
                "bump",
            )
        )

    # ------------------
    # DISBOARD 失敗
    # ------------------
    def test_disboard_cooldown_is_not_success(self) -> None:
        """
        ------------------
        待機案内は成功にしない
        ------------------
        """
        service = BUILTIN_SERVICES["disboard"]
        self.assertFalse(
            is_success_message(
                service,
                "あと少し待ってください。クールダウン中です。",
                "bump",
            )
        )

    # ------------------
    # ディス速成功
    # ------------------
    def test_dissoku_success(self) -> None:
        """
        ------------------
        up の成功表現を拾う
        ------------------
        """
        service = BUILTIN_SERVICES["dissoku"]
        self.assertTrue(
            is_success_message(
                service, "まぶ鯖 をアップしたよ!", "up"
            )
        )

    # ------------------
    # DCafe 成功
    # ------------------
    def test_dcafe_success(self) -> None:
        """
        ------------------
        DCafe の成功表現を拾う
        ------------------
        """
        service = BUILTIN_SERVICES["dcafe"]
        self.assertTrue(
            is_success_message(
                service, "サーバーの表示順位を上げました！", "up"
            )
        )

    # ------------------
    # Dicoall 成功
    # ------------------
    def test_dicoall_success(self) -> None:
        """
        ------------------
        Dicoall の成功表現を拾う
        ------------------
        """
        service = BUILTIN_SERVICES["dicoall"]
        self.assertTrue(
            is_success_message(
                service,
                "サーバーがリストの最上段に更新されました！",
                "up",
            )
        )

    # ------------------
    # 埋め込み抽出
    # ------------------
    def test_extract_embed_text(self) -> None:
        """
        ------------------
        埋め込みの主要部を連結する
        ------------------
        """
        embed = SimpleNamespace(
            title="Bump",
            description="表示順位を上げました",
            author=SimpleNamespace(name="DISBOARD"),
            footer=SimpleNamespace(text="footer"),
            fields=[SimpleNamespace(name="次回", value="2時間後")],
        )
        text = extract_message_text("", [embed])
        self.assertIn("表示順位を上げました", text)
        self.assertIn("2時間後", text)


# ------------------
# 直接実行
# ------------------
if __name__ == "__main__":
    unittest.main()
