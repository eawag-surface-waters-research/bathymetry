import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import Flag from "../../../components/Flag";
import { ChevronIcon, CloseIcon, FilterIcon, SearchIcon, SortIcon } from "../../../components/Icons";
import { COUNTRY_NAMES, DATA_FILTERS, SORTS, activeFilterCount, filterLakes } from "../../../utils/filter";
import { fmtArea, fmtDepth, fmtElevation, fmtVolume } from "../../../utils/format";

// Extra value shown on the right of each card when sorting by something the card doesn't already show
const ROW_VALUE = {
  max_depth: (l) => fmtDepth(l.max_depth),
  area: (l) => fmtArea(l.area),
  volume: (l) => fmtVolume(l.volume),
  elevation: (l) => fmtElevation(l.elevation),
};

const EMPTY = { q: "", countries: [], dem: false, download: false, hypsometry: false };

function SortFilterSheet({ lakes, filters, setFilters, countries, onClose }) {
  // counts reflect the other active filters, so users see what each option would give
  const countFor = (patch) => filterLakes(lakes, { ...filters, ...patch }).length;
  const shown = filterLakes(lakes, filters).length;
  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  return (
    <>
      <div className="sheet-backdrop" onClick={onClose} />
      <div className="sheet" role="dialog" aria-label="Sort and filter">
        <div className="sheet-head">
          <h3>Sort &amp; filter</h3>
          <button className="icon-button" onClick={onClose} aria-label="Close"><CloseIcon /></button>
        </div>
        <div className="sheet-body">
          <section>
            <h4>Sort by</h4>
            <div className="options">
              {Object.entries(SORTS).map(([k, s]) => (
                <button
                  key={k}
                  className={`option${filters.sort === k ? " active" : ""}`}
                  onClick={() => setFilters({ ...filters, sort: k, dir: filters.sort === k ? filters.dir : s.defaultDir })}
                >
                  {s.label}
                </button>
              ))}
            </div>
            <div className="segmented">
              {["asc", "desc"].map((d) => (
                <button key={d} className={filters.dir === d ? "active" : ""} onClick={() => setFilters({ ...filters, dir: d })}>
                  <SortIcon asc={d === "asc"} size={14} /> {d === "asc" ? "Ascending" : "Descending"}
                </button>
              ))}
            </div>
          </section>
          <section>
            <h4>Country</h4>
            <div className="options">
              {countries.map((c) => {
                const on = filters.countries.includes(c);
                const next = on ? filters.countries.filter((x) => x !== c) : [...filters.countries, c];
                return (
                  <button key={c} className={`option${on ? " active" : ""}`} onClick={() => setFilters({ ...filters, countries: next })}>
                    <Flag code={c} /> {COUNTRY_NAMES[c] || c}
                    <span className="count">{countFor({ countries: [c] })}</span>
                  </button>
                );
              })}
            </div>
          </section>
          <section>
            <h4>Data available</h4>
            <div className="options">
              {/* only offer filters that would narrow the list (e.g. every lake has hypsometry today) */}
              {DATA_FILTERS.filter((d) => filters[d.key] || countFor({ [d.key]: true }) < lakes.length).map((d) => (
                <button
                  key={d.key}
                  className={`option${filters[d.key] ? " active" : ""}`}
                  onClick={() => setFilters({ ...filters, [d.key]: !filters[d.key] })}
                >
                  {d.label}
                  <span className="count">{countFor({ [d.key]: true })}</span>
                </button>
              ))}
            </div>
          </section>
        </div>
        <div className="sheet-foot">
          <button className="text-button" onClick={() => setFilters({ ...filters, ...EMPTY, q: filters.q })}>Clear all</button>
          <button className="primary-button" onClick={onClose}>Show {shown} lakes</button>
        </div>
      </div>
    </>
  );
}

// Placeholder with the same layout as the list, shown while the catalogue loads
const SKELETON_WIDTHS = [62, 48, 70, 55, 40, 66, 52, 74, 45, 58, 68, 50, 60, 42];
export function LakeListSkeleton() {
  return (
    <div className="lake-list" aria-busy="true" aria-label="Loading lakes">
      <div className="list-top">
        <div className="search-box skeleton-search">
          <SearchIcon /> <span className="skeleton-bar" style={{ width: "40%" }} />
        </div>
        <div className="toolbar">
          <span className="skeleton-bar" style={{ width: 56 }} />
        </div>
      </div>
      <ul className="rows skeleton-rows">
        {SKELETON_WIDTHS.map((w, i) => (
          <li key={i} className="lake-row">
            <span className="lake-row-title"><span className="skeleton-bar" style={{ width: `${w}%` }} /></span>
            <span className="skeleton-bar" style={{ width: 36 }} />
          </li>
        ))}
      </ul>
    </div>
  );
}

export default function LakeList({ lakes, allLakes, countries, filters, setFilters, hoverId, onHover, onSelect, scrollRef }) {
  const listRef = useRef(null);
  const [sheet, setSheet] = useState(false);
  const closeSheet = React.useCallback(() => setSheet(false), []);

  // Restore the scroll position when coming back from a lake
  useLayoutEffect(() => {
    if (listRef.current) listRef.current.scrollTop = scrollRef.current || 0;
  }, [scrollRef]);

  const pills = useMemo(() => {
    const p = filters.countries.map((c) => ({
      key: `c-${c}`,
      label: <><Flag code={c} /> {COUNTRY_NAMES[c] || c}</>,
      remove: () => setFilters({ ...filters, countries: filters.countries.filter((x) => x !== c) }),
    }));
    DATA_FILTERS.filter((d) => filters[d.key]).forEach((d) =>
      p.push({ key: d.key, label: d.label, remove: () => setFilters({ ...filters, [d.key]: false }) })
    );
    return p;
  }, [filters, setFilters]);

  const active = activeFilterCount(filters);
  const rowValue = ROW_VALUE[filters.sort] || ROW_VALUE.max_depth;

  return (
    <div className={`lake-list${pills.length > 0 ? " with-pills" : ""}`}>
      <div className="list-top">
        <div className="search-box">
          <SearchIcon />
          <input
            type="search"
            placeholder="Search lakes"
            value={filters.q}
            onChange={(e) => setFilters({ ...filters, q: e.target.value }, { replace: true })}
            aria-label="Search lakes"
          />
          {filters.q && (
            <button className="icon-button" onClick={() => setFilters({ ...filters, q: "" })} aria-label="Clear search">
              <CloseIcon size={14} />
            </button>
          )}
        </div>
        <div className="toolbar">
          <span className="results">{lakes.length} {lakes.length === 1 ? "lake" : "lakes"}</span>
          <button className={`sf-button${sheet ? " open" : ""}`} onClick={() => setSheet((v) => !v)} aria-expanded={sheet}>
            <FilterIcon size={15} /> Filter
            {active > 0 && <span className="badge">{active}</span>}
          </button>
          <button
            className="sort-pill"
            onClick={() => setFilters({ ...filters, dir: filters.dir === "asc" ? "desc" : "asc" })}
            title="Reverse order"
          >
            <SortIcon asc={filters.dir === "asc"} size={14} /> {SORTS[filters.sort].label}
          </button>
          {sheet && (
            <SortFilterSheet lakes={allLakes} filters={filters} setFilters={setFilters} countries={countries} onClose={closeSheet} />
          )}
        </div>
        {pills.length > 0 && (
          <div className="pills">
            {pills.map((p) => (
              <button key={p.key} className="pill" onClick={p.remove}>
                {p.label} <CloseIcon size={11} />
              </button>
            ))}
          </div>
        )}
      </div>

      <ul className="rows" ref={listRef} onScroll={(e) => (scrollRef.current = e.currentTarget.scrollTop)} onMouseLeave={() => onHover(null)}>
        {lakes.map((l) => (
          <li key={l.id}>
            <button
              className={`lake-row${hoverId === l.id ? " hover" : ""}`}
              onMouseEnter={() => onHover(l.id)}
              onFocus={() => onHover(l.id)}
              onClick={() => onSelect(l.id)}
            >
              <span className="lake-row-title">
                <span className="lake-row-name">{l.name}</span>
                {l.country?.length > 0 && <span className="lake-row-country">{l.country.join(" · ")}</span>}
              </span>
              <span className="lake-row-value">{rowValue(l)}</span>
              <ChevronIcon className="lake-row-chevron" size={14} />
            </button>
          </li>
        ))}
        {!lakes.length && (
          <li className="empty">
            No lakes match.{" "}
            <button className="text-button" onClick={() => setFilters({ ...filters, ...EMPTY })}>Clear filters</button>
          </li>
        )}
      </ul>

    </div>
  );
}
