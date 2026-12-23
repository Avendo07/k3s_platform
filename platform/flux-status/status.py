"""Read-only view of Flux reconciliation status."""

import json
import ssl
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

SERVICE_ACCOUNT = Path("/var/run/secrets/kubernetes.io/serviceaccount")
RESOURCES = (
    ("GitRepository", "source.toolkit.fluxcd.io/v1", "gitrepositories"),
    ("Kustomization", "kustomize.toolkit.fluxcd.io/v1", "kustomizations"),
    ("HelmRelease", "helm.toolkit.fluxcd.io/v2", "helmreleases"),
)


def list_resources(api, resource):
    url = f"https://kubernetes.default.svc/apis/{api}/namespaces/flux-system/{resource}"
    token = (SERVICE_ACCOUNT / "token").read_text().strip()
    context = ssl.create_default_context(cafile=str(SERVICE_ACCOUNT / "ca.crt"))
    request = Request(url, headers={"Authorization": f"Bearer {token}"})
    with urlopen(request, context=context, timeout=3) as response:
        return json.load(response)["items"]


def render_row(kind, item):
    status = item.get("status", {})
    ready = next((c for c in status.get("conditions", []) if c["type"] == "Ready"), {})
    if item.get("spec", {}).get("suspend"):
        readiness = "Suspended"
    elif ready and ready.get("observedGeneration") != item["metadata"].get("generation"):
        readiness = "Pending (new generation)"
    else:
        readiness = {"True": "Ready", "False": "Not ready"}.get(ready.get("status"), "Unknown")
    revision = (status.get("lastAppliedRevision") or status.get("artifact", {}).get("revision")
                or status.get("lastAttemptedRevision") or "—")
    fields = (kind, item["metadata"]["name"], readiness, revision, ready.get("message") or "—")
    return "<tr>" + "".join(f"<td>{escape(value)}</td>" for value in fields) + "</tr>"


def render_page():
    rows = []
    for kind, api, resource in RESOURCES:
        try:
            items = list_resources(api, resource)
        except (URLError, OSError, ValueError, KeyError):
            rows.append(f'<tr><td>{kind}</td><td colspan="4">Unable to list resources</td></tr>')
            continue
        if not items:
            rows.append(f'<tr><td>{kind}</td><td colspan="4">No resources</td></tr>')
        rows.extend(render_row(kind, item) for item in items)
    return ("<!doctype html><html lang='en'><meta charset='utf-8'><title>Flux status</title>"
            "<h1>Flux status</h1><p>Read-only snapshot of flux-system. Reload to refresh.</p>"
            "<table><thead><tr><th>Kind</th><th>Name</th><th>Readiness</th>"
            "<th>Revision</th><th>Message</th></tr></thead><tbody>"
            + "".join(rows) + "</tbody></table></html>")


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        host = self.headers.get("Host", "").partition(":")[0]
        if host not in {"localhost", "127.0.0.1", "flux-status.platform.arpa"}:
            self.send_error(400)
            return
        if self.path != "/":
            self.send_error(404)
            return
        body = render_page().encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
