"""Areas from depth contours that are complete, cut at a dam, split up, or only drawn for part of the lake."""
import numpy as np
import pytest
from shapely.geometry import LineString, box

from pipeline.common import load_registry
from pipeline.vector25_hypsometry import LAKES, OUT, lake_curve, with_whole_metres


def square(half, x=0, y=0):
    return LineString(box(x - half, y - half, x + half, y + half).exterior)


SHORE = [square(100)]


def test_closed_contours():
    levels, dropped = lake_curve(SHORE, {10.0: [square(50)], 20.0: [square(10)]})
    assert levels == [(0.0, 40000), (10.0, 10000), (20.0, 400)] and dropped == []


def test_contour_cut_at_dam_is_closed():
    """Open on the east side, where the dam is."""
    contour = LineString([(100, 50), (-50, 50), (-50, -50), (100, -50)])
    levels, _ = lake_curve([square(100)], {10.0: [contour], 20.0: [square(10)]})
    assert levels[1] == (10.0, 150 * 100)


def test_contour_in_two_pieces_is_joined():
    """The ends of each piece are nearer to each other than to the other piece."""
    top = LineString([(-15, 25), (-50, 25), (-50, 50), (50, 50), (50, 25), (15, 25)])
    bottom = LineString([(-15, -25), (-50, -25), (-50, -50), (50, -50), (50, -25), (15, -25)])
    levels, dropped = lake_curve(SHORE, {10.0: [top, bottom], 20.0: [square(10)]})
    assert dropped == [] and levels[1][1] > 5000  # both pieces and the middle


def test_partial_contour_is_left_out():
    bay = LineString([(-60, 60), (-60, 80), (-40, 80), (-40, 60)])
    levels, dropped = lake_curve(SHORE, {5.0: [bay], 10.0: [square(50)], 20.0: [square(10)]})
    assert [d for d, _ in levels] == [0, 10, 20] and dropped == [5]


def test_fragment_is_not_the_deepest_contour():
    levels, dropped = lake_curve(SHORE, {10.0: [square(50)], 20.0: [LineString([(-10, 0), (0, 1), (10, 0)])]})
    assert [d for d, _ in levels] == [0, 10] and dropped == [20]


def test_island_and_two_basins():
    levels, _ = lake_curve([square(100), square(10)], {10.0: [square(20, x=-50), square(20, x=50)]})
    assert levels == [(0.0, 40000 - 400), (10.0, 2 * 1600)]


def test_whole_metres_are_interpolated():
    assert with_whole_metres([(0.0, 100.0), (2.5, 50.0)]) == [
        (0.0, 100.0, False), (1.0, 80.0, True), (2.0, 60.0, True), (2.5, 50.0, False)]


@pytest.mark.parametrize("lake_id", LAKES)
def test_registry_uses_the_curves(lake_id):
    lake = next(l for l in load_registry() if l["id"] == lake_id)
    dataset, = (d for d in lake["datasets"] if d["type"] == "hypsometry")
    assert dataset["source"].endswith(f"vector25/{lake_id}.csv") and dataset["note"]
    depth, area = np.genfromtxt(OUT / f"{lake_id}.csv", delimiter=",", skip_header=1, usecols=(0, 1)).T
    assert (np.diff(depth) > 0).all() and (np.diff(area) <= 0).all()
