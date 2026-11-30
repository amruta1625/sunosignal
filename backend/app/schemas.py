from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
Count = Annotated[int, Field(ge=0, le=100000)]
Category = Literal["flood", "road blockage", "power outage", "fire", "medical", "crowd incident", "other"]
Road = Literal["school_link", "north_access", "market_link", "south_access"]
RoadState = Literal["blocked", "clear", "uncertain"]
Intent = Literal["account", "yes", "no", "unknown", "human", "first_aid", "repeat", "slower",
                 "stop", "next", "correction", "status"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Facts(Strict):
    category: Category | None = None
    locality: Short | None = None
    people: Count | None = None
    children: Count | None = None
    injuries: Count | None = None
    danger: bool | None = None
    needs: Short | None = None
    road_id: Road | None = None
    road_state: RoadState | None = None
    injury_type: Literal["bleeding", "burn", "unsupported"] | None = None


class Interpretation(Strict):
    intent: Intent
    english: Annotated[str, StringConstraints(min_length=1, max_length=8000)]
    facts: Facts
    unknown: list[Literal["category", "locality", "people", "children", "injuries", "danger", "needs",
                          "road_id", "road_state", "injury_type"]] = Field(default_factory=list)


Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]


class FieldsUpdate(Facts):
    latitude: Latitude | None = None
    longitude: Longitude | None = None
    location_confirmed: bool | None = None


class ReportUpdate(Strict):
    fields: FieldsUpdate | None = None
    status: Literal["acknowledged", "assigned", "resolved"] | None = None
    team: Literal["Demo North Team", "Demo South Team", "Demo Support Team"] | None = None
    note: Short | None = None
    acknowledge_human: bool = False


class RoadUpdate(Strict):
    state: RoadState | None
    note: Short


class LinkUpdate(Strict):
    left: Short
    right: Short
