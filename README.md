# mcpo-stack

Docker compose stack for the mcpo services plus helper services on the mcpo host (`192.168.50.105`):

| Service | Port | Purpose |
|---|---|---|
| `mcpo-smarthome` | 8001 | Home Assistant MCP tools (upstream for the converter) |
| `mcpo-personal` | 8002 | Google Workspace MCP tools |
| `mcpo-workstation` | 8003 | GitHub & Context7 MCP tools |
| `mcpo-memory` | 8004 | Shared household memory pool (`memory.db`) |
| `mcp-memory-stefan` | 8005 | Private memory for Stefan only (`stefan.db`) – attach only to Stefan's OWUI entries ([spec](https://github.com/szsifko/ai-workspace/blob/main/docs/per-user-memory.md)) |
| `mcp-memory-valerie` | 8006 | Private memory for Valerie only (`valerie.db`) – attach only to Valerie's entry ([spec](https://github.com/szsifko/ai-workspace/blob/main/docs/per-user-memory.md)) |
| `mcp-memory-coding` | 8007 | Project/coding knowledge only (`coding.db`: bench results, patterns, decisions – no personal/household facts); attached to `stefan-coding-qwen` AND the cloud alias `stefan-coding-deepseek`, which is what makes memory access safe for a cloud-backed assistant |
| `openapi-converter` | 9099 | Converts the mcpo OpenAPI 3.1 schema to 3.0.3 for Open WebUI and proxies tool calls ([source](https://github.com/szsifko/mcpo-openapi-converter)) |
| `internet-fetch` | 8010 | SSRF-safe web page loader for the Open WebUI connector "Internet" ([source](https://github.com/szsifko/mcpo-internet-fetch)) |
| `chromium-viewer` | 8012 | Headless Chromium renderer for JavaScript-heavy pages and screenshots; consumed by Open WebUI through an nginx route on `ai.zsif.eu`, same pattern as `internet-fetch` ([source](https://github.com/szsifko/mcpo-chromium-viewer)) |
| `mcpo-cerebrum` | 8020 | SSH exec bridge to the cerebrum compute node (`.150`): runs benchmarks/installations there autonomously; dedicated `mcp-brain` user, sudoers whitelist, dedicated API key `MCPO_CEREBRUM_KEY` ([source](https://github.com/szsifko/mcpo-cerebrum), spec in `ai-workspace/docs/mcpo-cerebrum.md`) |

All services require an API key, provided via variables in `/opt/mcpo/.env` (never committed): the shared `MCPO_API_KEY` for all services above, and the **dedicated** `MCPO_CEREBRUM_KEY` for `mcpo-cerebrum`. In Open WebUI each connector authenticates with `Bearer` using the matching key.

Memory isolation note: the four memory instances share the same API key – privacy comes from **separate database files plus connector-to-entry mapping** in OWUI (per-user design in `ai-workspace/docs/per-user-memory.md`), not from the key. Dedicated per-instance keys remain an optional hardening step (open question in that spec).

Naming convention: `mcpo-*` containers run the **MCP OpenAPI Proxy** (mcpo); `mcp-*` names refer to standalone **MCP servers** such as `mcp-memory-sqlite` (the three new memory services follow the `mcp-*` service naming of their spec despite proxying through mcpo).

## Host layout assumed

```
/opt/mcpo/                       <- this file lives here (together with config-*.json, .env, github-mcp-server)
/opt/mcpo/cerebrum/              <- id_ed25519 (private key for mcp-brain) + cerebrum server extras (read-only mount)
/opt/mcpo-openapi-converter/     <- git clone of the converter repo
/opt/mcpo-internet-fetch/        <- git clone of the fetch service repo
/opt/mcpo-chromium-viewer/       <- git clone of the render service repo
/opt/mcpo-cerebrum/              <- git clone of the cerebrum exec bridge repo
/opt/mcp-memory-sqlite/          <- memory configs (config-memory.json, config-memory-stefan.json,
                                     config-memory-valerie.json, config-coding.json) + sqlite dist (read-only)
/var/lib/mcp-memory-sqlite/      <- sqlite databases (writable): memory.db, stefan.db, valerie.db, coding.db
```

The config JSON files (`config-*.json`) stay on the host and are **not** part of this repository because they may contain secrets and upstream URLs. Each per-user config is a copy of `config-memory.json` with only the DB path swapped (see the per-user-memory spec).

## Deploy / update

```bash
cd /opt/mcpo
cp docker-compose.yml docker-compose.yml.bak.$(date +%s)   # keep a backup
git pull                                                    # if /opt/mcpo is a proper clone (recommended)
docker compose up -d --build                                # rebuilds changed services (chromium-viewer included)
# first-time deploy of the three new memory instances:
docker compose up -d mcp-memory-stefan mcp-memory-valerie mcp-memory-coding
# DB files are created automatically on first write; directories already exist.
```

If `/opt/mcpo` was set up manually before becoming a clone:

```bash
git clone https://github.com/szsifko/mcpo-stack.git /tmp/mcpo-stack && cp /tmp/mcpo-stack/docker-compose.yml .
docker compose up -d --build
```

Build note: Docker Compose v5 may refuse sibling build contexts (`../mcpo-chromium-viewer`). If so, allow filesystem entitlements for builds on the host, e.g. `export BUILDX_BAKE_ENTITLEMENTS_FS=0` in the deploying user's shell profile.

## Verify

```bash
docker ps --format '{{.Names}}\t{{.Status}}' | grep -E 'mcpo|converter|fetch|chromium|cerebrum'
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8001/homeassistant/openapi.json            # expect 401 (no key)
for p in 8005 8006 8007; do curl -s -o /dev/null -w "%{http_code} :$p\n" http://127.0.0.1:$p/openapi.json; done   # expect 401 x3 (no key)
curl -s -H "Authorization: Bearer $MCPO_API_KEY" http://127.0.0.1:9099/openapi.json | head -c 40     # expect {"openapi": "3.0.3"
curl -s http://192.168.50.105:8012/health                                                             # expect {"status":"ok"}
curl -s http://192.168.50.105:8020/health                                                             # expect {"ok":true}
```

Smoke test after first writes: store a test fact via Stefan's entry and verify it is NOT visible through Valerie's entry (isolation proof, see spec).

Keep all ports LAN-only; nginx (`ai.zsif.eu`) exposes selected paths externally. Helper services such as `chromium-viewer` follow the established pattern: container bound to the LAN IP, reached by Open WebUI through an nginx route, protected by the shared bearer key.
