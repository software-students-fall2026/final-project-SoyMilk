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
                "total_cost_cents": 950,
            }
            response = self.client.post(self.url, json=self.options)

        self.assertEqual(response.status_code, 200, response.json)
        itinerary = response.json["itinerary"]
        self.assertEqual([stop["place"] for stop in itinerary["stops"]], ordered_places)
        self.assertEqual(itinerary["total_minutes"], 52)
        self.assertEqual(itinerary["total_cost_cents"], 950)
        post.assert_called_once_with(
            "http://planner:5001/plan",
            json={
                "start": [40.7308, -73.9973],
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
