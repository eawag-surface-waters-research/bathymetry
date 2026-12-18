import { decodeDepth, tileCoords, tileUrl } from "./terrain";

test("tile coordinates match the XYZ scheme", () => {
  // A Lake Zurich point; assets.headwater.ch serves tiles_zurich_terrain/12/2145/1435.png
  const { x, y, px, py } = tileCoords(8.6, 47.28, 12);
  expect([x, y]).toEqual([2145, 1435]);
  expect(px).toBeGreaterThanOrEqual(0);
  expect(px).toBeLessThan(256);
  expect(py).toBeGreaterThanOrEqual(0);
  expect(py).toBeLessThan(256);
});

test("decodes terrain-RGB depth and ignores transparent pixels", () => {
  const encode = (d) => {
    const v = Math.round((d + 10000) * 10);
    return [Math.floor(v / 65536) % 256, Math.floor(v / 256) % 256, v % 256];
  };
  expect(decodeDepth(...encode(87.4), 255)).toBeCloseTo(87.4, 5);
  expect(decodeDepth(...encode(0), 255)).toBe(0);
  expect(decodeDepth(...encode(-1.8), 255)).toBe(0);
  expect(decodeDepth(0, 0, 0, 0)).toBeNull();
  expect(decodeDepth(...encode(12), 40)).toBeNull();
});

test("fills tile URL templates", () => {
  expect(tileUrl("https://a/t/{z}/{x}/{y}.png", 12, 2145, 1434)).toBe("https://a/t/12/2145/1434.png");
});
