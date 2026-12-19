from kdp.generators import available, get


def test_rosette_registered():
    assert "rosette" in available()


def test_builtin_generators_load_after_a_foreign_registration():
    # un générateur enregistré avant le premier get() ne doit pas masquer les autres
    import importlib

    import kdp.generators as reg

    saved = dict(reg._REGISTRY)
    try:
        reg._REGISTRY.clear()
        reg._loaded = False
        for name in [m for m in list(__import__("sys").modules) if m.startswith("kdp.generators.")]:
            del __import__("sys").modules[name]
        reg.register("test-foreign")(lambda seed, params, frame=None: None)
        assert "rosette" in reg.available()
    finally:
        reg._REGISTRY.clear()
        reg._REGISTRY.update(saved)
        reg._loaded = True
        importlib.invalidate_caches()


def test_rosette_reproducible():
    g = get("rosette")
    a, b = g(42, {}), g(42, {})
    assert a.lines[0].geom.equals(b.lines[0].geom)
    assert len(a.regions) == len(b.regions)


def test_rosette_seeds_differ():
    g = get("rosette")
    assert not g(1, {}).lines[0].geom.equals(g(2, {}).lines[0].geom)


def test_rosette_fits_declared_size():
    p = get("rosette")(3, {"radius_mm": 50})
    minx, miny, maxx, maxy = p.lines[0].geom.bounds
    assert minx >= -1e-6 and miny >= -1e-6
    assert maxx <= p.size[0] + 1e-6 and maxy <= p.size[1] + 1e-6


def test_rosette_has_no_microscopic_regions():
    # les sommets calés sur la grille évitent les zones parasites de ~1e-6 mm²
    for seed in range(10):
        p = get("rosette")(seed, {})
        assert min(r.area for r in p.regions) > 1e-3
