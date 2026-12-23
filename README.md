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

Flux is installed as a controller set only; no `GitRepository` or other source
is created automatically. Add a source and a `Kustomization` (or `HelmRelease`)
explicitly when you choose a repository and desired reconciliation workflow.
Flux CRDs are annotated with Helm's `helm.sh/resource-policy: keep`, so chart
uninstall/Helmfile destroy retains them. This does not retain Flux custom
resources automatically, nor does it protect CRDs from manual deletion. Plan
CRD upgrades and eventual cleanup explicitly; remove Flux custom resources and
confirm no controllers or workloads depend on the APIs before manually deleting
retained CRDs.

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

## Flux health checks

After installation, check that Flux CRDs are established and the source,
kustomize, and helm controllers are Available. Once you add sources and
reconciliation resources, inspect their status, controller logs, and events;
verify repository access and rendered output. Allow for reconciliation time and
tune resources based on observed load and cluster capacity.


