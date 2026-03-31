"""
HeliBriefing — MSFS 2020 Mission Generator  v3.0
Backend Python — Romandy AI Studio

Architecture :
  - SimConnect  : lit position + météo réelle depuis MSFS 2020
  - Overpass    : détecte la géographie autour du pilote (eau, forêt, côte, montagne)
  - Fallback    : si Overpass KO, utilise le contexte déclaré par l'utilisateur (Option A)
  - HTTP        : expose une API REST sur localhost:5000
"""

import json, math, random, threading, time
import urllib.request, urllib.parse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

# ── SimConnect (optionnel) ────────────────────────────────────────────────────
try:
    from SimConnect import SimConnect, AircraftRequests
    SIMCONNECT_AVAILABLE = True
except ImportError:
    SIMCONNECT_AVAILABLE = False
    print("[WARN] SimConnect non installé → mode DÉMO (pip install SimConnect)")

# ═══════════════════════════════════════════════════════════════════════════════
#  MISSIONS — 54 total (9 per category)
#  "geo" = pré-requis géographique OSM.  None = toujours disponible.
# ═══════════════════════════════════════════════════════════════════════════════
MISSIONS = {
    "MEDEVAC": {
        "icon": "🏥", "geo": None,
        "items": [
            {"title": "TRAUMATIC EVACUATION",
             "subtitle": "CODE RED // LIFE-THREATENING",
             "description": "A hiker fell in a steep area unreachable by road. Ground rescue is blocked. Locate and evacuate the casualty to the nearest hospital. Sloped terrain, unprepared LZ.",
             "objectives": ["Locate the LZ marked by ground rescue", "Land on slope < 10° tilt", "Transport patient in under 15 min flight", "Set down at hospital emergency entrance"],
             "alt_range": (500, 3000)},
            {"title": "NEONATAL TRANSFER",
             "subtitle": "MEDICAL TRANSPORT // SENSITIVE",
             "description": "Premature newborn in respiratory distress must be transferred from a rural maternity ward to a university hospital NICU. Stabilised flight mandatory — vertical variations < 200 FPM.",
             "objectives": ["Depart from origin hospital helipad", "Maintain < 200 FPM vertical variation", "Soft approach on destination helipad", "Radio contact with medical crew throughout"],
             "alt_range": (800, 3500)},
            {"title": "CARDIAC ARREST — REMOTE FARM",
             "subtitle": "CODE RED // CARDIAC",
             "description": "A farmworker collapsed in a remote agricultural area. AED on board. Road access takes 45 minutes — your ETA must be under 10. Field landing required.",
             "objectives": ["Navigate to GPS coordinates transmitted by emergency services", "Identify safe landing zone in agricultural field", "Land and support paramedic crew on scene", "Evacuate patient to nearest cardiac unit"],
             "alt_range": (200, 1500)},
            {"title": "AVALANCHE VICTIM",
             "subtitle": "MEDEVAC // ALPINE EMERGENCY",
             "description": "A ski tourer has been partially buried by a small avalanche at high altitude. The rescue team has reached the victim but needs immediate medical evacuation. Weather window is closing.",
             "objectives": ["Transit to alpine rescue coordinates", "Assess wind and downdraft conditions before approach", "Extract victim on a spine board via hover", "Deliver to trauma centre before weather closes in"],
             "alt_range": (1500, 4000)},
            {"title": "INDUSTRIAL ACCIDENT",
             "subtitle": "MEDEVAC // CHEMICAL PLANT",
             "description": "A worker sustained severe burns at an industrial facility. Ground ambulances are blocked by ongoing emergency response vehicles. Helipad on site is confined by infrastructure.",
             "objectives": ["Contact plant security on radio before approach", "Land on restricted rooftop helipad (tight margins)", "Receive patient from plant medical team", "Deliver to burns specialist unit"],
             "alt_range": (300, 2000)},
            {"title": "OFFSHORE PLATFORM INJURY",
             "subtitle": "MEDEVAC // MARITIME",
             "description": "A rig worker has suffered a severe leg fracture on an offshore platform. Sea state 3. Deck motion requires precise hover technique. Night approach lighting available.",
             "objectives": ["Transit offshore to platform coordinates", "Approach rig deck in crosswind conditions", "Load immobilised patient without moving platform personnel", "Return to coastal hospital helipad"],
             "alt_range": (100, 600)},
            {"title": "MOUNTAIN BIKE TRAUMA",
             "subtitle": "MEDEVAC // TRAIL ACCIDENT",
             "description": "A mountain biker crashed on a backcountry trail and is suspected of spinal injury. The trail is inaccessible by any vehicle. A clearing 200m away has been flagged as LZ.",
             "objectives": ["Locate flagged clearing from the air", "Land within 5m of flagged position", "Wait for stretcher team to carry patient to LZ", "Minimise rotor wash near patient during loading"],
             "alt_range": (400, 2000)},
            {"title": "DROWNING — LAKE RESCUE",
             "subtitle": "MEDEVAC // AQUATIC",
             "description": "A swimmer is being pulled from a mountain lake by a kayaker. The nearest road is 3km away on foot. Patient is conscious but hypothermic. Time is critical.",
             "objectives": ["Locate lake and assess landing options on shore", "Land as close to shoreline as safe", "Receive hypothermic patient from kayak crew", "Maintain patient warmth during transport to hospital"],
             "alt_range": (200, 1500)},
            {"title": "WILDFIRE FIREFIGHTER INJURY",
             "subtitle": "MEDEVAC // ACTIVE FIRE ZONE",
             "description": "A ground firefighter has been overcome by smoke inhalation. The fire perimeter is advancing. Smoke reduces visibility below 1km near the incident. Fast in-out required.",
             "objectives": ["Coordinate with fire operations centre before entry", "Approach from upwind side of smoke column", "Pick up casualty from designated extraction point", "Clear fire zone before visibility drops further"],
             "alt_range": (100, 800)},
            {"title": "ROCK CLIMBER — CLIFF FACE",
             "subtitle": "MEDEVAC // VERTICAL RESCUE",
             "description": "A climber fell and is suspended on a cliff face with a suspected broken pelvis. Mountain rescue team is on scene but cannot lower the patient safely. Short-haul or hoist extraction required.",
             "objectives": ["Establish radio contact with mountain rescue team leader", "Position aircraft for safe hover adjacent to cliff", "Maintain precise hover while patient is attached to longline", "Deliver patient to hospital without secondary injury from movement"],
             "alt_range": (800, 3500)},
            {"title": "COLLAPSED CONSTRUCTION WORKER",
             "subtitle": "MEDEVAC // URBAN SITE",
             "description": "A worker collapsed from heat stroke on a high-rise construction site. He is on the 18th floor with no elevator access. The only LZ is the partially completed rooftop — debris and protruding rebar present.",
             "objectives": ["Coordinate with site foreman to clear rooftop of personnel", "Assess rooftop LZ dimensions and rebar hazard before committing", "Land precisely in cleared area — tail rotor clearance critical", "Evacuate patient to nearest emergency department"],
             "alt_range": (200, 1500)},
        ]
    },

    "SAR": {
        "icon": "🔍", "geo": None,
        "items": [
            {"title": "MISSING PERSON — MOUNTAIN",
             "subtitle": "SAR // ALPINE ZONE",
             "description": "Hiker did not return to the planned refuge. Last known GPS position in a forested area at 1800m. Weather deteriorating fast. 2 km² search sector assigned to your aircraft.",
             "objectives": ["Fly to last known GPS position", "Execute creeping-line SAR pattern", "Report any finding on radio channel 16", "Coordinate with PGHM ground teams"],
             "alt_range": (300, 2000)},
            {"title": "OVERTURNED VEHICLE — OFF-ROAD",
             "subtitle": "SAR // ISOLATED ZONE",
             "description": "A 4x4 rolled over in an area with no road access. 3 occupants, one injured. Satellite coordinates transmitted by emergency beacon.",
             "objectives": ["Fly to transmitted coordinates", "Assess improvised LZ around vehicle", "Extract injured occupant first", "Second sortie for remaining 2 occupants"],
             "alt_range": (200, 1500)},
            {"title": "LOST CHILD — FOREST",
             "subtitle": "SAR // PRIORITY ONE",
             "description": "A 7-year-old child separated from a school group in dense forest. Last seen near a stream. Ground teams are searching on foot. You cover the canopy.",
             "objectives": ["Coordinate with ground team commander on radio", "Fly low-level grid pattern over forest canopy", "Use thermal imager or visual spotting", "Guide ground team to any detected position"],
             "alt_range": (100, 600)},
            {"title": "OVERDUE PARAGLIDER",
             "subtitle": "SAR // AIR SPORT",
             "description": "A paraglider failed to return to the landing zone. Last radio contact was 3 hours ago near a ridge at 2200m. Possible tree landing or cliff impact.",
             "objectives": ["Search ridge line at reported last position", "Check tree lines and cliff faces visually", "Attempt radio contact on paraglider emergency frequency", "Report any visual contact to ground coordinator"],
             "alt_range": (800, 2800)},
            {"title": "CAVE RESCUE — SURFACE SUPPORT",
             "subtitle": "SAR // UNDERGROUND OPS",
             "description": "A caving team is trapped after a partial roof collapse. Ground rescue teams are on site but need equipment and a doctor flown in. Remote terrain.",
             "objectives": ["Fly medical equipment and specialist to cave entrance", "Land on steep narrow ledge near cave mouth", "Stand by for potential casualty evacuation", "Coordinate with cave rescue team by radio"],
             "alt_range": (600, 2500)},
            {"title": "DISTRESS FLARE — BACKCOUNTRY",
             "subtitle": "SAR // VISUAL SIGNAL",
             "description": "A distress flare was spotted by a park ranger from a lookout tower. No further information available. Search area covers 15 km² of mixed terrain.",
             "objectives": ["Fly to ranger-reported bearing", "Search terrain visually for survivors or signals", "Drop altitude to confirm visual contact", "Coordinate evacuation if casualties found"],
             "alt_range": (200, 1800)},
            {"title": "MISSING KAYAKERS",
             "subtitle": "SAR // RIVER SEARCH",
             "description": "Two kayakers missed their planned takeout point downstream. Their vehicle is still at the launch site 4 hours later. River has several dangerous rapids and drops.",
             "objectives": ["Follow river course from launch site downstream", "Scan riverbanks and eddies for overturned kayaks", "Check downstream of each major rapid", "Alert ground teams to any sighting"],
             "alt_range": (50, 500)},
            {"title": "AVALANCHE — MULTIPLE BURIED",
             "subtitle": "SAR // MASS CASUALTY",
             "description": "A large avalanche has buried an estimated 4 skiers on an off-piste slope. Avalanche transceivers detected. Ground rescue teams are 25 minutes away by snowmobile.",
             "objectives": ["Arrive on scene before ground teams", "Drop rescue team with probes and shovels", "Provide air coordination for incoming ground units", "Evacuate first survivor found as priority"],
             "alt_range": (1800, 3500)},
            {"title": "NIGHT SEARCH — DEMENTIA PATIENT",
             "subtitle": "SAR // URBAN FRINGE",
             "description": "An elderly patient with dementia walked away from a care facility. Last seen 4 hours ago near a suburban park bordering farmland. Temperature dropping. Night conditions.",
             "objectives": ["Coordinate with police on radio", "Fly grid pattern over park and adjacent fields", "Use searchlight to cover ground", "Direct police units to any detection"],
             "alt_range": (100, 500)},
            {"title": "STRANDED KAYAKERS — REMOTE GORGE",
             "subtitle": "SAR // RIVER CANYON",
             "description": "Two kayakers are stranded on a gravel bank inside a deep gorge after their kayaks capsized. Walls are too steep for ground access. Water level rising due to upstream rainfall.",
             "objectives": ["Locate gravel bank from canyon rim", "Assess hover feasibility inside the gorge — rotor clearance critical", "Extract both persons one at a time via hover", "Complete extraction before water level reaches gravel bank"],
             "alt_range": (100, 800)},
            {"title": "MISSING TRAIL RUNNER — NIGHT",
             "subtitle": "SAR // ENDURANCE EVENT",
             "description": "A competitor in a mountain ultramarathon has not reached checkpoint 7. Last tracked position is in a remote boulder field at 2600m. Temperature is -2°C. Race organiser has activated full SAR.",
             "objectives": ["Fly to last GPS ping coordinates", "Use searchlight to cover boulder field — watch for reflective race bib", "Coordinate with ground teams approaching from trail below", "Evacuate if found — hypothermia likely after 4 hours exposure"],
             "alt_range": (1500, 3000)},
        ]
    },

    "CARGO": {
        "icon": "📦", "geo": None,
        "items": [
            {"title": "ALPINE RESUPPLY",
             "subtitle": "CARGO // ISOLATED HIGH-ALTITUDE POINT",
             "description": "A mountain refuge must be resupplied before winter closure. Total load: 320 kg. LZ at 2400m altitude, narrow, surrounded by cable-car wires. Variable valley winds.",
             "objectives": ["Load at logistics base (verify mass & balance)", "Navigate to refuge in elevated terrain", "Precise approach to restricted LZ < 15m", "Return to base empty"],
             "alt_range": (1500, 4500)},
            {"title": "EMERGENCY MEDICAL DELIVERY",
             "subtitle": "CARGO // CRITICAL TIMELINE",
             "description": "Blood products and medication must be delivered to a field hospital. Critical delay: 45 minutes maximum. No stops.",
             "objectives": ["Load refrigerated medical cargo", "Direct flight, no stops", "Coordinate with ground team on arrival", "Return with urgent biological samples"],
             "alt_range": (500, 3000)},
            {"title": "ISLAND SUPPLY RUN",
             "subtitle": "CARGO // MARITIME",
             "description": "A small inhabited island is cut off due to bad weather grounding ferry services. Essential supplies including insulin and baby formula must be delivered.",
             "objectives": ["Load priority cargo at coastal heliport", "Transit over open water to island", "Land on grass field used as improvised helipad", "Return with mail and outgoing medical samples"],
             "alt_range": (100, 800)},
            {"title": "GLACIER RESEARCH STATION",
             "subtitle": "CARGO // EXTREME ALTITUDE",
             "description": "A high-altitude glaciology research station needs fuel and equipment for winter operations. The LZ is a compacted snow pad at 3600m. Thin air affects performance — plan accordingly.",
             "objectives": ["Verify hover ceiling at departure altitude", "Navigate glacier terrain avoiding crevasse zones", "Land on snow pad — check surface hardness before full weight", "Unload quickly — exposure time at altitude must be minimised"],
             "alt_range": (3000, 4800)},
            {"title": "FILM PRODUCTION SUPPORT",
             "subtitle": "CARGO // COMMERCIAL",
             "description": "A film production crew on a remote mountain location needs camera equipment, lighting rigs, and catering supplies delivered. No road access. 4 sorties required.",
             "objectives": ["First sortie: camera and lighting equipment (fragile)", "Second sortie: catering supplies", "Third sortie: generator and fuel", "Fourth sortie: crew pickup for return"],
             "alt_range": (800, 3000)},
            {"title": "FLOOD RELIEF DELIVERY",
             "subtitle": "CARGO // DISASTER RESPONSE",
             "description": "Flash flooding has cut off a village. Roads are impassable. 200 residents need drinking water, food, and medication. Multiple sorties required from staging area.",
             "objectives": ["Load first pallet at staging area", "Approach flooded village — identify dry landing zone", "Coordinate with village representative on radio", "Complete minimum 3 sorties before fuel stop"],
             "alt_range": (50, 600)},
            {"title": "TELESCOPE COMPONENTS",
             "subtitle": "CARGO // PRECISION CARGO",
             "description": "Optical components for a mountain-top observatory must be transported. Extreme vibration sensitivity — turbulence avoidance is mandatory. Value: CHF 2.4M.",
             "objectives": ["Accept cargo after specialist packaging inspection", "File smoothest available route — avoid thermal zones", "Maintain < 0.1g vertical acceleration throughout", "Deliver to observatory loading dock with specialists present"],
             "alt_range": (1200, 3500)},
            {"title": "SKI RESORT OPENING",
             "subtitle": "CARGO // SEASONAL OPS",
             "description": "A high-altitude ski resort is preparing for opening day. Snow cannons, lift parts, and restaurant supplies must be flown up before the access road is cleared. Tight schedule.",
             "objectives": ["Coordinate 6-sortie plan with resort logistics manager", "Priority: snow cannon parts for lower slopes first", "Avoid ski slope corridors — piste crew active", "Complete all sorties before 14:00 local"],
             "alt_range": (1000, 2800)},
            {"title": "REMOTE LIGHTHOUSE",
             "subtitle": "CARGO // MARITIME INFRASTRUCTURE",
             "description": "A lighthouse keeper on a rocky sea stack needs rotation supplies. The landing area is a 10m diameter painted circle on exposed rock. Swell creates updrafts.",
             "objectives": ["Transit to lighthouse coordinates", "Assess swell-driven updraft before committing to approach", "Land precisely on painted circle", "Exchange cargo and depart within 8 minutes before next swell set"],
             "alt_range": (50, 400)},
            {"title": "AVALANCHE BARRIER INSTALLATION",
             "subtitle": "CARGO // ALPINE INFRASTRUCTURE",
             "description": "Steel avalanche barrier panels must be flown to a steep couloir above a village. Each panel weighs 180 kg. The installation team is already on the slope. Three sorties required before weather closes in.",
             "objectives": ["First sortie: deliver panel to upper installation point", "Second sortie: deliver to mid-slope point", "Third sortie: deliver anchor bolts and toolkit bag", "All three sorties completed before cloud base drops below ridgeline"],
             "alt_range": (1500, 3500)},
            {"title": "FISH STOCKING — ALPINE LAKE",
             "subtitle": "CARGO // ENVIRONMENTAL",
             "description": "The regional fishing authority must restock an isolated alpine lake with juvenile trout. Transport containers hold 200L of oxygenated water each. The lake is at 2800m with no road or trail access.",
             "objectives": ["Load two stocking containers at hatchery base", "Transit at low vibration — fish mortality increases with turbulence", "Land near lake shore — avoid contaminating water with rotor wash", "Return containers to base and confirm release count with authority"],
             "alt_range": (2000, 3200)},
        ]
    },

    "SLING": {
        "icon": "🏗️", "geo": None,
        "items": [
            {"title": "HIGH-ALTITUDE CONSTRUCTION",
             "subtitle": "SLING LOAD // PRECISION OPS",
             "description": "Transport of construction materials by sling to an inaccessible mountain site. 800 kg oscillating load. Precise placement required on concrete footings. Power lines nearby.",
             "objectives": ["Hook sling at base (stable hover)", "Climb while limiting oscillation (< 5° swing)", "Set load on construction footing", "Return to base, confirm LZ clear"],
             "alt_range": (500, 3500)},
            {"title": "POWER LINE MAINTENANCE",
             "subtitle": "SLING LOAD // HIGH VOLTAGE",
             "description": "Replace an insulator on a high-voltage pylon in the mountains. Pre-coordinated with grid operator. 200m exclusion zone active.",
             "objectives": ["Safety briefing with grid operator crew", "Carry insulator by sling (45 kg)", "Stable hover 2m from pylon", "Confirm with ground crew before departure"],
             "alt_range": (800, 2500)},
            {"title": "CHALET ROOF BEAM",
             "subtitle": "SLING LOAD // CONSTRUCTION",
             "description": "A large timber roof beam must be flown to a chalet under construction on a steep hillside. Road access impossible. Beam is 8m long — pendulum effect significant.",
             "objectives": ["Hook 8m beam at balanced attachment point", "Ascend slowly — monitor swing before moving laterally", "Thread beam between existing structures on site", "Place on support brackets — precision < 20cm"],
             "alt_range": (400, 2000)},
            {"title": "ANTENNA INSTALLATION",
             "subtitle": "SLING LOAD // TELECOMS",
             "description": "A mobile network antenna must be placed on a hilltop tower. The tower top is 2m wide. Crosswind 18kt. Ground crew cannot be on the tower during the approach.",
             "objectives": ["Pick up antenna assembly from staging area", "Transit to tower site", "Hold stable hover over tower top in crosswind", "Set antenna on mounting bolts — ground crew guides by radio"],
             "alt_range": (600, 2200)},
            {"title": "AVALANCHE CANNON INSTALLATION",
             "subtitle": "SLING LOAD // MOUNTAIN SAFETY",
             "description": "Avalanche prevention cannons must be installed at three positions on a steep ski area before the season opens. Each cannon weighs 280 kg. Three sorties.",
             "objectives": ["First cannon: north-facing couloir — approach from below", "Second cannon: ridge position — wind exposure high", "Third cannon: steep gully — limited hover ceiling", "Confirm each installation with ski patrol by radio"],
             "alt_range": (1500, 3200)},
            {"title": "BRIDGE SECTION",
             "subtitle": "SLING LOAD // INFRASTRUCTURE",
             "description": "A prefabricated footbridge section must be placed across a mountain torrent. The span is exactly 12m. Two ground teams on opposite banks will guide the placement.",
             "objectives": ["Pick up bridge section (620 kg) from staging area", "Transit to river crossing site", "Hold bridge level while descending to precise height", "Lower into bracket supports — both teams confirm simultaneously"],
             "alt_range": (300, 1500)},
            {"title": "WATER TANK — REMOTE FARM",
             "subtitle": "SLING LOAD // AGRICULTURAL",
             "description": "A 1500L steel water tank must be placed on a concrete pad at a remote farm. No crane available. The pad is surrounded by fencing that the tank must clear by 30cm.",
             "objectives": ["Pick up empty tank at farm supply depot", "Navigate to farm site", "Thread tank through fence gap — precise height control", "Lower onto pad within 10cm of centre mark"],
             "alt_range": (100, 800)},
            {"title": "SUMMIT CROSS RESTORATION",
             "subtitle": "SLING LOAD // CULTURAL",
             "description": "A historic summit cross damaged by lightning must be replaced. The summit is at 3100m with no access route. New cross weighs 180 kg. Tourism season resumes in 3 days.",
             "objectives": ["Pick up restored cross from valley workshop", "Climb to summit with minimal oscillation", "Lower cross onto foundation bolts — ground crew on summit guides", "Confirm secure installation before releasing sling"],
             "alt_range": (2500, 3500)},
            {"title": "TRANSFORMER REPLACEMENT",
             "subtitle": "SLING LOAD // ELECTRICAL GRID",
             "description": "A failed electrical transformer must be extracted from a mountain substation and replaced with a new unit. Two separate lifts required. Grid operator coordinates outage window.",
             "objectives": ["Lift 1: extract old transformer (850 kg) to depot", "Lift 2: install new transformer on substation pad", "Coordinate each lift with grid operator on dedicated radio channel", "Complete both lifts within the 2-hour outage window"],
             "alt_range": (600, 2000)},
            {"title": "BRIDGE GIRDER PLACEMENT",
             "subtitle": "SLING LOAD // CIVIL ENGINEERING",
             "description": "A pre-fabricated steel bridge girder (1200 kg, 12m long) must be placed across a mountain torrent. No crane access. Ground team guides placement. Wind in the gorge is unpredictable.",
             "objectives": ["Attach sling at certified balance point — verify before lifting", "Transit with girder stabilised — avoid gorge thermals", "Position over bridge abutments at 5m altitude", "Lower on signal from ground team — both ends simultaneously"],
             "alt_range": (300, 1500)},
            {"title": "AVALANCHE CANNON INSTALLATION",
             "subtitle": "SLING LOAD // SAFETY INFRASTRUCTURE",
             "description": "A Gazex avalanche cannon must be installed on a ridge above a ski resort before the season opens. The unit weighs 620 kg. The ridge is at 3200m, narrow, with a 400m drop on both sides.",
             "objectives": ["Lift cannon from valley assembly point", "Approach ridge from windward side — crosswind critical", "Hold station while ground crew on ridge attach anchor bolts", "Release load only on verbal confirmation from crew chief"],
             "alt_range": (2800, 3500)},
        ]
    },

    "FIREFIGHTING": {
        "icon": "🔥", "geo": "water_or_forest",
        "items": [
            {"title": "WATER BOMBER",
             "subtitle": "FIRE SUPPRESSION // BAMBI BUCKET",
             "description": "Forest fire spreading fast. Your aircraft carries a 700L bambi bucket. Visibility reduced by smoke below 300 ft. Water refill point located nearby.",
             "objectives": ["Refill at designated water source (hover at 5m)", "Transit to main fire front (smoke caution)", "Release water on active fire edge", "Complete minimum 3 rotations"],
             "alt_range": (100, 600)},
            {"title": "STRUCTURE PROTECTION",
             "subtitle": "FIRE SUPPRESSION // FIXED-POINT DEFENCE",
             "description": "An isolated hamlet is threatened by the advancing fire front. Mission: saturate the built perimeter before the flames arrive.",
             "objectives": ["Rapid refill at water source", "Saturate rooftops and hamlet perimeter", "Coordinate with ground firefighters", "Evacuate sector when flames within 200m"],
             "alt_range": (100, 400)},
            {"title": "FIRE OBSERVATION",
             "subtitle": "FIRE SUPPRESSION // AERIAL RECON",
             "description": "Fire has broken out in dense mountain forest. Ground units have no visual on the perimeter. Your mission is reconnaissance — map the fire edge and direct ground teams.",
             "objectives": ["Orbit fire perimeter at safe altitude upwind", "Report fire edge coordinates to ground commander every 5 min", "Identify escape routes for ground crews", "Warn of any dangerous fire behaviour changes"],
             "alt_range": (500, 2000)},
            {"title": "RETARDANT SUPPORT",
             "subtitle": "FIRE SUPPRESSION // COORDINATION",
             "description": "Fixed-wing tankers are dropping retardant on the fire flank. Your role is to coordinate their runs, identify drop zones, and cover gaps they cannot reach with the bambi bucket.",
             "objectives": ["Establish radio contact with tanker flight lead", "Mark drop zone with smoke before each tanker run", "Fill gaps in retardant line with bucket drops", "Report effectiveness of each run to operations centre"],
             "alt_range": (200, 1200)},
            {"title": "NIGHT FIRE OPERATION",
             "subtitle": "FIRE SUPPRESSION // NVG OPS",
             "description": "Fire is advancing overnight toward a village. Ground crews cannot operate safely in darkness. Night vision equipped helicopter required for water drops on the fire front.",
             "objectives": ["Conduct crew NVG checks before departure", "Refill at lit water source (landing lights only)", "Navigate to fire front by thermal signature", "Drop water precisely on forward edge — no overshooting toward village"],
             "alt_range": (100, 500)},
            {"title": "WILDFIRE — WIND SHIFT",
             "subtitle": "FIRE SUPPRESSION // DYNAMIC CONDITIONS",
             "description": "A wildfire suddenly changed direction due to a wind shift. Ground crews are now in the path of the fire. Priority: suppress fire between crews and exit routes, not offensive attack.",
             "objectives": ["Abort offensive attack immediately", "Identify crew positions from air", "Drop water between fire and crew positions", "Guide crews to safe exit route by radio"],
             "alt_range": (50, 400)},
            {"title": "ROOF FIRE — ISOLATED CHALET",
             "subtitle": "FIRE SUPPRESSION // STRUCTURAL",
             "description": "A remote mountain chalet has a roof fire following a lightning strike. Road access is 40 minutes. Nearest ground unit is 25 minutes. You have 700L and 8 minutes of flight time to the site.",
             "objectives": ["Transit at maximum safe speed", "Assess roof fire extent on arrival", "Drop water directly on roof — precision critical (adjacent chalets)", "Advise ground units on fire status by radio"],
             "alt_range": (200, 1500)},
            {"title": "FIRE LINE CONSTRUCTION",
             "subtitle": "FIRE SUPPRESSION // TACTICAL",
             "description": "Ground crews are cutting a fire break through dry brush. Your role is to wet the unburned side of the fire break repeatedly to prevent jumping before the break is complete.",
             "objectives": ["Coordinate with ground crew superintendent on radio", "Keep unburned side of fire break wet throughout crew operation", "Monitor for spotting across the break", "Advise crew to evacuate if suppression is lost"],
             "alt_range": (50, 300)},
            {"title": "PEAT BOG FIRE",
             "subtitle": "FIRE SUPPRESSION // DEEP BURN",
             "description": "A peat bog fire is burning underground, producing toxic smoke. Surface water drops have limited effect. Identify active hotspots from air to guide excavator teams below.",
             "objectives": ["Orbit bog area, identify smoke emergence points", "Report hotspot GPS coordinates to excavator team", "Drop water on each identified hotspot", "Repeat survey after each excavation to confirm extinction"],
             "alt_range": (50, 400)},
            {"title": "VINEYARD FROST PROTECTION",
             "subtitle": "FIRE SUPPRESSION // AGRICULTURAL",
             "description": "A spring frost is threatening a hillside vineyard. Your helicopter must fly low passes over the vines to mix the warm upper air with the cold surface layer — a technique used in Swiss and French wine regions.",
             "objectives": ["Coordinate altitude and speed with vineyard manager", "Fly repeated low passes at 10-15m AGL over vine rows", "Monitor outside air temperature — stop if OAT rises above +2°C", "Complete passes before dawn when radiation cooling peaks"],
             "alt_range": (10, 200)},
            {"title": "TUNNEL FIRE VENTILATION SUPPORT",
             "subtitle": "FIRE SUPPRESSION // INFRASTRUCTURE",
             "description": "A road tunnel fire is producing dense smoke out of both portals. Fire services need the helicopter to monitor smoke dispersion and coordinate with ventilation operators to guide safe entry for ground crews.",
             "objectives": ["Establish orbit around tunnel portals at safe altitude", "Report smoke colour and volume to incident commander", "Identify any secondary hotspots outside tunnel portals", "Confirm clear portal before authorising ground crew entry"],
             "alt_range": (100, 600)},
        ]
    },

    "VIP": {
        "icon": "👥", "geo": None,
        "items": [
            {"title": "EXECUTIVE TRANSFER",
             "subtitle": "VIP // CONFIDENTIAL",
             "description": "Transport of a government official between two secured sites. Restricted air corridor — no deviation tolerated. Arrival after 17:00Z is unacceptable.",
             "objectives": ["Depart from secured pad A", "Strictly follow assigned flight corridor", "Arrive at secured pad B within time window", "No overflight of restricted or sensitive areas"],
             "alt_range": (1000, 4000)},
            {"title": "CONSULATE EXTRACTION",
             "subtitle": "VIP // EMERGENCY EXTRACTION",
             "description": "Emergency evacuation of nationals from a risk zone. 6 persons. Improvised LZ on a car park. Timeline: 20 minutes.",
             "objectives": ["Fast transit to consulate area", "Land on improvised LZ (car park confirmed clear)", "Board all 6 persons in under 3 minutes", "Return to base with passengers"],
             "alt_range": (500, 2500)},
            {"title": "HEAD OF STATE TRANSFER",
             "subtitle": "VIP // LEVEL 1 SECURITY",
             "description": "Highest security protocol. Two escort helicopters. Strict radio silence on civilian frequencies. Corridor pre-notamed, all other traffic excluded. Zero tolerance for deviation.",
             "objectives": ["Coordinate departure with security advance team", "Maintain formation with escort helicopters throughout", "Do not acknowledge any radio contact on civilian frequencies", "Land in exact sequence — do not park until security perimeter is set"],
             "alt_range": (1500, 5000)},
            {"title": "MEDICAL DELEGATION",
             "subtitle": "VIP // INTERNATIONAL",
             "description": "Transport of a WHO medical delegation to a field hospital in a remote area. Passengers include two doctors, a WHO director, and a field coordinator. Press embargo until landing.",
             "objectives": ["Confirm all 4 passengers on manifest before boarding", "Maintain press-safe routing — avoid overflying media staging areas", "Brief passengers on safety procedures before departure", "Coordinate arrival with field hospital director"],
             "alt_range": (500, 3000)},
            {"title": "CORPORATE BOARD TRANSFER",
             "subtitle": "VIP // EXECUTIVE",
             "description": "Transport of a company board (8 persons) from city headquarters to a lakeside retreat for an emergency session. Two sorties required. Tight schedule — board meeting starts at 15:00.",
             "objectives": ["First sortie: 4 senior board members (priority)", "Depart exactly on schedule — no waiting for latecomers", "Second sortie: 4 remaining board members", "Both sorties complete before 14:45"],
             "alt_range": (500, 2500)},
            {"title": "CELEBRITY EXTRACTION",
             "subtitle": "VIP // MEDIA AVOIDANCE",
             "description": "A public figure is trapped at a venue surrounded by press and crowds. Ground transport is impossible. Rooftop extraction required. Media helicopters are likely airborne.",
             "objectives": ["Coordinate with venue security team by encrypted radio", "Approach from non-media side of building", "Land on rooftop helipad — maximum 4 minutes on ground", "Depart on decoy heading before turning to true destination"],
             "alt_range": (200, 1500)},
            {"title": "SUMMIT TRANSFER — ALPINE RETREAT",
             "subtitle": "VIP // DIPLOMATIC",
             "description": "Transfer of four foreign ministers to a diplomatic summit venue accessible only by helicopter. Simultaneous arrivals from different directions. Sequenced approach required.",
             "objectives": ["Accept slot in arrival sequence from ATC", "Hold at designated holding point until your slot opens", "Land precisely in allocated position on venue pad", "Depart immediately after passenger handover to security"],
             "alt_range": (800, 3500)},
            {"title": "ROYAL TOUR SUPPORT",
             "subtitle": "VIP // CEREMONIAL",
             "description": "Helicopter support for a royal regional tour. Three stops, strict timing, ceremonial landing procedures. Ground handlers and military escort at each stop.",
             "objectives": ["Stop 1: mountain village — ceremonial approach, no hover hold", "Stop 2: hydroelectric dam — noise-sensitive approach route", "Stop 3: return to capital — formation arrival with military escort", "All timings within ±2 minutes of published schedule"],
             "alt_range": (500, 3000)},
            {"title": "CRISIS EVACUATION",
             "subtitle": "VIP // EMERGENCY PROTOCOL",
             "description": "Unexpected civil unrest near a conference venue. 3 senior officials must be extracted immediately. Situation on ground is deteriorating. Improvised LZ on hotel terrace.",
             "objectives": ["Receive improvised LZ coordinates from security team", "Assess terrace dimensions and obstacle clearance before committing", "Land, board all 3 officials within 90 seconds", "Depart immediately — do not wait for confirmation from ground"],
             "alt_range": (200, 800)},
            {"title": "PRESS BLACKOUT TRANSFER",
             "subtitle": "VIP // MEDIA SENSITIVE",
             "description": "A high-profile witness must be transferred between two secure locations without any media knowledge. Route must avoid known press surveillance positions. No radio comms on civilian frequencies.",
             "objectives": ["Receive routing brief from security coordinator — memorise, no written notes", "Depart from secondary pad — avoid main facility entrance", "Use terrain masking to avoid line-of-sight from known media positions", "Land at destination without hover hold — minimum time in the open"],
             "alt_range": (200, 2000)},
            {"title": "SPORTS TEAM CHARTER",
             "subtitle": "VIP // SPORTS LOGISTICS",
             "description": "A national football team must reach a remote alpine training camp before media access opens at 09:00. Three sorties, 5 players each. Strict passenger weight and baggage limits — performance charter rules apply.",
             "objectives": ["Sortie 1: coaching staff and medical team — depart 06:30", "Sortie 2: first squad group — depart immediately after return", "Sortie 3: remaining players — complete before 08:45", "No sortie departs overweight — enforce baggage limit on each boarding"],
             "alt_range": (800, 2500)},
        ]
    },
}


# ── Environnements déclarables par l'utilisateur (Option A) ──────────────────
# Chaque env active/désactive des features géo pour le filtre
ENV_PROFILES = {
    "mountain":  {"has_water": False, "has_forest": True,  "has_coast": False, "label": "Mountain / Alpine"},
    "forest":    {"has_water": True,  "has_forest": True,  "has_coast": False, "label": "Forest / Rural"},
    "coastal":   {"has_water": True,  "has_forest": False, "has_coast": True,  "label": "Coastal / Maritime"},
    "plain":     {"has_water": False, "has_forest": False, "has_coast": False, "label": "Plain / Urban"},
    "mixed":     {"has_water": True,  "has_forest": True,  "has_coast": False, "label": "Mixed"},
}

# ── Météo fictive (fallback sans SimConnect) ──────────────────────────────────
FICTIVE_WX    = [{"label":"CAVU","icon":"☀️"},{"label":"FEW 030","icon":"⛅"},
                 {"label":"SCT 015","icon":"🌥️"},{"label":"OVC 008","icon":"☁️"},
                 {"label":"RAIN -RA","icon":"🌧️"},{"label":"MIST BR","icon":"🌫️"}]
FICTIVE_WIND  = [{"kt":0,"dir":"---"},{"kt":8,"dir":"270"},{"kt":15,"dir":"220"},
                 {"kt":22,"dir":"310"},{"kt":28,"dir":"185"},{"kt":35,"dir":"240"}]
FICTIVE_TIME  = [{"label":"DAWN","utc":"05:30Z","icon":"🌅"},{"label":"MORNING","utc":"08:00Z","icon":"🌤️"},
                 {"label":"NOON","utc":"12:00Z","icon":"☀️"},{"label":"DUSK","utc":"18:45Z","icon":"🌆"},
                 {"label":"NIGHT","utc":"22:00Z","icon":"🌙"}]
FICTIVE_VIS   = ["VIS > 10 KM","VIS 5 KM","VIS 2 KM","VIS 800 M"]
DIFF_LABELS   = {1:"EASY ★☆☆", 2:"NORMAL ★★☆", 3:"HARD ★★★"}

# ═══════════════════════════════════════════════════════════════════════════════
#  OVERPASS — DÉTECTION GÉOGRAPHIQUE (Option B)
# ═══════════════════════════════════════════════════════════════════════════════
_geo_cache      = {}
_geo_cache_lock = threading.Lock()
_GEO_TTL        = 600          # 10 min avant re-interrogation
_GEO_RADIUS_M   = 80 * 1852   # 80 NM en mètres — rayon de scan max

def _query_overpass(lat, lon, radius_m):
    """Interroge Overpass API. Retourne un dict features ou None si KO."""
    q = f"""[out:json][timeout:6];
(
  way["natural"="water"](around:{radius_m},{lat},{lon});
  relation["natural"="water"](around:{radius_m},{lat},{lon});
  way["waterway"~"river|stream|canal|lake"](around:{radius_m},{lat},{lon});
  way["natural"="coastline"](around:{radius_m},{lat},{lon});
  way["landuse"="forest"](around:{radius_m},{lat},{lon});
  way["natural"="wood"](around:{radius_m},{lat},{lon});
);
out count;"""
    url = "https://overpass-api.de/api/interpreter"
    data = urllib.parse.urlencode({"data": q}).encode()
    try:
        req = urllib.request.Request(url, data=data,
              headers={"User-Agent":"HeliBriefing/3.0","Content-Type":"application/x-www-form-urlencoded"})
        with urllib.request.urlopen(req, timeout=6) as r:
            result = json.loads(r.read().decode())
        counts = {el.get("tags",{}).get("type","?"): el.get("tags",{}).get("count",0)
                  for el in result.get("elements",[]) if el.get("type")=="count"}
        total = int(result.get("elements",[{}])[-1].get("tags",{}).get("total",0)) if result.get("elements") else 0

        # Re-query splits: on fait 2 requêtes ciblées pour water et forest
        features = {"has_water": False, "has_forest": False, "has_coast": False}

        # Water check
        qw = f'[out:json][timeout:5];(way["natural"="water"](around:{radius_m},{lat},{lon});relation["natural"="water"](around:{radius_m},{lat},{lon});way["waterway"~"river|stream|canal"](around:{radius_m},{lat},{lon}););out count;'
        dw = urllib.parse.urlencode({"data": qw}).encode()
        rw = urllib.request.Request(url, data=dw, headers={"User-Agent":"HeliBriefing/3.0","Content-Type":"application/x-www-form-urlencoded"})
        with urllib.request.urlopen(rw, timeout=5) as rsp:
            rj = json.loads(rsp.read())
        w_count = int(rj.get("elements",[{}])[-1].get("tags",{}).get("total",0)) if rj.get("elements") else 0
        features["has_water"] = w_count > 0

        # Forest check
        qf = f'[out:json][timeout:5];(way["landuse"="forest"](around:{radius_m},{lat},{lon});way["natural"="wood"](around:{radius_m},{lat},{lon}););out count;'
        df = urllib.parse.urlencode({"data": qf}).encode()
        rf = urllib.request.Request(url, data=df, headers={"User-Agent":"HeliBriefing/3.0","Content-Type":"application/x-www-form-urlencoded"})
        with urllib.request.urlopen(rf, timeout=5) as rsp:
            fj = json.loads(rsp.read())
        f_count = int(fj.get("elements",[{}])[-1].get("tags",{}).get("total",0)) if fj.get("elements") else 0
        features["has_forest"] = f_count > 0

        # Coast check
        qc = f'[out:json][timeout:5];(way["natural"="coastline"](around:{radius_m},{lat},{lon}););out count;'
        dc = urllib.parse.urlencode({"data": qc}).encode()
        rc_ = urllib.request.Request(url, data=dc, headers={"User-Agent":"HeliBriefing/3.0","Content-Type":"application/x-www-form-urlencoded"})
        with urllib.request.urlopen(rc_, timeout=5) as rsp:
            cj = json.loads(rsp.read())
        c_count = int(cj.get("elements",[{}])[-1].get("tags",{}).get("total",0)) if cj.get("elements") else 0
        features["has_coast"] = c_count > 0

        print(f"[GEO] Overpass → {features}")
        return features

    except Exception as e:
        print(f"[GEO] Overpass KO : {e}")
        return None

def get_geo_features(lat, lon, radius_nm=80):
    """Retourne features géo depuis cache ou Overpass. Thread-safe."""
    key = (round(lat, 1), round(lon, 1))

    with _geo_cache_lock:
        cached = _geo_cache.get(key)
        if cached and (time.time() - cached["ts"]) < _GEO_TTL:
            print(f"[GEO] Cache → {cached['features']}")
            return cached["features"]

    # Requête Overpass hors du lock (peut être longue — ne bloque pas les autres threads)
    features = _query_overpass(lat, lon, min(radius_nm, 80) * 1852)

    if features:
        with _geo_cache_lock:
            _geo_cache[key] = {"ts": time.time(), "features": features}

    return features

def filter_by_geo(categories, geo):
    """
    Filtre les catégories selon les features géographiques.
    geo : dict avec has_water, has_forest, has_coast  (Option B ou A)
    Si geo est None : on exclut uniquement les missions avec pré-requis stricts.
    """
    if geo is None:
        # Pas d'info géo du tout : on exclut FIREFIGHTING par sécurité
        safe = [c for c in categories if MISSIONS[c].get("geo") is None]
        if not safe:
            safe = list(categories)  # si l'utilisateur a coché QUE firefighting, on laisse passer
        print(f"[GEO] Pas d'info géo — FIREFIGHTING exclu par défaut. Valides: {safe}")
        return safe

    valid = []
    excluded = []
    for cat in categories:
        req = MISSIONS[cat].get("geo")
        if req is None:
            valid.append(cat)
        elif req == "water_or_forest":
            if geo.get("has_water") or geo.get("has_forest"):
                valid.append(cat)
            else:
                excluded.append(cat)
        elif req == "coast":
            if geo.get("has_coast"):
                valid.append(cat)
            else:
                excluded.append(cat)

    if excluded:
        print(f"[GEO] Exclus (pré-requis manquants) : {excluded}")
    if not valid:
        # Tout exclu → fallback sans pré-requis
        valid = [c for c in categories if MISSIONS[c].get("geo") is None]
        if not valid:
            valid = list(categories)
    print(f"[GEO] Catégories valides après filtre géo : {valid}")
    return valid

# ═══════════════════════════════════════════════════════════════════════════════
#  SIMCONNECT
# ═══════════════════════════════════════════════════════════════════════════════
def _haversine_nm(lat1, lon1, lat2, lon2):
    """Distance orthodromique entre deux points, en nautical miles."""
    R = 3440.065  # rayon terrestre en NM
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (math.sin(dlat/2)**2
         + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon/2)**2)
    return R * 2 * math.asin(math.sqrt(a))

def _vis_label(v):
    if v is None: return "VIS UNKNOWN"
    km=v/1000
    if km>=10: return "VIS > 10 KM"
    if km>=5:  return f"VIS {km:.0f} KM"
    if km>=1:  return f"VIS {km:.1f} KM"
    return f"VIS {int(v)} M"

def _cloud_label(c):
    if c is None or c>5000: return "☀️","CAVU"
    if c>3000: return "⛅",f"FEW {c//100:03d}"
    if c>1500: return "🌥️",f"SCT {c//100:03d}"
    return "☁️",f"OVC {c//100:03d}"

class FlightSimReader:
    """
    Lecture robuste de SimConnect.

    États de connexion (self.state) :
      DISCONNECTED   — SimConnect absent ou MSFS fermé
      SIM_NOT_READY  — SimConnect répond mais MSFS pas en vol (PLANE_LATITUDE=None)
      CONNECTED_OK   — SimConnect connecté, données valides, vol en cours

    Fonctionnalités :
      - Vérification réelle après connect (lecture SimVar)
      - Lock threading sur tous les accès SimConnect
      - Nettoyage propre des objets morts avant reconnexion
      - Heartbeat automatique toutes les 10s
      - Compteur d'erreurs consécutives
    """

    DISCONNECTED  = "DISCONNECTED"
    SIM_NOT_READY = "SIM_NOT_READY"
    CONNECTED_OK  = "CONNECTED_OK"

    _MAX_CONSECUTIVE_ERRORS = 3
    _HEARTBEAT_INTERVAL     = 10

    def __init__(self):
        self._lock      = threading.Lock()
        self.sc         = None
        self.aq         = None
        self.state      = self.DISCONNECTED
        self._errors    = 0
        self._hb_thread = None
        self._dlat, self._dlon, self._dalt = 46.6908, 7.8674, 1860.0

    @property
    def connected(self):
        """Compatibilité — True uniquement si CONNECTED_OK."""
        return self.state == self.CONNECTED_OK

    # ── Connexion ────────────────────────────────────────────────────────────

    def connect(self):
        if not SIMCONNECT_AVAILABLE:
            self.state = self.DISCONNECTED
            return False

        with self._lock:
            self._destroy_unsafe()
            try:
                self.sc = SimConnect()
                self.aq = AircraftRequests(self.sc, _time=2000)

                # Vérification multi-SimVar : les 3 doivent être non-None
                # Une seule à None = SimConnect répond mais MSFS pas encore en vol
                # ou session instable — on refuse CONNECTED_OK dans les deux cas
                lat = self.aq.get("PLANE_LATITUDE")
                lon = self.aq.get("PLANE_LONGITUDE")
                alt = self.aq.get("PLANE_ALTITUDE")

                none_vars = [n for n, v in
                             [("PLANE_LATITUDE", lat),
                              ("PLANE_LONGITUDE", lon),
                              ("PLANE_ALTITUDE", alt)]
                             if v is None]

                if none_vars:
                    self.state = self.SIM_NOT_READY
                    print(f"[SC] SimConnect OK — {none_vars} returned None → SIM_NOT_READY")
                    return False

                self.state   = self.CONNECTED_OK
                self._errors = 0
                print(f"[OK] SimConnect → MSFS 2020  "
                      f"lat={float(lat):.4f}°  lon={float(lon):.4f}°  "
                      f"alt={float(alt):.0f}ft  (CONNECTED_OK)")
                return True

            except Exception as e:
                print(f"[WARN] SimConnect failed : {e}")
                self._destroy_unsafe()
                self.state = self.DISCONNECTED
                return False

    def _destroy_unsafe(self):
        """Détruit sc/aq sans lock. Doit être appelé depuis une section déjà lockée."""
        if self.sc is not None:
            try:
                self.sc.exit()
            except Exception:
                pass
            self.sc = None
        self.aq    = None
        self.state = self.DISCONNECTED

    # ── Heartbeat ────────────────────────────────────────────────────────────

    def start_heartbeat(self):
        if self._hb_thread and self._hb_thread.is_alive():
            return
        self._hb_thread = threading.Thread(
            target=self._heartbeat_loop, daemon=True, name="SimConnect-HB"
        )
        self._hb_thread.start()
        print(f"[HB] Heartbeat started (every {self._HEARTBEAT_INTERVAL}s)")

    def _heartbeat_loop(self):
        while True:
            time.sleep(self._HEARTBEAT_INTERVAL)
            if not SIMCONNECT_AVAILABLE:
                continue

            if self.state == self.DISCONNECTED:
                print("[HB] DISCONNECTED → attempting reconnect...")
                self.connect()
                continue

            if self.state == self.SIM_NOT_READY:
                # SimConnect est là mais MSFS pas encore en vol — on retente la lecture
                with self._lock:
                    try:
                        lat = self.aq.get("PLANE_LATITUDE") if self.aq else None
                        lon = self.aq.get("PLANE_LONGITUDE") if self.aq else None
                        alt = self.aq.get("PLANE_ALTITUDE") if self.aq else None
                        if lat is not None and lon is not None and alt is not None:
                            self.state   = self.CONNECTED_OK
                            self._errors = 0
                            print(f"[HB] Flight loaded → CONNECTED_OK  "
                                  f"lat={float(lat):.4f}°  lon={float(lon):.4f}°  "
                                  f"alt={float(alt):.0f}ft")
                    except Exception:
                        self._destroy_unsafe()
                continue

            # CONNECTED_OK → vérification heartbeat
            with self._lock:
                try:
                    val = self.aq.get("PLANE_LATITUDE") if self.aq else None
                    if val is None:
                        self._errors += 1
                        print(f"[HB] PLANE_LATITUDE=None ({self._errors}/{self._MAX_CONSECUTIVE_ERRORS})")
                        if self._errors >= self._MAX_CONSECUTIVE_ERRORS:
                            self.state   = self.SIM_NOT_READY
                            self._errors = 0
                            print("[HB] → SIM_NOT_READY")
                    else:
                        self._errors = 0
                except Exception as e:
                    self._errors += 1
                    print(f"[HB] Error ({self._errors}/{self._MAX_CONSECUTIVE_ERRORS}) : {e}")
                    if self._errors >= self._MAX_CONSECUTIVE_ERRORS:
                        print("[HB] → DISCONNECTED, reconnecting...")
                        self._destroy_unsafe()

            if self.state == self.DISCONNECTED:
                self.connect()

    # ── Lecture position ─────────────────────────────────────────────────────

    def get_position(self):
        """
        Retourne (lat, lon, alt_ft, source).
        source = "simconnect" si données réelles, "demo" si fallback.
        """
        with self._lock:
            if self.state == self.CONNECTED_OK and self.aq:
                try:
                    lat = self.aq.get("PLANE_LATITUDE")
                    lon = self.aq.get("PLANE_LONGITUDE")
                    alt = self.aq.get("PLANE_ALTITUDE")
                    if lat is not None and lon is not None:
                        self._errors = 0
                        return float(lat), float(lon), float(alt or 0), "simconnect"
                    self._errors += 1
                    if self._errors >= self._MAX_CONSECUTIVE_ERRORS:
                        self.state   = self.SIM_NOT_READY
                        self._errors = 0
                        print("[SC] Position None → SIM_NOT_READY")
                except Exception as e:
                    self._errors += 1
                    print(f"[SC] get_position error ({self._errors}) : {e}")
                    if self._errors >= self._MAX_CONSECUTIVE_ERRORS:
                        self._destroy_unsafe()

        # Fallback démo — position fictive clairement étiquetée
        t = time.time() * .008
        return (
            self._dlat + math.sin(t) * .0015,
            self._dlon + math.cos(t) * .0015,
            self._dalt,
            "demo",
        )

    # ── Lecture météo ────────────────────────────────────────────────────────

    def get_weather(self):
        with self._lock:
            if self.state == self.CONNECTED_OK and self.aq:
                try:
                    wkt = self.aq.get("AMBIENT_WIND_VELOCITY")
                    wdg = self.aq.get("AMBIENT_WIND_DIRECTION")
                    tc  = self.aq.get("AMBIENT_TEMPERATURE")
                    vis = self.aq.get("AMBIENT_VISIBILITY")
                    ic  = self.aq.get("AMBIENT_IN_CLOUD")
                    alt = self.aq.get("PLANE_ALTITUDE") or 0
                    ceil = int(float(alt)) - 100 if (ic and int(ic) == 1) else 9999
                    icon, label = _cloud_label(ceil)
                    return {
                        "is_live":     True,
                        "weather":     {"label": label, "icon": icon},
                        "wind":        {"kt": int(wkt or 0), "dir": f"{int(wdg or 0):03d}"},
                        "time":        {"label": "SIM TIME", "utc": "—", "icon": "🕐"},
                        "visibility":  _vis_label(vis),
                        "temperature": f"{int(tc or 0):+d}°C",
                    }
                except Exception as e:
                    print(f"[SC] get_weather error : {e}")

        return {
            "is_live":     False,
            "weather":     random.choice(FICTIVE_WX),
            "wind":        random.choice(FICTIVE_WIND),
            "time":        random.choice(FICTIVE_TIME),
            "visibility":  random.choice(FICTIVE_VIS),
            "temperature": "—",
        }

    # ── Injection GPS ────────────────────────────────────────────────────────

    def inject_gps_waypoint(self, lat, lon, alt_ft, name="HELIBRF"):
        with self._lock:
            if self.state != self.CONNECTED_OK or not self.aq:
                print("[GPS] Not connected — injection skipped")
                return False
            try:
                alt_m = alt_ft * 0.3048
                self.aq.set("GPS_WP_NEXT_LAT", lat)
                self.aq.set("GPS_WP_NEXT_LON", lon)
                self.aq.set("GPS_WP_NEXT_ALT", alt_m)
                try:
                    self.aq.set("GPS_WP_NEXT_ID", name[:8])
                except Exception:
                    pass
                print(f"[GPS] ✓ {lat:.4f}°, {lon:.4f}°, {alt_ft:.0f}ft — '{name}'")
                return True
            except Exception as e:
                print(f"[GPS] Injection failed : {e}")
                return False

    # ── Progression ──────────────────────────────────────────────────────────

    def get_progress(self, dest_lat, dest_lon):
        lat, lon, alt, pos_source = self.get_position()
        dist = _haversine_nm(lat, lon, dest_lat, dest_lon)
        speed_kt = 0.0
        with self._lock:
            if self.state == self.CONNECTED_OK and self.aq:
                try:
                    gv = self.aq.get("GROUND_VELOCITY")
                    speed_kt = float(gv or 0)
                except Exception:
                    pass
        if   dist < 0.3 and alt < 500 and speed_kt < 15: phase = "arrived"
        elif dist < 0.5:                                   phase = "final"
        elif dist < 2.0:                                   phase = "approach"
        else:                                              phase = "enroute"
        return {
            "distance_nm":     round(dist, 2),
            "altitude_ft":     round(alt, 0),
            "speed_kt":        round(speed_kt, 1),
            "arrived":         phase == "arrived",
            "approach_phase":  phase,
            "position_source": pos_source,   # "simconnect" | "demo"
        }

    # ── Reconnexion manuelle ─────────────────────────────────────────────────

    def try_reconnect(self):
        if not SIMCONNECT_AVAILABLE:
            return
        if self.state == self.CONNECTED_OK:
            print("[SC] Already connected — reconnect ignored")
            return
        threading.Thread(target=self.connect, daemon=True, name="SimConnect-Reconnect").start()

sim = FlightSimReader()

# ── État de la mission active — thread-safe ───────────────────────────────────
class MissionState:
    """Stocke le waypoint de destination de la mission en cours.
    Thread-safe : toutes les lectures/écritures passent par un lock dédié.
    """
    def __init__(self):
        self._lock    = threading.Lock()
        self._waypoint = None   # {"lat": float, "lon": float, "alt_ft": float}

    def set(self, lat, lon, alt_ft):
        with self._lock:
            self._waypoint = {"lat": lat, "lon": lon, "alt_ft": alt_ft}

    def get(self):
        """Retourne une copie du waypoint ou None."""
        with self._lock:
            return dict(self._waypoint) if self._waypoint else None

    def clear(self):
        with self._lock:
            self._waypoint = None

mission_state = MissionState()

# ═══════════════════════════════════════════════════════════════════════════════
#  GÉNÉRATION DE MISSION
# ═══════════════════════════════════════════════════════════════════════════════
def generate_mission(radius_nm, categories, difficulty, env_key=None):
    """
    radius_nm   : 20 | 50 | 80
    categories  : liste de clés MISSIONS valides, en .upper()
    difficulty  : 1 | 2 | 3
    env_key     : clé ENV_PROFILES choisie par l'utilisateur (Option A, fallback si Overpass KO)
    """
    lat, lon, alt, pos_source = sim.get_position()

    # Filtre 1 — catégories existantes
    requested = [c for c in categories if c in MISSIONS]
    if not requested:
        requested = list(MISSIONS.keys())

    # Filtre 2 — géographie
    # Option B : Overpass en premier
    geo = get_geo_features(lat, lon, radius_nm)

    # Option A : fallback si Overpass KO
    if geo is None and env_key and env_key in ENV_PROFILES:
        geo = ENV_PROFILES[env_key]
        print(f"[GEO] Overpass KO → fallback env déclaré : {env_key} = {geo}")

    valid_cats = filter_by_geo(requested, geo)
    cat_key    = random.choice(valid_cats)
    cat_data   = MISSIONS[cat_key]
    mission    = random.choice(cat_data["items"])

    # Navigation
    heading  = random.randint(0,359)
    dist     = random.randint(max(5, radius_nm//3), radius_nm)
    rad      = math.radians(heading)
    dest_lat = lat + (dist/60.0)*math.cos(rad)
    dest_lon = lon + (dist/60.0)*math.sin(rad)/math.cos(math.radians(lat))
    mission_alt = random.randint(*mission["alt_range"])

    weather = sim.get_weather()

    # ── Injection GPS ─────────────────────────────────────────────────────────
    # On injecte le waypoint dans le GPS de bord immédiatement après la génération.
    # Le nom est construit depuis la catégorie (ex. "MEDEVAC", "SAR"...) — 8 chars max.
    wp_name     = cat_key[:8]
    gps_injected = sim.inject_gps_waypoint(dest_lat, dest_lon, mission_alt, wp_name)

    # Stocke le waypoint actif pour la route /progress
    mission_state.set(dest_lat, dest_lon, mission_alt)

    # Info géo pour le frontend
    geo_source = "overpass" if (geo and not (env_key and geo == ENV_PROFILES.get(env_key))) else ("manual" if env_key else "none")

    return {
        "status":        "ok",
        "sim_connected": sim.connected,
        "sim_state":     sim.state,
        "sim_mode":      "live" if sim.connected else "demo",
        "base":          {"lat":round(lat,6),"lon":round(lon,6),"alt_ft":round(alt,0),"source":pos_source},
        "destination":   {"lat":round(dest_lat,6),"lon":round(dest_lon,6),"alt_ft":mission_alt},
        "nav":           {"heading_mag":heading,"distance_nm":dist},
        "mission": {
            "category":        cat_key,
            "icon":            cat_data["icon"],
            "title":           mission["title"],
            "subtitle":        mission["subtitle"],
            "description":     mission["description"],
            "objectives":      mission["objectives"],
            "difficulty":      difficulty,
            "difficulty_label":DIFF_LABELS.get(difficulty,"NORMAL ★★☆"),
        },
        "conditions":    weather,
        "gps_injected":  gps_injected,   # True si le waypoint a été injecté dans le GPS de bord
        "geo": {
            "source":     geo_source,       # "overpass" | "manual" | "none"
            "features":   geo or {},
            "env_label":  ENV_PROFILES[env_key]["label"] if env_key else None,
            "cats_requested": requested,
            "cats_available": valid_cats,
        },
        "radius_nm": radius_nm,
    }

# ═══════════════════════════════════════════════════════════════════════════════
#  HTTP SERVER
# ═══════════════════════════════════════════════════════════════════════════════
class HeliHandler(BaseHTTPRequestHandler):
    def log_message(self,*a): pass

    def _json(self,data,code=200):
        body=json.dumps(data,ensure_ascii=False,indent=2).encode()
        self.send_response(code)
        self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Content-Length",str(len(body)))
        self.send_header("Access-Control-Allow-Origin","*")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin","*")
        self.end_headers()

    def do_GET(self):
        p=urlparse(self.path); qs=parse_qs(p.query)

        if p.path=="/status":
            lat, lon, alt, pos_source = sim.get_position()
            self._json({
                "status":               "ok",
                "sim_state":            sim.state,       # DISCONNECTED | SIM_NOT_READY | CONNECTED_OK
                "sim_connected":        sim.connected,   # True si CONNECTED_OK
                "sim_mode":             "live" if sim.connected else "demo",
                "simconnect_installed": SIMCONNECT_AVAILABLE,
                "position": {
                    "lat":    round(lat, 6),
                    "lon":    round(lon, 6),
                    "alt_ft": round(alt, 0),
                    "source": pos_source,   # "simconnect" | "demo"
                },
            })

        elif p.path=="/generate":
            try:
                radius = int(qs.get("radius",["50"])[0])
                if radius not in (20,50,80): radius=50

                # ── Catégories : paramètre répété ?cat=SAR&cat=MEDEVAC
                #    OU virgule-séparé ?cats=SAR,MEDEVAC  (les deux supportés)
                if "cat" in qs:
                    cats = [c.strip().upper() for c in qs["cat"] if c.strip()]
                else:
                    raw = qs.get("cats",[""])[0]
                    cats = [c.strip().upper() for c in raw.split(",") if c.strip()]

                diff    = max(1,min(3,int(qs.get("diff",["2"])[0])))
                env_key = qs.get("env",[""])[0].strip().lower() or None
                if env_key not in ENV_PROFILES: env_key=None

                self._json(generate_mission(radius,cats,diff,env_key))
            except Exception as e:
                print(f"[ERROR] /generate : {e}")
                self._json({"error":str(e)},500)

        elif p.path=="/reconnect":
            sim.try_reconnect(); self._json({"status":"reconnect_attempted"})

        elif p.path=="/progress":
            wp = mission_state.get()
            if wp is None:
                self._json({"error": "no_active_waypoint"}, 404)
            else:
                progress = sim.get_progress(wp["lat"], wp["lon"])
                progress["waypoint"] = wp
                self._json({"status": "ok", **progress})

        elif p.path=="/envs":
            self._json({"environments":[{"key":k,"label":v["label"]} for k,v in ENV_PROFILES.items()]})

        elif p.path=="/missions":
            self._json({"categories":[{"key":k,"icon":v["icon"],"geo":v["geo"]} for k,v in MISSIONS.items()]})

        else:
            self._json({"error":f"Unknown route: {p.path}"},404)

import webbrowser, pathlib

def run_server(port=5000):
    server=ThreadingHTTPServer(("127.0.0.1",port),HeliHandler)
    print(f"\n{'═'*54}")
    print(f"  🚁  HeliBriefing v3 — Romandy AI Studio")
    print(f"      http://localhost:{port}")
    print(f"{'─'*54}")
    print(f"  /status      Position + SimConnect state")
    print(f"  /generate    Generate a mission")
    print(f"               ?radius=20|50|80")
    print(f"               &cat=MEDEVAC&cat=SAR   (repeatable)")
    print(f"               &diff=1|2|3")
    print(f"               &env=mountain|forest|coastal|plain|mixed")
    print(f"  /envs        List environment profiles")
    print(f"  /missions    List mission categories")
    print(f"  /reconnect   Reconnect SimConnect")
    print(f"{'═'*54}")
    print(f"\n  Mission categories : {', '.join(MISSIONS.keys())}")
    print(f"  Env profiles      : {', '.join(ENV_PROFILES.keys())}\n")
    sim.connect()
    sim.start_heartbeat()   # surveillance automatique + reconnexion si coupure

    # Ouvre helibriefing.html dans le navigateur par défaut après 1.5s
    html_path = pathlib.Path(__file__).parent / "HeliMissions.html"
    if html_path.exists():
        threading.Timer(1.5, lambda: webbrowser.open(html_path.as_uri())).start()
        print(f"[INFO] Browser will open in 1.5s → {html_path.name}")
    else:
        print(f"[WARN] helibriefing.html not found in {html_path.parent}")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[INFO] Server stopped."); server.server_close()

if __name__=="__main__":
    run_server()
