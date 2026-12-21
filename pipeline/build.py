"""Build the public data layout from the registry.

    python -m pipeline.build --validate          # checks only
    python -m pipeline.build                     # rebuild public/data/ (all lakes)

The output is committed to git and served with the website by Amplify at /data/:
    catalogue.json, outlines.geojson
    hypsometry/index.json, hypsometry/{id}.json|csv, hypsometry/{id}/{dataset}.json|csv
    legacy/morphology/{id}.json
    lakes/{id}/metadata.json, lakes/{id}/outline.geojson
DEM tiles are referenced by URL (currently hosted by headwater.ch), not copied.
"""
import argparse
import datetime as dt
import json
import shutil
import sys

import jsonschema

from . import eu_hydro, hypsometry, outlines
from .common import EU_HYDRO, LAKES_DIR, OUT, REGISTRY, ROOT, lake_file, load_providers, load_registry, write_json


# ---------------------------------------------------------------- validation

def validate(lakes, providers):
    """Return (errors, warnings)."""
    with open(REGISTRY / "schema.json", encoding="utf-8") as f:
        schema = json.load(f)
    errors, warnings = [], []
    ids, slugs = {}, {}
    for lake in lakes:
        tag = f"lake {lake.get('id')}"
        for e in jsonschema.Draft202012Validator(schema).iter_errors(lake):
            errors.append(f"{tag}: {'/'.join(map(str, e.path))}: {e.message}")
        if lake.get("id") in ids:
            errors.append(f"{tag}: duplicate id")
        if lake.get("slug") in slugs:
            errors.append(f"{tag}: duplicate slug {lake['slug']} (also lake {slugs[lake['slug']]})")
        ids[lake.get("id")] = True
        slugs[lake.get("slug")] = lake.get("id")
        if "slug" in lake and not lake_file(lake).exists():
            errors.append(f"{tag}: file should be named {lake_file(lake).name}")
        hyps = [d for d in lake.get("datasets", []) if d.get("type") == "hypsometry"]
        if sum(1 for d in hyps if d.get("default")) > 1:
            errors.append(f"{tag}: more than one default hypsometry dataset")
        ds_ids = [d.get("id") for d in lake.get("datasets", [])]
        if len(ds_ids) != len(set(ds_ids)):
            errors.append(f"{tag}: duplicate dataset ids")
        for d in lake.get("datasets", []):
            if d.get("provider") not in providers:
                errors.append(f"{tag}: dataset {d.get('id')}: unknown provider {d.get('provider')}")
            src = d.get("source")
            if src and not (ROOT / src).exists():
                errors.append(f"{tag}: dataset {d.get('id')}: missing source {src}")
        outline = lake.get("outline") or {}
        if "file" in outline and not (ROOT / outline["file"]).exists():
            errors.append(f"{tag}: missing outline file {outline['file']}")
        if not outline:
            warnings.append(f"{tag} ({lake.get('name')}): no outline, not shown on the map")
        if lake.get("review"):
            warnings.append(f"{tag} ({lake.get('name')}): review: {lake['review']}")
    if EU_HYDRO.exists():
        all_eu = [i for l in lakes for i in (l.get("outline") or {}).get("eu_hydro", [])]
        for missing in outlines.eu_hydro_ids_exist(all_eu):
            errors.append(f"EU-Hydro id {missing} not found in {EU_HYDRO.name}")
    else:
        warnings.append(f"{EU_HYDRO} not found: EU-Hydro ids not checked")
    unspecified = sorted({pid for pid, p in providers.items() if (p or {}).get("licence") in (None, "unspecified")})
    if unspecified:
        warnings.append(f"{len(unspecified)} providers have no licence: {', '.join(unspecified)}")
    return errors, warnings


# ---------------------------------------------------------------- build

def read_curve(dataset):
    src = ROOT / dataset["source"]
    if dataset.get("format", "datalakes") == "datalakes":
        raw = hypsometry.read_datalakes(src)
    elif dataset["format"] == "csv":
        raw = hypsometry.read_csv(src, dataset.get("columns"), dataset.get("scale"))
    else:
        raise ValueError(f"unsupported hypsometry format {dataset['format']}")
    return hypsometry.normalise(raw)


def dataset_meta(ds, providers, base):
    p = providers.get(ds["provider"]) or {}
    meta = {
        "id": ds["id"],
        "type": ds["type"],
        "title": ds.get("title"),
        "provider": {"id": ds["provider"], "name": p.get("name"), "url": p.get("url")},
        "citation": ds.get("citation") or p.get("citation"),
        "licence": ds.get("licence") or p.get("licence"),
    }
    for key in ("url", "description"):
        if ds.get(key):
            meta[key] = ds[key]
    if ds["type"] == "download":
        meta["files"] = ds["files"]
    return {k: v for k, v in meta.items() if v is not None}


def build(lakes, providers, out):
    eu_cache = outlines.eu_cache_for(lakes) if EU_HYDRO.exists() else {}
    catalogue, overview, index = [], [], []
    for lake in lakes:
        lid = lake["id"]
        base = f"lakes/{lid}"
        datasets_meta, stats, warnings = [], None, []
        hyps = [d for d in lake["datasets"] if d["type"] == "hypsometry"]
        default = next((d for d in hyps if d.get("default")), hyps[0] if hyps else None)

        for ds in lake["datasets"]:
            meta = dataset_meta(ds, providers, base)
            if ds["type"] == "hypsometry":
                curve = read_curve(ds)
                clean = hypsometry.to_clean_json(lake, ds, curve, providers.get(ds["provider"]) or {})
                if curve["warnings"]:
                    clean["warnings"] = curve["warnings"]
                    warnings += [f"{ds['id']}: {w}" for w in curve["warnings"]]
                write_json(clean, out / "hypsometry" / str(lid) / f"{ds['id']}.json")
                (out / "hypsometry" / str(lid) / f"{ds['id']}.csv").write_text(hypsometry.to_csv(curve))
                meta["files"] = {"json": f"hypsometry/{lid}/{ds['id']}.json",
                                 "csv": f"hypsometry/{lid}/{ds['id']}.csv"}
                meta["stats"] = curve["stats"]
                if ds is default:
                    meta["default"] = True
                    stats = curve["stats"]
                    write_json(clean, out / "hypsometry" / f"{lid}.json")
                    (out / "hypsometry" / f"{lid}.csv").write_text(hypsometry.to_csv(curve))
                    legacy = out / "legacy" / "morphology" / f"{lid}.json"
                    legacy.parent.mkdir(parents=True, exist_ok=True)
                    if ds.get("format", "datalakes") == "datalakes":
                        shutil.copyfile(ROOT / ds["source"], legacy)
                    else:
                        write_json(hypsometry.to_legacy(lake, curve, meta.get("citation")), legacy)
            elif ds["type"] == "dem":
                meta.update({
                    "tiles": ds["tiles"],
                    "bounds": ds["bounds"],
                    "hillshade_zoom": ds.get("hillshade_zoom", [7, 13]),
                    "terrain_zoom": ds.get("terrain_zoom", [7, 12]),
                    "terrain_encoding": "depth_m = -10000 + (R*65536 + G*256 + B) * 0.1",
                })
            datasets_meta.append(meta)

        entry = {
            "id": lid,
            "slug": lake["slug"],
            "name": lake["name"],
            "aliases": lake.get("aliases", []),
            "country": lake.get("country", []),
            "elevation": lake.get("elevation_m"),
            "max_depth": (stats or {}).get("max_depth", lake.get("max_depth_m")),
            "mean_depth": (stats or {}).get("mean_depth"),
            "area": (stats or {}).get("surface_area"),
            "volume": (stats or {}).get("volume"),
            "has_hypsometry": bool(hyps),
            "has_dem": any(d["type"] == "dem" for d in lake["datasets"]),
            "has_3d_download": any(d["type"] == "download" for d in lake["datasets"]),
            "providers": sorted({d["provider"] for d in lake["datasets"]}),
        }
        if lake.get("outline"):
            geom = outlines.load_outline(lake, eu_cache)
            pt = geom.representative_point()
            entry["centroid"] = [round(pt.x, 5), round(pt.y, 5)]
            entry["bbox"] = [round(v, 5) for v in geom.bounds]
            if entry["area"] is None:
                entry["area"] = round(outlines.area_m2(geom))
            write_json(outlines.feature(geom, {"id": lid, "name": lake["name"]}), out / base / "outline.geojson")
            overview.append(outlines.feature(outlines.simplify(geom), {"id": lid}))
        catalogue.append(entry)

        write_json({**entry, "datasets": datasets_meta, "warnings": warnings,
                    "outline": f"{base}/outline.geojson" if lake.get("outline") else None},
                   out / base / "metadata.json", compact=False)
        index.append({"id": lid, "slug": lake["slug"], "name": lake["name"], "country": entry["country"],
                      "eu_hydro": (lake.get("outline") or {}).get("eu_hydro", []),
                      "default": default["id"] if default else None,
                      "datasets": [d["id"] for d in hyps]})

    generated = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    prov_public = {pid: {k: v for k, v in (p or {}).items() if v is not None} for pid, p in providers.items()}
    write_json({"generated": generated, "lakes": catalogue, "providers": prov_public}, out / "catalogue.json")
    write_json({"type": "FeatureCollection", "features": overview}, out / "outlines.geojson")
    write_json({"generated": generated, "lakes": index}, out / "hypsometry" / "index.json")
    return catalogue


def reset_output(out):
    """Start from an empty folder so lakes or datasets removed from the registry leave no stale files."""
    if out.is_symlink():
        out.unlink()
    elif out.exists():
        if any(out.iterdir()) and not (out / "catalogue.json").exists():
            sys.exit(f"{out} is not empty and does not look like a previous build: not deleting it")
        shutil.rmtree(out)
    out.mkdir(parents=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--validate", action="store_true", help="validate the registry only")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()

    lakes = load_registry()
    providers = load_providers()
    errors, warnings = validate(lakes, providers)
    for w in warnings:
        print("warning:", w)
    for e in errors:
        print("ERROR:", e)
    print(f"{len(lakes)} lakes, {len(errors)} errors, {len(warnings)} warnings")
    if errors:
        sys.exit(1)
    if args.validate:
        return
    # Before reset_output, so a missing input never costs the existing output
    if not EU_HYDRO.exists() and any("eu_hydro" in (l.get("outline") or {}) for l in lakes):
        sys.exit(eu_hydro.HOW_TO_GET)

    from pathlib import Path
    out = Path(args.out)
    reset_output(out)
    catalogue = build(lakes, providers, out)
    print(f"wrote {len(catalogue)} lakes to {out}")


if __name__ == "__main__":
    main()
