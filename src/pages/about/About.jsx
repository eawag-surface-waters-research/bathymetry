import React, { useEffect } from "react";
import { Link } from "react-router-dom";
import { apiUrl } from "../../api/data";
import config from "../../config";
import "./About.css";

export default function About() {
  useEffect(() => {
    document.title = "About - Lake bathymetry";
  }, []);
  return (
    <div className="about">
      <Link to="/" className="back-link">‹ Back to the map</Link>
      <h1>Lake bathymetry</h1>
      <p>
        Depth data for lakes in the Alpine region: hypsometric curves (area and volume as a function of depth),
        bathymetry maps where a digital elevation model of the lake bed is available, and links to the data providers.
      </p>

      <h2>Data</h2>
      <ul>
        <li>Hypsometric curves were collected for the Datalakes project at Eawag from cantonal and national agencies,
          research groups and publications. Each lake page lists the source of its curve. Curves of some French lakes were made from
          depth soundings published by OFB, the French Biodiversity Office (Licence Ouverte 2.0).</li>
        <li>Bathymetry maps are derived from swisstopo swissBATHY3D or, for some lakes, interpolated
          from Vector25 depth contours, which is less detailed (tiles hosted by headwater.ch). The swissBATHY3D
          bathymetry itself (ESRI ASCII grid and XYZ points, LV95 / LN02) is downloaded directly from swisstopo.</li>
        <li>Lake outlines come from Copernicus EU-Hydro, or from Datalakes where EU-Hydro has no matching lake
          (small lakes and lake basins).</li>
      </ul>

      <h2>API</h2>
      <p>
        All data are static files for scripts and local applications (Python, R, curl, …); they cannot be loaded
        by JavaScript on other websites. Lakes are identified by a numeric id, the same id used by Datalakes. The id
        is shown on each lake page.
      </p>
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
