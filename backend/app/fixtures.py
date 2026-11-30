from datetime import datetime, timezone, timedelta

from .db import Report
from .schemas import Facts

POINTS = {
    "staging": (13.054, 80.266),
    "school": (13.061, 80.273),
    "market": (13.046, 80.274),
    "hospital": (13.055, 80.282),
}
LANDMARKS = {
    "government school junction": "school",
    "school road": "school",
    "market junction": "market",
    "market road": "market",
    "relief staging point": "staging",
    "lotus hospital": "hospital",
}
ROADS = {
    "school_link": ("staging", "school", "School link"),
    "north_access": ("school", "hospital", "School Road"),
    "market_link": ("staging", "market", "Market link"),
    "south_access": ("market", "hospital", "Market Road"),
}


def now():
    return datetime.now(timezone.utc).isoformat()


def report(case, source="voice"):
    return {
        "id": case, "source": source, "received": now(), "updated": now(),
        "fields": {**Facts().model_dump(), "latitude": None, "longitude": None,
                   "location_confirmed": False},
        "status": "received", "team": None, "confirmation_pending": source == "voice",
        "human_requested": False, "human_acknowledged": False,
        "accounts": [], "history": [], "notes": [],
    }


def seed(session, workspace):
    examples = [
        ("ta", "அரசுப் பள்ளி சந்திப்பில் வெள்ளம். நாலு பேர் சிக்கியிருக்காங்க. பள்ளி சாலை மூடியிருக்கு.",
         "Flooding near Government School junction. Four people are stranded. School Road is blocked.",
         "flood", "Government School junction", "school", 4, None, "north_access", "blocked"),
        ("te", "ప్రభుత్వ పాఠశాల కూడలి దగ్గర వరద. అదే నలుగురు చిక్కుకున్నారు.",
         "Flood at Government School junction. The same four people are stranded.",
         "flood", "Government School junction", "school", 4, None, None, None),
        ("hi", "मार्केट रोड बंद है। दो लोग घायल हैं।",
         "Market Road is blocked. Two people are injured.",
         "road blockage", "Market Road", "market", None, 2, "south_access", "blocked"),
        ("en", "School Road may be open, but I am not sure.",
         "School Road may be open, but I am not sure.",
         "road blockage", "School Road", "school", None, None, "north_access", "uncertain"),
        ("en", "The power is out at the relief staging point. Nobody is injured.",
         "The power is out at the relief staging point. Nobody is injured.",
         "power outage", "Relief staging point", "staging", None, 0, None, None),
    ]
    for index, (lang, original, english, category, locality, point, people, injuries, road, state) in enumerate(examples):
        case = f"SS-{101 + index}"
        data = report(case, "fixture")
        data["received"] = (datetime.now(timezone.utc) - timedelta(minutes=6 + index * 5)).isoformat()
        data["updated"] = data["received"]
        lat, lon = POINTS[point]
        data["fields"].update(category=category, locality=locality, latitude=lat, longitude=lon,
                              location_confirmed=True, people=people, injuries=injuries,
                              road_id=road, road_state=state)
        data["accounts"].append({"original": original, "english": english, "language": lang,
                                 "at": data["received"], "intent": "account"})
        session.add(Report(workspace=workspace, id=case, data=data))
