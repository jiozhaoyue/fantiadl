#!/usr/bin/env bash
#
# Fantiadl Linux / macOS 一键全局安装与配置脚本
#

set -e

CYAN='\033[0;36m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

step() { echo -e "\n${CYAN}[Fantiadl Installer] $1${NC}"; }
success() { echo -e "${GREEN}[✓] $1${NC}"; }
warn() { echo -e "${YELLOW}[!] $1${NC}"; }
err() { echo -e "${RED}[✗] $1${NC}"; }

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

cd "$PROJECT_ROOT"

step "检测 Python 环境..."

PYTHON_BIN=""
for cmd in python3 python; do
    if command -v "$cmd" >/dev/null 2>&1; then
        PYTHON_BIN="$cmd"
        break
    fi
done

if [ -z "$PYTHON_BIN" ]; then
    err "未找到 Python 运行环境！请先安装 Python 3.8+："
    echo "  Debian/Ubuntu: sudo apt update && sudo apt install -y python3 python3-pip python3-venv"
    echo "  macOS (Homebrew): brew install python@3.12"
    echo "  Fedora: sudo dnf install -y python3 python3-pip"
    exit 1
fi

PY_VER="$("$PYTHON_BIN" --version 2>&1)"
success "检测到 Python: $PYTHON_BIN ($PY_VER)"

# 检查是否安装了 pipx
if command -v pipx >/dev/null 2>&1; then
    step "检测到 pipx，使用独立环境安装全局命令..."
    pipx install --editable . --force
    success "pipx 安装完成！"
else
    step "未检测到 pipx，配置独立虚拟环境并链接到 PATH..."
    TARGET_DIR="${HOME}/.local/share/fantiadl"
    BIN_DIR="${HOME}/.local/bin"
    mkdir -p "$TARGET_DIR" "$BIN_DIR"

    if [ ! -d "$TARGET_DIR/venv" ]; then
        step "创建专用虚拟环境: $TARGET_DIR/venv"
        "$PYTHON_BIN" -m venv "$TARGET_DIR/venv"
    fi

    step "安装/更新依赖与 fantiadl..."
    "$TARGET_DIR/venv/bin/pip" install --upgrade pip -q
    "$TARGET_DIR/venv/bin/pip" install -e . -q

    # 创建软链接到 ~/.local/bin
    ln -sf "$TARGET_DIR/venv/bin/fantiadl" "$BIN_DIR/fantiadl"
    chmod +x "$BIN_DIR/fantiadl"
    success "已链接 fantiadl 至 $BIN_DIR/fantiadl"

    # 检查 ~/.local/bin 是否在 PATH 中
    if [[ ":$PATH:" != *":$BIN_DIR:"* ]]; then
        warn "注意: $BIN_DIR 尚未包含在当前 PATH 环境变量中。"
        warn "请将以下内容添加到你的 ~/.bashrc 或 ~/.zshrc 中："
        echo -e "    export PATH=\"\$HOME/.local/bin:\$PATH\""
    fi
fi

step "验证安装..."
if command -v fantiadl >/dev/null 2>&1; then
    success "安装成功！全局命令可用: fantiadl ($(fantiadl --version 2>&1))"
else
    success "安装完成！如果你刚配置了 PATH，请执行 'source ~/.bashrc' 或重新打开终端。"
fi

echo -e "\n${CYAN}========================================================${NC}"
echo "使用示例:"
echo "  fantiadl --help"
echo "  fantiadl -c <YOUR_COOKIE> https://fantia.jp/posts/XXXX"
echo -e "${CYAN}========================================================${NC}\n"
