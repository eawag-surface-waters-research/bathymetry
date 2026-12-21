"""Areas from soundings and a shoreline: a cone with known area and volume, and awkward soundings."""
import numpy as np
import pytest
import shapely
from shapely.geometry import Point, box

from pipeline import outlines
from pipeline.common import load_registry
from pipeline.ofb_hypsometry import LAKES, OUT, area_below, lake_curve, read_soundings

RADIUS, DEPTH = 1000, 20
CONE = Point(0, 0).buffer(RADIUS, quad_segs=64)


def cone_soundings():
    x, y = (v.ravel() for v in np.meshgrid(np.arange(-1000, 1001, 25.0), np.arange(-1000, 1001, 25.0)))
    r = np.hypot(x, y)
    keep = r < RADIUS - 20
    return np.column_stack([x, y])[keep], (DEPTH * (1 - r / RADIUS))[keep]


def test_cone():
    depth, area = np.array(lake_curve(*cone_soundings(), CONE)).T
    assert list(depth) == list(range(DEPTH + 1)) and area[-1] == 0
    assert area == pytest.approx(CONE.area * (1 - depth / DEPTH) ** 2, abs=0.005 * CONE.area)
    assert np.trapezoid(area, depth) == pytest.approx(CONE.area * DEPTH / 3, rel=0.01)


def test_soundings_outside_the_lake_are_left_out():
    xy, depth = cone_soundings()
    more = np.vstack([xy, [[1500, 0], [0, -1200]]]), np.append(depth, [90, 90])
    assert lake_curve(*more, CONE) == lake_curve(xy, depth, CONE)


def test_island_is_not_lake():
    lake = box(0, 0, 100, 100) - box(40, 40, 60, 60)
    xy = np.array([[20.0, 50], [80, 50], [50, 20], [50, 80]])
    curve = lake_curve(xy, np.full(4, 5.0), lake)
    assert curve[0] == (0.0, 100 * 100 - 20 * 20) and curve[1][1] < curve[0][1]


def test_area_below():
    slope = np.array([10.0]), np.array([[0.0, 4.0, 8.0]])
    assert [area_below(*slope, z) for z in (0, 4, 8)] == [10, 5, 0]
    # Flat, and flat along one side
    assert [area_below(np.array([10.0]), np.full((1, 3), 5.0), z) for z in (4, 5, 6)] == [10, 10, 0]
    assert area_below(np.array([10.0]), np.array([[4.0, 0, 4]]), 2) == 7.5
    assert area_below(np.array([10.0]), np.array([[0.0, 4, 0]]), 2) == 2.5


def test_read_soundings(tmp_path):
    """Decimal commas, a byte order mark, repeated positions, negative depths and other lakes."""
    path = tmp_path / "soundings.tab"
    rows = ["code_gene\tnom_bdcarthage\tdtg_bathy\tlon\tlat\tprof", "A1\tLac\t\t6,3\t46,8\t10,5",
            "A1\tLac\t\t6,3\t46,8\t11,5", "A1\tLac\t\t6,31\t46,8\t-1", "B2\tAutre\t\t6,3\t46,8\t99"]
    path.write_text("\n".join(rows), encoding="utf-8-sig")
    row, = read_soundings(path, ["A1"]).itertuples(index=False)
    where = shapely.get_coordinates(outlines.to_laea(shapely.points([6.3], [46.8])))[0]
    assert row.depth == 11 and (row.x, row.y) == pytest.approx(tuple(where))


@pytest.mark.parametrize("lake_id", LAKES)
def test_registry_uses_the_curves(lake_id):
    lake = next(l for l in load_registry() if l["id"] == lake_id)
    dataset, = (d for d in lake["datasets"] if d["type"] == "hypsometry")
    assert dataset["source"].endswith(f"ofb/{lake_id}.csv") and dataset["note"]
    depth, area = np.genfromtxt(OUT / f"{lake_id}.csv", delimiter=",", skip_header=1, usecols=(0, 1)).T
    assert (np.diff(depth) > 0).all() and (np.diff(area) <= 0).all()
