"""HTTP client for the separate route-planning service."""

import requests

WASHINGTON_SQUARE = [40.7308, -73.9973]
BOBST_LIBRARY = {
    "name": "Bobst Library",
    "coordinates": [40.72943, -73.99722],
    "directions_origin": "Bobst Library, 70 Washington Square South, New York, NY 10012",
}


class PlannerUnavailable(Exception):
    """The planner could not return a usable response."""


def _estimate(value):
    if type(value) is not int or not 0 <= value <= 2**63 - 1:
        raise ValueError("Planner estimates must be nonnegative BSON integers.")
    return value


def request_itinerary(planner_url, places, options):
    places_by_id = {place["id"]: place for place in places}
    categories = {place["category"] for place in places}
    payload = {
        "start": BOBST_LIBRARY["coordinates"],
        **options,
        "preferred_categories": sorted(categories.intersection(options["preferred_categories"])),
        "places": [
            {key: value for key, value in place.items() if key != "name"}
            for place in places
        ],
    }
    try:
        response = requests.post(
            f"{planner_url.rstrip('/')}/plan", json=payload, timeout=5, allow_redirects=False
        )
    except requests.RequestException as error:
        raise PlannerUnavailable from error

    if response.status_code == 422:
        return None
    if response.status_code != 200:
        raise PlannerUnavailable

    try:
        result = response.json()
        stops = [
            {
                "place": places_by_id[stop["place"]["id"]],
                "walk_minutes": _estimate(stop["walk_minutes"]),
            }
            for stop in result["stops"]
        ]
        stop_ids = {stop["place"]["id"] for stop in stops}
        if len(stops) not in (3, 4) or len(stop_ids) != len(stops):
            raise ValueError("Planner stops must contain three or four distinct places.")
        locked_place_id = options.get("locked_place_id")
        if locked_place_id is not None and locked_place_id not in stop_ids:
            raise ValueError("Planner stops must include the required place.")
        return {
            "start": BOBST_LIBRARY,
            "stops": stops,
            "total_minutes": _estimate(result["total_minutes"]),
            "total_cost_cents": _estimate(result["total_cost_cents"]),
        }
    except (KeyError, TypeError, ValueError) as error:
        raise PlannerUnavailable from error
