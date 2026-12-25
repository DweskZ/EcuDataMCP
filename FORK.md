# Fork notes (dsanchezp18/EcuDataMCP)

This fork hosts a public instance of EcuDataMCP on Oracle Cloud (Always Free).
It follows `DweskZ/EcuDataMCP` `main`; fork-only changes live in this file, in
`docs/ORACLE_INSTANCE.md` and in `.github/workflows/sync-upstream.yml`, so
upstream merges stay conflict-free.

## Hosted endpoint

The Oracle instance has been running since 2026-11-09 on an Always Free
Ampere A1 VM in Bogotá (`sa-bogota-1`):

- MCP: `https://129-38-110-203.sslip.io/mcp`
- Health: `https://129-38-110-203.sslip.io/health`

The hostname is an sslip.io name that resolves to the VM's IP. Clients connect
like this:

```json
{
  "mcpServers": {
    "ecuador-datos": {
      "type": "http",
      "url": "https://129-38-110-203.sslip.io/mcp"
    }
  }
}
```

The VM runs this fork's `main` as the systemd service `ecuador-mcp`. Since
2026-12-25 a systemd timer updates it every hour, fast-forward only, and rolls
back when the new commit does not come up. To update without waiting, on the VM:

```bash
sudo systemctl start ecuador-mcp-update.service
```

Another timer backs up the data directory every day. For both,
see "Actualización automática" and "Respaldo y restauración" in
`docs/ORACLE_INSTANCE.md`.

Render redeploys on every push to this fork's `main` and the VM within about an
hour and a quarter, so they can differ meanwhile. Since 0.16.0, `/health` on both returns `version` and `commit`, the
SHA the server started from. Compare it with this branch:

```bash
git ls-remote https://github.com/dsanchezp18/EcuDataMCP.git refs/heads/main
curl -s https://129-38-110-203.sslip.io/health
curl -s https://ecuador-mcp-lb0s.onrender.com/health
```

Setup details (network rules, proxy, usage logs, and which sources are
reachable from Bogotá) are in `docs/ORACLE_INSTANCE.md`.

### Render settings

The service is `ecuador-mcp` (Docker, free plan) in the Render workspace named
`ecuador-mcp`. Since 2026-12-14 its environment is `MCP_HOST`, `MCP_PORT`,
`MCP_TRANSPORT`, `ECUADOR_MCP_ORIGIN=render` and
`ECUADOR_MCP_PEERS=oracle=https://129-38-110-203.sslip.io/mcp`: multi-origin
routing (`docs/MULTI_ORIGIN.md`), so Render lists every tool and forwards the 9
that only the Bogota VM reaches (Supercias registry, ANDA, electrical
statistics, `get_financials`, `search_ranking`). `ECUADOR_MCP_HIDE_TOOLS` and
`ECUADOR_MCP_HIDE_GEOBLOCKED` are gone; the router hides the two infoMIES tools
and the three SERCOP ones by itself (no origin reaches them). Each call to a tool
that both copies can serve (the auditors, CENACE) picks its origin from what the
copies measure for its source (`sources` in `/health`; `route_orders` shows the
last choice). This also keeps the 37 MB company directory off the free instance,
which it starved before (every `/mcp` call got 503 until a restart).
Going back means deleting the two routing variables and restoring
`ECUADOR_MCP_HIDE_GEOBLOCKED=1`. A deploy leaves `/mcp` at 503 for about a minute
while `/health` is already 200, and three parallel calls can also get the 503
"servidor ocupado".

Oracle runs the same routing from `30-routing.conf` in its systemd drop-in
folder (`ECUADOR_MCP_ORIGIN=oracle`, `ECUADOR_MCP_PEERS=render=...`);
the old `20-hide-tools.conf` is kept as `~/20-hide-tools.conf.bak-20261214`.

## Upstream sync

Nothing syncs this fork automatically. `sync-upstream.yml` only runs when
triggered by hand ("Run workflow" in the Actions tab) and calls GitHub's
merge-upstream API. When an upstream change touches `.github/workflows/*`, the
default `GITHUB_TOKEN` is refused (HTTP 422) and the run fails, so no
`SYNC_TOKEN` secret is configured and none is needed. Sync from your own
machine instead:

```bash
git fetch origin && git switch -c sync-upstream fork/main && git merge origin/main
git push fork sync-upstream    # then open a pull request to the fork's `main`
```

`main` is protected (no force push, CI required), so changes reach it through a
pull request.

The history of both repositories was rewritten on 2026-12-25 and every commit
since 2026-08-30 has a new id. Never merge or push from a clone or branch made
before that date: it would bring the old commits back. Clone again.

This fork's `main` has commits upstream does not, so `gh repo sync` (a
fast-forward) fails here; merge instead, as above, or use "Sync fork > Update
branch" on GitHub.

## Disabled workflows

`Smoke test` (daily) and `Refresh stored answers` (Mondays) are disabled on this
fork; they run on `DweskZ/EcuDataMCP`. To turn one back on, use the Actions tab
or `gh workflow enable "<name>" --repo dsanchezp18/EcuDataMCP`.
