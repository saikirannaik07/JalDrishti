import { useEffect, useRef, useState } from "react";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { Layers, Satellite, Sparkles } from "lucide-react";
import type { CitizenComplaint, LakeGeometry, LakeSummary } from "../types";

type MapViewMode = "street" | "satellite" | "gee";

interface LakeMapProps {
  lakes: LakeSummary[];
  complaints: CitizenComplaint[];
  selectedLakeId: string | null;
  zoomTrigger: number;
  onSelectLake: (lakeId: string) => void;
}

function getLakePolygonStyle(
  lake: LakeSummary,
  isSelected: boolean,
  mode: MapViewMode
): L.PathOptions {
  let color = "#10b981";
  let fillColor = "#10b981";
  let dashArray: string | undefined;

  if (mode === "gee") {
    // High-contrast GEE Spectral Threat Styling
    if (lake.verification_status === "False Alarm") {
      color = "#94a3b8";
      fillColor = "#14b8a6";
      dashArray = "5 4";
    } else if (lake.flags.shrinking || lake.flags.shore_disturbance) {
      color = "#fb7185";
      fillColor = "#ef4444";
    } else if (lake.flags.weed_choked) {
      color = "#4ade80";
      fillColor = "#22c55e";
    } else {
      color = "#38bdf8";
      fillColor = "#0ea5e9";
    }
    return {
      color: isSelected ? "#ffffff" : color,
      weight: isSelected ? 3.5 : 2.2,
      opacity: 0.98,
      fillColor,
      fillOpacity: isSelected ? 0.62 : 0.46,
      dashArray,
    };
  }

  if (lake.verification_status === "False Alarm") {
    color = "#64748b";
    fillColor = "#10b981";
    dashArray = "5 4";
  } else if (lake.flags.shrinking || lake.flags.shore_disturbance) {
    color = "#ef4444";
    fillColor = "#ef4444";
  } else if (lake.flags.weed_choked || lake.flags.register_mismatch) {
    color = "#f59e0b";
    fillColor = "#f59e0b";
  }

  return {
    color: isSelected ? (mode === "satellite" ? "#ffffff" : "#0f172a") : color,
    weight: isSelected ? 3.5 : 2,
    opacity: 0.95,
    fillColor,
    fillOpacity: mode === "satellite" ? (isSelected ? 0.38 : 0.22) : isSelected ? 0.5 : 0.34,
    dashArray,
  };
}

function expandRingOutward(ring: number[][], bufferDegLng: number, bufferDegLat: number): number[][] {
  if (ring.length === 0) return ring;
  let cx = 0;
  let cy = 0;
  for (const pt of ring) {
    cx += pt[0];
    cy += pt[1];
  }
  cx /= ring.length;
  cy /= ring.length;

  return ring.map(([x, y]) => {
    const dx = x - cx;
    const dy = y - cy;
    const len = Math.hypot(dx, dy) || 1e-6;
    return [x + (dx / len) * bufferDegLng, y + (dy / len) * bufferDegLat];
  });
}

function build100mBufferGeometry(geom: LakeGeometry): LakeGeometry {
  // 100m approximate offset in degrees at Bengaluru latitude (~12.97 deg N)
  const dLat = 100.0 / 110_600.0;
  const dLng = 100.0 / 108_480.0;

  if (geom.type === "Polygon") {
    return {
      type: "Polygon",
      coordinates: [expandRingOutward(geom.coordinates[0], dLng, dLat)],
    };
  }
  return {
    type: "MultiPolygon",
    coordinates: geom.coordinates.map((poly) => [expandRingOutward(poly[0], dLng, dLat)]),
  };
}

function getComplaintPinColor(status: CitizenComplaint["status"]): string {
  if (status === "Resolved") return "#10b981";
  if (status === "Pending Verification") return "#0ea5e9";
  if (status === "Assigned") return "#f59e0b";
  return "#ef4444";
}

function escapeHtml(text: string): string {
  return text
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

export function LakeMap({
  lakes,
  complaints,
  selectedLakeId,
  zoomTrigger,
  onSelectLake,
}: LakeMapProps) {
  const [mapMode, setMapMode] = useState<MapViewMode>("street");
  const [showBufferRing, setShowBufferRing] = useState(true);

  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const streetTileRef = useRef<L.TileLayer | null>(null);
  const satTileRef = useRef<L.TileLayer | null>(null);
  const bufferLayerRef = useRef<L.LayerGroup | null>(null);
  const lakesLayerRef = useRef<L.LayerGroup | null>(null);
  const pinsLayerRef = useRef<L.LayerGroup | null>(null);
  const boundsByIdRef = useRef<Map<string, L.LatLngBounds>>(new Map());
  const onSelectLakeRef = useRef(onSelectLake);
  onSelectLakeRef.current = onSelectLake;

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = L.map(containerRef.current, {
      center: [12.9716, 77.635],
      zoom: 11,
      zoomControl: true,
    });

    const streetLayer = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    });

    const satLayer = L.tileLayer(
      "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
      {
        attribution: "Tiles &copy; Esri — Powered by Esri",
        maxZoom: 19,
      }
    );

    streetLayer.addTo(map);

    const bufferGroup = L.layerGroup().addTo(map);
    const lakesGroup = L.layerGroup().addTo(map);
    const pinsGroup = L.layerGroup().addTo(map);

    mapRef.current = map;
    streetTileRef.current = streetLayer;
    satTileRef.current = satLayer;
    bufferLayerRef.current = bufferGroup;
    lakesLayerRef.current = lakesGroup;
    pinsLayerRef.current = pinsGroup;

    return () => {
      map.remove();
      mapRef.current = null;
      streetTileRef.current = null;
      satTileRef.current = null;
      bufferLayerRef.current = null;
      lakesLayerRef.current = null;
      pinsLayerRef.current = null;
    };
  }, []);

  // Switch tile basemap dynamically
  useEffect(() => {
    const map = mapRef.current;
    const street = streetTileRef.current;
    const sat = satTileRef.current;
    if (!map || !street || !sat) return;

    if (mapMode === "street") {
      if (map.hasLayer(sat)) map.removeLayer(sat);
      if (!map.hasLayer(street)) street.addTo(map);
    } else {
      if (map.hasLayer(street)) map.removeLayer(street);
      if (!map.hasLayer(sat)) sat.addTo(map);
    }
  }, [mapMode]);

  useEffect(() => {
    const bufferGroup = bufferLayerRef.current;
    const lakesGroup = lakesLayerRef.current;
    const pinsGroup = pinsLayerRef.current;
    if (!bufferGroup || !lakesGroup || !pinsGroup) return;

    bufferGroup.clearLayers();
    lakesGroup.clearLayers();
    pinsGroup.clearLayers();
    const nextBounds = new Map<string, L.LatLngBounds>();

    for (const lake of lakes) {
      // Render 100 m shore-disturbance buffer ring in GEE Spectral mode when toggled on
      if (mapMode === "gee" && showBufferRing) {
        const bufferGeom = build100mBufferGeometry(lake.geometry);
        const isDisturbed = lake.flags.shore_disturbance;
        L.geoJSON(
          {
            type: "Feature",
            properties: {},
            geometry: bufferGeom,
          } as GeoJSON.Feature,
          {
            interactive: false,
            style: () => ({
              color: isDisturbed ? "#f97316" : "#94a3b8",
              weight: isDisturbed ? 1.8 : 1.0,
              dashArray: "4 4",
              fillColor: isDisturbed ? "#ef4444" : "#64748b",
              fillOpacity: isDisturbed ? 0.18 : 0.06,
            }),
          }
        ).addTo(bufferGroup);
      }

      const isSelected = lake.lake_id === selectedLakeId;
      const feature: GeoJSON.Feature = {
        type: "Feature",
        properties: { lake_id: lake.lake_id },
        geometry: lake.geometry,
      };

      const layer = L.geoJSON(feature, {
        style: () => getLakePolygonStyle(lake, isSelected, mapMode),
      });

      const statusLabel =
        lake.verification_status === "False Alarm"
          ? "False Alarm (Dampened)"
          : lake.flag_labels.length > 0
            ? lake.flag_labels[0]
            : "Healthy Baseline";

      layer.bindTooltip(
        `<div class="map-tooltip">
          <strong>${escapeHtml(lake.name)}</strong> (${escapeHtml(lake.lake_id)})<br/>
          Threat Score: <strong>${lake.threat_score.toFixed(1)}</strong> / 100<br/>
          Water: ${lake.current_water_ha} ha · Weeds: ${lake.current_weed_pct}% · NDBI: ${lake.current_ndbi_mean}<br/>
          <span>${escapeHtml(statusLabel)}</span>
        </div>`,
        { sticky: true, direction: "top" }
      );

      layer.on("click", () => {
        onSelectLakeRef.current(lake.lake_id);
      });

      layer.addTo(lakesGroup);
      nextBounds.set(lake.lake_id, layer.getBounds());
    }

    boundsByIdRef.current = nextBounds;

    // Citizen reports rendered strictly via Leaflet CircleMarker (no default marker PNGs)
    for (const c of complaints) {
      const pinColor = getComplaintPinColor(c.status);
      const marker = L.circleMarker([c.lat, c.lng], {
        radius: 6,
        color: "#ffffff",
        weight: 1.8,
        fillColor: pinColor,
        fillOpacity: 0.95,
      });

      marker.bindTooltip(
        `<div class="map-tooltip">
          <strong>Ticket #${c.id}</strong> · ${escapeHtml(c.category)}<br/>
          Status: <strong>${escapeHtml(c.status)}</strong> · Dept: ${escapeHtml(c.primary_department)}<br/>
          Linked: ${escapeHtml(c.lake_name)} (${c.distance_m} m)
        </div>`,
        { direction: "top" }
      );

      marker.on("click", () => {
        onSelectLakeRef.current(c.lake_id);
      });

      marker.addTo(pinsGroup);
    }
  }, [lakes, complaints, selectedLakeId, mapMode, showBufferRing]);

  useEffect(() => {
    if (!selectedLakeId || !mapRef.current || zoomTrigger === 0) return;
    const bounds = boundsByIdRef.current.get(selectedLakeId);
    if (bounds && bounds.isValid()) {
      mapRef.current.flyToBounds(bounds, {
        padding: [56, 56],
        maxZoom: 15,
        duration: 0.65,
      });
    }
  }, [selectedLakeId, zoomTrigger]);

  return (
    <section className="panel map-panel" aria-label="Bengaluru lake triage map">
      <div className="panel-header">
        <div>
          <h2>Interactive Bengaluru Lake Map</h2>
          <p className="panel-sub">
            Real OpenStreetMap lake shorelines &amp; geotagged citizen report pins
          </p>
        </div>
        <span className="map-count-pill">{lakes.length} OSM Polygons</span>
      </div>

      <div className="map-stage">
        <div ref={containerRef} className="leaflet-canvas" />

        {/* Floating Map Layer Switcher */}
        <div className="map-layer-switcher" role="group" aria-label="Map layer selector">
          <button
            type="button"
            className={mapMode === "street" ? "is-active" : ""}
            onClick={() => setMapMode("street")}
          >
            <Layers size={13} />
            <span>Street Map</span>
          </button>
          <button
            type="button"
            className={mapMode === "satellite" ? "is-active" : ""}
            onClick={() => setMapMode("satellite")}
          >
            <Satellite size={13} />
            <span>Satellite</span>
          </button>
          <button
            type="button"
            className={mapMode === "gee" ? "is-active" : ""}
            onClick={() => setMapMode("gee")}
          >
            <Sparkles size={13} />
            <span>Google Earth Engine (Spectral)</span>
          </button>
        </div>

        {mapMode === "gee" && (
          <div className="gee-overlay-bar">
            <span className="gee-status-pill">
              <Sparkles size={12} />
              GEE Project: jaldrishti-gee · Sentinel-2 L2A
            </span>
            <label className="gee-buffer-toggle">
              <input
                type="checkbox"
                checked={showBufferRing}
                onChange={(e) => setShowBufferRing(e.target.checked)}
              />
              <span>100 m Shore Buffer Ring</span>
            </label>
          </div>
        )}

        <div className="map-legend" aria-label="Map legend">
          {mapMode === "gee" ? (
            <>
              <div className="legend-row">
                <span className="swatch swatch-sky" />
                <span>MNDWI Open Water Dominant</span>
              </div>
              <div className="legend-row">
                <span className="swatch swatch-green" />
                <span>In-Lake NDVI Weed Choked</span>
              </div>
              <div className="legend-row">
                <span className="swatch swatch-red" />
                <span>Shrinking / 100 m NDBI Disturbance</span>
              </div>
              <div className="legend-row">
                <span className="swatch-ring" />
                <span>100 m Outer Shore Buffer</span>
              </div>
            </>
          ) : (
            <>
              <div className="legend-row">
                <span className="swatch swatch-red" />
                <span>Shrinking / Shore Disturbance</span>
              </div>
              <div className="legend-row">
                <span className="swatch swatch-amber" />
                <span>Weed-Choked / Register Mismatch</span>
              </div>
              <div className="legend-row">
                <span className="swatch swatch-emerald" />
                <span>Healthy Baseline</span>
              </div>
              <div className="legend-row">
                <span className="swatch-pin" />
                <span>Citizen Report Pin</span>
              </div>
            </>
          )}
        </div>
      </div>
    </section>
  );
}
