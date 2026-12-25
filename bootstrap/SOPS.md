# Flux secrets with SOPS and age

Use SOPS for secrets a developer already has, such as an API key or application
password. Flux decrypts the manifest during reconciliation and creates a normal
Kubernetes Secret. SOPS does not generate passwords; it does not require Vault,
ESO, or another in-cluster controller. The existing PostgreSQL and dashboard
Secrets are not migrated by this setup.

## One-time cluster setup

Use the intended kubeconfig. Install `sops` and `age` on Manjaro if needed:

```bash
sudo pacman -Syu --needed sops age
kubectl config current-context
```

Once Helmfile has installed Flux into `flux-system`, generate an identity from
the repository root. If an identity already exists for this cluster, reuse it;
do not generate a different one for the same encrypted files. Back up the
private identity securely outside Git before using it for real credentials.

```bash
(
  set -eu
  umask 077
  key_dir="$HOME/.local/share/k3s-sops"
  mkdir -p "$key_dir"
  age-keygen -o "$key_dir/flux.agekey"
  kubectl -n flux-system create secret generic sops-age \
    --from-file=flux.agekey="$key_dir/flux.agekey"
  age-keygen -y "$key_dir/flux.agekey" > bootstrap/sops-age.pub
)
```

If the Kubernetes Secret already exists or setup was interrupted, verify which
identity belongs to the cluster before retrying; never overwrite it blindly.
`bootstrap/sops-age.pub` contains only the public `age1...` recipient and is
safe to review and commit. **Never share or commit `flux.agekey`.** Use the
same backed-up identity to restore access on a replacement cluster. A different
cluster key cannot decrypt the existing files unless its recipient is added by
someone who can decrypt them.

For a new cluster, apply [`platform-sync.yaml`](platform-sync.yaml) after the
key Secret exists, as in the [bootstrap checklist](../README.md#bootstrap-a-new-cluster).
For an existing cluster, enable decryption on just the live `platform`
Kustomization (this does not change its Git source):

```bash
kubectl -n flux-system patch kustomization platform --type=merge \
  -p '{"spec":{"decryption":{"provider":"sops","secretRef":{"name":"sops-age"}}}}'
kubectl -n flux-system get kustomization platform
```

Pushing the bootstrap manifest alone won't update the live Kustomization:
Flux reconciles `./platform`, not `./bootstrap`. Enable decryption before
merging the first encrypted Secret.

## Developer workflow

Developers need `sops` and the **public** recipient (`bootstrap/sops-age.pub`),
not the cluster's decryption key, credentials, or kubeconfig. The example below
uses `kubectl` only to render YAML locally. Pick an app directory already
included by Flux. Create the encrypted file there and list it under `resources:`
in that directory's `kustomization.yaml` (the Secret and workload must be in
the same namespace).

From the repository root, run this in Bash. Replace `app_dir` with the real
app directory, and `app-auth` with your chosen Secret name. Enter the password
at the hidden prompt; it isn't written to a plaintext manifest or passed as a
command-line argument. This example refuses to overwrite an existing file.

```bash
(
  set -euo pipefail
  set +x
  umask 077
  app_dir=platform/my-app
  out="$app_dir/app-auth.sops.yaml"
  recipient=$(cat bootstrap/sops-age.pub)
  test -d "$app_dir"
  test ! -e "$out"
  IFS= read -r -s -p 'Application password: ' password
  printf '\n' >&2
  test -n "$password"
  encrypted=$(printf '%s' "$password" | \
    kubectl --kubeconfig=/dev/null -n platform create secret generic app-auth \
      --from-file=password=/dev/stdin --dry-run=client -o yaml | \
    sops encrypt --age "$recipient" --encrypted-regex '^(data|stringData)$' \
      --input-type yaml --output-type yaml /dev/stdin)
  unset password
  set -C
  printf '%s\n' "$encrypted" > "$out"
)
```

Reference the generated Secret from the workload, for example in the
container's `env:` list:

```yaml
- name: APP_PASSWORD
  valueFrom:
    secretKeyRef:
      name: app-auth
      key: password
```

Review the staged file before committing: Secret values must be `ENC[...]`,
and there should be a `sops` metadata section. Never commit the cleartext or
just base64-encoded version, and don't apply the encrypted file with `kubectl`.
Once merged, Flux decrypts it and applies the normal Secret automatically.
Changes to Secret-backed environment variables require a workload restart or
rollout to be picked up by running pods. For database credentials, coordinate
rotation with the database itself.

The public recipient is enough to **create** a new encrypted file or replace
one when you know all its new values. It cannot decrypt or edit existing values.
On Linux, this recipe uses `/dev/stdin`; for other environments use the upstream
[SOPS workflow](https://fluxcd.io/flux/guides/mozilla-sops/#encrypting-secrets-using-age)
with restricted temporary storage outside the checkout.

## Example: third-party API key

If a provider gives you an API key, use **SOPS, not the ESO password generator**.
Enter the provider-issued key at the hidden prompt below. Another developer can
run the same workflow with only the public age recipient; no cluster access is
needed. From the repository root in Bash, change `app_dir` and `namespace` to
match your app. This example assumes `platform/my-app` already exists.

```bash
(
  set +x
  set -euo pipefail
  umask 077
  app_dir=platform/my-app
  namespace=platform
  out="$app_dir/vendor-api.sops.yaml"
  recipient=$(cat bootstrap/sops-age.pub)
  test -d "$app_dir"
  test ! -e "$out"
  IFS= read -r -s -p 'Third-party API key: ' api_key
  printf '\n' >&2
  test -n "$api_key"
  encrypted=$(printf '%s' "$api_key" | \
    kubectl --kubeconfig=/dev/null -n "$namespace" create secret generic vendor-api \
      --from-file=api-key=/dev/stdin --dry-run=client -o yaml | \
    sops encrypt --age "$recipient" --encrypted-regex '^(data|stringData)$' \
      --input-type yaml --output-type yaml /dev/stdin)
  unset api_key
  set -C
  printf '%s\n' "$encrypted" > "$out"
)
```

Add `- vendor-api.sops.yaml` under `resources:` in the app's
`kustomization.yaml`. In the app container's `env:` list, reference the Secret
in the same namespace:

```yaml
- name: VENDOR_API_KEY
  valueFrom:
    secretKeyRef:
      name: vendor-api
      key: api-key
```

Commit only the encrypted file and the manifest changes. Verify that the
`api-key` value starts with `ENC[` and that a `sops` metadata section is present.
The Flux Kustomization that applies this directory must have SOPS decryption
enabled. After Flux reports the new revision applied, check that the Secret
exists without printing its value:

```bash
kubectl -n platform get secret vendor-api
```

To rotate the key, get a replacement from the provider, re-encrypt the one-key
Secret with the same name and data key, and publish the replacement ciphertext.
The command above refuses to overwrite a file; remove or move the old encrypted
file locally before rerunning it. Roll out the app so it reads the new environment
variable, verify it works, then revoke the old key if the provider permits overlap.

## First verification

Try the workflow with a disposable value in an included directory, using a
unique Secret name such as `sops-smoke`; don't overwrite any existing Secret.
After Flux applies the commit, check without displaying Secret contents:

```bash
kubectl -n flux-system get kustomization platform
kubectl -n platform get secret sops-smoke
```

Expect `Ready=True` at the pushed revision and a Secret with one data entry.
If decryption fails, inspect `kubectl -n flux-system describe kustomization platform`
and check that the cluster Secret contains the matching identity under a key
ending in `.agekey`. After testing, remove the smoke manifest from Git first;
`prune: false` means an administrator must then delete the disposable Secret
explicitly. No per-app Secret creation command is needed for real deployments.
