import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { getJSON } from "../../api/data";
import { filterLakes, filtersToParams, parseFilters, sortLakes } from "../../utils/filter";
import LakeMap from "./map/LakeMap";
import LakeList, { LakeListSkeleton } from "./sidebar/LakeList";
import LakePanel from "./lake/LakePanel";
import { BackIcon, MapIcon } from "../../components/Icons";
import "./Explorer.css";

export default function Explorer() {
  const { id } = useParams();
  const selectedId = id ? Number(id) : null;
  const [searchParams, setSearchParams] = useSearchParams();
  const filters = useMemo(() => parseFilters(searchParams), [searchParams]);
  const navigate = useNavigate();

  const [catalogue, setCatalogue] = useState(null);
  const [outlines, setOutlines] = useState(null);
  const [error, setError] = useState(null);
  const [hoverId, setHoverId] = useState(null);
  const [meta, setMeta] = useState(null);
  const [metaError, setMetaError] = useState(null);
  const [mapOpen, setMapOpen] = useState(false); // mobile only: map shown full screen over the list / lake
  const scrollRef = useRef(0);

  useEffect(() => {
    getJSON("catalogue.json").then(setCatalogue).catch((e) => setError(e.message));
    getJSON("outlines.geojson").then(setOutlines).catch((e) => setError(e.message));
  }, []);

  const lakes = useMemo(() => (catalogue ? catalogue.lakes : []), [catalogue]);
  const visible = useMemo(() => sortLakes(filterLakes(lakes, filters), filters.sort, filters.dir), [lakes, filters]);
  const visibleIds = useMemo(() => visible.map((l) => l.id), [visible]);
  const countries = useMemo(() => [...new Set(lakes.flatMap((l) => l.country || []))].sort(), [lakes]);
  const selected = useMemo(() => lakes.find((l) => l.id === selectedId) || null, [lakes, selectedId]);

  useEffect(() => {
    setMeta(null);
    setMetaError(null);
    if (selectedId == null) return undefined;
    let cancelled = false;
    getJSON(`lakes/${selectedId}/metadata.json`)
      .then((m) => !cancelled && setMeta(m))
      .catch((e) => !cancelled && setMetaError(e.message));
    return () => {
      cancelled = true;
    };
  }, [selectedId]);

  useEffect(() => {
    document.title = selected ? `${selected.name} bathymetry` : "Lake bathymetry";
  }, [selected]);

  // Keep the canonical slug in the URL (e.g. /lake/5 -> /lake/5/lower-lake-zurich)
  useEffect(() => {
    if (selected && id && window.location.pathname !== `/lake/${selected.id}/${selected.slug}`) {
      navigate({ pathname: `/lake/${selected.id}/${selected.slug}`, search: searchParams.toString() }, { replace: true });
    }
  }, [selected, id, navigate, searchParams]);

  const setFilters = useCallback((f, opts) => setSearchParams(filtersToParams(f), opts), [setSearchParams]);

  const onSelect = useCallback(
    (lakeId) => {
      const lake = lakes.find((l) => l.id === lakeId);
      if (!lake) return;
      setMapOpen(false);
      navigate({ pathname: `/lake/${lake.id}/${lake.slug}`, search: searchParams.toString() });
    },
    [lakes, navigate, searchParams]
  );
  const onBack = useCallback(() => navigate({ pathname: "/", search: searchParams.toString() }), [navigate, searchParams]);

  const dem = meta && meta.id === selectedId ? meta.datasets.find((d) => d.type === "dem") || null : null;

  return (
    <div className={`explorer${selected ? " has-selection" : ""}${mapOpen ? " map-open" : ""}`}>
      <aside className="panel">
        <div className="brand">
          <Link to="/" className="title" onClick={() => { scrollRef.current = 0; setMapOpen(false); }}>
            <img src="/favicon.svg" alt="" width="22" height="22" />
            <span className="name">Lake Bathymetry</span>
          </Link>
          <Link to="/about" className="about-link">About</Link>
        </div>
        {error && <p className="error">Could not load the lake catalogue: {error}</p>}
        {!catalogue && !error && <LakeListSkeleton />}
        {catalogue && selectedId != null && !selected && (
          <div className="pad">
            <p>No lake with id {id}.</p>
            <button className="text-button" onClick={onBack}>Show all lakes</button>
          </div>
        )}
        {catalogue && selected && (
          <LakePanel
            lake={selected}
            meta={meta && meta.id === selectedId ? meta : null}
            error={metaError}
            onBack={onBack}
          />
        )}
        {catalogue && selectedId == null && (
          <LakeList
            lakes={visible}
            allLakes={lakes}
            countries={countries}
            filters={filters}
            setFilters={setFilters}
            hoverId={hoverId}
            onHover={setHoverId}
            onSelect={onSelect}
            scrollRef={scrollRef}
          />
        )}
        <div className="mobile-fade-out" />
        <button className="map-button" onClick={() => setMapOpen(true)}>Map <MapIcon size={16} /></button>
      </aside>
      <main className="map-area">
        <LakeMap
          lakes={lakes}
          outlines={outlines}
          visibleIds={visibleIds}
          selected={selected}
          dem={dem}
          hoverId={hoverId}
          onHover={setHoverId}
          onSelect={onSelect}
        />
        <button className="map-back-button" onClick={() => setMapOpen(false)} aria-label="Close map">
          <BackIcon size={24} />
        </button>
      </main>
    </div>
  );
}
