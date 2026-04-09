#!/usr/bin/env python3
"""
image-optimizer.py — Otimizador de imagens local estilo kraken.io

Instalação das dependências:
    brew install mozjpeg pngquant oxipng webp
    pip3 install Pillow

Uso:
    python3 image-optimizer.py imagem.jpg
    python3 image-optimizer.py ./fotos/
    python3 image-optimizer.py *.png --quality 85
    python3 image-optimizer.py img.jpg --lossless
    python3 image-optimizer.py img.jpg --webp
    python3 image-optimizer.py img.jpg --in-place
"""

from __future__ import annotations

import argparse
import glob
import io
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

# ---------------------------------------------------------------------------
# ANSI colors
# ---------------------------------------------------------------------------

class C:
    RESET   = "\033[0m"
    BOLD    = "\033[1m"
    RED     = "\033[91m"
    GREEN   = "\033[92m"
    YELLOW  = "\033[93m"
    BLUE    = "\033[94m"
    CYAN    = "\033[96m"
    MAGENTA = "\033[95m"
    WHITE   = "\033[97m"
    DIM     = "\033[2m"

def c(color: str, text: str) -> str:
    return f"{color}{text}{C.RESET}"

# ---------------------------------------------------------------------------
# Tool paths
# ---------------------------------------------------------------------------

MOZJPEG_DIRS = [
    "/opt/homebrew/opt/mozjpeg/bin",   # Apple Silicon
    "/usr/local/opt/mozjpeg/bin",      # Intel
]

def _find_binary(name: str, extra_dirs: list[str] | None = None) -> Optional[str]:
    """Retorna o caminho absoluto de um binário ou None se não encontrado."""
    for d in (extra_dirs or []):
        candidate = Path(d) / name
        if candidate.exists():
            return str(candidate)
    return shutil.which(name)

def resolve_tools() -> dict[str, Optional[str]]:
    return {
        "cjpeg":    _find_binary("cjpeg", MOZJPEG_DIRS),
        "djpeg":    _find_binary("djpeg", MOZJPEG_DIRS),
        "jpegtran": _find_binary("jpegtran", MOZJPEG_DIRS),
        "pngquant": _find_binary("pngquant"),
        "oxipng":   _find_binary("oxipng"),
        "cwebp":    _find_binary("cwebp"),
    }

# ---------------------------------------------------------------------------
# Dependency check
# ---------------------------------------------------------------------------

def check_dependencies(tools: dict[str, Optional[str]], need_webp: bool) -> bool:
    required = ["cjpeg", "pngquant", "oxipng"]
    if need_webp:
        required.append("cwebp")

    missing: list[str] = [t for t in required if not tools.get(t)]
    if not missing:
        return True

    print(c(C.RED, "\nDependencias ausentes:"))
    for m in missing:
        print(f"  {c(C.YELLOW, m)}")
    print(c(C.CYAN, "\nInstale com:"))
    print("  brew install mozjpeg pngquant oxipng webp")
    print("  pip3 install Pillow\n")
    return False

# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

SUPPORTED = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".tiff", ".tif"}

@dataclass
class Result:
    path_in:  Path
    path_out: Path
    size_in:  int
    size_out: int
    skipped:  bool = False
    error:    str  = ""

    @property
    def saved_bytes(self) -> int:
        return self.size_in - self.size_out

    @property
    def saved_pct(self) -> float:
        if self.size_in == 0:
            return 0.0
        return self.saved_bytes / self.size_in * 100

@dataclass
class Summary:
    results: list[Result] = field(default_factory=list)

    @property
    def total_in(self) -> int:
        return sum(r.size_in for r in self.results if not r.skipped and not r.error)

    @property
    def total_out(self) -> int:
        return sum(r.size_out for r in self.results if not r.skipped and not r.error)

    @property
    def total_saved(self) -> int:
        return self.total_in - self.total_out

    @property
    def total_pct(self) -> float:
        if self.total_in == 0:
            return 0.0
        return self.total_saved / self.total_in * 100

# ---------------------------------------------------------------------------
# Utility helpers
# ---------------------------------------------------------------------------

def fmt_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if abs(n) < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024  # type: ignore[assignment]
    return f"{n:.1f} TB"

def run(cmd: list[str], stdin: bytes | None = None) -> bytes:
    """Executa um subprocesso e retorna stdout. Lança RuntimeError em caso de falha."""
    result = subprocess.run(
        cmd,
        input=stdin,
        capture_output=True,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.decode(errors="replace").strip())
    return result.stdout

# ---------------------------------------------------------------------------
# JPEG optimization (mozjpeg)
# ---------------------------------------------------------------------------

def _has_pillow() -> bool:
    try:
        import PIL  # noqa: F401
        return True
    except ImportError:
        return False

def optimize_jpeg(
    src: Path,
    dst: Path,
    tools: dict[str, Optional[str]],
    quality: int,
    lossless: bool,
) -> None:
    """
    Otimiza JPEG usando mozjpeg com saída progressiva obrigatória.

    Estratégia:
      - Lossless: jpegtran -progressive -optimize (sem recompressão de pixels)
      - Lossy:    djpeg → cjpeg -progressive -quality Q (recodifica via mozjpeg)
    """
    if lossless:
        jpegtran = tools["jpegtran"]
        if not jpegtran:
            raise RuntimeError("jpegtran (mozjpeg) nao encontrado")
        data = run([jpegtran, "-progressive", "-optimize", "-copy", "all", str(src)])
    else:
        djpeg = tools["djpeg"]
        cjpeg = tools["cjpeg"]
        if not djpeg or not cjpeg:
            raise RuntimeError("djpeg / cjpeg (mozjpeg) nao encontrados")

        # djpeg decodifica para BMP em memória; cjpeg re-encoda
        bmp_data = run([djpeg, "-bmp", str(src)])
        data = run(
            [
                cjpeg,
                "-progressive",
                "-quality", str(quality),
                "-optimize",
            ],
            stdin=bmp_data,
        )

    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(data)

# ---------------------------------------------------------------------------
# PNG optimization (pngquant + oxipng)
# ---------------------------------------------------------------------------

def optimize_png(
    src: Path,
    dst: Path,
    tools: dict[str, Optional[str]],
    quality: int,
    lossless: bool,
) -> None:
    """
    Otimiza PNG com dois passes:
      1. pngquant (lossy palette reduction) — ignorado em modo lossless
      2. oxipng  (lossless deflate tuning)
    """
    pngquant = tools["pngquant"]
    oxipng   = tools["oxipng"]

    if not oxipng:
        raise RuntimeError("oxipng nao encontrado")

    src_data = src.read_bytes()

    if not lossless and pngquant:
        q_low  = max(0, quality - 15)
        q_high = quality
        try:
            src_data = run(
                [
                    pngquant,
                    "--quality", f"{q_low}-{q_high}",
                    "--speed",  "1",
                    "--force",
                    "-",        # stdin
                    "--output", "-",  # stdout
                ],
                stdin=src_data,
            )
        except RuntimeError:
            # pngquant retorna exit 99 se qualidade mínima não atingida; usa original
            pass

    # oxipng lê/escreve arquivo; usa tempfile para não modificar src
    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        tmp_path = Path(tmp.name)
        tmp_path.write_bytes(src_data)

    try:
        run([oxipng, "-o", "3", "--strip", "safe", str(tmp_path)])
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(tmp_path, dst)
    finally:
        tmp_path.unlink(missing_ok=True)

# ---------------------------------------------------------------------------
# GIF / TIFF fallback via Pillow
# ---------------------------------------------------------------------------

def optimize_generic(
    src: Path,
    dst: Path,
    quality: int,
    lossless: bool,
) -> None:
    """Fallback para formatos não cobertos por ferramentas nativas (GIF, TIFF)."""
    if not _has_pillow():
        raise RuntimeError(
            "Pillow nao instalado. Execute: pip3 install Pillow"
        )
    from PIL import Image  # type: ignore

    dst.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as img:
        save_kwargs: dict = {"optimize": True}
        if not lossless:
            save_kwargs["quality"] = quality
        img.save(dst, **save_kwargs)

# ---------------------------------------------------------------------------
# WebP conversion
# ---------------------------------------------------------------------------

def convert_webp(
    src: Path,
    dst_dir: Path,
    tools: dict[str, Optional[str]],
    quality: int,
    lossless: bool,
) -> Optional[Result]:
    """Converte imagem para WebP usando cwebp. Retorna Result ou None se falhar."""
    cwebp = tools["cwebp"]
    if not cwebp:
        print(c(C.YELLOW, "  [aviso] cwebp nao encontrado, pulando WebP"))
        return None

    webp_path = dst_dir / (src.stem + ".webp")
    size_in   = src.stat().st_size

    cmd = [cwebp, "-quiet"]
    if lossless:
        cmd += ["-lossless"]
    else:
        cmd += ["-q", str(quality)]
    cmd += [str(src), "-o", str(webp_path)]

    try:
        run(cmd)
        return Result(
            path_in=src,
            path_out=webp_path,
            size_in=size_in,
            size_out=webp_path.stat().st_size,
        )
    except RuntimeError as exc:
        return Result(
            path_in=src,
            path_out=webp_path,
            size_in=size_in,
            size_out=0,
            error=str(exc),
        )

# ---------------------------------------------------------------------------
# Core dispatcher
# ---------------------------------------------------------------------------

def optimize_file(
    src: Path,
    out_dir: Optional[Path],
    tools: dict[str, Optional[str]],
    quality: int,
    lossless: bool,
    in_place: bool,
    webp: bool,
) -> list[Result]:
    """
    Otimiza um arquivo de imagem.

    Returns:
        Lista de Result (pode conter resultado WebP adicional).
    """
    if src.suffix.lower() not in SUPPORTED:
        return []

    size_in = src.stat().st_size

    # Destino
    if in_place:
        dst = src
    elif out_dir:
        dst = out_dir / src.name
    else:
        dst = src.parent / "optimized" / src.name

    results: list[Result] = []

    try:
        ext = src.suffix.lower()

        if ext in (".jpg", ".jpeg"):
            optimize_jpeg(src, dst, tools, quality, lossless)
        elif ext == ".png":
            optimize_png(src, dst, tools, quality, lossless)
        else:
            optimize_generic(src, dst, quality, lossless)

        size_out = dst.stat().st_size

        # Se ficou maior (raro em lossless), mantenha o original
        if size_out > size_in and not lossless:
            shutil.copy2(src, dst)
            size_out = size_in

        results.append(Result(
            path_in=src,
            path_out=dst,
            size_in=size_in,
            size_out=size_out,
        ))

    except Exception as exc:
        results.append(Result(
            path_in=src,
            path_out=dst,
            size_in=size_in,
            size_out=0,
            error=str(exc),
        ))
        return results

    # WebP adicional (usa o arquivo de destino já otimizado como fonte)
    if webp:
        webp_dir = dst.parent
        webp_result = convert_webp(dst, webp_dir, tools, quality, lossless)
        if webp_result:
            results.append(webp_result)

    return results

# ---------------------------------------------------------------------------
# Input collection
# ---------------------------------------------------------------------------

def collect_inputs(paths: list[str]) -> list[Path]:
    """Expande arquivos, diretórios e globs para lista de Paths únicos."""
    found: list[Path] = []
    for p in paths:
        expanded = glob.glob(p, recursive=True)
        if expanded:
            for item in expanded:
                ip = Path(item)
                if ip.is_dir():
                    found.extend(ip.rglob("*"))
                elif ip.is_file():
                    found.append(ip)
        else:
            ip = Path(p)
            if ip.is_dir():
                found.extend(ip.rglob("*"))
            elif ip.is_file():
                found.append(ip)

    # Filtra por extensão suportada e remove duplicatas mantendo ordem
    seen: set[Path] = set()
    result: list[Path] = []
    for f in found:
        if f.suffix.lower() in SUPPORTED and f not in seen:
            seen.add(f)
            result.append(f)

    return result

# ---------------------------------------------------------------------------
# Output / progress
# ---------------------------------------------------------------------------

BAR_WIDTH = 20

def _bar(pct: float) -> str:
    filled = int(BAR_WIDTH * pct / 100)
    return f"[{'#' * filled}{'.' * (BAR_WIDTH - filled)}]"

def print_result(r: Result, idx: int, total: int) -> None:
    prefix = f"  [{idx:>{len(str(total))}}/{total}]"
    name   = r.path_in.name

    if r.error:
        print(f"{prefix} {c(C.RED, 'ERRO')} {name}: {r.error}")
        return

    if r.skipped:
        print(f"{prefix} {c(C.DIM, 'SKIP')} {name}")
        return

    arrow  = "->"
    bar    = _bar(r.saved_pct)
    color  = C.GREEN if r.saved_pct >= 5 else C.YELLOW if r.saved_pct >= 0 else C.RED
    pct_s  = f"{r.saved_pct:+.1f}%"
    label  = c(color, pct_s)

    print(
        f"{prefix} {c(C.WHITE, name)}\n"
        f"{'':>{len(prefix)+1}}"
        f"{c(C.DIM, fmt_size(r.size_in))} {arrow} "
        f"{c(C.CYAN, fmt_size(r.size_out))}  "
        f"{c(color, bar)} {label}"
    )

def print_summary(s: Summary) -> None:
    ok      = [r for r in s.results if not r.skipped and not r.error]
    errors  = [r for r in s.results if r.error]
    skipped = [r for r in s.results if r.skipped]

    width = 50
    print()
    print(c(C.BOLD, "=" * width))
    print(c(C.BOLD, " RESUMO"))
    print(c(C.BOLD, "=" * width))
    print(f"  Imagens processadas : {c(C.WHITE,  str(len(ok)))}")
    print(f"  Erros               : {c(C.RED,    str(len(errors)))}")
    print(f"  Ignoradas           : {c(C.DIM,    str(len(skipped)))}")
    print()
    if ok:
        print(f"  Tamanho original    : {c(C.WHITE,  fmt_size(s.total_in))}")
        print(f"  Tamanho otimizado   : {c(C.CYAN,   fmt_size(s.total_out))}")

        saved_color = C.GREEN if s.total_pct >= 0 else C.RED
        print(
            f"  Economia total      : "
            f"{c(saved_color, fmt_size(s.total_saved))} "
            f"({c(saved_color, f'{s.total_pct:.1f}%')})"
        )
    print(c(C.BOLD, "=" * width))
    print()

# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="image-optimizer",
        description="Otimizador de imagens local (JPEG progressivo, PNG, WebP)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Exemplos:
  %(prog)s imagem.jpg
  %(prog)s ./fotos/
  %(prog)s *.png --quality 85
  %(prog)s img.jpg --lossless
  %(prog)s img.jpg --webp
  %(prog)s img.jpg --in-place
        """,
    )
    p.add_argument(
        "inputs",
        nargs="*",
        metavar="ARQUIVO_OU_DIR",
        help="Arquivo(s), diretório(s) ou padrão glob",
    )
    p.add_argument(
        "--quality", "-q",
        type=int,
        default=82,
        metavar="0-100",
        help="Qualidade para compressão lossy (padrão: 82)",
    )
    p.add_argument(
        "--lossless",
        action="store_true",
        help="Modo lossless: sem perda de qualidade de pixels",
    )
    p.add_argument(
        "--webp",
        action="store_true",
        help="Gera versão WebP adicional de cada imagem",
    )
    p.add_argument(
        "--in-place",
        action="store_true",
        help="Sobrescreve os originais (padrão: salva em subpasta 'optimized/')",
    )
    p.add_argument(
        "--output", "-o",
        metavar="DIR",
        help="Diretório de saída customizado (ignora --in-place se usado)",
    )
    p.add_argument(
        "--check",
        action="store_true",
        help="Apenas verifica dependencias e sai",
    )
    return p

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> int:
    parser = build_parser()
    args   = parser.parse_args()

    print()
    print(c(C.BOLD + C.BLUE, "  Image Optimizer — kraken.io local"))
    print(c(C.DIM, "  mozjpeg (JPEG progressivo) + pngquant + oxipng + cwebp"))
    print()

    tools = resolve_tools()

    if args.check:
        print("Ferramentas detectadas:")
        for name, path in tools.items():
            status = c(C.GREEN, path) if path else c(C.RED, "NAO ENCONTRADO")
            print(f"  {name:<12}: {status}")
        print()
        return 0

    if not args.inputs:
        parser.print_help()
        return 1

    if not check_dependencies(tools, need_webp=args.webp):
        return 1

    if args.quality < 0 or args.quality > 100:
        print(c(C.RED, "Erro: --quality deve estar entre 0 e 100"))
        return 1

    files = collect_inputs(args.inputs)
    if not files:
        print(c(C.YELLOW, "Nenhuma imagem encontrada nos caminhos informados."))
        return 0

    out_dir = Path(args.output) if args.output else None

    mode_label = (
        "lossless" if args.lossless
        else f"lossy q={args.quality}"
    )
    dest_label = (
        args.output if args.output
        else ("no lugar (--in-place)" if args.in_place else "subpasta 'optimized/'")
    )

    print(f"  Modo      : {c(C.CYAN, mode_label)}")
    print(f"  Destino   : {c(C.CYAN, dest_label)}")
    print(f"  WebP extra: {c(C.CYAN, 'sim' if args.webp else 'nao')}")
    print(f"  Arquivos  : {c(C.WHITE, str(len(files)))}")
    print()

    summary = Summary()
    idx = 0

    for f in files:
        idx += 1
        results = optimize_file(
            src=f,
            out_dir=out_dir,
            tools=tools,
            quality=args.quality,
            lossless=args.lossless,
            in_place=args.in_place,
            webp=args.webp,
        )
        for r in results:
            summary.results.append(r)
            print_result(r, idx, len(files))
            idx += (1 if len(results) > 1 else 0)

    print_summary(summary)

    has_errors = any(r.error for r in summary.results)
    return 1 if has_errors else 0


if __name__ == "__main__":
    sys.exit(main())
