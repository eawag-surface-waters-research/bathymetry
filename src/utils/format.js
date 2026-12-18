const num = (v, digits) =>
  v.toLocaleString("en-GB", { maximumFractionDigits: digits, minimumFractionDigits: 0 });

export const fmtDepth = (m) => (m == null ? "–" : `${num(m, m < 10 ? 1 : 0)} m`);
export const fmtElevation = (m) => (m == null ? "–" : `${num(m, 0)} m a.s.l.`);
export const fmtArea = (m2) => {
  if (m2 == null) return "–";
  const km2 = m2 / 1e6;
  if (km2 < 0.01) return `${num(Number(m2.toPrecision(3)), 0)} m²`; // ponds: plain m²
  return `${num(km2, km2 < 1 ? 2 : km2 < 10 ? 1 : 0)} km²`;
};
export const fmtVolume = (m3) => {
  if (m3 == null || m3 === 0) return "–";
  if (m3 >= 1e9) return `${num(m3 / 1e9, 2)} km³`;
  if (m3 >= 1e6) return `${num(m3 / 1e6, m3 < 1e7 ? 2 : 1)} million m³`;
  return `${num(Number(m3.toPrecision(3)), 0)} m³`; // small lakes: plain m³, 3 significant figures
};
