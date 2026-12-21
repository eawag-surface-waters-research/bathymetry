import React, { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { apiUrl, dataUrl } from "../../../api/data";
import Flag from "../../../components/Flag";
import { CheckIcon, CloseIcon, CopyIcon, DownloadIcon, ExternalIcon, InfoIcon } from "../../../components/Icons";
import { COUNTRY_NAMES } from "../../../utils/filter";
import { fmtArea, fmtDepth, fmtElevation, fmtVolume } from "../../../utils/format";
import Hypsometry from "./Hypsometry";

const fmtSize = (bytes) =>
  bytes == null ? "" : bytes >= 1e9 ? `${(bytes / 1e9).toFixed(1)} GB` : `${Math.max(1, Math.round(bytes / 1e6))} MB`;

// Sections of the About page that explain how data from these providers were made
const METHOD_SECTIONS = {
  "eawag-vector25": "vector25",
  "eawag-swissbathy3d": "swissbathy3d",
  swisstopo: "swissbathy3d",
  ofb: "soundings",
};

function Stat({ label, value }) {
  return (
    <div className="stat">
      <div className="stat-value">{value}</div>
      <div className="stat-label">{label}</div>
    </div>
  );
}

function CopyUrl({ url }) {
  const [copied, setCopied] = useState(false);
  const copy = () =>
    navigator.clipboard &&
    navigator.clipboard.writeText(url).then(() => {
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    });
  return (
    <div className="api-url">
      <code>{url}</code>
      <button className="icon-button" onClick={copy} title="Copy URL" aria-label="Copy URL">
        {copied ? <CheckIcon size={14} /> : <CopyIcon size={14} />}
      </button>
    </div>
  );
}

// `filename` is the name the browser saves the file under; the URLs only contain the lake id
function DownloadRow({ href, title, detail, external, filename }) {
  return (
    <a className="download-row" href={href} {...(external ? { target: "_blank", rel: "noreferrer" } : { download: filename })}>
      <span className="download-icon">{external ? <ExternalIcon size={15} /> : <DownloadIcon size={15} />}</span>
      <span className="download-text">
        <span className="download-title">{title}</span>
        {detail && <span className="download-detail">{detail}</span>}
      </span>
    </a>
  );
}

export default function LakePanel({ lake, meta, error, onBack }) {
  const datasets = useMemo(() => (meta ? meta.datasets : []), [meta]);
  const hyps = useMemo(() => datasets.filter((d) => d.type === "hypsometry"), [datasets]);
  const dem = datasets.find((d) => d.type === "dem");
  const downloads = datasets.filter((d) => d.type === "download");
  const links = datasets.filter((d) => d.type === "link");
  const sources = [...new Map(datasets.filter((d) => d.type !== "link").map((d) => [d.provider.id, d])).values()];

  return (
    <div className="lake-panel">
      <header className="lake-hero">
        <div className="lake-title">
          <h2>{lake.name}</h2>
          <button className="close-button" onClick={onBack} aria-label="Close and show all lakes" title="All lakes">
            <CloseIcon size={18} />
          </button>
        </div>
        <div>
          {lake.aliases && lake.aliases.length > 0 && <div className="aliases">{lake.aliases.join(" · ")}</div>}
          <div className="lake-place">
            {(lake.country || []).map((c) => (
              <span key={c} className="country"><Flag code={c} /> {COUNTRY_NAMES[c] || c}</span>
            ))}
            {lake.elevation != null && <span>{fmtElevation(lake.elevation)}</span>}
          </div>
        </div>
      </header>

      <div className="stats">
        <Stat label="Max depth" value={fmtDepth(lake.max_depth)} />
        <Stat label="Mean depth" value={fmtDepth(lake.mean_depth)} />
        <Stat label="Surface area" value={fmtArea(lake.area)} />
        <Stat label="Volume" value={fmtVolume(lake.volume)} />
      </div>

      {error && <p className="error">Could not load lake details: {error}</p>}
      {!meta && !error && <p className="muted">Loading…</p>}

      {dem && (
        <div className="hint">
          <InfoIcon size={16} />
          <span className="desktop-only">Hover over the lake on the map to read the depth (tap on touch screens).</span>
          <span className="mobile-only">Open the map and tap the lake to read the depth.</span>
        </div>
      )}

      {hyps.length > 0 && <Hypsometry datasets={hyps} />}

      {meta && (
        <section className="section">
          <h3>Downloads</h3>
          {hyps.map((d) => (
            <React.Fragment key={d.id}>
              <DownloadRow href={dataUrl(d.files.csv)} title="Hypsometric curve (CSV)"
                filename={`${lake.slug}-hypsometry-${d.id}.csv`}
                detail={hyps.length > 1 ? d.provider.name : "Depth, area and volume"} />
              <DownloadRow href={dataUrl(d.files.json)} title="Hypsometric curve (JSON)"
                filename={`${lake.slug}-hypsometry-${d.id}.json`}
                detail={hyps.length > 1 ? d.provider.name : "With source and licence metadata"} />
            </React.Fragment>
          ))}
          {downloads.map((d) =>
            d.files.map((f) => (
              <DownloadRow key={f.url} href={f.url} external
                title={`3D bathymetry: ${f.label}`}
                detail={[d.title, fmtSize(f.size), "from swisstopo"].filter(Boolean).join(" · ")} />
            ))
          )}
          {meta.outline && (
            <DownloadRow href={dataUrl(meta.outline)} title="Lake outline (GeoJSON)" detail="EPSG:4326"
              filename={`${lake.slug}-outline.geojson`} />
          )}
          {downloads.map((d) => d.description && <p key={d.id} className="fine">{d.title}: {d.description}.</p>)}
        </section>
      )}

      {meta && (
        <section className="section">
          <h3>Sources</h3>
          <ul className="sources">
            {sources.map((d) => (
              <li key={d.provider.id}>
                <div className="source-name">
                  {d.provider.url ? <a href={d.provider.url} target="_blank" rel="noreferrer">{d.provider.name}</a> : d.provider.name}
                </div>
                {d.citation && d.citation !== d.provider.name && <div className="citation">{d.citation}</div>}
                {d.licence && d.licence !== "unspecified" && <div className="fine">Licence: {d.licence}</div>}
                {METHOD_SECTIONS[d.provider.id] && (
                  <div className="fine"><Link to={`/about#${METHOD_SECTIONS[d.provider.id]}`}>How it was made</Link></div>
                )}
              </li>
            ))}
          </ul>
          {links.length > 0 && (
            <div className="links">
              {links.map((d) => (
                <a key={d.id} className="link-button" href={d.url} target="_blank" rel="noreferrer">
                  {d.title || d.provider.name} <ExternalIcon size={13} />
                </a>
              ))}
            </div>
          )}
        </section>
      )}

      {hyps.length > 0 && (
        <section className="section">
          <h3>API</h3>
          <p className="fine">Fetch this lake's hypsometric curve from other applications with its id ({lake.id}).</p>
          <CopyUrl url={apiUrl(`hypsometry/${lake.id}.json`)} />
          <CopyUrl url={apiUrl(`hypsometry/${lake.id}.csv`)} />
        </section>
      )}
    </div>
  );
}
