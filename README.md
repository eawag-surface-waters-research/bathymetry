# Lake bathymetry

Bathymetry of Alpine lakes: hypsometric curves, depth maps and links to the data providers, plus a
static JSON/CSV API so other applications can fetch a lake's hypsometric curve by id.

- **Front end**: React 18 + react-scripts 5 (same stack as [Alplakes](https://github.com/eawag-surface-waters-research/alplakes-react)), MapLibre via react-map-gl, D3. Hosted on AWS Amplify.
- **Data**: a Python pipeline turns the lake registry into static files in `public/data/`. They are committed
  to git and served with the website at `/data/`, so there is no separate data hosting.

## Layout

```
registry/lakes/{id}-{slug}.yml   one file per lake: the source of truth
registry/providers.yml           data providers (name, url, licence)
registry/schema.json             JSON Schema for lake files
registry/matches_review.csv      how each migrated lake was matched to an EU-Hydro outline
raw/                             pipeline inputs (hypsometry files, Datalakes outlines; see Raw data for what is not in git)
pipeline/                        build.py, eu_hydro.py, hypsometry.py, outlines.py, vector25_hypsometry.py, ofb_hypsometry.py, import_datalakes.py (one-off), tests/
pipeline/tiles/                  scripts that make the depth map tiles (run by hand, not part of build.py)
public/data/                     pipeline output (generated: rebuild, don't edit by hand)
src/                             React app
```

## Data API

All files are static, served under `https://<site>/data/`. They are meant for scripts and local applications
(Python, R, curl, ...); there is no CORS header, so JavaScript on other websites cannot fetch them.
Lakes are identified by their numeric id, which is the Datalakes lake id.

| URL | Content |
|---|---|
| `/data/hypsometry/index.json` | all lakes: id, slug, name, country, EU-Hydro ids, datasets |
| `/data/hypsometry/{id}.json` / `.csv` | default hypsometric curve (depth, area, cumulative volume from the surface, interpolated) |
| `/data/hypsometry/{id}/{dataset}.json` / `.csv` | a specific dataset |
| `/data/catalogue.json`, `/data/outlines.geojson` | used by the website |
| `/data/lakes/{id}/metadata.json`, `/data/lakes/{id}/outline.geojson` | per-lake details |

## Raw data

The hypsometry files and Datalakes outlines are in git. These inputs are not:

| Data | Needed for | How to get it | Location |
|---|---|---|---|
| EU-Hydro v1.3 lake polygons | `pipeline.build` | By hand, needs a free Copernicus login: see below | `raw/eu_hydro/europe_surface_water.gpkg`, or set `BATHY_EU_HYDRO` |
| swissBATHY3D grids | `pipeline/tiles/swissbathy_hillshade.py` | Automatic: downloaded from swisstopo if not there (up to several hundred MB per lake) | `raw/dem/tiles/` |
| Vector25 depth contours | `pipeline/tiles/bathymetry_dem.py`, `pipeline.vector25_hypsometry` | By hand, no known public download: `Vector25_Contour_All_Lakes` in Eawag's internal geodata | `raw/dem/vector25/bathymetry_Lakes_CH.*` |
| French lake depth soundings (OFB, 99 MB) | `pipeline.ofb_hypsometry` | By hand: [Bathymétrie plans d'eau](https://www.data.gouv.fr/datasets/bathymetrie-plans-deau) on data.gouv.fr, no login | `raw/dem/ofb/points_bathy_bruts_plans_d_eau_20161020.tab`, or `--file` |

The website and `npm` commands need none of them. A script that lacks an input stops and says how to get it.

For EU-Hydro, download the Danube, Po, Rhine, Rhone and Seine basins of the
[EU-Hydro River Network Database](https://land.copernicus.eu/en/products/eu-hydro/eu-hydro-river-network-database),
unzip them into one folder and merge them with `.venv/bin/python -m pipeline.eu_hydro FOLDER`.

## Development

```bash
# pipeline (building needs the EU-Hydro GeoPackage, see Raw data)
uv venv .venv --python 3.12 && uv pip install --python .venv/bin/python -r pipeline/requirements.txt
.venv/bin/python -m pipeline.build --validate   # check the registry
.venv/bin/python -m pipeline.build              # rebuild public/data/
.venv/bin/python -m pytest pipeline/tests

# website (Node 22)
npm install
npm start         # http://localhost:3000
npm test
```

## Adding a lake or dataset

1. Use the lake's Datalakes id, so an id means the same lake in both: look it up at
   `https://api.datalakes-eawag.ch/selectiontables/lakes`, or add the lake to Datalakes to get one. Do not take the
   next free id in this registry, as Datalakes may use it for another lake. Create `registry/lakes/{id}-{slug}.yml`:

   ```yaml
   id: 999                                  # the id Datalakes gave the lake
   slug: lago-di-varese
   name: Lago di Varese
   aliases: [Lake Varese]
   country: [IT]
   elevation_m: 238
   outline: { eu_hydro: [IW24000000] }      # EU-Hydro OBJECT_ID(s), or { file: raw/outlines/x.geojson }
                                            # add subtract: [53] to cut out lake 53 if the polygon also covers it
   datasets:
     - id: arpa-lombardia
       type: hypsometry
       default: true
       provider: arpa-lombardia             # add it to registry/providers.yml
       format: csv                          # or datalakes
       source: raw/hypsometry/varese.csv
       columns: { depth: Depth_m, area: Area_km2 }   # CSV headers, if not depth/area/volume
       scale: { area: 1000000 }             # to SI units (m, m2, m3)
       licence: CC-BY-4.0
     - id: provider-link
       type: link
       provider: arpa-lombardia
       title: Original data
       url: https://example.org/varese
   ```

   A bathymetry map is a `type: dem` dataset with `tiles` (hillshade and terrain-RGB XYZ templates), `bounds`
   and zoom ranges, as in `registry/lakes/1-lake-geneva.yml`. The maps are hosted by headwater.ch; [pipeline/tiles](pipeline/tiles/README.md) has the scripts that make them.
   Use the `swisstopo` provider for swissBATHY3D maps and `eawag-vector25` for maps interpolated from Vector25 contours.

   If you make a curve or map in a new way, describe it on the About page (`src/pages/about/About.jsx`) and link its
   provider to the description in `METHOD_SECTIONS` in `src/pages/explorer/lake/LakePanel.jsx`.

2. `python -m pipeline.build`, which validates the registry and rebuilds `public/data/`. Commit the YAML,
   any raw files and the rebuilt `public/data/`, and open a pull request. Merging to `master` redeploys the
   site, and the lake appears on the website and in the API a few minutes later.

Volume in the clean format is cumulative from the surface (0 at the surface, the lake volume at the deepest
point). The pipeline accepts the three conventions found in provider data (volume below depth, cumulative
from the surface, per-layer segments) and records a warning when it has to recompute a volume column.

### Curves from Vector25 contours

`python -m pipeline.vector25_hypsometry --shp FILE` measures the area inside each depth contour and writes
`raw/hypsometry/vector25/{id}.csv`; no DEM is made. The files are in git, so this only has to be run to change them.
To add a lake, add its id and shapefile name to `LAKES` in the script. The curves end at the deepest contour
rather than the deepest point, which the `note` of the dataset tells users (it is added to `warnings` in the API).

### Curves from French depth soundings

`python -m pipeline.ofb_hypsometry --file FILE` joins the soundings published by OFB and the lake's outline (depth 0)
into a surface of triangles, measures the area at or below each metre and writes `raw/hypsometry/ofb/{id}.csv`; no DEM
is made. The files are in git, so this only has to be run to change them, or after changing one of the outlines.
To add a lake, create its registry file first, then add its id and `code_gene` to `LAKES` in the script. Compare the
result with published values: Lac des Rousses (V2405043) was left out because its few soundings miss the deepest part.

## Deployment

Everything is one Amplify app connected to this repo; a push to `master` builds and deploys the site and data.

- `amplify.yml`: Node 22, `npm ci`, `npm run build` (the build copies `public/data/` to `build/data/`).
- `customHttp.yml`: a 1 hour cache on `/data/**`. It deliberately sets no CORS header (see Data API).
- Rewrite rule (Amplify console, Rewrites and redirects), so deep links such as `/lake/5/...` serve the app:
  source `</^[^.]+$|\.(?!(css|gif|ico|jpg|js|png|txt|svg|woff|woff2|ttf|map|json|csv|geojson|webp)$)([^.]+$)/>`,
  target `/index.html`, type `200 (Rewrite)`. Keep `json`, `csv` and `geojson` in the list, or data files are
  answered with the app's HTML instead of the file (or a 404).
- Datalakes: do not redirect `/externaldata/morphology/:id` to this site. Depth and area have the same values here,
  but the JSON layout differs (`depth` instead of `Depth.values`) and volume is cumulative from the surface. Move
  applications to `https://<site>/data/hypsometry/{id}.json` one by one, and keep serving the old files until then.
- **headwater.ch tiles**: the `assets.headwater.ch` CORS rule must allow the website's domain (it currently allows `localhost:3000`).
- `package.json` pins `@rushstack/eslint-patch` to 1.2.0 (the Alplakes lockfile version); newer versions break the CRA ESLint config.
