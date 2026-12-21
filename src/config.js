// Where the pipeline output (catalogue, outlines, hypsometry, metadata) is served from.
// The pipeline writes it to public/data, so both the dev server and Amplify serve it at /data.
// REACT_APP_DATA_URL can point the site at another copy of the data (e.g. a staging build).
const dataUrl = (process.env.REACT_APP_DATA_URL || "/data").replace(/\/$/, "");

const config = {
  dataUrl,
  // Absolute form, for showing API URLs to users
  dataUrlAbsolute: new URL(dataUrl + "/", window.location.origin).href.replace(/\/$/, ""),
  repoUrl: "https://github.com/eawag-surface-waters-research/bathymetry",
  initialView: { longitude: 10.4, latitude: 46.7, zoom: 5.7 },
  // Used instead of initialView on phones, where that zoom would cut off the lakes to the west and east
  initialViewMobile: { bounds: [[5.6, 45.2], [14.8, 48.2]], fitBoundsOptions: { padding: 16 } },
};

export default config;
