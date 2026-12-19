import pikepdf
import pytest
from shapely.geometry import LineString, box

from kdp.book.build import BuildError, build_book
from kdp.book.config import BookConfig
from kdp.book.layout import blank_run_problems, sequence
from kdp.book.qa import QAConfig, check_page, unembedded_fonts
from kdp.generators import _REGISTRY, register
from kdp.page import Frame, Label, Line, Page, gray
from kdp.units import inch_to_pt


@pytest.fixture(scope="module")
def solved_generator():
    name = "test-square-with-solution"
    if name not in _REGISTRY:

        @register(name)
        def _gen(seed, params, frame=None):
            sq = box(0, 0, 100, 100)
            sol = Page([Line(LineString([(0, 0), (100, 100)]))], (100, 100))
            return Page([Line(sq.exterior)], (100, 100), regions=[sq], solution=sol, meta={"seed": seed})

    return name


def cfg(**kw):
    # 8 dessins : assez pour ne pas finir sur plus de 10 pages blanches (règle KDP)
    base = dict(title="Test", author="Moi", seed=1, sections=[{"generator": "rosette", "count": 8}])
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
    c = cfg(sections=[{"generator": solved_generator, "count": 6}])
    arts = [Page([], (1, 1), solution=Page([], (1, 1))) for _ in range(6)]
    kinds = [s.kind for s in sequence(c, arts)]
    assert kinds.count("solution") == 6 and "solutions_title" in kinds
    build_book(c, tmp_path)


def test_page_qa():
    sq = box(0, 0, 1, 1)  # 1 mm²
    p = Page([Line(sq.exterior, width_mm=0.1)], (1, 1), regions=[sq])
    problems = check_page(p, scale=1.0, qa=QAConfig())
    assert any("fin" in x for x in problems) and any("mm²" in x for x in problems)
    p.items[0].width_mm = 0.3  # au-dessus de 0,75 pt
    assert check_page(p, scale=3.0, qa=QAConfig()) == []  # 9 mm² une fois agrandi


def test_page_qa_labels_and_grays():
    cell = box(0, 0, 3, 3)
    ok = Label("7", 1.5, 1.5, within=cell)
    too_small = Label("8", 1.5, 1.5, size_pt=6)
    wide = Label("12", 1.0, 1.5, within=box(0, 0, 1.6, 3))  # deux chiffres dans 1,6 mm
    p = Page([Line(cell.exterior, width_mm=0.3), ok, too_small, wide], (3, 3), scalable=False)
    problems = check_page(p, 1.0, QAConfig(), Frame(10, 10))
    assert any("6 pt" in x or "7 pt" in x for x in problems)
    assert any("débordent" in x for x in problems)
    pale = Page([Line(cell.exterior, width_mm=0.3, color=gray(0.05))], (3, 3))
    assert any("gris" in x for x in check_page(pale, 1.0, QAConfig()))
    red = Page([Line(cell.exterior, width_mm=0.3, color=(0, 1, 1, 0))], (3, 3))
    assert any("CMY" in x for x in check_page(red, 1.0, QAConfig()))
    assert not any("CMY" in x for x in check_page(red, 1.0, QAConfig(), bw=False))


def test_unscaled_page_must_fit_frame():
    p = Page([], (210, 280), scalable=False)
    assert any("zone utile" in x for x in check_page(p, 1.0, QAConfig(), Frame(200, 266)))


def test_trailing_blank_pages_rejected(tmp_path):
    # 3 dessins : 2 pages fixes + 6 pages, puis 16 pages blanches pour atteindre 24
    with pytest.raises(BuildError, match="pages blanches"):
        build_book(cfg(sections=[{"generator": "rosette", "count": 3}]), tmp_path)


def test_blank_run_rule():
    from kdp.book.layout import Slot

    mid = [Slot("art")] + [Slot("blank")] * 5 + [Slot("art")]
    assert blank_run_problems(mid) and "page 2" in blank_run_problems(mid)[0]
    assert not blank_run_problems([Slot("art")] + [Slot("blank")] * 10)
    assert blank_run_problems([Slot("art")] + [Slot("blank")] * 11)


def test_standard_color_pads_to_72_pages():
    c = cfg(format={"paper": "standard_color"})
    arts = [Page([], (1, 1)) for _ in range(30)]
    assert len(sequence(c, arts)) == 72


def test_section_items_give_one_drawing_each():
    c = cfg(sections=[{"generator": "rosette", "params": {"levels": 5}, "items": [{"radius_mm": 40}, {"radius_mm": 60}]}])
    sec = c.sections[0]
    assert sec.count == 2
    assert sec.params_for(1) == {"levels": 5, "radius_mm": 60}


def test_spine_text_never_below_7pt(tmp_path):
    from kdp.book.spec import spine_text_size

    # 80 pages blanches : dos de 0,18 po, trop étroit pour 7 pt
    assert spine_text_size(80 * 0.002252, 0.01, 11) is None
    size = spine_text_size(300 * 0.002252, 0.01, 11)
    assert size is not None and size >= 7
    res = build_book(cfg(sections=[{"generator": "rosette", "count": 40}]), tmp_path)
    assert res.page_count >= 80 and any("dos" in w for w in res.warnings)
