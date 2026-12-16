"""Flask web backend for Washington Square City Walk."""

import json
import os
from pathlib import Path
from uuid import uuid4

import click
from flask import Flask, abort, render_template, request, url_for
from itsdangerous import BadData, URLSafeTimedSerializer
from pymongo import MongoClient
from pymongo.errors import PyMongoError

from web_app.planner_client import (
    BOBST_LIBRARY,
    WASHINGTON_SQUARE,
    PlannerUnavailable,
    request_itinerary,
)
from web_app.storage import get_itinerary, get_places, replace_places, save_itinerary

SAMPLE_PLACES = Path(__file__).with_name("sample_places.json")
PLAN_FIELDS = {
    "time_limit_minutes",
    "budget_cents",
    "preferred_categories",
    "locked_place_id",
}
SAVE_TOKEN_MAX_AGE = 60 * 60
LEGACY_START = {
    "name": "Washington Square Park",
    "coordinates": WASHINGTON_SQUARE,
    "directions_origin": ",".join(map(str, WASHINGTON_SQUARE)),
}


def read_plan_options(data):
    if not isinstance(data, dict) or data.keys() - PLAN_FIELDS:
        raise ValueError(
            "Send time_limit_minutes and budget_cents, with optional "
            "preferred_categories and locked_place_id."
        )
    for field in ("time_limit_minutes", "budget_cents"):
        value = data.get(field)
        if type(value) is not int or value < 0:
            raise ValueError(f"{field} must be a nonnegative integer.")
    categories = data.get("preferred_categories", [])
    if not isinstance(categories, list) or not all(
        isinstance(category, str) and category.strip() for category in categories
    ):
        raise ValueError("preferred_categories must be a list of nonempty strings.")
    locked_place_id = data.get("locked_place_id")
    if locked_place_id is not None and (
        not isinstance(locked_place_id, str) or not locked_place_id.strip()
    ):
        raise ValueError("locked_place_id must be a nonempty string or null.")

    options = {
        "time_limit_minutes": data["time_limit_minutes"],
        "budget_cents": data["budget_cents"],
        "preferred_categories": [category.strip() for category in categories],
    }
    if locked_place_id is not None:
        options["locked_place_id"] = locked_place_id
    return options


def create_app(config=None, database=None):
    app = Flask(__name__)
    app.config.from_mapping(
        MONGO_URI=os.environ.get("MONGO_URI", "mongodb://127.0.0.1:27017"),
        MONGO_DB=os.environ.get("MONGO_DB", "soymilk"),
        PLANNER_URL=os.environ.get("PLANNER_URL", "http://127.0.0.1:5001"),
        MAX_CONTENT_LENGTH=64 * 1024,
        SECRET_KEY=os.environ.get("SECRET_KEY"),
    )
    if config is not None:
        app.config.update(config)
    if not app.config["SECRET_KEY"]:
        raise RuntimeError("Set SECRET_KEY before starting the web backend.")
    signer = URLSafeTimedSerializer(app.config["SECRET_KEY"], salt="itinerary-save")
    if database is None:
        client = MongoClient(app.config["MONGO_URI"], timeoutMS=3000)
        database = client[app.config["MONGO_DB"]]
    @app.get("/")
    def index():
        return render_template("index.html", start=BOBST_LIBRARY)
    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/api/places")
    def list_places():
        places = get_places(database)
        if not places:
            return {"error": "The place catalog has not been imported."}, 503
        return {
            "start": BOBST_LIBRARY["coordinates"],
            "places": places,
            "categories": sorted({place["category"] for place in places}),
        }

    @app.errorhandler(413)
    def payload_too_large(_error):
        return {"error": "Request body exceeds 64 KiB."}, 413

    @app.errorhandler(PyMongoError)
    def database_unavailable(_error):
        return {"error": "The database is unavailable."}, 503

    @app.post("/api/itineraries/generate")
    def generate_itinerary():
        try:
            options = read_plan_options(request.get_json(silent=True))
        except ValueError as error:
            return {"error": str(error)}, 400

        places = get_places(database)
        if not places:
            return {"error": "The place catalog has not been imported."}, 503
        locked_place_id = options.get("locked_place_id")
        if locked_place_id is not None and all(
            place["id"] != locked_place_id for place in places
        ):
            return {"error": "The required stop is not in the place catalog."}, 400
        try:
            itinerary = request_itinerary(app.config["PLANNER_URL"], places, options)
        except PlannerUnavailable:
            return {"error": "The route planner is unavailable."}, 502
        if itinerary is None:
            if locked_place_id is not None:
                return {
                    "error": "No route can include the required stop within the limits."
                }, 422
            return {"error": "No route fits the time and budget limits."}, 422
        if locked_place_id is not None:
            itinerary["locked_place_id"] = locked_place_id
        draft = {"id": str(uuid4()), "itinerary": itinerary}
        return {"itinerary": itinerary, "save_token": signer.dumps(draft)}

    @app.post("/api/itineraries")
    def save_generated_itinerary():
        data = request.get_json(silent=True)
        if (
            not isinstance(data, dict)
            or data.keys() != {"save_token"}
            or not isinstance(data["save_token"], str)
        ):
            return {"error": "Send the save_token returned by route generation."}, 400
        try:
            draft = signer.loads(data["save_token"], max_age=SAVE_TOKEN_MAX_AGE)
        except BadData:
            return {"error": "The save token is invalid or expired."}, 400

        created = save_itinerary(database, draft["id"], draft["itinerary"])
        share_path = url_for("shared_itinerary", share_id=draft["id"])
        return {"share_path": share_path}, 201 if created else 200, {"Location": share_path}

    @app.get("/api/itineraries/<uuid:share_id>")
    def shared_itinerary_data(share_id):
        itinerary = get_itinerary(database, str(share_id))
        if itinerary is None:
            return {"error": "Itinerary not found."}, 404
        return {"itinerary": itinerary}

    @app.get("/itineraries/<uuid:share_id>")
    def shared_itinerary(share_id):
        itinerary = get_itinerary(database, str(share_id))
        if itinerary is None:
            abort(404)
        return render_template(
            "itinerary.html", itinerary=itinerary, start=itinerary.get("start", LEGACY_START)
        )

    @app.cli.command("import-places")
    @click.argument("source", type=click.File("r", encoding="utf-8"), default=str(SAMPLE_PLACES))
    def import_places(source):
        """Replace the location catalog using a JSON file or the bundled sample."""
        try:
            count = replace_places(database, json.load(source))
        except ValueError as error:
            raise click.ClickException(str(error)) from error
        except PyMongoError as error:
            raise click.ClickException("Could not import places into MongoDB.") from error
        click.echo(f"Imported {count} places.")

    return app
