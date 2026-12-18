"""Fabrication complète d'un livre : pages → intérieur PDF → couverture PDF."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pikepdf

from kdp.book import qa
from kdp.book.config import BookConfig
from kdp.book.layout import Slot, sequence
from kdp.book.spec import COVER_SAFE, SPINE_TEXT_MARGIN, CoverSpec, InteriorSpec, Rect
from kdp.generators import get
from kdp.page import Page
from kdp.render.pdf import BLACK, cmyk, draw_page, fit, new_canvas
from kdp.units import inch_to_pt


class BuildError(RuntimeError):
    pass


@dataclass
class BuildResult:
    interior: Path
    cover: Path
    page_count: int
    interior_spec: InteriorSpec
    cover_spec: CoverSpec
    seeds: list[int] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def page_seed(book_seed: int, item: int, attempt: int) -> int:
    """Graine déterministe d'un dessin : même livre, même graine → même page."""
    return book_seed * 1_000_003 + item * 1_009 + attempt


def _items(cfg: BookConfig):
    for sec in cfg.sections:
        for _ in range(sec.count):
            yield sec


def generate_arts(cfg: BookConfig) -> tuple[list[Page], list[int]]:
    arts, seeds = [], []
    for i, sec in enumerate(_items(cfg)):
        seed = page_seed(cfg.seed, i, 0)
        arts.append(get(sec.generator)(seed, sec.params))
        seeds.append(seed)
    return arts, seeds


def build_book(cfg: BookConfig, out_dir: str | Path) -> BuildResult:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    sections = list(_items(cfg))
    arts, seeds = generate_arts(cfg)

    # Le nombre de pages fixe la marge intérieure, donc l'échelle des dessins :
    # on le calcule d'abord, puis on contrôle chaque dessin à son échelle réelle.
    slots = sequence(cfg, arts)
    spec = InteriorSpec(cfg.trim[0], cfg.trim[1], cfg.paper, cfg.bleed, len(slots))
    for idx, slot in enumerate(slots):
        if slot.kind != "art":
            continue
        i, attempt = slot.item, 0
        while True:
            scale, _, _ = fit(slot.page, spec.live_area(idx))
            problems = qa.check_page(slot.page, scale, cfg.qa)
            if not problems:
                break
            attempt += 1
            if attempt >= cfg.qa.max_attempts:
                raise BuildError(f"dessin {i + 1} : aucun essai valide après {attempt} graines ({problems[0]})")
            seeds[i] = page_seed(cfg.seed, i, attempt)
            new = get(sections[i].generator)(seeds[i], sections[i].params)
            if (new.solution is None) != (slot.page.solution is None):
                raise BuildError("un générateur doit toujours, ou jamais, fournir une solution")
            slot.page = arts[i] = new
    slots = sequence(cfg, arts)  # remet à jour les solutions éventuellement régénérées

    interior = out / "interior.pdf"
    _render_interior(cfg, spec, slots, interior)
    cover_spec = CoverSpec(cfg.trim[0], cfg.trim[1], spec.page_count, cfg.paper)
    cover = out / "cover.pdf"
    _render_cover(cfg, cover_spec, cover)

    problems = qa.check_interior(interior, spec) + qa.check_cover(cover, cover_spec)
    if problems:
        raise BuildError("contrôle PDF : " + " ; ".join(problems))
    return BuildResult(interior, cover, spec.page_count, spec, cover_spec, seeds)


def _text_center(c, text: str, font: str, size: float, x_in: float, y_in: float, max_w_in: float) -> None:
    from reportlab.pdfbase.pdfmetrics import stringWidth

    while size > 7 and stringWidth(text, font, size) > inch_to_pt(max_w_in):
        size -= 1
    c.setFont(font, size)
    c.drawCentredString(inch_to_pt(x_in), inch_to_pt(y_in), text)


def _render_interior(cfg: BookConfig, spec: InteriorSpec, slots: list[Slot], path: Path) -> None:
    c = new_canvas(path, spec.page_w, spec.page_h)
    c.setTitle(cfg.title)
    c.setAuthor(cfg.author)
    for idx, slot in enumerate(slots):
        live = spec.live_area(idx)
        cx = live.x + live.w / 2
        c.setFillColor(BLACK)
        if slot.kind == "title":
            _text_center(c, cfg.title, "serif-bold", 36, cx, live.y + live.h * 0.62, live.w)
            if cfg.subtitle:
                _text_center(c, cfg.subtitle, "sans", 16, cx, live.y + live.h * 0.62 - 0.6, live.w)
            if cfg.author:
                _text_center(c, cfg.author, "sans", 13, cx, live.y + live.h * 0.25, live.w)
        elif slot.kind == "copyright":
            text = cfg.copyright_text or f"© {cfg.author or cfg.title}. Tous droits réservés."
            c.setFont("sans", 9)
            y = live.y + 1.2
            for line in reversed(text.splitlines()):
                c.drawString(inch_to_pt(live.x), inch_to_pt(y), line)
                y += 0.18
        elif slot.kind == "solutions_title":
            _text_center(c, "Solutions", "serif-bold", 28, cx, live.y + live.h / 2, live.w)
        elif slot.kind in ("art", "solution"):
            area = live
            if slot.kind == "solution":
                _text_center(c, slot.label, "sans", 12, cx, live.y1 - 0.2, live.w)
                area = Rect(live.x, live.y, live.w, live.h - 0.5)
            draw_page(c, slot.page, area)
        c.showPage()
    c.save()
    _set_boxes(path, spec)


def _set_boxes(path: Path, spec: InteriorSpec) -> None:
    with pikepdf.open(path, allow_overwriting_input=True) as pdf:
        for i, page in enumerate(pdf.pages):
            t = spec.trim_box(i)
            page.TrimBox = pikepdf.Array([inch_to_pt(v) for v in (t.x, t.y, t.x1, t.y1)])
            page.BleedBox = page.MediaBox
        pdf.save(path)


def _render_cover(cfg: BookConfig, spec: CoverSpec, path: Path) -> None:
    cc = cfg.cover
    c = new_canvas(path, spec.width, spec.height)
    c.setTitle(cfg.title)
    # fond plein jusqu'au bord du fond perdu
    c.setFillColor(cmyk(cc.background))
    c.rect(0, 0, inch_to_pt(spec.width), inch_to_pt(spec.height), fill=1, stroke=0)

    front = spec.front.inset(COVER_SAFE)
    fx = front.x + front.w / 2
    if cc.art_generator:
        art = get(cc.art_generator)(cc.art_seed, cc.art_params)
        size = min(front.w, front.h * 0.62)
        area = Rect(fx - size / 2, front.y + front.h * 0.08, size, size)
        draw_page(c, art, area, color=cmyk(cc.art_color))
    c.setFillColor(cmyk(cc.ink))
    _text_center(c, cfg.title, "serif-bold", 54, fx, front.y1 - 1.1, front.w)
    if cfg.subtitle:
        _text_center(c, cfg.subtitle, "sans", 20, fx, front.y1 - 1.65, front.w)
    if cfg.author:
        _text_center(c, cfg.author, "sans", 14, fx, front.y + 0.25, front.w)

    if spec.spine_text_allowed:
        s = spec.spine_rect
        size = min(14, inch_to_pt(s.w - 2 * SPINE_TEXT_MARGIN) * 0.7)
        c.saveState()
        c.translate(inch_to_pt(s.x + s.w / 2), inch_to_pt(s.y + s.h / 2))
        c.rotate(-90)  # lecture de haut en bas, usage anglo-saxon de KDP
        c.setFont("serif-bold", size)
        c.drawCentredString(0, -size / 3, cfg.title)
        c.restoreState()

    back = spec.back.inset(COVER_SAFE)
    if cc.back_text:
        c.setFont("sans", 12)
        y = back.y1 - 0.75
        for line in cc.back_text.strip().splitlines():
            c.drawCentredString(inch_to_pt(back.x + back.w / 2), inch_to_pt(y), line)
            y -= 0.25
    # zone du code-barres laissée blanche (KDP y imprime l'ISBN)
    b = spec.barcode
    c.setFillColor(cmyk([0, 0, 0, 0]))
    c.rect(inch_to_pt(b.x), inch_to_pt(b.y), inch_to_pt(b.w), inch_to_pt(b.h), fill=1, stroke=0)
    c.showPage()
    c.save()
