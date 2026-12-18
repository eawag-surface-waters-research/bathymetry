// Depth under the cursor from terrain-RGB tiles. Port of headwater.ch getTerrainDepth
// (src/pages/home/home.jsx): depth_m = -10000 + (R*65536 + G*256 + B) * 0.1

const TILE = 256;

export function tileCoords(lng, lat, z) {
  const n = 2 ** z;
  const latRad = (lat * Math.PI) / 180;
  const fx = ((lng + 180) / 360) * n;
  const fy = ((1 - Math.log(Math.tan(latRad) + 1 / Math.cos(latRad)) / Math.PI) / 2) * n;
  const x = Math.floor(fx);
  const y = Math.floor(fy);
  return { x, y, px: Math.floor((fx - x) * TILE), py: Math.floor((fy - y) * TILE) };
}

// Edge pixels are partly transparent; treat alpha < 128 as outside the lake.
export function decodeDepth(r, g, b, a = 255) {
  if (a < 128) return null;
  const d = -10000 + (r * 65536 + g * 256 + b) * 0.1;
  return Math.max(0, Math.round(d * 10) / 10);
}

export function tileUrl(template, z, x, y) {
  return template.replace("{z}", z).replace("{x}", x).replace("{y}", y);
}

// Returns depthAt(template, lng, lat, mapZoom, [minZoom, maxZoom]) -> Promise<number|null>
export function createDepthReader() {
  const cache = new Map();
  const load = (url) => {
    if (!cache.has(url)) {
      cache.set(
        url,
        new Promise((resolve) => {
          const img = new Image();
          img.crossOrigin = "anonymous";
          img.onload = () => {
            const canvas = document.createElement("canvas");
            canvas.width = img.width;
            canvas.height = img.height;
            const ctx = canvas.getContext("2d", { willReadFrequently: true });
            ctx.drawImage(img, 0, 0);
            resolve(ctx);
          };
          img.onerror = () => resolve(null);
          img.src = url;
        })
      );
    }
    return cache.get(url);
  };
  return async function depthAt(template, lng, lat, mapZoom, [minZoom, maxZoom]) {
    // MapLibre zoom is in 512 px units; 256 px tiles at mapZoom + 1 match screen resolution
    const z = Math.max(minZoom, Math.min(maxZoom, Math.round(mapZoom) + 1));
    const { x, y, px, py } = tileCoords(lng, lat, z);
    const ctx = await load(tileUrl(template, z, x, y));
    if (!ctx) return null;
    const [r, g, b, a] = ctx.getImageData(px, py, 1, 1).data;
    return decodeDepth(r, g, b, a);
  };
}
