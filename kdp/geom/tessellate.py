"""Découpe d'une image en tesselles numérotables (mosaïque à colorier par numéros).

Tout se fait sur une trame de `ppm` pixels par mm à l'échelle d'impression :

1. chaque pixel prend la couleur de palette la plus proche (`pixel_palette`) ;
2. l'image est découpée en tesselles SLIC qui suivent les contours (`slic_tiles`) ;
3. chaque tesselle prend la couleur majoritaire de ses pixels (un vote, pas une
   moyenne : la moyenne délave les couleurs vives) ;
4. une tesselle où son numéro ne tient pas est fusionnée avec une voisine, de
   même couleur si possible, pour ne pas changer l'image (`merge_tiles`) ;
5. les tesselles sont vectorisées en polygones (mm), avec la position de leur numéro.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter
from scipy import ndimage as ndi
from shapely.geometry import Polygon
from shapely.validation import make_valid
from skimage.filters.rank import modal
from skimage.measure import find_contours, label
from skimage.morphology import disk
from skimage.segmentation import slic

from kdp.geom import palette


def autotrim(img: Image.Image, tol: float = 14, frac: float = 0.92) -> Image.Image:
    """Retire les marges unies (papier autour d'une estampe ou d'une affiche)."""
    a = np.asarray(img.convert("L"), dtype=float)
    h, w = a.shape

    def edge(lines) -> int:
        n = 0
        for line in lines:
            if (np.abs(line - np.median(line)) < tol).mean() > frac:
                n += 1
            else:
                break
        return n

    t = edge(a[i] for i in range(h // 4))
    b = edge(a[h - 1 - i] for i in range(h // 4))
    left = edge(a[:, j] for j in range(w // 4))
    r = edge(a[:, w - 1 - j] for j in range(w // 4))
    pad = 3
    return img.crop((min(left + pad, w // 4), min(t + pad, h // 4), w - min(r + pad, w // 4), h - min(b + pad, h // 4)))


def raster(img: Image.Image, w_mm: float, h_mm: float, ppm: int) -> np.ndarray:
    return np.asarray(img.convert("RGB").resize((round(w_mm * ppm), round(h_mm * ppm)), Image.LANCZOS))


def pixel_palette(arr: np.ndarray, max_colors: int, saturation: float = 1.15, median: int = 3, modal_px: int = 2) -> np.ndarray:
    """Indice de palette de chaque pixel, après un léger rehaussement des couleurs."""
    img = Image.fromarray(arr)
    if median:
        img = img.filter(ImageFilter.MedianFilter(median))
    img = ImageEnhance.Color(img).enhance(saturation)
    idx = palette.image_to_palette(np.asarray(img), max_colors)
    if modal_px:
        idx = modal(idx.astype(np.uint8), disk(modal_px)).astype(np.int64)
    return idx


def _consecutive(seg: np.ndarray) -> np.ndarray:
    _, inv = np.unique(seg, return_inverse=True)
    return inv.reshape(seg.shape) + 1


def slic_tiles(arr: np.ndarray, w_mm: float, h_mm: float, tile_mm: float, compactness: float = 14, smooth_px: int = 7) -> np.ndarray:
    """Tesselles d'environ `tile_mm` qui suivent les contours de l'image.

    Un léger flou médian évite les bords dentelés dans les zones très texturées
    (touches de pinceau). Étiquettes à partir de 1, chaque tesselle d'un seul tenant.
    """
    src = np.asarray(Image.fromarray(arr).filter(ImageFilter.MedianFilter(smooth_px))) if smooth_px else arr
    seg = slic(src, n_segments=max(1, int(w_mm * h_mm / tile_mm**2)), compactness=compactness, start_label=1, convert2lab=True)
    return _consecutive(label(seg, connectivity=1, background=-1))


def vote(seg: np.ndarray, pix: np.ndarray) -> np.ndarray:
    """Couleur majoritaire de chaque tesselle (indice 0 inutilisé)."""
    k = len(palette.PALETTE)
    n = seg.max() + 1
    hist = np.bincount((seg * k + pix).ravel(), minlength=n * k).reshape(n, k)
    col = hist.argmax(1)
    col[0] = palette.WHITE
    return col


def number_order(col: np.ndarray) -> dict[int, int]:
    """Numéro de chaque couleur sur la page : 1 = couleur la plus fréquente.
    Le blanc n'a pas de numéro (case laissée vide)."""
    counts = np.bincount(col[1:], minlength=len(palette.PALETTE))
    counts[palette.WHITE] = 0
    order = [int(k) for k in np.argsort(-counts, kind="stable") if counts[k] > 0]
    return {k: i + 1 for i, k in enumerate(order)}


@dataclass(frozen=True)
class Box:
    """Rectangle qu'un numéro doit pouvoir occuper dans sa tesselle, en pixels (impairs)."""

    w: int
    h: int


def _odd(v: float) -> int:
    n = int(np.ceil(v))
    return n if n % 2 else n + 1


def box_for(w_mm: float, h_mm: float, ppm: int, margin_mm: float) -> Box:
    return Box(_odd((w_mm + 2 * margin_mm) * ppm), _odd((h_mm + 2 * margin_mm) * ppm))


def _anchor(mask: np.ndarray, box: Box) -> tuple[int, int] | None:
    """Centre du rectangle `box` le plus loin des bords de `mask`, ou None s'il ne tient pas."""
    # érosion par un rectangle = filtre minimum séparable (rapide)
    fit = ndi.minimum_filter(mask.view(np.uint8), size=(box.h, box.w), mode="constant", cval=0).astype(bool)
    if not fit.any():
        return None
    d = ndi.distance_transform_edt(np.pad(mask, 1))[1:-1, 1:-1]
    d[~fit] = -1
    y, x = np.unravel_index(int(d.argmax()), d.shape)
    return int(y), int(x)


def anchors(seg: np.ndarray, col: np.ndarray, boxes: dict[int, Box]) -> dict[int, tuple[int, int] | None]:
    """Position du numéro de chaque tesselle (pixels), None quand il ne tient pas.
    `boxes` : rectangle à loger selon le nombre de chiffres."""
    order = number_order(col)
    out = {}
    for k, sl in enumerate(ndi.find_objects(seg), start=1):
        if sl is None:
            continue
        mask = seg[sl] == k
        digits = len(str(order.get(int(col[k]), 1)))
        a = _anchor(mask, boxes[digits])
        out[k] = None if a is None else (a[0] + sl[0].start, a[1] + sl[1].start)
    return out


def merge_tiles(seg: np.ndarray, col: np.ndarray, bad: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Fusionne les tesselles `bad` avec une voisine : de même couleur si possible
    (l'image ne change pas), sinon celle qui partage le plus long bord. La plus
    petite rejoint la plus grande et prend sa couleur."""
    n = seg.max() + 1
    area = np.bincount(seg.ravel(), minlength=n)
    parent = np.arange(n)
    size = area.copy()

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    objs = ndi.find_objects(seg)
    for k in bad[np.argsort(area[bad], kind="stable")]:
        sl = objs[k - 1]
        if sl is None:
            continue
        sl = tuple(slice(max(s.start - 1, 0), s.stop + 1) for s in sl)
        sub = seg[sl]
        m = sub == k
        nb, cnt = np.unique(sub[ndi.binary_dilation(m) & ~m], return_counts=True)
        if len(nb) == 0:
            continue
        same = col[nb] == col[k]
        pick = nb[same][np.argmax(cnt[same])] if same.any() else nb[np.argmax(cnt)]
        ra, rb = find(int(k)), find(int(pick))
        if ra == rb:
            continue
        if size[ra] > size[rb]:
            ra, rb = rb, ra
        parent[ra] = rb
        size[rb] += size[ra]
    root = np.array([find(x) for x in range(n)])
    uniq, inv = np.unique(root[seg], return_inverse=True)
    return inv.reshape(seg.shape) + 1, np.concatenate([[palette.WHITE], col[uniq]])


def numbered_tiles(seg: np.ndarray, pix: np.ndarray, boxes: dict[int, Box], max_passes: int = 8):
    """Couleurs et positions des numéros, après fusion des tesselles trop petites."""
    col = vote(seg, pix)
    for _ in range(max_passes):
        pos = anchors(seg, col, boxes)
        bad = np.array([k for k, a in pos.items() if a is None], dtype=np.int64)
        if len(bad) == 0:
            return seg, col, pos
        seg, col = merge_tiles(seg, col, bad)
    raise RuntimeError(f"{len(bad)} tesselle(s) restent trop petites pour leur numéro")


def tile_polygons(seg: np.ndarray, ppm: int, tolerance_px: float = 0.6) -> dict[int, Polygon]:
    """Contour de chaque tesselle en mm (origine en bas à gauche de l'image).

    Les contours passent au milieu des pixels de bord : deux tesselles voisines
    partagent exactement la même frontière avant simplification."""
    h = seg.shape[0]
    polys = {}
    for k, sl in enumerate(ndi.find_objects(seg), start=1):
        if sl is None:
            continue
        mask = np.pad(seg[sl] == k, 1).astype(float)
        rings = []
        for cnt in find_contours(mask, 0.5):
            if len(cnt) < 4:
                continue
            xs = (cnt[:, 1] - 1 + sl[1].start + 0.5) / ppm
            ys = (h - (cnt[:, 0] - 1 + sl[0].start + 0.5)) / ppm
            ring = Polygon(np.column_stack([xs, ys])).simplify(tolerance_px / ppm)
            if not ring.is_empty and ring.area > 0:
                rings.append(ring)
        if not rings:
            continue
        rings.sort(key=lambda r: -r.area)
        outer = rings[0]
        holes = [r.exterior.coords for r in rings[1:] if outer.contains(r.representative_point())]
        poly = Polygon(outer.exterior.coords, holes)
        if not poly.is_valid:
            poly = make_valid(poly)
            if poly.geom_type != "Polygon":
                poly = max(getattr(poly, "geoms", [poly]), key=lambda g: g.area)
        polys[k] = poly
    return polys
