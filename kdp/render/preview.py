"""Aperçus PNG des PDF produits (contrôle visuel, visuels de fiche produit)."""

from __future__ import annotations

from pathlib import Path

import pypdfium2 as pdfium


def render_png(pdf: Path, out_dir: Path, pages: list[int] | None = None, dpi: int = 72) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    doc = pdfium.PdfDocument(str(pdf))
    idx = pages if pages is not None else range(len(doc))
    written = []
    for i in idx:
        if i >= len(doc):
            continue
        img = doc[i].render(scale=dpi / 72).to_pil()
        p = out_dir / f"{pdf.stem}-p{i + 1:03d}.png"
        img.save(p)
        written.append(p)
    doc.close()
    return written
