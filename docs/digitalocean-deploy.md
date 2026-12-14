# Deploy Washington Square City Walk to DigitalOcean

Use a Droplet with Docker Engine and the Docker Compose plugin. Place the production Compose file and deployment script on the Droplet with their repository paths intact. Set up an HTTPS reverse proxy on the Droplet that forwards the public site to `127.0.0.1:8080`. Change the proxy target if you set a different `WEB_PORT`. Planner and MongoDB are reachable on the Compose network.

## Configure the release

Copy `.env.production.example` to `.env.production` and fill in `DOCKERHUB_NAMESPACE` and a private `SECRET_KEY`. For example, `openssl rand -hex 32` generates a key. Keep the same `SECRET_KEY`, `MONGO_DB`, and Compose project name across deployments. If the images are private, log in to Docker Hub on the Droplet with a token that can pull them.

Once both Docker Hub images carry the same full commit SHA, replace `YOUR_RELEASE_SHA` with that SHA and run the commands from the repository root.

```sh
export IMAGE_SHA='YOUR_RELEASE_SHA'
./scripts/deploy.sh "$IMAGE_SHA"
```

The script pulls both application images before updating any services. MongoDB data stays in the `soymilk-production_mongo_data` volume. To switch back to an earlier release, rerun the script with that release's full SHA and the same configuration.

## Initialize data on the first deployment

Run the import after the stack is healthy. It loads the [16 curated Washington Square places](../web_app/places.md) bundled in the Web image. The command replaces the place catalog. Run it again only when you intend to update the catalog, such as when upgrading an older demo installation. Saved itineraries keep their original stops and totals.

```sh
docker compose --env-file .env.production -f compose.production.yaml \
  exec -T web flask --app web_app.app import-places
```

## Verify the deployment

Check `/health` on the HTTPS site, then generate a 90-minute route with a $15 budget and select Books and Coffee. Choose **Three Lives & Company** as the must-visit stop, change the budget to $5, and generate again. Confirm the bookstore remains and the new total is within budget.

Save the updated route and open the share link in a second browser. Compare the stop order, total duration, and estimated cost. Redeploy with the same production configuration, then open the original share link again and confirm those details still match. See the [full demo scenarios](walk_demo.md) for the expected routes.
