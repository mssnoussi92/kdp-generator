import numpy as np
import pytest
from PIL import Image, ImageDraw

from kdp.book.build import build_book
from kdp.book.config import BookConfig, QAConfig
from kdp.book.qa import check_page
from kdp.generators import get
from kdp.geom import palette
from kdp.geom import tessellate as ts
from kdp.page import Fill, Frame, Label
from kdp.render.text import label_box

FAST = {"ppm": 5, "tile_mm": 5.0, "max_colors": 8}


def synthetic(path, size=(600, 800)):
    """Image de test : fond dégradé, disques de couleur, bandeau et lettres épaisses."""
    w, h = size
    img = Image.new("RGB", size)
    a = np.asarray(img).copy()
    a[..., 2] = np.linspace(120, 230, h, dtype=np.uint8)[:, None]
    a[..., 1] = 160
    img = Image.fromarray(a)
    d = ImageDraw.Draw(img)
    d.ellipse((60, 80, 300, 320), fill=(220, 40, 40))
    d.ellipse((330, 380, 560, 610), fill=(250, 220, 40))
    d.rectangle((0, h - 140, w, h), fill=(25, 25, 25))
    d.rectangle((80, h - 120, 140, h - 20), fill=(255, 255, 255))  # « I » blanc
    d.rectangle((200, h - 120, 330, h - 20), fill=(245, 130, 30))
    img.save(path)
    return str(path)


@pytest.fixture(scope="module")
def portrait(tmp_path_factory):
    return synthetic(tmp_path_factory.mktemp("img") / "portrait.png")


@pytest.fixture(scope="module")
def page(portrait):
    return get("mosaic-art")(1, {"image": portrait, "title": "Test", **FAST}, Frame(120, 160))


def test_mosaic_is_printed_one_to_one_and_fits(page):
    assert not page.scalable and page.rotation == 0
    assert page.size[0] <= 120 + 1e-6 and page.size[1] <= 160 + 1e-6
    assert check_page(page, 1.0, QAConfig(), Frame(120, 160)) == []


def test_every_number_fits_its_tile(page):
    numbers = [lb for lb in page.labels if lb.within is not None and abs(lb.within.area - 22.0) > 1e-6]
    assert len(numbers) > 100
    for lb in numbers:
        assert lb.size_pt >= 7
        assert lb.within.buffer(-0.13).contains(label_box(lb)), lb.text


def test_numbers_follow_frequency(page):
    tiles = [lb for lb in page.labels if lb.within is not None and abs(lb.within.area - 22.0) > 1e-6]
    counts = {}
    for lb in tiles:
        counts[int(lb.text)] = counts.get(int(lb.text), 0) + 1
    ranks = sorted(counts)
    assert ranks == list(range(1, len(ranks) + 1))
    assert counts[1] == max(counts.values())


def test_solution_and_colored_layers(page):
    assert page.solution is not None and page.colored is not None
    assert all(f.color[:3] == (0, 0, 0) for f in page.solution.fills)
    assert all(f.color[3] >= 0.1 for f in page.solution.fills)
    assert any(f.color[:3] != (0, 0, 0) for f in page.colored.fills if isinstance(f, Fill))


def test_mosaic_is_deterministic(portrait, page):
    again = get("mosaic-art")(99, {"image": portrait, "title": "Test", **FAST}, Frame(120, 160))
    assert again.meta["tiles"] == page.meta["tiles"]
    assert [lb.text for lb in again.labels] == [lb.text for lb in page.labels]


def test_landscape_art_turns_a_quarter(tmp_path):
    img = synthetic(tmp_path / "wide.png", size=(900, 500))
    p = get("mosaic-art")(1, {"image": img, **FAST}, Frame(120, 160))
    assert p.rotation == 90
    assert p.printed_size[0] <= 120 + 1e-6 and p.printed_size[1] <= 160 + 1e-6


def test_merge_prefers_same_colour_neighbour():
    seg = np.array([[1, 1, 2, 3], [1, 1, 2, 3]])
    col = np.array([0, 5, 5, 7])
    seg2, col2 = ts.merge_tiles(seg, col, np.array([2]))
    assert seg2.max() == 2  # la tesselle 2 a rejoint la 1 (même couleur), pas la 3
    assert sorted(col2[1:].tolist()) == [5, 7]


def test_palette_mapping_matches_exact_colours():
    rgb = np.array([[palette.RGB[palette.NAMES.index("Red")], palette.RGB[palette.NAMES.index("Navy")]]], dtype=np.uint8)
    idx = palette.image_to_palette(rgb, 36)
    assert [palette.NAMES[i] for i in idx[0]] == ["Red", "Navy"]


def test_book_of_mosaics_builds(tmp_path, portrait):
    cfg = BookConfig.from_dict(
        dict(
            title="Mosaics",
            format={"trim": [6, 9]},
            sections=[{"generator": "mosaic-art", "params": FAST, "items": [{"image": portrait, "title": f"N{i}"} for i in range(8)]}],
            qa={"max_attempts": 1},
            cover={"art": {"generator": "mosaic-art", "layer": "colored", "params": {"image": portrait, **FAST}}},
        )
    )
    res = build_book(cfg, tmp_path)
    # 2 pages fixes + 8 x (dessin + verso) + titre des solutions + 8 solutions, arrondi au pair
    assert res.page_count == 28
