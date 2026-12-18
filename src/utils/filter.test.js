import { filterLakes, filtersToParams, foldVariants, matchesQuery, parseFilters, sortLakes } from "./filter";

const lakes = [
  { id: 5, name: "Lower Lake Zurich", aliases: ["Zürichsee"], country: ["CH"], max_depth: 136, area: 6.6e7, has_dem: true, has_hypsometry: true },
  { id: 205, name: "Attersee", aliases: ["Attersee (Kammersee)"], country: ["AT"], max_depth: 169, area: 4.6e7, has_dem: false, has_hypsometry: true },
  { id: 1, name: "Lake Geneva", aliases: ["Lac Léman"], country: ["CH", "FR"], max_depth: 310, area: 5.8e8, has_dem: true, has_hypsometry: true },
  { id: 245, name: "Arendsee", country: ["DE"], max_depth: null, area: null, has_dem: false, has_hypsometry: true },
];

test("folds umlauts both ways", () => {
  expect(foldVariants("Zürich")).toEqual(["zurich", "zuerich"]);
});

test("search matches names and aliases with or without accents", () => {
  expect(matchesQuery(lakes[0], "zurich")).toBe(true);
  expect(matchesQuery(lakes[0], "zuerichsee")).toBe(true);
  expect(matchesQuery(lakes[2], "leman")).toBe(true);
  expect(matchesQuery(lakes[2], "Léman")).toBe(true);
  expect(matchesQuery(lakes[1], "zurich")).toBe(false);
});

test("filters by country, DEM and hypsometry", () => {
  expect(filterLakes(lakes, { countries: ["FR"] }).map((l) => l.id)).toEqual([1]);
  expect(filterLakes(lakes, { countries: ["CH", "AT"] }).map((l) => l.id)).toEqual([5, 205, 1]);
  expect(filterLakes(lakes, { dem: true }).map((l) => l.id)).toEqual([5, 1]);
  expect(filterLakes([{ ...lakes[0], has_3d_download: true }, lakes[1]], { download: true }).map((l) => l.id)).toEqual([5]);
  expect(filterLakes(lakes, { q: "see", hypsometry: true }).map((l) => l.id)).toEqual([5, 205, 245]);
});

test("sorts with missing values last in both directions", () => {
  expect(sortLakes(lakes, "max_depth", "desc").map((l) => l.id)).toEqual([1, 205, 5, 245]);
  expect(sortLakes(lakes, "max_depth", "asc").map((l) => l.id)).toEqual([5, 205, 1, 245]);
  expect(sortLakes(lakes, "name", "asc").map((l) => l.name)).toEqual(["Arendsee", "Attersee", "Lake Geneva", "Lower Lake Zurich"]);
});

test("filters round-trip through the URL", () => {
  const f = { q: "see", countries: ["AT", "CH"], dem: true, download: false, hypsometry: false, sort: "max_depth", dir: "asc" };
  const p = filtersToParams(f);
  expect(p.toString()).toBe("q=see&country=AT%2CCH&dem=1&sort=max_depth&dir=asc");
  expect(parseFilters(p)).toEqual(f);
  expect(parseFilters(new URLSearchParams("sort=bogus"))).toMatchObject({ sort: "name", dir: "asc" });
});

describe("fmtVolume", () => {
  const { fmtVolume } = require("./format");
  it("picks a readable unit", () => {
    expect(fmtVolume(3.34e9)).toBe("3.34 km³");
    expect(fmtVolume(5.2e6)).toBe("5.2 million m³");
    expect(fmtVolume(12437)).toBe("12,400 m³");
    expect(fmtVolume(0)).toBe("–");
  });
  it("uses m² for ponds", () => {
    const { fmtArea } = require("./format");
    expect(fmtArea(1432)).toBe("1,430 m²");
    expect(fmtArea(8e4)).toBe("0.08 km²");
  });
});
