"""
------------------
掲示板 Bot の成功メッセージ検知
------------------
Bot ID と成功表現の両方が合うときだけ記録します。
自動 bump は行いません。
"""

# ------------------
# 取り込み
# ------------------
from __future__ import annotations

import re
from collections.abc import Iterable

from .domain import ServiceDefinition


# ------------------
# テキストの正規化
# ------------------
def normalize_text(text: str) -> str:
    """
    ------------------
    大文字小文字と空白の揺れを吸収する
    ------------------
    """
    return re.sub(r"\s+", "", text).lower()


# ------------------
# 埋め込み文字列の抽出
# ------------------
def extract_message_text(content: str, embeds: Iterable[object]) -> str:
    """
    ------------------
    本文と埋め込みの主要部を連結する
    ------------------
    """
    parts = [content or ""]
    for embed in embeds:
        for attribute in ("title", "description"):
            value = getattr(embed, attribute, None)
            if value:
                parts.append(str(value))
        author = getattr(embed, "author", None)
        author_name = getattr(author, "name", None)
        if author_name:
            parts.append(str(author_name))
        footer = getattr(embed, "footer", None)
        footer_text = getattr(footer, "text", None)
        if footer_text:
            parts.append(str(footer_text))
        for field in getattr(embed, "fields", ()) or ():
            name = getattr(field, "name", None)
            value = getattr(field, "value", None)
            if name:
                parts.append(str(name))
            if value:
                parts.append(str(value))
    return "\n".join(parts)


# ------------------
# 成功判定
# ------------------
def is_success_message(
    service: ServiceDefinition,
    text: str,
    command_name: str | None = None,
) -> bool:
    """
    ------------------
    失敗表現を先に除き、成功表現を確認する
    ------------------
    """
    normalized = normalize_text(text)
    if not normalized:
        return False
    for phrase in service.failure_phrases:
        if normalize_text(phrase) in normalized:
            return False
    for phrase in service.success_phrases:
        if normalize_text(phrase) in normalized:
            return True
    if command_name:
        normalized_command = command_name.strip().lower()
        if normalized_command in service.command_names:
            generic_success = (
                "ありがとう",
                "完了しました",
                "更新しました",
                "success",
                "done",
            )
            return any(
                normalize_text(phrase) in normalized
                for phrase in generic_success
            )
    return False
