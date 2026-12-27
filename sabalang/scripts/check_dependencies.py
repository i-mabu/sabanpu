# 📌 SabaLang版の依存ロック検査（ずれ・空回りをCIで止める）
"""sabalang-version.txt と requirements.lock.txt の一致を検査する。

使い方:
    python sabalang/scripts/check_dependencies.py
    python sabalang/scripts/check_dependencies.py --installed
"""

from __future__ import annotations

import argparse
import importlib.metadata
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
LOCK = ROOT / "requirements.lock.txt"
VERSION_FILE = ROOT / "sabalang-version.txt"
# 💡 ロックが空・極端に少ない場合は空回りとして失敗させる
MIN_LOCK_ENTRIES = 10
INSTALLED_IGNORED = {"pip", "setuptools", "wheel"}


# 📌 パッケージ名の正規化
def normalize(name: str) -> str:
    """パッケージ名を比較用にそろえる。"""
    return re.sub(r"[-_.]+", "-", name).lower()


# 📌 ロックの解析
def parse_lock(text: str) -> dict[str, str]:
    """各行が固定指定であることを確かめて辞書にする。"""
    entries: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        git_match = re.fullmatch(
            r"([A-Za-z0-9_.-]+)(?:\[[^\]]+\])? @ "
            r"git\+https://github\.com/i-mabu/sabalang\.git@"
            r"([0-9a-f]{40})", line)
        if git_match:
            entries[normalize(git_match.group(1))] = git_match.group(2)
            continue
        pin_match = re.fullmatch(
            r"([A-Za-z0-9_.-]+)==([^\s;]+)(?:\s*;.*)?", line)
        if not pin_match:
            raise SystemExit(f"固定でない依存指定があります: {line}")
        entries[normalize(pin_match.group(1))] = pin_match.group(2)
    if len(entries) < MIN_LOCK_ENTRIES:
        raise SystemExit(
            f"ロックの件数が少なすぎます: {len(entries)}件"
            f"（最低{MIN_LOCK_ENTRIES}件）")
    return entries


# 📌 本体の版の確認
def check_version(lock_text: str) -> str:
    """sabalang-version.txt とロックの注記が一致するか見る。"""
    version = VERSION_FILE.read_text(encoding="utf-8").strip()
    if not re.fullmatch(r"v\d+\.\d+\.\d+", version):
        raise SystemExit(f"sabalang-version.txt が不正です: {version}")
    if f"本体 {version} " not in lock_text:
        raise SystemExit(
            "sabalang-version.txt と requirements.lock.txt の"
            f"注記がずれています: {version}")
    return version


# 📌 導入済みの確認
def check_installed(lock: dict[str, str], version: str) -> None:
    """導入済みパッケージがロックどおりか確かめる。"""
    installed = {
        normalize(dist.metadata["Name"]): dist.version
        for dist in importlib.metadata.distributions()
        if dist.metadata["Name"]
    }
    expected = dict(lock)
    # 💡 本体はコミット固定のため、版表記で照合する
    expected["sabalang"] = version.removeprefix("v")
    for name, wanted in expected.items():
        if name in installed and installed[name] != wanted:
            raise SystemExit(
                f"導入済みがロックと違います: {name} "
                f"{installed[name]} != {wanted}")
    extra = sorted(
        name for name in installed
        if name not in expected and name not in INSTALLED_IGNORED)
    if extra:
        raise SystemExit(
            "ロックに無いパッケージが入っています: "
            + ", ".join(extra))


# 📌 入口
def main() -> int:
    """ロックを検査して結果を表示する。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--installed", action="store_true",
        help="導入済みパッケージとも一致を検査する")
    args = parser.parse_args()
    lock_text = LOCK.read_text(encoding="utf-8")
    lock = parse_lock(lock_text)
    version = check_version(lock_text)
    if "sabalang" not in lock:
        raise SystemExit("ロックに sabalang 本体がありません")
    if args.installed:
        check_installed(lock, version)
    print(f"sabalang dependencies ok: {version}, lock {len(lock)}件")
    return 0


if __name__ == "__main__":
    sys.exit(main())
