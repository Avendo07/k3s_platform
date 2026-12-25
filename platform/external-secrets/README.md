# External Secrets Operator: generated passwords

Flux installs ESO from the pinned upstream chart `3.0.0` in `platform`. The ESO
controller is scoped to that namespace and does not mint service-account tokens
or process SecretStores, cluster generators, or push secrets. The chart installs
its CRDs and runs the controller, validating webhook, and webhook certificate
controller. It does not need Vault, a SecretStore, or cert-manager to generate
passwords. Use [SOPS](../../bootstrap/SOPS.md) for credentials you already have,
such as an API token a third party issued.

## Install and verify

You need Kubernetes 1.30 or newer and the repo's existing Flux source, Helm and
Kustomize controllers. Check for an existing ESO installation before rolling
this out; don't install a second release over someone else's CRDs or webhooks.
On a new cluster, follow the [bootstrap checklist](../../README.md#bootstrap-a-new-cluster)
including the one-time SOPS key setup. On a running cluster, commit and push the
ESO manifests to the tracked branch. Flux's `platform` reconciliation installs
ESO; no manual Helm install is needed.

```bash
kubectl -n flux-system get kustomization platform
kubectl -n platform wait --for=condition=Ready helmrelease/external-secrets --timeout=5m
kubectl wait --for=condition=Established \
  crd/externalsecrets.external-secrets.io crd/passwords.generators.external-secrets.io \
  --timeout=2m
```

## Run the optional smoke test

From the repository root, register the disposable Flux Kustomization. It depends
on `platform`, so the generator manifests are reconciled only after the
platform HelmRelease is ready. This applies generator declarations, **not** a
Secret or a credential from the workstation:

```bash
kubectl apply -f bootstrap/eso-smoke.yaml
kubectl -n platform wait --for=condition=Ready externalsecret/eso-smoke --timeout=2m
kubectl -n platform get secret eso-smoke-auth
```

If it isn't ready, inspect `kubectl -n flux-system describe kustomization eso-smoke`
and `kubectl -n platform describe externalsecret eso-smoke` if the latter exists.
The generated Secret contains a `password` key. If an authorized operator needs
to log in, retrieve the value on a private terminal, not in chat, logs, or Git:

```bash
kubectl -n platform get secret eso-smoke-auth -o jsonpath='{.data.password}' | base64 --decode
```

Remove the disposable test with `kubectl delete -f bootstrap/eso-smoke.yaml`.
Its Kustomization prunes the generator and ExternalSecret; the test Secret is
owned by the ExternalSecret and Kubernetes garbage-collects it.

## Use for an app

Copy the pattern in [`smoke/password.yaml`](smoke/password.yaml) into a
Flux-reconciled app directory. Give the generator, ExternalSecret, and target
unique names. Keep the workload, `Password` and `ExternalSecret` together in
`platform`; the controller does not manage other namespaces. Put these resources
in a Kustomization that depends on `platform`, not in the same reconciliation
that installs ESO, so new cluster bootstraps don't try to apply CRs before the
CRDs exist. If a Kustomization also contains SOPS-encrypted files it needs its
own `spec.decryption` setting; Flux dependencies do not inherit it.

Reference `<target name>` through `secretKeyRef` with key `password`, or mount
the Secret as a file. Kubernetes waits for required Secrets before starting a
container. App pods need no Secret-writing RBAC and no generator init container.
`CreatedOnce` avoids scheduled regeneration, but does **not** make the Secret a
backup: ESO can regenerate a deleted or modified target, and deleting an owning
ExternalSecret can delete the target too. For a stateful app, back up its
credentials and coordinate rotation with the application. Never point a
Password generator at the existing `postgres-auth` Secret; the database was
initialized with its current values.
