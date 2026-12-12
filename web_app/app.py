"""Flask web backend for Washington Square City Walk."""

import json
import os
from pathlib import Path

import click
from flask import Flask
from pymongo import MongoClient
from pymongo.errors import PyMongoError

from web_app.storage import replace_places

SAMPLE_PLACES = Path(__file__).with_name("sample_places.json")


def create_app(config=None, database=None):
    app = Flask(__name__)
    app.config.from_mapping(
        MONGO_URI=os.environ.get("MONGO_URI", "mongodb://127.0.0.1:27017"),
        MONGO_DB=os.environ.get("MONGO_DB", "soymilk"),
    )
    if config is not None:
        app.config.update(config)
    if database is None:
        client = MongoClient(app.config["MONGO_URI"], timeoutMS=3000)
        database = client[app.config["MONGO_DB"]]

    @app.get("/health")
    def health():
        return {"status": "ok"}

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
