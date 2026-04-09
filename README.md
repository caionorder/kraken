# 🐙 Kraken

Otimizador de imagens local inspirado no [kraken.io](https://kraken.io). Compressão de alta qualidade com JPEG progressivo, otimização de PNG e conversão para WebP.

## Instalação

```bash
git clone git@github.com:caionorder/kraken.git
cd kraken
bash install.sh
```

## Uso

```bash
kraken foto.jpg                  # otimiza uma imagem
kraken ./fotos/                  # otimiza pasta inteira
kraken *.png --webp              # gera WebP extra
kraken img.jpg --quality 75      # qualidade customizada
kraken img.jpg --lossless        # sem perda de pixels
kraken img.jpg --in-place        # sobrescreve original
kraken -o ./saida/ ./fotos/      # diretório de saída customizado
kraken --check                   # verifica dependências
```

## Como funciona

| Formato | Ferramenta | Estratégia |
|---------|-----------|------------|
| JPEG | mozjpeg | `djpeg` → `cjpeg -progressive` (lossy) / `jpegtran -progressive` (lossless) |
| PNG | pngquant + oxipng | Redução lossy de paleta + tuning lossless de deflate |
| WebP | cwebp | Conversão com `--webp` flag |
| GIF/TIFF | Pillow | Fallback via Python |

### JPEG Progressivo

Todos os JPEGs são codificados como **progressivos** — o efeito blur-to-sharp que carrega a imagem em múltiplos passes, igual ao kraken.io.

## Dependências

- [mozjpeg](https://github.com/nicehash/mozjpeg) — compressor JPEG da Mozilla
- [pngquant](https://pngquant.org/) — compressor PNG lossy
- [oxipng](https://github.com/nicehash/oxipng) — otimizador PNG lossless
- [webp](https://developers.google.com/speed/webp) — conversor WebP do Google
- [Pillow](https://pillow.readthedocs.io/) — fallback para GIF/TIFF

## Desinstalação

```bash
bash uninstall.sh
```

## Licença

MIT
