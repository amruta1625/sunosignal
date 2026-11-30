"""Run against an actual SunoSignal HTTP service without provider credentials."""
import argparse

import httpx


def smoke(url, expected_database, keep=False):
    with httpx.Client(base_url=url, timeout=15) as client:
        def call(method, path, headers=None, **kwargs):
            response = client.request(method, path, headers=headers, **kwargs)
            response.raise_for_status()
            return response.json() if response.status_code != 204 else None

        health = call("GET", "/api/health")
        assert health == {"status": "ok", "database": expected_database}, health
        html = client.get("/")
        assert html.status_code == 200 and "<title>SunoSignal</title>" in html.text
        a, b = ({"Authorization": "Bearer " + call("POST", "/api/workspaces")["token"]} for _ in range(2))
        try:
            initial = call("GET", "/api/reports", a)
            assert len(initial["reports"]) == 5 and initial["impact"]["affected"] == 2
            assert len(initial["impact"]["routes"]) == 2 and initial["relationships"][0]["confirmed"] is False
            case = "/api/reports/SS-103"
            assigned = call("PATCH", case, a, json={"status": "assigned", "team": "Demo South Team",
                                                   "note": "Smoke test assignment"})
            assert assigned["team"] == "Demo South Team"
            assert call("GET", case, a)["status"] == "assigned"
            assert call("GET", case, b)["status"] == "received"
            assert call("GET", "/api/reports/SS-104", a)["fields"]["road_state"] == "uncertain"
            updated = call("PUT", "/api/roads/north_access", a, json={"state": "clear", "note": "Exercise check"})
            assert updated["affected"] == 1
            assert updated["roads"]["north_access"]["support"][1]["state"] == "uncertain"
            call("POST", "/api/workspaces/reset", b)
            assert call("GET", "/api/reports", b)["impact"]["affected"] == 2
            assert call("GET", "/api/reports", a)["impact"]["affected"] == 1
            assert call("GET", case, a)["notes"][0]["text"] == "Smoke test assignment"
            print(f"PASS {expected_database}: health, frontend, isolation, assignment, uncertainty and route recalculation")
        finally:
            if not keep:
                for auth in (a, b):
                    call("DELETE", "/api/workspaces/current", auth)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url", nargs="?", default="http://127.0.0.1:8000")
    parser.add_argument("--database", default="postgresql")
    args = parser.parse_args()
    smoke(args.url, args.database)
