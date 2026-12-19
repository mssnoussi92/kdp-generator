"""Contrôles qualité : sur chaque page générée, puis sur les PDF finaux."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pikepdf
import shapely

from kdp.book.config import QAConfig
from kdp.book.spec import MIN_GRAY, CoverSpec, InteriorSpec
from kdp.page import Frame, Page
from kdp.render.text import label_box
from kdp.units import inch_to_pt

TOL_PT = 0.5


def _color_problem(color, bw: bool) -> str | None:
    c, m, y, k = color
    if bw and (c or m or y):
        return "couleur CMY dans un intérieur noir et blanc"
    if not (c or m or y) and 0 < k < MIN_GRAY - 1e-9:
        return f"gris à {k:.0%} : KDP demande au moins {MIN_GRAY:.0%}"
    return None


def check_page(page: Page, scale: float, qa: QAConfig, frame: Frame | None = None, bw: bool = True) -> list[str]:
    """Problèmes d'une page une fois mise à l'échelle (`scale` = agrandissement)."""
    problems = []
    if not page.scalable and frame is not None:
        w, h = page.printed_size
        if w > frame.width + 0.01 or h > frame.height + 0.01:
            problems.append(f"page de {w:.1f} x {h:.1f} mm, zone utile {frame.width:.1f} x {frame.height:.1f} mm")
    for ln in page.lines:
        if ln.width_mm < qa.min_line_mm - 1e-9:
            problems.append(f"trait trop fin : {ln.width_mm:.3f} mm < {qa.min_line_mm:.3f} mm")
            break
    for it in page.items:
        if (msg := _color_problem(it.color, bw)) is not None:
            problems.append(msg)
            break
    labels = page.labels
    k = scale if page.scalable else 1.0
    small = [lb for lb in labels if lb.size_pt * k < qa.min_label_pt - 1e-9]
    if small:
        problems.append(f"{len(small)} texte(s) de moins de {qa.min_label_pt:g} pt une fois imprimés")
    boxed = [lb for lb in labels if lb.within is not None]
    if boxed:
        # le texte doit tenir dans sa zone, sans toucher le trait qui la borde
        half = max((ln.width_mm for ln in page.lines), default=0.0) / 2 / k
        zones = shapely.buffer(np.array([lb.within for lb in boxed], dtype=object), -half)
        boxes = np.array([label_box(lb) for lb in boxed], dtype=object)
        out = int((~shapely.contains(zones, boxes)).sum())
        if out:
            problems.append(f"{out} numéro(s) débordent de leur zone")
    if page.regions is not None:
        n = len(page.regions)
        if n < qa.min_regions:
            problems.append(f"trop peu de zones : {n} < {qa.min_regions}")
        if n > qa.max_regions:
            problems.append(f"trop de zones : {n} > {qa.max_regions}")
        tiny = [r for r in page.regions if r.area * scale**2 < qa.min_region_mm2]
        if tiny:
            problems.append(f"{len(tiny)} zone(s) de moins de {qa.min_region_mm2} mm² une fois imprimées")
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
