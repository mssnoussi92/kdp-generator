from kdp.generators import available, get


def test_rosette_registered():
    assert "rosette" in available()


def test_rosette_reproducible():
    g = get("rosette")
    a, b = g(42, {}), g(42, {})
    assert a.strokes[0].geom.equals(b.strokes[0].geom)
    assert len(a.regions) == len(b.regions)


def test_rosette_seeds_differ():
    g = get("rosette")
    assert not g(1, {}).strokes[0].geom.equals(g(2, {}).strokes[0].geom)


def test_rosette_fits_declared_size():
    p = get("rosette")(3, {"radius_mm": 50})
    minx, miny, maxx, maxy = p.strokes[0].geom.bounds
    assert minx >= -1e-6 and miny >= -1e-6
    assert maxx <= p.size[0] + 1e-6 and maxy <= p.size[1] + 1e-6


def test_rosette_has_no_microscopic_regions():
    # les sommets calés sur la grille évitent les zones parasites de ~1e-6 mm²
    for seed in range(10):
        p = get("rosette")(seed, {})
        assert min(r.area for r in p.regions) > 1e-3
