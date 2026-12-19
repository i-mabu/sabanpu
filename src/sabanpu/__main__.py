"""
------------------
起動入口
------------------
python -m sabanpu と sabanpu コマンドの入口です。
"""

# ------------------
# 取り込み
# ------------------
from .client import main


# ------------------
# 直接実行
# ------------------
if __name__ == "__main__":
    raise SystemExit(main())
