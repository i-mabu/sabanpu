// ----------------------------------------------------------
// pm2 設定のテンプレート
// 使い方（リポジトリ直下で）:
// python3 -m venv .venv && .venv/bin/pip install .
// pm2 start deploy/ecosystem.config.cjs
// 秘密情報は .env のみに置き、このファイルには書かないこと。
// ----------------------------------------------------------
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..");

// ------------------
// .env の読み込み
// ------------------
function loadEnvFile(file) {
  const env = {};
  let text;
  try {
    text = fs.readFileSync(file, "utf8");
  } catch {
    return env;
  }
  for (const rawLine of text.split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith("#")) continue;
    const match = line.match(
      /^(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$/,
    );
    if (!match) continue;
    let value = match[2].trim();
    if (
      (value.startsWith('"') && value.endsWith('"')) ||
      (value.startsWith("'") && value.endsWith("'"))
    ) {
      value = value.slice(1, -1);
    }
    env[match[1]] = value;
  }
  return env;
}

module.exports = {
  apps: [
    {
      name: "sabanpu",
      script: path.join(root, ".venv", "bin", "sabanpu"),
      interpreter: "none",
      cwd: root,
      instances: 1,
      exec_mode: "fork",
      autorestart: true,
      watch: false,
      max_memory_restart: "200M",
      kill_timeout: 5000,
      env: {
        ...loadEnvFile(path.join(root, ".env")),
      },
    },
  ],
};
