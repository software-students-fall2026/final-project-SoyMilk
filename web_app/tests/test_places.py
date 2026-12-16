import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from mongomock import MongoClient
from pymongo.errors import ConnectionFailure

from web_app.app import SAMPLE_PLACES, create_app
from web_app.storage import MAX_CATALOG_PLACES, get_places, replace_places


class PlaceCatalogTests(unittest.TestCase):
    def setUp(self):
        self.database = MongoClient().soymilk
        app = create_app({"TESTING": True, "SECRET_KEY": "test-only"}, self.database)
        self.cli = app.test_cli_runner()
        self.app = app

    def test_imports_the_bundled_sample_and_can_rerun_the_import(self):
        self.assertEqual(get_places(self.database), [])
        expected = json.loads(SAMPLE_PLACES.read_text(encoding="utf-8"))
        self.assertGreater(len(expected), 20)
        self.assertLessEqual(len(expected), MAX_CATALOG_PLACES)
        for _ in range(2):
            result = self.cli.invoke(args=["import-places"])
            self.assertEqual(result.exit_code, 0, result.output)
            self.assertIn(f"Imported {len(expected)} places.", result.output)
        places = get_places(self.database)
        self.assertEqual(places, expected)
        self.assertIn("bookstore", [place["id"] for place in places])
        self.assertTrue({"food", "grocery", "convenience", "culture"}.issubset(
            place["category"] for place in places
        ))
        self.assertEqual(self.app.test_client().get("/health").json, {"status": "ok"})

    def test_custom_import_replaces_the_sample_catalog(self):
        self.cli.invoke(args=["import-places"])
        places = get_places(self.database)[1:]
        with TemporaryDirectory() as directory:
            source = Path(directory) / "places.json"
            source.write_text(json.dumps(places), encoding="utf-8")
            result = self.cli.invoke(args=["import-places", str(source)])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(get_places(self.database), places)

    def test_rejects_invalid_catalogs_before_replacing_data(self):
        self.cli.invoke(args=["import-places"])
        places = get_places(self.database)
        first = places[0]
        cases = [
            {},
            [],
            places * 5,
            [first, first, *places[2:]],
            [None, *places[1:]],
            [{**first, "name": " "}, *places[1:]],
            [{**first, "coordinates": [91, 0]}, *places[1:]],
            [{**first, "coordinates": [True, 0]}, *places[1:]],
            [{**first, "visit_minutes": True}, *places[1:]],
            [{**first, "cost_cents": -1}, *places[1:]],
            [{**first, "cost_cents": 2**63}, *places[1:]],
            [{**first, "visit_minutes": 2**62}, *places[1:]],
            [{**first, "name": "x" * 2000}, *places[1:]],
            [{**first, "name": "\ud800"}, *places[1:]],
        ]
        for invalid in cases:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                replace_places(self.database, invalid)
        self.assertEqual(get_places(self.database), places)

    def test_invalid_json_is_reported_by_the_cli(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "broken.json"
            source.write_text("{", encoding="utf-8")
            result = self.cli.invoke(args=["import-places", str(source)])
        self.assertNotEqual(result.exit_code, 0)
        self.assertIn("Error:", result.output)
        self.assertEqual(get_places(self.database), [])


class PlaceListTests(unittest.TestCase):
    def setUp(self):
        self.database = MongoClient().soymilk
        app = create_app({"TESTING": True, "SECRET_KEY": "test-only"}, self.database)
        self.client = app.test_client()
        place = {
            "id": "arch",
            "name": "Washington Square Arch",
            "category": "park",
            "coordinates": [40.73123, -73.99709],
            "cost_cents": 0,
            "visit_minutes": 8,
        }
        self.catalog = [
            place,
            {**place, "id": "garden", "name": "Garden"},
            {**place, "id": "books", "name": "Bookstore", "category": "books"},
        ]

    def test_lists_places_in_catalog_order_with_unique_sorted_categories(self):
        replace_places(self.database, self.catalog)

        response = self.client.get("/api/places")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json(),
            {
                "start": [40.72943, -73.99722],
                "places": self.catalog,
                "categories": ["books", "park"],
            },
        )

    def test_lists_current_places_after_a_catalog_replacement(self):
        replace_places(self.database, self.catalog)
        self.assertEqual(self.client.get("/api/places").get_json()["places"], self.catalog)
        updated = [
            {**self.catalog[2], "id": "cafe", "name": "Café", "category": "coffee"},
            *self.catalog[:2],
        ]
        replace_places(self.database, updated)

        response = self.client.get("/api/places")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["places"], updated)
        self.assertEqual(response.get_json()["categories"], ["coffee", "park"])

    def test_reports_that_the_catalog_needs_to_be_imported(self):
        response = self.client.get("/api/places")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.get_json(), {"error": "The place catalog has not been imported."}
        )

    def test_reports_an_unavailable_catalog_database(self):
        with patch("web_app.app.get_places", side_effect=ConnectionFailure):
            response = self.client.get("/api/places")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.get_json(), {"error": "The database is unavailable."})
