# PostgreSQL smoke check

This PostgREST app runs in `platform` and reads a constant from a SQL view
using a non-admin database login. It exposes `/health` through Traefik, not a
database console or application data. Keep this route LAN-only.

Flux deploys the check with `platform/`. Set up [PostgreSQL and its Secret](../postgres/README.md)
first, and verify that Traefik and [LAN DNS](../../README.md#lan-dns-and-ingress)
are working.

## Verify

From a LAN client using normal DHCP-provided DNS:

```bash
dig postgres-check.platform.arpa A +short
curl --fail --show-error http://postgres-check.platform.arpa/health
```

Expect `192.168.0.241` for DNS and HTTP 200 with `[{"ok":1}]`. To isolate
Traefik routing from client DNS, use
`curl --fail --resolve postgres-check.platform.arpa:80:192.168.0.241 http://postgres-check.platform.arpa/health`.
If that works but the normal lookup does not, check the client resolver and the
[LAN DNS configuration](../../README.md#lan-dns-and-ingress).
