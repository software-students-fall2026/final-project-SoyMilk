# Washington Square City Walk

[![Web CI](https://github.com/software-students-fall2026/final-project-SoyMilk/actions/workflows/web-ci.yml/badge.svg?branch=main)](https://github.com/software-students-fall2026/final-project-SoyMilk/actions/workflows/web-ci.yml)
[![Planner CI](https://github.com/software-students-fall2026/final-project-SoyMilk/actions/workflows/planner-ci.yml/badge.svg?branch=main)](https://github.com/software-students-fall2026/final-project-SoyMilk/actions/workflows/planner-ci.yml)
[![Compose smoke test](https://github.com/software-students-fall2026/final-project-SoyMilk/actions/workflows/compose-smoke-test.yml/badge.svg?branch=main)](https://github.com/software-students-fall2026/final-project-SoyMilk/actions/workflows/compose-smoke-test.yml)
[![Deploy to DigitalOcean](https://github.com/software-students-fall2026/final-project-SoyMilk/actions/workflows/deploy-digitalocean.yml/badge.svg?branch=main)](https://github.com/software-students-fall2026/final-project-SoyMilk/actions/workflows/deploy-digitalocean.yml)

Plan a walk from Washington Square Park that fits your schedule and budget. Pick your interests and the planner suggests three or four stops, with estimated walking times, visit lengths, and costs. Keep one must-visit stop when you change your budget, then save the walk and share a link to the itinerary.

**Team Soymilk** · [Ali](https://github.com/AliG119) · [Sirius](https://github.com/S1rius-Yang) · [Yvonne](https://github.com/Lyvoj) · [Yuyang](https://github.com/Yuyang-Ding1102) · [Zihan](https://github.com/Vent1Zzz)

## Run locally

Install Git and Docker with the Compose plugin. Start Docker, then clone the repository and run the remaining commands from its root.

```sh
git clone https://github.com/software-students-fall2026/final-project-SoyMilk.git
cd final-project-SoyMilk
```

Copy [`.env.example`](.env.example) to `.env` once. The example values work for local development.

| Platform | Command |
| --- | --- |
| macOS or Linux | `cp .env.example .env` |
| Windows PowerShell | `Copy-Item .env.example .env` |

Start all three services and load the [48 Washington Square places](web_app/places.md) into MongoDB.

```sh
docker compose up --build -d --wait
docker compose exec -T web flask --app web_app.app import-places
```

The import replaces the place catalog. On later starts, run only the first command to keep your existing catalog. Stop the services with `docker compose down`. The MongoDB volume keeps the places and saved walks.

### Try a walk

1. Open [the trip planner](http://127.0.0.1:8080). Use the defaults of **90 minutes**, **$15**, **Books**, and **Coffee**, then choose **Generate walk**.
2. Select **Three Lives & Company** as the must-visit stop, lower the budget to **$5**, and generate again. With the bundled catalog, the bookstore stays on the route and the estimated cost drops from **$13** to **$4**.
3. Choose **Save walk**, then **Open saved walk**. The new tab should show the same stops, time, and cost. A local link works on the computer running the app.

See [more walks and expected results](docs/walk_demo.md) for a free walk, a short break between classes, and a time limit that leaves no feasible route.

## Services and configuration

| Service | Responsibility | Docker Hub |
| --- | --- | --- |
| [Web app](web_app/README.md) | Serves the trip form, asks the planner for a route, and saves and reopens itineraries. | [soymilk-web](https://hub.docker.com/r/yuyangding112/soymilk-web) |
| [Route planner](route_planner/README.md) | Chooses stops and their order within the time, budget, and must-visit constraints. | [soymilk-planner](https://hub.docker.com/r/yuyangding112/soymilk-planner) |
| MongoDB | Stores the place catalog and a snapshot of each saved itinerary. | [mongo:8.0](https://hub.docker.com/_/mongo) |

Compose reads these settings from `.env`. After editing the file, run `docker compose up -d --wait` to apply the changes.

| Variable | Local value | Purpose |
| --- | --- | --- |
| `WEB_PORT` | `8080` | If the port is busy, choose another and use it in the browser URL. |
| `SECRET_KEY` | `local-development-only-change-me` | Signs the tokens used to save generated walks. Use a private, stable value in production. |
| `MONGO_URI` | `mongodb://mongo:27017` | Connects the web app to MongoDB on the Compose network. |
| `MONGO_DB` | `soymilk` | Selects the database for places and saved walks. |
| `PLANNER_URL` | `http://planner:5001` | Connects the web app to the planner on the Compose network. |

## Tests and releases

On pushes and pull requests to `main`, Web CI and Planner CI each build a Docker image and require at least 80% Python test coverage. The [Compose smoke test](scripts/compose_smoke_test.py) generates a walk, lowers the budget, saves the result, and reopens the share link after recreating the containers.

On a successful push build, each workflow publishes its image tagged with the full `main` commit SHA. The [deployment workflow](.github/workflows/deploy-digitalocean.yml) waits for both images before deploying them together and checking the public route API.

1. For image publishing, set the GitHub Actions variable `DOCKERHUB_USERNAME` and secret `DOCKERHUB_TOKEN` for an account with push access. Set `DOCKERHUB_NAMESPACE` to `yuyangding112` if the login differs from the team namespace.
2. On the Droplet, copy [`.env.production.example`](.env.production.example) to `.env.production`. Set `DOCKERHUB_NAMESPACE=yuyangding112` and use the output of `openssl rand -hex 32` for `SECRET_KEY`. Keep the file private and reuse it across releases.
3. Follow the [DigitalOcean setup guide](docs/digitalocean-deploy.md) for HTTPS, the first deployment, and the initial data import. Then configure the [GitHub Actions deployment settings](docs/digitalocean-automation.md) for automatic releases.
