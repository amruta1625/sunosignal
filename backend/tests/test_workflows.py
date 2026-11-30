from datetime import datetime, timedelta

from app import db, intelligence


def test_database_health_and_authentication(client):
    assert client.get("/api/health").json() == {"status": "ok", "database": "sqlite"}
    assert client.get("/api/reports").status_code == 401
    assert client.get("/api/reports", headers={"Authorization": "Bearer invalid"}).status_code == 401


def test_workspace_seeds_and_token_hash(client, auth):
    reports = client.get("/api/reports", headers=auth).json()["reports"]
    assert len(reports) == 5
    assert [r["accounts"][0]["language"] for r in reports] == ["ta", "te", "hi", "en", "en"]
    assert reports[-1]["fields"]["injuries"] == 0
    with db.Session() as session:
        item = session.query(db.Workspace).one()
        assert item.token_hash == db.token_hash(auth["Authorization"][7:])
        assert auth["Authorization"][7:] != item.token_hash


def test_reset_and_delete_are_isolated(client, auth, conversation):
    token = client.post("/api/workspaces").json()["token"]
    other = {"Authorization": f"Bearer {token}"}
    case = "/api/reports/SS-101"
    assert client.get(f"/api/conversations/{conversation}", headers=other).status_code == 404
    assert client.patch(case, headers=other, json={"status": "acknowledged"}).status_code == 200
    assert client.get(case, headers=auth).json()["status"] == "received"
    assert client.post("/api/workspaces/reset", headers=other).status_code == 200
    assert client.get(case, headers=other).json()["status"] == "received"
    assert client.delete("/api/workspaces/current", headers=other).status_code == 204
    assert client.get(case, headers=other).status_code == 401
    assert client.get(case, headers=auth).status_code == 200


def test_expiry_blocks_access_and_purges_rows(client, auth):
    with db.Session.begin() as session:
        workspace = session.query(db.Workspace).one()
        expired = workspace.id
        workspace.expires = 0
    assert client.get("/api/reports", headers=auth).status_code == 401
    assert client.post("/api/workspaces").status_code == 201
    with db.Session() as session:
        assert session.get(db.Workspace, expired) is None
        assert not session.query(db.Report).filter_by(workspace=expired).count()


def test_assignment_notes_and_resolve(client, auth):
    path = "/api/reports/SS-103"
    assert client.patch(path, headers=auth, json={"status": "assigned"}).status_code == 422
    response = client.patch(path, headers=auth, json={"status": "assigned", "team": "Demo South Team", "note": "Exercise only"})
    assert response.status_code == 200
    stored = client.get(path, headers=auth).json()
    assert stored["team"] == "Demo South Team"
    assert stored["notes"][0]["text"] == "Exercise only"
    assert stored["history"][0]["change"]["status"] == "assigned"
    assert client.patch(path, headers=auth, json={"status": "resolved"}).json()["status"] == "resolved"
    assert client.get("/api/reports", headers=auth).json()["impact"]["affected"] == 1


def test_road_flags_note_override_and_retained_uncertainty(client, auth):
    url = "/api/roads/north_access"
    start = client.get("/api/reports", headers=auth).json()["impact"]
    assert len(start["routes"]) == start["affected"] == 2
    assert start["roads"]["north_access"]["state"] == "conflicting"
    assert client.put(url, headers=auth, json={"state": "clear", "note": " "}).status_code == 422
    revised = client.put(url, headers=auth, json={"state": "clear", "note": "Exercise observation"}).json()
    assert revised["affected"] == 1
    assert {r["id"]: r["state"] for r in revised["roads"]["north_access"]["support"]} == {
        "SS-101": "blocked", "SS-104": "uncertain",
    }
    restored = client.put(url, headers=auth, json={"state": None, "note": "Remove override"}).json()
    assert restored["affected"] == 2
    assert len(restored["roads"]["north_access"]["operator"]["history"]) == 2


def test_only_confirmed_road_points_contribute(client, auth):
    path = "/api/reports/SS-103"
    assert client.patch(path, headers=auth, json={"fields": {"locality": "Unknown lane", "location_confirmed": True}}).status_code == 422
    corrected = client.patch(path, headers=auth, json={"fields": {"locality": "Unknown lane"}}).json()
    assert corrected["fields"]["latitude"] is None
    assert corrected["fields"]["road_state"] == "blocked"
    assert client.get("/api/reports", headers=auth).json()["impact"]["affected"] == 1


def test_related_threshold_conflicts_and_confirmed_accounts(client, auth):
    left, right = "SS-101", "SS-102"
    path = f"/api/reports/{right}"
    client.patch(path, headers=auth, json={"fields": {"people": 5, "road_state": "clear"}})
    data = client.get("/api/reports", headers=auth).json()
    [edge] = data["relationships"]
    assert edge["conflicts"] == ["people", "road_state"] and not edge["confirmed"]
    assert client.post("/api/links", headers=auth, json={"left": left, "right": "SS-103"}).status_code == 422
    assert client.post("/api/links", headers=auth, json={"left": right, "right": left}).json()[0]["confirmed"]
    a, b = (client.get(f"/api/reports/{key}", headers=auth).json() for key in (left, right))
    assert (a["fields"]["people"], b["fields"]["people"]) == (4, 5)
    assert a["accounts"][0]["original"] != b["accounts"][0]["original"]
    b["received"] = (datetime.fromisoformat(a["received"]) - timedelta(hours=2, seconds=1)).isoformat()
    assert not intelligence.relationships([a, b], [])
    b["received"] = a["received"]
    b["fields"]["latitude"] += .004
    assert not intelligence.relationships([a, b], [])
