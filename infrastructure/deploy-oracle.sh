#!/usr/bin/env bash
set -euo pipefail
cd "$HOME/apps/vestis/backend"
exec 9>"$HOME/.vestis-deploy.lock"
flock -n 9 || { echo "Deployment already running"; exit 1; }
sha=${SSH_ORIGINAL_COMMAND:-}
[[ "$sha" =~ ^[a-f0-9]{40}$ ]] || { echo "Expected commit SHA"; exit 1; }
[[ $(git branch --show-current) == main && -f .env ]] || { echo "Check main branch and .env"; exit 1; }
git diff --quiet && git diff --cached --quiet || { echo "Tracked changes on server"; exit 1; }
git fetch origin refs/heads/main
[[ $(git rev-parse FETCH_HEAD) == "$sha" ]] || { echo "Select latest main and run again"; exit 1; }
git merge --ff-only "$sha"
[[ $(git rev-parse HEAD) == "$sha" ]] || exit 1
compose=(docker compose --env-file .env -f infrastructure/compose.yaml)
"${compose[@]}" config --quiet
"${compose[@]}" build api migrate worker beat
"${compose[@]}" up -d --no-build api worker beat
for attempt in {1..30}; do
  if curl -fsS --max-time 3 http://127.0.0.1:8061/ready &&
     diff -q <(printf '%s\n' api beat worker) <("${compose[@]}" ps --status running --services api beat worker | sort); then
    echo "Deployed $sha"
    exit 0
  fi
  sleep 3
done
echo "Readiness failed. Check Oracle logs."
exit 1
