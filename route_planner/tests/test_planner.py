import unittest

from route_planner.planner import Place, plan_route

START = (40.7308, -73.9973)


def place(place_id, category="park", *, cost=0, visit=10, latitude_offset=0):
    coordinates = (START[0] + latitude_offset, START[1])
    return Place(place_id, coordinates, category, cost, visit)


def stop_ids(itinerary):
    return [stop.place.id for stop in itinerary.stops]


class PlanRouteTests(unittest.TestCase):
    def setUp(self):
        self.walk = [
            place("arch", visit=5),
            place("cafe", "coffee", cost=300, latitude_offset=0.001),
            place("books", "books", cost=200, visit=5, latitude_offset=0.002),
        ]

    def test_counts_walking_and_visits_at_the_exact_limits(self):
        result = plan_route(
            self.walk, start=START, time_limit_minutes=24, budget_cents=500
        )

        self.assertEqual(stop_ids(result), ["arch", "cafe", "books"])
        self.assertEqual([stop.walk_minutes for stop in result.stops], [0, 2, 2])
        self.assertEqual(result.total_minutes, 24)
        self.assertEqual(result.total_cost_cents, 500)

    def test_rejects_a_walk_one_minute_over_the_limit(self):
        result = plan_route(
            self.walk, start=START, time_limit_minutes=23, budget_cents=500
        )
        self.assertIsNone(result)

    def test_rejects_a_walk_one_cent_over_budget(self):
        result = plan_route(
            self.walk, start=START, time_limit_minutes=24, budget_cents=499
        )
        self.assertIsNone(result)

    def test_covers_more_requested_categories_instead_of_repeating_one(self):
        places = [place(f"cafe-{number}", "coffee") for number in range(3)]
        places.append(place("shop", "books"))

        result = plan_route(
            places,
            start=START,
            time_limit_minutes=30,
            budget_cents=0,
            preferred_categories=["coffee", "books"],
        )

        self.assertEqual(stop_ids(result), ["cafe-0", "cafe-1", "shop"])

    def test_prefers_a_shorter_walk_when_otherwise_tied(self):
        places = [place("far", latitude_offset=0.009, visit=5)]
        places.extend(place(letter, visit=5) for letter in ("near-a", "near-b", "near-c"))

        result = plan_route(places, start=START, time_limit_minutes=30, budget_cents=0)

        self.assertEqual(stop_ids(result), ["near-a", "near-b", "near-c"])

    def test_returns_four_stops_when_they_fit_and_breaks_ties_by_id(self):
        places = [place(letter) for letter in ("d", "c", "b", "a")]

        result = plan_route(places, start=START, time_limit_minutes=40, budget_cents=0)
        reordered = plan_route(
            reversed(places), start=START, time_limit_minutes=40, budget_cents=0
        )

        self.assertEqual(stop_ids(result), ["a", "b", "c", "d"])
        self.assertEqual(result, reordered)

    def test_returns_no_route_when_fewer_than_three_places_are_available(self):
        result = plan_route(
            self.walk[:2], start=START, time_limit_minutes=60, budget_cents=500
        )
        self.assertIsNone(result)

    def test_rejects_duplicate_places_and_negative_inputs(self):
        cases = [
            (self.walk, -1, 500),
            (self.walk, 60, -1),
            ([*self.walk, self.walk[0]], 60, 500),
            ([place("invalid", cost=-1)], 60, 500),
            ([place("invalid", visit=-1)], 60, 500),
        ]
        for places, time_limit, budget in cases:
            with self.subTest(places=places, time_limit=time_limit, budget=budget):
                with self.assertRaises(ValueError):
                    plan_route(
                        places, start=START, time_limit_minutes=time_limit, budget_cents=budget
                    )
