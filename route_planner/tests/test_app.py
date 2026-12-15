import unittest

from route_planner.app import MAX_PLACES, app


class RouteApiTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()
        start = [40.7308, -73.9973]
        self.payload = {
            "start": start,
            "time_limit_minutes": 30,
            "budget_cents": 500,
            "places": [
                {
                    "id": name,
                    "category": category,
                    "coordinates": start,
                    "visit_minutes": 10,
                    "cost_cents": cost,
                }
                for name, category, cost in (
                    ("arch", "park", 0),
                    ("books", "books", 200),
                    ("cafe", "coffee", 300),
                    ("garden", "park", 0),
                )
            ],
            "preferred_categories": ["books", "coffee"],
        }

    def test_health(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json, {"status": "ok"})

    def test_returns_an_ordered_itinerary_with_cost_and_time(self):
        response = self.client.post("/plan", json=self.payload)
        self.assertEqual(response.status_code, 200)
        itinerary = response.json
        self.assertEqual(
            [stop["place"]["id"] for stop in itinerary["stops"]],
            ["arch", "books", "cafe"],
        )
        self.assertEqual([stop["walk_minutes"] for stop in itinerary["stops"]], [0, 0, 0])
        self.assertEqual(itinerary["total_minutes"], 30)
        self.assertEqual(itinerary["total_cost_cents"], 500)

    def test_accepts_a_request_without_preferred_categories(self):
        del self.payload["preferred_categories"]
        response = self.client.post("/plan", json=self.payload)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["total_cost_cents"], 200)

    def test_can_require_the_last_stop_in_a_full_catalog(self):
        places = self.payload["places"]
        expanded = [
            {**places[0], "id": f"shop-{index}", "category": "grocery"}
            for index in range(MAX_PLACES - len(places))
        ]
        required = expanded[-1]["id"]
        response = self.client.post("/plan", json={
            **self.payload, "places": [*places, *expanded], "locked_place_id": required,
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn(required, [stop["place"]["id"] for stop in response.json["stops"]])

    def test_uses_a_required_stop_with_optional_null_to_clear_it(self):
        for locked_id, expected in (
            ("garden", ["books", "cafe", "garden"]),
            (None, ["arch", "books", "cafe"]),
        ):
            with self.subTest(locked_id=locked_id):
                response = self.client.post(
                    "/plan", json={**self.payload, "locked_place_id": locked_id}
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(
                    [stop["place"]["id"] for stop in response.json["stops"]], expected
                )

    def test_returns_422_instead_of_dropping_an_unaffordable_required_stop(self):
        payload = {**self.payload, "budget_cents": 200}
        self.assertEqual(self.client.post("/plan", json=payload).status_code, 200)

        response = self.client.post("/plan", json={**payload, "locked_place_id": "cafe"})

        self.assertEqual(response.status_code, 422)
        self.assertIn("required stop", response.json["error"])

    def test_returns_422_when_no_route_fits(self):
        response = self.client.post("/plan", json={**self.payload, "time_limit_minutes": 29})
        self.assertEqual(response.status_code, 422)
        self.assertIn("No route", response.json["error"])

    def test_rejects_malformed_or_non_object_json(self):
        for body in ("{broken", "[]"):
            with self.subTest(body=body):
                response = self.client.post("/plan", data=body, content_type="application/json")
                self.assertEqual(response.status_code, 400)
                self.assertIn("JSON object", response.json["error"])

    def test_rejects_invalid_plan_fields(self):
        places = self.payload["places"]
        for changes, message in (
            ({"unknown": True}, "unsupported field"),
            ({"places": [places[0]] * (MAX_PLACES + 1)}, f"at most {MAX_PLACES}"),
            ({"preferred_categories": [""]}, "nonempty strings"),
            ({"locked_place_id": False}, "nonempty string or null"),
            ({"locked_place_id": " "}, "nonempty string or null"),
            ({"locked_place_id": "unknown"}, "Unknown locked place ID"),
            ({"start": [40.73]}, "latitude and longitude pair"),
            ({"start": [91, 0]}, "out of range"),
            ({"budget_cents": True}, "nonnegative integer"),
            ({"places": ["arch"]}, "JSON object"),
            ({"places": [{**places[0], "category": " "}]}, "nonempty id and category"),
            ({"places": [places[0], *places]}, "IDs must be unique"),
        ):
            with self.subTest(changes=changes):
                response = self.client.post("/plan", json={**self.payload, **changes})
                self.assertEqual(response.status_code, 400)
                self.assertIn(message, response.json["error"])

    def test_rejects_an_oversized_body(self):
        response = self.client.post(
            "/plan", data=" " * (128 * 1024 + 1), content_type="application/json"
        )
        self.assertEqual(response.status_code, 413)
        self.assertIn("128 KiB", response.json["error"])
