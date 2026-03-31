🚁 HeliBriefing — MSFS 2020 Random Mission Generator
Version 3.0 — Romandy AI Studio

A random helicopter mission briefing tool for Microsoft Flight Simulator 2020.
Reads your live position via SimConnect, detects the surrounding geography automatically,
and generates contextually coherent missions based on where you actually are.

==========================================

Features

- Live position from MSFS 2020 via SimConnect (lat/lon/alt)
- Live weather from the simulator (wind, visibility, cloud ceiling)
- Geo-aware mission filtering — no firefighting mission if there's no water or forest nearby
  - Option B (auto): Overpass API queries OpenStreetMap in the background
  - Option A (manual fallback): pilot declares their environment if Overpass is unavailable
- 6 mission categories: MEDEVAC, SAR, CARGO, SLING, FIREFIGHTING, VIP
- 3 operating radii: 20 / 50 / 80 NM
- 3 difficulty levels: Easy / Normal / Hard
- Full demo mode when MSFS is not running — all logic still works

==========================================

Files

helibriefing/
├── server.py          ← Python backend (SimConnect + Overpass + REST API)
├── helibriefing.html  ← Frontend interface (open in any browser)
└── README.txt          ← This file

==========================================

Quick Start

Step 1 — Install Python (once)

Download Python 3.11 or 3.12 from python.org/downloads.

During installation, check "Add Python to PATH" — this is mandatory.

To verify: open a terminal (Win + R → cmd → Enter) and run python --version. You should see Python 3.x.x.

Step 2 — Install SimConnect (once)

In the same terminal, run:

pip install SimConnect

Step 3 — Load a flight in MSFS 2020

SimConnect only responds once a flight is loaded. A free flight anywhere is enough — you don't need to be airborne.

Step 4 — Double-click server.py

The browser opens automatically on helibriefing.html after 1.5 seconds.
The terminal window shows the server logs — leave it open for the entire session.

If the browser doesn't open or the badge stays DEMO:
Open a terminal in the folder and run python server.py manually.
This can happen if multiple Python versions are installed on your machine.

To stop the server: close the terminal window or press Ctrl+C in it.

That's it. Two files, one double-click.

==========================================

Status badges

| Badge | Meaning |
|---|---|
| 🟢 MSFS LIVE | SimConnect connected — real position & weather |
| 🟡 DEMO | SimConnect not connected — simulated position |
| 🔵 WEATHER MSFS | Live weather from the simulator |
| 🟡 WEATHER SIMULATED | Randomised weather (no SimConnect) |
| 🟢 GEO AUTO | Overpass geo-detection active |
| 🟡 GEO MANUAL | Overpass unavailable — using manual environment |

==========================================

How it works

MSFS 2020
  └─ SimConnect.dll  (installed with the game)
       └─ Python SimConnect wrapper  (pip install SimConnect)
            └─ server.py  reads PLANE_LATITUDE, PLANE_LONGITUDE,
               AMBIENT_WIND_, AMBIENT_VISIBILITY...
                    └─ REST API on localhost:5000
                         └─ helibriefing.html  fetches API,
                            renders mission briefing

Geographic filtering — Option A + B

Option B — Overpass API (automatic, background):
When you press GENERATE, the server queries [Overpass API](https://overpass-api.de/)
using your real GPS coordinates. It checks for the presence of:
- Water bodies (lakes, rivers, canals) → required for FIREFIGHTING
- Forests → required for FIREFIGHTING
- Coastline → reserved for future maritime missions

This takes ~2–5 seconds on first call, then caches the result for 10 minutes.

Option A — Manual environment (fallback):
If Overpass is unavailable (no internet, timeout, server down), the pilot
selects their environment manually in the left panel:

| Environment | Has Water | Has Forest | Has Coast |
|---|---|---|---|
| Mountain / Alpine | ❌ | ✅ | ❌ |
| Forest / Rural | ✅ | ✅ | ❌ |
| Coastal / Maritime | ✅ | ❌ | ✅ |
| Plain / Urban | ❌ | ❌ | ❌ |
| Mixed | ✅ | ✅ | ❌ |

The server uses Option B first, falls back to Option A silently, and reports the source
in both the API response and the frontend geo strip.

==========================================

API Reference

All routes return JSON. CORS headers included for browser access.

GET /status
Returns current position and SimConnect state.
json
{
  "status": "ok",
  "sim_connected": true,
  "sim_mode": "live",
  "position": { "lat": 46.69, "lon": 7.87, "alt_ft": 1860 }
}

GET /generate

| Parameter | Values | Default | Description |
|---|---|---|---|
| radius | 20, 50, 80 | 50 | Operating radius in NM |
| cat | mission key (repeatable) | all | Category filter — repeat for multiple: &cat=SAR&cat=MEDEVAC |
| diff | 1, 2, 3 | 2 | Difficulty (1=easy, 3=hard) |
| env | mountain, forest, coastal, plain, mixed | none | Manual environment override (Option A fallback) |

Example:

GET /generate?radius=50&cat=SAR&cat=MEDEVAC&diff=2&env=mountain

Note on category parameter: Use repeated cat parameters, not comma-separated.
?cat=SAR&cat=MEDEVAC ✅  
?cats=SAR,MEDEVAC ⚠️ (also supported but less reliable due to URL encoding)

GET /reconnect
Triggers a SimConnect reconnection attempt in the background.

GET /envs
Returns all available environment profiles.

GET /missions
Returns all mission categories with their geo requirements.

==========================================

Mission categories

| Key | Icon | Geo requirement | Notes |
|---|---|---|---|
| MEDEVAC | 🏥 | None | Always available |
| SAR | 🔍 | None | Always available |
| CARGO | 📦 | None | Always available |
| SLING | 🏗️ | None | Always available |
| FIREFIGHTING | 🔥 | Water or forest | Excluded automatically if neither detected |
| VIP | 👥 | None | Always available |

==========================================

Adding a new mission

In server.py, add an entry to the MISSIONS dict:

python
MISSIONS["MY_TYPE"] = {
    "icon": "🚒",
    "geo": None,          # or "water_or_forest" / "coast"
    "items": [
        {
            "title":       "MY MISSION TITLE",
            "subtitle":    "CATEGORY // DETAILS",
            "description": "Full briefing text.",
            "objectives":  ["Objective 1", "Objective 2", "Objective 3"],
            "alt_range":   (500, 3000),   # ft, min and max
        }
    ],
}

Then add a matching button in helibriefing.html:
html
<div class="catbtn on" data-cat="MY_TYPE" data-geo="">
  <span class="ci">🚒</span><span class="cn">MY TYPE</span>
</div>

Important: data-cat must match the Python dict key exactly (uppercase).

==========================================

Troubleshooting

| Issue | Cause | Fix |
|---|---|---|
| Browser doesn't open | Multiple Python versions | Run python server.py from a terminal instead |
| Badge stays DEMO | Flight not loaded in MSFS | Load a flight, wait 30 seconds |
| pip not recognized | Python not in PATH | Reinstall Python, check "Add to PATH" |
| Overpass always fails | No internet | Normal — falls back to manual environment (Option A) |
| FIREFIGHTING always excluded | No water/forest in env | Switch to Forest or Mixed environment |
| Port 5000 in use | Another process | Change run_server(port=5001) at bottom of server.py and update const API in the HTML |

==========================================

Roadmap

- [ ] Inject destination waypoint into GPS (SimVar write — works on standard G1000)
- [ ] Export briefing as printable PDF
- [ ] Mission history with scoring
- [ ] Little Navmap integration via its REST API
- [ ] MSFS 2024 SimVar compatibility layer

==========================================

Compatibility

| Aircraft | Position reading | Weather reading | GPS waypoint injection |
|---|---|---|---|
| Bell 206 (default) | ✅ | ✅ | ✅ G1000 |
| Airbus H135 (HPG) | ✅ | ✅ | ⚠️ Custom avionics |
| Airbus H145 (HPG) | ✅ | ✅ | ⚠️ Custom avionics |
| H125 / Alouette III | ✅ | ✅ | ✅ |
| Any MSFS aircraft | ✅ | ✅ | Depends on avionics |

==========================================

Romandy AI Studio — Built for the French-speaking Swiss helicopter simulation community
