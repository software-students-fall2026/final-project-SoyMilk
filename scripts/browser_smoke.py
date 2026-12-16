"""Run the trip planning and sharing demo through a real browser."""

import argparse
import json
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import Browser, Page, expect, sync_playwright

BOOKSTORE_ID = "bookstore"
START_ORIGIN = "Bobst Library, 70 Washington Square South, New York, NY 10012"
TIME_LIMIT = 90
INITIAL_BUDGET = 1500
UPDATED_BUDGET = 500


def money(cents):
    return f"${cents // 100}.{cents % 100:02d}"


def expect_visible_itinerary(page: Page, itinerary):
    costs = money(itinerary["total_cost_cents"])
    expect(page.locator("#results")).to_be_visible()
    expect(page.locator("#results > p").first).to_have_text(
        f"{itinerary['total_minutes']} minutes · {costs} estimated"
    )
    expect(page.locator("#stops h3")).to_have_text(
        [stop["place"]["name"] for stop in itinerary["stops"]]
    )
    expect(page.locator("#stops li p")).to_have_text(
        [
            f"{stop['walk_minutes']} min walk · "
            f"{stop['place']['visit_minutes']} min visit · "
            f"{money(stop['place']['cost_cents'])}"
            for stop in itinerary["stops"]
        ]
    )

    start = itinerary["start"]
    assert start["name"] == "Bobst Library"
    assert start["coordinates"] == [40.72943, -73.99722]
    expect(page.locator("#walk-map")).to_have_attribute("data-start", json.dumps(start["coordinates"]))
    expect(page.locator("#walk-overview figcaption")).to_contain_text("Start at Bobst Library.")

    origin = START_ORIGIN
    for index, stop in enumerate(itinerary["stops"]):
        place = stop["place"]
        destination = ",".join(str(coordinate) for coordinate in place["coordinates"])
        directions = page.locator("#stops > li").nth(index).get_by_role(
            "link", name=f"Walking directions to {place['name']}", exact=True
        )
        expect(directions).to_be_visible()
        url = urlsplit(directions.get_attribute("href"))
        assert (url.scheme, url.netloc, url.path) == ("https", "www.google.com", "/maps/dir/")
        assert parse_qs(url.query) == {
            "api": ["1"],
            "origin": [origin],
            "destination": [destination],
            "travelmode": ["walking"],
        }, f"Wrong walking directions for {place['name']}."
        origin = destination


def check_download(page: Page, itinerary):
    """Read the downloaded file and compare it with the route on screen."""
    with page.expect_download() as event:
        page.get_by_role("link", name="Download JSON", exact=True).click()
    download = event.value
    assert download.suggested_filename == "washington-square-walk.json"
    data = json.loads(download.path().read_text(encoding="utf-8"))
    assert data == {"itinerary": itinerary}, "Download differs from the displayed walk."


def generate_walk(page: Page, budget_limit):
    with page.expect_response("**/api/itineraries/generate") as generation:
        page.get_by_role("button", name="Generate walk", exact=True).click()
    response = generation.value
    assert response.ok, (
        f"Route generation returned HTTP {response.status}. {response.text()}"
    )
    itinerary = response.json()["itinerary"]
    assert itinerary["total_cost_cents"] <= budget_limit, (
        "The walk exceeded its budget."
    )
    assert itinerary["total_minutes"] <= TIME_LIMIT, "The walk exceeded its time limit."
    expect_visible_itinerary(page, itinerary)
    check_download(page, itinerary)
    return itinerary


def stop_ids(itinerary):
    return {stop["place"]["id"] for stop in itinerary["stops"]}


def verify_trip_and_sharing(browser: Browser, base_url):
    planning_context = browser.new_context()
    page = planning_context.new_page()
    page_errors = []
    page.on("pageerror", lambda error: page_errors.append(str(error)))
    response = page.goto(f"{base_url.rstrip('/')}/")
    assert response is not None and response.ok, "Could not open the trip page."
    assert not page_errors, f"The trip page failed to initialize: {page_errors[0]}"

    required_stop = page.get_by_label("Must-visit stop (optional)")
    expect(required_stop).to_be_enabled()
    required_stop.fill("caffe reg")
    expect(page.get_by_role("option", name="Caffè Reggio", exact=True)).to_be_visible()
    required_stop.fill("")
    expect(page.get_by_role("listbox", name="Matching stops")).to_be_hidden()
    page.get_by_label("Available time (minutes)").fill(str(TIME_LIMIT))
    budget = page.get_by_label("Budget ($)", exact=True)
    budget.fill(str(INITIAL_BUDGET // 100))
    page.get_by_role("checkbox", name="Books", exact=True).check()
    page.get_by_role("checkbox", name="Coffee", exact=True).check()

    original = generate_walk(page, INITIAL_BUDGET)
    assert "locked_place_id" not in original
    expect(page.locator("#route-comparison")).to_be_hidden()
    assert BOOKSTORE_ID in stop_ids(original), (
        "The demo route did not include the bookstore."
    )

    budget.fill(str(UPDATED_BUDGET // 100))
    required_stop.fill("three lives")
    expect(page.get_by_role("option", name="Three Lives & Company", exact=True)).to_be_visible()
    required_stop.press("ArrowDown")
    required_stop.press("Enter")
    expect(required_stop).to_have_value("Three Lives & Company")
    required_stop.fill("three lives & company")
    replanned = generate_walk(page, UPDATED_BUDGET)
    assert replanned["locked_place_id"] == BOOKSTORE_ID
    assert BOOKSTORE_ID in stop_ids(replanned), (
        "Replanning dropped the required bookstore."
    )
    assert stop_ids(original) != stop_ids(replanned), (
        "Lowering the budget did not change any stops."
    )
    expect(page.locator("#route-comparison")).to_be_visible()
    comparison = page.locator("#comparison-details")

    expected_changes = [
        f"Estimated cost: {money(original['total_cost_cents'])}"
        f" → {money(replanned['total_cost_cents'])}",
        f"Total time: {original['total_minutes']}"
        f" min → {replanned['total_minutes']} min",
    ]

    old_ids = stop_ids(original)
    new_ids = stop_ids(replanned)

    for label, itinerary, wanted_ids in (
        ("Added stops", replanned, new_ids - old_ids),
        ("Removed stops", original, old_ids - new_ids),
        ("Kept stops", replanned, old_ids & new_ids),
    ):
        names = [
            stop["place"]["name"]
            for stop in itinerary["stops"]
            if stop["place"]["id"] in wanted_ids
        ]
        expected_changes.append(
            label + ": " + (", ".join(names) or "None")
        )

    for text in expected_changes:
        expect(comparison).to_contain_text(text)
    with page.expect_response("**/api/itineraries") as save:
        page.get_by_role("button", name="Save walk", exact=True).click()
    assert save.value.status == 201, (
        f"Saving returned HTTP {save.value.status}. {save.value.text()}"
    )
    share_link = page.get_by_role("link", name="Open saved walk")
    expect(share_link).to_be_visible()
    share_url = share_link.get_attribute("href")
    assert share_url, "Saving did not produce a share link."
    expect(page.get_by_label("Share this walk")).to_have_value(share_url)
    assert not page_errors, f"The trip page raised an error: {page_errors[0]}"
    planning_context.close()

    sharing_context = browser.new_context()
    saved_page = sharing_context.new_page()
    shared = saved_page.goto(share_url)
    assert shared is not None and shared.ok, (
        "The share link could not be opened in a fresh session."
    )
    expect(saved_page.get_by_text("Your saved itinerary", exact=True)).to_be_visible()
    expect_visible_itinerary(saved_page, replanned)
    check_download(saved_page, replanned)
    sharing_context.close()

    print(f"The first walk costs an estimated {money(original['total_cost_cents'])}.")
    print(
        f"The replanned walk keeps the bookstore and is estimated at "
        f"{replanned['total_minutes']} minutes and {money(replanned['total_cost_cents'])}."
    )
    print(
        f"Opened the same {len(replanned['stops'])}-stop walk in a fresh browser session."
    )


def verify_retained_stop_order(browser: Browser, base_url):
    context = browser.new_context()
    try:
        page = context.new_page()
        page.goto(f"{base_url.rstrip('/')}/")

        required_stop = page.get_by_label("Must-visit stop (optional)")
        expect(required_stop).to_be_enabled()
        expect(required_stop).to_have_value("")

        page.get_by_label("Available time (minutes)").fill("75")
        page.get_by_role("checkbox", name="Books", exact=True).check()
        page.get_by_role("checkbox", name="Coffee", exact=True).check()
        page.get_by_role("checkbox", name="Outdoors", exact=True).check()

        budget = page.get_by_label("Budget ($)", exact=True)
        budget.fill("6")
        original = generate_walk(page, 600)

        budget.fill("4")
        replanned = generate_walk(page, 400)

        old_ids = stop_ids(original)
        new_ids = stop_ids(replanned)

        old_kept = [
            stop for stop in original["stops"]
            if stop["place"]["id"] in new_ids
        ]
        new_kept = [
            stop for stop in replanned["stops"]
            if stop["place"]["id"] in old_ids
        ]

        assert old_ids - new_ids, "The case must remove stops."
        assert new_ids - old_ids, "The case must add stops."
        assert [stop["place"]["id"] for stop in old_kept] != [
            stop["place"]["id"] for stop in new_kept
        ], "The case must reorder the retained stops."

        details = page.locator("#comparison-details")
        for text in (
            "Kept stop order: Updated",
            "Previous kept order: " + " → ".join(
                stop["place"]["name"] for stop in old_kept
            ),
            "Current kept order: " + " → ".join(
                stop["place"]["name"] for stop in new_kept
            ),
        ):
            expect(details).to_contain_text(text)
    finally:
        context.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--base-url", default="http://127.0.0.1:8080", help="URL of the test web app"
    )
    args = parser.parse_args()

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            verify_trip_and_sharing(browser, args.base_url)
            verify_retained_stop_order(browser, args.base_url)
        finally:
            browser.close()


if __name__ == "__main__":
    main()
