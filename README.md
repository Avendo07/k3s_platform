# k3s-platform

This repository uses Helmfile to manage the platform releases in the Kubernetes
cluster selected by the current `kubectl` context (or `KUBECONFIG`). Review the
context with `kubectl config current-context` and verify the selected kubeconfig
and cluster before running any command that changes the cluster.

## Install

On Manjaro, install the CLI tools from the official repositories. See
[the installation inventory](INSTALLATIONS.md) for existing tools and package
status. `bind` provides `dig`; do not enable its DNS server.

```bash
sudo pacman -Syu --needed helm helmfile bind
pacman -Q helm helmfile bind
```

For DNS and ingress only, follow the [LAN DNS preflight checks](#1-check-the-existing-cluster-and-ips), then install MetalLB and the LAN configuration together:

```bash
helmfile -l name=lan-network sync --include-transitive-needs
```

To install all day-zero releases, including Flux, after the same preflight checks:

```bash
helmfile sync
```

The root `helmfile.yaml` installs MetalLB, then `metallb-config` for the address
pools and Layer 2 advertisement. The LAN networking and Flux releases both depend
on `metallb-config`. LAN networking configures k3s's existing CoreDNS and Traefik;
the Flux release installs its CRDs and source, kustomize, and helm controllers.
Image automation, image reflection, and notification controllers are disabled.

The `needs` relationships and readiness waits ensure dependent releases are not
started before their prerequisites are ready. Helmfile and `kubectl` should
continue to target the intended cluster throughout.

## Bootstrap a new cluster

Helmfile prepares the cluster; Flux takes over **only `platform/`** after you
register the Git source. Run these steps once per cluster:

1. **Prepare k3s and the workstation.** Use the intended kubeconfig, keep k3s's
   bundled CoreDNS and Traefik, and disable bundled ServiceLB. Check the
   [network prerequisites](#network-prerequisites) and
   [LAN DNS preflight](#1-check-the-existing-cluster-and-ips). Install Helm and
   Helmfile as shown under [Install](#install), and verify a default StorageClass
   is available for PostgreSQL. No Flux CLI is needed.
2. **Install the day-zero stack.** Run `helmfile sync` to install MetalLB, the
   LAN networking configuration, and the Flux controllers and CRDs. For LAN
   HTTPS, follow [Shared LAN TLS](#shared-lan-tls) to provision the certificate
   used by Traefik. Verify DNS
   at `192.168.0.243` and Traefik at `192.168.0.241` before relying on them.
   Configure the router to advertise `.243` if you want LAN clients to use these
   names automatically. Router DHCP is not required for Flux to fetch Git.
3. **Publish and provision credentials.** Push the manifests to the branch
   listed in `bootstrap/platform-sync.yaml`. Create the `platform` namespace and
   [`postgres-auth`](#2-create-the-database-credentials-once) Secret. Headlamp
   uses the shared LAN certificate. The legacy custom dashboard still uses
   [`flux-status-auth` and `flux-status-tls`](#read-only-flux-status-page).
   The default Git source is public and needs no Secret. For a private source,
   [configure its Git Secret](#3-register-the-git-source-and-verify) first.
4. **Start reconciliation.** Apply the bootstrap manifest once, then check the
   source and Kustomization:

   ```bash
   kubectl apply -f bootstrap/platform-sync.yaml
   kubectl -n flux-system get gitrepositories,kustomizations
   ```

   Expect `Ready=True` on `platform-source` and `platform`. Once they're ready,
   pushes to the tracked branch update `platform/` automatically. Don't rerun
   Helmfile for ordinary platform changes. Helmfile still owns the day-zero
   stack, and credentials and router settings remain outside Flux.

## Uninstall

**Before removing LAN DNS**, change the TP-Link DHCP Primary DNS from
`192.168.0.243` to a working resolver, renew client DHCP leases, and verify that
public DNS works without the cluster. Check `kubectl config current-context` and
back up any configuration or data you need. Removing MetalLB interrupts any
services that still use its addresses.

### Remove the cluster releases

If you installed **only the DNS and ingress stack**, uninstall in this order:

```bash
helm uninstall lan-network --namespace kube-system
helm uninstall metallb-config --namespace metallb-system
helm uninstall metallb --namespace metallb-system
```

If you only want to remove the LAN customizations and keep MetalLB, run **just
the first command**. The bundled k3s CoreDNS and Traefik are not uninstalled;
Traefik can lose its pinned IP. If you applied a separate test Ingress or app,
remove it with `kubectl delete -f` followed by the manifest file you used.

If you installed **the full day-zero stack**, use this instead of the three
commands above:

```bash
helmfile destroy
```

This destroys the declared releases in reverse dependency order. It doesn't
uninstall k3s or undo changes to the server's ServiceLB settings. [Flux CRDs](#flux-workflow)
are intentionally retained; inspect what remains before removing any CRDs or
namespaces, since deleting them can also delete workloads or data.

### Remove the Manjaro CLI packages

After the cluster uninstall, if you installed these packages for this project
and no longer need them:

```bash
sudo pacman -R helmfile helm bind
```

This does not remove k3s or its bundled `kubectl`. If pacman reports that another
installed package needs one of these tools, keep that tool rather than forcing
its removal.

## Upgrades and rollback

Each release retains normal Helm release history, so upgrades and rollback can
be managed per release with Helm. Helmfile does not provide an atomic rollback
of the entire stack if a multi-release sync fails. For a reproducible
configuration rollback, revert the relevant configuration in Git and run
`helmfile sync` again. This is subject to compatibility constraints, especially
when CRDs have changed; reverting chart configuration does not necessarily
reverse CRD schema or stored-resource changes safely.

## Flux workflow

Helmfile installs the Flux controllers and CRDs. Apply
[`bootstrap/platform-sync.yaml`](bootstrap/platform-sync.yaml) once with `kubectl`
after the CRDs are ready and, for a private source, the Git credential Secret
is in place. This registers the repository and reconciles `platform/`; no Flux
CLI is required.
Flux CRDs are annotated with Helm's `helm.sh/resource-policy: keep`, so chart
uninstall/Helmfile destroy retains them. This does not retain Flux custom
resources automatically, nor does it protect CRDs from manual deletion. Plan
CRD upgrades and eventual cleanup explicitly; remove Flux custom resources and
confirm no controllers or workloads depend on the APIs before manually deleting
retained CRDs.

## First platform deployment: PostgreSQL

Flux reconciles [`platform/`](platform/). It contains a single PostgreSQL instance
with a 5 GiB volume on the cluster's default StorageClass and a PostgREST smoke
app. PostgreSQL is reachable inside Kubernetes at `postgres.platform:5432`;
Traefik exposes only the read-only check at
`http://postgres-check.platform.arpa/health`. It returns a constant from a SQL
view using a non-admin database login, not a database console or application data.
Keep the ingress LAN-only. This is a single-node starting point, not a backup or
high-availability setup.

### 1. Prepare and publish

Use a working kubeconfig for the target cluster. Confirm the target has a default
StorageClass with enough capacity, and that the Helmfile-installed Flux
controllers and the Traefik IngressClass are ready. If Flux isn't installed yet,
run `helmfile -l name=flux sync --include-transitive-needs` first.

```bash
kubectl config current-context
kubectl get storageclass
kubectl get ingressclass traefik
kubectl -n flux-system get deployments
kubectl kustomize platform
```

Review, commit, and push the platform manifests to the branch Flux will track.
Flux reads Git, not the working copy on your workstation.

### 2. Create the database credentials once

On the first deployment only, run this in a shell with `openssl` and `kubectl`.
If `postgres-auth` already exists, stop and verify its ownership and compatibility
instead of replacing it. The passwords are not checked into Git.

```bash
kubectl apply -f platform/namespace.yaml
(
  set -eu
  umask 077
  secret_dir=$(mktemp -d)
  trap 'rm -rf -- "$secret_dir"' EXIT
  admin_password=$(openssl rand -hex 32)
  check_password=$(openssl rand -hex 32)
  printf '%s' "$admin_password" > "$secret_dir/admin-password"
  printf '%s' "$check_password" > "$secret_dir/check-password"
  kubectl -n platform create secret generic postgres-auth \
    --from-file=admin-password="$secret_dir/admin-password" \
    --from-file=check-password="$secret_dir/check-password"
)
```

Back up the credentials and the database volume. PostgreSQL applies the bundled
initialization SQL and admin password only on a new data directory. Changing the
Secret or SQL later does not rotate database passwords or migrate an existing
volume.

### 3. Register the Git source and verify

The default Git source is public. For that source, skip `.env` and the Git
Secret and go straight to applying the bootstrap manifest below.

For private GitHub access over HTTPS, add `spec.secretRef.name: platform-git-auth`
to the `GitRepository` in the bootstrap manifest and create an expiring fine-grained personal
access token restricted to this repository with **Contents: Read-only**. Use
your GitHub login as `username` and the token (not your GitHub password) as
`password`. If an organization owns the repo, make sure the token is approved
under its policy. The bootstrap manifest targets this repo's `main` branch;
edit the URL and branch there if using a different Git host or ref. Don't put
credentials in the URL. Use a Git host reachable even when the platform is down.

From the repository root, create `.env` only if it doesn't already exist:

```bash
(umask 077; set -C; cat .env.example > .env)
chmod 600 .env
```

Edit `.env` with the two real values as plain `key=value` lines, without shell
quotes. `.env` is gitignored; don't source it, print it, or commit it. Load it
into a Secret in the same namespace as the `GitRepository`:

```bash
kubectl -n flux-system create secret generic platform-git-auth \
  --from-env-file=.env --dry-run=client -o yaml \
  | kubectl apply --server-side -f -
```

Apply the bootstrap manifest for either a public or private repository:

```bash
kubectl apply -f bootstrap/platform-sync.yaml

kubectl -n flux-system get gitrepositories,kustomizations
kubectl -n platform get pods,pvc,svc,ingress
```

Look for `Ready=True` on both Flux resources. On failure, use `kubectl -n
flux-system describe gitrepository platform-source` to inspect the source
status. To rotate a private token, update `.env` and rerun the Secret command.
Flux uses the
Kubernetes Secret, not the local file, after bootstrap; protect access to both.

Pruning is initially disabled so removing a manifest from Git won't automatically
remove the platform workloads. Review backups and retention before changing that
setting or deleting the `platform` namespace.

From a LAN client using normal DHCP-provided DNS:

```bash
dig postgres-check.platform.arpa A +short
curl --fail --show-error http://postgres-check.platform.arpa/health
```

Expect `192.168.0.241` for DNS and HTTP 200 with `[{"ok":1}]`. To isolate
Traefik routing from client DNS, use
`curl --fail --resolve postgres-check.platform.arpa:80:192.168.0.241 http://postgres-check.platform.arpa/health`.
If that works but the normal lookup doesn't, check the client resolver and deploy
the LAN DNS recursion-availability fix before retrying.

## Migrating from Fleet

Changing `helmfile.yaml` does not automatically uninstall the removed Fleet
releases: `helmfile sync` operates on releases declared in the current state
and will not remove Fleet merely because its declarations disappeared. Do not
blindly delete Fleet CRDs, namespaces, or custom resources; they may represent
active workload definitions or data.

For an existing installation, first inventory Fleet releases, CRDs, custom
resources, managed workloads, and any Fleet Git repositories/bundles. Decide
whether to preserve, transfer, or retire each workload. If transferring, define
and review equivalent Flux sources/reconciliation resources and verify the
workloads are healthy and ownership/reconciliation will not conflict. Only then
uninstall Fleet releases deliberately (for example, after reviewing the
specific `helm uninstall` targets), and remove Fleet CRDs/custom resources only
after confirming they are no longer needed. Back up state and use a staged
migration; this change does not perform a migration or choose a Git repository.

## Adding releases

Declare follow-up Helm releases in the root Helmfile with a namespaced
`needs` reference on `flux-system/flux` so they wait for Flux. For plain
Kubernetes resources that do not need their own Helm release, a local chart can
be used and included as a Helmfile release.

## Network prerequisites

- The k3s node is `192.168.0.50`.
- The LAN uses the same Layer 2 network as that node and the clients that need
  to reach services.
- DHCP is configured for `192.168.0.2–192.168.0.220`.
- Reserve and verify that **every address** in `192.168.0.240–192.168.0.245`
  is free of DHCP leases, static assignments, and other devices before use.
  The range must be reachable on the node's Layer 2 network. MetalLB's L2
  advertisements answer ARP for service addresses; they do not route the range
  across networks.

k3s's bundled ServiceLB can compete for `LoadBalancer` services. Before
installing, disable it in the k3s **server** configuration by merging
`disable: [servicelb]` into the existing configuration (commonly
`/etc/rancher/k3s/config.yaml`). Do not replace the file or discard existing
flags/configuration: preserve the current settings and add `servicelb` to any
existing `disable` list. If the setting is supplied as a server command-line
flag instead, preserve the other flags and add the corresponding disable flag.
Restart the k3s server after changing it, and confirm the node returns Ready
before continuing. Do not disable Traefik for this setup: its `LoadBalancer`
service can acquire an address from MetalLB.

## LAN DNS and ingress

| Address | Role |
| --- | --- |
| `192.168.0.243` | LAN DNS: MetalLB exposes TCP and UDP port 53 and sends queries to port 1053 on the existing CoreDNS pods. |
| `192.168.0.241` | Traefik: HTTP/HTTPS ingress. The `lan-ingress` pool pins the Service to this address. |

The LAN listener answers `*.apps.arpa` and `*.platform.arpa` with the
Traefik IP and forwards other queries to `1.1.1.1`. Local replies advertise
recursion availability (`ra`) so clients such as `nslookup` accept them; the
local zones are still answered directly, never forwarded. Kubernetes DNS keeps
its existing listener and config.

`apps.arpa` and `platform.arpa` are local overrides, not public delegations.
Only `home.arpa` is designated for home networks under `.arpa`.
If you control both `apps.com` and `platform.com` and want the LAN to override
those zones instead, change [`charts/lan-network/values.yaml`](charts/lan-network/values.yaml):

```yaml
zones:
  - apps.com
  - platform.com
```

If you own a single domain, using an `apps` and a `platform` subdomain under it
also works. Use the same names in Ingress rules and test commands. If you change
the Traefik IP, update both the chart value and the `lan-ingress` pool.

### 1. Check the existing cluster and IPs

```bash
kubectl config current-context
kubectl get nodes
kubectl get services -A -o wide
kubectl -n kube-system get deployment coredns traefik
kubectl -n kube-system get configmap coredns -o yaml
kubectl -n kube-system get configmap coredns-custom -o yaml
kubectl -n kube-system get helmchartconfig traefik -o yaml
```

Confirm the Corefile imports `/etc/coredns/custom/*.server`, the CoreDNS
Deployment mounts the optional `coredns-custom` ConfigMap, and the CoreDNS pods
use label `k8s-app: kube-dns`. If either the `coredns-custom` ConfigMap or the
`traefik` HelmChartConfig already exists, **stop and merge the existing content
and ownership deliberately**; don't overwrite it. `NotFound` for those two
optional objects is fine. Before reallocating `.241` and `.243` from the original
pool, confirm no other Service or device is using them. Moving an already-live
Traefik address can temporarily interrupt ingress. If MetalLB keeps an old
allocation, inspect Service events and MetalLB logs before deliberately releasing
and reallocating it in a maintenance window.

### 2. Render and install

```bash
helm lint charts/metallb-config charts/lan-network
helm template lan-network charts/lan-network --namespace kube-system
helmfile -l name=lan-network sync --include-transitive-needs
kubectl -n kube-system get service lan-dns traefik
kubectl -n kube-system logs deployment/coredns --tail=50
```

The selected sync installs MetalLB, its pools, and LAN networking without
starting the Flux release. Expect `lan-dns` to show `.243` and `traefik` to show
`.241`. The k3s chart controller and CoreDNS config reload are asynchronous;
allow time after Helmfile returns, and review their status before relying on DNS.
The MetalLB release uses client-side updates with Helm 4 to avoid a field
ownership conflict with the CA bundle injected by MetalLB. If an earlier sync
hit that conflict, rerun the selected sync with the corrected Helmfile; do not
delete the CRDs or force ownership of the webhook CA.

### 3. Test cluster DNS, LAN DNS, and ingress

From an existing pod with a DNS tool, verify `kubernetes.default.svc.cluster.local`
still resolves through the pod's default resolver (adjust the suffix if the
cluster uses a custom domain). From a separate LAN device, run:

```bash
dig @192.168.0.243 demo.apps.arpa A +short
dig @192.168.0.243 grafana.platform.arpa A +short
dig @192.168.0.243 example.org A +short
dig @192.168.0.243 example.org A +tcp +short
```

The first two should return `192.168.0.241`; the last two should return public
addresses. Run `dig @192.168.0.243 demo.apps.arpa A` without `+short` to check
that the local reply includes the `ra` flag, then run `nslookup demo.apps.arpa`
to check the client's default resolver path. The DNS records do not deploy those apps. To test HTTP, point a test
Ingress (`ingressClassName: traefik`, host `demo.apps.arpa`) at a running
`ClusterIP` test service. Once the client receives `.243` via DHCP, use
`curl http://demo.apps.arpa` from that client; no IP or custom port is needed.

Keep DHCP Primary DNS at `.243` and Secondary blank. Do not port-forward DNS
from the WAN. If public lookups fail, check that CoreDNS pods can reach the
configured upstream over TCP and UDP 53. The LAN also loses public DNS during a
cluster outage. To recover client internet DNS, temporarily restore a working
public resolver in DHCP and renew leases. See [Uninstall](#uninstall) to remove
only the LAN customization or the whole stack.

## Shared LAN TLS

The `lan-network` chart manages Traefik's `default` TLSStore in `kube-system`.
It reads one TLS Secret, `lan-wildcard-tls`, for `*.platform.arpa` and `*.apps.arpa`.
Traefik must have its `TLSStore` CRD installed, and it uses only one store named
`default` across its watched namespaces. If a default store already exists and
isn't owned by `lan-network`, merge the configuration deliberately rather than
creating a duplicate or replacing somebody else's configuration.

```bash
kubectl get crd tlsstores.traefik.io
kubectl get tlsstores.traefik.io -A
```

### Generate and provision the shared certificate

If you already have a trusted LAN CA, issue a server certificate with both DNS
SANs and skip generating a new CA. Otherwise, run this once in a shell with
`openssl` to create a password-protected CA and sign a wildcard certificate.
Use a new private directory so the command cannot overwrite older keys:

```bash
(
  set -eu
  umask 077
  cert_dir="$HOME/.local/share/k3s-lan-tls"
  mkdir -p "$HOME/.local/share"
  mkdir "$cert_dir"
  cd "$cert_dir"
  openssl req -x509 -newkey rsa:3072 -sha256 -days 3650 \
    -subj '/CN=k3s LAN Root CA' \
    -addext 'basicConstraints=critical,CA:TRUE,pathlen:0' \
    -addext 'keyUsage=critical,keyCertSign,cRLSign' \
    -keyout ca.key -out ca.crt
  openssl req -new -newkey rsa:3072 -nodes -sha256 \
    -subj '/CN=*.platform.arpa' -keyout tls.key -out tls.csr
  cat > server.ext <<'EOF'
  basicConstraints=critical,CA:FALSE
  keyUsage=critical,digitalSignature,keyEncipherment
  extendedKeyUsage=serverAuth
  subjectAltName=DNS:*.platform.arpa,DNS:*.apps.arpa
EOF
  openssl x509 -req -in tls.csr -CA ca.crt -CAkey ca.key -CAcreateserial \
    -sha256 -days 90 -extfile server.ext -out tls.crt
)
```

Upload only the wildcard **server** certificate and key, never the CA private
key. Run this with the intended kubeconfig from the repository root:

```bash
cert_dir="$HOME/.local/share/k3s-lan-tls"
kubectl -n kube-system create secret tls lan-wildcard-tls \
  --cert="$cert_dir/tls.crt" --key="$cert_dir/tls.key" \
  --dry-run=client -o yaml | kubectl apply --server-side -f -
helmfile -l name=lan-network sync
```

On a fresh cluster use `helmfile sync` as described in the bootstrap checklist
instead of the targeted update. Keep `ca.key` offline and both private keys out
of Git. Install only the public `ca.crt` in each client's trust store once.
Renew the leaf before it expires using the same CA and update the same Secret;
Traefik watches the Secret and clients do not need to re-trust the CA.

### Use shared TLS on an app Ingress

Set `ingressClassName: traefik`, use a hostname such as `myapp.apps.arpa`, and
add these Ingress annotations. Do not set `spec.tls[].secretName`; that would
select a per-app certificate instead of relying on the default store.

```yaml
traefik.ingress.kubernetes.io/router.entrypoints: websecure
traefik.ingress.kubernetes.io/router.tls: "true"
```

The wildcard covers one label (`myapp.apps.arpa`, not `api.myapp.apps.arpa`).
Each app still needs a matching Ingress rule and backend Service. Existing HTTP
routes and Ingresses with their own certificates are not migrated automatically.

## Headlamp: Kubernetes and Flux dashboard

[`platform/headlamp/`](platform/headlamp/) installs upstream Headlamp and the Flux
plugin with the existing Flux helm-controller. A one-shot init container copies
in the plugin; no extra operator, sidecar, or persistent volume is needed.
Headlamp lets you inspect Flux sources, revisions, and reconciliation status,
then drill into workloads, events, and logs. The viewer token uses Kubernetes
read-only RBAC (including this Flux install's aggregated `view` permissions)
and can read pod/node metrics. It cannot read Secrets or edit resources.

After the changes are committed and pushed to the tracked branch, verify that
Flux installed Headlamp, then open a local tunnel:

```bash
kubectl -n platform get helmrelease headlamp
kubectl -n platform rollout status deploy/headlamp
kubectl -n platform port-forward --address 127.0.0.1 svc/headlamp 8081:80
```

In a separate terminal, mint a short-lived login token:

```bash
kubectl -n platform create token headlamp-viewer --duration=1h
```

Open <http://127.0.0.1:8081>, choose token login, and use the token only in the
local tunnel or on the trusted HTTPS endpoint below.

### Headlamp LAN access

The Traefik Ingress serves <https://headlamp.platform.arpa/> on HTTPS only. The
existing wildcard DNS covers this name, and the old dashboard keeps its own URL.
Headlamp uses its own Kubernetes token login; don't attach the old dashboard's
BasicAuth middleware, since both use the `Authorization` header.

Set up [Shared LAN TLS](#shared-lan-tls) before entering a Kubernetes token;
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

### Namespace usage and AKS costs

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

## Read-only Flux status page

[`platform/flux-status/`](platform/flux-status/) adds one small status pod, not
another controller or operator. It shows readiness, revisions, and the latest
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
the platform at all, use the CLI health checks below instead.

## Flux health checks

After installation, check that Flux CRDs are established and the source,
kustomize, and helm controllers are Available. Once you add sources and
reconciliation resources, inspect their status, controller logs, and events;
verify repository access and rendered output. Allow for reconciliation time and
tune resources based on observed load and cluster capacity.


