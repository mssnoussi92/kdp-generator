"""Contrôles qualité : sur chaque page générée, puis sur les PDF finaux."""

from __future__ import annotations

from pathlib import Path

import pikepdf

from kdp.book.config import QAConfig
from kdp.book.spec import CoverSpec, InteriorSpec
from kdp.page import Page
from kdp.units import inch_to_pt

TOL_PT = 0.5


def check_page(page: Page, scale: float, qa: QAConfig) -> list[str]:
    """Problèmes d'une page une fois mise à l'échelle (`scale` = agrandissement)."""
    problems = []
    for st in page.strokes:
        if st.role != "fill" and st.width_mm < qa.min_line_mm:
            problems.append(f"trait trop fin : {st.width_mm} mm < {qa.min_line_mm} mm")
    if page.regions is not None:
        n = len(page.regions)
        if n < qa.min_regions:
            problems.append(f"trop peu de zones : {n} < {qa.min_regions}")
        if n > qa.max_regions:
            problems.append(f"trop de zones : {n} > {qa.max_regions}")
        small = [r for r in page.regions if r.area * scale**2 < qa.min_region_mm2]
        if small:
            problems.append(f"{len(small)} zone(s) de moins de {qa.min_region_mm2} mm² une fois imprimées")
    return problems


def _font_embedded(font: pikepdf.Dictionary) -> bool:
    if "/DescendantFonts" in font:
        return all(_font_embedded(f) for f in font.DescendantFonts)
    fd = font.get("/FontDescriptor")
    return fd is not None and any(k in fd for k in ("/FontFile", "/FontFile2", "/FontFile3"))


def unembedded_fonts(pdf: pikepdf.Pdf) -> set[str]:
    missing = set()
    for page in pdf.pages:
        fonts = page.Resources.get("/Font", {})
        for _, font in fonts.items():
            if font.get("/Subtype") != "/Type3" and not _font_embedded(font):
                missing.add(str(font.get("/BaseFont")))
    return missing


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= TOL_PT


def check_interior(path: Path, spec: InteriorSpec) -> list[str]:
    problems = []
    with pikepdf.open(path) as pdf:
        n = len(pdf.pages)
        if n != spec.page_count:
            problems.append(f"{n} pages au lieu de {spec.page_count}")
        for i, page in enumerate(pdf.pages):
            mb = [float(v) for v in page.MediaBox]
            if not (_close(mb[2] - mb[0], inch_to_pt(spec.page_w)) and _close(mb[3] - mb[1], inch_to_pt(spec.page_h))):
                problems.append(f"page {i + 1} : taille {mb} incorrecte")
                break
        if missing := unembedded_fonts(pdf):
            problems.append(f"polices non embarquées : {', '.join(sorted(missing))}")
    return problems


def check_cover(path: Path, spec: CoverSpec) -> list[str]:
    problems = []
    with pikepdf.open(path) as pdf:
        if len(pdf.pages) != 1:
            problems.append("la couverture doit tenir sur une seule page")
        mb = [float(v) for v in pdf.pages[0].MediaBox]
        if not (_close(mb[2] - mb[0], inch_to_pt(spec.width)) and _close(mb[3] - mb[1], inch_to_pt(spec.height))):
            problems.append(f"taille de couverture {mb} au lieu de {spec.width:.4f} x {spec.height:.4f} in")
        if missing := unembedded_fonts(pdf):
            problems.append(f"polices non embarquées : {', '.join(sorted(missing))}")
    return problems
