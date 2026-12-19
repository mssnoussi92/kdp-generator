"""Mosaïque à colorier par numéros tirée d'une œuvre (tesselles qui suivent les contours).

La page est imprimée à l'échelle 1:1 : chaque tesselle est assez grande pour
loger son numéro de 7 pt sans toucher son trait (vérifié pixel par pixel, puis
par le contrôle qualité du moteur). Les numéros sont attribués par page, du plus
fréquent (1) au plus rare ; la légende donne le nom de chaque couleur.

Paramètres (fiche YAML) :
- `image` : `aic:<id>` (domaine public, Art Institute of Chicago) ou chemin local ;
- `title`, `caption` : titre de la page et ligne de crédit (sinon, tirés de l'œuvre) ;
- `tile_mm` (3,6) : taille moyenne d'une tesselle ; `max_colors` (20) ;
- `saturation` (1,15), `trim` (true : retire les marges unies), `rotate` (auto) ;
- `ppm` (8) : pixels par mm de la trame de travail.
"""

from __future__ import annotations

import math

import numpy as np
from shapely import affinity
from shapely.geometry import MultiPolygon, box

from kdp.generators import register
from kdp.geom import palette
from kdp.geom import tessellate as ts
from kdp.page import Fill, Frame, Label, Line, Page, gray
from kdp.render.text import text_width_mm
from kdp.sources import load_image
from kdp.units import pt_to_mm

TITLE_H = 9.0  # mm réservés au titre
LEGEND_ROW = 4.6  # mm par ligne de légende
LEGEND_HEAD = 7.0
GAP = 3.0
NUM_PT = 7.0
LINE_MM = 0.75 * 25.4 / 72  # 0,75 pt : minimum KDP
LINE_GRAY = 0.6
NUM_GRAY = 0.9
SEAM_MM = 0.08


def _legend_cols(width_mm: float) -> int:
    return max(3, int(width_mm // 32))


def _legend_height(n_colors: int, width_mm: float) -> float:
    return LEGEND_HEAD + math.ceil(max(n_colors, 1) / _legend_cols(width_mm)) * LEGEND_ROW


def _fit(aspect: float, w: float, h: float) -> tuple[float, float]:
    return (w, w / aspect) if w / aspect <= h else (h * aspect, h)


def _number_label(text: str, x: float, y: float, within=None) -> Label:
    return Label(text, x, y, size_pt=NUM_PT, hscale=100.0 if len(text) == 1 else 75.0, color=gray(NUM_GRAY), within=within)


@register("mosaic-art")
def mosaic_art(seed: int, params: dict, frame: Frame) -> Page:
    img, info = load_image(params["image"])
    if params.get("trim", True):
        img = ts.autotrim(img)
    aspect = img.width / img.height
    ppm = int(params.get("ppm", 8))
    max_colors = int(params.get("max_colors", 20))
    tile_mm = float(params.get("tile_mm", 3.6))

    # orientation : à l'italienne si l'œuvre y gagne en surface
    rotate = params.get("rotate", "auto")
    portrait = _fit(aspect, frame.width, frame.height - TITLE_H - 30)
    landscape = _fit(aspect, frame.height, frame.width - TITLE_H - 30)
    turn = rotate is True or (rotate == "auto" and landscape[0] * landscape[1] > portrait[0] * portrait[1] * 1.1)
    fw, fh = (frame.height, frame.width) if turn else (frame.width, frame.height)

    # nombre de couleurs estimé sur une trame grossière, pour réserver la légende
    w0, h0 = _fit(aspect, fw, fh - TITLE_H - 30)
    rough = ts.pixel_palette(ts.raster(img, w0, h0, 1), max_colors, modal_px=0)
    legend_h = _legend_height(len(np.unique(rough)) - (palette.WHITE in rough), fw)
    mw, mh = _fit(aspect, fw, fh - TITLE_H - legend_h - GAP)
    mw, mh = math.floor(mw * ppm) / ppm, math.floor(mh * ppm) / ppm

    arr = ts.raster(img, mw, mh, ppm)
    pix = ts.pixel_palette(arr, max_colors, saturation=float(params.get("saturation", 1.15)))
    seg = ts.slic_tiles(arr, mw, mh, tile_mm)
    margin = LINE_MM / 2 + 0.15  # demi-trait + marge de vectorisation
    digit_h = pt_to_mm(NUM_PT * 0.73)
    boxes = {
        1: ts.box_for(text_width_mm("8", "sans", NUM_PT), digit_h, ppm, margin),
        2: ts.box_for(text_width_mm("88", "sans", NUM_PT, 75.0), digit_h, ppm, margin),
    }
    seg, col, pos = ts.numbered_tiles(seg, pix, boxes)
    polys = ts.tile_polygons(seg, ppm)
    order = ts.number_order(col)

    # placement : mosaïque centrée au-dessus de la légende
    ox = (fw - mw) / 2
    oy = legend_h + GAP
    items: list = []
    moved = {k: affinity.translate(poly, ox, oy) for k, poly in polys.items()}
    items.append(Line(MultiPolygon(list(moved.values())), width_mm=LINE_MM, color=gray(LINE_GRAY)))
    items.append(Line(box(ox, oy, ox + mw, oy + mh).exterior, width_mm=LINE_MM, color=gray(LINE_GRAY)))
    for k, poly in moved.items():
        c = int(col[k])
        if c == palette.WHITE:
            continue
        y, x = pos[k]
        items.append(_number_label(str(order[c]), ox + (x + 0.5) / ppm, oy + mh - (y + 0.5) / ppm, within=poly))

    # titre et crédit
    title = params.get("title") or info.get("title", "")
    caption = params.get("caption")
    if caption is None:
        bits = [b for b in (info.get("artist"), info.get("date")) if b]
        caption = " · ".join([", ".join(bits)] + ([info["credit"]] if info.get("credit") else []))
    items.append(Label(title, 0, fh - TITLE_H / 2, size_pt=11, anchor="start"))
    if caption:
        items.append(Label(caption, fw, fh - TITLE_H / 2, size_pt=7, anchor="end", color=gray(0.8)))

    # légende : un carré numéroté et le nom de la couleur
    items.append(Label("Color key  (blank areas stay white)", 0, legend_h - 2.5, size_pt=8, anchor="start"))
    ncol = _legend_cols(fw)
    colw = fw / ncol
    for c, n in sorted(order.items(), key=lambda kv: kv[1]):
        j = n - 1
        x = (j % ncol) * colw
        y = legend_h - LEGEND_HEAD - (j // ncol) * LEGEND_ROW - LEGEND_ROW / 2 + 1.0
        sq = box(x, y - 2.0, x + 5.5, y + 2.0)
        items.append(Line(sq.exterior, width_mm=LINE_MM, color=gray(LINE_GRAY)))
        items.append(_number_label(str(n), x + 2.75, y, within=sq))
        items.append(Label(palette.NAMES[c], x + 7.0, y, size_pt=7.5, anchor="start"))

    page = Page(
        items=items,
        size=(fw, fh),
        scalable=False,
        rotation=90 if turn else 0,
        regions=list(moved.values()),
        meta={"generator": "mosaic-art", "image": params["image"], "title": title, "tiles": len(polys), "colors": len(order)},
    )
    by_color: dict[int, list] = {}
    for k, poly in polys.items():
        by_color.setdefault(int(col[k]), []).append(poly)
    frame_line = Line(box(0, 0, mw, mh).exterior, width_mm=LINE_MM, color=gray(LINE_GRAY))
    # aplats légèrement élargis : deux tesselles voisines ne laissent pas de fente blanche
    def flat(ps):
        return MultiPolygon(ps).buffer(SEAM_MM, join_style="mitre")

    sol = [Fill(flat(ps), gray(palette.gray_level(palette.RGB[c]))) for c, ps in by_color.items() if c != palette.WHITE]
    page.solution = Page(sol + [frame_line], (mw, mh), meta={"title": title})
    colored = [Fill(flat(ps), palette.rgb_to_cmyk(palette.RGB[c])) for c, ps in by_color.items()]
    grout = Line(MultiPolygon(list(polys.values())), width_mm=0.2, color=(0.0, 0.0, 0.0, 0.0))
    page.colored = Page(colored + [grout], (mw, mh), meta={"title": title})
    return page

