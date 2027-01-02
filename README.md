# mcpo-stack

Docker compose stack for the mcpo services plus helper services on a dedicated LAN host:

| Service | Port | Purpose |
|---|---|---|
| `mcpo-smarthome` | 8001 | Home Assistant MCP tools (upstream for the converter) |
| `mcpo-personal` | 8002 | Google Workspace MCP tools |
| `mcpo-workstation` | 8003 | GitHub & Context7 MCP tools |
| `mcpo-memory` | 8004 | Shared household memory pool (`memory.db`), read/write |
| `mcp-memory-readonly` | 8008 | Read-only view of the same `memory.db` – `MEMORY_TOOLS` drops the write tools from the registry, so they cannot be called even directly; give this connector to shared/guest and voice-satellite entries |
| `mcp-memory-stefan` | 8005 | Private memory for one person (`stefan.db`) – attach only to that person's OWUI entries |
| `mcp-memory-valerie` | 8006 | Private memory for another person (`valerie.db`) – attach only to that person's entry |
| `mcp-memory-coding` | 8007 | Project/coding knowledge only (`coding.db`: bench results, patterns, decisions – no personal/household facts); safe to attach to a cloud-backed assistant |
| `openapi-converter` | 9099 | Converts an mcpo OpenAPI 3.1 schema to 3.0.3 for Open WebUI and proxies tool calls ([source](https://github.com/szsifko/mcpo-openapi-converter)) |
| `internet-fetch` | 8010 | SSRF-safe web page loader for the Open WebUI connector "Internet" ([source](https://github.com/szsifko/mcpo-internet-fetch)) |
| `chromium-viewer` | 8012 | Headless Chromium renderer for JavaScript-heavy pages and screenshots; consumed through an nginx route, same pattern as `internet-fetch` ([source](https://github.com/szsifko/mcpo-chromium-viewer)) |
| `mcpo-cerebrum` | 8020 | SSH exec bridge to a dedicated compute node: runs benchmarks/installations there autonomously; dedicated service user, sudoers whitelist, dedicated API key `MCPO_CEREBRUM_KEY` ([source](https://github.com/szsifko/mcpo-cerebrum)) |

> **Placeholders:** host addresses, service usernames and key paths are not stored in this repository.
> They live in `.env` on the deployment host and are referenced as
> `${STACK_HOST_IP}`, `${CEREBRUM_HOST}`, `${CEREBRUM_PORT}`, `${CEREBRUM_USER}`, `${SSH_KEY_PATH}`.

## Required `.env` entries

| Variable | Meaning |
|---|---|
| `MCPO_API_KEY` | shared bearer key for all mcpo services |
| `MCPO_CEREBRUM_KEY` | dedicated key for the exec bridge |
| `STACK_HOST_IP` | host IP the Chromium service binds to, and upstream host for the converter |
| `CEREBRUM_HOST` | compute node address for the SSH bridge |
| `CEREBRUM_PORT` | SSH port on the compute node |
| `CEREBRUM_USER` | dedicated service user on the compute node |
| `SSH_KEY_PATH` | private key path inside the `mcpo-cerebrum` container |

`.env`, `config*.json` and `secrets/` are git-ignored; no key material is ever committed.

Memory isolation note: the memory instances share the same API key – privacy comes from **separate
database files plus connector-to-entry mapping** in Open WebUI, not from the key. Dedicated
per-instance keys remain an optional hardening step. `mcp-memory-readonly` is the one exception to
"separate database files": it serves the same `memory.db` as `mcpo-memory`, just without the write
tools, so it can be handed to clients that must not write.

Naming convention: `mcpo-*` containers run the **MCP OpenAPI Proxy** (mcpo); `mcp-*` names refer to
standalone **MCP servers** such as `mcp-memory-sqlite` (the memory services follow the `mcp-*` service
naming of their spec despite proxying through mcpo).

## Host layout assumed

```
/opt/mcpo/                       <- this file lives here (together with config-*.json, .env, github-mcp-server)
/opt/mcpo/cerebrum/              <- id_ed25519 (private key for the service user) + compute-node extras (read-only mount)
/opt/mcpo-openapi-converter/     <- git clone of the converter repo
/opt/mcpo-internet-fetch/        <- git clone of the fetch service repo
/opt/mcpo-chromium-viewer/       <- git clone of the render service repo
/opt/mcpo-cerebrum/              <- git clone of the exec bridge repo
/opt/mcp-memory-sqlite/          <- memory configs (config-memory.json, config-memory-stefan.json,
                                    config-memory-valerie.json, config-coding.json) + sqlite dist (read-only)
/var/lib/mcp-memory-sqlite/      <- sqlite databases (writable): memory.db, stefan.db, valerie.db, coding.db
```

The config JSON files (`config-*.json`) stay on the host and are **not** part of this repository
because they may contain secrets and upstream URLs. Each per-user config is a copy of
`config-memory.json` with only the DB path swapped. `mcp-memory-readonly` reuses
`config-memory.json` unchanged – it differs only in its `environment` block, which is why no extra
config file is needed.

## Deploy / update

```bash
cd /opt/mcpo
cp docker-compose.yml docker-compose.yml.bak.$(date +%s)   # keep a backup
git pull                                                    # if /opt/mcpo is a proper clone (recommended)
docker compose config | grep -n "8012\|8020"                # verify that .env substitution worked
docker compose up -d --build                                # rebuilds changed services (chromium-viewer included)
# first-time deploy of the per-person memory instances:
docker compose up -d mcp-memory-stefan mcp-memory-valerie mcp-memory-coding
# read-only view of the shared pool:
docker compose up -d mcp-memory-readonly
# DB files are created automatically on first write; directories already exist.
```

If `/opt/mcpo` was set up manually before becoming a clone:

```bash
git clone https://github.com/szsifko/mcpo-stack.git /tmp/mcpo-stack && cp /tmp/mcpo-stack/docker-compose.yml .
docker compose up -d --build
```

Build note: Docker Compose v5 may refuse sibling build contexts (`../mcpo-chromium-viewer`). If so,
allow filesystem entitlements for builds on the host, e.g. `export BUILDX_BAKE_ENTITLEMENTS_FS=0` in
the deploying user's shell profile.

## Verify

```bash
docker ps --format '{{.Names}}\t{{.Status}}' | grep -E 'mcpo|converter|fetch|chromium|cerebrum'
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8001/homeassistant/openapi.json            # expect 401 (no key)
for p in 8005 8006 8007 8008; do curl -s -o /dev/null -w "%{http_code} :$p\n" http://127.0.0.1:$p/openapi.json; done   # expect 401 x4 (no key)
curl -s -H "Authorization: Bearer $MCPO_API_KEY" http://127.0.0.1:9099/openapi.json | head -c 40     # expect {"openapi": "3.0.3"
curl -s http://127.0.0.1:8012/health                                                                 # expect {"status":"ok"}
curl -s http://127.0.0.1:8020/health                                                                 # expect {"ok":true}
```

Smoke test after first writes: store a test fact via one person's entry and verify it is NOT visible
through another person's entry (isolation proof). For `mcp-memory-readonly`, check its `/openapi.json`
for write operations – the read-only guarantee comes from the tool registry, so the served schema is
where it shows.

Keep all ports LAN-only; nginx exposes selected paths externally. Helper services such as
`chromium-viewer` follow the established pattern: container bound to the LAN IP, reached by Open WebUI
through an nginx route, protected by the shared bearer key.
