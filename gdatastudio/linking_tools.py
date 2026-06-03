"""Looker Studio Linking API and URL builder MCP tools (no OAuth required)."""
import json
import logging
from typing import Any, Dict, Optional

from core.server import server
from gdatastudio.helpers import (
    CAPABILITY_MATRIX,
    LINKING_API_CONNECTORS,
    LOOKER_STUDIO_BASE,
    build_linking_params,
    build_linking_url,
    encode_embed_config,
    encode_report_params,
    get_report_view_url,
    parse_looker_studio_url,
)

logger = logging.getLogger(__name__)

ADMIN_SETUP_INSTRUCTIONS = """
# Looker Studio MCP — Admin Setup

## 1. Google Cloud Console
1. Create or select a GCP project
2. Enable **Looker Studio API**: https://console.cloud.google.com/apis/library/datastudio.googleapis.com
3. Create OAuth 2.0 Client ID (Web application)
4. Configure OAuth consent screen (Internal for Workspace org)

## 2. Workspace Admin Console (Domain-Wide Delegation)
1. Go to Admin → Security → API Controls → Domain-wide delegation
   https://admin.google.com/ac/owl
2. Add your OAuth Client ID
3. Authorize scopes (comma-separated):
   ```
   https://www.googleapis.com/auth/datastudio,https://www.googleapis.com/auth/userinfo.email,https://www.googleapis.com/auth/userinfo.profile
   ```
   Use `.readonly` instead of full scope if write tools are not needed.

## 3. Environment Variables
```
GOOGLE_OAUTH_CLIENT_ID=...
GOOGLE_OAUTH_CLIENT_SECRET=...
LOOKER_STUDIO_MCP_PORT=8000
```

**Note:** Data Studio REST API requires a Google Workspace or Cloud Identity account.
Personal Gmail accounts are not supported for REST API tools.
"""


def _build_linking_api_url_impl(
    template_report_id: Optional[str] = None,
    report_name: Optional[str] = None,
    mode: str = "edit",
    page_id: Optional[str] = None,
    datasource_alias: str = "ds0",
    connector: Optional[str] = None,
    datasource_params: Optional[Dict[str, str]] = None,
    embed: bool = False,
) -> str:
    """Core Linking API URL builder (not MCP-wrapped — safe for internal use)."""
    ds_config: Dict[str, str] = {}
    if connector:
        ds_config["connector"] = connector
    if datasource_params:
        ds_config.update(datasource_params)

    datasource_configs = {datasource_alias: ds_config} if ds_config else None

    params = build_linking_params(
        report_id=template_report_id,
        page_id=page_id,
        mode=mode,
        report_name=report_name,
        datasource_configs=datasource_configs,
    )

    url = build_linking_url(params, embed=embed)
    lines = ["**Looker Studio Linking API URL**", "", url, ""]
    if template_report_id:
        lines.append(f"Template: `{template_report_id}`")
    if connector:
        lines.append(f"Connector override: `{connector}` on `{datasource_alias}`")
    lines.append("")
    lines.append(
        "User workflow: click URL → review report → click **Edit and share** to save to their account."
    )
    return "\n".join(lines)


@server.tool()
async def build_linking_api_url(
    template_report_id: Optional[str] = None,
    report_name: Optional[str] = None,
    mode: str = "edit",
    page_id: Optional[str] = None,
    datasource_alias: str = "ds0",
    connector: Optional[str] = None,
    datasource_params: Optional[Dict[str, str]] = None,
    embed: bool = False,
) -> str:
    """
    Build a Looker Studio Linking API URL to clone a template report with optional data source overrides.

    The user must click the URL and click "Edit and share" to save the report to their account.
    No OAuth is required to generate this URL.

    Args:
        template_report_id: Template report ID from the URL (reporting/{ID}/page/...). Omit for blank report.
        report_name: Name for the new report copy.
        mode: Initial mode — "view" or "edit" (default: "edit").
        page_id: Initial page to load in the template.
        datasource_alias: Data source alias in the template (e.g. ds0, ds1).
        connector: Connector type to replace (bigQuery, googleSheets, community, etc.). Omit to update params only.
        datasource_params: Connector-specific parameters (projectId, spreadsheetId, sql, etc.).
        embed: Use /embed/reporting/create path instead of /reporting/create.
    """
    return _build_linking_api_url_impl(
        template_report_id=template_report_id,
        report_name=report_name,
        mode=mode,
        page_id=page_id,
        datasource_alias=datasource_alias,
        connector=connector,
        datasource_params=datasource_params,
        embed=embed,
    )


@server.tool()
async def build_report_from_template(
    template_report_id: str,
    report_name: str,
    connector: str,
    datasource_alias: str = "ds0",
    datasource_params: Optional[Dict[str, str]] = None,
) -> str:
    """
    Convenience wrapper: clone a template report with a replaced data source.

    Args:
        template_report_id: Template report ID.
        report_name: Name for the new report.
        connector: Connector type (bigQuery, googleSheets, searchConsole, community, etc.).
        datasource_alias: Data source alias in template (default: ds0).
        datasource_params: Connector-specific config parameters.
    """
    return _build_linking_api_url_impl(
        template_report_id=template_report_id,
        report_name=report_name,
        mode="edit",
        datasource_alias=datasource_alias,
        connector=connector,
        datasource_params=datasource_params,
    )


@server.tool()
async def build_sheets_report_url(
    template_report_id: str,
    report_name: str,
    spreadsheet_id: str,
    worksheet_id: str = "0",
    datasource_alias: str = "ds0",
    range: Optional[str] = None,
) -> str:
    """
    Build a Linking API URL pointing a template at a Google Sheets spreadsheet.

    Args:
        template_report_id: Template report ID.
        report_name: Name for the new report.
        spreadsheet_id: Google Sheets spreadsheet ID.
        worksheet_id: Worksheet/tab ID (default: "0" for first sheet).
        datasource_alias: Data source alias in template (default: ds0).
        range: Optional cell range (e.g. A1:Z100).
    """
    params: Dict[str, str] = {
        "spreadsheetId": spreadsheet_id,
        "worksheetId": worksheet_id,
    }
    if range:
        params["range"] = range

    return _build_linking_api_url_impl(
        template_report_id=template_report_id,
        report_name=report_name,
        datasource_alias=datasource_alias,
        connector="googleSheets",
        datasource_params=params,
    )


@server.tool()
async def build_bigquery_report_url(
    template_report_id: str,
    report_name: str,
    query_type: str = "TABLE",
    project_id: Optional[str] = None,
    dataset_id: Optional[str] = None,
    table_id: Optional[str] = None,
    sql: Optional[str] = None,
    billing_project_id: Optional[str] = None,
    datasource_alias: str = "ds0",
) -> str:
    """
    Build a Linking API URL pointing a template at a BigQuery table or custom SQL query.

    Args:
        template_report_id: Template report ID.
        report_name: Name for the new report.
        query_type: "TABLE" for a table reference, "CUSTOM_QUERY" for SQL.
        project_id: BigQuery project ID (required for TABLE).
        dataset_id: BigQuery dataset ID (required for TABLE).
        table_id: BigQuery table ID (required for TABLE).
        sql: Custom SQL query (required for CUSTOM_QUERY).
        billing_project_id: Project for query billing.
        datasource_alias: Data source alias in template (default: ds0).
    """
    params: Dict[str, str] = {"type": query_type}
    if query_type == "TABLE":
        if project_id:
            params["projectId"] = project_id
        if dataset_id:
            params["datasetId"] = dataset_id
        if table_id:
            params["tableId"] = table_id
    elif query_type == "CUSTOM_QUERY" and sql:
        params["sql"] = sql
    if billing_project_id:
        params["billingProjectId"] = billing_project_id

    return _build_linking_api_url_impl(
        template_report_id=template_report_id,
        report_name=report_name,
        datasource_alias=datasource_alias,
        connector="bigQuery",
        datasource_params=params,
    )


@server.tool()
async def build_community_connector_report_url(
    template_report_id: str,
    report_name: str,
    connector_id: str,
    connector_params: Optional[Dict[str, str]] = None,
    datasource_alias: str = "ds0",
) -> str:
    """
    Build a Linking API URL with a Community Connector data source.

    Args:
        template_report_id: Template report ID.
        report_name: Name for the new report.
        connector_id: Community Connector deployment ID.
        connector_params: Additional connector-specific config parameters.
        datasource_alias: Data source alias in template (default: ds0).
    """
    params: Dict[str, str] = {"connectorId": connector_id}
    if connector_params:
        params.update(connector_params)

    return _build_linking_api_url_impl(
        template_report_id=template_report_id,
        report_name=report_name,
        datasource_alias=datasource_alias,
        connector="community",
        datasource_params=params,
    )


@server.tool()
async def build_embed_create_url(
    template_report_id: str,
    report_name: Optional[str] = None,
    connector: Optional[str] = None,
    datasource_params: Optional[Dict[str, str]] = None,
    datasource_alias: str = "ds0",
) -> str:
    """
    Build a Linking API URL using the /embed/reporting/create path.

    Args:
        template_report_id: Template report ID.
        report_name: Optional name for the new report.
        connector: Optional connector type override.
        datasource_params: Connector-specific parameters.
        datasource_alias: Data source alias (default: ds0).
    """
    return _build_linking_api_url_impl(
        template_report_id=template_report_id,
        report_name=report_name,
        connector=connector,
        datasource_params=datasource_params,
        datasource_alias=datasource_alias,
        embed=True,
    )


@server.tool()
async def build_embed_url(
    report_id: str,
    page_id: Optional[str] = None,
) -> str:
    """
    Build an iframe embed URL for an existing report.

    Requires the report owner to have enabled embedding in report settings.

    Args:
        report_id: Report asset ID.
        page_id: Optional page ID (defaults to first page if omitted).
    """
    if page_id:
        url = f"{LOOKER_STUDIO_BASE}/embed/reporting/{report_id}/page/{page_id}"
    else:
        url = f"{LOOKER_STUDIO_BASE}/embed/reporting/{report_id}"

    return (
        f"**Embed URL for report `{report_id}`**\n\n"
        f"{url}\n\n"
        "Ensure embedding is enabled in the report's share settings."
    )


@server.tool()
async def build_iframe_html(
    report_id: str,
    page_id: Optional[str] = None,
    width: int = 600,
    height: int = 920,
) -> str:
    """
    Build a complete iframe HTML snippet for embedding a report.

    Args:
        report_id: Report asset ID.
        page_id: Optional page ID.
        width: iframe width in pixels (default: 600).
        height: iframe height in pixels (default: 920).
    """
    if page_id:
        src = f"{LOOKER_STUDIO_BASE}/embed/reporting/{report_id}/page/{page_id}"
    else:
        src = f"{LOOKER_STUDIO_BASE}/embed/reporting/{report_id}"

    html = (
        f'<iframe width="{width}" height="{height}" '
        f'src="{src}" '
        f'frameborder="0" style="border:0" allowfullscreen></iframe>'
    )
    return f"**iframe HTML for report `{report_id}`**\n\n```html\n{html}\n```"


@server.tool()
async def build_report_url_with_params(
    report_id: str,
    params: Dict[str, Any],
    page_id: Optional[str] = None,
) -> str:
    """
    Build a report view URL with dynamic filter parameters.

    Parameters must be marked "Allow to be modified in the report URL" in the report editor
    (Resource → Manage report parameters).

    Args:
        report_id: Report asset ID.
        params: Parameter key-value pairs (e.g. {"ds0.zipcode": "94094"}).
        page_id: Optional page ID.
    """
    base = get_report_view_url(report_id)
    if page_id:
        base = f"{base}/page/{page_id}"
    encoded = encode_report_params(params)
    url = f"{base}?{encoded}"

    return (
        f"**Report URL with parameters**\n\n"
        f"{url}\n\n"
        f"Parameters: `{json.dumps(params)}`"
    )


@server.tool()
async def build_embed_url_with_config(
    report_id: str,
    config: Dict[str, Any],
    page_id: Optional[str] = None,
) -> str:
    """
    Build an embed URL with Community Connector config for row-level security.

    Args:
        report_id: Report asset ID.
        config: Connector config (e.g. {"ds0": {"token": "USER_TOKEN"}}).
        page_id: Optional page ID.
    """
    if page_id:
        base = f"{LOOKER_STUDIO_BASE}/embed/reporting/{report_id}/page/{page_id}"
    else:
        base = f"{LOOKER_STUDIO_BASE}/embed/reporting/{report_id}"
    encoded = encode_embed_config(config)
    url = f"{base}?{encoded}"

    return (
        f"**Embed URL with connector config (RLS)**\n\n"
        f"{url}\n\n"
        f"Config keys: `{list(config.keys())}`"
    )


@server.tool()
async def parse_looker_studio_url_tool(url: str) -> str:
    """
    Parse a Looker Studio URL and extract report ID, page ID, and data source alias.

    Args:
        url: A Looker Studio or legacy datastudio.google.com URL.
    """
    parsed = parse_looker_studio_url(url)
    lines = ["**Parsed Looker Studio URL**", ""]
    for key, value in parsed.items():
        lines.append(f"- {key}: `{value}`")
    return "\n".join(lines)


@server.tool()
async def extract_report_id_from_url(url: str) -> str:
    """Extract the report ID from a Looker Studio URL."""
    parsed = parse_looker_studio_url(url)
    report_id = parsed.get("report_id")
    if not report_id:
        return f"Could not extract report ID from URL: {url}"
    return report_id


@server.tool()
async def list_linking_api_connectors() -> str:
    """Return supported Linking API connector types and their key parameters."""
    lines = ["**Linking API Connectors**", ""]
    for name, info in LINKING_API_CONNECTORS.items():
        lines.append(f"### `{name}`")
        lines.append(info["description"])
        params = info["params"]
        if isinstance(params, dict):
            for mode, param_list in params.items():
                lines.append(f"- {mode}: {', '.join(param_list)}")
        else:
            lines.append(f"- Params: {', '.join(params)}")
        lines.append("")
    return "\n".join(lines)


@server.tool()
async def explain_looker_studio_limitations() -> str:
    """Return the Looker Studio API capability matrix for LLM context."""
    return CAPABILITY_MATRIX.strip()


@server.tool()
async def get_admin_setup_instructions() -> str:
    """Return domain-wide delegation and GCP setup steps for Workspace admins."""
    return ADMIN_SETUP_INSTRUCTIONS.strip()
