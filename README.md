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
   [`postgres-auth`](platform/postgres/README.md#create-the-database-credentials-once) Secret. Headlamp
   uses the shared LAN certificate. The legacy custom dashboard still uses
   [`flux-status-auth` and `flux-status-tls`](platform/flux-status/README.md).
   The default Git source is public and needs no Secret. For a private source,
   [configure its Git Secret](#register-the-git-source-and-verify) first.
4. **Start reconciliation.** Provision the one-time [SOPS age identity](bootstrap/SOPS.md#one-time-cluster-setup)
   in `flux-system/sops-age`. Then apply the bootstrap manifest and check the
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
after the CRDs and [SOPS age identity](bootstrap/SOPS.md) are ready and, for a
private source, the Git credential Secret is in place. This registers the
repository and reconciles `platform/` and `credentials/`; no Flux CLI is
required. `platform` installs ESO, then `platform-credentials` applies
[generator declarations](platform/external-secrets/README.md) from Git.
Developers can
[encrypt app credentials with the public recipient](bootstrap/SOPS.md#developer-workflow)
without needing cluster access.
Flux CRDs are annotated with Helm's `helm.sh/resource-policy: keep`, so chart
uninstall/Helmfile destroy retains them. This does not retain Flux custom
resources automatically, nor does it protect CRDs from manual deletion. Plan
CRD upgrades and eventual cleanup explicitly; remove Flux custom resources and
confirm no controllers or workloads depend on the APIs before manually deleting
retained CRDs.

### Register the Git source and verify

Provision the [SOPS age identity](bootstrap/SOPS.md#one-time-cluster-setup)
before applying the bootstrap manifest. The default Git source is public, so
it doesn't require `.env` or a separate Git credential Secret.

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

Look for `Ready=True` on `platform-source`, `platform`, and
`platform-credentials`. On failure, use `kubectl -n
flux-system describe gitrepository platform-source` to inspect the source
status. To rotate a private token, update `.env` and rerun the Secret command.
Flux uses the Kubernetes Secret, not the local file, after bootstrap; protect access to both.

Pruning is disabled for `platform` workloads. It is enabled for
`platform-credentials`, so removing a credential declaration can also delete
its owned Secret. Review backups and retention before removing production
credentials or deleting the `platform` namespace.

## Platform applications

Flux reconciles [`platform/`](platform/). See each component's README for its
setup, access, and verification steps:

| Component | Address | Instructions |
| --- | --- | --- |
| PostgreSQL | `postgres.platform:5432` (cluster only) | [Storage, credentials, and verification](platform/postgres/README.md) |
| PostgreSQL smoke check | `http://postgres-check.platform.arpa/health` | [DNS, ingress, and database check](platform/postgres-check/README.md) |
| Headlamp | `https://headlamp.platform.arpa/` | [Setup, login tokens, and metrics](platform/headlamp/README.md) |
| Legacy Flux status page | `https://flux-status.platform.arpa/` | [Setup and authentication](platform/flux-status/README.md) |
| External Secrets Operator | No LAN endpoint | [Generated passwords and smoke test](platform/external-secrets/README.md) |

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

## Flux health checks

After installation, check that Flux CRDs are established and the source,
kustomize, and helm controllers are Available. Once you add sources and
reconciliation resources, inspect their status, controller logs, and events;
verify repository access and rendered output. Allow for reconciliation time and
tune resources based on observed load and cluster capacity.


