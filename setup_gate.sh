#!/usr/bin/env bash
# Creates the gateway's limited identity and a fresh 24h token.
set -euo pipefail
cd "$(dirname "$0")"
umask 077
kubectl apply -f rbac.yaml
SERVER=$(kubectl config view --minify --raw -o jsonpath='{.clusters[0].cluster.server}')
kubectl config view --minify --raw -o jsonpath='{.clusters[0].cluster.certificate-authority-data}' | base64 -d > ca.crt
TOKEN=$(kubectl create token gate -n agentgate --duration=24h)
rm -f gate.kubeconfig
gk() { kubectl --kubeconfig gate.kubeconfig "$@"; }
gk config set-cluster k3d --server="$SERVER" --certificate-authority=ca.crt --embed-certs=true
gk config set-credentials gate --token="$TOKEN"
gk config set-context gate --cluster=k3d --user=gate
gk config use-context gate
gk get pods -n shop
