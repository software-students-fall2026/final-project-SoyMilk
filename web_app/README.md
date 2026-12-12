# Washington Square City Walk web backend

Run commands from the repository root in a Python 3.10+ environment with MongoDB available.

~~~sh
python -m pip install -r web_app/requirements.txt
export SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(32))')"
python -m flask --app web_app.app import-places
~~~

Keep the same `SECRET_KEY` for every instance of the web backend so they can accept the same save tokens.
For local development, run the import and start the web backend from the shell where you set it.

The importer uses the sample catalog by default. Pass a path to import your own JSON file. The file must contain 3–20 places, each with a unique string `id`, a `name`, a `category`, `coordinates` in latitude/longitude order, and nonnegative 32-bit integer `cost_cents` and `visit_minutes`. Keep each place within 1 KiB of JSON so the complete catalog can fit in a planner request. Each successful import replaces the whole catalog for the configured database. The bundled places and estimates are for testing.

Set `MONGO_URI` and `MONGO_DB` to override `mongodb://127.0.0.1:27017` and `soymilk`.

~~~sh
python -m pip install -r web_app/requirements-dev.txt
python -m coverage run --source=web_app --omit='*/tests/*' -m unittest discover -s web_app/tests
python -m coverage report --fail-under=80
~~~

## Generate a route

Start the route planner in one terminal and the web backend in another.

~~~sh
python -m pip install -r route_planner/requirements.txt
python -m flask --app route_planner.app run --port 5001
~~~

~~~sh
python -m flask --app web_app.app run --port 5000
~~~

The web backend calls the planner at `http://127.0.0.1:5001` by default. Set `PLANNER_URL` to change the service URL. `GET /health` checks that the web process is running.

~~~sh
curl -sS http://127.0.0.1:5000/api/itineraries/generate \
  -H 'Content-Type: application/json' \
  -d '{"time_limit_minutes":90,"budget_cents":1500,"preferred_categories":["books","coffee"]}'
~~~

The response contains an `itinerary` with ordered stops, names, coordinates, walk and visit times, and estimated costs. A `422` means no route fits. A `502` means the planner is unavailable, and a `503` indicates a missing catalog or unavailable database.

To keep a must-visit stop when replanning, send its exact catalog ID as `locked_place_id` with the new time or budget. Pass `null` or omit the field to plan without a required stop. An unknown ID returns `400`, and a known stop that cannot fit within the limits returns `422`.

## Save and reopen a route

Copy the `save_token` from the generate response. It is valid for one hour.

~~~sh
curl -i http://127.0.0.1:5000/api/itineraries \
  -H 'Content-Type: application/json' \
  -d '{"save_token":"PASTE_TOKEN_HERE"}'
~~~

The first save returns `201` and a `share_path` such as `/itineraries/<uuid>`. Repeating that save with the same token returns `200` and the same path. Build the full share URL by resolving the path against the web app's origin. Open it in any browser to see the saved route, or request `GET /api/itineraries/<uuid>` for its JSON. The saved route includes the full itinerary snapshot so it can be reopened even if the place catalog changes.
