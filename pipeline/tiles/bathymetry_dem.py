#!/usr/bin/env python3
"""
Bathymetry DEM Generator — Swiss Lakes (Vector25)
==================================================
Creates a bathymetry DEM for each lake in raw/dem/vector25/bathymetry_Lakes_CH.shp.
Contour lines are grouped by NAME, interpolated, and saved as per-lake GeoTIFFs.

Z values: negative depth below lake surface (Depth field, negated).

Usage:
  # All lakes
  python bathymetry_dem.py

  # Single lake
  python bathymetry_dem.py --lake Bodensee

  # Custom resolution / method
  python bathymetry_dem.py --resolution 25 --method linear
"""

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
import warnings
from pathlib import Path

import numpy as np

warnings.filterwarnings("ignore")

DATA_DIR = Path(__file__).resolve().parents[2] / "raw" / "dem"  # not in git
DEFAULT_SHP = DATA_DIR / "vector25" / "bathymetry_Lakes_CH.shp"
DEFAULT_OUT = DATA_DIR / "dem"
DEFAULT_HILLSHADE_OUT = DATA_DIR / "vector" / "output"


# Per-lake maximum depth caps (positive metres). Output is capped at this
# value globally; cells go deeper only where a contour close to them is at
# least that deep. Edit values as needed — seeded from published references
# and (where available) cross-checked against lakes.geojson; some smaller
# alpine/reservoir lakes are estimates.
LAKE_MAX_DEPTHS = {
    "Aegerisee": 83,
    "Amsoldingersee": 13,
    "Arnensee": 20,
    "Baldeggersee": 66,
    "Bielersee": 74,
    "Bodensee": 251,
    "Brienzersee": 259,
    "Burgaeschisee": 31,
    "Daubensee": 5,
    "Davosersee": 56,
    "Engstlensee": 45,
    "Gelmersee": 99,
    "Gerzensee": 9,
    "Gibidum Stausee": 80,
    "Gigerwaldsee": 150,
    "Glattalpsee": 28,
    "Greifensee": 32,
    "Griessee": 45,
    "Grimselsee": 100,
    "Göscheneralpsee": 80,
    "Hallwilersee": 48,
    "Hüttwilersee": 8,
    "Igl lai": 10,
    "Illsee": 40,
    "Klingnauersee": 5,
    "Klöntalersee": 45,
    "Lac Brenet": 18,
    "Lac Champfer": 34,
    "Lac Léman": 310,
    "Lac d'Emoson": 161,
    "Lac de Bret": 19,
    "Lac de Cleuson": 120,
    "Lac de Gruyère": 75,
    "Lac de Joux": 32,
    "Lac de Mauvoisin": 180,
    "Lac de Moiry": 120,
    "Lac de Montbovon": 20,
    "Lac de Montsalvens": 50,
    "Lac de Moron": 20,
    "Lac de Neuchâtel": 152,
    "Lac de Salanfe": 50,
    "Lac de Senin": 20,
    "Lac de Tseuzier": 70,
    "Lac de l'Hongrin": 80,
    "Lac des Brenets": 28,
    "Lac des Dix": 227,
    "Lac des Taillères": 12,
    "Lac des Toules": 80,
    "Lac du Vernex": 20,
    "Lac du Vieux Emoson": 30,
    "Lac sup. de Fully": 20,
    "Lago Bianco": 50,
    "Lago Cadagno": 21,
    "Lago Maggiore": 372,
    "Lago Ritom": 67,
    "Lago Tremorgio": 50,
    "Lago d'Isola": 20,
    "Lago de Lucendro": 70,
    "Lago dei Cavagnöö": 80,
    "Lago del Naret": 60,
    "Lago della Sella": 30,
    "Lago di Lugano": 288,
    "Lago di Luzzone": 200,
    "Lago di Poschiavo": 85,
    "Lago di Robiei": 50,
    "Lago di Sambuco": 120,
    "Lago di Vogorno": 190,
    "Lai da Curnera": 150,
    "Lai da Marmorera": 80,
    "Lai da Nalps": 120,
    "Lai da Sontga Maria": 70,
    "Lauerzersee": 14,
    "Lej da San Murezzan": 44,
    "Lej da Segl": 71,
    "Lej da Silvaplana": 77,
    "Limmerensee": 140,
    "Lungernsee": 68,
    "Lägh da Albigna": 110,
    "Mauensee": 7,
    "Melchsee": 60,
    "Moossee": 22,
    "Murtensee": 45,
    "Muttsee": 20,
    "Nussbaumersee": 8,
    "Ob. Chatzensee": 5,
    "Ob. Murgsee": 20,
    "Oberaarsee": 90,
    "Obersee": 30,
    "Oeschinensee": 56,
    "Pfaeffikersee": 36,
    "Rotsee": 16,
    "Räterichsbodensee": 70,
    "Sarnersee": 51,
    "Schiffenensee": 60,
    "Schwarzsee": 10,
    "Sempachersee": 87,
    "Sihlsee": 22,
    "Soppensee": 27,
    "Stausee Mattmark": 98,
    "Stausee Niederried": 10,
    "Stausee Spöl": 60,
    "Sufnersee": 30,
    "Tannensee": 49,
    "Thunersee": 217,
    "Trübsee": 16,
    "Türlersee": 22,
    "Vierwaldstättersee": 214,
    "Walensee": 151,
    "Wichelsee": 10,
    "Wohlensee": 10,
    "Wägitalersee": 70,
    "Zervreilasee": 90,
    "Zugersee": 197,
    "Zürichsee": 136,
}


# ---------------------------------------------------------------------------
# 1. DATA LOADING
# ---------------------------------------------------------------------------

def list_lakes(shp_path):
    """Return sorted list of unique lake names in the shapefile."""
    import fiona
    names = set()
    with fiona.open(shp_path) as src:
        for feat in src:
            name = feat["properties"].get("NAME")
            if name:
                names.add(name)
    return sorted(names)


def load_lake_contours(shp_path, lake_name, sample_spacing=None):
    """Load bathymetry contour points for one lake.

    Returns (points, crs) where points is Nx3 array with z = -Depth (negative below surface).
    """
    import fiona
    from shapely.geometry import shape

    points = []
    crs = None
    with fiona.open(shp_path) as src:
        crs = src.crs
        for feat in src:
            if feat["properties"].get("NAME") != lake_name:
                continue
            depth = feat["properties"].get("Depth")
            if depth is None:
                continue
            z = -float(depth)  # negate: 0 = surface, negative = deeper
            geom = shape(feat["geometry"])
            coords = _extract_coords(geom, z, sample_spacing)
            points.extend(coords)

    if not points:
        raise ValueError(f"No features found for lake: {lake_name!r}")

    return np.array(points), crs


def _extract_coords(geom, z_default, sample_spacing):
    """Extract (x, y, z) from a LineString / MultiLineString geometry."""
    from shapely.geometry import LineString, MultiLineString

    coords = []
    lines = []

    if isinstance(geom, LineString):
        lines = [geom]
    elif isinstance(geom, MultiLineString):
        lines = list(geom.geoms)

    for line in lines:
        if sample_spacing and line.length > sample_spacing:
            distances = np.arange(0, line.length, sample_spacing)
            distances = np.append(distances, line.length)
            for d in distances:
                pt = line.interpolate(d)
                c = pt.coords[0]
                coords.append((c[0], c[1], z_default))
        else:
            for c in line.coords:
                coords.append((c[0], c[1], z_default))

    return coords


# ---------------------------------------------------------------------------
# 2. INTERPOLATION
# ---------------------------------------------------------------------------

def interpolate_linear(points, grid_x, grid_y):
    from scipy.interpolate import griddata
    return griddata(points[:, :2], points[:, 2], (grid_x, grid_y), method="linear")


def interpolate_cubic(points, grid_x, grid_y):
    from scipy.interpolate import griddata
    return griddata(points[:, :2], points[:, 2], (grid_x, grid_y), method="cubic")


def interpolate_rbf(points, grid_x, grid_y, smoothing=0.0):
    from scipy.interpolate import RBFInterpolator
    from numpy.linalg import LinAlgError
    flat = np.column_stack([grid_x.ravel(), grid_y.ravel()])
    for s in ([smoothing] if smoothing > 0 else [0.0, 1.0, 10.0]):
        try:
            interp = RBFInterpolator(points[:, :2], points[:, 2],
                                     kernel="thin_plate_spline", smoothing=s)
            return interp(flat).reshape(grid_x.shape)
        except LinAlgError:
            if s == 10.0:
                raise
            print(f"  [warn] RBF singular at smoothing={s}, retrying with smoothing={s or 1.0}")


def interpolate_idw(points, grid_x, grid_y, power=2, n_neighbors=12):
    from scipy.spatial import cKDTree
    tree = cKDTree(points[:, :2])
    flat = np.column_stack([grid_x.ravel(), grid_y.ravel()])
    dists, idxs = tree.query(flat, k=n_neighbors)
    dists = np.maximum(dists, 1e-10)
    weights = 1.0 / dists ** power
    z_vals = points[idxs, 2]
    return (np.sum(weights * z_vals, axis=1) / np.sum(weights, axis=1)).reshape(grid_x.shape)


def interpolate_grass_rst(points, grid_x, grid_y, tension=80.0, smooth=1.0,
                          segmax=700, npmin=1400):
    """Regularized Spline with Tension via GRASS GIS `v.surf.rst`.

    The closest open-source ANUDEM analogue for contour-based DEM generation.
    Shells out to a temporary GRASS XY location — no permanent grassdata setup.
    Densifying input contours (`--sample-spacing`) noticeably improves results.
    """
    import rasterio

    if not shutil.which("grass"):
        raise RuntimeError("GRASS GIS not found on PATH (apt install grass-core)")

    nrows, ncols = grid_x.shape
    res = float(grid_x[0, 1] - grid_x[0, 0])
    w = float(grid_x[0, 0])
    s = float(grid_y[0, 0])
    e = w + ncols * res
    n = s + nrows * res

    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        pts_csv = td / "pts.csv"
        out_tif = td / "out.tif"
        np.savetxt(pts_csv, points[:, :3], delimiter=",", fmt="%.6f")

        script = (
            f"v.in.ascii input={pts_csv} output=pts separator=comma "
            f"x=1 y=2 z=3 -z --quiet\n"
            f"g.region w={w} e={e} s={s} n={n} res={res} --quiet\n"
            f"v.surf.rst input=pts elevation=dem "
            f"tension={tension} smooth={smooth} "
            f"segmax={segmax} npmin={npmin} --quiet\n"
            f"r.out.gdal input=dem output={out_tif} format=GTiff "
            f"--quiet --overwrite\n"
        )
        script_path = td / "run.sh"
        script_path.write_text(script)

        result = subprocess.run(
            ["grass", "--tmp-location", "XY", "--exec",
             "bash", str(script_path)],
            capture_output=True, text=True, cwd=td,
        )
        if result.returncode != 0:
            raise RuntimeError(f"GRASS v.surf.rst failed:\n{result.stderr}")

        with rasterio.open(out_tif) as src:
            arr = src.read(1).astype(np.float64)
            if src.nodata is not None:
                arr[arr == src.nodata] = np.nan

    # GRASS rasters are north-up (row 0 = north); meshgrid is south-up
    arr = np.flipud(arr)

    if arr.shape != grid_x.shape:
        out = np.full(grid_x.shape, np.nan)
        r, c = min(arr.shape[0], nrows), min(arr.shape[1], ncols)
        out[:r, :c] = arr[:r, :c]
        arr = out
    return arr


METHODS = {
    "linear": interpolate_linear,
    "cubic": interpolate_cubic,
    "rbf": interpolate_rbf,
    "idw": interpolate_idw,
    "grass_rst": interpolate_grass_rst,
}


# ---------------------------------------------------------------------------
# 3. GRID & OUTPUT
# ---------------------------------------------------------------------------

def build_grid(points, resolution, padding_pct=0.02):
    xmin, ymin = points[:, :2].min(axis=0)
    xmax, ymax = points[:, :2].max(axis=0)
    dx = (xmax - xmin) * padding_pct
    dy = (ymax - ymin) * padding_pct
    xmin -= dx; xmax += dx
    ymin -= dy; ymax += dy
    xi = np.arange(xmin, xmax, resolution)
    yi = np.arange(ymin, ymax, resolution)
    grid_x, grid_y = np.meshgrid(xi, yi)
    return grid_x, grid_y, (xmin, xmax, ymin, ymax)


def apply_max_depth_cap(grid_z, points, extent, max_depth, radius_m=None):
    """Clip output to -max_depth (positive metres), with the cap smoothly
    relaxed in a `radius_m`-wide neighbourhood of any contour deeper than
    max_depth. Uses a Euclidean distance transform + smoothstep blend so
    the on/off transition is C1-continuous (no rectangular artifacts)."""
    from scipy.ndimage import distance_transform_edt

    nrows, ncols = grid_z.shape
    xmin, xmax, ymin, ymax = extent
    res_x = (xmax - xmin) / ncols
    res_y = (ymax - ymin) / nrows
    res = max(res_x, res_y)
    if radius_m is None:
        radius_m = 5 * res

    nan_mask = np.isnan(grid_z)
    deep_pts = points[points[:, 2] < -max_depth]

    if len(deep_pts) == 0:
        capped = np.maximum(grid_z, -max_depth)
        capped[nan_mask] = np.nan
        return capped

    deep_cells = np.zeros((nrows, ncols), dtype=bool)
    col = ((deep_pts[:, 0] - xmin) / res_x).astype(int)
    row = ((deep_pts[:, 1] - ymin) / res_y).astype(int)
    valid = (col >= 0) & (col < ncols) & (row >= 0) & (row < nrows)
    deep_cells[row[valid], col[valid]] = True

    dist_m = distance_transform_edt(~deep_cells) * res
    w = np.clip(dist_m / radius_m, 0.0, 1.0)
    w = w * w * (3.0 - 2.0 * w)  # smoothstep

    capped_full = np.maximum(grid_z, -max_depth)
    capped = (1.0 - w) * grid_z + w * capped_full
    capped[nan_mask] = np.nan
    return capped


def smooth_grid(grid_z, sigma):
    """NaN-aware Gaussian smoothing. Smooths only over valid cells; NaNs are
    preserved. Use sigma in pixels (e.g. sigma=1.0 ~ one cell)."""
    from scipy.ndimage import gaussian_filter
    if sigma <= 0:
        return grid_z
    mask = np.isnan(grid_z)
    arr = np.where(mask, 0.0, grid_z)
    weights = (~mask).astype(np.float64)
    num = gaussian_filter(arr, sigma=sigma, mode="nearest")
    den = gaussian_filter(weights, sigma=sigma, mode="nearest")
    out = np.where(den > 1e-9, num / np.maximum(den, 1e-9), np.nan)
    out[mask] = np.nan
    return out


def mask_extrapolation(grid_z, points, grid_x, grid_y, max_dist):
    from scipy.spatial import cKDTree
    tree = cKDTree(points[:, :2])
    flat = np.column_stack([grid_x.ravel(), grid_y.ravel()])
    dists, _ = tree.query(flat, k=1)
    grid_z[dists.reshape(grid_x.shape) > max_dist] = np.nan
    return grid_z


def save_geotiff(grid_z, extent, resolution, output_path, crs=None, nodata=-9999):
    import rasterio
    from rasterio.transform import from_bounds

    xmin, xmax, ymin, ymax = extent
    nrows, ncols = grid_z.shape
    grid_out = np.flipud(np.where(np.isnan(grid_z), nodata, grid_z))
    transform = from_bounds(xmin, ymin, xmax, ymax, ncols, nrows)

    crs_out = None
    if crs:
        if isinstance(crs, dict):
            crs_out = rasterio.crs.CRS.from_dict(crs)
        elif isinstance(crs, str):
            crs_out = rasterio.crs.CRS.from_string(crs)
        else:
            crs_out = crs

    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(output_path, "w", driver="GTiff",
                       height=nrows, width=ncols, count=1,
                       dtype="float32", crs=crs_out, transform=transform,
                       nodata=nodata, compress="deflate") as dst:
        dst.write(grid_out.astype(np.float32), 1)

    print(f"  [saved] {output_path}  ({ncols}x{nrows}, z: {np.nanmin(grid_z):.1f} to {np.nanmax(grid_z):.1f} m)")


def safe_filename(name):
    return re.sub(r"[^\w\-]", "_", name)


def _rasterio_crs(fiona_crs):
    import rasterio
    if fiona_crs is None:
        return None
    if isinstance(fiona_crs, dict):
        return rasterio.crs.CRS.from_dict(fiona_crs)
    if isinstance(fiona_crs, str):
        return rasterio.crs.CRS.from_string(fiona_crs)
    return fiona_crs  # already a rasterio CRS or compatible object


def save_hillshade(grid_z, extent, resolution, crs, lake_name, out_dir,
                   azimuth=315.0, altitude=35.0, z_factor=3.0,
                   hillshade_strength=0.6, shadow_exponent=4.0,
                   colormap="Blues_r", colormap_range=(0.0, 0.5),
                   multidirectional=False):
    """Generate a hillshade + depth-colored RGBA GeoTIFF in EPSG:4326,
    matching the swissbathy_hillshade output format."""
    import sys
    import rasterio
    from rasterio.transform import from_bounds
    sys.path.insert(0, str(Path(__file__).parent))
    from swissbathy_hillshade import (
        compute_hillshade, make_depth_colormap,
        colorize_depth, composite_hillshade_color, write_geotiff,
    )

    nrows, ncols = grid_z.shape
    xmin, xmax, ymin, ymax = extent
    transform = from_bounds(xmin, ymin, xmax, ymax, ncols, nrows)
    src_crs = _rasterio_crs(crs)

    # compute_hillshade expects raster convention: row 0 = north (top)
    grid_raster = np.flipud(grid_z.copy())
    grid_raster[grid_raster >= 0] = np.nan  # surface pixels → transparent

    hs = compute_hillshade(grid_raster, transform,
                           azimuth=azimuth, altitude=altitude,
                           z_factor=z_factor, shadow_exponent=shadow_exponent,
                           multidirectional=multidirectional)

    cmap = make_depth_colormap(colormap, cmap_min=colormap_range[0], cmap_max=colormap_range[1])
    # z is already relative (0=surface, negative=deeper), so lake_surface_level=0
    rgba = colorize_depth(grid_raster, lake_surface_level=0.0, cmap=cmap)
    composited = composite_hillshade_color(rgba, hs, hillshade_strength=hillshade_strength)

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = str(out_dir / (safe_filename(lake_name) + "_hillshade_4326.tif"))
    write_geotiff(composited, transform, src_crs, out_path)
    print(f"  [hillshade] {out_path}")


def save_terrain_rgb(grid_z, extent, resolution, crs, lake_name, out_dir):
    """Generate a Mapbox Terrain-RGB encoded GeoTIFF in EPSG:4326."""
    import sys
    from rasterio.transform import from_bounds
    sys.path.insert(0, str(Path(__file__).parent))
    from swissbathy_hillshade import write_terrain_rgb_geotiff

    nrows, ncols = grid_z.shape
    xmin, xmax, ymin, ymax = extent
    transform = from_bounds(xmin, ymin, xmax, ymax, ncols, nrows)
    src_crs = _rasterio_crs(crs)

    # Flip to raster convention; set surface pixels transparent
    grid_raster = np.flipud(grid_z.copy())
    grid_raster[grid_raster >= 0] = np.nan

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = str(out_dir / (safe_filename(lake_name) + "_terrain_rgb_4326.tif"))
    # z is relative depth (negative), lake_surface_level=0 → depth = 0 - z = -z
    write_terrain_rgb_geotiff(grid_raster, transform, src_crs, out_path,
                              lake_surface_level=0.0)
    print(f"  [terrain-rgb] {out_path}")


# ---------------------------------------------------------------------------
# 3b. BOUNDARY MASKING
# ---------------------------------------------------------------------------

def build_lake_boundary(shp_path, lake_name, buffer_dist=50):
    """Build a tight lake boundary using a concave hull of all contour vertices.

    Uses shapely.concave_hull (Shapely 2.0+) with a small buffer to close
    minor gaps. Returns a shapely geometry, or None if no features found.
    """
    import fiona
    from shapely import concave_hull
    from shapely.geometry import MultiPoint, shape

    pts = []
    with fiona.open(shp_path) as src:
        for feat in src:
            if feat["properties"].get("NAME") != lake_name:
                continue
            geom = shape(feat["geometry"])
            geoms = geom.geoms if hasattr(geom, "geoms") else [geom]
            for g in geoms:
                pts.extend(c[:2] for c in g.coords)

    if not pts:
        return None

    hull = concave_hull(MultiPoint(pts), ratio=0.2)
    return hull.buffer(buffer_dist)


def build_outer_contour_polygon(shp_path, lake_name):
    """Build a polygon from the outermost (shallowest depth ≥ 0) contour line(s).

    Polygonises the line(s) at the smallest non-negative Depth (typically the
    shoreline at Depth=0), and returns the largest resulting polygon. Returns
    None if no such ring can be formed.
    """
    import fiona
    from shapely.geometry import LineString, shape
    from shapely.ops import polygonize, unary_union

    by_depth = {}
    with fiona.open(shp_path) as src:
        for feat in src:
            if feat["properties"].get("NAME") != lake_name:
                continue
            depth = feat["properties"].get("Depth")
            if depth is None or float(depth) < 0:
                continue
            by_depth.setdefault(float(depth), []).append(shape(feat["geometry"]))

    if not by_depth:
        return None

    shallowest = min(by_depth.keys())
    geoms = by_depth[shallowest]

    lines = []
    for g in geoms:
        if hasattr(g, "geoms"):
            lines.extend(g.geoms)
        elif isinstance(g, LineString):
            lines.append(g)

    polys = list(polygonize(unary_union(lines)))
    if not polys:
        return None
    return max(polys, key=lambda p: p.area)


def apply_boundary_mask(grid_z, extent, boundary):
    """Set grid cells outside the lake boundary polygon to NaN."""
    import rasterio.features
    from rasterio.transform import from_bounds
    from shapely.geometry import mapping

    nrows, ncols = grid_z.shape
    xmin, xmax, ymin, ymax = extent
    transform = from_bounds(xmin, ymin, xmax, ymax, ncols, nrows)

    # geometry_mask: True = outside polygon (raster convention: row 0 = north)
    outside = rasterio.features.geometry_mask(
        [mapping(boundary)],
        out_shape=(nrows, ncols),
        transform=transform,
        invert=False,
    )
    # Flip to match meshgrid convention (row 0 = south)
    grid_z[np.flipud(outside)] = np.nan
    return grid_z


# ---------------------------------------------------------------------------
# 4. PER-LAKE PIPELINE
# ---------------------------------------------------------------------------

def process_lake(lake_name, shp_path, out_dir, resolution=25, method="linear",
                 sample_spacing=None, mask_distance=None, smoothing=0.0,
                 rst_tension=80.0, rst_smooth=1.0,
                 rst_segmax=700, rst_npmin=1400,
                 hillshade=False, terrain_rgb=False, hillshade_out_dir=None,
                 colormap="Blues_r", colormap_range=(0.0, 0.5), multidirectional=False,
                 smooth_sigma=0.0):
    print(f"\n{'─'*50}")
    print(f"  {lake_name}")
    print(f"{'─'*50}")

    try:
        points, crs = load_lake_contours(shp_path, lake_name, sample_spacing)
    except ValueError as e:
        print(f"  [SKIP] {e}")
        return

    # Clamp Z to [surface, -9999] to drop any bad shoreline duplicates noise
    points = points[points[:, 2] <= 0]
    if len(points) < 4:
        print(f"  [SKIP] Too few points after filtering ({len(points)})")
        return

    # Deduplicate: round to resolution, average z for coincident (x, y) pairs
    xy_rounded = np.round(points[:, :2] / resolution) * resolution
    keys = xy_rounded[:, 0] * 1e9 + xy_rounded[:, 1]
    _, inv = np.unique(keys, return_inverse=True)
    deduped = np.zeros((inv.max() + 1, 3))
    np.add.at(deduped[:, 0], inv, points[:, 0])
    np.add.at(deduped[:, 1], inv, points[:, 1])
    np.add.at(deduped[:, 2], inv, points[:, 2])
    counts = np.bincount(inv)
    deduped /= counts[:, None]
    if len(deduped) < len(points):
        print(f"  Deduped: {len(points)} → {len(deduped)} points")
    points = deduped

    print(f"  Points: {len(points)}  |  depth range: {points[:,2].min():.1f} to {points[:,2].max():.1f} m")

    grid_x, grid_y, extent = build_grid(points, resolution)
    print(f"  Grid:   {grid_x.shape[1]} x {grid_x.shape[0]} @ {resolution} m")

    if method == "rbf":
        grid_z = interpolate_rbf(points, grid_x, grid_y, smoothing=smoothing)
    elif method == "grass_rst":
        grid_z = interpolate_grass_rst(points, grid_x, grid_y,
                                       tension=rst_tension, smooth=rst_smooth,
                                       segmax=rst_segmax, npmin=rst_npmin)
    else:
        grid_z = METHODS[method](points, grid_x, grid_y)

    if mask_distance:
        grid_z = mask_extrapolation(grid_z, points, grid_x, grid_y, mask_distance)

    if smooth_sigma > 0:
        grid_z = smooth_grid(grid_z, smooth_sigma)
        print(f"  Smoothed: gaussian sigma={smooth_sigma} px")

    max_depth = LAKE_MAX_DEPTHS.get(lake_name)
    if max_depth is not None and max_depth > 0:
        grid_z = apply_max_depth_cap(grid_z, points, extent, max_depth=max_depth)
        print(f"  Max-depth cap: {max_depth} m (relaxed near deeper contours)")
    else:
        print(f"  [warn] no LAKE_MAX_DEPTHS entry for {lake_name!r}; skipping cap")

    # Clamp interpolated values to valid range
    grid_z = np.clip(grid_z, points[:, 2].min(), 0)

    # Mask cells outside the lake boundary. For grass_rst we use the
    # outermost contour line directly (tighter than the concave hull) since
    # RST extrapolates well beyond the contour data.
    boundary = None
    if method == "grass_rst":
        boundary = build_outer_contour_polygon(shp_path, lake_name)
        if boundary is None:
            print("  [warn] no outer contour polygon, falling back to concave hull")
    if boundary is None:
        boundary = build_lake_boundary(shp_path, lake_name, buffer_dist=resolution)
    if boundary is not None:
        grid_z = apply_boundary_mask(grid_z, extent, boundary)
    else:
        print("  [warn] could not build boundary, skipping mask")

    fname = safe_filename(lake_name) + "_bathymetry.tif"
    save_geotiff(grid_z, extent, resolution, str(out_dir / fname), crs)

    if hillshade:
        save_hillshade(grid_z, extent, resolution, crs, lake_name,
                       hillshade_out_dir or DEFAULT_HILLSHADE_OUT,
                       colormap=colormap, colormap_range=colormap_range,
                       multidirectional=multidirectional)

    if terrain_rgb:
        save_terrain_rgb(grid_z, extent, resolution, crs, lake_name,
                         hillshade_out_dir or DEFAULT_HILLSHADE_OUT)


# ---------------------------------------------------------------------------
# 5. CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Generate bathymetry DEMs for Swiss lakes from Vector25 shapefile")
    parser.add_argument("--shp", default=str(DEFAULT_SHP), help="Input shapefile")
    parser.add_argument("-o", "--output-dir", default=str(DEFAULT_OUT), help="Output directory")
    parser.add_argument("--lake", action="append", metavar="NAME",
                        help="Lake name to process (repeat for multiple; default: all)")
    parser.add_argument("-r", "--resolution", type=float, default=25, help="Grid cell size in metres")
    parser.add_argument("-m", "--method", default="linear", choices=list(METHODS.keys()))
    parser.add_argument("--sample-spacing", type=float, help="Densify contour lines at this interval")
    parser.add_argument("--mask-distance", type=float, help="Mask cells beyond this distance from data")
    parser.add_argument("--smoothing", type=float, default=0.0, help="RBF smoothing factor")
    parser.add_argument("--rst-tension", type=float, default=80.0,
                        help="GRASS RST tension (higher = stiffer, less overshoot; default 80)")
    parser.add_argument("--rst-smooth", type=float, default=1.0,
                        help="GRASS RST smoothing (higher = doesn't honor contours exactly; default 1.0)")
    parser.add_argument("--rst-segmax", type=int, default=700,
                        help="GRASS RST max points per segment (higher = fewer tile seams, slower; default 700)")
    parser.add_argument("--rst-npmin", type=int, default=1400,
                        help="GRASS RST min points used for interpolation (must be > segmax; default 1400)")
    parser.add_argument("--hillshade", action="store_true",
                        help="Also output a hillshade RGBA GeoTIFF (EPSG:4326) matching swissbathy format")
    parser.add_argument("--terrain-rgb", action="store_true",
                        help="Also output a Mapbox Terrain-RGB GeoTIFF (EPSG:4326)")
    parser.add_argument("--hillshade-output-dir", default=str(DEFAULT_HILLSHADE_OUT),
                        help=f"Directory for hillshade outputs (default: {DEFAULT_HILLSHADE_OUT})")
    parser.add_argument("--colormap", default="Blues_r",
                        help="Matplotlib colormap name for depth colouring (default: Blues_r)")
    parser.add_argument("--colormap-range", type=float, nargs=2, default=[0.0, 0.5],
                        metavar=("MIN", "MAX"),
                        help="Subset of colormap to use (default: 0.0 0.5)")
    parser.add_argument("--multidirectional", action="store_true",
                        help="Use 4-direction averaged hillshade")
    parser.add_argument("--smooth-sigma", type=float, default=0.0,
                        help="Post-interpolation Gaussian smoothing in pixels "
                             "(NaN-aware; 1.0 typically removes cubic stepping; default 0=off)")
    parser.add_argument("--list-lakes", action="store_true", help="Print available lake names and exit")
    args = parser.parse_args()

    shp_path = Path(args.shp)
    if not shp_path.exists():
        sys.exit(
            f"[ERROR] Shapefile not found: {shp_path}\n"
            "The Vector25 depth contours have no known public download. Get the folder\n"
            "Vector25_Contour_All_Lakes from Eawag's internal geodata and copy all\n"
            f"bathymetry_Lakes_CH.* files (.shp, .shx, .dbf, .prj, .CPG) to {DEFAULT_SHP.parent}/,\n"
            "or pass --shp with the path to the .shp file."
        )

    if args.list_lakes:
        for name in list_lakes(shp_path):
            print(name)
        return

    out_dir = Path(args.output_dir)

    if args.lake:
        lakes = args.lake
    else:
        lakes = list_lakes(shp_path)
        print(f"Processing {len(lakes)} lakes → {out_dir}")

    for lake in lakes:
        process_lake(
            lake_name=lake,
            shp_path=shp_path,
            out_dir=out_dir,
            resolution=args.resolution,
            method=args.method,
            sample_spacing=args.sample_spacing,
            mask_distance=args.mask_distance,
            smoothing=args.smoothing,
            rst_tension=args.rst_tension,
            rst_smooth=args.rst_smooth,
            rst_segmax=args.rst_segmax,
            rst_npmin=args.rst_npmin,
            hillshade=args.hillshade,
            terrain_rgb=args.terrain_rgb,
            hillshade_out_dir=Path(args.hillshade_output_dir),
            colormap=args.colormap,
            colormap_range=tuple(args.colormap_range),
            multidirectional=args.multidirectional,
            smooth_sigma=args.smooth_sigma,
        )

    print(f"\nDone. Output: {out_dir}")


if __name__ == "__main__":
    main()
