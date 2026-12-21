import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { LngLat } from "maplibre-gl";
import Map, { Layer, NavigationControl, ScaleControl, Source } from "react-map-gl/maplibre";
import "maplibre-gl/dist/maplibre-gl.css";
import config from "../../../config";
import { BASEMAPS } from "../../../map/basemap";
import { CONTOUR_LAYER, CONTOUR_SOURCE, contourDepth, contourFilter, showsContours } from "../../../map/contours";
import { clampCenter, lakesArea, minZoomFor } from "../../../map/limits";
import { createDepthReader } from "../../../utils/terrain";
import { fmtDepth } from "../../../utils/format";
import "./LakeMap.css";

const ACCENT = "#2a6fb0";
const CONTOUR = "#123f6b";
const NONE = -1;
const FADE_MS = 600;

export default function LakeMap({ lakes, outlines, visibleIds, selected, dem, hoverId, onHover, onSelect }) {
  const mapRef = useRef(null);
  const [loaded, setLoaded] = useState(false);
  const [basemap, setBasemap] = useState("map");
  const [showContours, setShowContours] = useState(true);
  const [tooltip, setTooltip] = useState(null);
  const [hillshadeOpacity, setHillshadeOpacity] = useState(0);
  const depthAt = useMemo(() => createDepthReader(), []);
  const depthRequest = useRef(0);
  const mapStyle = useMemo(() => BASEMAPS[basemap].style(), [basemap]);

  const points = useMemo(
    () => ({
      type: "FeatureCollection",
      features: lakes
        .filter((l) => l.centroid)
        .map((l) => ({ type: "Feature", properties: { id: l.id }, geometry: { type: "Point", coordinates: l.centroid } })),
    }),
    [lakes]
  );

  const selectedId = selected ? selected.id : NONE;
  const hasContours = showsContours(selected);
  const lakeContours = useMemo(() => {
    const outline = hasContours && outlines && outlines.features.find((f) => f.properties.id === selected.id);
    return outline ? contourFilter(selected.elevation, outline.geometry) : null;
  }, [hasContours, outlines, selected]);
  const hovered = hoverId == null ? NONE : hoverId;
  const visible = useMemo(() => ["literal", visibleIds], [visibleIds]);
  const isVisible = ["in", ["get", "id"], visible];
  const isSelected = ["==", ["get", "id"], selectedId];
  const isHovered = ["==", ["get", "id"], hovered];

  // Stop panning and zooming out too far from the lakes
  const area = useMemo(() => lakesArea(lakes), [lakes]);
  useEffect(() => {
    if (!loaded || !area) return undefined;
    const map = mapRef.current.getMap();
    const limitZoom = () => {
      const { clientWidth, clientHeight } = map.getContainer();
      map.setMinZoom(minZoomFor(area, clientWidth, clientHeight));
    };
    map.setTransformConstrain((center, zoom) => ({
      center: new LngLat(...clampCenter(area, center)),
      zoom: Math.min(Math.max(zoom, map.getMinZoom()), map.getMaxZoom()),
    }));
    limitZoom();
    map.on("resize", limitZoom);
    return () => map.off("resize", limitZoom);
  }, [loaded, area]);

  // Zoom to the selected lake
  useEffect(() => {
    if (!loaded || !selected || !selected.bbox) return;
    const [w, s, e, n] = selected.bbox;
    mapRef.current.fitBounds([[w, s], [e, n]], { padding: 60, duration: 900, maxZoom: 14 });
  }, [loaded, selected]);

  // A depth or name read for the previous lake no longer applies
  useEffect(() => {
    depthRequest.current++;
    setTooltip(null);
  }, [selectedId]);

  // Fade the hillshade in once a DEM is known for the selected lake
  useEffect(() => {
    setHillshadeOpacity(0);
    if (!dem) return undefined;
    const t = setTimeout(() => setHillshadeOpacity(1), 50);
    return () => clearTimeout(t);
  }, [dem]);

  const readDepth = useCallback(
    (e) => {
      if (!dem) return;
      const req = ++depthRequest.current;
      const { lng, lat } = e.lngLat;
      depthAt(dem.tiles.terrain, lng, lat, e.target.getZoom(), dem.terrain_zoom).then((d) => {
        if (req !== depthRequest.current) return;
        setTooltip(d == null ? null : { x: e.point.x, y: e.point.y, text: fmtDepth(d), depth: true });
      });
    },
    [dem, depthAt]
  );

  const onMouseMove = useCallback(
    (e) => {
      const f = e.features && e.features[0];
      const id = f ? f.properties.id : null;
      onHover(id);
      e.target.getCanvas().style.cursor = id != null && id !== selectedId ? "pointer" : "";
      if (dem) {
        readDepth(e);
      } else if (id != null) {
        const lake = lakes.find((l) => l.id === id);
        setTooltip(lake ? { x: e.point.x, y: e.point.y, text: lake.name } : null);
      } else {
        setTooltip(null);
      }
    },
    [dem, lakes, onHover, readDepth, selectedId]
  );

  const onClick = useCallback(
    (e) => {
      const f = e.features && e.features[0];
      const id = f ? f.properties.id : null;
      if (id != null && id !== selectedId) onSelect(id);
      else if (dem) readDepth(e); // touch devices: tap to read depth
    },
    [dem, onSelect, readDepth, selectedId]
  );

  const onMouseLeave = useCallback(() => {
    onHover(null);
    depthRequest.current++;
    setTooltip(null);
  }, [onHover]);

  return (
    <div className="lake-map">
      <Map
        ref={mapRef}
        initialViewState={config.initialView}
        mapStyle={mapStyle}
        interactiveLayerIds={["lake-fill", "lake-points"]}
        onLoad={() => setLoaded(true)}
        onMouseMove={onMouseMove}
        onMouseLeave={onMouseLeave}
        onClick={onClick}
        dragRotate={false}
        touchPitch={false}
        customAttribution={['Outlines: <a href="https://land.copernicus.eu/en/products/eu-hydro">EU-Hydro</a> / Datalakes']}
      >
        <NavigationControl position="top-right" showCompass={false} />
        <ScaleControl position="bottom-right" />

        {outlines && (
          <Source id="outlines" type="geojson" data={outlines}>
            <Layer
              id="lake-fill"
              type="fill"
              paint={{
                "fill-color": ACCENT,
                "fill-opacity": [
                  "case",
                  isSelected, dem ? 0 : 0.55,
                  isHovered, 0.6,
                  isVisible, 0.35,
                  0.07,
                ],
              }}
            />
            <Layer
              id="lake-line"
              type="line"
              paint={{
                "line-color": ACCENT,
                "line-width": ["case", isSelected, 2.5, isHovered, 2, 0.8],
                "line-opacity": ["case", isSelected, 1, isHovered, 1, isVisible, 0.8, 0.2],
              }}
            />
          </Source>
        )}

        {dem && outlines && (
          <Source
            key={`hillshade-${selectedId}`}
            id="dem-hillshade"
            type="raster"
            tiles={[dem.tiles.hillshade]}
            tileSize={256}
            bounds={dem.bounds}
            minzoom={dem.hillshade_zoom[0]}
            maxzoom={dem.hillshade_zoom[1]}
          >
            <Layer
              id="dem-hillshade-layer"
              type="raster"
              beforeId="lake-line"
              paint={{ "raster-opacity": hillshadeOpacity, "raster-opacity-transition": { duration: FADE_MS, delay: 0 } }}
            />
          </Source>
        )}

        {showContours && lakeContours && (
          <Source id="contours" {...CONTOUR_SOURCE}>
            <Layer
              id="contour-lines"
              type="line"
              source-layer={CONTOUR_LAYER}
              filter={lakeContours}
              paint={{ "line-color": CONTOUR, "line-width": 1, "line-opacity": 0.7 }}
            />
            <Layer
              id="contour-labels"
              type="symbol"
              source-layer={CONTOUR_LAYER}
              filter={lakeContours}
              layout={{
                "symbol-placement": "line",
                "symbol-spacing": 300,
                "text-field": ["concat", ["to-string", contourDepth(selected.elevation)], " m"],
                "text-font": ["Noto Sans Regular"],
                "text-size": 11,
              }}
              paint={{ "text-color": CONTOUR, "text-halo-color": "rgba(255, 255, 255, 0.85)", "text-halo-width": 1.5 }}
            />
          </Source>
        )}

        <Source id="points" type="geojson" data={points}>
          <Layer
            id="lake-points"
            type="circle"
            maxzoom={9}
            paint={{
              "circle-color": ACCENT,
              "circle-radius": ["case", isSelected, 6, isHovered, 6, 3.5],
              "circle-opacity": ["case", isSelected, 1, isHovered, 1, isVisible, 0.85, 0.15],
              "circle-stroke-color": "#ffffff",
              "circle-stroke-width": 1,
            }}
          />
        </Source>
      </Map>

      {tooltip && (
        <div className={`map-tooltip${tooltip.depth ? " depth" : ""}`} style={{ left: tooltip.x, top: tooltip.y }}>
          {tooltip.text}
        </div>
      )}

      <div className="map-switches">
        <div className="map-switch" role="group" aria-label="Basemap">
          {Object.entries(BASEMAPS).map(([key, b]) => (
            <button key={key} className={key === basemap ? "active" : ""} onClick={() => setBasemap(key)}>
              {b.title}
            </button>
          ))}
        </div>
        {hasContours && (
          <div className="map-switch">
            <button
              className={showContours ? "active" : ""}
              aria-pressed={showContours}
              title="Depth contours from swisstopo, where available"
              onClick={() => setShowContours(!showContours)}
            >
              Contours
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
