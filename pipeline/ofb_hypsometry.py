"""Hypsometric curves of French lakes from the depth soundings published by OFB, without making a DEM.

    python -m pipeline.ofb_hypsometry [--file FILE] [--id ID ...]

Writes raw/hypsometry/ofb/{id}.csv for the lakes in LAKES; the registry points at these files, so
pipeline.build does not need the soundings.

The soundings and the shoreline (depth 0, from the outline in the registry) are joined into a surface of
triangles. The area at each whole metre is the exact area of that surface at or below it. The curve ends at
the deepest sounding. Soundings outside the outline are left out.
"""
import argparse
import csv
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import shapely

from . import outlines
from .common import RAW, load_registry

FILE = RAW / "dem" / "ofb" / "points_bathy_bruts_plans_d_eau_20161020.tab"
OUT = RAW / "hypsometry" / "ofb"

# Lake id (from Datalakes): code_gene in the soundings file
LAKES = {
    289: "U2015043",  # Lac de Saint-Point
    290: "U2015003",  # Lac de Remoray
    291: "V2305003",  # Grand Lac de Clairvaux
    292: "V2035003",  # Lac d'Ilay
    293: "X2625003",  # Lac d'Esparron
}

SHORE_STEP = 10  # m between the points put along the shoreline


def read_soundings(path, codes):
    """Soundings of the given lakes: code_gene, x, y (EPSG:3035), depth. One row per position."""
    df = pd.read_csv(path, sep="\t", decimal=",", encoding="utf-8-sig", dtype={"code_gene": str})
    df = df[df["code_gene"].isin(codes) & (df["prof"] >= 0)]
    xy = shapely.get_coordinates(outlines.to_laea(shapely.points(df["lon"], df["lat"])))
    df = pd.DataFrame({"code_gene": df["code_gene"].values, "x": xy[:, 0], "y": xy[:, 1], "depth": df["prof"].values})
    return df.groupby(["code_gene", "x", "y"], as_index=False)["depth"].median()


def triangles(xy, depth, lake):
    """Surface through soundings and shoreline: (area, depths of the 3 corners) of each triangle in the lake."""
    shore = shapely.get_coordinates(shapely.segmentize(lake.boundary, SHORE_STEP))
    # Shoreline first, so it wins where a sounding is at the same position
    points = np.vstack([shore, xy])
    z = np.concatenate([np.zeros(len(shore)), depth])
    points, first = np.unique(points, axis=0, return_index=True)
    z = z[first]
    parts = shapely.get_parts(shapely.delaunay_triangles(shapely.multipoints(points)))
    parts = parts[shapely.contains(lake, shapely.centroid(parts))]
    corners = shapely.get_coordinates(parts).reshape(-1, 4, 2)[:, :3]
    index = pd.MultiIndex.from_arrays(points.T).get_indexer(pd.MultiIndex.from_arrays(corners.reshape(-1, 2).T))
    assert (index >= 0).all()
    return shapely.area(parts), z[index].reshape(-1, 3)


def area_below(area, corners, level):
    """Area of the surface at `level` or deeper."""
    a, b, c = np.sort(corners, axis=1).T
    with np.errstate(divide="ignore", invalid="ignore"):
        share = np.select(
            [level <= a, level > c, level <= b],
            [1.0, 0.0, 1 - (level - a) ** 2 / ((b - a) * (c - a))],
            (c - level) ** 2 / ((c - a) * (c - b)))
    return float((area * share).sum())


def lake_curve(xy, depth, lake):
    """Curve of one lake, [(depth, area)], from soundings and its outline (both EPSG:3035)."""
    inside = shapely.contains_xy(lake, xy)
    xy, depth = xy[inside], depth[inside]
    area, corners = triangles(xy, depth, lake)
    deepest = round(float(depth.max()), 2)
    rows = [(0.0, lake.area)]
    rows += [(float(z), area_below(area, corners, z)) for z in range(1, int(np.ceil(deepest)))]
    return rows + [(deepest, 0.0)]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", type=Path, default=FILE)
    ap.add_argument("--id", type=int, nargs="+", choices=sorted(LAKES), metavar="ID", help="only these lakes")
    args = ap.parse_args()
    if not args.file.exists():
        sys.exit(f"{args.file} not found: see Raw data in README.md")

    ids = args.id or list(LAKES)
    by_id = {lake["id"]: lake for lake in load_registry()}
    soundings = read_soundings(args.file, [LAKES[i] for i in ids])
    OUT.mkdir(parents=True, exist_ok=True)
    for lake_id in ids:
        s = soundings[soundings["code_gene"] == LAKES[lake_id]]
        outline = outlines.to_laea(outlines.load_outline(by_id[lake_id], lakes_by_id=by_id))
        curve = lake_curve(s[["x", "y"]].values, s["depth"].values, outline)
        with open(OUT / f"{lake_id}.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["depth", "area"])
            w.writerows([f"{depth:g}", round(area)] for depth, area in curve)
        print(f"{lake_id} {by_id[lake_id]['name']}: {len(s)} soundings, to {curve[-1][0]:g} m")


if __name__ == "__main__":
    main()
