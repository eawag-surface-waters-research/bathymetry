"""One-off migration of the Datalakes morphology data into the registry.

Inputs:
  raw/hypsometry/datalakes/{id}.json   Datalakes morphology files (copied verbatim)
  raw/datalakes_lakes.json             api.datalakes-eawag.ch/selectiontables/lakes
  raw/outlines/datalakes/swisslakes.json  Datalakes outlines (nodejs/data/morphology)
  EU-Hydro GeoPackage                  see common.EU_HYDRO

Outputs:
  registry/lakes/{id}-{slug}.yml, registry/providers.yml (only if missing),
  raw/outlines/datalakes/{id}.geojson for lakes kept on their Datalakes outline,
  registry/matches_review.csv

Usage: python -m pipeline.import_datalakes [--force]

This was run once (2026-12-18). The registry has been curated since (providers.yml, link and DEM
datasets), so do not rerun it with --force: that overwrites the curated files.
"""
import argparse
import csv
import json
import math
import re

from shapely.geometry import Point, mapping, shape
from shapely.ops import unary_union

from . import hypsometry
from .common import LAKES_DIR, RAW, REGISTRY, ascii_fold, dump_yaml, lake_file, slugify
from .outlines import ALPINE_BBOX, read_eu_hydro, to_laea

DL_DIR = RAW / "hypsometry" / "datalakes"
DL_OUTLINES = RAW / "outlines" / "datalakes" / "swisslakes.json"

# Datalakes "Source" text -> provider id. Unlisted sources get a slug of their text.
PROVIDER_IDS = [
    # (text in Datalakes "Source", provider id, short provider name, url)
    ("Canton of Berne", "canton-bern", "Canton of Bern", None),
    ("Ribi, Bührer", "ribi-1975", "Ribi, Bührer & Ambühl (1975 ff.)", None),
    ("GZUV", "gzuv-at", "GZÜV Austria", None),
    ("Kanton Zürich", "awel-zh", "AWEL, Canton of Zurich", None),
    ("Vector25", "eawag-vector25", "Eawag (from swisstopo Vector25)", None),
    ("swissBathy3D", "eawag-swissbathy3d", "Eawag (from swisstopo swissBATHY3D)", None),
    ("St. Gallen", "awe-sg", "AWE, Canton of St. Gallen", None),
    ("Glarus", "afue-gl", "AFU, Canton of Glarus", None),
    ("Ticino", "spaas-ti", "SPAAS, Canton of Ticino", None),
    ("Vaud", "dge-vd", "DGE, Canton of Vaud", None),
    ("Thurgau", "afu-tg", "AfU, Canton of Thurgau", None),
    ("Barbieri", "barbieri-polli-1992", "Barbieri & Polli (1992)", None),
    ("IGKB", "igkb", "IGKB Tiefenschärfe", None),
    ("Aquatic Physics Group", "unige-aphys", "Aquatic Physics Group, University of Geneva", None),
    ("Wirth et al", "wirth-2013", "Wirth et al. (2013)", None),
    ("Dresti", "dresti-fenocchi-2023", "Dresti & Fenocchi (2023)", "https://doi.org/10.5281/zenodo.7585971"),
    ("IGB Berlin", "igb-berlin", "IGB Berlin", None),
]
# The old Datalakes page showed this text when a file had no Source key.
MISSING_SOURCE = "Data sourced from Isabel Kiefer at EPFL."

# Approximate lake centres (lon, lat) for lakes without a Datalakes outline whose name does not
# match EU-Hydro. The nearest EU-Hydro polygon within HINT_RADIUS_M is used, then area-checked.
LOCATION_HINTS = {
    201: (14.093, 46.363),  # Lake Bled (EU-Hydro: Blejsko jezero)
    208: (13.42, 47.74),    # Wolfgangsee
    221: (9.26, 46.0),      # Lago di Como (EU-Hydro mislabels it LAGO DI MESCOLA)
    226: (12.73, 47.96),    # Tachinger See (one water body with Waginger See)
    231: (11.86, 47.86),    # Seehamer See
    233: (10.27, 47.63),    # Niedersonthofener See
}
HINT_RADIUS_M = 1000
# EU-Hydro REX omits countries for some shared lakes
COUNTRY_OVERRIDES = {10: ["AT", "CH", "DE"], 53: ["CH", "DE"], 22: ["CH", "IT"], 24: ["CH", "IT"],
                     14: ["CH", "IT"], 245: ["DE"]}
EXTRA_ALIASES = {221: ["Lake Como", "Lario"], 1: ["Lac Léman", "Genfersee"], 10: ["Bodensee"],
                 53: ["Untersee", "Bodensee"], 14: ["Lago Maggiore"], 22: ["Lago di Lugano"],
                 24: ["Lago di Lugano"], 4: ["Obersee", "Zürichsee"], 5: ["Zürichsee"]}

GENERIC = {"lake", "lago", "lac", "lej", "di", "de", "del", "della", "du", "la", "le", "l", "d",
           "upper", "lower", "oberer", "unterer", "obers", "grosser", "kleiner", "see", "lagh"}


def provider_for(source):
    if source is None:
        return "epfl-kiefer", MISSING_SOURCE
    if not source.strip():
        return "unknown", None
    for needle, pid, _, _ in PROVIDER_IDS:
        if needle.lower() in source.lower():
            return pid, source
    return slugify(source)[:40], source


PROVIDER_INFO = {pid: (name, url) for _, pid, name, url in PROVIDER_IDS}
PROVIDER_INFO["epfl-kiefer"] = ("Isabel Kiefer, EPFL", None)
PROVIDER_INFO["unknown"] = ("Unknown (from Datalakes)", None)


def core_name(name):
    name = re.sub(r"\(.*?\)", " ", ascii_fold(name))
    name = re.sub(r"\b[dl]'", " ", name)
    tokens = [t for t in re.split(r"[^a-z0-9]+", name) if t and t not in GENERIC]
    core = "".join(tokens)
    return re.sub(r"(er)?see$", "", core) or core


def edit_distance(a, b):
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def name_score(a, b):
    a, b = core_name(a), core_name(b)
    if not a or not b or b == "unk":
        return 0.0
    if a == b:
        return 1.0
    if len(a) >= 4 and len(b) >= 4 and (a in b or b in a):
        return 0.7
    if min(len(a), len(b)) >= 6 and edit_distance(a, b) <= 2:
        return 0.7
    return 0.0


def nice(name):
    return name.title() if name.isupper() else name


def countries(rex_values):
    out = []
    for rex in rex_values:
        for c in str(rex).split("/"):
            if c and c != "UNK" and c not in out:
                out.append(c)
    return out


def match_by_outline(outline_laea, eu, sindex):
    """EU-Hydro polygons mostly inside the Datalakes outline, and the IoU of their union."""
    idx = sindex.query(outline_laea, predicate="intersects")
    picked = []
    for i in idx:
        g = eu.geometry.iloc[i]
        if g.area and g.intersection(outline_laea).area / g.area >= 0.5:
            picked.append(i)
    if not picked:
        return [], 0.0, idx
    union = unary_union([eu.geometry.iloc[i] for i in picked])
    iou = union.intersection(outline_laea).area / union.union(outline_laea).area
    return picked, iou, idx


def match_by_attributes(name, elevation, surface_area, eu):
    """Best EU-Hydro polygon by name, surface area and altitude (no outline available)."""
    best = None
    for i, row in enumerate(eu.itertuples()):
        if not row.AREA_GEO or row.AREA_GEO <= 0:
            continue
        ratio = row.AREA_GEO / surface_area
        if not 0.5 <= ratio <= 2:
            continue
        ns = name_score(name, row.NAM)
        if ns == 0:
            continue
        area_s = max(0.0, 1 - abs(math.log(ratio)) / math.log(2))
        alt_diff = abs(row.ALTITUDE - elevation) if elevation is not None and row.ALTITUDE > -9000 else 999
        alt_s = max(0.0, 1 - alt_diff / 50)
        score = 2 * ns + area_s + alt_s
        if best is None or score > best[0]:
            best = (score, i, ns, ratio, alt_diff)
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="overwrite existing registry files")
    args = ap.parse_args()

    with open(RAW / "datalakes_lakes.json", encoding="utf-8") as f:
        table = {l["id"]: l for l in json.load(f)}
    with open(DL_OUTLINES, encoding="utf-8") as f:
        dl_outlines = {feat["properties"]["id"]: shape(feat["geometry"]).buffer(0)
                       for feat in json.load(f)["features"]}

    print("Reading EU-Hydro (Alpine bbox)...")
    eu = read_eu_hydro(bbox=ALPINE_BBOX).reset_index(drop=True)
    eu["geometry"] = eu.geometry.buffer(0)
    sindex = eu.sindex
    print(f"  {len(eu)} polygons")

    review = []
    slugs = set()
    providers = {}
    LAKES_DIR.mkdir(parents=True, exist_ok=True)

    for path in sorted(DL_DIR.glob("*.json"), key=lambda p: int(p.stem)):
        lake_id = int(path.stem)
        info = table[lake_id]
        name = info["name"].strip()
        elevation = float(info["elevation"]) if info.get("elevation") not in (None, "") else None
        raw_curve = hypsometry.read_datalakes(path)
        curve = hypsometry.normalise(raw_curve)
        surface_area = curve["stats"]["surface_area"]

        slug = slugify(name)
        if slug in slugs:
            slug = f"{slug}-{lake_id}"
        slugs.add(slug)

        aliases, country, eu_ids, method, confidence, note = [], [], [], "", "", ""
        review_note = None

        def area_ok(ids):
            a = sum(eu.AREA_GEO[eu.OBJECT_ID == i].iloc[0] for i in ids)
            return a / surface_area

        if lake_id in dl_outlines:
            o = to_laea(dl_outlines[lake_id])
            picked, iou, near = match_by_outline(o, eu, sindex)
            ids = [eu.OBJECT_ID.iloc[i] for i in picked]
            ratio = area_ok(ids) if ids else 0
            if picked and iou >= 0.7 and 0.8 <= ratio <= 1.25:
                eu_ids = ids
                method = "outline-overlap"
                confidence = "high" if iou >= 0.85 else "medium"
                note = f"IoU {iou:.2f}, area ratio {ratio:.2f}"
                country = countries(eu.REX.iloc[i] for i in picked)
                aliases = sorted({nice(eu.NAM.iloc[i]) for i in picked} - {"Unk", "UNK", name})
            else:
                method = "datalakes-outline"
                confidence = "high"
                note = f"kept Datalakes outline (best EU-Hydro IoU {iou:.2f}, area ratio {ratio:.2f})"
                country = countries(eu.REX.iloc[i] for i in near)
                out = RAW / "outlines" / "datalakes" / f"{lake_id}.geojson"
                with open(out, "w", encoding="utf-8") as f:
                    json.dump({"type": "Feature", "properties": {"id": lake_id, "name": name},
                               "geometry": mapping(dl_outlines[lake_id])}, f)
        else:
            best = match_by_attributes(name, elevation, surface_area, eu)
            if best:
                score, i, ns, ratio, alt_diff = best
                eu_ids = [eu.OBJECT_ID.iloc[i]]
                method = "name+area+altitude"
                good = 0.8 <= ratio <= 1.25 and alt_diff <= 20
                confidence = "high" if good else "low"
                note = (f"EU-Hydro '{eu.NAM.iloc[i]}' name {ns:.1f}, area ratio {ratio:.2f}, "
                        f"alt diff {alt_diff:.0f} m")
                country = countries([eu.REX.iloc[i]])
                if nice(eu.NAM.iloc[i]) != name:
                    aliases = [nice(eu.NAM.iloc[i])]
            elif lake_id in LOCATION_HINTS:
                p = to_laea(Point(*LOCATION_HINTS[lake_id]))
                d = eu.geometry.distance(p)
                i = int(d.idxmin())
                if d.iloc[i] <= HINT_RADIUS_M and name_score(name, eu.NAM.iloc[i]) == 0 and d.iloc[i] > 0 \
                        and abs(eu.ALTITUDE.iloc[i] - (elevation or 0)) > 20:
                    i = None
                if i is not None and d.iloc[i] <= HINT_RADIUS_M:
                    eu_ids = [eu.OBJECT_ID.iloc[i]]
                    ratio = eu.AREA_GEO.iloc[i] / surface_area
                    method = "location-hint"
                    confidence = "medium" if 0.8 <= ratio <= 1.25 else "low"
                    note = (f"EU-Hydro '{eu.NAM.iloc[i]}' {d.iloc[i]:.0f} m from hint, "
                            f"area ratio {ratio:.2f}, alt {eu.ALTITUDE.iloc[i]:.0f} m")
                    country = countries([eu.REX.iloc[i]])
                    if name_score(name, eu.NAM.iloc[i]) > 0 and nice(eu.NAM.iloc[i]) != name:
                        aliases = [nice(eu.NAM.iloc[i])]
                    if confidence == "low":
                        review_note = (f"outline area {eu.AREA_GEO.iloc[i] / 1e6:.2f} km2 but hypsometry "
                                       f"surface area {surface_area / 1e6:.2f} km2: check the hypsometry data")
                else:
                    method, confidence, note = "none", "none", "no EU-Hydro polygon near the location hint"
            else:
                method, confidence, note = "none", "none", "no name match in EU-Hydro (Alpine bbox)"
        if confidence == "none":
            review_note = "no outline: add outline.file or outline.eu_hydro"
        elif confidence == "low" and not review_note:
            review_note = f"outline match uncertain: {note}"
        country = COUNTRY_OVERRIDES.get(lake_id, country)
        aliases = list(dict.fromkeys(aliases + EXTRA_ALIASES.get(lake_id, [])))
        if not country:
            country = ["CH"] if lake_id < 200 else []

        provider_id, citation = provider_for(raw_curve["source_text"])
        providers.setdefault(provider_id, citation or "Unknown provider")

        entry = {
            "id": lake_id,
            "slug": slug,
            "name": name,
            "aliases": aliases,
            "country": country,
            "elevation_m": elevation,
            "outline": ({"eu_hydro": eu_ids} if eu_ids else
                        {"file": f"raw/outlines/datalakes/{lake_id}.geojson"} if method == "datalakes-outline"
                        else None),
            "datasets": [{
                "id": provider_id,
                "type": "hypsometry",
                "default": True,
                "provider": provider_id,
                "format": "datalakes",
                "source": f"raw/hypsometry/datalakes/{lake_id}.json",
                "citation": citation,
            }],
        }
        if review_note:
            entry["review"] = review_note
        if not aliases:
            del entry["aliases"]
        if entry["outline"] is None:
            del entry["outline"]

        target = lake_file(entry)
        existing = list(LAKES_DIR.glob(f"{lake_id}-*.yml"))
        if existing and not args.force:
            print(f"  skip {lake_id}: {existing[0].name} exists")
        else:
            for e in existing:
                e.unlink()
            dump_yaml(entry, target)

        review.append({
            "id": lake_id, "name": name, "method": method, "confidence": confidence,
            "eu_hydro": " ".join(eu_ids), "country": "/".join(country), "note": note,
            "provider": provider_id, "hypsometry_warnings": "; ".join(curve["warnings"]),
        })

    with open(REGISTRY / "matches_review.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(review[0]))
        w.writeheader()
        w.writerows(review)

    prov_path = REGISTRY / "providers.yml"
    if not prov_path.exists() or args.force:
        dump_yaml({pid: {"name": PROVIDER_INFO.get(pid, (text, None))[0],
                         "url": PROVIDER_INFO.get(pid, (None, None))[1],
                         "licence": "unspecified"}
                   for pid, text in sorted(providers.items())}, prov_path)

    counts = {}
    for r in review:
        counts[(r["method"], r["confidence"])] = counts.get((r["method"], r["confidence"]), 0) + 1
    for k, v in sorted(counts.items()):
        print(f"  {k[0]:20s} {k[1]:7s} {v}")


if __name__ == "__main__":
    main()
