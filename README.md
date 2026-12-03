# JalDrishti — Digital Waterbody Registry & Triage (Bengaluru Pilot)

**Track:** Sustain IQ — SI 09: *X's Vanishing Ponds*

JalDrishti is a 100% free, zero-hardware **Digital Waterbody Registry & Automated Triage Web App** piloted on 18 Bengaluru lakes (`BLR_001`–`BLR_018`). It combines real **OpenStreetMap** lake polygons, multi-year **Google Earth Engine (`jaldrishti-gee`) / Sentinel-2** satellite telemetry & imagery, a 4-role civic accountability workflow (**Citizen**, **Officer**, **Supervisor**, **NGO**), 7-day automatic SLA escalation, and dual work-done verification.

---

## Core Capabilities

1. **Real OSM Shorelines & Sentinel-2 Telemetry (`Jan–Feb` across `2020`, `2023`, `2026`):**
   - `pipeline/fetch_osm_polygons.py`: Pulls real Bengaluru waterbody geometries (`Polygon` & `MultiPolygon`) via the Overpass API.
   - `pipeline/fetch_sentinel.py`: Queries `COPERNICUS/S2_SR_HARMONIZED` + `GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED` (`cs_cdf >= 0.60`) via Google Earth Engine (`GEE_PROJECT_ID=jaldrishti-gee`), with automatic zero-login **Microsoft Planetary Computer** (`sentinel-2-l2a`) fallback.
   - Tracks **MNDWI** open-water area (`ha`), in-lake **NDVI** weed choking (`%`), and **100 m shore-buffer NDBI** (explicitly labeled **"Suspected Encroachment / Bare-Ground Disturbance (Requires Verification)"**).
   - Generates real Sentinel-2 true-color RGB (`2020`, `2026`) and GEE spectral overlay PNGs (`data/thumbnails/`).
2. **Interactive 3-Layer Map & "Inspect First" Dashboard:**
   - Switch smoothly between **Street Map** (OpenStreetMap), **Satellite** (Esri World Imagery), and **Google Earth Engine (Spectral)** with toggleable 100 m shore-disturbance buffer rings.
   - Lake Detail Drawer features Register-vs-Satellite metrics, a **Real Satellite RGB (2020 vs 2026)** overlay slider + side-by-side + **GEE Spectral** toggle, Chart.js 3-year trends, and lake-level officer verification (`Confirmed` / `False Alarm`).
   - Defaults to **System Display Theme** (`prefers-color-scheme`) with a live `System / Light / Dark` toggle.
3. **4-Role Accountability, 7-Day SLA Escalation & Dual Work Verification:**
   - **Strict Citizen Reporting:** Mandatory EXIF-geotagged photo (`400` if omitted, `422 NO_GPS_EXIF` if stripped, `422 NO_NEARBY_LAKE` beyond 500 m); one category per submission with duplicate active issue protection (`409 DUPLICATE_ACTIVE_ISSUE`), while allowing multiple distinct issues on the same lake.
   - **Automated Department Routing (`SLA_DAYS = 7`):**
     - `Sewage Inflow` → Primary: `BWSSB` | Backup: `KSPCB`
     - `Suspected Encroachment` → Primary: `Revenue Dept` | Backup: `BBMP Lakes`
     - `Weed Choking`, `Garbage Dumping`, `Broken Fence` → Primary: `BBMP Lakes` | Backup: `KSPCB`
   - **7-Day SLA Escalation:** Unactioned `Open` tickets `>= 7 days` automatically escalate to **Supervisor + NGO**, cross-forward to the **Backup Department**, and write to the ticket audit log.
   - **Dual "Work Done" Verification:** Officers upload geotagged completion proof (`POST /api/complaints/<id>/submit-work`) verified against EXIF GPS (≤ 500 m) and `DateTimeOriginal >= created_at` (`Pending Verification`), followed by Citizen/Supervisor side-by-side photo review (`Approve & Resolve` or `Reject & Reopen`).

---

## Seeded Demo Accounts (Password: `demo123`)

| Role | Department | Email | Name |
| :--- | :--- | :--- | :--- |
| **Citizen** | — | `citizen@jaldrishti.in` | Ananya Rao |
| **Officer** | BBMP Lakes | `officer.bbmp@jaldrishti.in` | Officer R. Karthik |
| **Officer** | BWSSB | `officer.bwssb@jaldrishti.in` | Officer M. Deepa |
| **Officer** | Revenue Dept | `officer.revenue@jaldrishti.in` | Officer S. Prasad |
| **Officer** | KSPCB | `officer.kspcb@jaldrishti.in` | Officer V. Nair |
| **Supervisor** | Citywide | `supervisor@jaldrishti.in` | Chief Lake Commissioner |
| **NGO** | Oversight | `ngo@jaldrishti.in` | Bengaluru Lake Watch |

Sample EXIF-geotagged test JPEGs (and a stripped `no_gps_photo.jpg`) are generated into `data/sample_evidence/` and downloadable directly from the upload modals.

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

Open **`http://127.0.0.1:5173`** in your browser.
