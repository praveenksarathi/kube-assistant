#!/usr/bin/env bash
# setup-kind.sh — create the local kind cluster and configure RBAC
# Run from WSL: bash scripts/setup-kind.sh

set -euo pipefail

CLUSTER_NAME="kube-assistant"
KUBECONFIG_OUT="$(pwd)/data/assistant-kubeconfig.yaml"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

echo "=== Kube Assistant — kind cluster setup ==="
echo ""

# Check prerequisites
for cmd in kind kubectl docker; do
  if ! command -v "$cmd" &>/dev/null; then
    echo "ERROR: $cmd is not installed or not on PATH"
    exit 1
  fi
done

# Check Docker is running
if ! docker info &>/dev/null; then
  echo "ERROR: Docker is not running. Start Docker Desktop / Rancher Desktop first."
  exit 1
fi

# Check if cluster already exists
if kind get clusters 2>/dev/null | grep -q "^${CLUSTER_NAME}$"; then
  echo "Cluster '${CLUSTER_NAME}' already exists — skipping creation."
else
  echo "Creating kind cluster '${CLUSTER_NAME}'..."
  kind create cluster \
    --name "$CLUSTER_NAME" \
    --config "$PROJECT_ROOT/infrastructure/kind/cluster-config.yaml" \
    --wait 60s
  echo "Cluster created."
fi

# Create dev namespace
echo "Creating dev namespace..."
kubectl --context "kind-${CLUSTER_NAME}" create namespace dev --dry-run=client -o yaml | \
  kubectl --context "kind-${CLUSTER_NAME}" apply -f -

# Apply RBAC
echo "Applying RBAC..."
kubectl --context "kind-${CLUSTER_NAME}" apply -f "$PROJECT_ROOT/infrastructure/kind/assistant-rbac.yaml"

# Export a minimal kubeconfig for the assistant
echo "Exporting assistant kubeconfig to: $KUBECONFIG_OUT"
mkdir -p "$(dirname "$KUBECONFIG_OUT")"
kind get kubeconfig --name "$CLUSTER_NAME" > "$KUBECONFIG_OUT"
chmod 600 "$KUBECONFIG_OUT"

# Update .env
ENV_FILE="$PROJECT_ROOT/.env"
if [ -f "$ENV_FILE" ]; then
  # Update KUBECONFIG_PATH to absolute path
  if grep -q "^KUBECONFIG_PATH=" "$ENV_FILE"; then
    sed -i "s|^KUBECONFIG_PATH=.*|KUBECONFIG_PATH=${KUBECONFIG_OUT}|" "$ENV_FILE"
  else
    echo "KUBECONFIG_PATH=${KUBECONFIG_OUT}" >> "$ENV_FILE"
  fi
  echo "Updated KUBECONFIG_PATH in .env"
fi

# Verify
echo ""
echo "=== Verification ==="
kubectl --context "kind-${CLUSTER_NAME}" cluster-info
echo ""
kubectl --context "kind-${CLUSTER_NAME}" get nodes
echo ""
echo "=== Setup complete ==="
echo "Kubeconfig: $KUBECONFIG_OUT"
echo "Context:    kind-${CLUSTER_NAME}"
echo ""
echo "Next: restart the backend and run:"
echo "  curl -s http://127.0.0.1:8000/api/v1/kubernetes/health"
