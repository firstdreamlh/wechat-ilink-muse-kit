#!/usr/bin/env bash
# install.sh — 一键自检 / 常驻服务安装（wechat-ilink-muse-bridge）
#
#   bash install.sh           自检 + 准备数据目录 + 预检（默认，不改登录态）
#   bash install.sh --check   只做检查，不装依赖
#   bash install.sh --no-deps 检查，并跳过 pip 安装
#   bash install.sh --service [--user]  复制 systemd 单元并（sudo）安装
#
# 登录与绑定不在本脚本里：那两步要人扫码，见 AGENTS.zh.md 第 2、3 节。
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA_DIR="${ILINK_DATA_DIR:-$HERE/data}"
MODE="check"
DEPS=1
SERVICE_USER=""

for arg in "$@"; do
  case "$arg" in
    --check)   MODE="check" ;;
    --deps)    MODE="deps" ;;
    --no-deps) DEPS=0 ;;
    --service) MODE="service" ;;
    --user)    SERVICE_USER="--user" ;;
    -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
    *) echo "未知参数: $arg（--help 看用法）" >&2; exit 2 ;;
  esac
done

say()  { printf '%s\n' "$*"; }
ok()   { printf 'PASS %s\n' "$*"; }
bad()  { printf 'FAIL %s\n' "$*"; }
warn() { printf 'WARN %s\n' "$*"; }

say "== wechat-ilink-muse-bridge install.sh =="
say "目录: $HERE"
say "数据目录: $DATA_DIR"

# 1. Python
if ! command -v python3 >/dev/null 2>&1; then
  bad "找不到 python3（需要 3.10+）"; exit 1
fi
PY_VER="$(python3 -c 'import sys;print(".".join(map(str,sys.version_info[:3])))')"
if python3 -c 'import sys;raise SystemExit(0 if sys.version_info>=(3,10) else 1)'; then
  ok "python3 $PY_VER"
else
  bad "python3 $PY_VER < 3.10"; exit 1
fi

# 2. 数据目录（session.json 落这里，权限收紧）
mkdir -p "$DATA_DIR" "$DATA_DIR/media"
chmod 700 "$DATA_DIR" 2>/dev/null || warn "无法 chmod 700 $DATA_DIR（非致命）"
ok "数据目录可写"

# 3. 依赖
if [ "$DEPS" = "1" ] && [ "$MODE" != "check" ]; then
  if python3 -c 'import cryptography' >/dev/null 2>&1; then
    ok "cryptography 已就绪"
  else
    say "-- 安装依赖 cryptography（仅媒体收发需要）"
    python3 -m pip install --quiet -r "$HERE/requirements.txt" \
      || warn "pip 安装失败：纯文字仍可运行，媒体收发不可用"
  fi
else
  if python3 -c 'import cryptography' >/dev/null 2>&1; then
    ok "cryptography 已就绪"
  else
    warn "cryptography 缺失：仅影响图片/文件/视频，文字不受影响"
  fi
fi

# 4. 协议层预检（网络 + 目录 + python）
say "-- ilink.py preflight"
set +e
ILINK_DATA_DIR="$DATA_DIR" python3 "$HERE/ilink.py" preflight
PF=$?
set -e
if [ $PF -eq 0 ]; then ok "preflight"; else bad "preflight 未通过（见上）"; fi

# 5. 服务安装
if [ "$MODE" = "service" ]; then
  unit_src="$HERE/deploy/ilink-bot.service"
  unit_dst_dir="/etc/systemd/system"
  env_file="$HOME/.config/ilink-bot.env"
  if [ "$SERVICE_USER" = "--user" ]; then
    unit_dst_dir="$HOME/.config/systemd/user"
    mkdir -p "$unit_dst_dir"
  fi
  mkdir -p "$(dirname "$env_file")"
  if [ ! -f "$env_file" ]; then
    cat > "$env_file" <<'ENV'
# ilink-bot 运行参数（chmod 600）
# 大脑：任意 OpenAI 兼容接口
LLM_BASE_URL=https://api.openai.com/v1
LLM_API_KEY=
LLM_MODEL=gpt-4o-mini
# 可选
# LLM_SYSTEM_PROMPT=你是主人的微信助理，回答简短。
ENV
    chmod 600 "$env_file"
    say "已生成 $env_file，记得填 LLM_API_KEY"
  fi
  sed -e "s|__HERE__|$HERE|g" \
      -e "s|__DATA_DIR__|$DATA_DIR|g" \
      -e "s|__ENV_FILE__|$env_file|g" \
      -e "s|__USER__|$(id -un)|g" \
      "$unit_src" > /tmp/ilink-bot.service
  if [ "$SERVICE_USER" = "--user" ]; then
    install -m 644 /tmp/ilink-bot.service "$unit_dst_dir/ilink-bot.service"
    systemctl --user daemon-reload
    systemctl --user enable --now ilink-bot.service
  else
    if command -v sudo >/dev/null 2>&1; then
      sudo install -m 644 /tmp/ilink-bot.service "$unit_dst_dir/ilink-bot.service"
      sudo systemctl daemon-reload
      sudo systemctl enable --now ilink-bot.service
    else
      warn "没有 sudo：单元已写到 /tmp/ilink-bot.service，请手动安装"
    fi
  fi
  ok "systemd 单元已安装（launch 前先填好 $env_file）"
fi

say ""
say "下一步（顺序别反）："
if [ ! -f "$DATA_DIR/session.json" ]; then
  say "  1) python3 ilink.py qrcode      # 把二维码图片发给主人扫"
  say "  2) python3 ilink.py login <id>"
  say "  3) python3 ilink.py bind        # 告诉主人 10 分钟内发一条微信"
else
  say "  已完成登录（$DATA_DIR/session.json 存在）"
fi
say "  4) 驱动：hook（examples/muse-hook/）或 systemd（deploy/）"
say "  5) python3 ilink.py health && python3 ilink.py smoke-test"

if [ $PF -ne 0 ]; then exit 1; fi
say "INSTALL_CHECK_OK"
