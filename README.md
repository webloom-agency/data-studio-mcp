# Looker Studio MCP

MCP server for [Google Looker Studio](https://lookerstudio.google.com). Same architecture as [google_workspace_mcp](https://github.com/taylorwilsdon/google_workspace_mcp) — FastMCP, OAuth 2.0/2.1, Render-ready with persistent credential storage.

## Tools

### Tier 1 — REST API (OAuth + Workspace DWD)

| Tool | Description |
|------|-------------|
| `search_looker_studio_assets` | Search reports or data sources |
| `search_my_reports` | Reports owned by you |
| `search_my_data_sources` | Data sources owned by you |
| `get_asset_details` | Asset metadata by ID |
| `get_asset_permissions` | Sharing permissions |
| `add_asset_members` | Add VIEWER/EDITOR members |
| `revoke_asset_members` | Remove members |
| `update_asset_permissions` | Full permission patch |
| `start_google_auth` | Manual OAuth trigger |

### Tier 2 — URL builders (no OAuth)

| Tool | Description |
|------|-------------|
| `build_linking_api_url` | General Linking API URL |
| `build_report_from_template` | Clone template + data source |
| `build_sheets_report_url` | Template + Google Sheets |
| `build_bigquery_report_url` | Template + BigQuery |
| `build_embed_url` / `build_iframe_html` | Embed existing reports |
| `build_report_url_with_params` | Dynamic filter parameters |

See `docs/looker-studio-mcp.md` for the full integration reference.

## Credential storage

Same pattern as `google_workspace_mcp`:

| Environment | Path |
|-------------|------|
| Local (default) | `~/.looker_studio_mcp/credentials/{email}.json` |
| Override | `GOOGLE_MCP_CREDENTIALS_DIR` env var |
| Docker | `/app/store_creds` (via `docker-compose.yml` volume) |
| Render | `/data/credentials` (via persistent disk in `render.yaml`) |

## Setup

### 1. Google Cloud Console

1. Enable [Looker Studio API](https://console.cloud.google.com/apis/library/datastudio.googleapis.com)
2. Create OAuth 2.0 Client ID (Web application)

### 2. Workspace Admin (REST API tools)

Add domain-wide delegation in [Admin Console](https://admin.google.com/ac/owl):

```
https://www.googleapis.com/auth/datastudio,https://www.googleapis.com/auth/userinfo.email,https://www.googleapis.com/auth/userinfo.profile
```

### 3. Local development

```bash
cp .env.example .env
# Edit .env with OAuth credentials

uv sync
uv run main.py --transport streamable-http
```

### Claude Desktop (STDIO)

```json
{
  "mcpServers": {
    "looker-studio": {
      "command": "uvx",
      "args": ["looker-studio-mcp"],
      "env": {
        "GOOGLE_OAUTH_CLIENT_ID": "YOUR_CLIENT_ID",
        "GOOGLE_OAUTH_CLIENT_SECRET": "YOUR_CLIENT_SECRET"
      }
    }
  }
}
```

## Docker deployment

Same pattern as `google_workspace_mcp`:

```bash
docker build -t looker-studio-mcp .
docker run -p 8000:8000 \
  -e GOOGLE_MCP_CREDENTIALS_DIR=/app/store_creds \
  -e MCP_ENABLE_OAUTH21=true \
  -e GOOGLE_OAUTH_CLIENT_ID=... \
  -e GOOGLE_OAUTH_CLIENT_SECRET=... \
  -e WORKSPACE_EXTERNAL_URL=https://your-domain.com \
  -v store_creds:/app/store_creds \
  looker-studio-mcp
```

Or with docker-compose:

```bash
docker compose up
```

## Render deployment

Use the included `render.yaml` Blueprint or configure manually:

| Setting | Value |
|---------|-------|
| Runtime | Docker |
| Health check | `/health` |
| Persistent disk | 1 GB mounted at `/data` |
| `GOOGLE_MCP_CREDENTIALS_DIR` | `/data/credentials` |
| `MCP_ENABLE_OAUTH21` | `true` |
| `WORKSPACE_EXTERNAL_URL` | `https://your-service.onrender.com` |
| `GOOGLE_OAUTH_REDIRECT_URI` | `https://your-service.onrender.com/oauth2callback` |

Add the redirect URI to your Google Cloud OAuth client. Enable domain-wide delegation in Workspace Admin for REST API tools.

## Environment variables

Same names as `google_workspace_mcp`:

| Variable | Description |
|----------|-------------|
| `GOOGLE_OAUTH_CLIENT_ID` | OAuth client ID |
| `GOOGLE_OAUTH_CLIENT_SECRET` | OAuth client secret |
| `GOOGLE_MCP_CREDENTIALS_DIR` | Credential storage directory |
| `WORKSPACE_MCP_BASE_URI` | Base URI (default `http://localhost`) |
| `WORKSPACE_MCP_PORT` | Port (default `8000`; Render sets `PORT`) |
| `WORKSPACE_EXTERNAL_URL` | External URL for reverse proxy / Render |
| `GOOGLE_OAUTH_REDIRECT_URI` | OAuth callback override |
| `MCP_ENABLE_OAUTH21` | Enable OAuth 2.1 multi-user mode |
| `MCP_SINGLE_USER_MODE` | Single-user dev mode |
| `USER_GOOGLE_EMAIL` | Default email for single-user mode |
| `OAUTHLIB_INSECURE_TRANSPORT` | Allow HTTP OAuth (localhost only) |
| `TOOL_TIER` | `core`, `extended`, or `complete` |
| `TOOLS` | Space-separated module list: `datastudio linking` |

## Limitations

No REST API exists to create reports, add charts, or edit layouts. Use template reports + Linking API URL builders. See `docs/looker-studio-mcp.md`.

## License

MIT
