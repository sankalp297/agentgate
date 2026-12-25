#!/usr/bin/env bash
# Starts AgentGate with its secrets and limited Kubernetes identity.
set -euo pipefail
cd "$(dirname "$0")"
set -a; source .env; set +a
export KUBECONFIG=$PWD/gate.kubeconfig
exec .venv/bin/uvicorn gateway:app --port 8000
