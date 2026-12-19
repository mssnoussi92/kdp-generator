"""Fabrication complète d'un livre : pages → intérieur PDF → couverture PDF."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pikepdf

from kdp.book import qa
from kdp.book.config import BookConfig, Section
from kdp.book.layout import Slot, blank_run_problems, sequence
from kdp.book.spec import COVER_SAFE, CoverSpec, InteriorSpec, Rect, spine_text_size
from kdp.generators import get
from kdp.page import Frame, Page
from kdp.render.pdf import BLACK, cmyk, draw_page, fit, new_canvas
from kdp.units import inch_to_mm, inch_to_pt

SOLUTION_LABEL_H = 0.5  # pouces réservés au titre d'une page de solution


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


def _items(cfg: BookConfig) -> list[tuple[Section, dict]]:
    return [(sec, sec.params_for(k)) for sec in cfg.sections for k in range(sec.count)]


def frame_of(spec: InteriorSpec) -> Frame:
    """Zone utile d'une page, en mm (identique au recto et au verso, à la symétrie près)."""
    live = spec.live_area(0)
    return Frame(inch_to_mm(live.w), inch_to_mm(live.h))


def _spec(cfg: BookConfig, n_pages: int) -> InteriorSpec:
    try:
        return InteriorSpec(cfg.trim[0], cfg.trim[1], cfg.paper, cfg.bleed, n_pages)
    except ValueError as e:
        raise BuildError(str(e)) from None


def generate_arts(cfg: BookConfig, frame: Frame) -> tuple[list[Page], list[int]]:
    arts, seeds = [], []
    for i, (sec, params) in enumerate(_items(cfg)):
        seed = page_seed(cfg.seed, i, 0)
        arts.append(get(sec.generator)(seed, params, frame))
        seeds.append(seed)
    return arts, seeds


def build_book(cfg: BookConfig, out_dir: str | Path) -> BuildResult:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    items = _items(cfg)

    # Le nombre de pages fixe la marge intérieure, donc la zone utile passée aux
    # générateurs. On part d'une estimation (sans solutions), puis on régénère si
    # la marge réelle diffère (seuils de 150, 300… pages).
    spec = _spec(cfg, len(sequence(cfg, [Page([], (1, 1)) for _ in items])))
    for _ in range(3):
        frame = frame_of(spec)
        arts, seeds = generate_arts(cfg, frame)
        real = _spec(cfg, len(sequence(cfg, arts)))
        if frame_of(real) == frame:
            break
        spec = real
    else:
        raise BuildError("la zone utile ne se stabilise pas")
    spec = real
    slots = sequence(cfg, arts)
    if problems := blank_run_problems(slots):
        raise BuildError(" ; ".join(problems) + " : ajoutez des dessins ou retirez des pages fixes")

    bw = cfg.paper.value in ("white", "cream")
    for idx, slot in enumerate(slots):
        if slot.kind != "art":
            continue
        i, attempt = slot.item, 0
        while True:
            problems = _check_art(slot.page, spec.live_area(idx), frame, cfg, bw)
            if not problems:
                break
            attempt += 1
            if attempt >= cfg.qa.max_attempts:
                raise BuildError(f"dessin {i + 1} : aucun essai valide après {attempt} graines ({problems[0]})")
            seeds[i] = page_seed(cfg.seed, i, attempt)
            sec, params = items[i]
            new = get(sec.generator)(seeds[i], params, frame)
            if (new.solution is None) != (slot.page.solution is None):
                raise BuildError("un générateur doit toujours, ou jamais, fournir une solution")
            slot.page = arts[i] = new
    slots = sequence(cfg, arts)  # remet à jour les solutions éventuellement régénérées

    interior = out / "interior.pdf"
    _render_interior(cfg, spec, slots, interior)
    cover_spec = CoverSpec(cfg.trim[0], cfg.trim[1], spec.page_count, cfg.paper)
    cover = out / "cover.pdf"
    warnings = _render_cover(cfg, cover_spec, cover, frame)

    problems = qa.check_interior(interior, spec) + qa.check_cover(cover, cover_spec)
    if problems:
        raise BuildError("contrôle PDF : " + " ; ".join(problems))
    return BuildResult(interior, cover, spec.page_count, spec, cover_spec, seeds, warnings)


def _solution_area(live: Rect) -> Rect:
    return Rect(live.x, live.y, live.w, live.h - SOLUTION_LABEL_H)


def _check_art(page: Page, live: Rect, frame: Frame, cfg: BookConfig, bw: bool) -> list[str]:
    scale, _, _ = fit(page, live)
    problems = qa.check_page(page, scale, cfg.qa, frame, bw)
    if page.solution is not None:
        s_scale, _, _ = fit(page.solution, _solution_area(live))
        problems += [f"solution : {p}" for p in qa.check_page(page.solution, s_scale, cfg.qa, None, bw)]
    return problems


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
                area = _solution_area(live)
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


def _render_cover(cfg: BookConfig, spec: CoverSpec, path: Path, frame: Frame) -> list[str]:
    from reportlab.pdfbase.pdfmetrics import stringWidth

    warnings = []
    cc = cfg.cover
    c = new_canvas(path, spec.width, spec.height)
    c.setTitle(cfg.title)
    # fond plein jusqu'au bord du fond perdu
    c.setFillColor(cmyk(cc.background))
    c.rect(0, 0, inch_to_pt(spec.width), inch_to_pt(spec.height), fill=1, stroke=0)

    front = spec.front.inset(COVER_SAFE)
    fx = front.x + front.w / 2
    if cc.art_generator:
        art = get(cc.art_generator)(cc.art_seed, cc.art_params, frame)
        if cc.art_layer == "colored":
            if art.colored is None:
                raise BuildError(f"le générateur {cc.art_generator} ne fournit pas de version en couleur")
            art = art.colored
        size = min(front.w, front.h * 0.62)
        area = Rect(fx - size / 2, front.y + front.h * 0.08, size, size)
        draw_page(c, art, area, color=cc.art_color)
    c.setFillColor(cmyk(cc.ink))
    _text_center(c, cfg.title, "serif-bold", 54, fx, front.y1 - 1.1, front.w)
    if cfg.subtitle:
        _text_center(c, cfg.subtitle, "sans", 20, fx, front.y1 - 1.65, front.w)
    if cfg.author:
        _text_center(c, cfg.author, "sans", 14, fx, front.y + 0.25, front.w)

    if spec.spine_text_allowed:
        s = spec.spine_rect
        size = spine_text_size(s.w, stringWidth(cfg.title, "serif-bold", 1) / 72, s.h)
        if size is None:
            warnings.append("dos trop étroit pour un titre de 7 pt : dos laissé sans texte")
        else:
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
    return warnings
