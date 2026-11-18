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
3. Fleet CRDs.
4. Standalone Fleet into `cattle-fleet-system`, after its CRDs are installed
   and ready.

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

## Adding releases

Declare follow-up Helm releases in the root Helmfile with a namespaced
`needs` reference on `cattle-fleet-system/fleet` so they wait for standalone
Fleet. For plain Kubernetes resources that do not need their own Helm release,
a local chart can be used and included as a Helmfile release.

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

## Fleet: standalone versus Rancher

This setup installs Fleet as a standalone in-cluster controller; it does not
install Rancher or require the Rancher UI. Standalone Fleet can manage Git-based
bundles and targets in its own cluster. Rancher provides a UI and centralized
multi-cluster management when that is needed, but it is a separate deployment
and is not required for this single-cluster flow. Do not install Fleet a second
time through Rancher on top of the standalone installation.

After installation, check that the Fleet CRDs are established, the controller
is Available, and the cluster/bundle resources report ready rather than stalled
or errored. For GitOps issues, inspect Fleet resource status, controller logs,
and events; also verify repository access and bundle rendering. Allow for
reconciliation time and tune resource requests/limits, replicas, and
reconciliation settings based on observed load and cluster capacity. Readiness
time and resource needs depend on the cluster and workload; no fixed quantity
or version is guaranteed here.


