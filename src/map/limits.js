// Keeps the map around the lakes. The centre is limited rather than the visible area (MapLibre's
// maxBounds), which would zoom in on tall phone screens until the outer lakes are cut off.

const MAX_MIN_ZOOM = 5; // on large screens the lakes still fit when zoomed in further than this
const FIT_MARGIN = 0.3; // zoom levels below the one where the lakes just fit
const TILE_SIZE = 512;

const clamp = (v, min, max) => Math.min(Math.max(v, min), max);
const mercatorX = (lng) => (lng + 180) / 360;
const mercatorY = (lat) => 0.5 - Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360)) / (2 * Math.PI);

// [west, south, east, north] around all lakes that have a location, or null if there are none
export function lakesArea(lakes) {
  const boxes = lakes.map((l) => l.bbox).filter(Boolean);
  if (!boxes.length) return null;
  return [0, 1, 2, 3].map((i) => (i < 2 ? Math.min : Math.max)(...boxes.map((b) => b[i])));
}

// Furthest zoom out for a map of this size (pixels): all lakes stay in view
export function minZoomFor([w, s, e, n], width, height) {
  const scale = Math.min(width / (mercatorX(e) - mercatorX(w)), height / (mercatorY(s) - mercatorY(n)));
  return clamp(Math.log2(scale / TILE_SIZE) - FIT_MARGIN, 0, MAX_MIN_ZOOM);
}

export const clampCenter = ([w, s, e, n], { lng, lat }) => [clamp(lng, w, e), clamp(lat, s, n)];
