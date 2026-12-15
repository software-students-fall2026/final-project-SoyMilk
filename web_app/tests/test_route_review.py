"""Unit tests for walking route reviews."""

import unittest
from copy import deepcopy

from web_app.route_review import (
    calculate_route_cost,
    calculate_total_time,
    calculate_visit_time,
    calculate_walking_time,
    check_budget_limit,
    check_long_walks,
    check_repeated_stops,
    check_required_stop,
    check_route_totals,
    check_stop_count,
    check_time_buffer,
    check_time_limit,
    get_longest_walk,
    get_route_summary,
    get_stop_ids,
    get_stop_names,
    get_walking_percentage,
    review_route,
)


def make_stop(place_id, name, *, walk, visit, cost=0):
    return {
        "place": {
            "id": place_id,
            "name": name,
            "cost_cents": cost,
            "visit_minutes": visit,
        },
        "walk_minutes": walk,
    }


class RouteReviewTests(unittest.TestCase):
    def setUp(self):
        self.route = {
            "stops": [
                make_stop("arch", "Washington Square Arch", walk=2, visit=10),
                make_stop("bookstore", "Three Lives & Company", walk=5, visit=20),
                make_stop("coffee", "Coffee Shop", walk=3, visit=15, cost=750),
            ],
            "total_minutes": 55,
            "total_cost_cents": 750,
        }

    def test_stop_order(self):
        self.assertEqual(get_stop_ids(self.route), ["arch", "bookstore", "coffee"])
        self.assertEqual(
            get_stop_names(self.route),
            ["Washington Square Arch", "Three Lives & Company", "Coffee Shop"],
        )

    def test_route_estimates(self):
        self.assertEqual(calculate_walking_time(self.route), 10)
        self.assertEqual(calculate_visit_time(self.route), 45)
        self.assertEqual(calculate_total_time(self.route), 55)
        self.assertEqual(calculate_route_cost(self.route), 750)
        self.assertEqual(get_longest_walk(self.route), 5)
        self.assertEqual(get_walking_percentage(self.route), 18.2)

    def test_empty_route_walking_time(self):
        empty = {"stops": []}

        self.assertEqual(calculate_walking_time(empty), 0)
        self.assertEqual(calculate_visit_time(empty), 0)
        self.assertEqual(calculate_route_cost(empty), 0)
        self.assertEqual(get_longest_walk(empty), 0)
        self.assertEqual(get_walking_percentage(empty), 0)

    def test_stop_count_limits(self):
        stops = self.route["stops"] + [make_stop("garden", "Garden", walk=3, visit=10)]
        for count in (3, 4):
            with self.subTest(count=count):
                self.assertEqual(check_stop_count({"stops": stops[:count]}), [])
        for route_stops, message in ((stops[:2], "fewer"), (stops * 2, "more than four")):
            with self.subTest(count=len(route_stops)):
                issues = check_stop_count({"stops": route_stops})
                self.assertIn(message, self.only_issue(issues))

    def only_issue(self, issues):
        self.assertEqual(len(issues), 1)
        return issues[0]

    def test_repeated_stop_reported_once(self):
        self.assertEqual(check_repeated_stops(self.route), [])
        stops = self.route["stops"]
        for copies in (1, 2):
            with self.subTest(extra_visits=copies):
                extra = [deepcopy(stops[0]) for _ in range(copies)]
                issues = check_repeated_stops({"stops": stops + extra})
                self.assertIn("Washington Square Arch", self.only_issue(issues))

    def test_time_limit(self):
        self.assertEqual(check_time_limit(self.route, 90), [])
        self.assertEqual(check_time_limit(self.route, 55), [])
        self.assertIn("10 minutes", self.only_issue(check_time_limit(self.route, 45)))

    def test_budget_limit(self):
        self.assertEqual(check_budget_limit(self.route, 1500), [])
        self.assertEqual(check_budget_limit(self.route, 750), [])
        self.assertIn("$2.50", self.only_issue(check_budget_limit(self.route, 500)))

    def test_zero_budget_with_free_stops(self):
        for stop in self.route["stops"]:
            stop["place"]["cost_cents"] = 0

        self.assertEqual(check_budget_limit(self.route, 0), [])

    def test_required_stop(self):
        self.assertEqual(check_required_stop(self.route, None), [])
        self.assertEqual(check_required_stop(self.route, "bookstore"), [])
        issues = check_required_stop(self.route, "garden")
        self.assertIn("garden", self.only_issue(issues))

    def test_reported_totals(self):
        for minutes, cost, expected in (
            (55, 750, ()),
            (80, 750, ("time",)),
            (55, 1200, ("cost",)),
            (100, 2000, ("time", "cost")),
        ):
            with self.subTest(minutes=minutes, cost=cost):
                route = dict(self.route, total_minutes=minutes, total_cost_cents=cost)
                issues = check_route_totals(route)
                self.assertEqual(len(issues), len(expected))
                for field in expected:
                    self.assertTrue(any(field in issue for issue in issues), issues)

    def test_short_walking_segments(self):
        self.assertEqual(check_long_walks(self.route), [])

    def test_long_walking_segment(self):
        self.route["stops"][1]["walk_minutes"] = 15

        warnings = check_long_walks(self.route)

        self.assertEqual(len(warnings), 1)
        self.assertIn("15 minutes", warnings[0])
        self.assertIn("Three Lives & Company", warnings[0])

    def test_ten_minute_walk_is_acceptable(self):
        self.route["stops"][0]["walk_minutes"] = 10

        self.assertEqual(check_long_walks(self.route), [])

    def test_long_first_walk_starts_at_park(self):
        self.route["stops"][0]["walk_minutes"] = 12

        warnings = check_long_walks(self.route)

        self.assertIn("Washington Square Park", warnings[0])

    def test_time_buffer(self):
        for limit in (90, 60):
            with self.subTest(limit=limit):
                self.assertEqual(check_time_buffer(self.route, limit), [])
        for limit, remaining in ((57, 2), (55, 0)):
            with self.subTest(limit=limit):
                warning = self.only_issue(check_time_buffer(self.route, limit))
                self.assertIn(f"{remaining} minutes", warning)

    def test_route_summary(self):
        summary = get_route_summary(self.route, 90, 1500)

        self.assertEqual(summary["stop_count"], 3)
        self.assertEqual(summary["walking_minutes"], 10)
        self.assertEqual(summary["visit_minutes"], 45)
        self.assertEqual(summary["total_minutes"], 55)
        self.assertEqual(summary["total_cost_cents"], 750)
        self.assertEqual(summary["remaining_minutes"], 35)
        self.assertEqual(summary["remaining_budget_cents"], 750)
        self.assertEqual(summary["longest_walk_minutes"], 5)
        self.assertEqual(summary["walking_percentage"], 18.2)

    def test_valid_demo_route(self):
        result = review_route(self.route, 90, 1500, locked_place_id="bookstore")

        self.assertTrue(result["valid"])
        self.assertEqual(result["issues"], [])
        self.assertEqual(result["warnings"], [])

    def test_demo_route_after_budget_reduction(self):
        result = review_route(self.route, 90, 500, locked_place_id="bookstore")

        self.assertFalse(result["valid"])
        self.assertEqual(len(result["issues"]), 1)
        self.assertIn("budget", result["issues"][0])

    def test_warning_does_not_invalidate_route(self):
        self.route["stops"][1]["walk_minutes"] = 12
        self.route["total_minutes"] = 62

        result = review_route(self.route, 90, 1500)

        self.assertTrue(result["valid"])
        self.assertEqual(len(result["warnings"]), 1)

    def test_negative_limits(self):
        for minutes, budget in ((-10, 1500), (90, -100)):
            with self.subTest(minutes=minutes, budget=budget):
                with self.assertRaises(ValueError):
                    review_route(self.route, minutes, budget)

    def test_multiple_route_problems(self):
        result = review_route(self.route, 30, 100, locked_place_id="missing")

        self.assertFalse(result["valid"])
        self.assertEqual(len(result["issues"]), 3)

    def test_review_does_not_modify_route(self):
        original = deepcopy(self.route)

        review_route(self.route, 90, 1500)

        self.assertEqual(self.route, original)


if __name__ == "__main__":
    unittest.main()
