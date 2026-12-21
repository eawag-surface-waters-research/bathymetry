import { createExpression, featureFilter } from "@maplibre/maplibre-gl-style-spec";
import { contourDepth, contourFilter, showsContours } from "./contours";

const depth = (elevation, properties) => {
  const { result, value } = createExpression(contourDepth(elevation));
  expect(result).toBe("success");
  return value.evaluate({ zoom: 12 }, { type: 2, properties });
};

test("depth comes from lake_depth, whichever sign the layer uses", () => {
  expect(depth(372, { lake_depth: 300 })).toBe(300);
  expect(depth(372, { lake_depth: -20 })).toBe(20);
  expect(depth(null, { lake_depth: 300 })).toBe(300);
});

test("depth is worked out from the lake surface when only the bed elevation is known", () => {
  expect(depth(1578, { ele: 1540 })).toBe(38); // Oeschinensee
});

test("only Swiss lakes without a depth map show contours", () => {
  expect(showsContours({ country: ["CH"], has_dem: false })).toBe(true);
  expect(showsContours({ country: ["CH"], has_dem: true })).toBe(false);
  expect(showsContours({ country: ["AT"], has_dem: false })).toBe(false);
  expect(showsContours(null)).toBe(false);
});

describe("contourFilter", () => {
  // A lake covering the top left quarter of tile 0/0/0
  const outline = { type: "Polygon", coordinates: [[[-170, 5], [-10, 5], [-10, 80], [-170, 80], [-170, 5]]] };
  const inside = [[{ x: 1000, y: 3000 }, { x: 2000, y: 3000 }]];
  const outside = [[{ x: 6000, y: 6000 }, { x: 7000, y: 6000 }]];
  const matches = (elevation, properties, geometry = inside) =>
    featureFilter(contourFilter(elevation, outline)).filter(
      { zoom: 12 },
      { type: 2, properties: { class: "water", ...properties }, geometry },
      { z: 0, x: 0, y: 0 }
    );

  test("keeps contours in the lake", () => {
    expect(matches(1578, { ele: 1540 })).toBe(true);
    expect(matches(null, { lake_depth: 20 })).toBe(true);
  });
  test("leaves out other lakes, land, contours above the surface and unknown depths", () => {
    expect(matches(1578, { ele: 1540 }, outside)).toBe(false);
    expect(matches(1578, { ele: 1540, class: "land" })).toBe(false);
    expect(matches(1578, { ele: 1580 })).toBe(false);
    expect(matches(null, { ele: 1540 })).toBe(false);
  });
});
