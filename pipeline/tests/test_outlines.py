from shapely.affinity import translate
from shapely.geometry import MultiPolygon, Point, box

from pipeline import outlines


def lake(geom_m):
    """Shape in metres, moved to the Alps and returned in lon/lat."""
    return outlines.to_wgs84(translate(geom_m, 4_100_000, 2_600_000))


def label_m(geom_m):
    return translate(outlines.to_laea(outlines.label_point(lake(geom_m))), -4_100_000, -2_600_000)


def test_label_point_of_curved_lake_is_in_open_water():
    # Half ring: its centroid is on land
    ring = Point(0, 0).buffer(10_000).difference(Point(0, 0).buffer(8_000)).intersection(box(-10_000, 0, 10_000, 10_000))
    assert not ring.contains(ring.centroid)
    pt = label_m(ring)
    assert ring.contains(pt)
    assert ring.boundary.distance(pt) > 700  # 1000 m is the most possible


def test_label_point_of_long_lake_is_near_the_middle():
    # Slightly wider at one end, which must not pull the marker there
    long = box(0, 0, 10_000, 1_000).union(box(9_000, -100, 10_000, 1_100))
    assert abs(label_m(long).x - 5_000) < 1_000


def test_label_point_avoids_islands_and_uses_largest_part():
    ring = Point(0, 0).buffer(3_000).difference(Point(0, 0).buffer(1_000))
    pt = label_m(MultiPolygon([ring, box(8_000, 0, 8_500, 500)]))
    assert ring.contains(pt)
    assert ring.boundary.distance(pt) > 500


def test_subtract_cuts_out_other_lake_and_drops_slivers():
    whole = box(0, 0, 10_000, 2_000)
    other = box(6_000, 20, 10_000, 1_980).union(box(6_000, -50, 6_100, 2_050))  # shoreline 20 m off, crossing
    rest = outlines.to_laea(outlines.subtract(lake(whole), [lake(other)]))
    assert rest.geom_type == "Polygon"
    assert abs(rest.area - 6_000 * 2_000) < 1_000
