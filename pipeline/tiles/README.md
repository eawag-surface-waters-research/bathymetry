# Depth map tiles

Scripts that make the hillshade and terrain-RGB tiles referenced by the `type: dem` datasets in `registry/lakes/`.
They are run by hand and are not part of `pipeline.build`. Copied from https://github.com/JamesRunnalls/bathymetry.

| Script | Input | Lakes |
|---|---|---|
| `swissbathy_hillshade.py` | swissBATHY3D, downloaded from the swisstopo STAC API | those with provider `swisstopo` |
| `bathymetry_dem.py` | Vector25 depth contours, interpolated | those with provider `eawag-vector25` |
| `generate_tiles.py` | GeoTIFFs from the scripts above | all: XYZ tiles, optional upload |

Downloads and outputs go to `raw/dem/`, which is not in git. swissBATHY3D is downloaded on first use and reused after
that; delete `raw/dem/tiles/swissbathy_tiles_<lake>/` to fetch it again. The Vector25 contours have to be copied by hand
to `raw/dem/vector25/` (or pass `--shp`): see Raw data in the [main README](../../README.md#raw-data). `raw/tiles/lakes.geojson` holds the outlines used to
mask the swissBATHY3D maps and the short lake names used in the tile URLs.

## Requirements

```bash
conda install -c conda-forge rasterio numpy scipy fiona shapely requests matplotlib cmocean gdal
```

`--method grass_rst` also needs GRASS GIS, and `--upload` needs a configured `rclone`.

## Usage

```bash
# swissBATHY3D: one lake (omit --lake for all)
python pipeline/tiles/swissbathy_hillshade.py --lake zugersee --multidirectional \
    --colormap Blues_r --colormap-range 0.0 0.5 --terrain-rgb
python pipeline/tiles/generate_tiles.py raw/dem/output/

# Vector25: one lake (--list-lakes prints the names)
python pipeline/tiles/bathymetry_dem.py --lake Sihlsee --hillshade --terrain-rgb
python pipeline/tiles/generate_tiles.py raw/dem/vector/output/

# Tile and upload
python pipeline/tiles/generate_tiles.py raw/dem/output/ --upload REMOTE:BUCKET
```

Tiles are written to an `xyz/` folder next to the GeoTIFF folder. Tile sets that already exist are skipped.
`bathymetry_dem.py` names its files after the lake (`Lac_Brenet_...`): rename them to the short name used in the
tile URL (`brenet_...`) before tiling. The options used for the published Vector25 tiles were not recorded.
