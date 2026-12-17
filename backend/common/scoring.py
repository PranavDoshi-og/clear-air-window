"""Distance + staleness weighting, confidence, and category. Pure functions, easy to test."""
import math
from datetime import datetime, timezone

D0_KM = 3.0      # distance decay scale
TAU_H = 3.0      # staleness decay scale (hours)


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def parse_ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def age_hours(observed_at, now=None):
    now = now or datetime.now(timezone.utc)
    return max(0.0, (now - parse_ts(observed_at)).total_seconds() / 3600)


def weight(distance_km, age_h):
    return math.exp(-distance_km / D0_KM) * math.exp(-age_h / TAU_H)


def category(pm25):
    """CPCB-style PM2.5 bands (ug/m3)."""
    if pm25 is None:
        return "Unknown"
    for limit, name in [(30, "Good"), (60, "Satisfactory"), (90, "Moderate"),
                        (120, "Poor"), (250, "Very Poor")]:
        if pm25 <= limit:
            return name
    return "Severe"


def verdict(pm25):
    if pm25 is None:
        return "No data"
    if pm25 <= 60:
        return "Good to practise"
    if pm25 <= 90:
        return "Light practice only"
    return "Avoid outdoor practice"


def practice_guidance(pm25):
    """Actionable winter-smog practice & window advice for a cricket captain."""
    if pm25 is None:
        return "No recent PM2.5 readings. Check local conditions before scheduling outdoor nets."
    if pm25 <= 30:
        return "Clean air: full 2-hour outdoor session, fitness, and match simulation safe."
    if pm25 <= 60:
        return "Satisfactory: normal nets and fielding drills are fine; monitor sensitive players."
    if pm25 <= 90:
        return "Moderate winter haze: keep drills light, cut long sprints, and target 1:00-4:00 PM when inversion lifts."
    if pm25 <= 120:
        return "Poor air: avoid intense outdoor training; shift to indoor nets, reflexes, or tactical review."
    return "High winter smog: cancel outdoor practice and move conditioning/strategy indoors."


def estimate(readings, now=None):
    """readings: [{station, pm25, distance_km, observed_at}] -> weighted estimate + confidence."""
    if not readings:
        return {
            "pm25": None,
            "category": "Unknown",
            "verdict": "No data",
            "guidance": practice_guidance(None),
            "confidence": "none",
            "trust": {"station_count": 0, "nearest_km": None, "freshest_h": None, "spread_pm25": None},
            "reasons": ["No station data near this ground"],
            "stations": [],
        }

    stations, num, den = [], 0.0, 0.0
    for r in readings:
        age = age_hours(r["observed_at"], now)
        w = weight(r["distance_km"], age)
        num += w * r["pm25"]
        den += w
        stations.append({**r, "age_hours": round(age, 2), "weight": round(w, 4)})
    stations.sort(key=lambda s: s["distance_km"])

    fresh_near = any(s["distance_km"] <= 3 and s["age_hours"] <= 2 for s in stations)
    near = any(s["distance_km"] <= 8 and s["age_hours"] <= 6 for s in stations)
    confidence = "high" if fresh_near else "medium" if near else "low"

    values = [s["pm25"] for s in stations]
    spread = round(max(values) - min(values), 1) if len(values) >= 2 else 0.0
    freshest_h = round(min(s["age_hours"] for s in stations), 2)
    nearest_km = round(stations[0]["distance_km"], 2)

    n = stations[0]
    reasons = [
        f"Nearest station: {n['station']}, {n['distance_km']:.1f} km away, last reported {n['age_hours']:.1f} h ago"
    ]
    if len(stations) >= 2 and spread > 35:
        reasons.append(f"Stations vary by {spread:.1f} ug/m3 — hyperlocal smoke or sensor drift possible.")
    if confidence == "low":
        reasons.append("Only distant or old readings available. Treat as a rough guide.")

    pm25 = round(num / den, 1) if den > 0 else None
    return {
        "pm25": pm25,
        "category": category(pm25),
        "verdict": verdict(pm25),
        "guidance": practice_guidance(pm25),
        "confidence": confidence,
        "trust": {
            "station_count": len(stations),
            "nearest_km": nearest_km,
            "freshest_h": freshest_h,
            "spread_pm25": spread,
        },
        "reasons": reasons,
        "stations": stations,
    }


def rank_grounds(ground_results):
    """Return the best ground ID (lowest PM2.5, breaking ties by higher confidence)."""
    conf_rank = {"high": 0, "medium": 1, "low": 2, "none": 3}
    valid = [g for g in ground_results if g.get("pm25") is not None]
    if not valid:
        return None
    best = min(valid, key=lambda g: (g["pm25"], conf_rank.get(g.get("confidence", "none"), 3)))
    return best["ground"]["id"]
