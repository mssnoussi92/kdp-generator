"""Palette nommée des coloriages par numéros, conversions de couleurs.

Le numéro d'une couleur est attribué page par page (1 = la plus fréquente) ;
son nom, lui, est fixe : il renvoie aux feutres ou crayons de la lectrice.
"""

from __future__ import annotations

import numpy as np

WHITE = 0  # indice de la couleur « case laissée blanche »

# Couleurs courantes d'un set de 36 feutres ou crayons. White = case laissée vide.
PALETTE: list[tuple[str, tuple[int, int, int]]] = [
    ("White", (255, 255, 255)),
    ("Black", (25, 25, 25)),
    ("Dark Gray", (90, 90, 90)),
    ("Gray", (150, 150, 150)),
    ("Light Gray", (205, 205, 205)),
    ("Dark Brown", (90, 55, 30)),
    ("Brown", (145, 95, 55)),
    ("Tan", (210, 170, 120)),
    ("Peach", (250, 205, 170)),
    ("Dark Red", (150, 20, 30)),
    ("Red", (220, 40, 40)),
    ("Orange", (245, 130, 30)),
    ("Yellow", (250, 220, 40)),
    ("Light Yellow", (252, 240, 160)),
    ("Lime", (160, 210, 60)),
    ("Green", (50, 150, 60)),
    ("Dark Green", (25, 85, 45)),
    ("Teal", (30, 140, 140)),
    ("Light Blue", (140, 200, 235)),
    ("Blue", (40, 100, 200)),
    ("Dark Blue", (20, 40, 110)),
    ("Purple", (110, 60, 150)),
    ("Lavender", (185, 160, 220)),
    ("Pink", (245, 160, 190)),
    ("Magenta", (200, 40, 120)),
    # tons ajoutés pour les œuvres : papier, bleus et verts désaturés
    ("Cream", (245, 236, 210)),
    ("Beige", (222, 200, 160)),
    ("Olive", (125, 125, 55)),
    ("Steel Blue", (70, 105, 145)),
    ("Sky Blue", (95, 160, 215)),
    ("Navy", (25, 45, 80)),
    ("Mint", (160, 215, 185)),
    ("Salmon", (240, 135, 115)),
    ("Light Brown", (185, 135, 85)),
    ("Plum", (75, 40, 85)),
    ("Blue Gray", (135, 155, 175)),
]
NAMES = [n for n, _ in PALETTE]
RGB = np.array([c for _, c in PALETTE], dtype=float)


def srgb_to_lab(rgb) -> np.ndarray:
    """sRGB 0..255 → CIE Lab (D65)."""
    c = np.asarray(rgb, dtype=float) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    m = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = c @ m.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


LAB = srgb_to_lab(RGB)


def nearest(lab: np.ndarray, allowed: list[int] | None = None) -> np.ndarray:
    """Indice de palette le plus proche (distance Lab) pour chaque couleur de `lab` (N x 3)."""
    pal = LAB if allowed is None else LAB[allowed]
    out = np.empty(len(lab), dtype=np.int64)
    for s in range(0, len(lab), 200_000):
        ch = lab[s : s + 200_000]
        out[s : s + 200_000] = ((ch[:, None, :] - pal[None]) ** 2).sum(-1).argmin(1)
    return out if allowed is None else np.asarray(allowed)[out]


def nearest_limited(lab: np.ndarray, max_colors: int) -> np.ndarray:
    """Comme `nearest`, mais limité aux `max_colors` couleurs les plus présentes."""
    first = nearest(lab)
    counts = np.bincount(first, minlength=len(PALETTE))
    keep = sorted(int(k) for k in np.argsort(-counts)[:max_colors] if counts[k] > 0)
    return nearest(lab, keep)


_LUT_BITS = 6  # 64 niveaux par canal : écart de couleur négligeable, 40 fois plus rapide


def _lut_lab() -> np.ndarray:
    step = 256 // (1 << _LUT_BITS)
    v = np.arange(1 << _LUT_BITS) * step + step / 2
    grid = np.stack(np.meshgrid(v, v, v, indexing="ij"), -1).reshape(-1, 3)
    return srgb_to_lab(grid)


def image_to_palette(rgb: np.ndarray, max_colors: int) -> np.ndarray:
    """Indice de palette de chaque pixel d'une image RGB (H x W x 3, uint8), limité
    aux `max_colors` couleurs les plus présentes. Passe par une table de 64³ teintes."""
    q = (rgb >> (8 - _LUT_BITS)).astype(np.int64)
    code = (q[..., 0] << (2 * _LUT_BITS)) | (q[..., 1] << _LUT_BITS) | q[..., 2]
    lut_lab = _lut_lab()
    used = np.unique(code)
    first = nearest(lut_lab[used])
    counts = np.bincount(first, weights=np.bincount(code.ravel(), minlength=len(lut_lab))[used], minlength=len(PALETTE))
    keep = sorted(int(k) for k in np.argsort(-counts)[:max_colors] if counts[k] > 0)
    lut = np.zeros(len(lut_lab), dtype=np.int64)
    lut[used] = nearest(lut_lab[used], keep)
    return lut[code]


def rgb_to_cmyk(rgb) -> tuple[float, float, float, float]:
    """Conversion simple RGB → CMYK (sans profil ICC), suffisante pour une couverture."""
    r, g, b = (v / 255.0 for v in rgb)
    k = 1 - max(r, g, b)
    if k >= 1 - 1e-9:
        return (0.0, 0.0, 0.0, 1.0)
    return ((1 - r - k) / (1 - k), (1 - g - k) / (1 - k), (1 - b - k) / (1 - k), k)


def gray_level(rgb, lightest: float = 0.10, darkest: float = 0.95) -> float:
    """Niveau de noir (K) qui rend la clarté d'une couleur en noir et blanc."""
    return float(np.clip(1 - lightness(rgb) / 100.0, lightest, darkest))


def lightness(rgb) -> float:
    """Clarté L* (0 noir, 100 blanc)."""
    return float(srgb_to_lab(np.asarray(rgb, dtype=float))[0])
