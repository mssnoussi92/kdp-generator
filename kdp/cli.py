"""Ligne de commande : `kdp build books/rosaces.yaml`."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from kdp.book.build import BuildError, build_book
from kdp.book.config import BookConfig
from kdp.generators import available
from kdp.render.preview import render_png


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="kdp", description="Générateur de livres KDP")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="fabrique intérieur et couverture d'un livre")
    b.add_argument("book", type=Path, help="fiche livre YAML")
    b.add_argument("-o", "--out", type=Path, default=None, help="dossier de sortie (défaut : out/<nom>)")
    b.add_argument("--previews", type=int, default=6, help="nombre de pages à prévisualiser en PNG")
    sub.add_parser("generators", help="liste les générateurs disponibles")
    args = ap.parse_args(argv)

    if args.cmd == "generators":
        print("\n".join(available()))
        return 0

    cfg = BookConfig.load(args.book)
    out = args.out or Path("out") / args.book.stem
    t = time.time()
    try:
        res = build_book(cfg, out)
    except BuildError as e:
        print(f"échec : {e}", file=sys.stderr)
        return 1
    render_png(res.interior, out / "previews", pages=list(range(args.previews)))
    render_png(res.cover, out / "previews", pages=[0])
    cs = res.cover_spec
    print(f"{cfg.title} : {res.page_count} pages en {time.time() - t:.1f} s")
    print(f"  intérieur  {res.interior}")
    print(f"  couverture {res.cover}  ({cs.width:.3f} x {cs.height:.3f} in, dos {cs.spine:.4f} in)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
