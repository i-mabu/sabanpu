"""
------------------
会話のきっかけになる話題
------------------
答えやすさと、ROM 専でも眺めて楽しめることを優先します。
"""

# ------------------
# 取り込み
# ------------------
from __future__ import annotations

import random
from dataclasses import dataclass


# ------------------
# 話題の型
# ------------------
@dataclass(frozen=True)
class Topic:
    """
    ------------------
    話題1件
    ------------------
    """

    topic_id: str
    category: str
    text: str


# ------------------
# カテゴリ
# ------------------
TOPIC_CATEGORIES = ("雑談", "日常", "ゲーム", "創作", "二択", "週末")

# ------------------
# 話題一覧
# ------------------
TOPICS: tuple[Topic, ...] = (
    Topic("chat-01", "雑談", "最近、思わず人に話したくなった小さな出来事は？"),
    Topic("chat-02", "雑談", "子どもの頃に憧れていたもの、今も好き？"),
    Topic("chat-03", "雑談", "自分の部屋で一番気に入っている場所はどこ？"),
    Topic("chat-04", "雑談", "何度も見返してしまう動画や配信はある？"),
    Topic("chat-05", "雑談", "名前の響きだけで好きな地名は？"),
    Topic("chat-06", "雑談", "最近覚えた、ちょっと便利な言葉や言い回しは？"),
    Topic("chat-07", "雑談", "理想の休憩時間は、何分くらい・何をして過ごす？"),
    Topic("chat-08", "雑談", "推しの魅力を一言で言うなら？"),
    Topic("chat-09", "雑談", "雨の日に聴きたくなる曲は？"),
    Topic("chat-10", "雑談", "もしサーバーに新しい部屋を作るなら、どんな部屋がほしい？"),
    Topic("daily-01", "日常", "今日の飲み物は何だった？"),
    Topic("daily-02", "日常", "最近買ってよかったものは？"),
    Topic("daily-03", "日常", "朝の支度で一番時間がかかるのはどこ？"),
    Topic("daily-04", "日常", "冷蔵庫に常備していると安心するものは？"),
    Topic("daily-05", "日常", "散歩するなら、海・川・山・街のどこ？"),
    Topic("daily-06", "日常", "今日の空はどんな色だった？"),
    Topic("daily-07", "日常", "作業のお供に欠かせないものは？"),
    Topic("daily-08", "日常", "最近の小さな達成感を教えて。"),
    Topic("daily-09", "日常", "コンビニでつい手に取ってしまうものは？"),
    Topic("daily-10", "日常", "寝る前のルーティンはある？"),
    Topic("game-01", "ゲーム", "初めて夢中になったゲームは何？"),
    Topic("game-02", "ゲーム", "ゲームのBGMで一番耳に残っている曲は？"),
    Topic("game-03", "ゲーム", "協力プレイで一番好きな役割は？"),
    Topic("game-04", "ゲーム", "積みゲーの中で、次に始めたいのはどれ？"),
    Topic("game-05", "ゲーム", "ゲーム内の拠点や部屋づくり、こだわる派？"),
    Topic("game-06", "ゲーム", "NPCで忘れられないキャラクターは？"),
    Topic("game-07", "ゲーム", "難所を越えたときの思い出はある？"),
    Topic("game-08", "ゲーム", "みんなで遊ぶなら、協力・対戦・まったり探索のどれ？"),
    Topic("game-09", "ゲーム", "ゲームのスクリーンショット、撮る派？"),
    Topic("game-10", "ゲーム", "好きなゲームの世界に1日住めるなら、どこへ行く？"),
    Topic("creative-01", "創作", "最近、心に残った作品のワンシーンは？"),
    Topic("creative-02", "創作", "創作するとき、最初に決めるのは世界観・人物・結末のどれ？"),
    Topic("creative-03", "創作", "好きな色の組み合わせは？"),
    Topic("creative-04", "創作", "タイトルだけで気になった作品はある？"),
    Topic("creative-05", "創作", "自分の作品や推し作品の、ここを見てほしいポイントは？"),
    Topic("creative-06", "創作", "物語の舞台にするなら、どんな場所が好き？"),
    Topic("creative-07", "創作", "創作の息抜きにすることは？"),
    Topic("creative-08", "創作", "キャラクター名を考えるときのこだわりは？"),
    Topic("creative-09", "創作", "最近保存した画像やメモ、どんなものだった？"),
    Topic("creative-10", "創作", "短い一文で、今の気分を表すなら？"),
    Topic("choice-01", "二択", "朝型と夜型、どちらに近い？"),
    Topic("choice-02", "二択", "旅行するなら、予定ぎっしり派？その場の流れ派？"),
    Topic("choice-03", "二択", "甘いものと辛いもの、今の気分はどっち？"),
    Topic("choice-04", "二択", "テキストチャットとボイスチャット、入りやすいのはどっち？"),
    Topic("choice-05", "二択", "新しい趣味を始めるなら、道具から揃える派？まず試す派？"),
    Topic("choice-06", "二択", "映画は映画館派？おうち派？"),
    Topic("choice-07", "二択", "作業は静かな場所派？少し音がある場所派？"),
    Topic("choice-08", "二択", "季節は春・夏・秋・冬、どれが一番好き？"),
    Topic("choice-09", "二択", "ゲームは物語重視派？自由度重視派？"),
    Topic("choice-10", "二択", "休日は外に出たい派？家でゆっくり派？"),
    Topic("weekend-01", "週末", "今週末、ひとつだけ楽しみにしていることは？"),
    Topic("weekend-02", "週末", "休日に作ってみたい料理や飲み物は？"),
    Topic("weekend-03", "週末", "近所で見つけた、ちょっと良い場所はある？"),
    Topic("weekend-04", "週末", "週末のVCでやってみたいことは？"),
    Topic("weekend-05", "週末", "今週の自分に一言かけるなら？"),
    Topic("weekend-06", "週末", "来週までに終わらせたい小さなことは？"),
    Topic("weekend-07", "週末", "休日の朝ごはん、理想は何？"),
    Topic("weekend-08", "週末", "最近の週末で一番ゆっくりできた時間は？"),
    Topic("weekend-09", "週末", "天気がよければ行きたい場所は？"),
    Topic("weekend-10", "週末", "今週見つけた、おすすめの曲・動画・作品は？"),
)


# ------------------
# 話題の選択
# ------------------
def choose_topic(
    recent_ids: list[str],
    category: str | None = None,
    rng: random.Random | None = None,
) -> Topic:
    """
    ------------------
    最近使ったものを避けて1件選ぶ
    ------------------
    """
    candidates = [
        topic
        for topic in TOPICS
        if category is None or topic.category == category
    ]
    if not candidates:
        candidates = list(TOPICS)
    recent = set(recent_ids[:20])
    fresh = [topic for topic in candidates if topic.topic_id not in recent]
    pool = fresh or candidates
    chooser = rng or random.SystemRandom()
    return chooser.choice(pool)
