#!/usr/bin/env bash
# Run on YOUR machine (repo root) to put the latest COMMITTED code online.
# The database and the models on the server are kept; only the code is replaced and rebuilt.
#   ./deploy/update.sh
set -euo pipefail
VM=${VM:-azureuser@roadsafety-rtu.austriaeast.cloudapp.azure.com}
KEY=${KEY:-$HOME/.ssh/azure_rtu}
git archive --format=tar.gz -o /tmp/roadsafety.tgz HEAD
scp -i "$KEY" /tmp/roadsafety.tgz "$VM:~"
ssh -i "$KEY" "$VM" 'tar -xzf roadsafety.tgz -C app && cd app && docker compose -f docker-compose.prod.yml up -d --build && docker image prune -f >/dev/null && docker compose -f docker-compose.prod.yml ps'
