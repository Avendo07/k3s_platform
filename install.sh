#!/usr/bin/env bash
set -Eeuo pipefail

METALLB_VERSION="0.14.9"
FLEET_VERSION="0.12.3"

for command in kubectl helm; do
  if ! command -v "$command" >/dev/null 2>&1; then
    printf 'Error: required command not found: %s\n' "$command" >&2
    exit 1
  fi
done

context="$(kubectl config current-context)"
if [[ -z "$context" ]]; then
  echo 'Error: kubectl has no current context.' >&2
  exit 1
fi
printf 'Installing into Kubernetes context: %s\n' "$context"

# k3s ServiceLB and MetalLB can both claim LoadBalancer services. Detect
# existing ServiceLB pods, but leave any host-level k3s configuration untouched.
if kubectl get pods --all-namespaces -o name | grep -Eq '/svclb-'; then
  cat >&2 <<'EOF'
Warning: k3s ServiceLB pods were found. ServiceLB may conflict with MetalLB
for LoadBalancer services. Configure k3s manually if needed; this installer
will not modify host configuration.
EOF
fi

helm repo add metallb https://metallb.github.io/metallb
helm repo add fleet https://rancher.github.io/fleet
helm repo update

helm upgrade --install metallb metallb/metallb \
  --version "$METALLB_VERSION" \
  --namespace metallb-system \
  --create-namespace \
  --set controller.resources.requests.cpu=100m \
  --set controller.resources.requests.memory=100Mi \
  --set speaker.resources.requests.cpu=100m \
  --set speaker.resources.requests.memory=100Mi \
  --wait --timeout 5m

kubectl apply -f "$(dirname "$0")/config/metallb-pool.yaml"
kubectl apply -f "$(dirname "$0")/config/metallb-l2-advertisement.yaml"
kubectl rollout status deployment/controller -n metallb-system --timeout=5m
kubectl rollout status daemonset/speaker -n metallb-system --timeout=5m

helm upgrade --install fleet-crd fleet/fleet-crd \
  --version "$FLEET_VERSION" \
  --namespace cattle-fleet-system \
  --create-namespace \
  --wait --timeout 5m

kubectl wait --for=condition=Established --timeout=5m \
  crd/bundles.fleet.cattle.io \
  crd/clusters.fleet.cattle.io \
  crd/gitrepos.fleet.cattle.io

helm upgrade --install fleet fleet/fleet \
  --version "$FLEET_VERSION" \
  --namespace cattle-fleet-system \
  --set controller.resources.requests.cpu=100m \
  --set controller.resources.requests.memory=256Mi \
  --wait --timeout 10m

kubectl rollout status deployment/fleet-controller -n cattle-fleet-system --timeout=10m

if [[ -f "$(dirname "$0")/apps.sh" ]]; then
  # Optional follow-up app deployments; use ordinary kubectl/Helm commands.
  # shellcheck source=/dev/null
  source "$(dirname "$0")/apps.sh"
fi
