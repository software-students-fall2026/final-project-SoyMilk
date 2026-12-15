"""Check the Washington Square place catalog before importing it."""

from collections import Counter
from math import asin, cos, radians, sin, sqrt

from web_app.planner_client import WASHINGTON_SQUARE


REQUIRED_CATEGORIES = {"books", "coffee", "park", "outdoors"}
VALID_CATEGORIES = REQUIRED_CATEGORIES | {"food", "grocery", "convenience", "culture"}
# A straight-line sanity check; added catalog entries are screened by walking route.
MAX_DISTANCE_METERS = 2250
EARTH_RADIUS = 6371000


def distance_from_park(coordinates):
    """Calculate the distance from Washington Square Park in meters."""
    start_lat, start_lon = WASHINGTON_SQUARE
    end_lat, end_lon = coordinates

    lat_diff = radians(end_lat - start_lat)
    lon_diff = radians(end_lon - start_lon)

    start_lat = radians(start_lat)
    end_lat = radians(end_lat)

    value = (
        sin(lat_diff / 2) ** 2
        + cos(start_lat) * cos(end_lat) * sin(lon_diff / 2) ** 2
    )

    distance = 2 * EARTH_RADIUS * asin(sqrt(min(1, value)))
    return round(distance)


def check_duplicate_names(places):
    """Find repeated place names, ignoring case and extra spaces."""
    seen = {}
    issues = []

    for place in places:
        name = " ".join(place["name"].lower().split())

        if name in seen:
            issues.append(
                f"{place['id']} has the same name as {seen[name]}."
            )
        else:
            seen[name] = place["id"]

    return issues


def check_duplicate_coordinates(places):
    """Find places that use the same map location."""
    locations = {}
    issues = []

    for place in places:
        coordinates = tuple(place["coordinates"])

        if coordinates in locations:
            other = locations[coordinates]
            issues.append(
                f"{place['id']} shares coordinates with {other}."
            )
        else:
            locations[coordinates] = place["id"]

    return issues


def check_categories(places):
    """Make sure the catalog matches the available interests."""
    categories = set()
    issues = []

    for place in places:
        category = place["category"]
        categories.add(category)

        if category not in VALID_CATEGORIES:
            issues.append(
                f"{place['id']} has an unknown category: {category}."
            )

    missing = REQUIRED_CATEGORIES - categories

    for category in sorted(missing):
        issues.append(f"No places found for {category}.")

    return issues


def check_distances(places):
    """Flag locations outside the walking area."""
    issues = []

    for place in places:
        distance = distance_from_park(place["coordinates"])

        if distance > MAX_DISTANCE_METERS:
            issues.append(
                f"{place['name']} is {distance} meters from the park."
            )

    return issues


def check_visit_times(places):
    """Check whether each stop has a usable visit time."""
    issues = []

    for place in places:
        minutes = place["visit_minutes"]

        if minutes <= 0:
            issues.append(
                f"{place['name']} needs a positive visit time."
            )

    return issues


def get_catalog_summary(places):
    """Summarize the available stops and their estimated costs."""
    categories = Counter()
    free_places = 0
    paid_places = 0
    total_cost = 0
    total_minutes = 0

    for place in places:
        categories[place["category"]] += 1
        total_cost += place["cost_cents"]
        total_minutes += place["visit_minutes"]

        if place["cost_cents"] == 0:
            free_places += 1
        else:
            paid_places += 1

    count = len(places)

    return {
        "total_places": count,
        "free_places": free_places,
        "paid_places": paid_places,
        "categories": dict(categories),
        "average_cost_cents": round(total_cost / count) if count else 0,
        "average_visit_minutes": (
            round(total_minutes / count, 1) if count else 0
        ),
    }


def review_places(places):
    """Run all checks on a catalog after basic input validation."""
    issues = []

    issues.extend(check_duplicate_names(places))
    issues.extend(check_duplicate_coordinates(places))
    issues.extend(check_categories(places))
    issues.extend(check_distances(places))
    issues.extend(check_visit_times(places))

    return issues
