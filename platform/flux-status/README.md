# Legacy read-only Flux status page

Flux deploys one small status pod, not another controller or operator. It shows readiness, revisions, and the latest
Ready condition messages for `GitRepository`, `Kustomization`, and `HelmRelease`
objects in `flux-system`. Its service account can only list those resource kinds
in that namespace; it cannot read Secrets or trigger reconciliations.

The LAN URL is <https://flux-status.platform.arpa/>. Before publishing the
Ingress, create two Secrets in `platform`: `flux-status-auth` holds a bcrypt
password hash for Traefik BasicAuth, and `flux-status-tls` holds a certificate
and key for `flux-status.platform.arpa`. The NetworkPolicy assumes the k3s
network policy controller is enabled and Traefik pods in `kube-system` have
`app.kubernetes.io/name=traefik`; verify the label before deploying.

```bash
kubectl get crd middlewares.traefik.io
kubectl -n kube-system get pods -l app.kubernetes.io/name=traefik
```

Use `htpasswd` (provided by the Manjaro `apache` package; no need to enable
Apache) to provision the login. Use a certificate from a CA your LAN clients
trust if you have one. Otherwise, the following first-time setup creates a
local self-signed certificate and prompts for the dashboard password:

```bash
(
  set -eu
  umask 077
  cert_dir="$HOME/.local/share/k3s-flux-status"
  mkdir -p "$cert_dir"
  htpasswd -cB "$cert_dir/users" viewer
  openssl req -x509 -newkey rsa:3072 -nodes -days 90 \
    -subj /CN=flux-status.platform.arpa \
    -addext subjectAltName=DNS:flux-status.platform.arpa \
    -keyout "$cert_dir/tls.key" -out "$cert_dir/tls.crt"
  kubectl -n platform create secret generic flux-status-auth \
    --from-file=users="$cert_dir/users"
  kubectl -n platform create secret tls flux-status-tls \
    --cert="$cert_dir/tls.crt" --key="$cert_dir/tls.key"
)
```

Keep the key and password hash out of Git. Trust only the public certificate
(`tls.crt`), not its private key, on clients that use the self-signed setup.
After Flux applies the Ingress, check that requesting the URL without a login
returns HTTP 401, then confirm access with the `viewer` login. For a CLI test
with the self-signed certificate, `curl --cacert
"$HOME/.local/share/k3s-flux-status/tls.crt" -u viewer
https://flux-status.platform.arpa/` prompts for the password. Keep this Ingress
LAN-only; do not port-forward it on the router.

For a diagnostic fallback, use an authenticated Kubernetes port forward. It
bypasses Traefik, so leave it bound to localhost:

```bash
kubectl -n platform rollout status deployment/flux-status
kubectl -n platform port-forward --address 127.0.0.1 deployment/flux-status 8080:8080
```

Open <http://127.0.0.1:8080> and reload to refresh. If Flux cannot start or apply
the platform at all, use the [Flux health checks](../../README.md#flux-health-checks).
