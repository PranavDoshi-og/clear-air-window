"""Local dev server for Clear Air Window (no AWS/SAM required)."""
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "backend"))

from common.scoring import estimate, haversine_km, rank_grounds  # noqa: E402

OPENAQ = "https://api.openaq.org/v3"
RADIUS_M = int(os.environ.get("RADIUS_M", "20000"))
MAX_STATIONS = int(os.environ.get("MAX_STATIONS", "8"))
PORT = int(os.environ.get("PORT", "8000"))
_CACHE = {}
CACHE_TTL_S = 300


def load_dotenv():
    env_path = os.path.join(ROOT, ".env")
    if not os.path.exists(env_path):
        return
    with open(env_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def load_grounds():
    with open(os.path.join(ROOT, "backend", "data", "grounds.json"), encoding="utf-8") as f:
        return json.load(f)


def openaq_get(path, api_key, params=None):
    url = OPENAQ + path + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(
        url, headers={"X-API-Key": api_key, "User-Agent": "clear-air-window-local"}
    )
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


def fetch_live_readings(ground, api_key):
    now = time.time()
    cached = _CACHE.get(ground["id"])
    if cached and now - cached[0] < CACHE_TTL_S:
        return cached[1]

    locs = openaq_get(
        "/locations",
        api_key,
        {"coordinates": f"{ground['lat']},{ground['lon']}", "radius": RADIUS_M, "limit": 50},
    ).get("results", [])

    scored = []
    for loc in locs:
        c = loc.get("coordinates") or {}
        if "latitude" not in c:
            continue
        pm_sensors = {
            s["id"]
            for s in loc.get("sensors", [])
            if (s.get("parameter") or {}).get("name") == "pm25"
        }
        if pm_sensors:
            dist = haversine_km(ground["lat"], ground["lon"], c["latitude"], c["longitude"])
            scored.append((dist, loc, pm_sensors))

    scored.sort(key=lambda x: x[0])
    readings = []
    for dist, loc, pm_sensors in scored[:MAX_STATIONS]:
        try:
            latest = openaq_get(f"/locations/{loc['id']}/latest", api_key).get("results", [])
        except Exception as e:
            print(f"latest failed {loc['id']}: {e}")
            continue
        for rec in latest:
            if rec.get("sensorsId") in pm_sensors and rec.get("value") is not None:
                readings.append({
                    "station": loc.get("name") or str(loc["id"]),
                    "pm25": float(rec["value"]),
                    "distance_km": round(dist, 2),
                    "observed_at": rec["datetime"]["utc"],
                })

    _CACHE[ground["id"]] = (now, readings)
    return readings


def demo_readings(ground_id=None):
    now = datetime.now(timezone.utc)
    presets = {
        "coep-ground": [
            {"station": "Shivajinagar MPCB", "pm25": 44.0, "distance_km": 1.2, "observed_at": (now - timedelta(minutes=30)).isoformat()},
            {"station": "Karve Road Station", "pm25": 58.0, "distance_km": 3.6, "observed_at": (now - timedelta(hours=1, minutes=40)).isoformat()},
        ],
        "sppu-ground": [
            {"station": "Pashan IITM", "pm25": 34.5, "distance_km": 2.4, "observed_at": (now - timedelta(minutes=45)).isoformat()},
            {"station": "Aundh Sensor", "pm25": 41.0, "distance_km": 3.1, "observed_at": (now - timedelta(hours=2)).isoformat()},
        ],
        "deccan-gym": [
            {"station": "Deccan Traffic Monitor", "pm25": 68.5, "distance_km": 1.5, "observed_at": (now - timedelta(hours=1)).isoformat()},
            {"station": "Kothrud Station", "pm25": 61.0, "distance_km": 4.2, "observed_at": (now - timedelta(hours=3)).isoformat()},
        ],
        "iitd-ground": [
            {"station": "RK Puram DPCC", "pm25": 168.0, "distance_km": 2.1, "observed_at": (now - timedelta(minutes=40)).isoformat()},
            {"station": "Sri Aurobindo Marg", "pm25": 152.0, "distance_km": 1.8, "observed_at": (now - timedelta(hours=1, minutes=15)).isoformat()},
        ],
    }
    return presets.get(ground_id, presets["coep-ground"])


def build_recommendation(ground):
    api_key = os.environ.get("OPENAQ_API_KEY", "").strip()
    if api_key:
        try:
            result = estimate(fetch_live_readings(ground, api_key))
        except Exception as e:
            result = estimate(demo_readings(ground["id"]))
            result["reasons"].append(f"OpenAQ error ({e}); showing demo data.")
    else:
        result = estimate(demo_readings(ground["id"]))
        result["reasons"].append("Demo mode: set OPENAQ_API_KEY in .env for live readings.")
    return {"ground": ground, **result}


class Handler(BaseHTTPRequestHandler):
    def _send_json(self, code, data):
        body = json.dumps(data, default=float).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            with open(os.path.join(ROOT, "frontend", "index.html"), "rb") as f:
                body = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if parsed.path == "/grounds":
            self._send_json(200, load_grounds())
            return

        if parsed.path == "/compare":
            results = [build_recommendation(g) for g in load_grounds()]
            self._send_json(200, {"best_ground_id": rank_grounds(results), "grounds": results})
            return

        if parsed.path == "/recommend":
            gid = (urllib.parse.parse_qs(parsed.query).get("ground") or [None])[0]
            ground = next((g for g in load_grounds() if g["id"] == gid), None)
            if not ground:
                self._send_json(404, {"error": "unknown ground"})
                return
            self._send_json(200, build_recommendation(ground))
            return

        self._send_json(404, {"error": "not found"})


if __name__ == "__main__":
    load_dotenv()
    mode = "LIVE (OPENAQ_API_KEY set)" if os.environ.get("OPENAQ_API_KEY") else "DEMO (no OPENAQ_API_KEY)"
    print(f"Clear Air Window running at http://localhost:{PORT} [{mode}]")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
