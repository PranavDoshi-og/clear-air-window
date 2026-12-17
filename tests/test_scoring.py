import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from datetime import datetime, timezone, timedelta
from common.scoring import estimate, haversine_km, category, practice_guidance, rank_grounds

NOW = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
def ts(h): return (NOW - timedelta(hours=h)).isoformat()

def test_haversine():
    assert abs(haversine_km(18.5, 73.8, 18.5, 73.8)) < 1e-9
    assert 100 < haversine_km(18.5, 73.8, 19.5, 73.8) < 120

def test_fresh_near_is_high():
    r = estimate([{"station": "A", "pm25": 50, "distance_km": 1, "observed_at": ts(0.5)}], NOW)
    assert r["confidence"] == "high" and r["pm25"] == 50

def test_far_and_old_is_low():
    r = estimate([{"station": "B", "pm25": 120, "distance_km": 15, "observed_at": ts(9)}], NOW)
    assert r["confidence"] == "low"

def test_near_fresh_dominates_far_old():
    r = estimate([{"station": "A", "pm25": 40, "distance_km": 1, "observed_at": ts(0.5)},
                  {"station": "B", "pm25": 200, "distance_km": 15, "observed_at": ts(9)}], NOW)
    assert r["pm25"] < 60

def test_empty():
    assert estimate([], NOW)["confidence"] == "none"

def test_category():
    assert category(20) == "Good" and category(300) == "Severe"

def test_trust_spread_and_guidance():
    r = estimate([{"station": "A", "pm25": 35, "distance_km": 1, "observed_at": ts(0.5)},
                  {"station": "B", "pm25": 85, "distance_km": 2, "observed_at": ts(1.0)}], NOW)
    assert r["trust"]["station_count"] == 2
    assert r["trust"]["spread_pm25"] == 50.0
    assert "vary by 50.0" in " ".join(r["reasons"])
    assert "clean air" in practice_guidance(25).lower()
    assert "cancel" in practice_guidance(180).lower()

def test_rank_grounds():
    results = [
        {"ground": {"id": "g1"}, "pm25": 85.0, "confidence": "high"},
        {"ground": {"id": "g2"}, "pm25": 40.0, "confidence": "medium"},
        {"ground": {"id": "g3"}, "pm25": None, "confidence": "none"},
    ]
    assert rank_grounds(results) == "g2"


if __name__ == "__main__":
    tests = [v for k, v in list(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in tests:
        fn()
    print(f"All {len(tests)} tests passed.")
