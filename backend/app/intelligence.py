from datetime import datetime
from itertools import combinations
from math import asin, cos, radians, sin, sqrt

from .fixtures import POINTS, ROADS


def point(fields, confirmed=False):
    if confirmed and not fields["location_confirmed"]:
        return None
    if fields["latitude"] is None or fields["longitude"] is None:
        return None
    return fields["latitude"], fields["longitude"]


def metres(a, b):
    lat, lon = map(radians, a)
    other_lat, other_lon = map(radians, b)
    arc = sin((lat - other_lat) / 2)**2 + cos(lat) * cos(other_lat) * sin((lon - other_lon) / 2)**2
    return 12742000 * asin(sqrt(min(1, arc)))


def relationships(reports, confirmed):
    edges = []
    for a, b in combinations(reports, 2):
        pair = sorted([a["id"], b["id"]])
        left, right = a["fields"], b["fields"]
        distance = metres(point(left), point(right)) if point(left) and point(right) else None
        age = abs((datetime.fromisoformat(a["received"]) - datetime.fromisoformat(b["received"])).total_seconds())
        linked = pair in confirmed
        if not linked and not (left["category"] and left["category"] == right["category"]
                               and distance is not None and distance <= 350 and age <= 7200):
            continue
        conflicts = [key for key in ("people", "injuries", "road_state")
                     if left[key] is not None and right[key] is not None and left[key] != right[key]]
        edges.append({"left": pair[0], "right": pair[1], "confirmed": linked,
                      "distance": round(distance) if distance is not None else None, "conflicts": conflicts})
    return edges


def paths(node="staging", visited=()):
    if node == "hospital":
        yield ()
        return
    for road, (a, b, _) in ROADS.items():
        if node not in (a, b):
            continue
        other = b if node == a else a
        if other not in visited:
            for tail in paths(other, (*visited, node)):
                yield (road, *tail)


def impact(reports, overrides):
    roads = {}
    for road, (a, b, label) in ROADS.items():
        supporting = [{"id": r["id"], "state": r["fields"]["road_state"]}
                      for r in reports if r["status"] != "resolved" and point(r["fields"], True)
                      and r["fields"]["road_id"] == road and r["fields"]["road_state"]]
        states = {item["state"] for item in supporting}
        override = overrides.get(road)
        if override and override["state"] is not None:
            state = override["state"]
        elif len(states) > 1:
            state = "conflicting"
        else:
            state = next(iter(states), "unflagged")
        roads[road] = {"label": label, "points": [POINTS[a], POINTS[b]], "state": state,
                       "support": supporting, "operator": override}
    routes = [{"roads": path, "flags": [key for key in path if roads[key]["state"] in
                                      ("blocked", "conflicting", "uncertain")]} for path in paths()]
    return {"roads": roads, "points": POINTS, "routes": routes,
            "affected": sum(bool(route["flags"]) for route in routes)}
