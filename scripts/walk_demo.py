"""Run Washington Square walking scenarios for the project demo."""

import argparse
import json
import sys
from pathlib import Path

from route_planner.planner import Place, plan_route
from web_app.planner_client import BOBST_LIBRARY
from web_app.storage import MAX_CATALOG_PLACES


DEFAULT_CATALOG = (
    Path(__file__).resolve().parents[1]
    / "web_app"
    / "sample_places.json"
)


def load_catalog(source):
    """Load place data from a JSON file or standard input."""
    if source == "-":
        records = json.load(sys.stdin)
    else:
        records = json.loads(
            Path(source).read_text(encoding="utf-8")
        )

    if not isinstance(records, list) or not 3 <= len(records) <= MAX_CATALOG_PLACES:
        raise ValueError(f"Expected a catalog of 3 to {MAX_CATALOG_PLACES} places.")

    places = []
    names = {}

    for record in records:
        place = Place(
            id=record["id"],
            coordinates=tuple(record["coordinates"]),
            category=record["category"],
            cost_cents=record["cost_cents"],
            visit_minutes=record["visit_minutes"],
        )

        if place.id in names:
            raise ValueError(f"Duplicate place ID: {place.id}")

        places.append(place)
        names[place.id] = record["name"]

    return places, names


def money(cents):
    """Convert cents into a readable dollar amount."""
    return f"${cents / 100:.2f}"


def get_route_ids(route):
    return [stop.place.id for stop in route.stops]


def get_walking_time(route):
    return sum(
        stop.walk_minutes for stop in route.stops
    )


def get_visit_time(route):
    return sum(
        stop.place.visit_minutes for stop in route.stops
    )


def print_heading(title):
    print()
    print("=" * 55)
    print(title)
    print("=" * 55)


def print_catalog_overview(places):
    """Show the available options before planning."""
    print_heading("Washington Square City Walk")

    categories = {}
    free_count = 0

    for place in places:
        category = place.category

        categories[category] = (
            categories.get(category, 0) + 1
        )

        if place.cost_cents == 0:
            free_count += 1

    print(f"Available locations: {len(places)}")
    print(f"Free locations: {free_count}")
    print(f"Paid locations: {len(places) - free_count}")

    print("\nAvailable interests:")

    for category, count in sorted(categories.items()):
        print(f"  {category.title()}: {count}")


def print_stop_details(route, names, locked=None):
    """Display the stops in their planned visiting order."""
    print(f"\nStarting point: {BOBST_LIBRARY['name']}")

    elapsed = 0

    for number, stop in enumerate(route.stops, start=1):
        place = stop.place
        name = names[place.id]

        if place.id == locked:
            name += " [Required stop]"

        elapsed += stop.walk_minutes

        print(f"\n{number}. {name}")
        print(f"   Category: {place.category.title()}")
        print(f"   Walking time: {stop.walk_minutes} min")
        print(f"   Arrival: {elapsed} min after starting")
        print(f"   Visit time: {place.visit_minutes} min")
        print(f"   Estimated cost: {money(place.cost_cents)}")

        elapsed += place.visit_minutes


def print_route_summary(route, minutes, budget):
    """Display time and spending information."""
    walking = get_walking_time(route)
    visiting = get_visit_time(route)

    remaining_time = minutes - route.total_minutes
    remaining_budget = budget - route.total_cost_cents

    print("\nRoute summary")
    print("-" * 35)

    print(f"Number of stops: {len(route.stops)}")
    print(f"Walking time: {walking} min")
    print(f"Visit time: {visiting} min")
    print(f"Total time: {route.total_minutes} min")
    print(f"Time remaining: {remaining_time} min")

    print(f"Total cost: {money(route.total_cost_cents)}")
    print(f"Budget remaining: {money(remaining_budget)}")

    if route.total_minutes:
        percentage = walking / route.total_minutes * 100
        print(f"Time spent walking: {percentage:.1f}%")


def run_scenario(
    title,
    places,
    names,
    minutes,
    budget,
    interests,
    locked=None,
):
    """Generate and display one walking scenario."""
    print_heading(title)

    print(f"Available time: {minutes} minutes")
    print(f"Budget: {money(budget)}")
    print(f"Interests: {', '.join(interests)}")

    if locked:
        print(f"Required stop: {names[locked]}")

    route = plan_route(
        places,
        start=tuple(BOBST_LIBRARY["coordinates"]),
        time_limit_minutes=minutes,
        budget_cents=budget,
        preferred_categories=interests,
        locked_place_id=locked,
    )

    if route is None:
        print("\nNo route fits the current requirements.")
        return None

    print_stop_details(route, names, locked)
    print_route_summary(route, minutes, budget)

    return route


def compare_routes(original, updated, names):
    """Explain what changed after reducing the budget."""
    print_heading("Before and after reducing the budget")

    original_ids = get_route_ids(original)
    updated_ids = get_route_ids(updated)

    removed = [
        place_id
        for place_id in original_ids
        if place_id not in updated_ids
    ]

    added = [
        place_id
        for place_id in updated_ids
        if place_id not in original_ids
    ]

    kept = [
        place_id
        for place_id in updated_ids
        if place_id in original_ids
    ]

    savings = (
        original.total_cost_cents
        - updated.total_cost_cents
    )

    time_difference = (
        updated.total_minutes
        - original.total_minutes
    )

    print(f"Original cost: {money(original.total_cost_cents)}")
    print(f"Updated cost: {money(updated.total_cost_cents)}")
    print(f"Estimated savings: {money(savings)}")

    print(f"\nOriginal time: {original.total_minutes} min")
    print(f"Updated time: {updated.total_minutes} min")
    print(f"Time difference: {time_difference:+d} min")

    for label, ids in (
        ("Stops kept", kept),
        ("Stops removed", removed),
        ("Stops added", added),
    ):
        print(f"\n{label}:")

        if not ids:
            print("  None")

        for place_id in ids:
            print(f"  - {names[place_id]}")

    if "bookstore" in updated_ids:
        print("\nThe required bookstore is still included.")


def run_budget_demo(places, names):
    """Demonstrate the original and reduced budgets."""
    interests = ("books", "coffee")

    original = run_scenario(
        "Scenario 1 - Books and coffee",
        places,
        names,
        minutes=90,
        budget=1500,
        interests=interests,
    )

    if original is None:
        raise ValueError("The original demo route is unavailable.")

    if "bookstore" not in get_route_ids(original):
        raise ValueError("The original route needs the bookstore.")

    updated = run_scenario(
        "Scenario 2 - Lower budget with a required bookstore",
        places,
        names,
        minutes=90,
        budget=500,
        interests=interests,
        locked="bookstore",
    )

    if updated is None:
        raise ValueError("The reduced-budget route is unavailable.")

    compare_routes(original, updated, names)

    return original, updated


def run_extra_scenarios(places, names):
    """Demonstrate other common trip requests."""
    run_scenario(
        "Scenario 3 - Free outdoor walk",
        places,
        names,
        minutes=60,
        budget=0,
        interests=("park", "outdoors"),
    )

    run_scenario(
        "Scenario 4 - Short walk between classes",
        places,
        names,
        minutes=35,
        budget=0,
        interests=("park", "outdoors"),
    )

    run_scenario(
        "Scenario 5 - Not enough time",
        places,
        names,
        minutes=1,
        budget=0,
        interests=("books", "coffee"),
    )


def main():
    parser = argparse.ArgumentParser(
        description="Run Washington Square walking demonstrations."
    )

    parser.add_argument(
        "--catalog",
        default=str(DEFAULT_CATALOG),
        help="Catalog path or '-' for standard input.",
    )

    parser.add_argument(
        "--all",
        action="store_true",
        help="Run the additional walking scenarios.",
    )

    args = parser.parse_args()

    try:
        places, names = load_catalog(args.catalog)

        print_catalog_overview(places)
        run_budget_demo(places, names)

        if args.all:
            run_extra_scenarios(places, names)

    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Demo error: {error}", file=sys.stderr)
        return 1

    print_heading("Demo completed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
