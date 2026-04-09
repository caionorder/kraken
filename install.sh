#!/bin/bash
set -e

# ──────────────────────────────────────────────
#  Kraken — Instalador
#  Otimizador de imagens local (JPEG progressivo, PNG, WebP)
# ──────────────────────────────────────────────

BOLD="\033[1m"
GREEN="\033[92m"
RED="\033[91m"
CYAN="\033[96m"
YELLOW="\033[93m"
DIM="\033[2m"
RESET="\033[0m"

INSTALL_DIR="$HOME/.local/bin"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

echo ""
echo -e "${BOLD}${CYAN}  🐙 Kraken — Instalador${RESET}"
echo -e "${DIM}  Otimizador de imagens local estilo kraken.io${RESET}"
echo ""

# ── Detecta OS ──────────────────────────────
OS="$(uname -s)"
if [[ "$OS" != "Darwin" && "$OS" != "Linux" ]]; then
    echo -e "${RED}Sistema não suportado: $OS${RESET}"
    echo "Kraken suporta macOS e Linux."
    exit 1
fi

# ── Instala dependências do sistema ─────────
echo -e "${BOLD}[1/4] Instalando dependências do sistema...${RESET}"

if [[ "$OS" == "Darwin" ]]; then
    if ! command -v brew &>/dev/null; then
        echo -e "${RED}Homebrew não encontrado.${RESET}"
        echo "Instale em: https://brew.sh"
        exit 1
    fi

    DEPS=(mozjpeg pngquant oxipng webp)
    for dep in "${DEPS[@]}"; do
        if brew list "$dep" &>/dev/null; then
            echo -e "  ${GREEN}✓${RESET} $dep (já instalado)"
        else
            echo -e "  ${CYAN}→${RESET} Instalando $dep..."
            brew install "$dep" 2>&1 | tail -1
        fi
    done

elif [[ "$OS" == "Linux" ]]; then
    if command -v apt-get &>/dev/null; then
        echo -e "  ${CYAN}→${RESET} Instalando via apt..."
        sudo apt-get update -qq
        sudo apt-get install -y -qq mozjpeg pngquant oxipng webp 2>/dev/null || {
            echo -e "  ${YELLOW}⚠${RESET} Alguns pacotes podem não estar nos repos padrão."
            echo "  Instale manualmente: mozjpeg pngquant oxipng webp"
        }
    elif command -v dnf &>/dev/null; then
        echo -e "  ${CYAN}→${RESET} Instalando via dnf..."
        sudo dnf install -y mozjpeg pngquant oxipng libwebp-tools 2>/dev/null || {
            echo -e "  ${YELLOW}⚠${RESET} Alguns pacotes podem não estar disponíveis."
        }
    else
        echo -e "${YELLOW}Gerenciador de pacotes não reconhecido.${RESET}"
        echo "Instale manualmente: mozjpeg pngquant oxipng webp"
    fi
fi

# ── Instala Pillow ──────────────────────────
echo ""
echo -e "${BOLD}[2/4] Instalando dependência Python (Pillow)...${RESET}"

if python3 -c "import PIL" &>/dev/null; then
    echo -e "  ${GREEN}✓${RESET} Pillow (já instalado)"
else
    echo -e "  ${CYAN}→${RESET} Instalando Pillow..."
    pip3 install Pillow --quiet
    echo -e "  ${GREEN}✓${RESET} Pillow instalado"
fi

# ── Instala o comando kraken ────────────────
echo ""
echo -e "${BOLD}[3/4] Instalando comando 'kraken'...${RESET}"

mkdir -p "$INSTALL_DIR"

# Copia o script principal
cp "$SCRIPT_DIR/kraken.py" "$INSTALL_DIR/kraken.py"

# Cria o executável wrapper
cat > "$INSTALL_DIR/kraken" << 'WRAPPER'
#!/bin/bash
exec python3 "$(dirname "$0")/kraken.py" "$@"
WRAPPER

chmod +x "$INSTALL_DIR/kraken"
chmod +x "$INSTALL_DIR/kraken.py"

echo -e "  ${GREEN}✓${RESET} Instalado em $INSTALL_DIR/kraken"

# ── Verifica PATH ───────────────────────────
echo ""
echo -e "${BOLD}[4/4] Verificando PATH...${RESET}"

if echo "$PATH" | grep -q "$INSTALL_DIR"; then
    echo -e "  ${GREEN}✓${RESET} $INSTALL_DIR já está no PATH"
else
    SHELL_RC=""
    if [[ -f "$HOME/.zshrc" ]]; then
        SHELL_RC="$HOME/.zshrc"
    elif [[ -f "$HOME/.bashrc" ]]; then
        SHELL_RC="$HOME/.bashrc"
    elif [[ -f "$HOME/.bash_profile" ]]; then
        SHELL_RC="$HOME/.bash_profile"
    fi

    if [[ -n "$SHELL_RC" ]]; then
        if ! grep -q "$INSTALL_DIR" "$SHELL_RC" 2>/dev/null; then
            echo "export PATH=\"$INSTALL_DIR:\$PATH\"" >> "$SHELL_RC"
            echo -e "  ${GREEN}✓${RESET} PATH adicionado em $SHELL_RC"
        else
            echo -e "  ${GREEN}✓${RESET} PATH já configurado em $SHELL_RC"
        fi
    else
        echo -e "  ${YELLOW}⚠${RESET} Adicione manualmente ao seu shell:"
        echo "    export PATH=\"$INSTALL_DIR:\$PATH\""
    fi
fi

# ── Verificação final ──────────────────────
echo ""
echo -e "${BOLD}${GREEN}  ✓ Instalação concluída!${RESET}"
echo ""
echo -e "  Uso:"
echo -e "    ${CYAN}kraken foto.jpg${RESET}              # otimiza uma imagem"
echo -e "    ${CYAN}kraken ./fotos/${RESET}               # otimiza pasta inteira"
echo -e "    ${CYAN}kraken *.png --webp${RESET}           # gera WebP extra"
echo -e "    ${CYAN}kraken img.jpg --quality 75${RESET}   # qualidade customizada"
echo -e "    ${CYAN}kraken img.jpg --lossless${RESET}     # sem perda"
echo -e "    ${CYAN}kraken img.jpg --in-place${RESET}     # sobrescreve original"
echo -e "    ${CYAN}kraken --check${RESET}                # verifica dependências"
echo ""
echo -e "  ${DIM}Abra um novo terminal ou execute: source ~/.zshrc${RESET}"
echo ""
