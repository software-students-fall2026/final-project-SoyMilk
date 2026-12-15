"""Command line tool for reviewing the walking tour catalog."""

import argparse
import json
from pathlib import Path

from web_app.catalog_review import (
    get_catalog_summary,
    review_places,
)
from web_app.storage import MAX_CATALOG_PLACES, _place_record


DEFAULT_CATALOG = Path(__file__).with_name("sample_places.json")


def load_catalog(file_path):
    """Read and validate place records from a JSON file."""
    with open(file_path, encoding="utf-8") as file:
        records = json.load(file)

    if not isinstance(records, list):
        raise ValueError("The catalog must be a list.")

    if not 3 <= len(records) <= MAX_CATALOG_PLACES:
        raise ValueError(f"The catalog must contain 3 to {MAX_CATALOG_PLACES} places.")

    places = [_place_record(record) for record in records]

    place_ids = [place["id"] for place in places]

    if len(place_ids) != len(set(place_ids)):
        raise ValueError("Duplicate place IDs found.")

    return places


def print_summary(summary):
    """Display basic statistics about the catalog."""
    print("\nWashington Square City Walk")
    print("-" * 35)

    print(f"Total places: {summary['total_places']}")
    print(f"Free places: {summary['free_places']}")
    print(f"Paid places: {summary['paid_places']}")

    average_cost = summary["average_cost_cents"] / 100
    average_time = summary["average_visit_minutes"]

    print(f"Average cost: ${average_cost:.2f}")
    print(f"Average visit time: {average_time} minutes")

    print("\nPlaces by category:")

    for category, count in sorted(summary["categories"].items()):
        print(f"  {category.title()}: {count}")


def print_places(places):
    """Display individual place estimates."""
    print("\nPlace details")
    print("-" * 35)

    for number, place in enumerate(places, start=1):
        name = place["name"]
        category = place["category"]
        cost = place["cost_cents"] / 100
        minutes = place["visit_minutes"]

        print(f"{number}. {name}")
        print(f"   Category: {category}")
        print(f"   Estimated cost: ${cost:.2f}")
        print(f"   Visit time: {minutes} minutes")


def print_issues(issues):
    """Show any problems found during the review."""
    print("\nValidation results")
    print("-" * 35)

    if not issues:
        print("All catalog checks passed.")
        return

    print(f"Found {len(issues)} issue(s):")

    for number, issue in enumerate(issues, start=1):
        print(f"{number}. {issue}")


def main():
    parser = argparse.ArgumentParser(
        description="Review the Washington Square place catalog."
    )

    parser.add_argument(
        "file",
        nargs="?",
        type=Path,
        default=DEFAULT_CATALOG,
        help="Path to a place catalog JSON file.",
    )

    parser.add_argument(
        "--details",
        action="store_true",
        help="Display information about each place.",
    )

    args = parser.parse_args()

    try:
        places = load_catalog(args.file)
    except (OSError, ValueError) as error:
        print(f"Error: {error}")
        return 1

    summary = get_catalog_summary(places)
    issues = review_places(places)

    print_summary(summary)

    if args.details:
        print_places(places)

    print_issues(issues)

    return 1 if issues else 0


if __name__ == "__main__":
    raise SystemExit(main())
