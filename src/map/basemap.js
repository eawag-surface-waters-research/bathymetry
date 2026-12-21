// Basemaps ported from alplakes-react (src/components/leaflet/maplibre_basemap.js and src/config.json)
// so the two sites look the same. "map" is the Alplakes vector style (OpenFreeMap + Mapterhorn
// hillshade); "satellite" is the Alplakes imagery basemap.
import { setWorkerUrl } from "maplibre-gl";
// eslint-disable-next-line import/no-webpack-loader-syntax
import maplibreWorkerUrl from "!!file-loader?esModule=false&name=static/js/[name].[contenthash:8].[ext]!maplibre-gl/dist/maplibre-gl-csp-worker.js";

// MapLibre's built-in worker is created from the source of a function in its bundle. In production
// builds Babel moves helpers out of that function, so the worker crashes and no tiles render.
// The prebuilt worker file bypasses Babel (same fix as Alplakes).
setWorkerUrl(maplibreWorkerUrl);

const DETAIL_MIN_ZOOM = 10;
const GLYPHS = "https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf";

const OPENFREEMAP = {
  type: "vector",
  url: "https://tiles.openfreemap.org/planet",
  attribution:
    '<a href="https://openfreemap.org">OpenFreeMap</a> &copy; <a href="https://www.openmaptiles.org/">OpenMapTiles</a> Data from <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
};

// Fades out as you zoom out, so the borders stay in the background of the overview
const countryBorders = (color, opacity = 1) => ({
  id: "country-borders",
  type: "line",
  source: "openfreemap",
  "source-layer": "boundary",
  filter: ["all", ["==", ["get", "admin_level"], 2], ["!=", ["get", "maritime"], 1]],
  layout: { "line-join": "round" },
  paint: {
    "line-color": color,
    "line-opacity": ["interpolate", ["linear"], ["zoom"], 4, 0.25 * opacity, 6, 0.45 * opacity, 10, opacity],
    "line-width": ["interpolate", ["linear"], ["zoom"], 4, 0.5, 6, 0.8, 12, 1.8],
    "line-dasharray": [3, 2],
  },
});

const placeLabelLayout = (language, textSize) => ({
  "text-field": ["coalesce", ["get", `name:${language.toLowerCase()}`], ["get", "name"]],
  "text-font": ["Noto Sans Regular"],
  "text-size": textSize,
});

const placeLabelPaint = (dark) => ({
  "text-color": dark ? "#aab0b8" : "#555b61",
  "text-halo-color": dark ? "#1c1f24" : "#f2f2ee",
  "text-halo-width": 1.2,
});

const vectorStyle = (dark = false, language = "en") => ({
  version: 8,
  glyphs: GLYPHS,
  sources: {
    terrain: {
      type: "raster-dem",
      tiles: ["https://tiles.mapterhorn.com/{z}/{x}/{y}.webp"],
      encoding: "terrarium",
      tileSize: 512,
      maxzoom: 16,
      attribution: '<a href="https://mapterhorn.com/attribution">&copy; Mapterhorn</a>',
    },
    openfreemap: OPENFREEMAP,
  },
  layers: [
    { id: "background", type: "background", paint: { "background-color": dark ? "#1c1f24" : "#f2f2ee" } },
    {
      id: "hillshade",
      type: "hillshade",
      source: "terrain",
      paint: {
        "hillshade-shadow-color": dark ? "#000000" : "#8a8f94",
        "hillshade-highlight-color": dark ? "#4a505a" : "#ffffff",
      },
    },
    {
      id: "water",
      type: "fill",
      source: "openfreemap",
      "source-layer": "water",
      paint: { "fill-color": dark ? "#2b3a47" : "#bcd3e0" },
    },
    {
      id: "waterway",
      type: "line",
      source: "openfreemap",
      "source-layer": "waterway",
      layout: { "line-cap": "round", "line-join": "round" },
      paint: {
        "line-color": dark ? "#2b3a47" : "#bcd3e0",
        "line-width": [
          "interpolate", ["linear"], ["zoom"],
          6, ["match", ["get", "class"], "river", 0.5, 0.4],
          12, ["match", ["get", "class"], "river", 1.5, 1],
        ],
      },
    },
    {
      id: "major-roads",
      type: "line",
      source: "openfreemap",
      "source-layer": "transportation",
      minzoom: DETAIL_MIN_ZOOM,
      filter: [
        "all",
        ["in", ["get", "class"], ["literal", ["motorway", "trunk", "primary"]]],
        ["!=", ["get", "brunnel"], "tunnel"],
      ],
      layout: { "line-cap": "round", "line-join": "round" },
      paint: {
        "line-color": dark ? "#3a3f47" : "#d8d5cd",
        "line-width": ["interpolate", ["linear"], ["zoom"], 10, 0.5, 16, 2],
      },
    },
    countryBorders(dark ? "#8a919a" : "#5f656b"),
    {
      id: "village-labels",
      type: "symbol",
      source: "openfreemap",
      "source-layer": "place",
      minzoom: DETAIL_MIN_ZOOM,
      filter: ["==", ["get", "class"], "village"],
      layout: placeLabelLayout(language, ["interpolate", ["linear"], ["zoom"], 10, 10, 16, 13]),
      paint: placeLabelPaint(dark),
    },
    {
      id: "place-labels",
      type: "symbol",
      source: "openfreemap",
      "source-layer": "place",
      filter: ["in", ["get", "class"], ["literal", ["city", "town"]]],
      layout: placeLabelLayout(language, ["interpolate", ["linear"], ["zoom"], 6, 10, 12, 14]),
      paint: placeLabelPaint(dark),
    },
  ],
});

const rasterStyle = (tiles, attribution, maxzoom) => ({
  version: 8,
  glyphs: GLYPHS,
  sources: {
    raster: { type: "raster", tiles: [tiles], tileSize: 256, maxzoom, attribution },
    openfreemap: OPENFREEMAP,
  },
  layers: [
    { id: "background", type: "background", paint: { "background-color": "#f2f2ee" } },
    { id: "raster", type: "raster", source: "raster" },
    countryBorders("#ffffff", 0.7),
  ],
});

export const BASEMAPS = {
  map: { title: "Map", style: () => vectorStyle(false, "en") },
  satellite: {
    title: "Imagery",
    style: () =>
      rasterStyle(
        "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        "Tiles &copy; Esri &mdash; Source: Esri, i-cubed, USDA, USGS, AEX, GeoEye, Getmapping, Aerogrid, IGN, IGP, UPR-EGP, and the GIS User Community",
        19
      ),
  },
};
