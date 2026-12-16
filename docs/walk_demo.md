# Washington Square City Walk Demo

## Overview

The demo runner demonstrates how the route planner responds
to different budgets, interests and available walking times.

It uses the same planning algorithm as the web application.
The standalone demo does not require MongoDB or Docker.

## Setup

Run these commands from the repository root.

    python -m pip install -r web_app/requirements.txt
    python -m scripts.walk_demo

To run all five scenarios:

    python -m scripts.walk_demo --all

To use a custom place catalog:

    python -m scripts.walk_demo --catalog path/to/places.json --all

## Scenario 1 - Books and coffee

- Available time: 90 minutes
- Budget: $15
- Interests: Books and coffee

Generate an initial walking itinerary and review the
suggested stops, walking times and estimated costs.

## Scenario 2 - Reduced budget

Keep the bookstore as a required stop and reduce
the available budget from $15 to $5.

The planner generates a new route while keeping the
required bookstore and respecting the updated budget.

### Observed results with the 48-place catalog

| Measurement | Original | Updated |
| --- | --- | --- |
| Budget | $15.00 | $5.00 |
| Estimated cost | $13.00 | $4.00 |
| Total duration | 79 min | 85 min |
| Number of stops | 4 | 4 |
| Remaining time | 11 min | 5 min |

The updated itinerary costs an estimated $9 less and takes 6 minutes longer.

### Stops retained

- Three Lives & Company
- Jefferson Market Library

### Stops removed

- Caffè Reggio
- Joe Coffee (Waverly Place)

### Stops added

- Porto Rico Importing Co. (Bleecker Street)
- Alabaster Bookshop

## Scenario 3 - Free outdoor walk

The user has 60 minutes and a $0 budget.

The generated route starts at Bobst Library and includes Washington Square Fountain,
Washington Square Arch, Garibaldi Monument and
the exterior of Judson Memorial Church.

The observed itinerary takes 33 minutes, including
6 minutes of walking and 27 minutes of visits.

## Scenario 4 - Short walk between classes

The user has 35 minutes and wants a free outdoor walk.

The generated route takes 33 minutes and leaves
a two-minute buffer.

Additional time may be needed for street crossings
and unexpected delays.

## Scenario 5 - Insufficient time

The user only has one minute available.

The planner reports that no suitable route exists.

## Manual Web Application Demonstration

1. Open the trip planning page.
2. Enter 90 minutes and a $15 budget.
3. Select Books and Coffee.
4. Generate the initial walk.
5. Select Three Lives & Company as the required stop.
6. Reduce the budget to $5.
7. Generate the updated walk.
8. Confirm the bookstore remains included.
9. Save the updated itinerary.
10. Open the share link in another browser.
11. Compare the stop order, cost and duration.

## Browser smoke test

Start a local test stack and import the 48-place catalog. The test saves one
itinerary in that database. [Docker Compose setup](../README.md#run-washington-square-city-walk-locally) · [Local Flask and MongoDB setup](../web_app/README.md)

Run these commands from the repository root.

```sh
python -m pip install playwright
python -m playwright install chromium --only-shell
python -m scripts.browser_smoke
```

The test generates a 90-minute walk with a $15 budget, locks Three Lives & Company,
lowers the budget to $5, and saves the new route. It opens the share link in a fresh
browser session and checks the saved stop order, times, and costs. Pass
`--base-url` if the test app runs on a different port.

## Route Review Checklist

- Confirm that each itinerary contains three or four stops.
- Check that no location appears twice.
- Verify that the total cost stays within budget.
- Verify that walking and visiting times match the total.
- Confirm that the required stop remains included.
- Check whether enough time remains for small delays.
- Confirm that saved routes reopen correctly.

## Limitations

Walking times are estimated from straight-line distances.

Traffic lights, construction, opening hours and temporary
closures are outside the current planning model.

Coffee costs and suggested visit durations are estimates.
Actual spending and walking times may vary.

Results may change when the catalog or planner is updated.

## Running Tests

    python -m unittest web_app.tests.test_walk_demo -v

The tests cover route comparisons, cost calculations,
required stops, output formatting and unavailable routes.
