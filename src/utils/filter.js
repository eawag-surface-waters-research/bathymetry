// Search, filter and sort for the lake list. Pure functions; state lives in the URL query.

const stripAccents = (s) => s.normalize("NFD").replace(/[\u0300-\u036f]/g, "");
const transliterate = (s) =>
  s.replace(/ä/g, "ae").replace(/ö/g, "oe").replace(/ü/g, "ue").replace(/ß/g, "ss");

// "Zürichsee" -> ["zurichsee", "zuerichsee"], so "zurich" and "zuerich" both match
export function foldVariants(text) {
  const lower = (text || "").toLowerCase().trim();
  return [...new Set([stripAccents(lower), stripAccents(transliterate(lower))])];
}

export function matchesQuery(lake, query) {
  if (!query || !query.trim()) return true;
  const queries = foldVariants(query);
  const names = [lake.name, ...(lake.aliases || [])].flatMap(foldVariants);
  return names.some((n) => queries.some((q) => n.includes(q)));
}

export function filterLakes(lakes, { q = "", countries = [], dem = false, download = false, hypsometry = false } = {}) {
  return lakes.filter(
    (l) =>
      matchesQuery(l, q) &&
      (!countries.length || (l.country || []).some((c) => countries.includes(c))) &&
      (!dem || l.has_dem) &&
      (!download || l.has_3d_download) &&
      (!hypsometry || l.has_hypsometry)
  );
}

export const COUNTRY_NAMES = {
  AT: "Austria", CH: "Switzerland", DE: "Germany", FR: "France", IT: "Italy", SI: "Slovenia",
};

// Data-availability filters: key in the filter state, URL parameter, label, catalogue flag
export const DATA_FILTERS = [
  { key: "dem", param: "dem", label: "Depth map", flag: "has_dem" },
  { key: "download", param: "3d", label: "3D download", flag: "has_3d_download" },
  { key: "hypsometry", param: "hyps", label: "Hypsometry", flag: "has_hypsometry" },
];

export const activeFilterCount = (f) =>
  f.countries.length + DATA_FILTERS.filter((d) => f[d.key]).length;

export const SORTS = {
  name: { label: "Name", get: (l) => l.name, defaultDir: "asc" },
  max_depth: { label: "Max depth", get: (l) => l.max_depth, defaultDir: "desc" },
  area: { label: "Area", get: (l) => l.area, defaultDir: "desc" },
  volume: { label: "Volume", get: (l) => l.volume, defaultDir: "desc" },
  elevation: { label: "Elevation", get: (l) => l.elevation, defaultDir: "desc" },
};

// Missing values always sort last, whatever the direction.
export function sortLakes(lakes, key = "name", dir = "asc") {
  const { get } = SORTS[key] || SORTS.name;
  const sign = dir === "desc" ? -1 : 1;
  return [...lakes].sort((a, b) => {
    const va = get(a);
    const vb = get(b);
    if (va == null && vb == null) return 0;
    if (va == null) return 1;
    if (vb == null) return -1;
    const c = typeof va === "string" ? va.localeCompare(vb, undefined, { sensitivity: "base" }) : va - vb;
    return c * sign;
  });
}

// URL query <-> filter state
export function parseFilters(params) {
  const sort = SORTS[params.get("sort")] ? params.get("sort") : "name";
  return {
    q: params.get("q") || "",
    countries: (params.get("country") || "").split(",").filter(Boolean),
    dem: params.get("dem") === "1",
    download: params.get("3d") === "1",
    hypsometry: params.get("hyps") === "1",
    sort,
    dir: ["asc", "desc"].includes(params.get("dir")) ? params.get("dir") : SORTS[sort].defaultDir,
  };
}

export function filtersToParams(f) {
  const p = new URLSearchParams();
  if (f.q) p.set("q", f.q);
  if (f.countries && f.countries.length) p.set("country", f.countries.join(","));
  if (f.dem) p.set("dem", "1");
  if (f.download) p.set("3d", "1");
  if (f.hypsometry) p.set("hyps", "1");
  if (f.sort && f.sort !== "name") p.set("sort", f.sort);
  if (f.dir && f.dir !== SORTS[f.sort || "name"].defaultDir) p.set("dir", f.dir);
  return p;
}
