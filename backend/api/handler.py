"""API Gateway (HTTP API) -> /grounds and /recommend?ground=ID"""
import json, os
import boto3
from boto3.dynamodb.conditions import Key
from common.scoring import estimate, rank_grounds

table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
HERE = os.path.dirname(__file__)


def grounds():
    with open(os.path.join(HERE, "..", "data", "grounds.json")) as f:
        return json.load(f)


def resp(code, body):
    return {"statusCode": code, "headers": {"Content-Type": "application/json"},
            "body": json.dumps(body, default=float)}


def latest_per_station(ground_id):
    items = table.query(KeyConditionExpression=Key("ground_id").eq(ground_id),
                        ScanIndexForward=False, Limit=200)["Items"]
    seen, out = set(), []
    for it in items:                       # newest first
        if it["station_id"] in seen:
            continue
        seen.add(it["station_id"])
        out.append({"station": it["station"], "pm25": float(it["pm25"]),
                    "distance_km": float(it["distance_km"]), "observed_at": it["observed_at"]})
    return out


def lambda_handler(event, context):
    path = event.get("rawPath", "")
    if path.endswith("/grounds"):
        return resp(200, grounds())
    if path.endswith("/compare"):
        results = [{"ground": g, **estimate(latest_per_station(g["id"]))} for g in grounds()]
        return resp(200, {"best_ground_id": rank_grounds(results), "grounds": results})
    if path.endswith("/recommend"):
        gid = (event.get("queryStringParameters") or {}).get("ground")
        g = next((x for x in grounds() if x["id"] == gid), None)
        if not g:
            return resp(404, {"error": "unknown ground"})
        return resp(200, {"ground": g, **estimate(latest_per_station(gid))})
    return resp(404, {"error": "not found"})
