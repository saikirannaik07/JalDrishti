# HydroWatch — Digital Waterbody Registry & Triage (Bengaluru Pilot)

**Track:** Sustain IQ — SI 09: *X's Vanishing Ponds*

**HydroWatch** is a 100% free, zero-hardware **Digital Waterbody Registry & Automated Triage Web App** piloted on 18 Bengaluru lakes (`BLR_001`–`BLR_018`). It combines real **OpenStreetMap** lake polygons, multi-year **Google Earth Engine (`jaldrishti-gee`) / Sentinel-2** satellite telemetry & imagery, a 4-role civic accountability workflow (**Citizen**, **Officer**, **Supervisor**, **NGO**), 7-day automatic SLA escalation, dual work-done verification, and backend-only **Gemini AI verification** with automatic offline Pillow fallback.

---

## Core Capabilities

1. **Real OSM Shorelines & Sentinel-2 Telemetry (`Jan–Feb` across `2020`, `2023`, `2026`):**
   - `pipeline/fetch_osm_polygons.py`: Pulls real Bengaluru waterbody geometries (`Polygon` & `MultiPolygon`) via the Overpass API.
   - `pipeline/fetch_sentinel.py`: Queries `COPERNICUS/S2_SR_HARMONIZED` + `GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED` (`cs_cdf >= 0.60`) via Google Earth Engine (`GEE_PROJECT_ID=jaldrishti-gee`), with automatic zero-login **Microsoft Planetary Computer** (`sentinel-2-l2a`) fallback.
   - Tracks **MNDWI** open-water area (`ha`), in-lake **NDVI** weed choking (`%`), and **100 m shore-buffer NDBI** (explicitly labeled **"Suspected Encroachment / Bare-Ground Disturbance (Requires Verification)"**).
   - Generates real Sentinel-2 true-color RGB (`2020`, `2026`) and GEE spectral overlay PNGs (`data/thumbnails/`).
2. **Role-Specific Experiences (`Citizen` vs. `Officer` / `Supervisor` / `NGO`):**
   - **Citizen Portal:** Clean, focused portal showing personal report counters, a 3-stage resolution progress stepper (`Reported` → `Dept Assigned` → `Resolved`), strict EXIF-geotagged issue submission (no manual coordinate bypass), and side-by-side **Before / After** completion photo verification.
   - **Officer / Supervisor / NGO Dashboard:** Full 3-layer interactive **Map** (`Street Map`, `Satellite`, `Google Earth Engine (Spectral)` with toggleable 100 m shore buffer rings), ranked **"Inspect First" Priority Queue**, and **Lake Detail Drawer** with Register-vs-Satellite metrics, 2020-vs-2026 RGB & GEE Spectral comparisons, Chart.js trends, and AI verification & satellite-consistency checks.
   - Defaults strictly to **System Display Theme** (`prefers-color-scheme`) with a `System / Light / Dark` switcher.
3. **Automated Routing, 7-Day SLA Escalation & AI Verification:**
   - **Department Routing (`SLA_DAYS = 7`):**
     - `Sewage Inflow` → Primary: `BWSSB` | Backup: `KSPCB`
     - `Suspected Encroachment` → Primary: `Revenue Dept` | Backup: `BBMP Lakes`
     - `Weed Choking`, `Garbage Dumping`, `Broken Fence` → Primary: `BBMP Lakes` | Backup: `KSPCB`
   - **7-Day SLA Escalation:** Unactioned `Open` tickets `>= 7 days` automatically escalate to **Supervisor + NGO**, cross-forward to the **Backup Department**, and append to the audit log.
   - **AI Verification (`backend/ai_verifier.py`):**
     - Runs Gemini multimodal verification on `POST /api/complaints/<id>/submit-work` (after EXIF GPS/timestamp checks pass) and satellite-consistency verification on `POST /api/lakes/<lake_id>/inspect`.
     - Automatically falls back to deterministic local Pillow & rule-based checks (`provider: "local-fallback"`) whenever `GEMINI_API_KEY` is not set or offline.

---

## Demo Accounts & Credentials

Use these seeded credentials on the Sign In page:

| Role | Department | Email | Password |
| :--- | :--- | :--- | :--- |
| **Citizen** | — | `citizen@hydrowatch.in` | `demo123` |
| **Officer** | BBMP Lakes | `officer.bbmp@hydrowatch.in` | `demo123` |
| **Officer** | BWSSB | `officer.bwssb@hydrowatch.in` | `demo123` |
| **Officer** | Revenue Dept | `officer.revenue@hydrowatch.in` | `demo123` |
| **Officer** | KSPCB | `officer.kspcb@hydrowatch.in` | `demo123` |
| **Supervisor** | Citywide | `supervisor@hydrowatch.in` | `demo123` |
| **NGO** | Oversight | `ngo@hydrowatch.in` | `demo123` |

Matched Before / After EXIF-geotagged test JPEGs (`varthur_weeds_*`, `chikkabellandur_sewage_*`, `bellandur_sewage_*`, plus `no_gps_photo.jpg` for `422` rejection testing) are generated into `data/sample_evidence/` and downloadable from the upload modals.

---

## Enabling AI Verification Safely

HydroWatch runs offline out of the box using `local-fallback` verification. To enable live **Gemini** multimodal & satellite-consistency verification:

1. Copy the template file [backend/.env.example](file:///c:/Users/saiki/OneDrive/Desktop/JalDrishti/backend/.env.example) to `backend/.env`:
   - **Windows (PowerShell):** `Copy-Item backend\.env.example backend\.env`
   - **macOS / Linux:** `cp backend/.env.example backend/.env`
2. Open `backend/.env` and set your own `GEMINI_API_KEY` (and optionally `GEMINI_MODEL`, defaulting to `gemini-3.5-flash-lite`).
3. **Never commit `backend/.env`** (it is explicitly excluded by `.gitignore`), and never expose API keys inside `frontend/`.

---

## Quickstart

### 1. Satellite & OSM Pipeline (`pipeline/.venv`)

**Windows (PowerShell):**
```powershell
python -m venv pipeline\.venv
.\pipeline\.venv\Scripts\python.exe -m pip install -r pipeline\requirements.txt
.\pipeline\.venv\Scripts\python.exe pipeline\fetch_osm_polygons.py
$env:GEE_PROJECT_ID="jaldrishti-gee"
.\pipeline\.venv\Scripts\python.exe pipeline\fetch_sentinel.py
.\pipeline\.venv\Scripts\python.exe pipeline\generate_sample_evidence.py
```

**macOS / Linux:**
```bash
python3 -m venv pipeline/.venv
./pipeline/.venv/bin/python -m pip install -r pipeline/requirements.txt
./pipeline/.venv/bin/python pipeline/fetch_osm_polygons.py
export GEE_PROJECT_ID="jaldrishti-gee"
./pipeline/.venv/bin/python pipeline/fetch_sentinel.py
./pipeline/.venv/bin/python pipeline/generate_sample_evidence.py
```

### 2. Flask Backend (`backend/.venv`)

> `gunicorn` in `backend/requirements.txt` is for Linux/Render cloud deployment only. Locally on Windows, always run `python app.py`.

**Windows (PowerShell):**
```powershell
python -m venv backend\.venv
.\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
cd backend
.\.venv\Scripts\python.exe app.py
```

**macOS / Linux:**
```bash
python3 -m venv backend/.venv
./backend/.venv/bin/python -m pip install -r backend/requirements.txt
cd backend
./.venv/bin/python app.py
```

### 3. Frontend (`frontend/`)

**Windows (PowerShell — use `npm.cmd` if script execution is disabled):**
```powershell
cd frontend
npm.cmd install
npm.cmd run dev
```

**macOS / Linux:**
```bash
cd frontend
npm install
npm run dev
```
