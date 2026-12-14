# Automatic DigitalOcean deployment

Complete the [manual DigitalOcean setup](digitalocean-deploy.md) once, including catalog import and HTTPS. The deployment user needs SSH access and permission to run Docker on the Droplet. Keep the existing `.env.production` on the Droplet so releases share the same application settings and MongoDB volume.

In the team repository's **Settings → Secrets and variables → Actions**, add these settings.

| Type | Name | Value |
| --- | --- | --- |
| Variable | `DIGITALOCEAN_HOST` | Droplet hostname or IP for SSH |
| Variable | `DIGITALOCEAN_USER` | SSH deployment user |
| Variable | `DIGITALOCEAN_SSH_KNOWN_HOSTS` | Trusted SSH host key entry from the Droplet |
| Variable | `DIGITALOCEAN_SITE_URL` | Public HTTPS base URL |
| Variable | `DIGITALOCEAN_DEPLOY_PATH` | Optional absolute directory containing `.env.production`. Defaults to `/opt/soymilk`. |
| Secret | `DIGITALOCEAN_SSH_PRIVATE_KEY` | Private key for the deployment user |

The workflow deploys the current `main` commit after Web CI and Planner CI both publish images for its full SHA. It runs `/health` and a real route-generation request against the public site. To verify a release, check the **Deploy to DigitalOcean** run after a merge and open an existing share link on the site.
