import pikepdf
import pytest
from shapely.geometry import LineString, box

from kdp.book.build import build_book
from kdp.book.config import BookConfig
from kdp.book.layout import sequence
from kdp.book.qa import QAConfig, check_page, unembedded_fonts
from kdp.generators import _REGISTRY, register
from kdp.page import Page, Stroke
from kdp.units import inch_to_pt


@pytest.fixture(scope="module")
def solved_generator():
    name = "test-square-with-solution"
    if name not in _REGISTRY:

        @register(name)
        def _gen(seed, params):
            sq = box(0, 0, 100, 100)
            sol = Page([Stroke(LineString([(0, 0), (100, 100)]))], (100, 100))
            return Page([Stroke(sq.exterior)], (100, 100), regions=[sq], solution=sol, meta={"seed": seed})

    return name


def cfg(**kw):
    base = dict(title="Test", author="Moi", seed=1, sections=[{"generator": "rosette", "count": 3}])
    base.update(kw)
    return BookConfig.from_dict(base)


def test_build_produces_kdp_conformant_pdfs(tmp_path):
    res = build_book(cfg(), tmp_path)
    assert res.page_count == 24  # complété jusqu'au minimum KDP
    with pikepdf.open(res.interior) as pdf:
        assert len(pdf.pages) == 24
        mb = [float(v) for v in pdf.pages[0].MediaBox]
        assert mb[2] == pytest.approx(inch_to_pt(8.5)) and mb[3] == pytest.approx(inch_to_pt(11))
        assert not unembedded_fonts(pdf)
    with pikepdf.open(res.cover) as pdf:
        mb = [float(v) for v in pdf.pages[0].MediaBox]
        assert mb[2] == pytest.approx(inch_to_pt(17 + 0.25 + 24 * 0.002252), abs=0.01)
        assert not unembedded_fonts(pdf)


def test_build_is_reproducible(tmp_path):
    a = build_book(cfg(), tmp_path / "a")
    b = build_book(cfg(), tmp_path / "b")
    assert a.seeds == b.seeds


def test_bleed_boxes(tmp_path):
    res = build_book(cfg(format={"bleed": True}), tmp_path)
    with pikepdf.open(res.interior) as pdf:
        recto, verso = pdf.pages[0], pdf.pages[1]
        assert float(recto.MediaBox[2]) == pytest.approx(inch_to_pt(8.625))
        assert float(recto.TrimBox[0]) == 0
        assert float(verso.TrimBox[0]) == pytest.approx(inch_to_pt(0.125))


def test_arts_on_recto_with_blank_backs():
    c = cfg()
    arts = [Page([], (1, 1)) for _ in range(3)]
    slots = sequence(c, arts)
    for i, s in enumerate(slots):
        if s.kind == "art":
            assert i % 2 == 0 and slots[i + 1].kind == "blank"


def test_solutions_section(solved_generator, tmp_path):
    c = cfg(sections=[{"generator": solved_generator, "count": 2}])
    arts = [Page([], (1, 1), solution=Page([], (1, 1))) for _ in range(2)]
    kinds = [s.kind for s in sequence(c, arts)]
    assert kinds.count("solution") == 2 and "solutions_title" in kinds
    build_book(c, tmp_path)


def test_page_qa():
    sq = box(0, 0, 1, 1)  # 1 mm²
    p = Page([Stroke(sq.exterior, width_mm=0.1)], (1, 1), regions=[sq])
    problems = check_page(p, scale=1.0, qa=QAConfig())
    assert any("fin" in x for x in problems) and any("mm²" in x for x in problems)
    p.strokes[0].width_mm = 0.3
    assert check_page(p, scale=3.0, qa=QAConfig()) == []  # 9 mm² une fois agrandi
