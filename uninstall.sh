#!/bin/bash
set -e

BOLD="\033[1m"
GREEN="\033[92m"
CYAN="\033[96m"
DIM="\033[2m"
RESET="\033[0m"

INSTALL_DIR="$HOME/.local/bin"

echo ""
echo -e "${BOLD}${CYAN}  🐙 Kraken — Desinstalador${RESET}"
echo ""

rm -f "$INSTALL_DIR/kraken" "$INSTALL_DIR/kraken.py"

echo -e "  ${GREEN}✓${RESET} Removido $INSTALL_DIR/kraken"
echo -e "  ${GREEN}✓${RESET} Removido $INSTALL_DIR/kraken.py"
echo ""
echo -e "  ${DIM}As dependências do sistema (mozjpeg, pngquant, etc.) não foram removidas.${RESET}"
echo -e "  ${DIM}Para removê-las: brew uninstall mozjpeg pngquant oxipng webp${RESET}"
echo ""
