# Deferred work

The app registry and example under `apps/` are intentionally excluded from these commits, and the platform bootstrap does not reconcile that directory. The tasks below are for a later pass.

## Git-only app onboarding

- [ ] Make `apps/manifest.yaml` the actual admin-reviewed catalog: one entry per app with a name, Git URL, revision (branch or commit), chart path, and optional secrets path. Replace the copy-and-edit procedure in `apps/README.md`.
- [ ] Build a platform-owned onboarding chart that turns each entry into a namespace, scoped service accounts and RBAC, a Flux `GitRepository`, an optional SOPS-decrypting Flux `Kustomization`, and a `HelmRelease`. When a secrets path is configured, order initial Helm deployment after secret reconciliation. Keep secret values out of Helm values and release history; charts should reference existing Secrets by name.
- [ ] Protect the platform catalog with administrator review and test the namespace boundary. An approved app repo can run code and access Secrets in its own namespace even without a kubeconfig. Verify that an app cannot grant itself extra RBAC, create cluster-scoped resources, or reach another app's Secrets. Decide how to provision and rotate read-only Git credentials if private sources are needed.

## SOPS setup and developer workflow

- [ ] Complete the one-time [SOPS bootstrap](bootstrap/SOPS.md): reuse the cluster's age identity if one already exists, back it up securely, verify `flux-system/sops-age` contains the matching private identity, and publish only `bootstrap/sops-age.pub` through a trusted channel. The public recipient file is not present in the checkout. Keep the private key out of Git and container images.
- [ ] Provide an app-repo `.sops.yaml` example with the public recipient and rules that encrypt only `data` and `stringData`. Document native SOPS as the default, including the third-party API key example, how to replace a whole credential file with only the public recipient, and how to roll workloads that consume the key via environment variables. Keep plaintext outside the checkout.
- [ ] Keep the [Docker helper](tools/README.md) optional, with the public recipient mounted read-only at runtime rather than rebuilding an image per cluster. Build the image and verify a disposable encrypt/decrypt round trip with real SOPS for both stdin and read-only file input. The Python checks passed earlier; the image build and end-to-end round trip were not verified.

## Pilot and credential lifecycle

- [ ] After building the catalog, add a reviewed Flux entry point for it in a non-production cluster. Verify both the platform and app Flux paths. Register one pilot app through the catalog and use a disposable vendor key. **Done when:** after one reviewed registration, a developer with no kubeconfig can deploy the app and replace the key by committing to the app repo alone.
- [ ] Verify the [ESO password generator](platform/external-secrets/README.md) smoke test in-cluster, including that routine reconciliation does not replace a generate-once password. Use ESO generation only for credentials that can safely originate in the cluster; vendor-issued keys should use SOPS or an existing secret manager.
- [ ] For generated credentials tied to persistent state, agree on and test recovery and rotation before production use. Regenerating a Kubernetes Secret does not change the password inside a database. Use a tested backup or an external source of truth for credentials that cannot safely be regenerated; no blanket Vault rollout is needed.

## Earlier deferred investigation

- [ ] Revisit the reported `false` status if it still occurs. The supplied `kubectl` output showed both `postgres-check` and `flux-status` Deployments ready and the Flux `platform` Kustomization `Ready=True`. Identify the exact UI field or check reporting `false`, then compare what it reads against the live Flux condition before changing anything. Headlamp was reported working and was explicitly left as-is.
