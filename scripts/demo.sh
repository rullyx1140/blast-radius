#!/usr/bin/env bash
# Blast Radius demo (synthetic data). Run from repo root after setup.
set -euo pipefail
export PYTHONPATH=src
PY=.venv/bin/python
$PY -m blast_radius counts
$PY -m blast_radius analyze payments-db --severity sev1
$PY -m blast_radius path web-storefront payments-db
$PY -m blast_radius incidents
echo "Web UI: $PY -m blast_radius serve --port 8765  ->  http://127.0.0.1:8765"
