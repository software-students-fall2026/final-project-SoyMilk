# Final Project

An exercise to put to practice software development teamwork, subsystem communication, containers, deployment, and CI/CD pipelines. See [instructions](./instructions.md) for details.

## Run Washington Square City Walk locally

Install Docker with the Compose plugin, then run these commands from the repository root.

```sh
cp .env.example .env
docker compose up --build -d --wait
docker compose exec -T web flask --app web_app.app import-places
```

On PowerShell, use `Copy-Item .env.example .env` for the first command. The import command loads the [16 Washington Square places](web_app/places.md). Run it on first setup or when you intend to replace the place catalog.

Open [http://127.0.0.1:8080](http://127.0.0.1:8080). Try a 90-minute walk with a $15 budget and select Books and Coffee. The walk should include Three Lives & Company. Select it as the must-visit stop, lower the budget to $5 and generate again. The bookstore stays on the walk. If port 8080 is already in use, change `WEB_PORT` in `.env` and use that port in the browser.

Run `docker compose down` to stop the stack while keeping the place catalog and saved routes in the MongoDB volume.

For an online release, follow the [DigitalOcean deployment guide](docs/digitalocean-deploy.md).
