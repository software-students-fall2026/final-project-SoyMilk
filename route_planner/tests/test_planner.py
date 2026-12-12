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


class LockedPlaceTests(unittest.TestCase):
    def test_keeps_the_bookstore_while_replacing_stops_after_budget_changes(self):
        places = [
            place("bookstore", "books", cost=200, latitude_offset=0.002),
            place("cafe", "coffee", cost=900, latitude_offset=0.001),
            place("coffee-cart", "coffee", cost=300, latitude_offset=0.003),
            place("garden", latitude_offset=0.004),
        ]

        original = plan_route(
            places,
            start=START,
            time_limit_minutes=38,
            budget_cents=1500,
            preferred_categories=["coffee"],
            locked_place_id="bookstore",
        )
        cheaper = plan_route(
            places,
            start=START,
            time_limit_minutes=38,
            budget_cents=500,
            preferred_categories=["coffee"],
            locked_place_id="bookstore",
        )

        self.assertEqual(stop_ids(original), ["cafe", "bookstore", "coffee-cart"])
        self.assertEqual(original.total_cost_cents, 1400)
        self.assertEqual(stop_ids(cheaper), ["bookstore", "coffee-cart", "garden"])
        self.assertEqual(cheaper.total_cost_cents, 500)
        self.assertLessEqual(cheaper.total_minutes, 38)

    def test_lock_takes_precedence_over_preferred_categories(self):
        places = [place(f"cafe-{number}", "coffee") for number in range(3)]
        places.append(place("park"))

        unlocked = plan_route(
            places,
            start=START,
            time_limit_minutes=30,
            budget_cents=0,
            preferred_categories=["coffee"],
        )
        locked = plan_route(
            places,
            start=START,
            time_limit_minutes=30,
            budget_cents=0,
            preferred_categories=["coffee"],
            locked_place_id="park",
        )

        self.assertEqual(stop_ids(unlocked), ["cafe-0", "cafe-1", "cafe-2"])
        self.assertEqual(stop_ids(locked), ["cafe-0", "cafe-1", "park"])

    def test_uses_four_distinct_stops_when_the_locked_route_fits(self):
        places = [place(place_id) for place_id in ("e", "d", "c", "b", "a")]

        result = plan_route(
            iter(places),
            start=START,
            time_limit_minutes=40,
            budget_cents=0,
            locked_place_id="e",
        )

        self.assertEqual(stop_ids(result), ["a", "b", "c", "e"])

    def test_shorter_time_limit_can_reduce_the_route_to_three_stops(self):
        places = [
            place("art"),
            place("bookstore", "books"),
            place("cafe", "coffee", visit=20),
            place("park"),
        ]

        longer = plan_route(
            places,
            start=START,
            time_limit_minutes=50,
            budget_cents=0,
            locked_place_id="bookstore",
        )
        shorter = plan_route(
            places,
            start=START,
            time_limit_minutes=30,
            budget_cents=0,
            locked_place_id="bookstore",
        )

        self.assertEqual(stop_ids(longer), ["art", "bookstore", "cafe", "park"])
        self.assertEqual(stop_ids(shorter), ["art", "bookstore", "park"])
        self.assertEqual(shorter.total_minutes, 30)

    def test_returns_none_when_lock_and_other_stops_exceed_budget(self):
        places = [place(place_id, cost=100) for place_id in ("a", "b", "c")]
        places.append(place("museum", cost=350))

        unlocked = plan_route(
            places, start=START, time_limit_minutes=40, budget_cents=500
        )
        locked = plan_route(
            places,
            start=START,
            time_limit_minutes=40,
            budget_cents=500,
            locked_place_id="museum",
        )

        self.assertEqual(stop_ids(unlocked), ["a", "b", "c"])
        self.assertIsNone(locked)

    def test_counts_walking_time_toward_feasibility_with_a_lock(self):
        places = [place(place_id) for place_id in ("a", "b", "c")]
        places.append(place("far", latitude_offset=0.001))

        too_short = plan_route(
            places,
            start=START,
            time_limit_minutes=31,
            budget_cents=0,
            locked_place_id="far",
        )
        exact = plan_route(
            places,
            start=START,
            time_limit_minutes=32,
            budget_cents=0,
            locked_place_id="far",
        )

        self.assertIsNone(too_short)
        self.assertEqual(stop_ids(exact), ["a", "b", "far"])
        self.assertEqual(exact.total_minutes, 32)

    def test_returns_none_when_the_lock_cannot_make_a_three_stop_walk(self):
        result = plan_route(
            [place("bookstore"), place("arch")],
            start=START,
            time_limit_minutes=90,
            budget_cents=0,
            locked_place_id="bookstore",
        )

        self.assertIsNone(result)

    def test_rejects_an_unknown_locked_place_even_when_other_routes_fit(self):
        places = [place(place_id) for place_id in ("a", "b", "c")]

        with self.assertRaisesRegex(ValueError, "Unknown locked place ID.*museum"):
            plan_route(
                places,
                start=START,
                time_limit_minutes=30,
                budget_cents=0,
                locked_place_id="museum",
            )
