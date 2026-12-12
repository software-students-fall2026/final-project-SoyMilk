import unittest
from unittest.mock import patch
from uuid import uuid4

from itsdangerous import URLSafeTimedSerializer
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

    def generate(self):
        places = get_places(self.database)
        places[0]["name"] = "Arch & Fountain"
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
        names = ["Sample Café", "Sample Bookstore", "Arch &amp; Fountain"]
        self.assertEqual(sorted(names, key=page.text.index), names)
        self.assertNotIn("Changed name in catalog", page.text)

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
