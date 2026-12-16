"""Integration tests for planning, updating and sharing city walks."""

import json
import unittest
from unittest.mock import Mock, patch

from markupsafe import escape
from mongomock import MongoClient

from route_planner.app import app as planner_app
from web_app.app import create_app


class WalkIntegrationTests(unittest.TestCase):

    def setUp(self):
        self.database = MongoClient().soymilk

        self.config = {
            "TESTING": True,
            "SECRET_KEY": "integration-test-only",
            "PLANNER_URL": "http://planner:5001",
        }

        self.app = create_app(self.config, self.database)
        self.client = self.app.test_client()
        self.planner = planner_app.test_client()

        result = self.app.test_cli_runner().invoke(args=["import-places"])

        self.assertEqual(result.exit_code, 0, result.output)

        self.generate_url = "/api/itineraries/generate"
        self.save_url = "/api/itineraries"

        self.options = {
            "time_limit_minutes": 90,
            "budget_cents": 1500,
            "preferred_categories": ["books", "coffee"],
        }

        planner_patch = patch(
            "web_app.planner_client.requests.post",
            side_effect=self.send_to_planner,
        )

        self.planner_request = planner_patch.start()
        self.addCleanup(planner_patch.stop)

    def send_to_planner(self, url, **kwargs):
        """Send the web request through the actual planner API."""
        self.assertEqual(url, "http://planner:5001/plan")

        result = self.planner.post("/plan", json=kwargs["json"])
        response = Mock(status_code=result.status_code)
        response.json.return_value = result.get_json()
        return response

    def generate(self, **changes):
        return self.client.post(self.generate_url, json={**self.options, **changes})

    def generate_walk(self, **changes):
        response = self.generate(**changes)
        self.assertEqual(response.status_code, 200, response.text)
        return response.get_json()

    def save(self, token):
        return self.client.post(self.save_url, json={"save_token": token})

    def save_walk(self, generated):
        response = self.save(generated["save_token"])
        self.assertEqual(response.status_code, 201, response.text)
        return response.get_json()["share_path"]

    def assert_reopened(self, client, path, expected):
        response = client.get("/api" + path)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["itinerary"], expected)

    def get_ids(self, itinerary):
        return [stop["place"]["id"] for stop in itinerary["stops"]]

    def assert_route_totals(self, itinerary):
        stops = itinerary["stops"]
        walking = sum(stop["walk_minutes"] for stop in stops)
        visiting = sum(stop["place"]["visit_minutes"] for stop in stops)
        cost = sum(stop["place"]["cost_cents"] for stop in stops)
        self.assertEqual(itinerary["total_minutes"], walking + visiting)
        self.assertEqual(itinerary["total_cost_cents"], cost)

    def test_catalog_is_available_before_planning(self):
        response = self.client.get("/api/places")

        self.assertEqual(response.status_code, 200)

        data = response.get_json()

        self.assertGreaterEqual(len(data["places"]), 3)
        self.assertIn("books", data["categories"])
        self.assertIn("coffee", data["categories"])

        self.planner_request.assert_not_called()

    def test_generate_walk_through_both_services(self):
        data = self.generate_walk()
        itinerary = data["itinerary"]
        self.assertIn("save_token", data)
        self.assertIn(len(itinerary["stops"]), (3, 4))
        self.assertLessEqual(itinerary["total_minutes"], 90)
        self.assertLessEqual(itinerary["total_cost_cents"], 1500)
        self.assert_route_totals(itinerary)
        self.planner_request.assert_called_once()

    def test_generated_stops_match_catalog(self):
        catalog = self.client.get("/api/places").get_json()
        places = {place["id"]: place for place in catalog["places"]}
        itinerary = self.generate_walk()["itinerary"]
        for stop in itinerary["stops"]:
            place = stop["place"]
            self.assertIn(place["id"], places)
            self.assertEqual(place, places[place["id"]])

    def test_regenerate_with_lower_budget(self):
        original = self.generate_walk()["itinerary"]
        data = self.generate_walk(budget_cents=500, locked_place_id="bookstore")
        updated = data["itinerary"]

        self.assertIn("bookstore", self.get_ids(original))
        self.assertIn("bookstore", self.get_ids(updated))
        self.assertLessEqual(updated["total_cost_cents"], 500)
        self.assertLess(updated["total_cost_cents"], original["total_cost_cents"])
        self.assertNotEqual(set(self.get_ids(original)), set(self.get_ids(updated)))
        self.assert_route_totals(updated)

    def test_free_walk_through_web_api(self):
        data = self.generate_walk(
            budget_cents=0, preferred_categories=["park", "outdoors"]
        )
        itinerary = data["itinerary"]
        self.assertEqual(itinerary["total_cost_cents"], 0)
        for stop in itinerary["stops"]:
            self.assertEqual(stop["place"]["cost_cents"], 0)

    def test_impossible_walk_returns_no_token(self):
        response = self.generate(time_limit_minutes=1, budget_cents=0)
        self.assertEqual(response.status_code, 422)
        data = response.get_json()
        self.assertIn("error", data)
        self.assertNotIn("save_token", data)
        self.assertNotIn("itinerary", data)

    def test_required_cafe_over_budget(self):
        response = self.generate(budget_cents=0, locked_place_id="cafe")
        self.assertEqual(response.status_code, 422)
        self.assertIn("required stop", response.get_json()["error"])

    def test_unknown_place_stops_before_planner(self):
        response = self.generate(locked_place_id="missing-place")
        self.assertEqual(response.status_code, 400)
        self.planner_request.assert_not_called()

    def test_generate_and_save_walk(self):
        path = self.save_walk(self.generate_walk())
        self.assertTrue(path)
        self.assertEqual(self.database.itineraries.count_documents({}), 1)

    def test_reopen_saved_walk_in_another_client(self):
        generated = self.generate_walk()
        path = self.save_walk(generated)
        other_app = create_app(self.config, self.database)
        self.assert_reopened(other_app.test_client(), path, generated["itinerary"])

    def test_shared_page_displays_generated_stops(self):
        generated = self.generate_walk()
        path = self.save_walk(generated)
        page = self.client.get(path)

        self.assertEqual(page.status_code, 200)
        self.assertIn('id="walk-map"', page.text)
        self.assertNotIn('class="must-visit"', page.text)

        for stop in generated["itinerary"]["stops"]:
            name = stop["place"]["name"]

            self.assertIn(str(escape(name)), page.text)

    def test_shared_map_keeps_stop_order_and_required_place_without_the_catalog(self):
        generated = self.generate(budget_cents=500, locked_place_id="bookstore").get_json()
        itinerary = generated["itinerary"]
        self.assertEqual(itinerary["locked_place_id"], "bookstore")
        saved = self.save(generated["save_token"]).get_json()
        self.database.place_catalogs.delete_many({})

        page = self.client.get(saved["share_path"])
        self.assertEqual(page.status_code, 200)
        self.assertIn("data-start='[40.72943, -73.99722]'", page.text)
        self.assertIn("Start at Bobst Library.", page.text)
        self.assertIn("/static/walk-map.js", page.text)
        markers = page.text.split("<li data-coordinates=")[1:]
        self.assertEqual(len(markers), len(itinerary["stops"]))
        for marker, stop in zip(markers, itinerary["stops"]):
            place = stop["place"]
            self.assertIn(json.dumps(place["coordinates"]), marker)
            self.assertEqual('class="must-visit"' in marker, place["id"] == "bookstore")

    def test_saving_same_walk_twice(self):
        generated = self.generate_walk()
        path = self.save_walk(generated)
        second = self.save(generated["save_token"])
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.get_json()["share_path"], path)
        self.assertEqual(self.database.itineraries.count_documents({}), 1)

    def test_original_saved_walk_survives_replanning(self):
        original = self.generate_walk()
        path = self.save_walk(original)
        self.generate_walk(budget_cents=500, locked_place_id="bookstore")
        self.assert_reopened(self.client, path, original["itinerary"])

    def test_full_presentation_scenario(self):
        original = self.generate_walk()["itinerary"]
        self.assertIn("bookstore", self.get_ids(original))

        updated = self.generate_walk(budget_cents=500, locked_place_id="bookstore")
        itinerary = updated["itinerary"]
        self.assertIn("bookstore", self.get_ids(itinerary))
        self.assertLessEqual(itinerary["total_cost_cents"], 500)

        path = self.save_walk(updated)
        new_client = self.app.test_client()
        self.assert_reopened(new_client, path, itinerary)
        self.assertEqual(new_client.get(path).status_code, 200)
        self.assertEqual(self.planner_request.call_count, 2)


if __name__ == "__main__":
    unittest.main()
