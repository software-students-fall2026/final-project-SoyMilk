"""Tests for the place catalog command line tool."""

import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from web_app.check_places import (
    load_catalog,
    main,
    print_issues,
    print_places,
    print_summary,
)
from web_app.catalog_review import get_catalog_summary


class CheckPlacesTests(unittest.TestCase):

    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "places.json"

        self.places = [
            {
                "id": "arch",
                "name": "Washington Square Arch",
                "category": "park",
                "coordinates": [40.73124, -73.99710],
                "cost_cents": 0,
                "visit_minutes": 8,
            },
            {
                "id": "books",
                "name": "Bookstore",
                "category": "books",
                "coordinates": [40.73436, -74.00153],
                "cost_cents": 0,
                "visit_minutes": 20,
            },
            {
                "id": "cafe",
                "name": "Coffee Shop",
                "category": "coffee",
                "coordinates": [40.73032, -74.00036],
                "cost_cents": 600,
                "visit_minutes": 15,
            },
            {
                "id": "garden",
                "name": "Market Garden",
                "category": "outdoors",
                "coordinates": [40.73443, -73.99950],
                "cost_cents": 0,
                "visit_minutes": 5,
            },
        ]

        self.write_catalog(self.places)

    def write_catalog(self, records):
        self.path.write_text(
            json.dumps(records),
            encoding="utf-8",
        )

    def run_command(self, *args):
        output = io.StringIO()

        with patch("sys.argv", ["check_places", *args]):
            with redirect_stdout(output):
                result = main()

        return result, output.getvalue()

    def test_load_valid_catalog(self):
        result = load_catalog(self.path)
        self.assertEqual(result, self.places)

    def test_missing_catalog_file(self):
        missing = Path(self.directory.name) / "missing.json"

        with self.assertRaises(FileNotFoundError):
            load_catalog(missing)

    def test_invalid_json_file(self):
        self.path.write_text("{broken", encoding="utf-8")

        with self.assertRaises(json.JSONDecodeError):
            load_catalog(self.path)

    def test_catalog_must_be_a_list(self):
        self.write_catalog({"places": self.places})

        with self.assertRaisesRegex(ValueError, "must be a list"):
            load_catalog(self.path)

    def test_catalog_too_small(self):
        self.write_catalog(self.places[:2])

        with self.assertRaisesRegex(ValueError, "3 to 48"):
            load_catalog(self.path)

    def test_catalog_too_large(self):
        self.write_catalog([self.places[0]] * 49)

        with self.assertRaisesRegex(ValueError, "3 to 48"):
            load_catalog(self.path)

    def test_duplicate_ids(self):
        self.places[1]["id"] = "arch"
        self.write_catalog(self.places)

        with self.assertRaisesRegex(ValueError, "Duplicate"):
            load_catalog(self.path)

    def test_negative_cost(self):
        self.places[2]["cost_cents"] = -100
        self.write_catalog(self.places)

        with self.assertRaises(ValueError):
            load_catalog(self.path)

    def test_missing_place_name(self):
        del self.places[0]["name"]
        self.write_catalog(self.places)

        with self.assertRaises(ValueError):
            load_catalog(self.path)

    def test_summary_output(self):
        summary = get_catalog_summary(self.places)
        output = io.StringIO()

        with redirect_stdout(output):
            print_summary(summary)

        result = output.getvalue()

        self.assertIn("Total places: 4", result)
        self.assertIn("Free places: 3", result)
        self.assertIn("Paid places: 1", result)
        self.assertIn("Average cost: $1.50", result)
        self.assertIn("Average visit time: 12.0", result)

    def test_place_details_output(self):
        output = io.StringIO()

        with redirect_stdout(output):
            print_places(self.places)

        result = output.getvalue()

        self.assertIn("Washington Square Arch", result)
        self.assertIn("Coffee Shop", result)
        self.assertIn("$6.00", result)
        self.assertIn("15 minutes", result)

    def test_no_issues_output(self):
        output = io.StringIO()

        with redirect_stdout(output):
            print_issues([])

        self.assertIn("All catalog checks passed", output.getvalue())

    def test_multiple_issues_output(self):
        output = io.StringIO()
        issues = ["Duplicate name", "Invalid location"]

        with redirect_stdout(output):
            print_issues(issues)

        result = output.getvalue()

        self.assertIn("Found 2 issue(s)", result)
        self.assertIn("1. Duplicate name", result)
        self.assertIn("2. Invalid location", result)

    def test_command_with_valid_file(self):
        code, output = self.run_command(str(self.path))

        self.assertEqual(code, 0)
        self.assertIn("All catalog checks passed", output)
        self.assertNotIn("Place details", output)

    def test_command_with_details(self):
        code, output = self.run_command(str(self.path), "--details")

        self.assertEqual(code, 0)
        self.assertIn("Place details", output)
        self.assertIn("Bookstore", output)

    def test_command_with_missing_file(self):
        missing = Path(self.directory.name) / "missing.json"
        code, output = self.run_command(str(missing))

        self.assertEqual(code, 1)
        self.assertIn("Error:", output)

    def test_command_reports_invalid_location(self):
        self.places[0]["coordinates"] = [40.7580, -73.9855]
        self.write_catalog(self.places)

        code, output = self.run_command(str(self.path))

        self.assertEqual(code, 1)
        self.assertIn("meters from the park", output)

    def test_command_with_default_catalog(self):
        code, output = self.run_command()

        self.assertEqual(code, 0)
        self.assertIn("Washington Square City Walk", output)


if __name__ == "__main__":
    unittest.main()
