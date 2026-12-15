"""HTTP entry point for the route planner."""

from dataclasses import asdict

from flask import Flask, jsonify, request

from route_planner.planner import Coordinate, Place, plan_route

MAX_PLACES = 48
PLAN_FIELDS = {
    "start",
    "time_limit_minutes",
    "budget_cents",
    "places",
    "preferred_categories",
    "locked_place_id",
}

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 128 * 1024


def _coordinates(value: object) -> Coordinate:
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError("Coordinates must be a latitude and longitude pair.")
    latitude, longitude = value
    if (
        type(latitude) not in (int, float)
        or type(longitude) not in (int, float)
        or not -90 <= latitude <= 90
        or not -180 <= longitude <= 180
    ):
        raise ValueError("Coordinates are out of range or not numeric.")
    return latitude, longitude


def _nonnegative_int(value: object, field: str) -> int:
    if type(value) is not int or value < 0:
        raise ValueError(f"{field} must be a nonnegative integer.")
    return value


def _place(value: object) -> Place:
    if not isinstance(value, dict):
        raise ValueError("Each place must be a JSON object.")
    place_id, category = value.get("id"), value.get("category")
    if not all(isinstance(item, str) and item.strip() for item in (place_id, category)):
        raise ValueError("Each place needs a nonempty id and category.")
    return Place(
        id=place_id,
        coordinates=_coordinates(value.get("coordinates")),
        category=category,
        cost_cents=_nonnegative_int(value.get("cost_cents"), "cost_cents"),
        visit_minutes=_nonnegative_int(value.get("visit_minutes"), "visit_minutes"),
    )


@app.get("/health")
def health():
    return {"status": "ok"}


@app.errorhandler(413)
def payload_too_large(_error):
    return {"error": "Request body exceeds 128 KiB."}, 413


@app.post("/plan")
def plan():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return {"error": "Expected a JSON object."}, 400
    if data.keys() - PLAN_FIELDS:
        return {"error": "Request contains an unsupported field."}, 400

    places = data.get("places")
    if not isinstance(places, list) or len(places) > MAX_PLACES:
        return {"error": f"places must be a list of at most {MAX_PLACES} places."}, 400
    categories = data.get("preferred_categories", [])
    if not isinstance(categories, list) or not all(
        isinstance(category, str) and category.strip() for category in categories
    ):
        return {"error": "preferred_categories must be a list of nonempty strings."}, 400
    locked_place_id = data.get("locked_place_id")
    if locked_place_id is not None and (
        not isinstance(locked_place_id, str) or not locked_place_id.strip()
    ):
        return {"error": "locked_place_id must be a nonempty string or null."}, 400

    try:
        itinerary = plan_route(
            [_place(place) for place in places],
            start=_coordinates(data.get("start")),
            time_limit_minutes=_nonnegative_int(
                data.get("time_limit_minutes"), "time_limit_minutes"
            ),
            budget_cents=_nonnegative_int(data.get("budget_cents"), "budget_cents"),
            preferred_categories=categories,
            locked_place_id=locked_place_id,
        )
    except ValueError as error:
        return {"error": str(error)}, 400

    if itinerary is None:
        if locked_place_id is not None:
            return {
                "error": "No route can include the required stop within the limits."
            }, 422
        return {"error": "No route fits the time and budget limits."}, 422
    return jsonify(asdict(itinerary))
