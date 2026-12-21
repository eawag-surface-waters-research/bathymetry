"""Make the EU-Hydro GeoPackage used by the pipeline from the Copernicus basin files.

    python -m pipeline.eu_hydro FOLDER     # FOLDER: the unzipped Copernicus download

Merges the InlandWater layer of the basins that cover the Alps into raw/eu_hydro/europe_surface_water.gpkg.
"""
import argparse
import sys
from pathlib import Path

import pyogrio
from shapely import force_2d

from .common import EU_HYDRO, EU_HYDRO_LAYER

BASINS = ["danube", "po", "rhine", "rhone", "seine"]
SOURCE_LAYER = "InlandWater"
COLUMNS = ["OBJECT_ID", "NAM", "REX", "ALTITUDE", "AREA_GEO"]

HOW_TO_GET = f"""EU-Hydro GeoPackage not found: {EU_HYDRO}
It cannot be downloaded automatically, because Copernicus requires a (free) login:
  1. Log in and download "EU-Hydro River Network Database" version 1.3 (vector) from
     https://land.copernicus.eu/en/products/eu-hydro/eu-hydro-river-network-database
     Basins needed: {', '.join(BASINS)}
  2. Unzip the basin files into one folder
  3. python -m pipeline.eu_hydro FOLDER
If you already have the merged file, put it at the path above or set BATHY_EU_HYDRO to its location."""


def find_basins(folder):
    """{basin: path of its .gdb or .gpkg}, exiting with the missing names if any are absent."""
    found = {}
    for basin in BASINS:
        matches = sorted(p for ext in ("gdb", "gpkg") for p in Path(folder).rglob(f"euhydro_{basin}_*.{ext}"))
        if matches:
            found[basin] = matches[0]
    missing = [b for b in BASINS if b not in found]
    if missing:
        sys.exit(f"No euhydro_<basin>_*.gdb or .gpkg under {folder} for: {', '.join(missing)} (are the files unzipped?)")
    return found


def merge(folder, out):
    basins = find_basins(folder)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.stem + ".partial.gpkg")
    tmp.unlink(missing_ok=True)
    total = 0
    for basin, path in basins.items():
        df = pyogrio.read_dataframe(path, layer=SOURCE_LAYER, columns=COLUMNS)
        df["geometry"] = force_2d(df.geometry.values)
        pyogrio.write_dataframe(df, tmp, layer=EU_HYDRO_LAYER, append=tmp.exists(), promote_to_multi=True)
        print(f"{basin}: {len(df)} polygons from {path.name}")
        total += len(df)
    tmp.replace(out)
    print(f"wrote {total} polygons to {out}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", help="folder with the unzipped basin files")
    args = ap.parse_args()
    if EU_HYDRO.exists():
        sys.exit(f"{EU_HYDRO} already exists: delete it first to rebuild it")
    merge(args.folder, EU_HYDRO)


if __name__ == "__main__":
    main()
