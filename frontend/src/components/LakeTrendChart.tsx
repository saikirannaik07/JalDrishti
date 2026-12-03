import {
  CategoryScale,
  Chart as ChartJS,
  Filler,
  Legend,
  LinearScale,
  LineElement,
  PointElement,
  Tooltip,
  type ChartOptions,
} from "chart.js";
import { Line } from "react-chartjs-2";
import type { LakeObservation } from "../types";

ChartJS.register(
  CategoryScale,
  LinearScale,
  PointElement,
  LineElement,
  Tooltip,
  Legend,
  Filler
);

interface LakeTrendChartProps {
  observations: LakeObservation[];
  isDark?: boolean;
}

export function LakeTrendChart({ observations, isDark = false }: LakeTrendChartProps) {
  const sorted = [...observations].sort((a, b) => a.year - b.year);
  const labels = sorted.map((o) => `${o.year} (${o.season})`);

  const tickColor = isDark ? "#cbd5e1" : "#475569";
  const gridColor = isDark ? "rgba(148, 163, 184, 0.16)" : "#f1f5f9";

  const data = {
    labels,
    datasets: [
      {
        label: "Open Water (ha)",
        data: sorted.map((o) => o.mndwi_water_ha),
        borderColor: "#0ea5e9",
        backgroundColor: "rgba(14, 165, 233, 0.16)",
        fill: true,
        tension: 0.25,
        pointRadius: 4,
        yAxisID: "yWater",
      },
      {
        label: "Weed Cover (%)",
        data: sorted.map((o) => o.ndvi_weed_pct),
        borderColor: "#22c55e",
        backgroundColor: "rgba(34, 197, 94, 0.12)",
        fill: false,
        tension: 0.25,
        pointRadius: 4,
        yAxisID: "yPct",
      },
      {
        label: "100m Shore NDBI",
        data: sorted.map((o) => o.ndbi_buffer_mean),
        borderColor: "#ef4444",
        borderDash: [5, 4],
        backgroundColor: "rgba(239, 68, 68, 0.12)",
        fill: false,
        tension: 0.25,
        pointRadius: 4,
        yAxisID: "yNdbi",
      },
    ],
  };

  const options: ChartOptions<"line"> = {
    responsive: true,
    maintainAspectRatio: false,
    interaction: { mode: "index", intersect: false },
    plugins: {
      legend: {
        position: "bottom",
        labels: {
          color: tickColor,
          boxWidth: 12,
          usePointStyle: true,
          font: { size: 11 },
        },
      },
    },
    scales: {
      x: {
        ticks: { color: tickColor },
        grid: { color: gridColor },
      },
      yWater: {
        type: "linear",
        position: "left",
        min: 0,
        title: { display: true, text: "Water (ha)", color: tickColor, font: { size: 11 } },
        ticks: { color: tickColor },
        grid: { color: gridColor },
      },
      yPct: {
        type: "linear",
        position: "right",
        min: 0,
        max: 100,
        title: { display: true, text: "Weeds (%)", color: tickColor, font: { size: 11 } },
        ticks: { color: tickColor },
        grid: { drawOnChartArea: false },
      },
      yNdbi: {
        type: "linear",
        position: "right",
        display: false,
        min: -0.35,
        max: 0.35,
      },
    },
  };

  return (
    <div className="drawer-card">
      <div className="card-header-row">
        <div>
          <h3>Multi-Year Same-Season Trend</h3>
          <p className="card-sub">Jan–Feb cloud-masked Sentinel-2 metrics</p>
        </div>
      </div>
      <div className="chart-box">
        <Line data={data} options={options} />
      </div>
    </div>
  );
}
