"""
------------------
話題選択のテスト
------------------
"""

# ------------------
# 取り込み
# ------------------
from __future__ import annotations

import random
import unittest

from sabanpu.topics import TOPICS, choose_topic


# ------------------
# 話題テスト
# ------------------
class TopicTest(unittest.TestCase):
    """
    ------------------
    カテゴリと重複回避
    ------------------
    """

    # ------------------
    # ID の一意性
    # ------------------
    def test_topic_ids_are_unique(self) -> None:
        """
        ------------------
        話題 ID が重なっていない
        ------------------
        """
        ids = [topic.topic_id for topic in TOPICS]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreaterEqual(len(ids), 60)

    # ------------------
    # 最近の話題を避ける
    # ------------------
    def test_recent_topics_are_avoided(self) -> None:
        """
        ------------------
        直近20件からは選ばない
        ------------------
        """
        recent = [topic.topic_id for topic in TOPICS[:20]]
        chosen = choose_topic(recent, rng=random.Random(1))
        self.assertNotIn(chosen.topic_id, recent)

    # ------------------
    # カテゴリ指定
    # ------------------
    def test_category_filter(self) -> None:
        """
        ------------------
        指定カテゴリだけから選ぶ
        ------------------
        """
        chosen = choose_topic([], category="二択", rng=random.Random(2))
        self.assertEqual(chosen.category, "二択")


# ------------------
# 直接実行
# ------------------
if __name__ == "__main__":
    unittest.main()
