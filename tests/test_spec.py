import pytest

from kdp.book.spec import CoverSpec, InteriorSpec, Paper, gutter_for, spine_width


@pytest.mark.parametrize(
    "pages, gutter",
    [(24, 0.375), (150, 0.375), (151, 0.5), (300, 0.5), (301, 0.625), (500, 0.625), (501, 0.75), (701, 0.875), (828, 0.875)],
)
def test_gutter_table(pages, gutter):
    assert gutter_for(pages) == gutter


def test_gutter_too_many_pages():
    with pytest.raises(ValueError):
        gutter_for(829)


def test_page_size_with_and_without_bleed():
    assert (InteriorSpec(bleed=False).page_w, InteriorSpec(bleed=False).page_h) == (8.5, 11.0)
    s = InteriorSpec(trim_w=6, trim_h=9, bleed=True, page_count=24)
    assert (s.page_w, s.page_h) == (6.125, 9.25)  # exemple de l'aide KDP


def test_page_count_rules():
    with pytest.raises(ValueError):
        InteriorSpec(page_count=23)
    with pytest.raises(ValueError):
        InteriorSpec(page_count=22)
    with pytest.raises(ValueError):
        InteriorSpec(page_count=592)  # 8,5 x 11 blanc : 590 maximum
    InteriorSpec(page_count=590)


@pytest.mark.parametrize(
    "paper, lo, hi",
    [(Paper.WHITE, 24, 590), (Paper.CREAM, 24, 550), (Paper.STANDARD_COLOR, 72, 600), (Paper.PREMIUM_COLOR, 24, 590)],
)
def test_page_limits_by_paper(paper, lo, hi):
    InteriorSpec(paper=paper, page_count=lo)
    InteriorSpec(paper=paper, page_count=hi)
    with pytest.raises(ValueError):
        InteriorSpec(paper=paper, page_count=lo - 2)
    with pytest.raises(ValueError):
        InteriorSpec(paper=paper, page_count=hi + 2)


def test_live_area_gutter_side():
    s = InteriorSpec(page_count=100)
    recto, verso = s.live_area(0), s.live_area(1)
    assert recto.x == pytest.approx(0.375)  # reliure à gauche sur un recto
    assert verso.x == pytest.approx(0.25)
    assert verso.x1 == pytest.approx(8.5 - 0.375)


def test_trim_box_bleed_on_outside_edge():
    s = InteriorSpec(bleed=True, page_count=24)
    assert s.trim_box(0).x == 0  # recto : fond perdu à droite
    assert s.trim_box(1).x == 0.125  # verso : fond perdu à gauche
    assert s.live_area(0).y == pytest.approx(0.125 + 0.375)


def test_spine_and_cover_size():
    assert spine_width(100, Paper.WHITE) == pytest.approx(0.2252)
    assert spine_width(100, Paper.CREAM) == pytest.approx(0.25)
    c = CoverSpec(8.5, 11, 100)
    assert c.width == pytest.approx(0.125 + 8.5 + 0.2252 + 8.5 + 0.125)
    assert c.height == pytest.approx(11.25)
    assert c.front.x == pytest.approx(0.125 + 8.5 + 0.2252)


def test_spine_text_threshold():
    assert not CoverSpec(8.5, 11, 78).spine_text_allowed
    assert CoverSpec(8.5, 11, 80).spine_text_allowed
