"""MongoDB storage for the Washington Square place catalog."""

import json

CATALOG_ID = "washington-square"
# Keep this in step with the separate planner service's request limit.
MAX_CATALOG_PLACES = 48
MAX_PLACE_BYTES = 1024
MAX_ESTIMATE = 2**31 - 1


def _place_record(data):
    if not isinstance(data, dict):
        raise ValueError("Each place must be an object.")
    for field in ("id", "name", "category"):
        value = data.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Each place needs a nonempty {field}.")
    for field in ("cost_cents", "visit_minutes"):
        value = data.get(field)
        if type(value) is not int or not 0 <= value <= MAX_ESTIMATE:
            raise ValueError(f"{field} must be a nonnegative 32-bit integer.")

    coordinates = data.get("coordinates")
    if (
        not isinstance(coordinates, list)
        or len(coordinates) != 2
        or any(type(value) not in (int, float) for value in coordinates)
        or not -90 <= coordinates[0] <= 90
        or not -180 <= coordinates[1] <= 180
    ):
        raise ValueError("coordinates must contain a valid latitude and longitude.")

    place = {
        "id": data["id"].strip(),
        "name": data["name"].strip(),
        "category": data["category"].strip(),
        "coordinates": coordinates,
        "cost_cents": data["cost_cents"],
        "visit_minutes": data["visit_minutes"],
    }
    for field in ("id", "name", "category"):
        place[field].encode("utf-8")
    # Leave room for the rest of the catalog in requests to the planner.
    if len(json.dumps(place, ensure_ascii=True)) > MAX_PLACE_BYTES:
        raise ValueError("Each place must fit within 1 KiB of JSON.")
    return place


def replace_places(database, records):
    """Validate the full catalog before replacing the previous one in one write."""
    if not isinstance(records, list) or not 3 <= len(records) <= MAX_CATALOG_PLACES:
        raise ValueError(f"The catalog must be a list of 3 to {MAX_CATALOG_PLACES} places.")
    places = [_place_record(record) for record in records]
    if len({place["id"] for place in places}) != len(places):
        raise ValueError("Place IDs must be unique.")

    database.place_catalogs.replace_one(
        {"_id": CATALOG_ID}, {"_id": CATALOG_ID, "places": places}, upsert=True
    )
    return len(places)


def get_places(database):
    catalog = database.place_catalogs.find_one({"_id": CATALOG_ID})
    return catalog["places"] if catalog else []


def save_itinerary(database, share_id, itinerary):
    """Keep the original snapshot even when the request is retried."""
    result = database.itineraries.update_one(
        {"_id": share_id}, {"$setOnInsert": {"itinerary": itinerary}}, upsert=True
    )
    return result.upserted_id is not None


def get_itinerary(database, share_id):
    saved = database.itineraries.find_one({"_id": share_id}, {"itinerary": 1})
    return saved["itinerary"] if saved else None
