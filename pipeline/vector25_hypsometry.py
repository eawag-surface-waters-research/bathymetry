"""Hypsometric curves from the Vector25 depth contours, without making a DEM.

    python -m pipeline.vector25_hypsometry [--shp FILE] [--id ID ...]

Writes raw/hypsometry/vector25/{id}.csv for the lakes in LAKES; the registry points at these files, so
pipeline.build does not need the shapefile. The area at a depth is the area its contour encloses:

- Contours stop at dams and cliffs, so their ends are joined with straight lines.
- Some contours are only drawn for part of the lake. A complete contour encloses every deeper one;
  those that do not are left out.
- Areas at whole metres between contours are interpolated linearly and marked as interpolated.

The curve ends at the deepest contour, not at the (unknown) deepest point of the lake.
"""
import argparse
import csv
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
from shapely import get_coordinates, get_parts
from shapely.geometry import LineString, Polygon
from shapely.ops import linemerge, unary_union

from .common import RAW

SHP = RAW / "dem" / "vector25" / "bathymetry_Lakes_CH.shp"
OUT = RAW / "hypsometry" / "vector25"

# Lake id (from Datalakes): NAME in the shapefile. Lakes in the shapefile that are not usable: Griessee (only fragments of
# contours), Lac de Montsalvens and Lac de Senin (contours stop far above the bottom), Schwarzsee, Trübsee,
# Lac de Montbovon and Stausee Niederried (one contour), and those with only a shoreline.
LAKES = {
    200: "Lago Bianco",
    252: "Gibidum Stausee",
    253: "Gigerwaldsee",
    254: "Göscheneralpsee",
    255: "Illsee",
    256: "Lac d'Emoson",
    257: "Lac de Cleuson",
    258: "Lac de Mauvoisin",
    259: "Lac de Moiry",
    260: "Lac de Moron",
    261: "Lac de Salanfe",
    262: "Lac de Tseuzier",
    263: "Lac des Brenets",
    264: "Lac des Dix",
    265: "Lac des Toules",
    266: "Lac du Vieux Emoson",
    267: "Lac sup. de Fully",
    268: "Lago Tremorgio",
    269: "Lago d'Isola",
    270: "Lago de Lucendro",
    271: "Lago dei Cavagnöö",
    272: "Lago del Naret",
    273: "Lago della Sella",
    274: "Lago di Luzzone",
    275: "Lago di Robiei",
    276: "Lago di Sambuco",
    277: "Lai da Curnera",
    278: "Lai da Marmorera",
    279: "Lai da Nalps",
    280: "Lai da Sontga Maria",
    281: "Limmerensee",
    282: "Lägh da Albigna",
    283: "Muttsee",
    284: "Stausee Mattmark",
    285: "Stausee Spöl",
    286: "Sufnersee",
    287: "Wohlensee",
    288: "Zervreilasee",
}

# Metres to add to the contour elevations. Lac de Moiry's are 2340-2440 m, above its surface (2249 m):
# 200 m too high, as the contours get smaller going down from 2440 and then fit below the surface.
ELEVATION_FIX = {"Lac de Moiry": -200}

MIN_ENCLOSED = 0.95  # share of the deeper contours' length that a complete contour encloses
MAX_GAP = 0.35  # length of the joins relative to the contour itself
MIN_CONTOURS = 2  # complete contours needed below the surface


def close_lines(lines, self_penalty=1.0):
    """Join line ends, nearest first, until every line is a ring. Returns (rings, length of the joins).

    self_penalty > 1 favours joining a line to another one over closing it on itself.
    """
    lines = [get_coordinates(l) for l in get_parts(linemerge(unary_union(lines)))] if len(lines) > 1 \
        else [get_coordinates(l) for l in lines]
    rings, gap = [], 0.0
    while lines:
        best = None
        for i, a in enumerate(lines):
            options = [(np.hypot(*(a[0] - a[-1])) * self_penalty, i, None, a)]
            for j in range(i + 1, len(lines)):
                b = lines[j]
                for p, q in ((a, b), (a, b[::-1]), (a[::-1], b), (a[::-1], b[::-1])):
                    options.append((np.hypot(*(p[-1] - q[0])), i, j, (p, q)))
            option = min(options, key=lambda o: o[0])
            if best is None or option[0] < best[0]:
                best = option
        _, i, j, joined = best
        if j is None:
            gap += np.hypot(*(joined[0] - joined[-1]))
            if len(joined) > 3:
                rings.append(Polygon(joined).buffer(0))
            lines = [l for k, l in enumerate(lines) if k != i]
        else:
            gap += np.hypot(*(joined[0][-1] - joined[1][0]))
            lines = [l for k, l in enumerate(lines) if k not in (i, j)] + [np.vstack(joined)]
    return rings, gap


def enclosed(rings):
    """Area inside the rings; a ring inside another one is an island or a shoal."""
    area = Polygon()
    for ring in rings:
        area = area.symmetric_difference(ring)
    return area


def contour_region(lines, deeper):
    """Region enclosed by one contour, or None if the contour is only drawn for part of the lake."""
    length = sum(l.length for l in lines)
    deeper = unary_union(deeper) if deeper else None
    for penalty in (1, 2, 4, 8, 1e6):  # 1e6: one ring
        rings, gap = close_lines(lines, penalty)
        if gap > MAX_GAP * length:
            continue
        region = enclosed(rings)
        if deeper is None or region.buffer(1).intersection(deeper).length >= MIN_ENCLOSED * deeper.length:
            return region
    return None


def lake_curve(shore, contours):
    """Curve of one lake: shore lines and {depth: lines} -> ([(depth, area)], [depths left out])."""
    lake = enclosed(close_lines(shore)[0])
    levels, dropped = [(0.0, lake.area)], []
    for depth in sorted(contours):
        region = contour_region(contours[depth], [l for d in contours if d > depth for l in contours[d]])
        area = region.intersection(lake).area if region is not None else 0
        if 0 < area <= levels[-1][1]:
            levels.append((depth, area))
        else:
            dropped.append(depth)
    return levels, dropped


def with_whole_metres(levels):
    """Rows (depth, area, interpolated), adding interpolated rows at the whole metres between levels."""
    depth, area = zip(*levels)
    between = [float(z) for z in range(int(depth[-1]) + 1) if z not in depth]
    rows = [(d, a, False) for d, a in levels] + [(z, float(np.interp(z, depth, area)), True) for z in between]
    return sorted(rows)


def read_lake(df, name):
    """(shore lines, {depth: contour lines}) of one lake."""
    lake = df[df["NAME"] == name]
    if lake.empty:
        raise ValueError(f"no contours for {name!r}")
    # Only these are the shore: Lac des Brenets also has a lakebed contour at the surface elevation
    shore = lake[lake["OBJECTVAL"] == "Seeufer"]
    bed = lake[lake["OBJECTVAL"] != "Seeufer"]
    depth = bed["Seehöhe"] - bed["Elevation"] - ELEVATION_FIX.get(name, 0)
    contours = {float(d): list(g) for d, g in bed.geometry.groupby(depth) if d > 0}
    return list(shore.geometry), contours


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--shp", type=Path, default=SHP)
    ap.add_argument("--id", type=int, nargs="+", choices=sorted(LAKES), metavar="ID", help="only these lakes")
    args = ap.parse_args()
    if not args.shp.exists():
        sys.exit(f"{args.shp} not found: see Raw data in README.md")

    df = gpd.read_file(args.shp)
    OUT.mkdir(parents=True, exist_ok=True)
    for lake_id in args.id or LAKES:
        levels, dropped = lake_curve(*read_lake(df, LAKES[lake_id]))
        if len(levels) <= MIN_CONTOURS:
            print(f"{lake_id} {LAKES[lake_id]}: skipped, fewer than {MIN_CONTOURS} complete contours")
            continue
        with open(OUT / f"{lake_id}.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["depth", "area", "interpolated"])
            for depth, area, interpolated in with_whole_metres(levels):
                w.writerow([f"{depth:g}", round(area), str(interpolated).lower()])
        left_out = f", partial contours left out: {', '.join(f'{d:g}' for d in dropped)} m" if dropped else ""
        print(f"{lake_id} {LAKES[lake_id]}: {len(levels) - 1} contours to {levels[-1][0]:g} m{left_out}")


if __name__ == "__main__":
    main()
