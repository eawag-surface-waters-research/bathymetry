// Lake depth contours (every 20 m, Swiss lakes) from the swisstopo base map vector tiles, shown for
// lakes without a depth map. They are class "water" of the "contour_line" layer and complete from
// zoom 12. A few lakes have a lake_depth, the others only ele, the elevation of the lake bed in m a.s.l.
export const CONTOUR_SOURCE = {
  type: "vector",
  tiles: ["https://vectortiles.geo.admin.ch/tiles/ch.swisstopo.base.vt/v1.0.0/{z}/{x}/{y}.pbf"],
  bounds: [5.9, 45.7, 10.6, 47.9],
  minzoom: 12,
  maxzoom: 14,
  attribution: '&copy; <a href="https://www.swisstopo.admin.ch">swisstopo</a>',
};
export const CONTOUR_LAYER = "contour_line";

export const showsContours = (lake) => !!lake && !lake.has_dem && lake.country.includes("CH");

// Depth in m (positive downwards) of a contour in a lake with this surface elevation
export const contourDepth = (elevation) => {
  const depth = ["abs", ["get", "lake_depth"]];
  if (elevation == null) return depth;
  return ["case", ["has", "lake_depth"], depth, ["round", ["-", elevation, ["get", "ele"]]]];
};

// Contours of one lake. The tiles do not say which lake a contour belongs to, so it is found from the
// outline; without a surface elevation, ele cannot be turned into a depth.
export const contourFilter = (elevation, outline) => [
  "all",
  ["==", ["get", "class"], "water"],
  elevation == null ? ["has", "lake_depth"] : ["any", ["has", "lake_depth"], ["has", "ele"]],
  [">", contourDepth(elevation), 0],
  ["==", ["distance", outline], 0],
];
