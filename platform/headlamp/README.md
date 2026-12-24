# Headlamp: Kubernetes and Flux dashboard

Flux installs upstream Headlamp and the Flux plugin with the existing
helm-controller. A one-shot init container copies
in the plugin; no extra operator, sidecar, or persistent volume is needed.
Headlamp lets you inspect Flux sources, revisions, and reconciliation status,
then drill into workloads, events, and logs. The viewer token uses Kubernetes
read-only RBAC (including this Flux install's aggregated `view` permissions)
and can read pod/node metrics. It cannot read Secrets or edit resources.

## Install and verify

After the [cluster bootstrap](../../README.md#bootstrap-a-new-cluster) is complete
and these manifests are pushed to the tracked branch, verify that
Flux installed Headlamp, then open a local tunnel:

```bash
kubectl -n platform get helmrelease headlamp
kubectl -n platform rollout status deploy/headlamp
kubectl -n platform port-forward --address 127.0.0.1 svc/headlamp 8081:80
```

## Sign in with a Kubernetes token

In a separate terminal, mint a login token for the existing `headlamp-viewer`
ServiceAccount:

```bash
kubectl -n platform create token headlamp-viewer --duration=1h
```

Open <http://127.0.0.1:8081>, choose token login, and paste the token there or
on the trusted HTTPS endpoint below. Keep the token out of Git and chat.

`kubectl create token` submits a standard Kubernetes `TokenRequest` for the
existing ServiceAccount. The API server returns a signed, expiring bearer token;
it does **not** create a persistent Secret or another ServiceAccount. Flux only
deploys the account and its read-only RBAC. Kubernetes issues the token and
enforces what it can access. This is not a GitHub PAT or a Flux credential.

To request a longer session, use `--duration=168h` for seven days. The API
server may issue a shorter token. Generate a new one when it expires.

### Non-expiring token (optional)

Prefer expiring tokens. If you need a manually revocable token with no scheduled
expiry, create a standard `kubernetes.io/service-account-token` Secret instead:

```bash
kubectl apply -f - <<'EOF'
apiVersion: v1
kind: Secret
metadata:
  name: headlamp-viewer-token
  namespace: platform
  annotations:
    kubernetes.io/service-account.name: headlamp-viewer
type: kubernetes.io/service-account-token
EOF

kubectl -n platform get secret headlamp-viewer-token \
  -o jsonpath='{.data.token}' | base64 --decode
```

If the token field is empty, wait a few seconds and retry the `get`. Anyone who
obtains the token can use the viewer's permissions. To revoke it, delete the
Secret with `kubectl -n platform delete secret headlamp-viewer-token`.

## If Headlamp says Flux is not installed

The Flux plugin detects Flux by listing CustomResourceDefinitions (CRDs). It can
show this message when the login token cannot list CRDs, even if Flux is running.
On the same cluster selected in Headlamp, check with an admin kubeconfig:

```bash
kubectl -n flux-system get deployments
kubectl get crd gitrepositories.source.toolkit.fluxcd.io
kubectl auth can-i list customresourcedefinitions.apiextensions.k8s.io \
  --as=system:serviceaccount:platform:headlamp-viewer
```

If the CRD exists but the permission check returns `no`, make sure Flux has
reconciled the viewer RBAC in `viewer.yaml`. Then refresh Headlamp; an existing
viewer token picks up the new permissions without being reissued. If you use a
different login identity, check permissions for that identity instead.

## LAN access

The Traefik Ingress serves <https://headlamp.platform.arpa/> on HTTPS only. The
existing wildcard DNS covers this name, and the old dashboard keeps its own URL.
Headlamp uses its own Kubernetes token login; don't attach the old dashboard's
BasicAuth middleware, since both use the `Authorization` header.

Set up [Shared LAN TLS](../../README.md#shared-lan-tls) before entering a Kubernetes token;
Headlamp does not need its own TLS Secret. If you don't want to set up client
trust, use the port-forward instead. After Flux applies the chart, verify the
LAN route:

```bash
kubectl -n platform get ingress headlamp
dig headlamp.platform.arpa A +short
curl --fail --cacert "$HOME/.local/share/k3s-lan-tls/ca.crt" \
  https://headlamp.platform.arpa/
```

The DNS result should be `192.168.0.241`, and HTTPS should serve the Headlamp
sign-in page. Do not expose this dashboard through WAN port forwarding.

## Namespace usage and AKS costs

Headlamp can show recent pod/node CPU and memory when Metrics Server is
available. Filter workloads by namespace, or use `kubectl top pods -n platform`
for the same kind of snapshot. Resource requests and limits describe reserved
capacity and caps, not measured usage. For historical CPU/memory totals grouped
by namespace, use Prometheus (for example, with a Grafana dashboard).

Headlamp does not calculate Azure bills. Its
[OpenCost plugin](https://github.com/headlamp-k8s/plugins/tree/main/opencost)
can display cost allocations from a separately installed OpenCost and
Prometheus stack. On supported AKS Standard/Premium clusters,
[AKS Cost Analysis](https://learn.microsoft.com/en-us/azure/aks/cost-analysis)
is an alternative for namespace costs in the Azure portal that are reconciled
with Azure billing data. Neither cost stack is installed here.
