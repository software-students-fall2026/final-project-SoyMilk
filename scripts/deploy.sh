#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 || $# -gt 2 || ! ${1:-} =~ ^[0-9a-f]{40}$ ]]; then
  printf 'Usage: %s <full-commit-sha> [env-file]\n' "$0" >&2
  exit 2
fi

repo_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
env_file=${2:-"$repo_dir/.env.production"}
project_name=${COMPOSE_PROJECT_NAME:-soymilk-production}

if [[ ! -r "$env_file" ]]; then
  printf 'Cannot read %s. Copy .env.production.example to .env.production and fill it in.\n' "$env_file" >&2
  exit 2
fi
if [[ ! $project_name =~ ^[a-z0-9][a-z0-9_-]*$ ]]; then
  printf 'Invalid Compose project name: %s\n' "$project_name" >&2
  exit 2
fi

lock_dir="${TMPDIR:-/tmp}/$project_name-deploy.lock"
if ! mkdir -- "$lock_dir"; then
  printf 'Could not take the deployment lock at %s. Check for another deployment.\n' "$lock_dir" >&2
  exit 1
fi
trap 'rmdir -- "$lock_dir"' EXIT

export IMAGE_SHA="$1"
compose=(docker compose --project-name "$project_name" --file "$repo_dir/compose.production.yaml" --env-file "$env_file")

"${compose[@]}" config --quiet
"${compose[@]}" pull --policy always web planner
"${compose[@]}" pull --policy missing mongo
"${compose[@]}" up --detach --no-build --pull never --wait --wait-timeout 120
"${compose[@]}" ps
