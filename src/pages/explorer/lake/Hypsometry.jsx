import React, { useEffect, useMemo, useRef, useState } from "react";
import * as d3 from "d3";
import { getJSON } from "../../../api/data";
import { fmtDepth } from "../../../utils/format";

const COLORS = ["#2a6fb0", "#e0913a", "#3f9b5a", "#8e4fa3"];
const HEIGHT = 300;
const M = { top: 12, right: 16, bottom: 42, left: 54 };

// x-axis options; unit chosen from the largest value across all curves
const X_OPTIONS = {
  area: {
    label: "Area",
    unit: (max) => (max >= 1e4 ? { label: "km²", div: 1e6 } : { label: "m²", div: 1 }),
  },
  volume: {
    label: "Volume",
    unit: (max) =>
      max >= 1e9 ? { label: "km³", div: 1e9 }
      : max >= 1e6 ? { label: "million m³", div: 1e6 }
      : max >= 1e4 ? { label: "thousand m³", div: 1e3 } // keeps tick labels short
      : { label: "m³", div: 1 },
  },
};

export default function Hypsometry({ datasets }) {
  const [curves, setCurves] = useState(null);
  const [error, setError] = useState(null);
  const [xKey, setXKey] = useState("area");
  const [interpolated, setInterpolated] = useState(true);
  const [hidden, setHidden] = useState([]);
  const ref = useRef(null);
  const [width, setWidth] = useState(340);

  useEffect(() => {
    let cancelled = false;
    setCurves(null);
    setError(null);
    Promise.all(datasets.map((d) => getJSON(d.files.json).then((c) => ({ ...c, meta: d }))))
      .then((cs) => !cancelled && setCurves(cs))
      .catch((e) => !cancelled && setError(e.message));
    return () => {
      cancelled = true;
    };
  }, [datasets]);

  useEffect(() => {
    if (!ref.current) return undefined;
    const ro = new ResizeObserver(([entry]) => setWidth(Math.max(240, entry.contentRect.width)));
    ro.observe(ref.current);
    return () => ro.disconnect();
  }, []);

  const hasInterpolated = curves && curves.some((c) => c.interpolated.some(Boolean));

  const series = useMemo(() => {
    if (!curves) return [];
    return curves
      .map((c, i) => ({
        id: c.dataset,
        name: c.meta.provider.name,
        color: COLORS[i % COLORS.length],
        rows: c.depth
          .map((d, j) => ({ depth: d, value: c[xKey][j], interpolated: c.interpolated[j] }))
          .filter((r) => r.value != null && (interpolated || !r.interpolated)),
      }))
      .filter((s) => !hidden.includes(s.id));
  }, [curves, xKey, interpolated, hidden]);

  useEffect(() => {
    const svg = d3.select(ref.current).select("svg");
    svg.selectAll("*").remove();
    if (!series.length) return;
    const all = series.flatMap((s) => s.rows);
    const unit = X_OPTIONS[xKey].unit(d3.max(all, (r) => r.value));
    const x = d3.scaleLinear().domain([0, d3.max(all, (r) => r.value / unit.div)]).nice().range([M.left, width - M.right]);
    const y = d3.scaleLinear().domain([0, d3.max(all, (r) => r.depth)]).nice().range([M.top, HEIGHT - M.bottom]);

    svg.attr("viewBox", `0 0 ${width} ${HEIGHT}`).attr("width", width).attr("height", HEIGHT);
    const grid = svg.append("g").attr("class", "grid");
    grid.selectAll("line.h").data(y.ticks(6)).join("line")
      .attr("x1", M.left).attr("x2", width - M.right).attr("y1", y).attr("y2", y);
    svg.append("g").attr("class", "axis").attr("transform", `translate(0,${HEIGHT - M.bottom})`)
      .call(d3.axisBottom(x).ticks(Math.max(3, Math.floor(width / 80))));
    svg.append("g").attr("class", "axis").attr("transform", `translate(${M.left},0)`).call(d3.axisLeft(y).ticks(6));
    svg.append("text").attr("class", "axis-label").attr("x", (M.left + width - M.right) / 2).attr("y", HEIGHT - 6)
      .attr("text-anchor", "middle").text(`${X_OPTIONS[xKey].label} (${unit.label})`);
    svg.append("text").attr("class", "axis-label").attr("transform", "rotate(-90)")
      .attr("x", -(M.top + HEIGHT - M.bottom) / 2).attr("y", 14).attr("text-anchor", "middle").text("Depth (m)");

    const line = d3.line().x((r) => x(r.value / unit.div)).y((r) => y(r.depth));
    series.forEach((s) => {
      svg.append("path").datum(s.rows).attr("fill", "none").attr("stroke", s.color).attr("stroke-width", 2).attr("d", line);
      if (hasInterpolated) {
        svg.append("g").selectAll("circle").data(s.rows.filter((r) => !r.interpolated)).join("circle")
          .attr("cx", (r) => x(r.value / unit.div)).attr("cy", (r) => y(r.depth)).attr("r", 2.5).attr("fill", s.color);
      }
    });

    // Hover readout: nearest depth level of the first series
    const focus = svg.append("g").style("display", "none");
    focus.append("line").attr("class", "focus-line").attr("x1", M.left).attr("x2", width - M.right);
    const dot = focus.append("circle").attr("r", 4).attr("fill", series[0].color).attr("stroke", "#fff");
    const label = focus.append("text").attr("class", "focus-label").attr("dy", -8);
    const rows = series[0].rows;
    const bisect = d3.bisector((r) => r.depth).center;
    svg.append("rect").attr("x", M.left).attr("y", M.top).attr("width", width - M.left - M.right)
      .attr("height", HEIGHT - M.top - M.bottom).attr("fill", "transparent")
      .on("mousemove touchmove", (event) => {
        const [, py] = d3.pointer(event);
        const r = rows[bisect(rows, y.invert(py))];
        if (!r) return;
        const cx = x(r.value / unit.div);
        const cy = y(r.depth);
        focus.style("display", null);
        focus.select("line").attr("y1", cy).attr("y2", cy);
        dot.attr("cx", cx).attr("cy", cy);
        const v = d3.format(",.3~r")(r.value / unit.div);
        label.attr("x", Math.min(Math.max(cx, M.left + 70), width - M.right - 70)).attr("y", cy)
          .attr("text-anchor", "middle").text(`${fmtDepth(r.depth)} · ${v} ${unit.label}`);
      })
      .on("mouseleave touchend", () => focus.style("display", "none"));
  }, [series, width, xKey, hasInterpolated]);

  return (
    <section className="section">
      <div className="section-head">
        <h3>Hypsometry</h3>
        <select value={xKey} onChange={(e) => setXKey(e.target.value)} aria-label="x axis">
          {Object.entries(X_OPTIONS).map(([k, o]) => (
            <option key={k} value={k}>{o.label}</option>
          ))}
        </select>
      </div>
      {error && <p className="error">Could not load hypsometry: {error}</p>}
      {!curves && !error && <p className="muted">Loading…</p>}
      <div className="chart" ref={ref}>
        <svg />
      </div>
      {curves && (
        <div className="chart-controls">
          {curves.length > 1 &&
            curves.map((c, i) => (
              <label key={c.dataset} className="legend-item">
                <input
                  type="checkbox"
                  checked={!hidden.includes(c.dataset)}
                  onChange={() =>
                    setHidden((h) => (h.includes(c.dataset) ? h.filter((x) => x !== c.dataset) : [...h, c.dataset]))
                  }
                />
                <span className="swatch" style={{ background: COLORS[i % COLORS.length] }} />
                {c.meta.provider.name}
              </label>
            ))}
          {hasInterpolated && (
            <label className="legend-item">
              <input type="checkbox" checked={interpolated} onChange={() => setInterpolated((v) => !v)} />
              Include interpolated values (dots are measured)
            </label>
          )}
        </div>
      )}
      {curves &&
        curves.filter((c) => c.warnings && c.warnings.length).map((c) => (
          <p key={c.dataset} className="note">Note: {c.warnings.join("; ")}.</p>
        ))}
    </section>
  );
}
