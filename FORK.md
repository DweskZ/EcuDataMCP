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

The VM runs this fork's `main` as the systemd service `ecuador-mcp`, so it only
changes when someone updates it. To update it, on the VM:

```bash
cd ~/EcuDataMCP && git pull && uv sync --no-dev && sudo systemctl restart ecuador-mcp
```

Render redeploys on every push to this fork's `main`; the VM does not, so the
two can drift. After the release that follows 0.15.3, `/health` on both returns
`commit`, the SHA the server started from. Compare it with this branch:

```bash
git ls-remote https://github.com/dsanchezp18/EcuDataMCP.git refs/heads/main
curl -s https://129-38-110-203.sslip.io/health
curl -s https://ecuador-mcp-lb0s.onrender.com/health
```

Setup details (network rules, proxy, usage logs, and which sources are
reachable from Bogotá) are in `docs/ORACLE_INSTANCE.md`.

### Render settings

The service is `ecuador-mcp` (Docker, free plan) in the Render workspace named
`ecuador-mcp`. Its environment has `MCP_HOST`, `MCP_PORT`, `MCP_TRANSPORT` and,
since 2026-12-14, `ECUADOR_MCP_HIDE_TOOLS` (instead of
`ECUADOR_MCP_HIDE_GEOBLOCKED`). The list hides the ANDA and infoMIES tools,
`get_estadistica_electrica`, `get_financials` and `search_ranking` (Render has
no persistent disk for the financials database), and also `search_companias`
and `get_compania_info`: the 37 MB company directory starved the free instance
and every `/mcp` call got 503 until it restarted. `search_auditores` and
`get_auditor_info` are exposed; `search_auditores` answered from Render with the
1,500-row xlsx on 2026-12-14. A deploy leaves `/mcp` at 503 for about a minute
while `/health` is already 200.

## Upstream sync

Nothing syncs this fork automatically. `sync-upstream.yml` only runs when
triggered by hand ("Run workflow" in the Actions tab) and calls GitHub's
merge-upstream API. When an upstream change touches `.github/workflows/*`, the
default `GITHUB_TOKEN` is refused (HTTP 422) and the run fails, so no
`SYNC_TOKEN` secret is configured and none is needed. Sync from your own
machine instead:

```bash
git fetch origin && git merge origin/main && git push fork HEAD:main
```

This fork's `main` has commits upstream does not, so `gh repo sync` (a
fast-forward) fails here; merge instead, as above, or use "Sync fork > Update
branch" on GitHub.

## Disabled workflows

`Smoke test` (daily) and `Refresh stored answers` (Mondays) are disabled on this
fork; they run on `DweskZ/EcuDataMCP`. To turn one back on, use the Actions tab
or `gh workflow enable "<name>" --repo dsanchezp18/EcuDataMCP`.
