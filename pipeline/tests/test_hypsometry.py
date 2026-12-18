import json

import numpy as np
import pytest

from pipeline import hypsometry as h

DEPTH = [0, 1, 2, 3, 4]
AREA = [100.0, 80.0, 60.0, 40.0, 0.0]
BELOW = h.integrate_volume(DEPTH, AREA)  # [230, 140, 70, 20, 0]


def test_integrate_volume():
    assert BELOW == [230.0, 140.0, 70.0, 20.0, 0.0]


@pytest.mark.parametrize(
    "volume, warning",
    [
        (BELOW, None),                                   # volume below depth (wanted)
        ([230 - v for v in BELOW], None),                # cumulative from the surface (Bavarian files)
        ([90, 70, 50, 30, 0], "segments"),               # per-layer segments (Arendsee)
        ([5, 4, 3, 2, 1], "inconsistent"),               # nonsense -> integrated
        ([None] * 5, "not provided"),
    ],
)
def test_volume_conventions(volume, warning):
    vol, warnings = h.fix_volume(DEPTH, AREA, volume)
    assert vol[0] == pytest.approx(230, rel=0.25)
    assert vol[-1] == pytest.approx(0, abs=1e-9)
    assert (warning is None and not warnings) or (warning in warnings[0])


def test_normalise_sorts_flips_and_drops_nulls():
    raw = {"depth": [-2, None, 0, -1], "area": [60, 5, 100, 80], "volume": None, "interpolated": [False, True, False, True]}
    c = h.normalise(raw)
    assert c["depth"] == [0, 1, 2]
    assert c["area"] == [100, 80, 60]
    assert c["interpolated"] == [False, True, False]
    assert c["stats"]["max_depth"] == 2
    assert c["volume"][0] == 0 and c["volume"][-1] == c["stats"]["volume"]
    assert c["volume"] == sorted(c["volume"])  # grows with depth


def test_read_datalakes_all_layouts(tmp_path):
    strings = {"id": 1, "Depth": {"values": ["0", "1", "2"], "unit": "m"}, "Area": {"values": ["100", "50", "0"], "unit": "m2"},
               "Volume": {"values": ["100", "25", "0"], "unit": "m3"}, "Interpolated": {"values": ["false", "true", "false"], "unit": ""},
               "(1/A)dA/dz": {"values": ["null", "0.5", "null"], "unit": "m-1"}, "Source": "x"}
    total = {"id": 2, "Depth": {"values": [0, 1, 2], "unit": "m"}, "Area": {"values": [100, 50, 0], "unit": "m2"},
             "Volume Total": {"values": [100, 25, 0], "unit": "m3"}, "Interpolated": {"values": ["false"] * 3, "unit": ""}}
    for d in (strings, total):
        p = tmp_path / f"{d['id']}.json"
        p.write_text(json.dumps(d))
        c = h.normalise(h.read_datalakes(p))
        assert c["depth"] == [0, 1, 2] and c["volume"] == [0, 75, 100] and not c["warnings"]


def test_read_csv_with_units(tmp_path):
    p = tmp_path / "c.csv"
    p.write_text("Tiefe,Flaeche\n0,1.0\n10,0.5\n20,0\n")
    c = h.normalise(h.read_csv(p, {"depth": "Tiefe", "area": "Flaeche"}, {"area": 1e6}))
    assert c["area"] == [1e6, 5e5, 0]
    assert c["volume"][-1] == pytest.approx(1e7)


def test_from_dem_cone():
    # 100 x 100 cells of 1 m2, depth = 10 at centre falling to 0 at radius 50: a cone of volume pi r^2 h / 3
    y, x = np.mgrid[-50:50, -50:50] + 0.5
    depth = np.clip(10 * (1 - np.hypot(x, y) / 50), 0, None)
    depth[np.hypot(x, y) > 50] = np.nan
    c = h.from_dem(depth, pixel_area=1.0)
    assert c["volume"][-1] == pytest.approx(np.pi * 50 ** 2 * 10 / 3, rel=0.02)
    assert c["area"][0] == pytest.approx(np.pi * 50 ** 2, rel=0.02)


def test_csv_and_legacy_render():
    c = h.normalise({"depth": DEPTH, "area": AREA, "volume": None, "interpolated": None})
    lines = h.to_csv(c).splitlines()
    assert lines[0] == "depth_m,area_m2,volume_m3,interpolated"
    assert lines[1] == "0,100,0,false"
    assert lines[-1] == "4,0,230,false"
    legacy = h.to_legacy({"id": 9}, c, "src")
    assert legacy["Depth"]["values"] == c["depth"] and legacy["Source"] == "src"
    assert legacy["Volume"]["values"] == [230, 140, 70, 20, 0]  # legacy keeps volume below depth
