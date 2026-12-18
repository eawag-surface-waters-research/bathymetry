import config from "../config";

const cache = new Map();

export const dataUrl = (path) => `${config.dataUrl}/${path}`;
export const apiUrl = (path) => `${config.dataUrlAbsolute}/${path}`;

// Fetch JSON from the data host, caching the promise so each file is requested once.
export function getJSON(path) {
  const url = dataUrl(path);
  if (!cache.has(url)) {
    const p = fetch(url).then((r) => {
      if (!r.ok) throw new Error(`${r.status} ${r.statusText} for ${url}`);
      return r.json();
    });
    p.catch(() => cache.delete(url));
    cache.set(url, p);
  }
  return cache.get(url);
}
