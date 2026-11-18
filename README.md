# k3s-platform

Install MetalLB and standalone Fleet into the Kubernetes cluster selected by
`kubectl`'s current context:

```bash
./install.sh
```

The installer checks for `kubectl` and Helm, installs MetalLB, applies the LAN
address pool and Layer 2 advertisement in `config/`, then installs Fleet and
waits for its controller to become available. Review `kubectl config
current-context` and ensure it points to the intended cluster before running.

The optional `apps.sh` is sourced after Fleet is ready. Add follow-up
application deployments there using ordinary `kubectl` or Helm commands.

## ServiceLB warning

k3s's bundled ServiceLB may conflict with MetalLB when assigning
`LoadBalancer` services. The installer warns if it detects existing `svclb`
pods, but does not change k3s host configuration. Resolve any conflict in your
k3s configuration as appropriate for your environment.
