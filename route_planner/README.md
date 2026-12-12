# Route planner API

Run these commands from the repository root in a Python environment.

```sh
python -m pip install -r route_planner/requirements.txt
python -m flask --app route_planner.app run --port 5001
```

`GET /health` returns `{"status": "ok"}`. Send `POST /plan` a JSON object with the fields below.

| Field | Format |
| --- | --- |
| `start` | `[latitude, longitude]` |
| `time_limit_minutes`, `budget_cents` | Nonnegative integers |
| `preferred_categories` | Optional list of category strings |
| `locked_place_id` | Optional exact ID of a required stop from `places`, or `null` to plan without a required stop |
| `places` | Up to 20 objects, each with `id`, `category`, `coordinates`, `cost_cents`, and `visit_minutes` |

Each place uses the same coordinate order as `start`. Use unique place IDs and nonnegative integer costs and visit times.

The response contains `stops` in walking order, with `place` and `walk_minutes` for each stop, plus `total_minutes` and `total_cost_cents`. Errors carry an `error` string. The status is `400` for invalid input, `413` above 64 KiB, or `422` when no itinerary fits.

A required stop still counts toward the budget and time limits. An unknown ID returns `400`. If no route can include a known required stop within the limits, the endpoint returns `422`.

Run `python -m unittest discover` to test the planner and API.
