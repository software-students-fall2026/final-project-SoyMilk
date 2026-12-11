"""Choose a walk from a small, curated list of places."""

from collections.abc import Iterable
from dataclasses import dataclass
from itertools import combinations, pairwise, permutations
from math import asin, ceil, cos, radians, sin, sqrt

Coordinate = tuple[float, float]
EARTH_RADIUS_METERS = 6_371_000
WALKING_METERS_PER_MINUTE = 80


@dataclass(frozen=True)
class Place:
    id: str
    coordinates: Coordinate
    category: str
    cost_cents: int
    visit_minutes: int


@dataclass(frozen=True)
class RouteStop:
    place: Place
    walk_minutes: int


@dataclass(frozen=True)
class Itinerary:
    stops: tuple[RouteStop, ...]
    total_minutes: int
    total_cost_cents: int


def _estimate_walk(origin: Coordinate, destination: Coordinate) -> int:
    """Estimate minutes from straight-line distance at a fixed walking pace."""
    latitude, longitude = map(radians, origin)
    next_latitude, next_longitude = map(radians, destination)
    half_latitude = (next_latitude - latitude) / 2
    half_longitude = (next_longitude - longitude) / 2
    haversine = sin(half_latitude) ** 2 + (
        cos(latitude) * cos(next_latitude) * sin(half_longitude) ** 2
    )
    meters = 2 * EARTH_RADIUS_METERS * asin(sqrt(min(1.0, haversine)))
    return ceil(meters / WALKING_METERS_PER_MINUTE)


def plan_route(
    places: Iterable[Place],
    *,
    start: Coordinate,
    time_limit_minutes: int,
    budget_cents: int,
    preferred_categories: Iterable[str] = (),
) -> Itinerary | None:
    """Return a three- or four-stop walk, or None if none fits the limits.

    Time includes walking from the start and visits through the last stop.
    Distances are estimates, and the walk ends at the last stop.
    """
    if time_limit_minutes < 0 or budget_cents < 0:
        raise ValueError("Time and budget limits must be nonnegative.")

    places_by_id = sorted(places, key=lambda place: place.id)
    if len({place.id for place in places_by_id}) != len(places_by_id):
        raise ValueError("Place IDs must be unique.")
    if any(place.visit_minutes < 0 or place.cost_cents < 0 for place in places_by_id):
        raise ValueError("Place costs and visit times must be nonnegative.")

    preferences = set(preferred_categories)
    coordinates = {start, *(place.coordinates for place in places_by_id)}
    walk_times = {
        (origin, destination): _estimate_walk(origin, destination)
        for origin in coordinates
        for destination in coordinates
    }
    best_route = None
    best_score = None

    for stop_count in (3, 4):
        for group in combinations(places_by_id, stop_count):
            cost_cents = sum(place.cost_cents for place in group)
            visit_minutes = sum(place.visit_minutes for place in group)
            if cost_cents > budget_cents or visit_minutes > time_limit_minutes:
                continue

            matches = [place.category for place in group if place.category in preferences]
            interest_score = (len(set(matches)), len(matches))
            for order in permutations(group):
                points = (start, *(place.coordinates for place in order))
                legs = tuple(walk_times[pair] for pair in pairwise(points))
                walking_minutes = sum(legs)
                total_minutes = visit_minutes + walking_minutes
                if total_minutes > time_limit_minutes:
                    continue

                score = (*interest_score, stop_count, -walking_minutes, -cost_cents)
                if best_score is None or score > best_score:
                    stops = tuple(
                        RouteStop(place, minutes) for place, minutes in zip(order, legs)
                    )
                    best_route = Itinerary(stops, total_minutes, cost_cents)
                    best_score = score

    return best_route
