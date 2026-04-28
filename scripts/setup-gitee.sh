#!/usr/bin/env bash
set -euo pipefail

REPO_URL="${DRAMA_SCRIPT_CREATOR_REPO:-https://gitee.com/bolecodex/drama-script-creator.git}"
REPO_REF="${DRAMA_SCRIPT_CREATOR_REF:-main}"
INSTALL_ROOT="${DRAMA_SCRIPT_CREATOR_INSTALL_ROOT:-$HOME/.drama-script-creator}"
CODEX_HOME="${CODEX_HOME:-$HOME/.codex}"
SKILLS_DIR="${DRAMA_SCRIPT_CREATOR_SKILLS_DIR:-$CODEX_HOME/skills}"
BIN_DIR="${DRAMA_SCRIPT_CREATOR_BIN_DIR:-$HOME/.local/bin}"
REPO_DIR="$INSTALL_ROOT/repo"
VENV_DIR="$INSTALL_ROOT/.venv"

log() {
  printf '[drama-script-creator] %s\n' "$*"
}

need_cmd() {
  if ! command -v "$1" >/dev/null 2>&1; then
    printf '缺少命令：%s\n' "$1" >&2
    exit 1
  fi
}

need_cmd git
need_cmd python3

mkdir -p "$INSTALL_ROOT" "$SKILLS_DIR" "$BIN_DIR"

if [ -d "$REPO_DIR/.git" ]; then
  log "更新仓库：$REPO_DIR"
  git -C "$REPO_DIR" fetch --depth 1 origin "$REPO_REF"
  git -C "$REPO_DIR" checkout -f FETCH_HEAD
else
  rm -rf "$REPO_DIR"
  log "克隆仓库：$REPO_URL#$REPO_REF"
  git clone --depth 1 --branch "$REPO_REF" "$REPO_URL" "$REPO_DIR"
fi

log "创建 Python 虚拟环境：$VENV_DIR"
python3 -m venv "$VENV_DIR"
"$VENV_DIR/bin/python" -m pip install --upgrade pip setuptools wheel
"$VENV_DIR/bin/python" -m pip install -e "$REPO_DIR"

log "安装 ArkClaw/Codex Skill：$SKILLS_DIR/drama-script-creator"
rm -rf "$SKILLS_DIR/drama-script-creator"
cp -R "$REPO_DIR/skills/drama-script-creator" "$SKILLS_DIR/drama-script-creator"

ln -sf "$VENV_DIR/bin/drama" "$BIN_DIR/drama"

log "安装完成"
log "CLI: $BIN_DIR/drama"
log "Skill: $SKILLS_DIR/drama-script-creator"
log "如果 drama 不在 PATH，请执行：export PATH=\"$BIN_DIR:\$PATH\""
log "下一步：复制 .env.example 为 .env，填入 VOLC_ACCESSKEY / VOLC_SECRETKEY 后运行 drama config check"
