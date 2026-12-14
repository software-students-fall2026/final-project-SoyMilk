import json
import os
from pathlib import Path
import subprocess
from urllib.request import Request, urlopen
from uuid import uuid4


def read_json(url, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    request = Request(url, data=data, headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=15) as response:
        return json.load(response)


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def check_route(itinerary, budget_cents):
    stops = [stop["place"]["id"] for stop in itinerary["stops"]]
    check("bookstore" in stops, "The route omitted Three Lives & Company.")
    check(itinerary["total_minutes"] <= 90, "The route exceeded 90 minutes.")
    cost = itinerary["total_cost_cents"]
    check(cost <= budget_cents, f"Route cost {cost} cents exceeds {budget_cents} cents.")


def main():
    root = Path(__file__).resolve().parents[1]
    project = f"soymilk-smoke-{uuid4().hex[:12]}"
    command = [
        "docker", "compose", "--project-name", project,
        "--env-file", ".env.example", "--file", "compose.yaml",
    ]
    env = os.environ.copy()
    for key in ("SECRET_KEY", "MONGO_URI", "MONGO_DB", "PLANNER_URL"):
        env.pop(key, None)
    env["WEB_PORT"] = "0"

    def compose(*args, capture_output=False, check=True):
        return subprocess.run(
            [*command, *args],
            cwd=root, env=env, text=True, capture_output=capture_output, check=check,
        )

    try:
        compose("up", "--build", "--wait", "--wait-timeout", "120")
        compose("exec", "-T", "web", "flask", "--app", "web_app.app", "import-places")
        address = compose("port", "web", "5000", capture_output=True).stdout.strip()
        base_url = f"http://{address}"
        generate_url = f"{base_url}/api/itineraries/generate"

        options = {
            "time_limit_minutes": 90,
            "budget_cents": 1500,
            "preferred_categories": ["books", "coffee"],
        }
        original = read_json(generate_url, options)["itinerary"]
        check_route(original, 1500)
        updated = read_json(
            generate_url,
            {**options, "budget_cents": 500, "locked_place_id": "bookstore"},
        )
        itinerary = updated["itinerary"]
        check_route(itinerary, 500)
        original_cost = original["total_cost_cents"]
        updated_cost = itinerary["total_cost_cents"]
        check(updated_cost < original_cost, "Replanning did not lower the route cost.")
        print(f"Route cost dropped from ${original_cost / 100:.2f} to ${updated_cost / 100:.2f}.")
        saved = read_json(f"{base_url}/api/itineraries", {"save_token": updated["save_token"]})
        share_path = saved["share_path"]
        check(share_path.startswith("/itineraries/"), "The saved itinerary has no valid share path.")

        env["WEB_PORT"] = address.rsplit(":", 1)[1]
        compose("down")
        compose("up", "--wait", "--wait-timeout", "120")

        reopened = read_json(f"{base_url}/api{share_path}")["itinerary"]
        check(reopened == itinerary, "The saved itinerary changed after container recreation.")
        with urlopen(f"{base_url}{share_path}", timeout=15) as page:
            check(b"Three Lives &amp; Company" in page.read(), "The share page did not render the bookstore.")
        print("Compose smoke test passed: route generated, replanned, saved, and reopened after recreation.")
    except Exception:
        compose("logs", "--no-color", "--tail", "100", check=False)
        raise
    finally:
        compose("down", "--volumes", "--rmi", "local")


if __name__ == "__main__":
    main()
