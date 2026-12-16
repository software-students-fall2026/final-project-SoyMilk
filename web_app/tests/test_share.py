import json
import re
import unittest
from urllib.parse import unquote
from unittest.mock import patch
from uuid import uuid4

from itsdangerous import URLSafeTimedSerializer
from markupsafe import escape
from mongomock import MongoClient

from web_app.app import create_app
from web_app.storage import get_places, replace_places

CONFIG = {"TESTING": True, "SECRET_KEY": "test-only"}
SAVE_URL = "/api/itineraries"


class ShareItineraryTests(unittest.TestCase):
    def setUp(self):
        self.database = MongoClient().soymilk
        self.app = create_app(CONFIG, self.database)
        self.client = self.app.test_client()
        result = self.app.test_cli_runner().invoke(args=["import-places"])
        self.assertEqual(result.exit_code, 0, result.output)

    def test_homepage_links_sharing_to_the_save_endpoint(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn(f'data-save-url="{SAVE_URL}"', response.text)
        self.assertIn('id="share-details" hidden', response.text)

    def generate(self):
        places = get_places(self.database)
        places[0]["name"] = "Arch & Fountain"
        places[1]["cost_cents"] = 200
        places[2]["visit_minutes"] = 15
        itinerary = {
            "stops": [
                {"place": place, "walk_minutes": 2} for place in reversed(places[:3])
            ],
            "total_minutes": 49,
            "total_cost_cents": 950,
        }
        with patch("web_app.app.request_itinerary", return_value=itinerary):
            response = self.client.post(
                "/api/itineraries/generate", json={"time_limit_minutes": 90, "budget_cents": 1500}
            )
        self.assertEqual(response.status_code, 200, response.json)
        return response.json

    def test_saved_route_reopens_in_another_app_after_the_catalog_changes(self):
        generated = self.generate()
        saved = self.client.post(SAVE_URL, json={"save_token": generated["save_token"]})
        self.assertEqual(saved.status_code, 201, saved.json)
        share_path = saved.json["share_path"]
        self.assertEqual(saved.headers["Location"], share_path)
        self.assertEqual(self.database.itineraries.count_documents({}), 1)

        updated_places = get_places(self.database)
        updated_places[0]["name"] = "Changed name in catalog"
        replace_places(self.database, updated_places)
        other_client = create_app(CONFIG, self.database).test_client()
        response = other_client.get("/api" + share_path)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["itinerary"], generated["itinerary"])

        page = other_client.get(share_path)
        self.assertEqual(page.status_code, 200)
        self.assertIn("49 minutes", page.text)
        self.assertIn("$9.50", page.text)
        names = [
            str(escape(stop["place"]["name"]))
            for stop in generated["itinerary"]["stops"]
        ]
        self.assertIn("Arch &amp; Fountain", names)
        self.assertEqual(sorted(names, key=page.text.index), names)
        self.assertNotIn("Changed name in catalog", page.text)

    def test_saved_download_preserves_the_snapshot_and_excludes_the_save_token(self):
        generated = self.generate()
        saved = self.client.post(SAVE_URL, json={"save_token": generated["save_token"]})
        self.assertEqual(saved.status_code, 201)
        path = saved.json["share_path"]

        updated = get_places(self.database)
        updated[0]["name"] = "New catalog entry"
        replace_places(self.database, updated)

        page = self.app.test_client().get(path)
        self.assertIn('download="washington-square-walk.json"', page.text)
        link = re.search(r'href="data:application/json;charset=utf-8,([^"]+)"', page.text)
        self.assertIsNotNone(link)
        exported = json.loads(unquote(link.group(1)))
        self.assertEqual(exported, {"itinerary": generated["itinerary"]})
        self.assertEqual(exported, self.client.get("/api" + path).json)

    def test_legacy_saved_walk_keeps_the_park_start(self):
        itinerary = self.generate()["itinerary"]
        share_id = str(uuid4())
        self.database.itineraries.insert_one({"_id": share_id, "itinerary": itinerary})

        path = f"/itineraries/{share_id}"
        page = self.client.get(path)

        self.assertEqual(page.status_code, 200)
        self.assertIn("data-start='[40.7308, -73.9973]'", page.text)
        self.assertIn("Start at Washington Square Park.", page.text)
        self.assertIn("origin=40.7308%2C-73.9973", page.text)
        self.assertEqual(self.client.get("/api" + path).json, {"itinerary": itinerary})

    def test_repeating_a_save_returns_the_same_share_link(self):
        token = self.generate()["save_token"]
        first = self.client.post(SAVE_URL, json={"save_token": token})
        second = self.client.post(SAVE_URL, json={"save_token": token})
        self.assertEqual((first.status_code, second.status_code), (201, 200))
        self.assertEqual(first.json, second.json)
        self.assertEqual(self.database.itineraries.count_documents({}), 1)

    def test_rejects_invalid_and_expired_tokens(self):
        generated = self.generate()
        token = generated["save_token"]
        with patch("itsdangerous.timed.time.time", return_value=4_000_000_000):
            self.assertEqual(self.client.post(SAVE_URL, json={"save_token": token}).status_code, 400)
        for payload in ({}, {"save_token": False}, {"save_token": token + "x"}, generated):
            with self.subTest(payload=payload):
                self.assertEqual(self.client.post(SAVE_URL, json=payload).status_code, 400)
        self.assertEqual(self.database.itineraries.count_documents({}), 0)

    def test_unknown_share_ids_return_404_in_both_formats(self):
        path = f"/itineraries/{uuid4()}"
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.client.get("/api" + path).status_code, 404)

    def test_unsaved_route_is_not_public(self):
        token = self.generate()["save_token"]
        decoded = URLSafeTimedSerializer(CONFIG["SECRET_KEY"], salt="itinerary-save").loads(token)
        self.assertEqual(self.client.get(f"/itineraries/{decoded['id']}").status_code, 404)

    def test_production_app_requires_a_signing_key(self):
        with self.assertRaisesRegex(RuntimeError, "SECRET_KEY"):
            create_app({"SECRET_KEY": None}, self.database)
