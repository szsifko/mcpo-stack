# mcpo-stack

Docker compose stack for the mcpo services plus two helper services on the mcpo host (`192.168.50.105`):

| Service | Port | Purpose |
|---|---|---|
| `mcpo-smarthome` | 8001 | Home Assistant MCP tools (upstream for the converter) |
| `mcpo-personal` | 8002 | Google Workspace MCP tools |
| `mcpo-workstation` | 8003 | GitHub & Context7 MCP tools |
| `mcpo-memory` | 8004 | SQLite memory MCP |
| `openapi-converter` | 9099 | Converts the mcpo OpenAPI 3.1 schema to 3.0.3 for Open WebUI and proxies tool calls ([source](https://github.com/szsifko/mcpo-openapi-converter)) |
| `internet-fetch` | 8010 | SSRF-safe web page loader for the Open WebUI connector "Internet" ([source](https://github.com/szsifko/mcpo-internet-fetch)) |

All services require the same API key, provided via the `MCPO_API_KEY` variable in `/opt/mcpo/.env` (never committed). In Open WebUI each connector authenticates with `Bearer` using that same key.

Naming convention: `mcpo-*` containers run the **MCP OpenAPI Proxy** (mcpo); `mcp-*` names refer to standalone **MCP servers** such as `mcp-memory-sqlite`.

## Host layout assumed

```
/opt/mcpo/                       <- this file lives here (together with config-*.json, .env, github-mcp-server)
/opt/mcpo-openapi-converter/     <- git clone of the converter repo
/opt/mcpo-internet-fetch/        <- git clone of the fetch service repo
/opt/mcp-memory-sqlite/          <- memory config + sqlite data (read-only mounts)
/var/lib/mcp-memory-sqlite/      <- sqlite database location (writable)
```

The config JSON files (`config-*.json`) stay on the host and are **not** part of this repository because they may contain secrets and upstream URLs.

## Deploy / update

```bash
cd /opt/mcpo
cp docker-compose.yml docker-compose.yml.bak.$(date +%s)   # keep a backup
git clone https://github.com/szsifko/mcpo-stack.git /tmp/mcpo-stack && cp /tmp/mcpo-stack/docker-compose.yml .
docker rm -f mcpo-smarthome mcpo-personal mcpo-workstation mcpo-memory mcpo-openapi-converter mcpo-internet-fetch  # only needed once when replacing manually started containers
docker compose up -d --build
```

## Verify

```bash
docker ps --format '{{.Names}}\t{{.Status}}' | grep -E 'mcpo|converter|fetch'
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:8001/homeassistant/openapi.json            # expect 401 (no key)
curl -s -H "Authorization: Bearer $MCPO_API_KEY" http://127.0.0.1:9099/openapi.json | head -c 40     # expect {"openapi": "3.0.3"
```

Keep all ports LAN-only; nginx (`ai.zsif.eu`) exposes selected paths externally.