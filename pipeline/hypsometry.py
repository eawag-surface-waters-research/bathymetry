"""Read, normalise and write hypsometric curves.

Clean format (served at /hypsometry/{id}.json):
    depth [m, positive down, ascending], area [m2],
    volume [m3, cumulative volume of water from the surface down to that depth: 0 at the surface,
            the lake volume at the deepest point], interpolated [bool]
The legacy Datalakes format uses the opposite convention (volume below each depth).
"""
import csv
import io
import json
import math

import numpy as np

NULLS = {None, "", "null", "nan", "NaN", "None"}


def _num(v):
    if v in NULLS:
        return None
    f = float(v)
    return None if math.isnan(f) else f


def _bool(v):
    return v is True or str(v).strip().lower() == "true"


def _column(data, *names):
    """First matching column from a Datalakes-format dict (case-insensitive)."""
    lower = {k.lower(): k for k in data if isinstance(data[k], dict)}
    for n in names:
        if n.lower() in lower:
            return data[lower[n.lower()]]["values"]
    return None


def read_datalakes(path):
    """Parse a Datalakes morphology JSON file (any of its 5 column layouts)."""
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    depth = _column(data, "Depth")
    area = _column(data, "Area")
    if depth is None or area is None:
        raise ValueError(f"{path}: needs Depth and Area columns")
    volume = _column(data, "Volume", "Volume Total")
    interp = _column(data, "Interpolated")
    return {
        "depth": [_num(v) for v in depth],
        "area": [_num(v) for v in area],
        "volume": [_num(v) for v in volume] if volume else None,
        "interpolated": [_bool(v) for v in interp] if interp else None,
        "source_text": data.get("Source"),
    }


def read_csv(path, columns=None, scale=None):
    """Parse a provider CSV. `columns` maps clean names to CSV headers; `scale` multiplies
    columns into SI units (e.g. {"area": 1e6} for km2)."""
    columns = {"depth": "depth", "area": "area", "volume": "volume", "interpolated": "interpolated",
               **(columns or {})}
    scale = scale or {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    out = {}
    for key in ("depth", "area", "volume"):
        header = columns[key]
        if rows and header in rows[0]:
            s = scale.get(key, 1)
            out[key] = [None if _num(r[header]) is None else _num(r[header]) * s for r in rows]
        else:
            out[key] = None
    if out["depth"] is None or out["area"] is None:
        raise ValueError(f"{path}: needs depth and area columns")
    h = columns["interpolated"]
    out["interpolated"] = [_bool(r[h]) for r in rows] if rows and h in rows[0] else None
    out["source_text"] = None
    return out


def integrate_volume(depth, area):
    """Volume below each depth level by trapezoidal integration of area over depth."""  # noqa
    d = np.asarray(depth, dtype=float)
    a = np.asarray(area, dtype=float)
    slabs = 0.5 * (a[:-1] + a[1:]) * np.diff(d)
    below = np.concatenate([np.cumsum(slabs[::-1])[::-1], [0.0]])
    return below.tolist()


def normalise(raw):
    """Clean a parsed curve: drop rows without depth/area, sort by depth, make depth
    positive down, fill volume by integration if absent. Returns arrays + stats."""
    n = len(raw["depth"])
    volume = raw.get("volume") or [None] * n
    interp = raw.get("interpolated") or [False] * n
    rows = [
        (d, a, v, i)
        for d, a, v, i in zip(raw["depth"], raw["area"], volume, interp)
        if d is not None and a is not None
    ]
    if len(rows) < 2:
        raise ValueError("hypsometry needs at least two valid rows")
    if all(r[0] <= 0 for r in rows):
        rows = [(-d, a, v, i) for d, a, v, i in rows]
    rows.sort(key=lambda r: r[0])
    depth = [r[0] for r in rows]
    area = [r[1] for r in rows]
    below, warnings = fix_volume(depth, area, [r[2] for r in rows])
    vol = [below[0] - v for v in below]  # cumulative from the surface
    out = {
        "depth": [round(x, 3) for x in depth],
        "area": [round(x, 1) for x in area],
        "volume": [round(x, 1) for x in vol],
        "interpolated": [bool(r[3]) for r in rows],
    }
    out["stats"] = stats(out)
    out["warnings"] = warnings
    return out


def _close(a, b, tol=0.25):
    return b > 0 and abs(a / b - 1) <= tol


def fix_volume(depth, area, volume):
    """Return (volume below each depth, warnings). Providers use three conventions:
    volume below depth, cumulative volume from the surface, or per-layer segments.
    Anything that matches none of them within 25% of the integrated area curve is replaced."""
    integ = integrate_volume(depth, area)
    if any(v is None for v in volume):
        return integ, ["volume integrated from area (not provided)"]
    total = integ[0]
    if volume[-1] > volume[0] and _close(volume[-1], total):
        return [volume[-1] - v for v in volume], []
    if _close(volume[0], total):
        return volume, []
    if _close(sum(volume), total):
        below = np.cumsum(volume[::-1])[::-1].tolist()
        return below, ["volume converted from per-layer segments"]
    return integ, [f"provided volume inconsistent with area curve "
                   f"({volume[0]:.3g} vs {total:.3g} m3); integrated from area instead"]


def stats(curve):
    area0 = curve["area"][0]
    vol0 = curve["volume"][-1]
    return {
        "max_depth": curve["depth"][-1],
        "surface_area": area0,
        "volume": vol0,
        "mean_depth": round(vol0 / area0, 2) if area0 else None,
    }


def from_dem(depths, pixel_area, step=1.0):
    """Hypsometry from an array of depth values (positive down, NaN outside lake)."""
    d = np.asarray(depths, dtype=float)
    d = d[np.isfinite(d) & (d >= 0)]
    if d.size == 0:
        raise ValueError("DEM has no valid depths")
    levels = np.arange(0, math.ceil(d.max() / step) * step + step / 2, step)
    area = [(d >= z).sum() * pixel_area for z in levels]
    # volume below z: sum over pixels of max(depth - z, 0) * pixel area
    sorted_d = np.sort(d)
    prefix = np.concatenate([[0.0], np.cumsum(sorted_d)])
    volume = []
    for z in levels:
        idx = np.searchsorted(sorted_d, z, side="left")  # pixels deeper than z: sorted_d[idx:]
        deeper_sum = prefix[-1] - prefix[idx]
        volume.append((deeper_sum - (sorted_d.size - idx) * z) * pixel_area)
    return normalise({"depth": levels.tolist(), "area": area, "volume": volume, "interpolated": None})


def to_clean_json(lake, dataset, curve, provider):
    return {
        "id": lake["id"],
        "name": lake["name"],
        "dataset": dataset["id"],
        "provider": provider.get("name", dataset.get("provider")),
        "citation": dataset.get("citation") or provider.get("citation"),
        "licence": dataset.get("licence") or provider.get("licence"),
        "units": {"depth": "m", "area": "m2", "volume": "m3"},
        "stats": curve["stats"],
        "depth": curve["depth"],
        "area": curve["area"],
        "volume": curve["volume"],
        "interpolated": curve["interpolated"],
    }


def to_csv(curve):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["depth_m", "area_m2", "volume_m3", "interpolated"])
    for row in zip(curve["depth"], curve["area"], curve["volume"], curve["interpolated"]):
        w.writerow([_fmt(row[0]), _fmt(row[1]), _fmt(row[2]), "true" if row[3] else "false"])
    return buf.getvalue()


def _fmt(x):
    return str(int(x)) if float(x).is_integer() else repr(float(x))


def to_legacy(lake, curve, citation=None):
    """Render the old Datalakes morphology format for lakes that never had a Datalakes file."""
    area = curve["area"]
    radius = [round(math.sqrt(a / math.pi)) for a in area]
    dadz = ["null"] + [
        round((area[i] - area[i - 1]) / (curve["depth"][i] - curve["depth"][i - 1]) / area[i], 4)
        if area[i] else "null"
        for i in range(1, len(area))
    ]
    return {
        "id": lake["id"],
        "Depth": {"values": curve["depth"], "unit": "m"},
        "Area": {"values": area, "unit": "m2"},
        "Radius": {"values": radius, "unit": "m"},
        "Volume": {"values": [round(curve["volume"][-1] - v, 1) for v in curve["volume"]], "unit": "m3"},
        "(1/A)dA/dz": {"values": dadz, "unit": "m-1"},
        "Interpolated": {"values": ["true" if i else "false" for i in curve["interpolated"]], "unit": ""},
        "Source": citation or "",
    }
