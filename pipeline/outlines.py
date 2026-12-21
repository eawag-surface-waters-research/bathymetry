"""Lake outlines from EU-Hydro (EPSG:3035) or a GeoJSON file, output in EPSG:4326."""
import json
from functools import lru_cache

import geopandas as gpd
import pyogrio
import numpy as np
import shapely
from pyproj import Transformer
from shapely import force_2d, set_precision
from shapely.geometry import mapping, shape
from shapely.ops import polylabel, unary_union

from .common import EU_HYDRO, EU_HYDRO_LAYER, ROOT

LAEA = "EPSG:3035"
WGS84 = "EPSG:4326"
_TO_WGS84 = Transformer.from_crs(LAEA, WGS84, always_xy=True)
_TO_LAEA = Transformer.from_crs(WGS84, LAEA, always_xy=True)


def _reprojector(transformer):
    def fn(geom):
        return shapely.transform(force_2d(geom),
                                 lambda xy: np.column_stack(transformer.transform(xy[:, 0], xy[:, 1])))
    return fn


to_wgs84 = _reprojector(_TO_WGS84)
to_laea = _reprojector(_TO_LAEA)

# Alpine region (lon/lat) used to limit EU-Hydro reads during matching
ALPINE_BBOX = (4.5, 43.0, 17.5, 49.5)
EU_COLUMNS = ["OBJECT_ID", "NAM", "REX", "ALTITUDE", "AREA_GEO"]


def read_eu_hydro(object_ids=None, bbox=None):
    """EU-Hydro polygons, optionally filtered by OBJECT_ID list or lon/lat bbox. CRS 3035."""
    kwargs = {"layer": EU_HYDRO_LAYER, "columns": EU_COLUMNS}
    if object_ids:
        quoted = ",".join("'" + str(i).replace("'", "") + "'" for i in object_ids)
        kwargs["where"] = f"OBJECT_ID IN ({quoted})"
    if bbox:
        x0, y0 = _TO_LAEA.transform(bbox[0], bbox[1])
        x1, y1 = _TO_LAEA.transform(bbox[2], bbox[3])
        x2, y2 = _TO_LAEA.transform(bbox[0], bbox[3])
        x3, y3 = _TO_LAEA.transform(bbox[2], bbox[1])
        kwargs["bbox"] = (min(x0, x2), min(y0, y3), max(x1, x3), max(y1, y2))
    df = pyogrio.read_dataframe(EU_HYDRO, **kwargs)
    df["geometry"] = force_2d(df.geometry.values)
    return df


@lru_cache(maxsize=1)
def _eu_ids():
    df = pyogrio.read_dataframe(EU_HYDRO, layer=EU_HYDRO_LAYER, columns=["OBJECT_ID"], read_geometry=False)
    return frozenset(df["OBJECT_ID"])


def eu_hydro_ids_exist(ids):
    known = _eu_ids()
    return [i for i in ids if i not in known]


def load_outline(lake, eu_cache=None, lakes_by_id=None):
    """Full-resolution outline of a lake (shapely geometry, EPSG:4326).

    lakes_by_id is needed for lakes whose outline has `subtract`.
    """
    geom = _read_outline(lake, eu_cache)
    others = lake["outline"].get("subtract")
    if others:
        geom = subtract(geom, [_read_outline(lakes_by_id[i], eu_cache) for i in others])
    return geom


def subtract(geom_wgs84, others_wgs84, min_share=0.01):
    """Cut other lakes out of an outline that also covers them.

    The shorelines come from different sources, so slivers are left along the shore of the lakes cut
    out: parts smaller than min_share of the largest part are dropped.
    """
    rest = to_laea(geom_wgs84).difference(unary_union([to_laea(g) for g in others_wgs84]))
    parts = [p for p in shapely.get_parts(rest) if p.geom_type == "Polygon"]
    largest = max(p.area for p in parts)
    return to_wgs84(unary_union([p for p in parts if p.area >= min_share * largest]))


def _read_outline(lake, eu_cache=None):
    spec = lake["outline"]
    if "eu_hydro" in spec:
        ids = spec["eu_hydro"]
        if eu_cache is not None:
            geoms = [eu_cache[i] for i in ids]
        else:
            geoms = list(read_eu_hydro(ids).geometry)
        if len(geoms) != len(ids):
            raise ValueError(f"lake {lake['id']}: EU-Hydro ids not all found: {ids}")
        return to_wgs84(unary_union(geoms).buffer(0))
    if "file" in spec:
        with open(ROOT / spec["file"], encoding="utf-8") as f:
            gj = json.load(f)
        feats = gj["features"] if gj.get("type") == "FeatureCollection" else [gj]
        return force_2d(unary_union([shape(f["geometry"] if "geometry" in f else f) for f in feats]).buffer(0))
    raise ValueError(f"lake {lake['id']}: outline needs eu_hydro or file")


def eu_cache_for(lakes):
    """Load every EU-Hydro polygon referenced by these lakes in one read."""
    ids = sorted({i for l in lakes for i in (l.get("outline") or {}).get("eu_hydro", [])})
    if not ids:
        return {}
    df = read_eu_hydro(ids)
    return dict(zip(df["OBJECT_ID"], df.geometry))


def simplify(geom_wgs84, tolerance_m=20):
    """Topology-preserving simplification in metres, rounded to ~1 m precision."""
    g = to_laea(geom_wgs84).simplify(tolerance_m, preserve_topology=True)
    return set_precision(to_wgs84(g), 0.00001)


def area_m2(geom_wgs84):
    return to_laea(geom_wgs84).area


def label_point(geom_wgs84, grid=60):
    """Point for the lake's map marker: in open water, but near the middle of the lake.

    The centroid of a curved lake can be on land, and the point furthest from the shore can be at one
    end of a long lake, so score a grid of points on both. Uses the largest part of a multi-part lake.
    """
    lake = max(shapely.get_parts(to_laea(geom_wgs84)), key=lambda p: p.area)
    centre = lake.centroid
    x0, y0, x1, y1 = lake.bounds
    step = max(x1 - x0, y1 - y0) / grid
    xs, ys = np.meshgrid(np.arange(x0 + step / 2, x1, step), np.arange(y0 + step / 2, y1, step))
    points = np.append(shapely.points(xs.ravel(), ys.ravel()), centre)
    points = np.append(points[shapely.contains(lake, points)], polylabel(lake, step / 2))
    to_shore = shapely.distance(lake.boundary, points)
    to_centre = shapely.distance(centre, points)
    return to_wgs84(points[np.argmax(to_shore / to_shore.max() - to_centre / np.sqrt(lake.area))])


def feature(geom, props):
    return {"type": "Feature", "properties": props, "geometry": mapping(geom)}


def to_gdf(features):
    return gpd.GeoDataFrame.from_features(features, crs=WGS84)
