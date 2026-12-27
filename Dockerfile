# 📦 sabanpu（鯖ばんぷ）のコンテナイメージ（マルチステージ、非root実行）
# 🔐 秘密値はイメージへ焼かない。トークン等は実行時に env_file / 環境変数で渡す
# 📌 ベースは python:3.12-slim-bookworm を digest 固定する。更新時は digest を上げて再ビルドする
# 💡 依存は requirements.lock.txt を制約として固定する（CI と同じ導入方法）

# 🔨 ビルドステージ（venv へ本番依存と本体を入れる）
FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2 AS build
WORKDIR /app
RUN python3 -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
COPY pyproject.toml requirements.lock.txt README.md ./
COPY src ./src
RUN pip install --no-cache-dir . -c requirements.lock.txt

# 🚀 実行ステージ（venv だけ。tzdata はベースイメージ同梱分を使う）
FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2 AS runtime
ENV TZ=Asia/Tokyo PYTHONUNBUFFERED=1 PATH="/opt/venv/bin:$PATH"
WORKDIR /app
COPY --from=build /opt/venv /opt/venv
# 📁 データ置き場。実運用ではホストのデータディレクトリをここへ
# バインドマウントする（compose.example.yaml 参照）
RUN mkdir -p /app/data && chown nobody:nogroup /app/data
USER nobody
CMD ["sabanpu"]
