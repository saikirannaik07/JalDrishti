import { useState, type CSSProperties } from "react";
import { Columns2, SlidersHorizontal, Sparkles } from "lucide-react";

interface BeforeAfterViewerProps {
  beforeUrl: string;
  afterUrl: string;
  spectralUrl: string;
  imagerySource: string;
  lakeName: string;
  water2020: number;
  water2026: number;
  ndbiDelta: number;
  recentYear?: number;
}

export function BeforeAfterViewer({
  beforeUrl,
  afterUrl,
  spectralUrl,
  imagerySource,
  lakeName,
  water2020,
  water2026,
  ndbiDelta,
  recentYear = 2026,
}: BeforeAfterViewerProps) {
  const [mode, setMode] = useState<"slider" | "side-by-side" | "spectral">("slider");
  const [split, setSplit] = useState(50);

  const deltaHa = water2026 - water2020;
  const deltaPct = water2020 > 0 ? (deltaHa / water2020) * 100 : 0;

  return (
    <div className="drawer-card">
      <div className="card-header-row">
        <div>
          <h3>Real Satellite RGB (2020 vs {recentYear}) &amp; GEE Spectral</h3>
          <p className="card-sub">Source: {imagerySource} · Same-season Jan–Feb composite</p>
        </div>
        <div className="segmented-control" role="group" aria-label="Satellite imagery view mode">
          <button
            type="button"
            className={mode === "slider" ? "is-active" : ""}
            onClick={() => setMode("slider")}
          >
            <SlidersHorizontal size={13} />
            <span>RGB Slider</span>
          </button>
          <button
            type="button"
            className={mode === "side-by-side" ? "is-active" : ""}
            onClick={() => setMode("side-by-side")}
          >
            <Columns2 size={13} />
            <span>Side-by-Side</span>
          </button>
          <button
            type="button"
            className={mode === "spectral" ? "is-active" : ""}
            onClick={() => setMode("spectral")}
          >
            <Sparkles size={13} />
            <span>GEE Spectral</span>
          </button>
        </div>
      </div>

      {mode === "slider" ? (
        <div className="ba-slider-wrap">
          <div className="ba-stage">
            <img
              src={afterUrl}
              alt={`${lakeName} ${recentYear} Jan-Feb true-color satellite`}
              className="ba-img ba-img-after"
            />
            <img
              src={beforeUrl}
              alt={`${lakeName} 2020 Jan-Feb baseline true-color satellite`}
              className="ba-img ba-img-before"
              style={{ clipPath: `inset(0 ${100 - split}% 0 0)` }}
            />
            <div
              className="ba-divider"
              style={{ left: `${split}%` }}
              aria-hidden="true"
            >
              <span className="ba-handle">↔</span>
            </div>
            <span className="ba-label ba-label-left">2020 RGB</span>
            <span className="ba-label ba-label-right">{recentYear} RGB</span>
          </div>

          <div className="ba-range-row">
            <label htmlFor="ba-range-input" className="ba-range-label">
              Swipe 2020 ↔ {recentYear} ({split}%)
            </label>
            <input
              id="ba-range-input"
              type="range"
              min={0}
              max={100}
              value={split}
              aria-valuetext={`${split}% 2020 baseline visible`}
              style={
                {
                  "--attr-min": "0",
                  "--attr-max": "100",
                  "--control-value": String(split),
                } as CSSProperties
              }
              onChange={(e) => setSplit(Number(e.target.value))}
            />
          </div>
        </div>
      ) : mode === "side-by-side" ? (
        <div className="ba-side-grid">
          <figure className="ba-figure">
            <img src={beforeUrl} alt={`${lakeName} 2020 RGB`} />
            <figcaption>2020 RGB · {water2020.toFixed(1)} ha water</figcaption>
          </figure>
          <figure className="ba-figure">
            <img src={afterUrl} alt={`${lakeName} ${recentYear} RGB`} />
            <figcaption>
              {recentYear} RGB · {water2026.toFixed(1)} ha water
            </figcaption>
          </figure>
        </div>
      ) : (
        <figure className="ba-figure">
          <img
            src={spectralUrl}
            alt={`${lakeName} GEE Sentinel-2 Spectral MNDWI/NDVI/NDBI overlay`}
          />
          <figcaption>
            GEE Spectral Mask ({recentYear}): MNDWI Open Water (blue), NDVI Weeds (green), 100 m
            NDBI Buffer (red)
          </figcaption>
        </figure>
      )}

      <div className="delta-bar">
        <span>
          Open Water Delta:{" "}
          <strong className={deltaHa < 0 ? "text-red" : "text-emerald"}>
            {deltaHa >= 0 ? "+" : ""}
            {deltaHa.toFixed(1)} ha ({deltaPct >= 0 ? "+" : ""}
            {deltaPct.toFixed(1)}%)
          </strong>
        </span>
        <span>
          100 m Shore NDBI Δ:{" "}
          <strong className={ndbiDelta >= 0.05 ? "text-red" : "text-slate"}>
            {ndbiDelta >= 0 ? "+" : ""}
            {ndbiDelta.toFixed(3)}
          </strong>
        </span>
      </div>
    </div>
  );
}
