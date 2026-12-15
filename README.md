# Washington Square City Walk

[![Web CI](https://github.com/software-students-fall2026/final-project-SoyMilk/actions/workflows/web-ci.yml/badge.svg?branch=main)](https://github.com/software-students-fall2026/final-project-SoyMilk/actions/workflows/web-ci.yml)
[![Planner CI](https://github.com/software-students-fall2026/final-project-SoyMilk/actions/workflows/planner-ci.yml/badge.svg?branch=main)](https://github.com/software-students-fall2026/final-project-SoyMilk/actions/workflows/planner-ci.yml)
[![Compose smoke test](https://github.com/software-students-fall2026/final-project-SoyMilk/actions/workflows/compose-smoke-test.yml/badge.svg?branch=main)](https://github.com/software-students-fall2026/final-project-SoyMilk/actions/workflows/compose-smoke-test.yml)
[![Deploy to Northflank](https://github.com/software-students-fall2026/final-project-SoyMilk/actions/workflows/deploy-northflank.yml/badge.svg?branch=main)](https://github.com/software-students-fall2026/final-project-SoyMilk/actions/workflows/deploy-northflank.yml)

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
| Windows Command Prompt | `copy .env.example .env` |
| Windows PowerShell | `Copy-Item .env.example .env` |

Start all three services and load the [48 Washington Square places](web_app/places.md) into MongoDB.

```sh
docker compose up --build -d --wait
docker compose exec -T web flask --app web_app.app import-places
```

The import replaces the place catalog. On later starts, run only the first command to keep your existing catalog. Stop the services with `docker compose down`. The MongoDB volume keeps the places and saved walks.

### Try a walk

1. Open [the trip planner](http://127.0.0.1:8080). Use **90 minutes**, **$15**, **Books**, and **Coffee**, then choose **Generate walk**.
2. Review the numbered map markers and ordered stops. Use **Fit route** to bring the whole walk into view, or open **Walking directions** for an individual leg.
3. Select **Three Lives & Company** as the must-visit stop, lower the budget to **$5**, and generate again.
4. Review the comparison panel for added, removed, and retained stops, estimated costs, and total time. With the bundled catalog, the estimated cost drops from **$13** to **$4** while keeping the bookstore.
5. Choose **Save walk**, then **Open saved walk**. Open the link in another browser to verify the same stop order, time, and cost. A local link works on the computer running the app.
6. Use **Download JSON** to export the displayed itinerary.
7. To check failure recovery, request **1 minute** and **$0**. The app should display an error while keeping the previous successful walk and share link available.

See [more demo scenarios and expected results](docs/walk_demo.md), including free walks, short breaks, and requests with no feasible route.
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

On pushes and pull requests to `main`, Web CI and Planner CI build their Docker images and enforce at least **80% Python unit-test coverage**.

- [Web app setup and tests](web_app/README.md)
- [Route planner setup and tests](route_planner/README.md)
- [Compose smoke test](scripts/compose_smoke_test.py)
- [Browser smoke test](scripts/browser_smoke.py)

Compose CI checks the full stack: generating a route, lowering the budget while keeping a required stop, saving the itinerary, and reopening it after containers are recreated. It also runs the browser smoke test for the planning and sharing flow.

Successful push builds on `main` publish Web and Planner images to Docker Hub, tagged with the full commit SHA.

## Automated deployment

The current release automation targets **Northflank**.

The [deployment workflow](.github/workflows/deploy-northflank.yml) waits for Web CI and Planner CI to publish images for the same commit. It deploys only the latest `main` commit using [the deployment script](scripts/deploy_northflank.py).

### Existing deployment prerequisites

Release automation expects an existing Northflank project with:

- An image-backed deployment service with ID `soymilk-planner`, listening on port `5001`.
- An image-backed deployment service with ID `soymilk-web`, listening on port `5000`, with a public HTTPS endpoint.
- Persistent MongoDB storage for the place catalog and saved itineraries.

Configure the Web service's runtime environment:

| Variable | Purpose |
| --- | --- |
| `SECRET_KEY` | Stable private key used to sign itinerary save tokens. |
| `MONGO_URI` | Connection string for the deployed MongoDB database. |
| `MONGO_DB` | Database name, normally `soymilk`. |
| `PLANNER_URL` | Private URL of the deployed Planner service. |

Keep the same signing key and database across releases.

Before enabling public deployment verification:

1. Import the starter catalog in the Web service environment:

   ```sh
   flask --app web_app.app import-places
   ```

2. Generate and save a demo walk containing Three Lives & Company.
3. Set `NORTHFLANK_SMOKE_SHARE_PATH` to its saved `/itineraries/<uuid>` path.

The deployment script updates existing application services. Initial service creation, runtime configuration, and data initialization are deployment prerequisites.

### GitHub Actions configuration

Configure these repository settings under **Settings → Secrets and variables → Actions**:

| Type | Name | Purpose |
| --- | --- | --- |
| Variable | `DOCKERHUB_USERNAME` | Account used to publish Docker images. |
| Secret | `DOCKERHUB_TOKEN` | Token with permission to push the images. |
| Variable | `DOCKERHUB_NAMESPACE` | Image namespace; defaults to `DOCKERHUB_USERNAME`. |
| Variable | `NORTHFLANK_PROJECT_ID` | Existing Northflank project identifier. |
| Variable | `NORTHFLANK_SITE_URL` | Public HTTPS base URL of the Web service. |
| Secret | `NORTHFLANK_API_TOKEN` | Token with permission to update the deployment services. |
| Variable | `NORTHFLANK_SMOKE_SHARE_PATH` | Existing saved itinerary path used for persistence verification. |

The workflow provides `RELEASE_SHA` and `GH_TOKEN` automatically.

For a new deployment, configure your own saved itinerary path. The workflow's default points to the team's existing demo record.

After deploying, the script checks:

- Web service health.
- The public place catalog and demo bookstore.
- Generation of a three- or four-stop itinerary.
- The existing saved itinerary through its API and public page.

The workflow also supports manual execution from **Actions → Deploy to Northflank → Run workflow** on `main`, once both image builds have succeeded.

### DigitalOcean deployment files

The [manual DigitalOcean guide](docs/digitalocean-deploy.md), [production Compose configuration](compose.production.yaml), and [deployment shell script](scripts/deploy.sh) remain available.

The current automated release workflow uses Northflank.