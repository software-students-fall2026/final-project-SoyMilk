import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from mongomock import MongoClient

from web_app.app import create_app
from web_app.storage import get_places, replace_places


class PlaceCatalogTests(unittest.TestCase):
    def setUp(self):
        self.database = MongoClient().soymilk
        app = create_app({"TESTING": True, "SECRET_KEY": "test-only"}, self.database)
        self.cli = app.test_cli_runner()
        self.app = app

    def test_imports_the_bundled_sample_and_can_rerun_the_import(self):
        self.assertEqual(get_places(self.database), [])
        for _ in range(2):
            result = self.cli.invoke(args=["import-places"])
            self.assertEqual(result.exit_code, 0, result.output)
            self.assertIn("5 places", result.output)
        places = get_places(self.database)
        self.assertEqual(len(places), 5)
        self.assertIn("bookstore", [place["id"] for place in places])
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
            [first, *places],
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
