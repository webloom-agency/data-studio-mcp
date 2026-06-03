"""Looker Studio Data Studio REST API MCP tools (OAuth required)."""
import asyncio
import logging

from auth.service_decorator import require_google_service
from core.server import server
from core.utils import handle_http_errors
from gdatastudio.helpers import format_asset, format_permissions, get_report_view_url

logger = logging.getLogger(__name__)


def _format_search_results(assets: list, query_desc: str, user_email: str) -> str:
    if not assets:
        return f"No assets found for {user_email} matching: {query_desc}"

    lines = [
        f"Found {len(assets)} asset(s) for {user_email} ({query_desc}):",
        "",
    ]
    for asset in assets:
        lines.append(format_asset(asset))
        lines.append("")
    return "\n".join(lines)


async def _search_looker_studio_assets_impl(
    service,
    user_google_email: str,
    asset_types: str = "REPORT",
    title: str = "",
    owner: str = "",
    include_trashed: bool = False,
    order_by: str = "title",
    page_size: int = 100,
) -> str:
    """Core asset search (not MCP-wrapped — safe for internal use)."""
    search_params = {
        "assetTypes": asset_types,
        "pageSize": min(page_size, 1000),
        "orderBy": order_by,
    }
    if title:
        search_params["title"] = title
    if owner:
        search_params["owner"] = owner
    if include_trashed:
        search_params["includeTrashed"] = True

    results = await asyncio.to_thread(
        service.assets().search(**search_params).execute
    )
    assets = results.get("assets", [])

    query_parts = [f"type={asset_types}"]
    if title:
        query_parts.append(f"title={title!r}")
    if owner:
        query_parts.append(f"owner={owner}")
    query_desc = ", ".join(query_parts)

    return _format_search_results(assets, query_desc, user_google_email)


@server.tool()
@handle_http_errors("search_looker_studio_assets", is_read_only=True, service_type="datastudio")
@require_google_service("datastudio", "datastudio_read")
async def search_looker_studio_assets(
    service,
    user_google_email: str,
    asset_types: str = "REPORT",
    title: str = "",
    owner: str = "",
    include_trashed: bool = False,
    order_by: str = "title",
    page_size: int = 100,
) -> str:
    """
    Search Looker Studio reports or data sources via the Data Studio REST API.

    Requires Google Workspace account with admin domain-wide delegation configured.

    Args:
        user_google_email: User's Google Workspace email address.
        asset_types: "REPORT" or "DATA_SOURCE" (one type per request).
        title: Search string. Supports advanced syntax: "owner:me", "creator:me", or title text.
        owner: Filter by owner email address.
        include_trashed: If true, return only trashed assets.
        order_by: Sort field — title, last_viewed_by_me, create_time, last_accessed_time, id.
        page_size: Maximum results (default 100, max 1000).
    """
    return await _search_looker_studio_assets_impl(
        service=service,
        user_google_email=user_google_email,
        asset_types=asset_types,
        title=title,
        owner=owner,
        include_trashed=include_trashed,
        order_by=order_by,
        page_size=page_size,
    )


@server.tool()
@handle_http_errors("search_my_reports", is_read_only=True, service_type="datastudio")
@require_google_service("datastudio", "datastudio_read")
async def search_my_reports(
    service,
    user_google_email: str,
    title: str = "",
    page_size: int = 100,
) -> str:
    """
    Search reports owned by the authenticated user (shortcut for title=owner:me).

    Args:
        user_google_email: User's Google Workspace email address.
        title: Additional title filter (combined with owner:me).
        page_size: Maximum results.
    """
    search_title = f"owner:me {title}".strip()
    return await _search_looker_studio_assets_impl(
        service=service,
        user_google_email=user_google_email,
        asset_types="REPORT",
        title=search_title,
        page_size=page_size,
    )


@server.tool()
@handle_http_errors("search_my_data_sources", is_read_only=True, service_type="datastudio")
@require_google_service("datastudio", "datastudio_read")
async def search_my_data_sources(
    service,
    user_google_email: str,
    title: str = "",
    page_size: int = 100,
) -> str:
    """
    Search data sources owned by the authenticated user (shortcut for title=owner:me).

    Args:
        user_google_email: User's Google Workspace email address.
        title: Additional title filter.
        page_size: Maximum results.
    """
    search_title = f"owner:me {title}".strip()
    return await _search_looker_studio_assets_impl(
        service=service,
        user_google_email=user_google_email,
        asset_types="DATA_SOURCE",
        title=search_title,
        page_size=page_size,
    )


@server.tool()
@handle_http_errors("get_asset_details", is_read_only=True, service_type="datastudio")
@require_google_service("datastudio", "datastudio_read")
async def get_asset_details(
    service,
    user_google_email: str,
    asset_id: str,
    asset_type: str = "REPORT",
) -> str:
    """
    Get details for a specific Looker Studio asset by searching for its ID.

    The Data Studio API has no direct get-by-ID endpoint; this searches by asset ID.

    Args:
        user_google_email: User's Google Workspace email address.
        asset_id: Asset ID (the name field from search results).
        asset_type: "REPORT" or "DATA_SOURCE".
    """
    results = await asyncio.to_thread(
        service.assets().search(assetTypes=asset_type, title=asset_id, pageSize=10).execute
    )
    assets = results.get("assets", [])

    for asset in assets:
        if asset.get("name") == asset_id:
            return format_asset(asset)

    if assets:
        return (
            f"Exact ID match not found for `{asset_id}`. Closest results:\n\n"
            + _format_search_results(assets[:5], f"id~{asset_id}", user_google_email)
        )
    return f"No {asset_type} found with ID `{asset_id}`."


@server.tool()
@handle_http_errors("get_asset_permissions", is_read_only=True, service_type="datastudio")
@require_google_service("datastudio", "datastudio_read")
async def get_asset_permissions(
    service,
    user_google_email: str,
    asset_id: str,
) -> str:
    """
    Get sharing permissions for a Looker Studio report or data source.

    Args:
        user_google_email: User's Google Workspace email address.
        asset_id: Asset ID.
    """
    permissions = await asyncio.to_thread(
        service.assets().permissions().get(name=asset_id).execute
    )
    return format_permissions(permissions, asset_id)


@server.tool()
@handle_http_errors("add_asset_members", service_type="datastudio")
@require_google_service("datastudio", "datastudio")
async def add_asset_members(
    service,
    user_google_email: str,
    asset_id: str,
    role: str,
    members: list,
) -> str:
    """
    Add members to a Looker Studio asset with a given role.

    Args:
        user_google_email: User's Google Workspace email address.
        asset_id: Asset ID.
        role: VIEWER, EDITOR, or LINK_VIEWER. Cannot add to OWNER role.
        members: List of member identifiers (e.g. ["user:alice@example.com", "group:team@domain.com"]).
    """
    body = {"role": role, "members": members}
    await asyncio.to_thread(
        service.assets().permissions().addMembers(name=asset_id, body=body).execute
    )
    member_list = ", ".join(members)
    return f"Added {len(members)} member(s) as **{role}** on asset `{asset_id}`: {member_list}"


@server.tool()
@handle_http_errors("revoke_asset_members", service_type="datastudio")
@require_google_service("datastudio", "datastudio")
async def revoke_asset_members(
    service,
    user_google_email: str,
    asset_id: str,
    members: list,
) -> str:
    """
    Revoke all permissions for the given members on a Looker Studio asset.

    Args:
        user_google_email: User's Google Workspace email address.
        asset_id: Asset ID.
        members: List of member identifiers to revoke (e.g. ["user:alice@example.com"]).
    """
    body = {"members": members}
    await asyncio.to_thread(
        service.assets().permissions().revokeAllPermissions(name=asset_id, body=body).execute
    )
    member_list = ", ".join(members)
    return f"Revoked permissions for {len(members)} member(s) on asset `{asset_id}`: {member_list}"


@server.tool()
@handle_http_errors("update_asset_permissions", service_type="datastudio")
@require_google_service("datastudio", "datastudio")
async def update_asset_permissions(
    service,
    user_google_email: str,
    asset_id: str,
    permissions: dict,
    etag: str,
) -> str:
    """
    Replace all permissions on a Looker Studio asset (requires etag from get_asset_permissions).

    Args:
        user_google_email: User's Google Workspace email address.
        asset_id: Asset ID.
        permissions: Full permissions object with role → members mapping.
        etag: Etag from get_asset_permissions (optimistic concurrency).
    """
    body = {"permissions": permissions, "etag": etag}
    await asyncio.to_thread(
        service.assets().permissions().patch(name=asset_id, body=body).execute
    )
    return f"Updated permissions on asset `{asset_id}`."


@server.tool()
async def get_report_view_url_tool(report_id: str) -> str:
    """
    Build a standard Looker Studio report view URL from an asset ID.

    No OAuth required.

    Args:
        report_id: Report asset ID.
    """
    url = get_report_view_url(report_id)
    return f"**Report view URL**\n\n{url}"
