import unittest
from unittest.mock import patch

import requests
from mongomock import MongoClient
from pymongo.errors import ConnectionFailure

from web_app.app import create_app
from web_app.storage import get_places


class GenerateItineraryTests(unittest.TestCase):
    def setUp(self):
        self.database = MongoClient().soymilk
        self.app = create_app(
            {"TESTING": True, "PLANNER_URL": "http://planner:5001/", "SECRET_KEY": "test-only"},
            self.database,
        )
        self.client = self.app.test_client()
        self.url = "/api/itineraries/generate"
        self.options = {
            "time_limit_minutes": 90,
            "budget_cents": 1500,
            "preferred_categories": ["books", "coffee"],
        }

    def seed(self):
        result = self.app.test_cli_runner().invoke(args=["import-places"])
        self.assertEqual(result.exit_code, 0, result.output)

    def test_homepage_links_the_optional_stop_picker_to_the_catalog(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertIn('data-places-url="/api/places"', response.text)
        self.assertIn('Must-visit stop (optional)', response.text)
        self.assertIn('role="combobox" aria-autocomplete="list"', response.text)
        self.assertIn('aria-controls="locked-place-options"', response.text)

    def test_post_uses_the_catalog_and_preserves_the_planner_stop_order(self):
        self.seed()
        places = get_places(self.database)
        ordered_places = [places[1], places[0], places[2]]
        with patch("web_app.planner_client.requests.post") as post:
            post.return_value.status_code = 200
            post.return_value.json.return_value = {
                "stops": [
                    {"place": {"id": place["id"]}, "walk_minutes": 3}
                    for place in ordered_places
                ],
                "total_minutes": 52,
                "total_cost_cents": sum(p["cost_cents"] for p in places[:3]),
            }
            response = self.client.post(self.url, json=self.options)

        self.assertEqual(response.status_code, 200, response.json)
        itinerary = response.json["itinerary"]
        self.assertEqual([stop["place"] for stop in itinerary["stops"]], ordered_places)
        self.assertEqual(itinerary["total_minutes"], 52)
        self.assertEqual(
            itinerary["total_cost_cents"], sum(p["cost_cents"] for p in ordered_places)
        )
        post.assert_called_once_with(
            "http://planner:5001/plan",
            json={
                "start": [40.72943, -73.99722],
                **self.options,
                "places": [
                    {key: value for key, value in place.items() if key != "name"}
                    for place in places
                ],
            },
            timeout=5,
            allow_redirects=False,
        )

    def test_rejects_invalid_options_before_calling_the_planner(self):
        cases = [
            [],
            {**self.options, "places": []},
            {**self.options, "budget_cents": True},
            {**self.options, "time_limit_minutes": -1},
            {**self.options, "preferred_categories": "books"},
            {**self.options, "preferred_categories": [" "]},
            {**self.options, "locked_place_id": False},
            {**self.options, "locked_place_id": " "},
        ]
        for options in cases:
            with self.subTest(options=options):
                self.assertEqual(self.client.post(self.url, json=options).status_code, 400)
        self.assertEqual(
            self.client.post(self.url, data=" " * 65537, content_type="application/json").status_code,
            413,
        )

    def test_only_sends_distinct_categories_the_catalog_can_match(self):
        self.seed()
        options = {**self.options, "preferred_categories": ["books", "unknown" * 8000, "books"]}
        with patch("web_app.planner_client.requests.post") as post:
            post.return_value.status_code = 422
            self.assertEqual(self.client.post(self.url, json=options).status_code, 422)
        self.assertEqual(post.call_args.kwargs["json"]["preferred_categories"], ["books"])

    def test_forwards_a_required_stop_and_checks_the_returned_itinerary(self):
        self.seed()
        places = get_places(self.database)
        with patch("web_app.planner_client.requests.post") as post:
            planner_response = {
                "stops": [
                    {"place": {"id": p["id"]}, "walk_minutes": 2} for p in places[:3]
                ],
                "total_minutes": 49,
                "total_cost_cents": sum(p["cost_cents"] for p in places[:3]),
            }
            post.return_value.status_code = 200
            post.return_value.json.return_value = planner_response
            options = {**self.options, "locked_place_id": "bookstore"}

            response = self.client.post(self.url, json=options)

            self.assertEqual(response.status_code, 200)
            self.assertEqual(post.call_args.kwargs["json"]["locked_place_id"], "bookstore")
            self.assertIn(
                "bookstore", [s["place"]["id"] for s in response.json["itinerary"]["stops"]]
            )

            planner_response["stops"][1]["place"]["id"] = "fountain"
            missing_stop = self.client.post(self.url, json=options)
            self.assertEqual(missing_stop.status_code, 502)
            self.assertNotIn("save_token", missing_stop.json)

            unlocked = self.client.post(self.url, json={**options, "locked_place_id": None})
            self.assertEqual(unlocked.status_code, 200)
            self.assertNotIn("locked_place_id", post.call_args.kwargs["json"])

    def test_rejects_a_required_stop_missing_from_the_catalog_before_calling_planner(self):
        self.seed()
        with patch("web_app.planner_client.requests.post") as post:
            response = self.client.post(
                self.url, json={**self.options, "locked_place_id": "unknown"}
            )

        self.assertEqual(response.status_code, 400)
        self.assertIn("not in the place catalog", response.json["error"])
        post.assert_not_called()

    def test_reports_when_a_known_required_stop_cannot_fit(self):
        self.seed()
        with patch("web_app.planner_client.requests.post") as post:
            post.return_value.status_code = 422
            response = self.client.post(
                self.url, json={**self.options, "budget_cents": 0, "locked_place_id": "cafe"}
            )

        self.assertEqual(response.status_code, 422)
        self.assertIn("required stop", response.json["error"])
        self.assertNotIn("save_token", response.json)

    def test_reports_a_missing_catalog_and_a_database_connection_error(self):
        self.assertEqual(self.client.post(self.url, json=self.options).status_code, 503)
        with patch("web_app.app.get_places", side_effect=ConnectionFailure):
            self.assertEqual(self.client.post(self.url, json=self.options).status_code, 503)

    def test_reports_no_route_separately_from_an_unavailable_planner(self):
        self.seed()
        options = {"time_limit_minutes": 1, "budget_cents": 0}
        with patch("web_app.planner_client.requests.post") as post:
            post.return_value.status_code = 422
            self.assertEqual(self.client.post(self.url, json=options).status_code, 422)
            post.return_value.status_code = 500
            self.assertEqual(self.client.post(self.url, json=options).status_code, 502)
            post.return_value.status_code = 200
            post.return_value.json.return_value = {"unexpected": True}
            self.assertEqual(self.client.post(self.url, json=options).status_code, 502)
            places = get_places(self.database)
            post.return_value.json.return_value = {
                "stops": [{"place": {"id": place["id"]}, "walk_minutes": 3} for place in places[:3]],
                "total_minutes": 52,
                "total_cost_cents": None,
            }
            self.assertEqual(self.client.post(self.url, json=options).status_code, 502)
            post.side_effect = requests.Timeout
            self.assertEqual(self.client.post(self.url, json=options).status_code, 502)
