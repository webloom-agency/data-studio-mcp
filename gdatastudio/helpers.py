"""Shared helpers for Looker Studio MCP tools."""
import json
import re
from typing import Any, Dict, Optional
from urllib.parse import urlencode

LOOKER_STUDIO_BASE = "https://lookerstudio.google.com"
LEGACY_BASE = "https://datastudio.google.com"

REPORT_ID_PATTERN = re.compile(
    r"(?:lookerstudio|datastudio)\.google\.com/(?:embed/)?reporting/([a-zA-Z0-9_-]+)"
)
PAGE_ID_PATTERN = re.compile(r"/page/([a-zA-Z0-9_-]+)")
DS_ALIAS_PATTERN = re.compile(r"[?&]ds\.([a-zA-Z0-9]+)\.")

LINKING_API_CONNECTORS: Dict[str, Dict[str, Any]] = {
    "bigQuery": {
        "description": "BigQuery table or custom SQL",
        "params": {
            "TABLE": ["type", "projectId", "datasetId", "tableId", "billingProjectId", "isPartitioned"],
            "CUSTOM_QUERY": ["type", "sql", "sqlReplace", "billingProjectId"],
        },
    },
    "googleSheets": {
        "description": "Google Sheets spreadsheet",
        "params": ["spreadsheetId", "worksheetId", "range", "hasHeader"],
    },
    "googleAnalytics": {
        "description": "Google Analytics (Universal Analytics only)",
        "params": ["accountId", "propertyId", "viewId"],
    },
    "searchConsole": {
        "description": "Google Search Console",
        "params": ["siteUrl", "tableType", "searchType"],
    },
    "cloudSpanner": {
        "description": "Cloud Spanner SQL",
        "params": ["projectId", "instanceId", "databaseId", "sql"],
    },
    "googleCloudStorage": {
        "description": "Google Cloud Storage file or folder",
        "params": ["pathType", "path"],
    },
    "looker": {
        "description": "Looker BI product",
        "params": ["instanceUrl", "model", "explore"],
    },
    "community": {
        "description": "Community Connector",
        "params": ["connectorId"],
    },
}

CAPABILITY_MATRIX = """
## What Looker Studio APIs CAN do
- Search reports and data sources (Data Studio REST API)
- Read and modify sharing permissions
- Generate Linking API URLs to clone template reports
- Build embed URLs and iframe HTML snippets
- Append dynamic filter parameters to report URLs

## What Looker Studio APIs CANNOT do
- Create blank reports with custom layouts programmatically
- Add, edit, or delete charts, pages, or text boxes
- Create data blends or SQL-style joins via API
- Read report structure (charts, filters, dimensions)
- Delete or trash reports via REST
- Export reports as PDF or images via API
- Set report-level theme or branding via API

Workaround for dashboard building: pre-build a template in the UI, then clone via Linking API.
"""


def get_report_view_url(asset_id: str) -> str:
    """Build a standard report view URL from an asset ID."""
    return f"{LOOKER_STUDIO_BASE}/reporting/{asset_id}"


def format_asset(asset: Dict[str, Any]) -> str:
    """Format a single asset object for LLM consumption."""
    asset_id = asset.get("name", "unknown")
    asset_type = asset.get("assetType", "UNKNOWN")
    lines = [
        f"- **{asset.get('title', 'Untitled')}**",
        f"  ID: {asset_id}",
        f"  Type: {asset_type}",
        f"  Owner: {asset.get('owner', 'N/A')}",
        f"  Creator: {asset.get('creator', 'N/A')}",
        f"  Created: {asset.get('createTime', 'N/A')}",
        f"  Updated: {asset.get('updateTime', 'N/A')}",
    ]
    if asset.get("description"):
        lines.append(f"  Description: {asset['description']}")
    if asset.get("trashed"):
        lines.append("  Status: TRASHED")
    if asset_type == "REPORT":
        lines.append(f"  View URL: {get_report_view_url(asset_id)}")
    return "\n".join(lines)


def format_permissions(permissions: Dict[str, Any], asset_id: str) -> str:
    """Format permissions object for LLM consumption."""
    lines = [f"Permissions for asset `{asset_id}`:", ""]
    perms = permissions.get("permissions", {})
    if not perms:
        return f"No permissions found for asset `{asset_id}`."

    for role, role_data in perms.items():
        members = role_data.get("members", [])
        if members:
            lines.append(f"**{role}** ({len(members)} member{'s' if len(members) != 1 else ''}):")
            for member in members:
                lines.append(f"  - {member}")
            lines.append("")

    etag = permissions.get("etag")
    if etag:
        lines.append(f"etag: `{etag}` (required for full permission patch)")
    return "\n".join(lines)


def parse_looker_studio_url(url: str) -> Dict[str, Optional[str]]:
    """Extract report ID, page ID, and data source alias from a Looker Studio URL."""
    report_match = REPORT_ID_PATTERN.search(url)
    page_match = PAGE_ID_PATTERN.search(url)
    ds_match = DS_ALIAS_PATTERN.search(url)

    return {
        "report_id": report_match.group(1) if report_match else None,
        "page_id": page_match.group(1) if page_match else None,
        "datasource_alias": ds_match.group(1) if ds_match else None,
        "is_embed": "/embed/" in url,
        "is_create": "/create" in url,
    }


def build_linking_params(
    report_id: Optional[str] = None,
    page_id: Optional[str] = None,
    mode: str = "view",
    report_name: Optional[str] = None,
    explain: bool = False,
    datasource_configs: Optional[Dict[str, Dict[str, str]]] = None,
    extra_params: Optional[Dict[str, str]] = None,
) -> Dict[str, str]:
    """Build Linking API query parameters."""
    params: Dict[str, str] = {}

    if report_id:
        params["c.reportId"] = report_id
    if page_id:
        params["c.pageId"] = page_id
    if mode:
        params["c.mode"] = mode
    if explain:
        params["c.explain"] = "true"
    if report_name:
        params["r.reportName"] = report_name

    if datasource_configs:
        for alias, config in datasource_configs.items():
            for key, value in config.items():
                if value is not None:
                    params[f"ds.{alias}.{key}"] = str(value)

    if extra_params:
        params.update(extra_params)

    return params


def build_linking_url(
    params: Dict[str, str],
    embed: bool = False,
    base: str = LOOKER_STUDIO_BASE,
) -> str:
    """Construct a full Linking API URL from parameters."""
    path = "embed/reporting/create" if embed else "reporting/create"
    return f"{base}/{path}?{urlencode(params)}"


def encode_report_params(params: Dict[str, Any]) -> str:
    """Encode report parameters as URL-encoded JSON."""
    return urlencode({"params": json.dumps(params)})


def encode_embed_config(config: Dict[str, Any]) -> str:
    """Encode community connector config as URL-encoded JSON."""
    return urlencode({"config": json.dumps(config)})
