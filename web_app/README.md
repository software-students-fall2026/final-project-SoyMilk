# Washington Square City Walk web backend

Run commands from the repository root in a Python 3.10+ environment with MongoDB available.

~~~sh
python -m pip install -r web_app/requirements.txt
python -m flask --app web_app.app import-places
~~~

The importer uses the sample catalog by default. Pass a path to import your own JSON file. The file must contain 3–20 places, each with a unique string `id`, a `name`, a `category`, `coordinates` in latitude/longitude order, and nonnegative integer `cost_cents` and `visit_minutes`. Each successful import replaces the whole catalog for the configured database. The bundled places and estimates are for testing.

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
