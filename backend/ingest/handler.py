"""EventBridge -> fetch nearby OpenAQ stations' latest PM2.5 per ground -> DynamoDB."""
import json, os, time, urllib.parse, urllib.request
from datetime import datetime, timezone, timedelta
from decimal import Decimal
import boto3
from common.scoring import haversine_km

OPENAQ = "https://api.openaq.org/v3"
API_KEY = os.environ.get("OPENAQ_API_KEY", "")
RADIUS_M = int(os.environ.get("RADIUS_M", "20000"))
MAX_STATIONS = int(os.environ.get("MAX_STATIONS", "8"))
table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])


def get(path, params=None):
    url = OPENAQ + path + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(url, headers={"X-API-Key": API_KEY, "User-Agent": "clear-air-window"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


def lambda_handler(event, context):
    with open(os.path.join(os.path.dirname(__file__), "..", "data", "grounds.json")) as f:
        grounds = json.load(f)
    written = 0
    for g in grounds:
        # NOTE: verify coordinate order with a curl test (see README). Docs examples are ambiguous.
        locs = get("/locations", {"coordinates": f"{g['lat']},{g['lon']}",
                                  "radius": RADIUS_M, "limit": 50}).get("results", [])
        scored = []
        for loc in locs:
            c = loc.get("coordinates") or {}
            if "latitude" not in c:
                continue
            pm_sensors = {s["id"] for s in loc.get("sensors", [])
                          if (s.get("parameter") or {}).get("name") == "pm25"}
            if pm_sensors:
                scored.append((haversine_km(g["lat"], g["lon"], c["latitude"], c["longitude"]), loc, pm_sensors))
        scored.sort(key=lambda x: x[0])
        for dist, loc, pm_sensors in scored[:MAX_STATIONS]:
            try:
                latest = get(f"/locations/{loc['id']}/latest").get("results", [])
            except Exception as e:  # one bad station must not kill the run
                print("latest failed", loc["id"], e)
                continue
            for rec in latest:
                if rec.get("sensorsId") in pm_sensors and rec.get("value") is not None:
                    observed = rec["datetime"]["utc"]
                    table.put_item(Item={
                        "ground_id": g["id"],
                        "sk": f"{observed}#{loc['id']}",
                        "station_id": str(loc["id"]),
                        "station": loc.get("name") or str(loc["id"]),
                        "observed_at": observed,
                        "pm25": Decimal(str(rec["value"])),
                        "distance_km": Decimal(str(round(dist, 2))),
                        "expires": int((datetime.now(timezone.utc) + timedelta(days=7)).timestamp()),
                    })
                    written += 1
        time.sleep(0.2)
    print("written", written)
    return {"written": written}
