import { clampCenter, lakesArea, minZoomFor } from "./limits";

const area = [5.7, 43.7, 14.3, 48.1];

test("covers all lakes that have a location", () => {
  expect(lakesArea([{ bbox: [6, 46, 7, 47] }, { bbox: null }, {}, { bbox: [9, 45, 10, 46] }])).toEqual([6, 45, 10, 47]);
  expect(lakesArea([{ bbox: null }])).toBeNull();
  expect(lakesArea([])).toBeNull();
});

test("zooms out further on small screens, so all lakes fit", () => {
  expect(minZoomFor(area, 1500, 900)).toBe(5);
  const phone = minZoomFor(area, 390, 780);
  expect(phone).toBeLessThan(5);
  expect((390 * 360) / (512 * 2 ** phone)).toBeGreaterThan(area[2] - area[0]); // degrees of longitude in view
  expect(minZoomFor(area, 0, 0)).toBe(0);
});

test("keeps the centre inside the area", () => {
  expect(clampCenter(area, { lng: 8, lat: 46 })).toEqual([8, 46]);
  expect(clampCenter(area, { lng: -20, lat: 60 })).toEqual([5.7, 48.1]);
});
