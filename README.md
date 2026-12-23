# k3s-platform

This repository uses Helmfile to manage the platform releases in the Kubernetes
cluster selected by the current `kubectl` context (or `KUBECONFIG`). Review the
context with `kubectl config current-context` and verify the selected kubeconfig
and cluster before running any command that changes the cluster.

## Install

```bash
helmfile sync
```

The root `helmfile.yaml` declares the release dependencies and installs them in
order:

1. MetalLB into `metallb-system`.
2. The local `metallb-config` chart, which configures MetalLB's address pool and
   Layer 2 advertisement.
3. Flux 2 into `flux-system`, after `metallb-config` is ready. The chart
   installs Flux CRDs and the source, kustomize, and helm controllers. Image
   automation, image reflection, and notification controllers are disabled to
   keep the installation small.

The `needs` relationships and readiness waits ensure dependent releases are not
started before their prerequisites are ready. Helmfile and `kubectl` should
continue to target the intended cluster throughout.

## Remove

```bash
helmfile destroy
```

Helmfile destroys the declared releases in reverse dependency order. This is a
destructive cluster operation: removing releases can remove CRDs, namespaces,
and resources or data managed through them. Back up anything important before
destroying the stack. Some resources, namespaces, or data may remain, depending
on ownership and Kubernetes deletion behavior; inspect the cluster afterward
rather than assuming destroy leaves it unchanged or completely clean.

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

## Flux health checks

After installation, check that Flux CRDs are established and the source,
kustomize, and helm controllers are Available. Once you add sources and
reconciliation resources, inspect their status, controller logs, and events;
verify repository access and rendered output. Allow for reconciliation time and
tune resources based on observed load and cluster capacity.


