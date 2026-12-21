import React, { useEffect } from "react";
import { Link, useLocation } from "react-router-dom";
import { apiUrl } from "../../api/data";
import config from "../../config";
import { ContourFigure, GridFigure, SoundingFigure } from "./MethodFigures";
import "./About.css";

export default function About() {
  const { hash } = useLocation();
  useEffect(() => {
    document.title = "About - Lake bathymetry";
  }, []);
  // React Router does not scroll to the section in the URL (lake pages link to #vector25 etc.)
  useEffect(() => {
    const section = hash && document.getElementById(hash.slice(1));
    if (section) section.scrollIntoView();
  }, [hash]);
  return (
    <div className="about">
      <header className="about-header">
        <Link to="/" className="about-brand">
          <img src="/favicon.svg" alt="" width="22" height="22" />
          Lake Bathymetry
        </Link>
        <Link to="/" className="back-link">Back to the map</Link>
      </header>
      <h1>About the data</h1>
      <p className="lead">
        Depth data for lakes in the Alpine region: hypsometric curves (area and volume as a function of depth),
        bathymetry maps where a digital elevation model of the lake bed is available, and links to the data providers.
      </p>

      <h2>Data</h2>
      <dl className="card data-list">
        <dt>Curves</dt>
        <dd>Hypsometric curves were collected for the Datalakes project at Eawag from cantonal and national agencies,
          research groups and publications, or made from depth contours and soundings. Each lake page lists the source
          of its curve. The soundings of French lakes are published by OFB, the French Biodiversity Office (Licence
          Ouverte 2.0).</dd>
        <dt>Maps</dt>
        <dd>Bathymetry maps are made from swisstopo swissBATHY3D or, for some lakes, from the less detailed Vector25
          depth contours (tiles hosted by headwater.ch). The swissBATHY3D bathymetry itself (ESRI ASCII
          grid and XYZ points, LV95 / LN02) is downloaded directly from swisstopo.</dd>
        <dt>Contours</dt>
        <dd>Swiss lakes without a bathymetry map show depth contours every 20 m where swisstopo has them, loaded
          from its base map vector tiles.</dd>
        <dt>Outlines</dt>
        <dd>Lake outlines come from Copernicus EU-Hydro, or from Datalakes where EU-Hydro has no matching lake
          (small lakes and lake basins).</dd>
      </dl>

      <h2>How the bathymetries are made</h2>
      <p>
        Many hypsometric curves are shown as the provider published them. The others, and all bathymetry maps, were made
        from one of the three sources below. Each lake page lists the sources used. Where a source gives no volume, or
        one that does not fit the areas, the volume is calculated from the areas.
      </p>
      <div className="card">
        <section id="vector25" className="method">
          <ContourFigure />
          <div>
            <h3>Vector25 depth contours</h3>
            <div className="method-lakes">Swiss lakes</div>
            <p>
              Vector25 is swisstopo's digital version of the 1:25,000 national map, which includes depth contours for many
              lakes. For the curves, the area enclosed by each contour gives the lake's area at that depth, and values between
              contours are interpolated. For the maps, the depths between contours are interpolated to a continuous surface.
              Detail between contours is therefore not known. Many curves end at the deepest contour, so the lake can be deeper
              than shown; a note on the lake page says so.
            </p>
          </div>
        </section>
        <section id="swissbathy3d" className="method">
          <GridFigure />
          <div>
            <h3>swissBATHY3D</h3>
            <div className="method-lakes">Larger Swiss lakes</div>
            <p>
              swissBATHY3D is swisstopo's detailed elevation model of lake beds. The curves are made in a similar way, from the
              area of the lake at each depth. For the maps, depth is the difference between the lake's surface level and the
              lake bed, and the shading exaggerates the relief to make it visible.
            </p>
          </div>
        </section>
        <section id="soundings" className="method">
          <SoundingFigure />
          <div>
            <h3>Depth soundings</h3>
            <div className="method-lakes">French lakes</div>
            <p>
              The French Biodiversity Office (OFB) publishes individual depth measurements from lake surveys. The soundings and
              the shoreline (depth 0) are joined into a continuous surface, and the area at or below each metre of depth is
              measured on it. The lake bed between soundings is estimated, the water level during the survey is not known, and
              the curve ends at the deepest sounding. There are no maps for these lakes.
            </p>
          </div>
        </section>
      </div>

      <h2>API</h2>
      <p>
        All data are static files for scripts and local applications (Python, R, curl, …); they cannot be loaded
        by JavaScript on other websites. Lakes are identified by a numeric id, the same id used by Datalakes. The id
        is shown on each lake page.
      </p>
      <div className="card">
        <table className="api-table">
          <tbody>
            <tr><td><code>{apiUrl("hypsometry/index.json")}</code></td><td>All lakes: id, name, country, EU-Hydro ids and available datasets</td></tr>
            <tr><td><code>{apiUrl("hypsometry/{id}.json")}</code></td><td>Default hypsometric curve of a lake</td></tr>
            <tr><td><code>{apiUrl("hypsometry/{id}.csv")}</code></td><td>The same as CSV</td></tr>
            <tr><td><code>{apiUrl("hypsometry/{id}/{dataset}.json")}</code></td><td>A specific dataset, when a lake has several</td></tr>
            <tr><td><code>{apiUrl("catalogue.json")}</code></td><td>Summary statistics of every lake</td></tr>
            <tr><td><code>{apiUrl("lakes/{id}/metadata.json")}</code></td><td>Datasets, sources, licences and file links of a lake</td></tr>
          </tbody>
        </table>
      </div>
      <p>The hypsometry JSON format:</p>
      <pre>{`{
  "id": 1, "name": "Lake Geneva", "dataset": "eawag-vector25",
  "provider": "...", "citation": "...", "licence": "...",
  "units": { "depth": "m", "area": "m2", "volume": "m3" },
  "stats": { "max_depth": 310, "surface_area": 582210000, "volume": 89051592498, "mean_depth": 152.95 },
  "depth": [0, 1, 2, ...],        // positive downwards
  "area": [582210000, ...],       // area at each depth
  "volume": [0, 581000000, ...],  // cumulative volume from the surface down to each depth
  "interpolated": [false, true, ...]
}`}</pre>
      <p>
        Volume is cumulative from the surface, so it is 0 at depth 0 and equals the lake volume at the deepest point.
        Depth and area are the same as in the Datalakes morphology files, where volume was usually the volume below
        each depth instead. A <code>warnings</code> list is included where the provider's volume column was converted
        or recomputed, or where a dataset has a known limitation.
      </p>

      <h2>Adding a lake</h2>
      <p>
        Lakes are defined by one small file each in the <a href={config.repoUrl}>repository</a> registry. See the
        README for the steps.
      </p>
    </div>
  );
}
