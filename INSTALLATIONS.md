# Installation inventory

This records project-related tools observed on the Manjaro host, the requested
packages, and the cluster components declared by this repo. It is not a full OS
package inventory or a claim that the Helm releases have been applied.

## Already present on the host

| Tool | Observed version | Source or evidence |
| --- | --- | --- |
| k3s | `v1.36.5+k3s1` | `/usr/local/bin/k3s`; not registered in pacman under `k3s`. Original installation method not verified. |
| kubectl | `v1.36.5+k3s1` | `/usr/local/bin/kubectl` links to `k3s`; no separate pacman package installed. |

## Requested Manjaro packages

| Package | Repository | Purpose | Installed version (`pacman -Q`) |
| --- | --- | --- | --- |
| `helm` | `extra` | Lint and render charts; install Helm releases. | `4.3.0-1` |
| `helmfile` | `extra` | Orchestrate the repo's day-zero Helm releases. | `1.8.1-1` |
| `bind` | `extra` | Provides `dig` for DNS checks. No need to enable the BIND server. | `9.20.31-1` |

To install or check versions from a local Manjaro terminal:

```bash
sudo pacman -Syu --needed helm helmfile bind
pacman -Q helm helmfile bind
```

## Cluster components

| Component | Owner | Declared version or status |
| --- | --- | --- |
| CoreDNS and Traefik | Bundled k3s components | Reused; verify live status before applying LAN configuration. No second instance is installed by this repo. |
| ServiceLB | Bundled k3s component | Must be disabled on the target server before using MetalLB. |
| MetalLB | `helmfile.yaml` | Chart `0.14.9`; live installation not checked. |
| MetalLB config | `charts/metallb-config` | Local chart `0.1.0`; live installation not checked. |
| LAN network config | `charts/lan-network` | Local chart `0.2.0`; includes the shared Traefik TLS store. |
| Flux 2 | `helmfile.yaml` | Chart `2.20.0`; live installation not checked. |
| Fleet | Former repository configuration | Not installed by the current Helmfile. See the [migration notes](README.md#migrating-from-fleet) to inventory any existing Fleet installation. |
| Former DNS service at `192.168.0.243` | Previous setup | Reported as formerly using Traefik or NGINX; exact DNS component and version not verified. |
